package fr.openbridge.companion;

import android.app.Activity;
import android.app.AlertDialog;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageInfo;
import android.content.pm.PackageInstaller;
import android.content.pm.Signature;
import android.net.Uri;
import android.os.Build;
import android.provider.Settings;
import android.widget.Toast;

import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.SecureRandom;
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;

/** Phone-initiated Companion self-update: the paired PC serves a signed manifest + APK
 *  (HMAC with the relay key, same 120 s window/nonce shape as the voice fetch); the phone
 *  verifies the manifest signature, the APK SHA-256 and the signing-certificate pin
 *  (manifest cert == downloaded APK cert == installed cert), then installs through a
 *  PackageInstaller session with the system confirmation. Nothing downloads or installs
 *  without the owner's tap; a PC that cannot be reached stays silent (Diag log only),
 *  except for a manual check from Settings, which toasts. */
final class SelfUpdater {
    private static final String PREFS = "openbridge-update";
    private static final long CHECK_INTERVAL_MS = 6L * 3600 * 1000;
    private static final int MAX_APK_BYTES = 50 * 1024 * 1024;
    private static volatile boolean running;

    private SelfUpdater() { }

    /** Throttled check (6 h) meant for onResume: silent unless an update prompt applies. */
    static void maybeCheck(Activity act, RelayServer relay) {
        if (act == null || relay == null || running) return;
        SharedPreferences p = act.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        if (System.currentTimeMillis() - p.getLong("last_check_ms", 0L) < CHECK_INTERVAL_MS) return;
        checkNow(act, relay, false);
    }

    static void checkNow(Activity act, RelayServer relay, boolean manual) {
        if (act == null || relay == null || running) return;
        running = true;
        new Thread(() -> {
            try { run(act, relay, manual); } finally { running = false; }
        }, "openbridge-updater").start();
    }

    private static void run(Activity act, RelayServer relay, boolean manual) {
        SharedPreferences p = act.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        p.edit().putLong("last_check_ms", System.currentTimeMillis()).apply();
        String base = relay.pcBaseUrl();
        byte[] key = relay.key();
        if (key == null) {
            Diag.log("update: no relay key (not paired)");
            if (manual) toast(act, L.t("PC unreachable"));
            return;
        }
        if (base == null || base.isEmpty()) base = relay.pcIpFallbackBase();
        if (base == null || base.isEmpty()) {
            // Nothing was ever sent: say so honestly instead of claiming the PC is down —
            // the PC reaches this phone by itself once the pairing re-enrolls (<= 1 tick).
            Diag.log("update: pc never contacted this phone yet");
            if (manual) toast(act, L.t("PC not connected yet"));
            return;
        }
        JSONObject m = fetchManifest(base, relay.relayId(), key);
        if (m == null) {
            Diag.log("update: manifest fetch failed");
            if (manual) toast(act, L.t("PC unreachable"));
            return;
        }
        long remote = m.optLong("version_code", 0);
        if (remote <= localVersionCode(act)) {
            Diag.log("update: up to date (" + remote + ")");
            if (manual) toast(act, L.t("Companion is up to date"));
            return;
        }
        String versionName = m.optString("version_name", "");
        act.runOnUiThread(() -> prompt(act, relay, m, versionName));
    }

    private static void prompt(Activity act, RelayServer relay, JSONObject m, String versionName) {
        if (act.isFinishing() || (Build.VERSION.SDK_INT >= 17 && act.isDestroyed())) return;
        new AlertDialog.Builder(act)
            .setTitle(L.t("Update available"))
            .setMessage(L.t("Companion") + " " + versionName + " " + L.t("is available. Install it now?"))
            .setPositiveButton(L.t("Install update"), (d, w) ->
                new Thread(() -> downloadAndInstall(act, relay, m), "openbridge-updater-install").start())
            .setNegativeButton(L.t("Later"), null)
            .show();
    }

