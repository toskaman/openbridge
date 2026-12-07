package fr.openbridge.companion;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.pm.ServiceInfo;
import android.media.AudioAttributes;
import android.media.AudioDeviceCallback;
import android.media.AudioDeviceInfo;
import android.media.AudioFormat;
import android.media.AudioManager;
import android.media.AudioTrack;
import android.media.MediaMetadata;
import android.media.session.MediaSession;
import android.media.session.PlaybackState;
import android.net.wifi.WifiManager;
import android.os.Build;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.os.PowerManager;

import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.DataInputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.SecureRandom;

/**
 * Foreground media playback service receiving authenticated (+ optional aead1 encrypted) PCM audio
 * over Wi-Fi / ADB forward from the paired PC and routing it to connected Bluetooth earbuds.
 *
 * Uses MediaSession + MediaStyle notification so Android 13/14 surfaces the native Media Output
 * Switcher directly, and registers AudioDeviceCallback to lock onto Bluetooth A2DP / LE Audio.
 */
public class AudioRelayService extends Service {
    static final int AUDIO_PORT = 47801;
    static final String CHANNEL = "openbridge-audio";
    static final int NOTIF_ID = 45;
    static final String ACTION_START = "fr.openbridge.companion.AUDIO_START";
    static final String ACTION_STOP = "fr.openbridge.companion.AUDIO_STOP";

    private static final SecureRandom RANDOM = new SecureRandom();
    private static volatile AudioRelayService activeInstance;
    private static volatile String activeToken;
    private static volatile boolean requireBt = true;
    private static volatile boolean streaming;
    private static volatile boolean clientConnected;
    private static volatile int streamRate = 48000;
    private static volatile int streamChannels = 2;
    private static volatile long framesPlayed;
    private static volatile long bytesReceived;
    private static volatile String activeBtName = "";
    private static volatile String lastError = "";

    private ServerSocket serverSocket;
    private Thread acceptThread;
    private volatile boolean serviceRunning;
    private volatile Socket activeClient;
    private volatile AudioTrack currentTrack;
    private volatile AudioDeviceInfo btOutput;
    private AudioManager audioManager;
    private AudioDeviceCallback deviceCallback;
    private BroadcastReceiver noisyReceiver;
    private MediaSession mediaSession;
    private PowerManager.WakeLock wakeLock;
    private WifiManager.WifiLock wifiLock;

    static synchronized String startSession(Context ctx, int rate, int channels, boolean reqBt) {
        byte[] tok = new byte[16];
        RANDOM.nextBytes(tok);
        activeToken = RelayServer.hex(tok);
        streamRate = rate == 44100 ? 44100 : 48000;
        streamChannels = channels == 1 ? 1 : 2;
        requireBt = reqBt;
        lastError = "";
        Intent i = new Intent(ctx, AudioRelayService.class).setAction(ACTION_START);
        ctx.startForegroundService(i);
        return activeToken;
    }

    static void stopSession(Context ctx) {
        streaming = false;
        clientConnected = false;
        activeToken = null;
        try {
            ctx.stopService(new Intent(ctx, AudioRelayService.class));
        } catch (Exception ignored) { }
    }

    static void setRequireBt(boolean req) {
        requireBt = req;
    }

    static boolean isRequireBt() {
        return requireBt;
    }

    static JSONObject statusSnapshot() {
        JSONObject o = new JSONObject();
        try {
            o.put("running", streaming);
            o.put("client_connected", clientConnected);
            o.put("port", AUDIO_PORT);
            o.put("rate", streamRate);
            o.put("channels", streamChannels);
            o.put("require_bt", requireBt);
            o.put("frames_played", framesPlayed);
            o.put("bytes_received", bytesReceived);
            o.put("bt_device", activeBtName);
            o.put("bt_connected", !activeBtName.isEmpty());
            if (!lastError.isEmpty()) o.put("error", lastError);
        } catch (Exception ignored) { }
        return o;
    }

    @Override public void onCreate() {
        super.onCreate();
        activeInstance = this;
        L.init(this);
        NotificationManager nm = getSystemService(NotificationManager.class);
        if (nm != null) {
            NotificationChannel ch = new NotificationChannel(CHANNEL, "OpenBridge PC Audio", NotificationManager.IMPORTANCE_LOW);
            ch.setShowBadge(false);
            nm.createNotificationChannel(ch);
        }
        audioManager = (AudioManager) getSystemService(Context.AUDIO_SERVICE);
        initMediaSession();
        registerAudioCallbacks();
    }

