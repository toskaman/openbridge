package fr.openbridge.companion;

import android.app.Activity;
import android.content.Context;
import android.view.WindowManager;

/** Station mode (desk display): an opt-in toggle that keeps the tablet awake while the app is visible. */
final class StationMode {
    private static final String PREF = "station_mode";

    private StationMode() { }

    static boolean on(Context c) {
        return c.getSharedPreferences(Themes.PREFS, Context.MODE_PRIVATE).getBoolean(PREF, false);
    }

    static void set(Context c, boolean on) {
        c.getSharedPreferences(Themes.PREFS, Context.MODE_PRIVATE).edit().putBoolean(PREF, on).apply();
    }

    /** Apply/remove FLAG_KEEP_SCREEN_ON for the current pref. Call in onResume(); clear in onPause(). */
    static void apply(Activity a) {
        if (on(a)) a.getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        else a.getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
    }

    static void clear(Activity a) {
        a.getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
    }
}
