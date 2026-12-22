package fr.openbridge.companion;

import android.app.Activity;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.content.res.Configuration;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.PixelFormat;
import android.graphics.Rect;
import android.graphics.drawable.Icon;
import android.hardware.display.DisplayManager;
import android.hardware.display.VirtualDisplay;
import android.media.Image;
import android.media.ImageReader;
import android.media.projection.MediaProjection;
import android.media.projection.MediaProjectionManager;
import android.os.Build;
import android.os.Handler;
import android.os.HandlerThread;
import android.os.IBinder;
import android.os.SystemClock;
import android.util.DisplayMetrics;
import android.view.Display;
import android.view.WindowManager;

import java.io.ByteArrayOutputStream;
import java.nio.ByteBuffer;
import java.util.Locale;

/** Android 14+ compliant MediaProjection foreground service that captures the phone screen
 *  at max 720px, compresses to JPEG q=65 at ~8-10 FPS, and feeds VrHttpServer. */
public class VrScreenService extends Service {
    public static final String ACTION_START = "fr.openbridge.companion.VR_SCREEN_START";
    public static final String ACTION_STOP = "fr.openbridge.companion.VR_SCREEN_STOP";
    public static final String EXTRA_RESULT_CODE = "result_code";
    public static final String EXTRA_RESULT_DATA = "result_data";

    public static final String CHANNEL = "openbridge-vr-screen";
    public static final int NOTIF_ID = 47;

    private static final int MAX_CAPTURE_DIM = 720;
    private static final int JPEG_QUALITY = 65;
    private static final long MIN_FRAME_INTERVAL_MS = 110L; // ~9 FPS for cool battery & fluid Wi-Fi

    private static volatile boolean running;

    private final Object captureLock = new Object();
    private MediaProjection mediaProjection;
    private MediaProjection.Callback projectionCallback;
    private VirtualDisplay virtualDisplay;
    private ImageReader imageReader;
    private HandlerThread captureThread;
    private Handler captureHandler;

    private int capWidth;
    private int capHeight;
    private int densityDpi;
    private long lastFrameAtMs;

    private Bitmap rawBitmap;
    private Bitmap outBitmap;
    private Canvas outCanvas;
    private final ByteArrayOutputStream jpegBuf = new ByteArrayOutputStream(65536);

    /** Starts VR screen capture using the fresh MediaProjection consent returned by startActivityForResult. */
    public static void start(Context ctx, int resultCode, Intent data) {
        Intent i = new Intent(ctx, VrScreenService.class)
                .setAction(ACTION_START)
                .putExtra(EXTRA_RESULT_CODE, resultCode)
                .putExtra(EXTRA_RESULT_DATA, data);
        ctx.startForegroundService(i);
    }

    /** Requests an immediate clean shutdown of VR screen capture and revocation of VR authorization. */
    public static void stop(Context ctx) {
        VrPrefs.revoke(ctx);
        try {
            Intent i = new Intent(ctx, VrScreenService.class).setAction(ACTION_STOP);
            ctx.startService(i);
        } catch (RuntimeException ignored) {
            try { ctx.stopService(new Intent(ctx, VrScreenService.class)); } catch (RuntimeException ignored2) { }
        }
    }

    public static boolean isRunning() {
        return running;
    }

    @Override
    public void onCreate() {
        super.onCreate();
        NotificationManager nm = getSystemService(NotificationManager.class);
        if (nm != null) {
            boolean fr = isFrench();
            NotificationChannel ch = new NotificationChannel(
                    CHANNEL,
                    fr ? "Partage d'écran VR OpenBridge" : "OpenBridge VR screen sharing",
                    NotificationManager.IMPORTANCE_LOW);
            ch.setShowBadge(false);
            nm.createNotificationChannel(ch);
        }
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        String action = intent == null ? "" : intent.getAction();
        if (ACTION_STOP.equals(action)) {
            revokeAndStop();
            return START_NOT_STICKY;
        }
        if (!ACTION_START.equals(action)) {
            stopSelf();
            return START_NOT_STICKY;
        }

        int resultCode = intent.getIntExtra(EXTRA_RESULT_CODE, Activity.RESULT_CANCELED);
        Intent resultData = extractResultData(intent);
        if (resultCode != Activity.RESULT_OK || resultData == null) {
            revokeAndStop();
            return START_NOT_STICKY;
        }

        // Android 14+ requires startForeground(mediaProjection) BEFORE getMediaProjection().
        if (!promoteForeground()) {
            revokeAndStop();
            return START_NOT_STICKY;
        }

        if (!startCapture(resultCode, resultData)) {
            revokeAndStop();
            return START_NOT_STICKY;
        }

        return START_NOT_STICKY;
    }