    private static JSONObject fetchManifest(String base, String rid, byte[] key) {
        try {
            long ts = System.currentTimeMillis() / 1000;
            String nonce = hex16();
            String sig = hex(hmac(key, "manifest-v1|" + rid + "|" + ts + "|" + nonce));
            String url = base + "/manifest?relay=" + enc(rid) + "&ts=" + ts + "&nonce=" + nonce + "&sig=" + sig;
            byte[] body = httpGet(url, 64 * 1024);
            if (body == null) return null;
            JSONObject m = new JSONObject(new String(body, StandardCharsets.UTF_8));
            long vc = m.optLong("version_code", 0);
            long bytes = m.optLong("bytes", 0);
            long mts = m.optLong("ts", 0);
            String sha = m.optString("sha256", "");
            String cert = m.optString("cert_sha256", "");
            String msig = m.optString("sig", "");
            if (vc <= 0 || bytes <= 0 || bytes > MAX_APK_BYTES
                    || !sha.matches("[0-9a-f]{64}") || !cert.matches("[0-9a-f]{64}") || msig.isEmpty()) {
                Diag.log("update: manifest fields out of bounds");
                return null;
            }
            String expect = hex(hmac(key, "update-v1|" + vc + "|" + sha + "|" + bytes + "|" + cert + "|" + mts));
            if (!MessageDigest.isEqual(expect.getBytes(StandardCharsets.UTF_8),
                    msig.getBytes(StandardCharsets.UTF_8))) {
                Diag.log("update: manifest signature mismatch");
                return null;
            }
            return m;
        } catch (Exception e) {
            Diag.log("update: manifest error " + e);
            return null;
        }
    }

