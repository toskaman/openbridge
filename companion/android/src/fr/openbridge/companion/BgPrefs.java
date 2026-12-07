package fr.openbridge.companion;

import android.content.Context;
import android.content.SharedPreferences;

final class BgPrefs {
    private static final String FILE = "ob_bg_state";
    static final String KEY_RELAY = "want_relay";
    static final String KEY_REMOTE = "want_remote";
    static final String KEY_RELAY_AWAKE = "relay_keep_awake";
    static final String KEY_USER_QUIT = "user_quit";
    static final String KEY_EVER_PAIRED = "ever_paired";
    static final String KEY_DIRECT_SYNC = "direct_sync";

    private static SharedPreferences prefs(Context c) {
        return c.getApplicationContext().getSharedPreferences(FILE, Context.MODE_PRIVATE);
    }

    static boolean get(Context c, String key, boolean def) {
        return prefs(c).getBoolean(key, def);
    }

    static void set(Context c, String key, boolean val) {
        prefs(c).edit().putBoolean(key, val).apply();
    }

    static void setSync(Context c, String key, boolean val) {
        prefs(c).edit().putBoolean(key, val).commit();
    }
}
