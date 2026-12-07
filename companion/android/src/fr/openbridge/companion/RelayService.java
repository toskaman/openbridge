package fr.openbridge.companion;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.os.Build;
import android.os.IBinder;

/** Keeps the OpenBridge relay socket alive while the app is not on screen.
 *  Headless by design: the relay serves the paired PC (pairing, controls, polls,
 *  owner-queued commands) with a NOOP screen sink; opening the app re-attaches
 *  the live UI to the same relay instance. Started/stopped only by explicit
 *  owner action in MainActivity; START_STICKY so a killed process resumes serving
 *  without silently dropping the pairing. Voice capture and TTS stay foreground-only. */
public class RelayService extends Service {
    static final String ACTION_START = "fr.openbridge.companion.RELAY_START";
    static final String ACTION_STOP = "fr.openbridge.companion.RELAY_STOP";
    static final String ACTION_TALK = "fr.openbridge.companion.RELAY_TALK";
    static final String ACTION_SCANS = "fr.openbridge.companion.RELAY_SCANS";
    static final String ACTION_DEVICES = "fr.openbridge.companion.RELAY_DEVICES";
    static final String ACTION_QUIT = "fr.openbridge.companion.RELAY_QUIT";
    static final String CHANNEL = "openbridge-relay";
    static final int NOTIF_ID = 41;
    private static long lastNotifAt;

    static void start(Context ctx) {
        BgPrefs.setSync(ctx, BgPrefs.KEY_USER_QUIT, false);
        BgPrefs.set(ctx, BgPrefs.KEY_RELAY, true);
        Intent i = new Intent(ctx, RelayService.class).setAction(ACTION_START);
        ctx.startForegroundService(i);
    }

    static void stop(Context ctx) {
        BgPrefs.set(ctx, BgPrefs.KEY_RELAY, false);
        ctx.stopService(new Intent(ctx, RelayService.class));
    }

    static boolean running(Context ctx) {
        android.app.ActivityManager am = (android.app.ActivityManager) ctx.getSystemService(Context.ACTIVITY_SERVICE);
        if (am == null) return false;
        for (android.app.ActivityManager.RunningServiceInfo s : am.getRunningServices(64)) {
            if (RelayService.class.getName().equals(s.service.getClassName())) return true;
        }
        return false;
    }

    @Override public void onCreate() {
        super.onCreate();
        NotificationManager nm = getSystemService(NotificationManager.class);
        if (nm != null) nm.createNotificationChannel(
                new NotificationChannel(CHANNEL, "OpenBridge relay", NotificationManager.IMPORTANCE_MIN));
    }