    private static void downloadAndInstall(Activity act, RelayServer relay, JSONObject m) {
        try {
            String base = relay.pcBaseUrl();
            if (base == null || base.isEmpty()) base = relay.pcIpFallbackBase();
            byte[] key = relay.key();
            if (base == null || base.isEmpty() || key == null) return;
            long ts = System.currentTimeMillis() / 1000;
            String nonce = hex16();
            String sig = hex(hmac(key, "apk-v1|" + ts + "|" + nonce));
            String url = base + "/apk?relay=" + enc(relay.relayId()) + "&ts=" + ts
                    + "&nonce=" + nonce + "&sig=" + sig;
            byte[] apk = httpGet(url, MAX_APK_BYTES + 1);
            long wantBytes = m.optLong("bytes", 0);
            String wantSha = m.optString("sha256", "");
            if (apk == null || apk.length != wantBytes) {
                Diag.log("update: apk size mismatch");
                toast(act, L.t("Update failed"));
                return;
            }
            String gotSha = sha256Hex(apk);
            if (!MessageDigest.isEqual(gotSha.getBytes(StandardCharsets.UTF_8),
                    wantSha.getBytes(StandardCharsets.UTF_8))) {
                Diag.log("update: apk sha256 mismatch");
                toast(act, L.t("Update failed"));
                return;
            }
            File f = new File(act.getCacheDir(), "update-" + m.optLong("version_code", 0) + ".apk");
            try (FileOutputStream out = new FileOutputStream(f)) {
                out.write(apk);
            }
            if (!certPinOk(act, f, m.optString("cert_sha256", ""))) {
                f.delete();
                Diag.log("update: certificate pin mismatch");
                toast(act, L.t("Update failed"));
                return;
            }
            if (!act.getPackageManager().canRequestPackageInstalls()) {
                Intent i = new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                        Uri.parse("package:" + act.getPackageName()));
                i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                act.startActivity(i);
                Diag.log("update: install permission needed, settings opened");
                return;
            }
            installApk(act, f);
        } catch (Exception e) {
            Diag.log("update: install error " + e);
            toast(act, L.t("Update failed"));
        }
    }

    private static boolean certPinOk(Context c, File apk, String wantCert) {
        try {
            // Android 8.0/8.1 has no GET_SIGNING_CERTIFICATES and fills pi.signatures only when GET_SIGNATURES is asked.
            int flags = Build.VERSION.SDK_INT >= 28
                    ? android.content.pm.PackageManager.GET_SIGNING_CERTIFICATES
                    : android.content.pm.PackageManager.GET_SIGNATURES;
            PackageInfo archive = c.getPackageManager().getPackageArchiveInfo(apk.getAbsolutePath(), flags);
            PackageInfo installed = c.getPackageManager().getPackageInfo(c.getPackageName(), flags);
            String archiveCert = signerSha256(archive);
            String installedCert = signerSha256(installed);
            boolean ok = wantCert.equals(archiveCert) && wantCert.equals(installedCert);
            if (!ok) {
                Diag.log("update: cert pin archive=" + archiveCert + " installed=" + installedCert);
            }
            return ok;
        } catch (Exception e) {
            Diag.log("update: cert check error " + e);
            return false;
        }
    }

    private static String signerSha256(PackageInfo pi) throws Exception {
        if (pi == null) return "";
        Signature[] sigs;
        if (Build.VERSION.SDK_INT >= 28 && pi.signingInfo != null) {
            sigs = pi.signingInfo.getApkContentsSigners();
        } else {
            sigs = pi.signatures;
        }
        if (sigs == null || sigs.length == 0) return "";
        return sha256Hex(sigs[0].toByteArray());
    }

    private static void installApk(Context c, File f) throws Exception {
        PackageInstaller installer = c.getPackageManager().getPackageInstaller();
        PackageInstaller.SessionParams params = new PackageInstaller.SessionParams(
                PackageInstaller.SessionParams.MODE_FULL_INSTALL);
        params.setAppPackageName(c.getPackageName());
        int sid = installer.createSession(params);
        try (PackageInstaller.Session session = installer.openSession(sid);
             FileInputStream in = new FileInputStream(f)) {
            try (OutputStream out = session.openWrite("update.apk", 0, f.length())) {
                byte[] buf = new byte[65536];
                int n;
                while ((n = in.read(buf)) > 0) {
                    out.write(buf, 0, n);
                }
                session.fsync(out);
            }
            Intent intent = new Intent(c, UpdateInstallReceiver.class);
            int flags = PendingIntent.FLAG_UPDATE_CURRENT;
            if (Build.VERSION.SDK_INT >= 31) flags |= PendingIntent.FLAG_MUTABLE;
            PendingIntent pi = PendingIntent.getBroadcast(c, 0, intent, flags);
            session.commit(pi.getIntentSender());
        }
        Diag.log("update: install session committed");
    }

    private static byte[] httpGet(String url, int cap) {
        HttpURLConnection conn = null;
        try {
            conn = (HttpURLConnection) new URL(url).openConnection();
            conn.setConnectTimeout(5000);
            conn.setReadTimeout(30000);
            conn.setInstanceFollowRedirects(false);
            if (conn.getResponseCode() != 200) return null;
            try (InputStream in = conn.getInputStream();
                 ByteArrayOutputStream out = new ByteArrayOutputStream()) {
                byte[] buf = new byte[65536];
                int n;
                while ((n = in.read(buf)) > 0) {
                    if (out.size() + n > cap) return null;
                    out.write(buf, 0, n);
                }
                return out.toByteArray();
            }
        } catch (Exception e) {
            Diag.log("update: http error " + e);
            return null;
        } finally {
            if (conn != null) conn.disconnect();
        }
    }

    private static long localVersionCode(Context c) {
        try {
            PackageInfo pi = c.getPackageManager().getPackageInfo(c.getPackageName(), 0);
            return Build.VERSION.SDK_INT >= 28 ? pi.getLongVersionCode() : pi.versionCode;
        } catch (Exception e) {
            return 0;
        }
    }

    private static void toast(Activity act, String text) {
        act.runOnUiThread(() -> {
            if (!act.isFinishing() && !(Build.VERSION.SDK_INT >= 17 && act.isDestroyed())) {
                Toast.makeText(act, text, Toast.LENGTH_LONG).show();
            }
        });
    }

    private static byte[] hmac(byte[] key, String text) throws Exception {
        Mac mac = Mac.getInstance("HmacSHA256");
        mac.init(new SecretKeySpec(key, "HmacSHA256"));
        return mac.doFinal(text.getBytes(StandardCharsets.UTF_8));
    }

    private static String sha256Hex(byte[] data) throws Exception {
        return hex(MessageDigest.getInstance("SHA-256").digest(data));
    }

    private static String hex(byte[] data) {
        StringBuilder sb = new StringBuilder(data.length * 2);
        for (byte b : data) {
            sb.append(Character.forDigit((b >> 4) & 0xF, 16));
            sb.append(Character.forDigit(b & 0xF, 16));
        }
        return sb.toString();
    }

    private static String hex16() {
        byte[] b = new byte[8];
        new SecureRandom().nextBytes(b);
        return hex(b);
    }

    private static String enc(String s) throws Exception {
        return URLEncoder.encode(s, "UTF-8");
    }
}
