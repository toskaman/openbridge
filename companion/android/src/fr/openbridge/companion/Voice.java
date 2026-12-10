package fr.openbridge.companion;

import android.content.Context;
import android.content.SharedPreferences;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.speech.tts.TextToSpeech;

import java.util.Locale;

/**
 * Spoken alert sentences for the air quality monitor.
 *
 * The PC decides when a sentence must be said (PM2.5 above 500 µg/m³, CO2 above 1500 ppm, CO2 at 1800 ppm or
 * more) and sends it over the signed Companion channel. This phone speaks it with the Android engine already
 * installed, using the volume and the switch kept here. Nothing is recorded and nothing is sent back.
 */
final class Voice {
    private static final String PREFS = "air";
    private static final String KEY_ENABLED = "voice_alerts";
    private static final String KEY_VOLUME = "voice_volume";
    private static final String KEY_LANG = "voice_lang";
    static final String LANG_AUTO = "auto";
    static final int MAX_TEXT = 500;

    private static TextToSpeech engine;
    private static boolean ready;
    private static String pending;
    private static String pendingLang;

    private Voice() {
    }

    private static SharedPreferences prefs(Context c) {
        return c.getApplicationContext().getSharedPreferences(PREFS, Context.MODE_PRIVATE);
    }

    /** On by default: an air quality alert is a safety message, so the owner opts out, not in. */
    static boolean enabled(Context c) {
        return prefs(c).getBoolean(KEY_ENABLED, true);
    }

    static void setEnabled(Context c, boolean on) {
        prefs(c).edit().putBoolean(KEY_ENABLED, on).apply();
        if (!on) stop();
    }

    /** 0..100, 80 by default. */
    static int volume(Context c) {
        return Math.max(0, Math.min(100, prefs(c).getInt(KEY_VOLUME, 80)));
    }

    static void setVolume(Context c, int percent) {
        prefs(c).edit().putInt(KEY_VOLUME, Math.max(0, Math.min(100, percent))).apply();
    }

    /** "auto", "fr" or "en". Auto follows the phone language, which also picks the sentence the PC sends. */
    static String lang(Context c) {
        String v = prefs(c).getString(KEY_LANG, LANG_AUTO);
        return "fr".equals(v) || "en".equals(v) ? v : LANG_AUTO;
    }

    static void setLang(Context c, String value) {
        String v = "fr".equals(value) || "en".equals(value) ? value : LANG_AUTO;
        prefs(c).edit().putString(KEY_LANG, v).apply();
    }

    /** Language actually used for speech and for the sentence requested from the PC. */
    static String resolvedLang(Context c) {
        String v = lang(c);
        if (!LANG_AUTO.equals(v)) return v;
        return "fr".equals(Locale.getDefault().getLanguage()) ? "fr" : "en";
    }

    static synchronized void init(Context c) {
        if (engine != null || c == null) return;
        final Context app = c.getApplicationContext();
        if (Looper.myLooper() != Looper.getMainLooper()) {
            // A relay command arrives on a worker thread; the engine is created on the main thread, then it
            // speaks the sentence that was queued meanwhile.
            new Handler(Looper.getMainLooper()).post(() -> init(app));
            return;
        }
        try {
            engine = new TextToSpeech(app, status -> {
                if (status != TextToSpeech.SUCCESS) {
                    synchronized (Voice.class) { engine = null; ready = false; pending = null; }
                    return;
                }
                synchronized (Voice.class) {
                    ready = true;
                    if (pending != null) {
                        String text = pending, language = pendingLang;
                        pending = null;
                        pendingLang = null;
                        speakLocked(app, text, language);
                    }
                }
            });
        } catch (Exception e) {
            engine = null;
            ready = false;
        }
    }

    /** Speak an alert sentence from the PC. Silent when the owner switched the voice off. */
    static void say(Context c, String text, String language) {
        if (c == null || text == null || text.trim().isEmpty()) return;
        if (!enabled(c)) return;
        sayNow(c, text, language);
    }

    /** Speak now regardless of the on/off switch: used by the Settings test button. */
    static void sayNow(Context c, String text, String language) {
        if (c == null || text == null || text.trim().isEmpty()) return;
        Context app = c.getApplicationContext();
        init(app);
        synchronized (Voice.class) {
            if (!ready) {
                pending = text.length() > MAX_TEXT ? text.substring(0, MAX_TEXT) : text;
                pendingLang = language;
                return;
            }
            speakLocked(app, text.length() > MAX_TEXT ? text.substring(0, MAX_TEXT) : text, language);
        }
    }

    private static void speakLocked(Context c, String text, String language) {
        if (engine == null) return;
        Locale locale = "fr".equals(language) ? Locale.FRANCE : Locale.US;
        int status = engine.setLanguage(locale);
        if (status == TextToSpeech.LANG_MISSING_DATA || status == TextToSpeech.LANG_NOT_SUPPORTED) {
            engine.setLanguage(Locale.getDefault());     // the phone's engine has no voice for that language
        }
        int volume = volume(c);
        if (volume <= 0) return;
        Bundle params = new Bundle();
        params.putFloat(TextToSpeech.Engine.KEY_PARAM_VOLUME, volume / 100f);
        try {
            engine.speak(text, TextToSpeech.QUEUE_FLUSH, params, "ob-air");
        } catch (Exception ignored) {
            // no engine on this phone: the PC page still speaks and the sentence stays on screen
        }
    }

    static synchronized void stop() {
        if (engine != null) {
            try { engine.stop(); } catch (Exception ignored) { }
        }
        pending = null;
        pendingLang = null;
    }

    static synchronized void shutdown() {
        if (engine != null) {
            try { engine.shutdown(); } catch (Exception ignored) { }
        }
        engine = null;
        ready = false;
    }
}