    private void initMediaSession() {
        try {
            mediaSession = new MediaSession(this, "OpenBridgeAudio");
            mediaSession.setCallback(new MediaSession.Callback() {
                @Override public void onStop() {
                    stopSession(AudioRelayService.this);
                }
            });
            mediaSession.setMetadata(new MediaMetadata.Builder()
                    .putString(MediaMetadata.METADATA_KEY_TITLE, L.t("PC Music Audio"))
                    .putString(MediaMetadata.METADATA_KEY_ARTIST, "OpenBridge")
                    .build());
            mediaSession.setPlaybackState(new PlaybackState.Builder()
                    .setActions(PlaybackState.ACTION_STOP | PlaybackState.ACTION_PLAY | PlaybackState.ACTION_PAUSE)
                    .setState(PlaybackState.STATE_PLAYING, 0, 1.0f)
                    .build());
            mediaSession.setActive(true);
        } catch (Exception ignored) { }
    }

    private void registerAudioCallbacks() {
        refreshBtOutput();
        if (audioManager != null) {
            deviceCallback = new AudioDeviceCallback() {
                @Override public void onAudioDevicesAdded(AudioDeviceInfo[] addedDevices) {
                    refreshBtOutput();
                }
                @Override public void onAudioDevicesRemoved(AudioDeviceInfo[] removedDevices) {
                    refreshBtOutput();
                }
            };
            audioManager.registerAudioDeviceCallback(deviceCallback, new Handler(Looper.getMainLooper()));
        }
        noisyReceiver = new BroadcastReceiver() {
            @Override public void onReceive(Context context, Intent intent) {
                if (AudioManager.ACTION_AUDIO_BECOMING_NOISY.equals(intent.getAction())) {
                    refreshBtOutput();
                }
            }
        };
        IntentFilter nf = new IntentFilter(AudioManager.ACTION_AUDIO_BECOMING_NOISY);
        if (Build.VERSION.SDK_INT >= 33) registerReceiver(noisyReceiver, nf, Context.RECEIVER_NOT_EXPORTED);
        else registerReceiver(noisyReceiver, nf);
    }

    private void refreshBtOutput() {
        AudioDeviceInfo bt = BtAudioManager.get(this).activeBtAudioOutput();
        btOutput = bt;
        activeBtName = bt != null && bt.getProductName() != null ? bt.getProductName().toString() : (bt != null ? "Bluetooth Audio" : "");
        AudioTrack t = currentTrack;
        if (t != null && t.getState() == AudioTrack.STATE_INITIALIZED) {
            try {
                t.setPreferredDevice(bt);
            } catch (Exception ignored) { }
        }
        if (streaming) refreshNotification();
    }

    private void refreshNotification() {
        try {
            NotificationManager nm = getSystemService(NotificationManager.class);
            if (nm != null) nm.notify(NOTIF_ID, buildNote());
        } catch (Exception ignored) { }
    }

