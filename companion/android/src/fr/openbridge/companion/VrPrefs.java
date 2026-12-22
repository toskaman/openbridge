package fr.openbridge.companion;

import android.content.Context;
import android.content.SharedPreferences;
import android.os.Build;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.util.Locale;
import java.util.UUID;

/** Persistent consent and identity state for OpenBridge VR screen sharing and touch control.
 *  All permissions default to OFF and can be revoked synchronously at any time. */
public final class VrPrefs {
    public static final String PREFS = "ob_vr";
    public static final int DEFAULT_PORT = 18792;

    private static final String KEY_AUTHORIZED = "vr_authorized";
    private static final String KEY_INPUT_ALLOWED = "vr_input_allowed";
    private static final String KEY_TOKEN = "vr_token";
    private static final String KEY_DEVICE_ID = "device_id";
    private static final String KEY_DEVICE_NAME = "device_name";
    private static final String KEY_PORT = "vr_port";

    private static final char[] HEX = "0123456789abcdef".toCharArray();
    private static final Object LOCK = new Object();

    private VrPrefs() { }

    private static SharedPreferences prefs(Context ctx) {
        return ctx.getApplicationContext().getSharedPreferences(PREFS, Context.MODE_PRIVATE);
    }

    /** True only when the owner explicitly authorized VR screen sharing for the current session. */
    public static boolean isAuthorized(Context ctx) {
        return prefs(ctx).getBoolean(KEY_AUTHORIZED, false);
    }

    /** Updates VR authorization synchronously. Setting false also revokes touch control and clears cached frames. */
    public static void setAuthorized(Context ctx, boolean authorized) {
        if (!authorized) {
            revoke(ctx);
            return;
        }
        prefs(ctx).edit().putBoolean(KEY_AUTHORIZED, true).commit();
    }

    /** True only when both VR sharing AND remote touch input are explicitly authorized. */
    public static boolean isInputAllowed(Context ctx) {
        SharedPreferences p = prefs(ctx);
        return p.getBoolean(KEY_AUTHORIZED, false) && p.getBoolean(KEY_INPUT_ALLOWED, false);
    }

    /** Enables or disables remote touch control (only effective while vr_authorized is true). */
    public static void setInputAllowed(Context ctx, boolean allowed) {
        SharedPreferences p = prefs(ctx);
        boolean effective = allowed && p.getBoolean(KEY_AUTHORIZED, false);
        p.edit().putBoolean(KEY_INPUT_ALLOWED, effective).commit();
    }

    /** Immediately revokes both VR viewing and touch control and purges any buffered screen frame. */
    public static void revoke(Context ctx) {
        prefs(ctx).edit()
                .putBoolean(KEY_AUTHORIZED, false)
                .putBoolean(KEY_INPUT_ALLOWED, false)
                .commit();
        VrHttpServer.clearFrame();
    }

    /** Returns the VR authentication token, generating a 32-char random hex token on first access. */
    public static String token(Context ctx) {
        SharedPreferences p = prefs(ctx);
        if (p.contains(KEY_TOKEN)) {
            return p.getString(KEY_TOKEN, "");
        }
        synchronized (LOCK) {
            if (p.contains(KEY_TOKEN)) {
                return p.getString(KEY_TOKEN, "");
            }
            String generated = randomHex32();
            p.edit().putString(KEY_TOKEN, generated).commit();
            return generated;
        }
    }

    /** Sets a custom token (empty string disables token enforcement if explicitly desired). */
    public static void setToken(Context ctx, String token) {
        prefs(ctx).edit().putString(KEY_TOKEN, token == null ? "" : token.trim()).commit();
    }

    /** Generates and saves a fresh 32-character random hex token. */
    public static String regenerateToken(Context ctx) {
        String fresh = randomHex32();
        prefs(ctx).edit().putString(KEY_TOKEN, fresh).commit();
        return fresh;
    }

    /** Constant-time token check. If no token is configured (empty), returns true. */
    public static boolean verifyToken(Context ctx, String provided) {
        String expected = token(ctx);
        if (expected == null || expected.isEmpty()) {
            return true;
        }
        if (provided == null || provided.isEmpty()) {
            return false;
        }
        byte[] a = expected.getBytes(StandardCharsets.UTF_8);
        byte[] b = provided.trim().getBytes(StandardCharsets.UTF_8);
        return MessageDigest.isEqual(a, b);
    }

    /** Stable UUID identifying this phone to OpenBridgeVR. */
    public static String deviceId(Context ctx) {
        SharedPreferences p = prefs(ctx);
        String existing = p.getString(KEY_DEVICE_ID, null);
        if (existing != null && !existing.isEmpty()) {
            return existing;
        }
        synchronized (LOCK) {
            existing = p.getString(KEY_DEVICE_ID, null);
            if (existing != null && !existing.isEmpty()) {
                return existing;
            }
            String id = UUID.randomUUID().toString();
            p.edit().putString(KEY_DEVICE_ID, id).commit();
            return id;
        }
    }

    /** Human-readable phone name (defaults to manufacturer + model). */
    public static String deviceName(Context ctx) {
        SharedPreferences p = prefs(ctx);
        String saved = p.getString(KEY_DEVICE_NAME, null);
        if (saved != null && !saved.trim().isEmpty()) {
            return saved.trim();
        }
        String fallback = defaultDeviceName();
        p.edit().putString(KEY_DEVICE_NAME, fallback).apply();
        return fallback;
    }

    public static void setDeviceName(Context ctx, String name) {
        String clean = (name == null || name.trim().isEmpty()) ? defaultDeviceName() : name.trim();
        prefs(ctx).edit().putString(KEY_DEVICE_NAME, clean).apply();
    }

    /** TCP port for the dedicated VR HTTP micro-server (default 18792). */
    public static int port(Context ctx) {
        int port = prefs(ctx).getInt(KEY_PORT, DEFAULT_PORT);
        return (port >= 1024 && port <= 65535) ? port : DEFAULT_PORT;
    }

    public static void setPort(Context ctx, int port) {
        int safe = (port >= 1024 && port <= 65535) ? port : DEFAULT_PORT;
        prefs(ctx).edit().putInt(KEY_PORT, safe).apply();
    }

    private static String defaultDeviceName() {
        String mfr = Build.MANUFACTURER == null ? "" : Build.MANUFACTURER.trim();
        String model = Build.MODEL == null ? "" : Build.MODEL.trim();
        if (mfr.isEmpty() && model.isEmpty()) return "Android Phone";
        if (mfr.isEmpty()) return model;
        if (model.isEmpty()) return mfr;
        if (model.toLowerCase(Locale.ROOT).startsWith(mfr.toLowerCase(Locale.ROOT))) {
            return model;
        }
        return mfr + " " + model;
    }

    private static String randomHex32() {
        byte[] bytes = new byte[16];
        new SecureRandom().nextBytes(bytes);
        char[] out = new char[32];
        for (int i = 0; i < bytes.length; i++) {
            int v = bytes[i] & 0xFF;
            out[i * 2] = HEX[v >>> 4];
            out[i * 2 + 1] = HEX[v & 0x0F];
        }
        return new String(out);
    }
}