    @Override
    public void onConfigurationChanged(Configuration newConfig) {
        super.onConfigurationChanged(newConfig);
        if (!running) return;
        Handler h = captureHandler;
        if (h != null) {
            h.post(this::resizeCaptureIfNeeded);
        }
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    @Override
    public void onDestroy() {
        teardownCapture();
        if (VrPrefs.isAuthorized(this)) {
            VrPrefs.revoke(this);
        }
        VrHttpServer.clearFrame();
        super.onDestroy();
    }

    private boolean promoteForeground() {
        try {
            Notification note = buildNotification();
            if (Build.VERSION.SDK_INT >= 29) {
                startForeground(NOTIF_ID, note, ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PROJECTION);
            } else {
                startForeground(NOTIF_ID, note);
            }
            return true;
        } catch (SecurityException | IllegalStateException e) {
            return false;
        }
    }

    private boolean startCapture(int resultCode, Intent resultData) {
        teardownCapture();
        MediaProjectionManager mpm = (MediaProjectionManager) getSystemService(Context.MEDIA_PROJECTION_SERVICE);
        if (mpm == null) return false;

        MediaProjection mp;
        try {
            mp = mpm.getMediaProjection(resultCode, resultData);
        } catch (SecurityException | IllegalStateException e) {
            return false;
        }
        if (mp == null) return false;

        int[] dims = computeCaptureDims();
        HandlerThread ht = new HandlerThread("ob-vr-capture");
        ht.start();
        Handler handler = new Handler(ht.getLooper());

        MediaProjection.Callback cb = new MediaProjection.Callback() {
            @Override
            public void onStop() {
                // System or user revoked MediaProjection from Android UI: clean up immediately.
                revokeAndStop();
            }
        };

        synchronized (captureLock) {
            mediaProjection = mp;
            projectionCallback = cb;
            captureThread = ht;
            captureHandler = handler;
            capWidth = dims[0];
            capHeight = dims[1];
            densityDpi = dims[2];
            lastFrameAtMs = 0L;

            // Android 14+ mandates registering MediaProjection.Callback BEFORE createVirtualDisplay().
            mp.registerCallback(cb, handler);

            ImageReader reader = ImageReader.newInstance(capWidth, capHeight, PixelFormat.RGBA_8888, 2);
            reader.setOnImageAvailableListener(this::onImageAvailable, handler);
            imageReader = reader;

            try {
                virtualDisplay = mp.createVirtualDisplay(
                        "OpenBridgeVR",
                        capWidth, capHeight, densityDpi,
                        DisplayManager.VIRTUAL_DISPLAY_FLAG_AUTO_MIRROR,
                        reader.getSurface(), null, handler);
            } catch (SecurityException | IllegalStateException e) {
                teardownCaptureLocked();
                return false;
            }
            running = true;
        }

        VrPrefs.setAuthorized(this, true);
        VrHttpServer.start(this);
        return true;
    }

    private void resizeCaptureIfNeeded() {
        synchronized (captureLock) {
            if (!running || virtualDisplay == null || captureHandler == null) return;
            int[] dims = computeCaptureDims();
            if (dims[0] == capWidth && dims[1] == capHeight) return;

            capWidth = dims[0];
            capHeight = dims[1];
            densityDpi = dims[2];
            recycleBitmapsLocked();

            ImageReader oldReader = imageReader;
            ImageReader newReader = ImageReader.newInstance(capWidth, capHeight, PixelFormat.RGBA_8888, 2);
            newReader.setOnImageAvailableListener(this::onImageAvailable, captureHandler);
            imageReader = newReader;

            try {
                virtualDisplay.resize(capWidth, capHeight, densityDpi);
                virtualDisplay.setSurface(newReader.getSurface());
            } catch (RuntimeException ignored) { }

            if (oldReader != null) {
                try { oldReader.close(); } catch (RuntimeException ignored) { }
            }
        }
    }

    private void onImageAvailable(ImageReader reader) {
        Image image = null;
        try {
            image = reader.acquireLatestImage();
            if (image == null) return;

            if (!running || !VrPrefs.isAuthorized(this)) {
                return;
            }

            long now = SystemClock.elapsedRealtime();
            if (now - lastFrameAtMs < MIN_FRAME_INTERVAL_MS) {
                return;
            }
            lastFrameAtMs = now;

            Image.Plane[] planes = image.getPlanes();
            if (planes == null || planes.length == 0) return;
            Image.Plane plane = planes[0];
            ByteBuffer buffer = plane.getBuffer();
            if (buffer == null) return;

            int imgW = image.getWidth();
            int imgH = image.getHeight();
            int pixelStride = plane.getPixelStride();
            int rowStride = plane.getRowStride();
            if (imgW <= 0 || imgH <= 0 || pixelStride <= 0) return;

            int bufW = imgW + Math.max(0, rowStride - pixelStride * imgW) / pixelStride;
            if (rawBitmap == null || rawBitmap.getWidth() != bufW || rawBitmap.getHeight() != imgH) {
                if (rawBitmap != null) rawBitmap.recycle();
                rawBitmap = Bitmap.createBitmap(bufW, imgH, Bitmap.Config.ARGB_8888);
            }
            buffer.rewind();
            rawBitmap.copyPixelsFromBuffer(buffer);

            Bitmap toEncode;
            int outW = imgW;
            int outH = imgH;
            if (imgW > MAX_CAPTURE_DIM || imgH > MAX_CAPTURE_DIM) {
                float scale = Math.min((float) MAX_CAPTURE_DIM / imgW, (float) MAX_CAPTURE_DIM / imgH);
                outW = Math.max(2, Math.round(imgW * scale) & ~1);
                outH = Math.max(2, Math.round(imgH * scale) & ~1);
            }

            if (bufW == outW && imgH == outH) {
                toEncode = rawBitmap;
            } else {
                if (outBitmap == null || outBitmap.getWidth() != outW || outBitmap.getHeight() != outH) {
                    if (outBitmap != null) outBitmap.recycle();
                    outBitmap = Bitmap.createBitmap(outW, outH, Bitmap.Config.ARGB_8888);
                    outCanvas = new Canvas(outBitmap);
                }
                outCanvas.drawBitmap(rawBitmap, new Rect(0, 0, imgW, imgH), new Rect(0, 0, outW, outH), null);
                toEncode = outBitmap;
            }

            jpegBuf.reset();
            if (toEncode.compress(Bitmap.CompressFormat.JPEG, JPEG_QUALITY, jpegBuf)) {
                if (running && VrPrefs.isAuthorized(this)) {
                    VrHttpServer.setFrame(jpegBuf.toByteArray(), outW, outH);
                }
            }
        } catch (RuntimeException ignored) {
            // Surface teardown race; safe to drop frame.
        } finally {
            if (image != null) {
                try { image.close(); } catch (RuntimeException ignored) { }
            }
        }
    }

    private void revokeAndStop() {
        VrPrefs.revoke(this);
        teardownCapture();
        VrHttpServer.stop();
        try {
            stopForeground(STOP_FOREGROUND_REMOVE);
        } catch (RuntimeException ignored) { }
        stopSelf();
    }

    private void teardownCapture() {
        synchronized (captureLock) {
            teardownCaptureLocked();
        }
    }

    private void teardownCaptureLocked() {
        running = false;
        VrHttpServer.clearFrame();

        if (virtualDisplay != null) {
            try { virtualDisplay.release(); } catch (RuntimeException ignored) { }
            virtualDisplay = null;
        }
        if (imageReader != null) {
            try { imageReader.setOnImageAvailableListener(null, null); } catch (RuntimeException ignored) { }
            try { imageReader.close(); } catch (RuntimeException ignored) { }
            imageReader = null;
        }
        if (mediaProjection != null) {
            if (projectionCallback != null) {
                try { mediaProjection.unregisterCallback(projectionCallback); } catch (RuntimeException ignored) { }
                projectionCallback = null;
            }
            try { mediaProjection.stop(); } catch (RuntimeException ignored) { }
            mediaProjection = null;
        }
        recycleBitmapsLocked();
        if (captureThread != null) {
            captureThread.quitSafely();
            captureThread = null;
            captureHandler = null;
        }
    }

    private void recycleBitmapsLocked() {
        if (rawBitmap != null) {
            rawBitmap.recycle();
            rawBitmap = null;
        }
        if (outBitmap != null) {
            outBitmap.recycle();
            outBitmap = null;
        }
        outCanvas = null;
    }

    @SuppressWarnings("deprecation")
    private int[] computeCaptureDims() {
        int rawW = 0;
        int rawH = 0;
        int dpi = getResources().getDisplayMetrics().densityDpi;
        try {
            WindowManager wm = (WindowManager) getSystemService(Context.WINDOW_SERVICE);
            if (wm != null) {
                if (Build.VERSION.SDK_INT >= 30) {
                    Rect b = wm.getCurrentWindowMetrics().getBounds();
                    rawW = b.width();
                    rawH = b.height();
                } else {
                    Display d = wm.getDefaultDisplay();
                    if (d != null) {
                        DisplayMetrics dm = new DisplayMetrics();
                        d.getRealMetrics(dm);
                        rawW = dm.widthPixels;
                        rawH = dm.heightPixels;
                        dpi = dm.densityDpi;
                    }
                }
            }
        } catch (RuntimeException ignored) { }

        if (rawW <= 0 || rawH <= 0) {
            DisplayMetrics dm = getResources().getDisplayMetrics();
            rawW = Math.max(2, dm.widthPixels);
            rawH = Math.max(2, dm.heightPixels);
            dpi = dm.densityDpi;
        }

        int maxSide = Math.max(rawW, rawH);
        float scale = maxSide > MAX_CAPTURE_DIM ? ((float) MAX_CAPTURE_DIM / maxSide) : 1.0f;
        int w = Math.max(2, Math.round(rawW * scale) & ~1);
        int h = Math.max(2, Math.round(rawH * scale) & ~1);
        int scaledDpi = Math.max(72, Math.round(dpi * scale));
        return new int[]{w, h, scaledDpi};
    }

    @SuppressWarnings("deprecation")
    private static Intent extractResultData(Intent intent) {
        if (Build.VERSION.SDK_INT >= 33) {
            return intent.getParcelableExtra(EXTRA_RESULT_DATA, Intent.class);
        }
        return intent.getParcelableExtra(EXTRA_RESULT_DATA);
    }

    private Notification buildNotification() {
        boolean fr = isFrench();
        String title = fr ? "Partage VR actif" : "VR sharing active";
        String text = fr ? "Écran partagé avec OpenBridgeVR" : "Screen shared with OpenBridgeVR";
        String stopLabel = fr ? "Arrêter le partage VR" : "Stop VR sharing";

        PendingIntent stopPi = PendingIntent.getService(
                this, 1,
                new Intent(this, VrScreenService.class).setAction(ACTION_STOP),
                PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);

        PendingIntent openPi = PendingIntent.getActivity(
                this, 2,
                new Intent(this, SettingsActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
                PendingIntent.FLAG_IMMUTABLE);

        Notification.Action stopAction = new Notification.Action.Builder((Icon) null, stopLabel, stopPi).build();

        return new Notification.Builder(this, CHANNEL)
                .setContentTitle(title)
                .setContentText(text)
                .setSmallIcon(android.R.drawable.sym_def_app_icon)
                .setContentIntent(openPi)
                .setOngoing(true)
                .addAction(stopAction)
                .build();
    }

    private static boolean isFrench() {
        return "fr".equalsIgnoreCase(Locale.getDefault().getLanguage());
    }
}