    private Notification buildNote() {
        String title = L.t("PC Audio Bridge");
        String body = !activeBtName.isEmpty()
                ? (L.t("Earbuds") + ": " + activeBtName)
                : (requireBt ? L.t("Waiting for Bluetooth earbuds…") : L.t("Playing on phone speaker"));
        PendingIntent open = PendingIntent.getActivity(
                this, 10,
                new Intent(this, AudioActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
                PendingIntent.FLAG_IMMUTABLE);
        PendingIntent stopPi = PendingIntent.getService(
                this, 11,
                new Intent(this, AudioRelayService.class).setAction(ACTION_STOP),
                PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
        Notification.Builder nb = new Notification.Builder(this, CHANNEL)
                .setContentTitle(title)
                .setContentText(body)
                .setSmallIcon(android.R.drawable.stat_sys_headset)
                .setContentIntent(open)
                .setOngoing(true)
                .addAction(new Notification.Action.Builder(null, L.t("Stop"), stopPi).build());
        if (mediaSession != null) {
            nb.setStyle(new Notification.MediaStyle().setMediaSession(mediaSession.getSessionToken()));
        }
        return nb.build();
    }

    @Override public int onStartCommand(Intent intent, int flags, int startId) {
        if (intent == null && BgPrefs.get(this, BgPrefs.KEY_USER_QUIT, false)) {
            stopSelf();
            return START_NOT_STICKY;
        }
        String act = intent == null ? ACTION_START : intent.getAction();
        if (ACTION_STOP.equals(act)) {
            shutdownServer();
            stopForeground(STOP_FOREGROUND_REMOVE);
            stopSelf();
            return START_NOT_STICKY;
        }
        int fgsType = Build.VERSION.SDK_INT >= 29 ? ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PLAYBACK : 0;
        if (!ServiceCompat.startForegroundSafe(this, NOTIF_ID, buildNote(), fgsType)) {
            return START_NOT_STICKY;
        }
        acquireLocks();
        ensureServerStarted();
        return START_NOT_STICKY;
    }

    private synchronized void ensureServerStarted() {
        if (serviceRunning) return;
        serviceRunning = true;
        streaming = true;
        framesPlayed = 0;
        bytesReceived = 0;
        acceptThread = new Thread(this::acceptLoop, "openbridge-audio-srv");
        acceptThread.start();
    }

    private void acceptLoop() {
        try (ServerSocket ss = new ServerSocket(AUDIO_PORT, 4, InetAddress.getByName("0.0.0.0"))) {
            serverSocket = ss;
            while (serviceRunning) {
                Socket client = ss.accept();
                handleClient(client);
            }
        } catch (Exception e) {
            if (serviceRunning) lastError = e.getMessage() == null ? e.getClass().getSimpleName() : e.getMessage();
        } finally {
            streaming = false;
            clientConnected = false;
        }
    }

    private void handleClient(Socket c) {
        activeClient = c;
        AudioTrack track = null;
        try (Socket sock = c) {
            sock.setTcpNoDelay(true);
            sock.setSoTimeout(8000);
            InputStream in = sock.getInputStream();
            OutputStream out = sock.getOutputStream();

            String line = readLine(in);
            if (line == null) return;
            JSONObject hello = new JSONObject(line);
            String tok = hello.optString("token", "");
            String mac = hello.optString("hmac", "");
            boolean useAead = hello.optBoolean("aead", false);
            int rate = hello.optInt("rate", streamRate);
            int ch = hello.optInt("channels", streamChannels);
            if (rate != 44100 && rate != 48000) rate = 48000;
            if (ch != 1 && ch != 2) ch = 2;

            RelayServer rs = RelayServer.get(this, null);
            byte[] key = rs.key();
            String expectedTok = activeToken;
            if (key == null || expectedTok == null || !expectedTok.equals(tok)) {
                out.write("{\"ok\":false,\"error\":\"unauthorized\"}\n".getBytes(StandardCharsets.UTF_8));
                out.flush();
                return;
            }
            String expectedMac = RelayServer.hex(RelayServer.hmac(key, "audio-v1|" + tok));
            if (!MessageDigest.isEqual(expectedMac.getBytes(StandardCharsets.US_ASCII), mac.getBytes(StandardCharsets.US_ASCII))) {
                out.write("{\"ok\":false,\"error\":\"bad mac\"}\n".getBytes(StandardCharsets.UTF_8));
                out.flush();
                return;
            }

            byte[] kenc = useAead ? Aead.kenc(key) : null;
            byte[] kmac = useAead ? Aead.kmac(key) : null;
            String rid = rs.relayId();

            int chMask = ch == 1 ? AudioFormat.CHANNEL_OUT_MONO : AudioFormat.CHANNEL_OUT_STEREO;
            int minBuf = AudioTrack.getMinBufferSize(rate, chMask, AudioFormat.ENCODING_PCM_16BIT);
            int bufBytes = Math.max(minBuf * 2, (rate * ch * 2) / 10); // ~100 ms buffer
            AudioTrack.Builder tb = new AudioTrack.Builder()
                    .setAudioAttributes(new AudioAttributes.Builder()
                            .setUsage(AudioAttributes.USAGE_MEDIA)
                            .setContentType(AudioAttributes.CONTENT_TYPE_MUSIC)
                            .build())
                    .setAudioFormat(new AudioFormat.Builder()
                            .setEncoding(AudioFormat.ENCODING_PCM_16BIT)
                            .setSampleRate(rate)
                            .setChannelMask(chMask)
                            .build())
                    .setTransferMode(AudioTrack.MODE_STREAM)
                    .setBufferSizeInBytes(bufBytes);
            if (Build.VERSION.SDK_INT >= 26) {
                tb.setPerformanceMode(AudioTrack.PERFORMANCE_MODE_LOW_LATENCY);
            }
            track = tb.build();
            currentTrack = track;
            refreshBtOutput();
            track.play();

            out.write("{\"ok\":true}\n".getBytes(StandardCharsets.UTF_8));
            out.flush();
            clientConnected = true;
            sock.setSoTimeout(5000);

            DataInputStream dis = new DataInputStream(in);
            long seq = 0;
            while (serviceRunning) {
                int len = dis.readInt();
                if (len <= 0 || len > 65536) break;
                byte[] frame = new byte[len];
                dis.readFully(frame);
                byte[] pcm = useAead
                        ? Aead.openBinary(kenc, kmac, Aead.VERSION + "|" + rid + "|audio|" + seq, frame)
                        : frame;
                seq++;
                bytesReceived += pcm.length;
                // Only play when BT earbuds are active (unless user explicitly allowed phone speaker)
                if (!requireBt || btOutput != null) {
                    track.write(pcm, 0, pcm.length, AudioTrack.WRITE_BLOCKING);
                    framesPlayed++;
                }
            }
        } catch (Exception e) {
            if (serviceRunning) lastError = e.getMessage() == null ? e.getClass().getSimpleName() : e.getMessage();
        } finally {
            if (activeClient == c) activeClient = null;
            clientConnected = false;
            currentTrack = null;
            if (track != null) {
                try { track.stop(); } catch (Exception ignored) { }
                try { track.release(); } catch (Exception ignored) { }
            }
        }
    }

    private static String readLine(InputStream in) throws Exception {
        ByteArrayOutputStream b = new ByteArrayOutputStream(256);
        int ch;
        while ((ch = in.read()) >= 0) {
            if (ch == '\n') break;
            if (ch != '\r') b.write(ch);
            if (b.size() > 4096) return null;
        }
        return b.size() == 0 ? null : new String(b.toByteArray(), StandardCharsets.UTF_8);
    }

    private synchronized void shutdownServer() {
        serviceRunning = false;
        streaming = false;
        clientConnected = false;
        Socket c = activeClient;
        activeClient = null;
        if (c != null) {
            try { c.close(); } catch (Exception ignored) { }
        }
        if (serverSocket != null) {
            try { serverSocket.close(); } catch (Exception ignored) { }
            serverSocket = null;
        }
        if (acceptThread != null) {
            acceptThread.interrupt();
            acceptThread = null;
        }
        AudioTrack t = currentTrack;
        currentTrack = null;
        if (t != null) {
            try { t.pause(); } catch (Exception ignored) { }
            try { t.flush(); } catch (Exception ignored) { }
            try { t.stop(); } catch (Exception ignored) { }
        }
        releaseLocks();
    }

    private void acquireLocks() {
        try {
            if (wakeLock == null) {
                PowerManager pm = (PowerManager) getSystemService(POWER_SERVICE);
                if (pm != null) {
                    wakeLock = pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "openbridge:audio");
                    wakeLock.setReferenceCounted(false);
                }
            }
            if (wakeLock != null && !wakeLock.isHeld()) wakeLock.acquire();
            if (wifiLock == null) {
                WifiManager wm = (WifiManager) getApplicationContext().getSystemService(WIFI_SERVICE);
                if (wm != null) {
                    int mode = Build.VERSION.SDK_INT >= 29
                            ? WifiManager.WIFI_MODE_FULL_LOW_LATENCY
                            : WifiManager.WIFI_MODE_FULL_HIGH_PERF;
                    wifiLock = wm.createWifiLock(mode, "openbridge:audio_wifi");
                    wifiLock.setReferenceCounted(false);
                }
            }
            if (wifiLock != null && !wifiLock.isHeld()) wifiLock.acquire();
        } catch (Exception ignored) { }
    }

    private void releaseLocks() {
        if (wifiLock != null && wifiLock.isHeld()) try { wifiLock.release(); } catch (Exception ignored) { }
        if (wakeLock != null && wakeLock.isHeld()) try { wakeLock.release(); } catch (Exception ignored) { }
    }

    @Override public IBinder onBind(Intent intent) { return null; }

    @Override public void onDestroy() {
        shutdownServer();
        if (audioManager != null && deviceCallback != null) {
            try { audioManager.unregisterAudioDeviceCallback(deviceCallback); } catch (Exception ignored) { }
        }
        if (noisyReceiver != null) {
            try { unregisterReceiver(noisyReceiver); } catch (Exception ignored) { }
        }
        if (mediaSession != null) {
            try { mediaSession.setActive(false); mediaSession.release(); } catch (Exception ignored) { }
        }
        streaming = false;
        clientConnected = false;
        activeToken = null;
        framesPlayed = 0;
        bytesReceived = 0;
        activeBtName = "";
        lastError = "";
        activeInstance = null;
        super.onDestroy();
    }
}
