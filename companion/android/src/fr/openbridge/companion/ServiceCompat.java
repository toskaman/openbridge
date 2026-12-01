package fr.openbridge.companion;

import android.app.Notification;
import android.app.Service;
import android.os.Build;
import android.util.Log;

final class ServiceCompat {
    static boolean tryStartForeground(Service s, int id, Notification n, int fgsType) {
        try {
            if (Build.VERSION.SDK_INT >= 29) {
                s.startForeground(id, n, fgsType);
            } else {
                s.startForeground(id, n);
            }
            return true;
        } catch (IllegalStateException | SecurityException e) {
            Log.w(s.getClass().getSimpleName(), "startForeground rejected (type=" + fgsType + "): " + e.getMessage());
            return false;
        }
    }

    static boolean startForegroundSafe(Service s, int id, Notification n, int fgsType) {
        if (tryStartForeground(s, id, n, fgsType)) return true;
        s.stopSelf();
        return false;
    }
}