    @Override public int onStartCommand(Intent intent, int flags, int startId) {
        String action = intent == null ? "" : intent.getAction();
        if (ACTION_QUIT.equals(action)) {
            CompanionExit.quitAll(this);
            stopForeground(STOP_FOREGROUND_REMOVE);
            stopSelf();
            return START_NOT_STICKY;
        }
        if (!ACTION_START.equals(action) && BgPrefs.get(this, BgPrefs.KEY_USER_QUIT, false)) {
            stopSelf();
            return START_NOT_STICKY;
        }
        if (ACTION_STOP.equals(action)) {
            BgPrefs.set(this, BgPrefs.KEY_RELAY, false);
            RelayServer.get(this, null).stop();
            stopForeground(STOP_FOREGROUND_REMOVE);
            stopSelf();
            return START_NOT_STICKY;
        }
        if (ACTION_TALK.equals(action)) {
            // CLEAR_TOP: an existing stack comes forward ON Main, not on whatever sat on top.
            startActivity(new Intent(this, MainActivity.class)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP));
            return START_STICKY;
        }
        if (ACTION_DEVICES.equals(action)) {
            startActivity(new Intent(this, DevicesActivity.class)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP));
            return START_STICKY;
        }
        if (ACTION_SCANS.equals(action)) {
            RelayServer r = RelayServer.get(this, null);
            r.setOwnerEnabled(!r.ownerEnabled());
            refreshNow(this);
            return START_STICKY;
        }
        Notification note = buildNote(this);
        if (!ServiceCompat.startForegroundSafe(this, NOTIF_ID, note,
                android.content.pm.ServiceInfo.FOREGROUND_SERVICE_TYPE_CONNECTED_DEVICE)) return START_NOT_STICKY;
        acquireRelayLocks();
        RelayServer.get(this, null).start();   // idempotent: same socket the UI uses
        return START_STICKY;
    }

    /** Live status refresh from UI events, throttled to 5 s. No-op when the service is off. */
    static void refresh(Context ctx) {
        long now = android.os.SystemClock.uptimeMillis();
        if (now - lastNotifAt < 5000) return;
        if (!running(ctx)) return;
        refreshNow(ctx);
    }

    private static void refreshNow(Context ctx) {
        try {
            lastNotifAt = android.os.SystemClock.uptimeMillis();
            android.app.NotificationManager nm =
                    (android.app.NotificationManager) ctx.getSystemService(Context.NOTIFICATION_SERVICE);
            if (nm != null) nm.notify(NOTIF_ID, buildNote(ctx));
        } catch (Exception ignored) { }
    }

    private static android.app.PendingIntent act(Context ctx, int req, String action) {
        Intent i = new Intent(ctx, RelayService.class).setAction(action);
        return android.app.PendingIntent.getService(ctx, req, i,
                android.app.PendingIntent.FLAG_IMMUTABLE | android.app.PendingIntent.FLAG_UPDATE_CURRENT);
    }

    private static Notification buildNote(Context ctx) {
        L.init(ctx);
        boolean paired = false, scans = false;
        String prof = "";
        try {
            RelayServer r = RelayServer.get(ctx, null);
            paired = r.paired();
            scans = r.ownerEnabled();
            prof = Profiles.current(ctx);
        } catch (Exception ignored) { }
        String text = (paired ? L.t("Connected") : L.t("PC offline"))
                + (prof.isEmpty() ? "" : "  ·  " + prof);
        android.app.PendingIntent open = android.app.PendingIntent.getActivity(ctx, 1,
                new Intent(ctx, MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
                android.app.PendingIntent.FLAG_IMMUTABLE);
        return new Notification.Builder(ctx, CHANNEL)
                .setContentTitle(L.t("OpenBridge relay"))
                .setContentText(text)
                .setSmallIcon(android.R.drawable.sym_def_app_icon)
                .setContentIntent(open)
                .setOngoing(true)
                .addAction(new Notification.Action.Builder(null, L.t("Talk"), act(ctx, 2, ACTION_TALK)).build())
                .addAction(new Notification.Action.Builder(null, L.t(scans ? "Pause scans" : "Resume scans"),
                        act(ctx, 3, ACTION_SCANS)).build())
                .addAction(new Notification.Action.Builder(null, L.t("Quit"), act(ctx, 5, ACTION_QUIT)).build())
                .build();
    }

    private android.os.PowerManager.WakeLock wakeLock;
    private android.net.wifi.WifiManager.WifiLock wifiLock;

    private void acquireRelayLocks() {
        if (!BgPrefs.get(this, BgPrefs.KEY_RELAY_AWAKE, true)) {
            releaseRelayLocks();
            return;
        }
        if (wakeLock == null) {
            android.os.PowerManager pm = (android.os.PowerManager) getSystemService(POWER_SERVICE);
            if (pm != null) {
                wakeLock = pm.newWakeLock(android.os.PowerManager.PARTIAL_WAKE_LOCK, "openbridge:relay");
                wakeLock.setReferenceCounted(false);
            }
        }
        if (wakeLock != null && !wakeLock.isHeld()) {
            wakeLock.acquire();
        }
        if (wifiLock == null) {
            android.net.wifi.WifiManager wm = (android.net.wifi.WifiManager) getApplicationContext()
                    .getSystemService(WIFI_SERVICE);
            if (wm != null) {
                int mode = android.os.Build.VERSION.SDK_INT >= 29
                        ? android.net.wifi.WifiManager.WIFI_MODE_FULL_LOW_LATENCY
                        : android.net.wifi.WifiManager.WIFI_MODE_FULL_HIGH_PERF;
                wifiLock = wm.createWifiLock(mode, "openbridge:relay_wifi");
                wifiLock.setReferenceCounted(false);
            }
        }
        if (wifiLock != null && !wifiLock.isHeld()) {
            wifiLock.acquire();
        }
    }

    private void releaseRelayLocks() {
        if (wifiLock != null && wifiLock.isHeld()) {
            try { wifiLock.release(); } catch (RuntimeException ignored) {}
        }
        if (wakeLock != null && wakeLock.isHeld()) {
            try { wakeLock.release(); } catch (RuntimeException ignored) {}
        }
    }

    @Override public IBinder onBind(Intent intent) { return null; }

    @Override public void onDestroy() {
        releaseRelayLocks();
        try { RelayServer.stopIfCreated(); } catch (Exception ignored) { }
        super.onDestroy();
    }
}
