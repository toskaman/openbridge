package fr.openbridge.companion;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.util.Log;

public final class BootReceiver extends BroadcastReceiver {
    private static final String TAG = "BootReceiver";

    @Override
    public void onReceive(Context context, Intent intent) {
        String action = intent != null ? intent.getAction() : null;
        if (!Intent.ACTION_BOOT_COMPLETED.equals(action)
                && !Intent.ACTION_MY_PACKAGE_REPLACED.equals(action)) {
            return;
        }
        Context app = context.getApplicationContext();
        if (BgPrefs.get(app, BgPrefs.KEY_USER_QUIT, false)) {
            return;
        }
        NotifListener.requestRebindIfEnabled(app);
        if (BgPrefs.get(app, BgPrefs.KEY_RELAY, false)) {
            startFgsSafe(app, RelayService.class);
        }
        if (BgPrefs.get(app, BgPrefs.KEY_REMOTE, false)) {
            startFgsSafe(app, GlassesRemoteService.class);
        }
    }

    static void startFgsSafe(Context app, Class<?> serviceClass) {
        try {
            app.startForegroundService(new Intent(app, serviceClass));
        } catch (IllegalStateException | SecurityException e) {
            // Covers ForegroundServiceStartNotAllowedException (API 31+) without NoClassDefFoundError on API 26-30.
            Log.w(TAG, "Cannot start " + serviceClass.getSimpleName() + " from background: " + e.getMessage());
        }
    }
}
