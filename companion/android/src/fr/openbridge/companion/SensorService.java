package fr.openbridge.companion;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.os.Build;
import android.os.IBinder;

/** Keeps the phone's sensors (GPS, compass, sport sensors) running for the glasses while the app is in the
 *  background, with a visible notification. Started and stopped only by the owner (Sensors page). */
public class SensorService extends Service {
    static final String CHANNEL = "phone_sensors";
    static final int NOTIF_ID = 43;
    private static volatile boolean running;

    static boolean running() { return running; }
    static void start(Context c) { c.startForegroundService(new Intent(c, SensorService.class)); }
    static void stop(Context c) { c.stopService(new Intent(c, SensorService.class)); }

    @Override public int onStartCommand(Intent intent, int flags, int startId) {
        if (intent == null && BgPrefs.get(this, BgPrefs.KEY_USER_QUIT, false)) {
            stopSelf();
            return START_NOT_STICKY;
        }
        L.init(this);
        NotificationManager nm = getSystemService(NotificationManager.class);
        if (nm != null) nm.createNotificationChannel(new NotificationChannel(CHANNEL, L.t("Phone sensors"), NotificationManager.IMPORTANCE_LOW));
        int small = getResources().getIdentifier("ic_glasses", "drawable", getPackageName());
        Notification n = new Notification.Builder(this, CHANNEL)
                .setSmallIcon(small != 0 ? small : android.R.drawable.ic_menu_mylocation)
                .setContentTitle(L.t("Phone sensors on"))
                .setContentText(L.t("GPS, compass and sport sensors for your glasses"))
                .setContentIntent(PendingIntent.getActivity(this, 2, new Intent(this, SensorsActivity.class), PendingIntent.FLAG_IMMUTABLE))
                .setOngoing(true).build();
        int type = ServiceInfo.FOREGROUND_SERVICE_TYPE_CONNECTED_DEVICE;
        if (PhoneSensors.get(this).locationPermission()) type |= ServiceInfo.FOREGROUND_SERVICE_TYPE_LOCATION;
        boolean degradedGps = false;
        if (!ServiceCompat.tryStartForeground(this, NOTIF_ID, n, type)) {
            if ((type & ServiceInfo.FOREGROUND_SERVICE_TYPE_LOCATION) == 0
                    || !ServiceCompat.tryStartForeground(this, NOTIF_ID, n,
                        ServiceInfo.FOREGROUND_SERVICE_TYPE_CONNECTED_DEVICE)) {
                stopSelf();
                return START_NOT_STICKY;
            }
            // API 34 background restart without background-location: run without GPS.
            degradedGps = true;
        }
        acquireWakeLock();
        PhoneSensors.get(this).start(!degradedGps);
        running = true;
        return START_STICKY;
    }


    private android.os.PowerManager.WakeLock wakeLock;

    private void acquireWakeLock() {
        if (wakeLock == null) {
            android.os.PowerManager pm = (android.os.PowerManager) getSystemService(POWER_SERVICE);
            if (pm != null) {
                wakeLock = pm.newWakeLock(android.os.PowerManager.PARTIAL_WAKE_LOCK, "openbridge:sensor");
                wakeLock.setReferenceCounted(false);
            }
        }
        if (wakeLock != null && !wakeLock.isHeld()) {
            wakeLock.acquire();
        }
    }

    private void releaseWakeLock() {
        if (wakeLock != null && wakeLock.isHeld()) {
            try { wakeLock.release(); } catch (RuntimeException ignored) {}
        }
    }

    @Override public IBinder onBind(Intent i) { return null; }

    @Override public void onDestroy() {
        releaseWakeLock();
        running = false;
        PhoneSensors.get(this).stop();
        super.onDestroy();
    }
}
