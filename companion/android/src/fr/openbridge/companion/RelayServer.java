package fr.openbridge.companion;

import android.annotation.SuppressLint;
import android.bluetooth.BluetoothAdapter;
import android.bluetooth.BluetoothManager;
import android.bluetooth.le.BluetoothLeScanner;
import android.bluetooth.le.ScanCallback;
import android.bluetooth.le.ScanResult;
import android.bluetooth.le.ScanSettings;
import android.content.Context;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.net.nsd.NsdManager;
import android.net.nsd.NsdServiceInfo;
import android.os.Build;
import android.os.Looper;
import android.os.ParcelUuid;
import android.os.SystemClock;
import android.util.SparseArray;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.util.LinkedHashMap;
import java.util.Map;
import javax.crypto.Mac;
import javax.crypto.SecretKeyFactory;
import javax.crypto.spec.PBEKeySpec;
import javax.crypto.spec.SecretKeySpec;
import org.json.JSONArray;
import org.json.JSONObject;

/** OpenBridge relay protocol v1, relay side. Closed operation set, HMAC-SHA256, nonce + expiry, bounded BLE scans. */
final class RelayServer {
    static final String PROTOCOL = "openbridge-relay/1";
    static final int PORT = 47800;
    static final int MAX_SCAN_SECONDS = 15;
    static final int MAX_OBSERVATIONS = 200;
    private static final int MAX_BODY = 16384;

    interface Ui { void status(String text); void code(String code); default void controls(JSONArray c) { } default void result(String text) { } default void result(String text, boolean ok) { result(text); } default void nsd(boolean ok, int err) { } default void commandResult(String text) { } default void scan(boolean waiting) { } default void commandResult(String text, boolean voice) { commandResult(text); }
        /** Live data flow for the UI: out = this device -> PC. label = operation, bytes = payload size. */
        default void flow(boolean out, String label, int bytes) { }
        /** Owner switched an optional module (Oracle...) on or off from the PC. */
        default void modulesChanged() { }
        /** PC says a Companion update is available (pc_base_url just stored): check now. */
        default void updateInfo() { }
        /** Glasses link state changed (READY shows the navigation buttons). */
        default void glassesState(String state) { }
        /** Fresh device cards arrived (set_cards): embedded rows/widgets refresh now, no polling. */
        default void cardsChanged() { }
        /** Layout v3: the PC changed what this screen may add in its own editor. */
        default void paletteChanged() { } }
    interface OracleListener { void onOracleResult(String text); }
    private volatile OracleListener oracleListener;
    void setOracleListener(OracleListener l) { this.oracleListener = l; }
    static final int MAX_CONTROLS = 12, MAX_QUEUE = 16;
    /** Layout v3 (capability "controls_v3"): pages, sections, look, switches, sliders, up to 32 entries. */
    static final int MAX_CONTROLS_V3 = 32, MAX_PALETTE = 48;
    static final String LAYOUT_EDIT_TOKEN = "__layout_edit__:";
    static final java.util.Set<String> ICONS = new java.util.HashSet<>(java.util.Arrays.asList("power", "play", "pause", "stop", "home",
            "back", "up", "down", "left", "right", "plus", "minus", "volume", "mute", "light", "fan", "clean", "dock", "search", "tv",
            "app", "star", "bolt", "glasses", "info", "moon", "sun", "lock", "bell", "web"));
    static final java.util.Set<String> COLORS = new java.util.HashSet<>(java.util.Arrays.asList("cyan", "violet", "green", "amber", "red", "blue", "grey"));
    static final int MAX_COMMANDS = 8, MAX_COMMAND_TEXT = 500;
    /** Typed orders, wake transcripts and clip references. The PC enforces per-origin permissions. */
    private final java.util.ArrayDeque<JSONObject> commands = new java.util.ArrayDeque<>();
    private final java.util.Set<String> pendingCommands = new java.util.HashSet<>();
    /** Voice clips: raw PCM16 mono 16 kHz, at most 15 s (480 000 bytes), at most 3 held. Dropped when the PC reports. */
    static final int VOICE_MAX_BYTES = 480000, MAX_CLIPS = 3;
    private final Map<String, byte[]> clips = new LinkedHashMap<>();
    private final Map<String, String> clipRequest = new java.util.HashMap<>();   // clip_id -> request_id
    private final java.util.Set<String> voiceRequests = new java.util.HashSet<>();
    /** Owner-authorized controls pushed by the paired PC (label + id only; the PC keeps skill, target and params). */
    private JSONArray controls = new JSONArray();
    private boolean controlsLoaded;
    private final Object jsonCacheLock = new Object();
    private JSONObject cachedLayout;
    private boolean layoutLoaded;
    private JSONArray cachedPalette;
    private boolean paletteLoaded;
    private JSONArray cachedCards;
    private boolean cardsLoaded;
    private final java.util.ArrayDeque<JSONObject> requests = new java.util.ArrayDeque<>();
    private long lastPress;
    private long pressSeq = -1;
    /** Layout v2: revision the PC asked for, and the revision the screen actually rendered (reported back as the ACK). */
    private volatile long renderedRevision = -1;
    void markRendered(long revision) { renderedRevision = revision; }
    long layoutRevision() { return prefs.getLong("layout_revision", 0); }
    static boolean actionKind(String kind) { return "button".equals(kind) || "confirm".equals(kind) || "toggle".equals(kind) || "slider".equals(kind); }
    /** Layout v3 options from the PC ({columns, theme}), or null for a v1/v2 layout (plain buttons). */
    JSONObject layout() {
        synchronized (jsonCacheLock) {
            if (!layoutLoaded) {
                String s = prefs.getString("layout_v3", null);
                try { cachedLayout = s == null ? null : new JSONObject(s); } catch (Exception e) { cachedLayout = null; }
                layoutLoaded = true;
            }
            return cachedLayout;
        }
    }
    /** Controls the owner lets this screen add in its own editor (palette id, label, section, icon, kind; no action). */
    JSONArray palette() {
        synchronized (jsonCacheLock) {
            if (!paletteLoaded) {
                try { cachedPalette = new JSONArray(prefs.getString("palette", "[]")); } catch (Exception e) { cachedPalette = new JSONArray(); }
                paletteLoaded = true;
            }
            return cachedPalette;
        }
    }
    boolean editable() { return prefs.getBoolean("palette_editable", false); }
    /** request_id -> switch / slider position sent with that press, kept until the PC answers. */
    private final java.util.Map<String, Integer> pendingValues = new java.util.HashMap<>();
    static final long PENDING_TIMEOUT_MS = 20_000;
    /** A result that arrives after the UI timeout is still shown once: the PC may have executed slowly. */
    static final long LATE_RESULT_MS = 60_000;
    /** request_id -> time the PC fetched it. Cleared by the PC's signed result; never re-sent (at-most-once). */
    private final java.util.Map<String, Long> pending = new java.util.HashMap<>();
    /** request_id -> expiry for results accepted after the UI timeout, so a late success clears "Not confirmed". */
    private final java.util.Map<String, Long> late = new java.util.HashMap<>();
    /** request_id -> control_id for requests fetched by the PC and not yet answered. */
    private final java.util.Map<String, String> pendingControls = new java.util.HashMap<>();
    boolean busy(String controlId) {
        synchronized (requests) {
            for (JSONObject q : requests) if (controlId.equals(q.optString("control_id"))) return true;
            return pendingControls.containsValue(controlId);
        }
    }

    /** Called by the UI timer: a fetched request without a result in time is shown as unconfirmed, never re-sent. */
    String expirePending() {
        long now = System.currentTimeMillis(); int n = 0;
        synchronized (requests) {
            java.util.Iterator<java.util.Map.Entry<String, Long>> it = pending.entrySet().iterator();
            while (it.hasNext()) {
                java.util.Map.Entry<String, Long> e = it.next();
                if (now - e.getValue() > PENDING_TIMEOUT_MS) {
                    pendingControls.remove(e.getKey());
                    if (late.size() < 64) late.put(e.getKey(), now + LATE_RESULT_MS);
                    it.remove(); n++;
                }
            }
            java.util.Iterator<java.util.Map.Entry<String, Long>> lt = late.entrySet().iterator();
            while (lt.hasNext()) {
                java.util.Map.Entry<String, Long> e = lt.next();
                if (now > e.getValue()) { pendingValues.remove(e.getKey()); lt.remove(); }
            }
        }
        return n == 0 ? null : L.t("Not confirmed by your PC. Check the device before pressing again.");
    }

    private final Context ctx;
    private volatile Ui ui;
    private final SharedPreferences prefs;
    private final SharedPreferences seqPrefs;
    private final SecureRandom random = new SecureRandom();
    /** nonce -> expires_at (s). A nonce is forgotten only after its command expired; never evicted while live. */
    private final Map<String, Long> seen = new LinkedHashMap<>();
    private static final int MAX_NONCES = 512;
    /** nonce -> last reply. A retried request (lost response, transport failover) gets the original
        reply instead of re-executing: exactly-once execution with at-least-once delivery. Swept with
        `seen`; cleared on (re)pairing and unpair. Guarded by the `seen` monitor. */
    private final Map<String, JSONObject> replies = new LinkedHashMap<>();
    private volatile boolean running;
    private volatile boolean listening;
    private static RelayServer instance;
    /** Last signed request from the paired PC (local AI decides "the PC is away" from it). */
    static volatile long lastPcAt;
    volatile boolean foreground;

    /** One relay per process: survives the activity being destroyed while a settings screen is open (low-RAM TVs). */
    /** Headless sink so the relay keeps serving when no screen is attached (foreground service). */
    static final Ui NOOP = new Ui() {
        @Override public void status(String text) { }
        @Override public void code(String code) { }
    };
    static synchronized RelayServer get(Context ctx, Ui ui) {
        Ui sink = (ui != null) ? ui : NOOP;
        if (instance == null) instance = new RelayServer(ctx.getApplicationContext(), sink);
        else if (ui != null) instance.ui = ui;   // a live screen re-attach wins; a headless (service) lookup never detaches it
        if (ui != null) instance.replayPendingCode(ui);   // a re-attached screen missed earlier ui.code() calls
        return instance;
    }
    /** Live pairing code, if one is still valid; null once paired, expired or never requested. */
    private synchronized String livePendingCode() {
        if (pendingQr || pendingCode == null || android.os.SystemClock.elapsedRealtime() > pendingUntil) return null;
        return pendingCode;
    }
    /** A PC is showing a pairing QR code and this device has not scanned it yet. */
    synchronized boolean waitingForScan() {
        return pendingQr && pendingPakeShare == null && android.os.SystemClock.elapsedRealtime() <= pendingUntil;
    }
    /** Re-deliver the live code to a (re-)attached screen; a no-op when none is live. */
    private void replayPendingCode(Ui sink) {
        String live = livePendingCode();
        if (live != null) sink.code(live);
        if (waitingForScan()) sink.scan(true);
    }
    /** A screen going away drops its own sink so relay callbacks stop and it can be GC'd. */
    static synchronized void release(Ui ui) {
        if (instance != null && instance.ui == ui) instance.ui = NOOP;
    }
    /** Full teardown: reset UI sink, clear singleton, disconnect glasses, and stop server/NSD/executors/hub. */
    static synchronized void stopIfCreated() {
        RelayServer inst = instance;
        if (inst == null) return;
        instance = null;
        inst.ui = NOOP;
        inst.oracleListener = null;
        inst.disconnectGlasses();
        inst.stop();
    }
    private ServerSocket server;
    private final Object nsdLock = new Object();
    private volatile NsdManager.RegistrationListener nsdListener;
    private android.net.wifi.WifiManager.MulticastLock multicastLock;
    private String pendingCode, pendingRelayNonce, pendingPcNonce;
    /** QR pairing: the PC chose the code and shows it as a QR code; this device learns it by a scan (or typing). */
    private boolean pendingQr;
    /** Direct sync: one-click CPace pairing using a short-lived single-use token (only after prior pairing + explicit opt-in). */
    private boolean pendingDirect;
    /** CPace state of the pending pairing (null: the PC asked for legacy PBKDF2 pairing). */
    private byte[] pendingPakeScalar, pendingPakeShare;
    private long pendingUntil;   // monotonic ms (elapsedRealtime): immune to wall-clock jumps
    private int failedPairing;
    private long lastPairRequest;
    /** Minimum gap between two pair_request answers: a remote PC may not churn the on-screen code. */
    private static final long PAIR_REQUEST_MIN_INTERVAL_MS = 5_000;
    /** Short validity window for a direct-sync single-use token. */
    private static final long DIRECT_PAIR_TTL_MS = 15_000;
    private volatile boolean scanning;
    /** Bluetooth link to ActiveLook / ENGO glasses held for the paired PC (ops glasses_*). */
    private GlassesLink glasses;
    synchronized GlassesLink glasses() {
        if (glasses == null) {
            glasses = new GlassesLink(ctx);
            glasses.setListener((st, n) -> {
                ui.status("Glasses " + (n == null || n.isEmpty() ? "" : n + " ") + "· " + st.toLowerCase()); ui.glassesState(st);
                Diag.log("glasses " + st.toLowerCase());
                try { GlassesWidget.refreshAll(ctx); } catch (Exception ignored) { }
            });
        }
        return glasses;
    }
    private void disconnectGlasses() {
        final GlassesLink g;
        synchronized (this) {
            g = glasses;
            glasses = null;
        }
        if (g != null) {
            try { g.disconnect(); } catch (Exception ignored) { }
        }
    }

    RelayServer(Context ctx, Ui ui) {
        this.ctx = ctx; this.ui = ui;
        this.prefs = ctx.getSharedPreferences("relay", Context.MODE_PRIVATE);
        this.seqPrefs = ctx.getSharedPreferences("relay_seq", Context.MODE_PRIVATE);
        if (!BgPrefs.get(this.ctx, BgPrefs.KEY_EVER_PAIRED, false) && key() != null) {
            BgPrefs.set(this.ctx, BgPrefs.KEY_EVER_PAIRED, true);
        }
        Profiles.startAuto(ctx);
        if (StandaloneHub.enabled(ctx)) StandaloneHub.get(ctx).start();
    }

    boolean paired() { return prefs.contains("key"); }
    boolean everPaired() { return BgPrefs.get(ctx, BgPrefs.KEY_EVER_PAIRED, false) || key() != null; }
    boolean directSyncEnabled() { return everPaired() && BgPrefs.get(ctx, BgPrefs.KEY_DIRECT_SYNC, false); }
    synchronized void setDirectSync(boolean on) {
        if (on && !everPaired()) return;
        BgPrefs.set(ctx, BgPrefs.KEY_DIRECT_SYNC, on);
        Diag.log("direct_sync " + (on ? "on" : "off"));
    }
    /** Optional module: the Oracle screen. On unless the owner switched it off (PC customisation, CLI or voice). */
    boolean moduleOracle() { return module("oracle"); }
    /** Optional modules, each switched on the phone (Settings), from the PC (Controls > Modules, CLI) or by voice. */
    static final String[] MODULES = {"oracle", "messages", "sport", "tv", "vacuum", "sensors"};
    static boolean knownModule(String m) { for (String x : MODULES) if (x.equals(m)) return true; return false; }
    boolean module(String m) { return prefs.getBoolean("module_" + m, !"sensors".equals(m)); }   // sensors: off until the owner turns them on
    void setModule(String m, boolean on) {
        if (!knownModule(m)) return;
        prefs.edit().putBoolean("module_" + m, on).apply();
        Diag.log("module " + m + " " + (on ? "on" : "off"));
        ui.modulesChanged();
    }
    JSONObject modules() throws Exception {
        JSONObject o = new JSONObject();
        for (String m : MODULES) o.put(m, module(m));
        return o;
    }
    /** Device cards pushed by the PC (op set_cards): what each device is doing, for the Devices page. */
    JSONArray cards() {
        synchronized (jsonCacheLock) {
            if (!cardsLoaded) {
                try { cachedCards = new JSONArray(prefs.getString("cards", "[]")); } catch (Exception e) { cachedCards = new JSONArray(); }
                cardsLoaded = true;
            }
            return cachedCards;
        }
    }
    long cardsAt() { return prefs.getLong("cards_at", 0); }
    boolean ownerEnabled() { return prefs.getBoolean("owner_enabled", false); }
    void setOwnerEnabled(boolean v) { prefs.edit().putBoolean("owner_enabled", v).apply(); }
    /** Standing owner consent for PC-initiated invokes. Explicit on-device toggle only, default off. */
    boolean fullControl() { return paired() && prefs.getBoolean("full_control", false); }
    void setFullControl(boolean v) { prefs.edit().putBoolean("full_control", v).apply(); }
    String relayId() {
        String id = prefs.getString("relay_id", null);
        if (id == null) { id = "relay-" + hex(bytes(6)); prefs.edit().putString("relay_id", id).apply(); }
        return id;
    }

    /** Base URL of the PC self-update listener, learned from the update_info op. */
    String pcBaseUrl() { return prefs.getString("pc_base_url", null); }

    /** Fallback base from the last authenticated PC source IP (RFC1918 only, learned on every
     *  signed request this relay accepts). The IP is only a locator hint: trust still comes
     *  from the manifest HMAC + APK certificate pin in SelfUpdater, never from the address. */
    String pcIpFallbackBase() {
        String ip = prefs.getString("last_auth_pc_ip", null);
        return ip == null || ip.isEmpty() ? null : "http://" + ip + ":18871";
    }
    /** Persists peer RFC1918 IPv4 as a discovery hint after signature verification has already succeeded. */
    private void rememberPcLanIp(Socket c) {
        try {
            java.net.SocketAddress raw = c.getRemoteSocketAddress();
            if (!(raw instanceof java.net.InetSocketAddress)) return;
            java.net.InetAddress inet = ((java.net.InetSocketAddress) raw).getAddress();
            if (!(inet instanceof java.net.Inet4Address)) return;
            byte[] b = inet.getAddress();
            int b0 = b[0] & 0xff, b1 = b[1] & 0xff;
            boolean lan = b0 == 10 || (b0 == 172 && b1 >= 16 && b1 <= 31) || (b0 == 192 && b1 == 168);
            if (!lan) return;
            String ip = inet.getHostAddress();
            if (!ip.equals(prefs.getString("last_auth_pc_ip", null)))
                prefs.edit().putString("last_auth_pc_ip", ip).apply();
        } catch (Exception ignored) { }
    }
    private JSONArray controlsLocked() {
        if (!controlsLoaded) {
            try { controls = new JSONArray(prefs.getString("controls", "[]")); } catch (Exception e) { controls = new JSONArray(); }
            controlsLoaded = true;
        }
        return controls;
    }
    JSONArray controls() {
        synchronized (requests) {
            controlsLocked();
            try { return new JSONArray(controls.toString()); } catch (Exception e) { return new JSONArray(); }
        }
    }

    /** Success marker for press()/submitCommand(): compare with isSent(), never with an English prefix. */
    static final String SENT_KEY = "Sent to your PC…";
    static final String SENT_VOICE_KEY = "Sent voice to your PC…";
    static final String SENT_ORACLE_KEY = "Oracle queued…";
    static final String SENT_PHOTO_KEY = "Sent — the answer will show on your glasses";

    /** States that mean the PC accepted the action; DUPLICATE/REVERTED are benign replays/restores, not failures. */
    static boolean resultOk(String state) {
        return "VERIFIED".equals(state) || "EXECUTED".equals(state)
            || "REVERTED".equals(state) || "DUPLICATE".equals(state);
    }

    /** True when a press()/submit*() reply means "queued". Locale-proof: the success text is localized. */
    static boolean isSent(String s) {
        return s != null && (L.t(SENT_KEY).equals(s) || L.t(SENT_VOICE_KEY).equals(s)
            || L.t(SENT_ORACLE_KEY).equals(s) || L.t(SENT_PHOTO_KEY).equals(s));
    }

    /** The owner pressed a control on this device: queue one request; the PC picks it up over the signed channel. */
    String press(String controlId) { return press(controlId, "click", null, null); }
    String press(String controlId, String gesture, JSONObject touch) { return press(controlId, gesture, touch, null); }

    /** gesture + coarse touch info travel with the request so the PC can tell a deliberate hold from a phantom touch. */
    String press(String controlId, String gesture, JSONObject touch, Integer value) {
        if (!paired()) return L.t("Not paired with a PC");
        long now = System.currentTimeMillis();
        synchronized (requests) {
            if (now - lastPress < 400) return null;                 // debounce one physical press
            boolean known = false;
            JSONArray cs = controlsLocked();
            for (int i = 0; i < cs.length(); i++) if (cs.optJSONObject(i) != null && controlId.equals(cs.optJSONObject(i).optString("control_id"))) known = true;
            if (!known) return L.t("This control is no longer authorized");
            for (int i = 0; i < cs.length(); i++) {
                JSONObject c = cs.optJSONObject(i);
                if (c != null && controlId.equals(c.optString("control_id")) && !actionKind(c.optString("kind", "button"))) return L.t("This item only shows information");
            }
            if (requests.size() >= MAX_QUEUE) return L.t("Too many pending requests; wait for the PC");
            for (JSONObject q : requests) if (controlId.equals(q.optString("control_id"))) return L.t("Already sending…");
            if (pendingControls.containsValue(controlId)) return L.t("Already sending…");   // one press in flight per control
            lastPress = now;
            if (pressSeq < 0) pressSeq = seqPrefs.contains("press_seq") ? seqPrefs.getLong("press_seq", 0) : prefs.getLong("press_seq", 0);
            long seq = ++pressSeq;
            seqPrefs.edit().putLong("press_seq", seq).apply();
            try {
                JSONObject r = new JSONObject().put("request_id", hex(bytes(16))).put("control_id", controlId).put("pressed_at", now)
                        .put("seq", seq).put("gesture", gesture);
                if (touch != null) r.put("touch", touch);
                if (value != null) { r.put("value", (int) value); pendingValues.put(r.getString("request_id"), value); }
                requests.add(r);
                requests.notifyAll();
                android.util.Log.i("OpenBridgeRemote", "request seq=" + seq + " control=" + controlId + " gesture=" + gesture + " touch=" + touch);
            }
            catch (Exception e) { return L.t("Could not queue the request"); }
        }
        return L.t(SENT_KEY);
    }

    /** Queue one owner-typed command for the PC to parse (local tiers only). Explicit send; nothing automatic. */
    String submitCommand(String text) { return queueOrder(text, false); }

    /** Phone STT. Never send the audio or fall back to a typed order. */
    String submitWakeTranscript(String text) { return queueOrder(text, true); }

    private String queueOrder(String text, boolean wake) {
        if (!paired()) return L.t("Not paired with a PC");
        String t = text == null ? "" : text.trim();
        if (t.isEmpty()) return L.t("Type a command first");
        if (t.length() > MAX_COMMAND_TEXT) return L.t("Command too long (500 characters max)");
        synchronized (commands) {
            if (commands.size() >= MAX_COMMANDS) return L.t("Too many pending commands; wait for the PC");
            try {
                String lang = java.util.Locale.getDefault().getLanguage().startsWith("fr") ? "fr" : "en";
                JSONObject item = new JSONObject().put("request_id", hex(bytes(16))).put("text", t)
                        .put("lang", wake ? L.lang : lang).put("quality", "auto");
                if (wake) item.put("kind", "wake");
                commands.add(item);
                commands.notifyAll();
            } catch (Exception e) { return L.t("Could not queue the command"); }
        }
        return L.t(SENT_KEY);
    }

    /** Queue one VoiceAI Oracle transcript for ultra-fast PC inference -> ENGO 3 HUD. */
    String submitOracle(String text, String micSource) {
        if (!paired()) return L.t("Not paired with a PC");
        String t = text == null ? "" : text.trim();
        if (t.isEmpty()) return L.t("Empty transcript");
        if (t.length() > MAX_COMMAND_TEXT) t = t.substring(0, MAX_COMMAND_TEXT);
        synchronized (commands) {
            if (commands.size() >= MAX_COMMANDS) return L.t("Too many pending commands; wait for the PC");
            try {
                String lang = java.util.Locale.getDefault().getLanguage().startsWith("fr") ? "fr" : "en";
                JSONObject item = new JSONObject()
                        .put("request_id", hex(bytes(16)))
                        .put("kind", "oracle")
                        .put("text", t)
                        .put("lang", lang)
                        .put("quality", "auto");
                if (micSource != null && !micSource.isEmpty()) {
                    item.put("mic_source", micSource);
                }
                commands.add(item);
                commands.notifyAll();
            } catch (Exception e) { return L.t("Could not queue oracle request"); }
        }
        return L.t(SENT_ORACLE_KEY);
    }

    /** Queue one owner-recorded voice clip: the PC downloads the bytes, transcribes locally, parses as text. */
    String submitVoice(byte[] pcm) { return submitVoice(pcm, null); }

    /** mode "oracle": the PC transcribes the clip and answers it with the Oracle (phones without a speech service). */
    String submitVoice(byte[] pcm, String mode) {
        if (!paired()) return L.t("Not paired with a PC");
        if (pcm == null || pcm.length < 16000 || pcm.length > VOICE_MAX_BYTES || pcm.length % 2 != 0)
            return pcm != null && pcm.length < 16000 ? "Too short — hold a little longer" : "Voice clip too long (15 seconds max)";
        synchronized (commands) {
            if (commands.size() >= MAX_COMMANDS) return L.t("Too many pending commands; wait for the PC");
            try {
                String lang = java.util.Locale.getDefault().getLanguage().startsWith("fr") ? "fr" : "en";
                String clip = "v" + hex(bytes(6));
                MessageDigest sha = MessageDigest.getInstance("SHA-256");
                String req = hex(bytes(16));
                JSONObject item = new JSONObject().put("request_id", req).put("kind", "voice").put("clip_id", clip)
                        .put("bytes", pcm.length).put("sha256", hex(sha.digest(pcm))).put("lang", lang).put("quality", "auto");
                if ("oracle".equals(mode)) item.put("mode", "oracle");
                commands.add(item);
                clips.put(clip, pcm); clipRequest.put(clip, req); voiceRequests.add(req);
                while (clips.size() > MAX_CLIPS) {  // evict oldest held clip and its queued announcement
                    String old = clips.keySet().iterator().next();
                    clips.remove(old); String rq = clipRequest.remove(old); voiceRequests.remove(rq);
                    commands.removeIf(o -> rq != null && rq.equals(o.optString("request_id")));
                }
                commands.notifyAll();
            } catch (Exception e) { return L.t("Could not queue the voice clip"); }
        }
        return L.t(SENT_VOICE_KEY);
    }

    /** Visual Oracle: a JPEG photo (shrunk on the phone) and the owner's question. Held and downloaded exactly like a
     *  voice clip (same signed, encrypted, one-at-a-time path); the PC answers with a local vision model. */
    String submitPhoto(byte[] jpeg, String question) {
        if (!paired()) return L.t("Not paired with a PC");
        if (jpeg == null || jpeg.length < 1000 || jpeg.length > VOICE_MAX_BYTES) return L.t("Photo too large");
        String q = question == null ? "" : question.trim();
        if (q.length() > 300) q = q.substring(0, 300);
        synchronized (commands) {
            if (commands.size() >= MAX_COMMANDS) return L.t("Too many pending commands; wait for the PC");
            try {
                String lang = java.util.Locale.getDefault().getLanguage().startsWith("fr") ? "fr" : "en";
                String clip = "p" + hex(bytes(6));
                MessageDigest sha = MessageDigest.getInstance("SHA-256");
                String req = hex(bytes(16));
                JSONObject item = new JSONObject().put("request_id", req).put("kind", "vision").put("clip_id", clip)
                        .put("bytes", jpeg.length).put("sha256", hex(sha.digest(jpeg))).put("lang", lang).put("quality", "auto").put("text", q);
                commands.add(item);
                clips.put(clip, jpeg); clipRequest.put(clip, req); voiceRequests.add(req);
                while (clips.size() > MAX_CLIPS) {
                    String old = clips.keySet().iterator().next();
                    clips.remove(old); String rq = clipRequest.remove(old); voiceRequests.remove(rq);
                    commands.removeIf(o -> rq != null && rq.equals(o.optString("request_id")));
                }
                commands.notifyAll();
            } catch (Exception e) { return L.t("Could not queue the photo"); }
        }
        Diag.log("photo queued for the visual Oracle (" + jpeg.length / 1024 + " KB)");
        return L.t(SENT_PHOTO_KEY);
    }

    /** One-shot signed download of a queued voice clip. Mirrors the PC's voice_url HMAC byte for byte. */
    private void serveVoice(Socket c, String request) throws Exception {
        int prefixLen = "GET /voice?".length();
        int sp = request.lastIndexOf(' ');
        if (sp <= prefixLen) { respond(c, 400, "{\"error\":\"bad request\"}"); return; }
        Map<String, String> q = new LinkedHashMap<>();
        String qs = request.substring(prefixLen, sp);
        for (String part : qs.split("&")) { int eq = part.indexOf('='); if (eq > 0) q.put(part.substring(0, eq), part.substring(eq + 1)); }
        byte[] key = key();
        String clip = q.get("clip"), ts = q.get("ts"), nonce = q.get("nonce"), sig = q.get("sig");
        long now = System.currentTimeMillis() / 1000, t = -1;
        try { t = Long.parseLong(ts == null ? "" : ts); } catch (NumberFormatException ignored) { }
        boolean ok = key != null && clip != null && clip.matches("[a-z0-9-]{1,32}")
                && t > 0 && Math.abs(now - t) <= 120 && nonce != null && nonce.matches("[0-9a-f]{16}") && sig != null;
        // Voice fetch is an idempotent read: the same signed URL may be retried (transport
        // failover) within its 120 s HMAC window. No one-shot marking; clips drop on report.
        if (ok) {
            try {
                if (!MessageDigest.isEqual(hex(hmac(key, "voice-v1|" + clip + "|" + t + "|" + nonce)).getBytes(), sig.getBytes())) ok = false;
            } catch (Exception e) { ok = false; }
        }
        byte[] pcm;
        synchronized (commands) { pcm = ok ? clips.get(clip) : null; }   // same lock as submitVoice/report
        if (!ok || pcm == null) { respond(c, ok ? 404 : 403, "{\"error\":\"" + (ok ? "gone" : "forbidden") + "\"}"); return; }
        String enc = "";
        if (prefs.getBoolean("require_aead", false)) {               // aead1 negotiated: the clip never leaves in clear
            pcm = Aead.sealVoice(key, Aead.VERSION + "|" + relayId() + "|voice|" + clip, pcm);
            enc = "X-OB-Enc: " + Aead.VERSION + "\r\n";
        }
        byte[] head = ("HTTP/1.0 200 X\r\nContent-Type: application/octet-stream\r\n" + enc + "Content-Length: " + pcm.length + "\r\n\r\n").getBytes(StandardCharsets.US_ASCII);
        OutputStream out = c.getOutputStream();
        ui.flow(false, "voice fetch", request.length());
        out.write(head); out.write(pcm); out.flush();
        ui.flow(true, "voice clip", pcm.length);
    }

    void unpair() {
        if (glasses != null) glasses.disconnect();
        synchronized (requests) {
            controls = new JSONArray(); controlsLoaded = true;
            requests.clear(); pending.clear(); pendingControls.clear(); pendingValues.clear();
            requests.notifyAll();
        }
        synchronized (jsonCacheLock) { layoutLoaded = false; paletteLoaded = false; cardsLoaded = false; }
        synchronized (commands) { commands.clear(); pendingCommands.clear(); clips.clear(); clipRequest.clear(); voiceRequests.clear(); commands.notifyAll(); }
        synchronized (seen) { seen.clear(); replies.clear(); }
        synchronized (this) {
            if (pendingDirect) { pendingCode = null; pendingPakeScalar = null; pendingPakeShare = null; }
            pendingDirect = false;
        }
        // BgPrefs.KEY_EVER_PAIRED and BgPrefs.KEY_DIRECT_SYNC are intentionally preserved across unpair().
        prefs.edit().remove("controls").remove("key").remove("require_aead")
                .remove("layout_v3").remove("palette").remove("palette_editable")
                .remove("cards").remove("cards_at").remove("layout_revision")
                .putBoolean("owner_enabled", false).putBoolean("full_control", false).apply();
        ui.status("Pairing removed. This device no longer accepts commands.");
    }

    boolean bleHardware() { return ctx.getPackageManager().hasSystemFeature(PackageManager.FEATURE_BLUETOOTH_LE); }
    boolean scanPermission() {
        if (Build.VERSION.SDK_INT >= 31) return ctx.checkSelfPermission("android.permission.BLUETOOTH_SCAN") == PackageManager.PERMISSION_GRANTED;
        return ctx.checkSelfPermission("android.permission.ACCESS_FINE_LOCATION") == PackageManager.PERMISSION_GRANTED;
    }
    boolean locationOn() {
        if (Build.VERSION.SDK_INT >= 31) return true;   // not required with neverForLocation on Android 12+
        android.location.LocationManager lm = (android.location.LocationManager) ctx.getSystemService(Context.LOCATION_SERVICE);
        try { return lm != null && (lm.isProviderEnabled(android.location.LocationManager.GPS_PROVIDER) || lm.isProviderEnabled(android.location.LocationManager.NETWORK_PROVIDER)); }
        catch (Exception e) { return false; }
    }
    /** False when the system Bluetooth app itself is disabled (seen on a debloated Android TV): nothing can turn the radio on. */
    boolean bluetoothServiceEnabled() {
        try {
            int st = ctx.getPackageManager().getApplicationEnabledSetting("com.android.bluetooth");
            return st != PackageManager.COMPONENT_ENABLED_STATE_DISABLED && st != PackageManager.COMPONENT_ENABLED_STATE_DISABLED_USER;
        } catch (Exception e) { return true; }   // package not visible: assume vendor stack
    }
    boolean bluetoothOn() {
        BluetoothManager m = (BluetoothManager) ctx.getSystemService(Context.BLUETOOTH_SERVICE);
        BluetoothAdapter a = m == null ? null : m.getAdapter();
        return a != null && a.isEnabled();
    }

    private final Object lifecycleLock = new Object();
    private long lifecycleGen;
    private java.util.concurrent.ExecutorService pool;

    private boolean isLifecycleActive(long gen) {
        synchronized (lifecycleLock) { return running && lifecycleGen == gen; }
    }

    /** True while the relay's accept loop is live on PORT in this process. */
    boolean isNsdOn() { return nsdListener != null; }

    boolean isRunning() {
        return running && listening;
    }

    void start() {
        final java.util.concurrent.ExecutorService myPool;
        final long gen;
        synchronized (lifecycleLock) {
            if (running) return;
            running = true;
            gen = ++lifecycleGen;
            myPool = java.util.concurrent.Executors.newFixedThreadPool(8);
            pool = myPool;
        }
        new Thread(() -> {
            try (ServerSocket s = new ServerSocket(PORT, 16, InetAddress.getByName("0.0.0.0"))) {
                synchronized (lifecycleLock) {
                    if (!running || lifecycleGen != gen) return;
                    server = s;
                    listening = true;
                }
                try {
                    try { new android.os.Handler(ctx.getMainLooper()).post(() -> { if (isLifecycleActive(gen)) registerNsd(); }); }
                    catch (Exception ignored) { if (isLifecycleActive(gen)) registerNsd(); }
                    ui.status("Listening for OpenBridge on port " + PORT + (paired() ? " · paired" : " · not paired"));
                    while (isLifecycleActive(gen)) {
                        final Socket c = s.accept();
                        try {
                            myPool.execute(() -> {
                                try (Socket client = c) { client.setSoTimeout(6000); handle(client); } catch (Exception ignored) { }
                            });
                        } catch (java.util.concurrent.RejectedExecutionException ignored) {
                            try { c.close(); } catch (Exception ignored2) { }
                        }
                    }
                } finally {
                    synchronized (lifecycleLock) {
                        if (server == s) server = null;
                        if (lifecycleGen == gen) listening = false;
                    }
                }
            } catch (Exception e) {
                boolean reportError;
                java.util.concurrent.ExecutorService failedPool = null;
                synchronized (lifecycleLock) {
                    reportError = running && lifecycleGen == gen;
                    if (reportError) {
                        running = false;
                        listening = false;
                        if (pool == myPool) { failedPool = pool; pool = null; }
                    }
                }
                if (failedPool != null) failedPool.shutdownNow();
                if (reportError) ui.status("Relay could not start: " + e.getClass().getSimpleName());
            }
        }, "openbridge-relay").start();
    }

    void stop() {
        final java.util.concurrent.ExecutorService p;
        final ServerSocket s;
        synchronized (lifecycleLock) {
            running = false;
            listening = false;
            lifecycleGen++;
            p = pool; pool = null;
            s = server; server = null;
        }
        scanning = false;
        synchronized (requests) { requests.notifyAll(); }
        synchronized (commands) { commands.notifyAll(); }
        try { if (s != null) s.close(); } catch (Exception ignored) { }
        if (p != null) p.shutdownNow();
        if (Looper.myLooper() == Looper.getMainLooper()) {
            unregisterNsd();
        } else {
            try { new android.os.Handler(ctx.getMainLooper()).post(this::unregisterNsd); }
            catch (Exception ignored) { unregisterNsd(); }
        }
        disconnectGlasses();
        stopStandaloneHub();
    }

    private void stopStandaloneHub() {
        try {
            java.lang.reflect.Method m = StandaloneHub.class.getDeclaredMethod("stopIfCreated");
            m.setAccessible(true);
            m.invoke(null);
            return;
        } catch (NoSuchMethodException ignored) {
        } catch (Exception ignored) {
            return;
        }
        try {
            if (StandaloneHub.enabled(ctx)) {
                java.lang.reflect.Method m = StandaloneHub.class.getDeclaredMethod("stop");
                m.setAccessible(true);
                m.invoke(StandaloneHub.get(ctx));
            }
        } catch (Exception ignored) { }
    }

    /** mDNS advertisement so the PC finds this relay on the LAN with no adb address and no setup.
     *  The broadcast carries the relay id (useless without the on-screen pairing code), the protocol,
     *  the app version, the form factor and the model. Registration needs no permission; it lives and
     *  dies with the relay socket. Failures are silent: pairing via a typed address still works. */
    static final String NSD_TYPE = "_openbridge-relay._tcp.";
    private void registerNsd() {
        try {
            NsdManager nsd = (NsdManager) ctx.getSystemService(Context.NSD_SERVICE);
            if (nsd == null) { ui.nsd(false, -2); return; }
            unregisterNsd();
            android.net.wifi.WifiManager.MulticastLock lock = null;
            try {
                android.net.wifi.WifiManager wm = (android.net.wifi.WifiManager) ctx.getSystemService(Context.WIFI_SERVICE);
                if (wm != null) {
                    lock = wm.createMulticastLock("openbridge-nsd");
                    lock.setReferenceCounted(true);
                    lock.acquire();
                }
            } catch (Exception ignored) { lock = null; }
            String id = relayId();
            NsdServiceInfo info = new NsdServiceInfo();
            info.setServiceName("OpenBridge-" + id.substring(Math.max(0, id.length() - 12)));
            info.setServiceType(NSD_TYPE);
            info.setPort(PORT);
            info.setAttribute("relay", id);
            info.setAttribute("proto", PROTOCOL);
            try {
                info.setAttribute("ver", String.valueOf(ctx.getPackageManager().getPackageInfo(ctx.getPackageName(), 0).versionCode));
            } catch (Exception ignored) { info.setAttribute("ver", "0"); }
            PackageManager pm = ctx.getPackageManager();
            info.setAttribute("form", pm.hasSystemFeature("android.hardware.type.watch") ? "watch"
                    : pm.hasSystemFeature(PackageManager.FEATURE_LEANBACK) ? "tv" : "phone");
            info.setAttribute("label", Build.MODEL == null ? "Android" : Build.MODEL);
            NsdManager.RegistrationListener listener = new NsdManager.RegistrationListener() {
                @Override public void onServiceRegistered(NsdServiceInfo s) { ui.nsd(true, 0); }
                @Override public void onRegistrationFailed(NsdServiceInfo s, int e) {
                    synchronized (nsdLock) { if (nsdListener == this) nsdListener = null; }
                    releaseMulticastLock();
                    ui.nsd(false, e);
                }
                @Override public void onServiceUnregistered(NsdServiceInfo s) { }
                @Override public void onUnregistrationFailed(NsdServiceInfo s, int e) {
                    synchronized (nsdLock) { if (nsdListener == this) nsdListener = null; }
                }
            };
            synchronized (nsdLock) {
                multicastLock = lock;
                nsdListener = listener;
            }
            nsd.registerService(info, NsdManager.PROTOCOL_DNS_SD, listener);
        } catch (Exception e) {
            synchronized (nsdLock) { nsdListener = null; }
            releaseMulticastLock();
            ui.nsd(false, -1);
        }
    }
    private void releaseMulticastLock() {
        final android.net.wifi.WifiManager.MulticastLock lock;
        synchronized (nsdLock) {
            lock = multicastLock;
            multicastLock = null;
        }
        if (lock != null) {
            try { while (lock.isHeld()) lock.release(); } catch (Exception ignored) { }
        }
    }
    private void unregisterNsd() {
        final NsdManager.RegistrationListener l;
        synchronized (nsdLock) {
            l = nsdListener;
            nsdListener = null;
        }
        if (l != null) {
            try {
                NsdManager nsd = (NsdManager) ctx.getSystemService(Context.NSD_SERVICE);
                if (nsd != null) nsd.unregisterService(l);
            } catch (Exception ignored) { }
        }
        releaseMulticastLock();
    }

    private void handle(Socket c) throws Exception {
        // Raw bytes throughout: Content-Length counts UTF-8 bytes, and a BufferedReader would steal body bytes.
        InputStream in = c.getInputStream();
        String line; int length = -1;
        String request = readHttpLine(in);
        if (request == null) { respond(c, 404, "{\"error\":\"not found\"}"); return; }
        if (request.startsWith("GET /voice?")) {
            while ((line = readHttpLine(in)) != null && !line.isEmpty()) { }   // consume headers, no body
            try { serveVoice(c, request); } catch (Exception e) { respond(c, 403, "{\"error\":\"forbidden\"}"); }
            return;
        }
        if (!request.startsWith("POST /ob ")) { respond(c, 404, "{\"error\":\"not found\"}"); return; }
        while ((line = readHttpLine(in)) != null && !line.isEmpty()) {
            if (line.toLowerCase(java.util.Locale.ROOT).startsWith("content-length:")) {
                try { length = Integer.parseInt(line.substring(15).trim()); }
                catch (NumberFormatException e) { respond(c, 400, "{\"error\":\"length\"}"); return; }
            }
        }
        if (length < 0 || length > MAX_BODY) { respond(c, 413, "{\"error\":\"size\"}"); return; }
        byte[] raw = new byte[length]; int read = 0;
        while (read < length) { int n = in.read(raw, read, length - read); if (n < 0) break; read += n; }
        JSONObject msg = new JSONObject(new String(raw, 0, read, StandardCharsets.UTF_8));
        // aead1: once the PC has sent one sealed message, plaintext commands are refused (no silent downgrade).
        boolean sealed = Aead.VERSION.equals(msg.optString("enc"));
        byte[] k = key();
        String rid = relayId();
        if (sealed) {
            if (k == null || !rid.equals(msg.optString("relay_id"))) { respond(c, 403, "{\"error\":\"not paired\"}"); return; }
            try { msg = new JSONObject(new String(Aead.open(k, Aead.aad(rid, "pc>relay"), msg), StandardCharsets.UTF_8)); }
            catch (Exception e) { respond(c, 403, "{\"error\":\"bad envelope\"}"); return; }
            if (!prefs.getBoolean("require_aead", false)) prefs.edit().putBoolean("require_aead", true).apply();
        }
        JSONObject reply;
        String[] opOut = new String[]{ msg.optString("op", sealed ? "sealed" : "request") };
        try {
            long t0 = System.nanoTime();
            reply = dispatch(msg, sealed, opOut);
            Diag.op(opOut[0], (System.nanoTime() - t0) / 1_000_000L);
            rememberPcLanIp(c);   // signed dispatch succeeded: this source IP is the paired PC
            String rn = msg.optString("nonce");
            if (!rn.isEmpty()) {
                synchronized (seen) {
                    replies.put(rn, reply);
                    replies.keySet().retainAll(seen.keySet());
                }
            }
        }
        catch (SecurityException e) {
            if ("replay".equals(e.getMessage())) {
                JSONObject cached;
                synchronized (seen) { cached = replies.get(msg.optString("nonce")); }
                if (cached != null) {
                    String body = sealed ? Aead.seal(k, Aead.aad(rid, "relay>pc"), cached.toString().getBytes(StandardCharsets.UTF_8), null).toString()
                                             : cached.toString();
                    respond(c, 200, body);
                    ui.flow(false, opOut[0], read);
                    rememberPcLanIp(c);
                    ui.flow(true, "replay-cached", body.length());
                    return;
                }
            }
            ui.flow(false, opOut[0], read);
            String err = new JSONObject().put("error", e.getMessage()).toString();
            respond(c, 403, err);
            ui.flow(true, "denied", err.length());
            return;
        }
        ui.flow(false, opOut[0], read);
        String body = sealed ? Aead.seal(k, Aead.aad(rid, "relay>pc"), reply.toString().getBytes(StandardCharsets.UTF_8), null).toString()
                             : reply.toString();
        respond(c, 200, body);
        ui.flow(true, opOut[0], body.length());
    }

    /** One ASCII header line from the raw stream (headers are US-ASCII); null on EOF. Capped: absurd lines fail closed below. */
    private static String readHttpLine(InputStream in) throws Exception {
        ByteArrayOutputStream b = new ByteArrayOutputStream(128);
        boolean any = false;
        int ch;
        while ((ch = in.read()) >= 0) {
            any = true;
            if (ch == '\n') break;
            if (ch != '\r') b.write(ch);
            if (b.size() > 8192) break;
        }
        if (!any) return null;
        return new String(b.toByteArray(), StandardCharsets.US_ASCII);
    }

    private void respond(Socket c, int code, String body) throws Exception {
        byte[] b = body.getBytes(StandardCharsets.UTF_8);
        OutputStream out = c.getOutputStream();
        out.write(("HTTP/1.0 " + code + " X\r\nContent-Type: application/json\r\nContent-Length: " + b.length + "\r\n\r\n").getBytes(StandardCharsets.US_ASCII));
        out.write(b); out.flush();
    }

    private JSONObject dispatch(JSONObject msg, boolean sealed, String[] opOut) throws Exception {
        if ("pair_request".equals(msg.optString("op"))) return pairRequest(msg);
        if ("pair_poll".equals(msg.optString("op"))) return pairPoll(msg);
        byte[] key = key();
        JSONObject cmd;
        if (key == null) {
            cmd = confirmPairing(msg);                       // first signed command proves knowledge of the on-screen code
            if (cmd == null) throw new SecurityException("not paired");
            key = key();
        } else {
            JSONObject viaPending = null;
            try {
                // After aead1 was negotiated, the current key is only accepted inside a sealed envelope;
                // a plaintext command can only be the first command of an owner-started re-pairing.
                if (!sealed && prefs.getBoolean("require_aead", false)) throw new SecurityException("encryption required");
                cmd = verify(key, msg);
            }
            catch (SecurityException e) {
                // Re-pairing: a fresh on-screen code may replace the old key, never the reverse.
                viaPending = pendingCode != null ? confirmPairing(msg) : null;
                if (viaPending == null) throw e;
                cmd = viaPending; key = key();
            }
        }
        String op = cmd.getString("op");
        opOut[0] = op;
        lastPcAt = System.currentTimeMillis();
        if (op.startsWith("glasses_") && StandaloneHub.enabled(ctx)) StandaloneHub.get(ctx).pcSeen();
        JSONObject params = new JSONObject();
        switch (op) {
            case "discover_capabilities": case "get_status": case "get_permissions":
                params = status(); break;
            case "start_discovery": {
                JSONObject p = cmd.getJSONObject("params");
                int seconds = p.getInt("seconds");
                if (!"ble".equals(p.optString("radio")) || seconds < 1 || seconds > MAX_SCAN_SECONDS) throw new SecurityException("bounds");
                if (!ownerEnabled()) throw new SecurityException("owner has not enabled scanning on this device");
                if (!foreground) throw new SecurityException("open the OpenBridge Companion app on the device to allow scans");
                params.put("observations", scan(seconds)); break;
            }
            case "stop_discovery": scanning = false; break;
            case "set_controls": {
                JSONObject sp = cmd.getJSONObject("params");
                JSONArray in = sp.getJSONArray("controls");
                JSONObject lay = sp.optJSONObject("layout");                    // present = layout v3
                if (in.length() > (lay != null ? MAX_CONTROLS_V3 : MAX_CONTROLS)) throw new SecurityException("bounds");
                JSONArray clean = new JSONArray();
                for (int i = 0; i < in.length(); i++) clean.put(cleanControl(in.getJSONObject(i), lay != null));
                long revision = sp.optLong("revision", 0);
                if (revision < 0 || revision > 100000) throw new SecurityException("bounds");
                JSONObject cleanLay = lay == null ? null : cleanLayout(lay);
                String layoutJson = cleanLay == null ? null : cleanLay.toString();
                String controlsJson;
                JSONArray snapshot;
                synchronized (requests) {
                    controls = clean;
                    controlsLoaded = true;
                    controlsJson = controls.toString();
                    snapshot = new JSONArray(controlsJson);
                    requests.clear(); pending.clear(); pendingControls.clear(); pendingValues.clear();
                }
                synchronized (jsonCacheLock) { cachedLayout = cleanLay; layoutLoaded = true; }
                prefs.edit().putString("controls", controlsJson).putLong("layout_revision", revision).putString("layout_v3", layoutJson).apply();
                ui.controls(snapshot); break;
            }
            case "set_palette": {
                JSONObject pp = cmd.getJSONObject("params");
                JSONArray in = pp.optJSONArray("items"); if (in == null) in = new JSONArray();
                if (in.length() > MAX_PALETTE) throw new SecurityException("bounds");
                JSONArray clean = new JSONArray();
                for (int i = 0; i < in.length(); i++) {
                    JSONObject c = in.getJSONObject(i);
                    String id = c.getString("palette_id"), label = c.getString("label");
                    if (!id.matches("[a-z0-9-]{4,40}") || label.isEmpty() || label.length() > 40) throw new SecurityException("bounds");
                    JSONObject o = new JSONObject().put("palette_id", id).put("label", label);
                    String sec = c.optString("section", ""), icon = c.optString("icon", ""), kind = c.optString("kind", "button");
                    if (sec.length() > 24 || (!icon.isEmpty() && !ICONS.contains(icon)) || !kind.matches("button|confirm|toggle|slider")) throw new SecurityException("bounds");
                    if (!sec.isEmpty()) o.put("section", sec);
                    if (!icon.isEmpty()) o.put("icon", icon);
                    o.put("kind", kind);
                    clean.put(o);
                }
                synchronized (jsonCacheLock) { cachedPalette = clean; paletteLoaded = true; }
                prefs.edit().putString("palette", clean.toString()).putBoolean("palette_editable", pp.optBoolean("editable", false)).apply();
                ui.paletteChanged(); break;
            }
            case "update_status": {
                // Status values only: pending presses and the layout stay as they are.
                JSONObject vals = cmd.getJSONObject("params").getJSONObject("values");
                if (vals.length() == 0 || vals.length() > MAX_CONTROLS_V3) throw new SecurityException("bounds");
                String controlsJson;
                JSONArray snapshot;
                synchronized (requests) {
                    JSONArray cs = controlsLocked();
                    for (int i = 0; i < cs.length(); i++) {
                        JSONObject c = cs.getJSONObject(i);
                        String id = c.optString("control_id");
                        if ("status".equals(c.optString("kind")) && vals.has(id)) {
                            String v = vals.getString(id);
                            if (v.length() > 40) throw new SecurityException("bounds");
                            c.put("value", v);
                        }
                    }
                    controlsJson = cs.toString();
                    snapshot = new JSONArray(controlsJson);
                }
                prefs.edit().putString("controls", controlsJson).apply();
                ui.controls(snapshot); break;
            }
            case "get_requests": {
                JSONObject gp = cmd.optJSONObject("params");
                int waitMs = gp == null ? 0 : Math.max(0, Math.min(3500, gp.optInt("wait_ms", 0)));
                JSONArray out = new JSONArray();
                synchronized (requests) {
                    if (requests.isEmpty() && waitMs > 0) {
                        long deadline = android.os.SystemClock.elapsedRealtime() + waitMs;
                        while (requests.isEmpty() && running) {
                            long rem = deadline - android.os.SystemClock.elapsedRealtime();
                            if (rem <= 0) break;
                            try { requests.wait(rem); } catch (InterruptedException ignored) { break; }
                        }
                    }
                    long now = System.currentTimeMillis();
                    while (!requests.isEmpty()) {
                        JSONObject r = requests.poll();
                        out.put(r);
                        pending.put(r.getString("request_id"), now);
                        pendingControls.put(r.getString("request_id"), r.optString("control_id"));
                    }
                }
                params.put("requests", out);
                params.put("full_control", fullControl());
                if (renderedRevision >= 0) params.put("applied_revision", renderedRevision);
                break;
            }
            case "report_result": {
                JSONObject p = cmd.getJSONObject("params");
                String text = p.optString("text", "");
                String rqid = p.optString("request_id"), state = p.optString("state", "");
                String cid; Integer val; boolean changed = false; String controlsJson = null; JSONArray snapshot = null;
                synchronized (requests) {
                    cid = pendingControls.remove(rqid);
                    val = pendingValues.remove(rqid);
                    Long lateUntil = late.remove(rqid);
                    boolean live = pending.remove(rqid) != null;
                    if (!live && (lateUntil == null || System.currentTimeMillis() > lateUntil)) break;  // unknown: ignored
                    JSONArray cs = controlsLocked();
                    if (live && val != null && cid != null && ("VERIFIED".equals(state) || "EXECUTED".equals(state))) {
                        for (int i = 0; i < cs.length(); i++) {
                            JSONObject c = cs.optJSONObject(i);
                            if (c == null || !cid.equals(c.optString("control_id"))) continue;
                            if ("toggle".equals(c.optString("kind"))) c.put("state", val == 1);
                            else if ("slider".equals(c.optString("kind"))) c.put("state", (int) val);
                            changed = true;
                        }
                    }
                    if (changed) controlsJson = cs.toString();
                    if (val != null) snapshot = new JSONArray(controlsJson != null ? controlsJson : cs.toString());
                }
                if (changed) prefs.edit().putString("controls", controlsJson).apply();
                ui.result(text.length() > 80 ? text.substring(0, 80) : text, resultOk(state));
                if (val != null) ui.controls(snapshot);                                 // the switch / slider shows the confirmed position
                break;
            }
            case "get_commands": {
                JSONObject gp = cmd.optJSONObject("params");
                int waitMs = gp == null ? 0 : Math.max(0, Math.min(3500, gp.optInt("wait_ms", 0)));
                JSONArray out = new JSONArray();
                synchronized (commands) {
                    if (commands.isEmpty() && waitMs > 0) {
                        long deadline = System.currentTimeMillis() + waitMs;
                        while (commands.isEmpty() && running) {
                            long rem = deadline - System.currentTimeMillis();
                            if (rem <= 0) break;
                            try { commands.wait(rem); } catch (InterruptedException ignored) { break; }
                        }
                    }
                    while (!commands.isEmpty()) {
                        JSONObject r = commands.poll();
                        if ("wake".equals(r.optString("kind"))) {
                            if (gp == null || !gp.optBoolean("wake_transcripts", false)) {
                                // An older PC cannot distinguish speech from typing. Never replay later.
                                ui.status("fr".equals(L.lang) ? "Mettez à jour le PC ou utilisez le micro."
                                        : "Update the PC or use the microphone button.");
                                continue;
                            }
                            voiceRequests.add(r.getString("request_id"));
                        }
                        out.put(r);
                        pendingCommands.add(r.getString("request_id"));
                    }
                }
                params.put("commands", out); break;
            }
            case "report_command": {
                JSONObject p = cmd.getJSONObject("params");
                String text = p.optString("text", "");
                boolean voice;
                synchronized (commands) {
                    if (!pendingCommands.remove(p.optString("request_id"))) break;   // unknown or late: ignored
                    voice = voiceRequests.remove(p.optString("request_id"));
                    if (voice) {   // clip served its purpose: drop the bytes
                        String drop = null;
                        for (Map.Entry<String, String> e : clipRequest.entrySet())
                            if (p.optString("request_id").equals(e.getValue())) { drop = e.getKey(); break; }
                        if (drop != null) { clips.remove(drop); clipRequest.remove(drop); }
                    }
                }
                String shown = text.length() > 160 ? text.substring(0, 160) : text;
                ui.commandResult(shown, voice);
                OracleListener ol = oracleListener;
                if (ol != null) ol.onOracleResult(shown);
                break;
            }
            case "revoke_access": unpair(); break;
            // Glasses link: the phone holds the Bluetooth connection to ActiveLook / ENGO glasses for this PC.
            // Pairing (owner_enabled) is the consent; the scope is the ActiveLook service only (see GlassesLink).
            case "glasses_connect": {
                if (!ownerEnabled()) throw new SecurityException("owner has not enabled Bluetooth on this device");
                if (!bleHardware()) throw new SecurityException("no BLE hardware");
                JSONObject p = cmd.optJSONObject("params"); if (p == null) p = new JSONObject();
                int seconds = p.optInt("seconds", 10);
                String hint = p.optString("name_hint", "ENGO");
                if (seconds < 1 || seconds > MAX_SCAN_SECONDS || !hint.matches("[A-Za-z0-9 _-]{1,20}")) throw new SecurityException("bounds");
                params = glasses().connect(p.optString("address", ""), hint, seconds); break;
            }
            case "glasses_write":
                params = glasses().write(cmd.getJSONObject("params").getJSONArray("chunks")); break;
            case "glasses_events": {
                JSONObject p = cmd.optJSONObject("params");
                int waitMs = p == null ? 0 : Math.max(0, Math.min(1500, p.optInt("wait_ms", 0)));
                params = glasses().status().put("events", glasses().drain(waitMs)); break;
            }
            case "glasses_info":
                params = glasses().readInfo(); break;
            case "glasses_disconnect": glasses().disconnect(); params = glasses().status(); break;
            case "set_modules": {
                JSONObject p = cmd.getJSONObject("params");
                if (p.length() == 0 || p.length() > MODULES.length) throw new SecurityException("bounds");
                java.util.Iterator<String> keys = p.keys();
                SharedPreferences.Editor ed = prefs.edit();
                while (keys.hasNext()) {
                    String k = keys.next();
                    if (!knownModule(k) || !(p.get(k) instanceof Boolean)) throw new SecurityException("unknown module");
                    ed.putBoolean("module_" + k, p.getBoolean(k));
                    Diag.log("module " + k + " " + (p.getBoolean(k) ? "on" : "off") + " (from the PC)");
                }
                ed.apply();
                ui.modulesChanged();
                params.put("modules", modules()); break;
            }
            case "set_cards": {           // device cards for the Devices page: display only, never actions
                JSONArray in = cmd.getJSONObject("params").getJSONArray("cards");
                if (in.length() > 16) throw new SecurityException("bounds");
                JSONArray out = new JSONArray();
                for (int i = 0; i < in.length(); i++) {
                    JSONObject c = in.getJSONObject(i), o = new JSONObject();
                    for (String k : new String[]{"id", "title", "kind", "state", "detail"}) {
                        String v = c.optString(k, "");
                        if (v.length() > 80) v = v.substring(0, 80);
                        o.put(k, v);
                    }
                    String tone = c.optString("tone", "");
                    o.put("tone", tone.matches("ok|warn|alert|muted") ? tone : "");
                    out.put(o);
                }
                long now = System.currentTimeMillis();
                synchronized (jsonCacheLock) { cachedCards = out; cardsLoaded = true; }
                prefs.edit().putString("cards", out.toString()).putLong("cards_at", now).apply();
                ui.cardsChanged();
                params.put("cards", out.length()); break;
            }
            case "say": {                 // spoken air-quality alert from the PC; the switch and the volume stay here
                JSONObject p = cmd.optJSONObject("params");
                String text = p == null ? "" : p.optString("text", "");
                String phoneLang = Voice.resolvedLang(ctx);
                String own = p == null ? "" : p.optString("en".equals(phoneLang) ? "text_en" : "text_fr", "");
                if (!own.isEmpty()) text = own;      // this phone's language wins over the PC's
                if (text.isEmpty() || text.length() > Voice.MAX_TEXT) throw new SecurityException("bounds");
                Voice.init(ctx);
                Voice.say(ctx, text, phoneLang);
                params.put("spoken", Voice.enabled(ctx));
                params.put("lang", phoneLang);
                break;
            }
            case "get_sessions":          // sport sessions recorded in standalone mode, handed over once
                params.put("sessions", StandaloneHub.get(ctx).takeSessions()); break;
            case "get_sensors":           // the phone's own sensors, only when the owner switched the Sensors module on
                if (!module("sensors")) throw new SecurityException("sensors module is off on this phone");
                params.put("sensors", PhoneSensors.get(ctx).snapshot()); break;
            case "get_notifications":     // messages for the glasses; empty unless the owner granted notification access
                params.put("notifications", NotifListener.accessGranted(ctx) ? NotifListener.drain() : new JSONArray()); break;
            case "bt_audio_status":
                params = BtAudioManager.get(ctx).status(); break;
            case "bt_audio_scan": {
                JSONObject p = cmd.optJSONObject("params");
                int seconds = p == null ? 8 : p.optInt("seconds", 8);
                if (seconds < 1 || seconds > MAX_SCAN_SECONDS) throw new SecurityException("bounds");
                params.put("devices", BtAudioManager.get(ctx).scan(seconds)); break;
            }
            case "bt_audio_connect": {
                JSONObject p = cmd.optJSONObject("params");
                if (p == null) p = new JSONObject();
                String addr = p.optString("address", "");
                String hint = p.optString("name_hint", "");
                boolean openSettings = p.optBoolean("open_settings", false);
                boolean useCdm = p.optBoolean("use_cdm", false);
                params = BtAudioManager.get(ctx).connect(addr, hint, openSettings, useCdm); break;
            }
            case "audio_stream_start": {
                JSONObject p = cmd.optJSONObject("params");
                if (p == null) p = new JSONObject();
                int rate = p.optInt("rate", 48000);
                int ch = p.optInt("channels", 2);
                boolean reqBt = p.optBoolean("require_bt", true);
                if ((rate != 44100 && rate != 48000) || (ch != 1 && ch != 2)) throw new SecurityException("bounds");
                String tok = AudioRelayService.startSession(ctx, rate, ch, reqBt);
                JSONObject st = BtAudioManager.get(ctx).status();
                params.put("port", AudioRelayService.AUDIO_PORT);
                params.put("token", tok);
                params.put("rate", rate);
                params.put("channels", ch);
                params.put("require_bt", reqBt);
                params.put("a2dp_connected", st.optBoolean("a2dp_connected", false));
                JSONArray a2 = new JSONArray();
                JSONArray rawA2 = st.optJSONArray("a2dp_devices");
                if (rawA2 != null) {
                    for (int i = 0; i < rawA2.length(); i++) {
                        JSONObject d = rawA2.optJSONObject(i);
                        if (d != null) a2.put(d.optString("name", d.optString("address", "Bluetooth")));
                    }
                }
                params.put("a2dp_devices", a2);
                break;
            }
            case "audio_stream_stop":
                AudioRelayService.stopSession(ctx);
                params = AudioRelayService.statusSnapshot(); break;
            case "update_info": {
                JSONObject p = cmd.optJSONObject("params");
                String base = p == null ? "" : p.optString("pc_base_url", "");
                if (base.length() > 200 || !(base.startsWith("http://") || base.startsWith("https://"))) {
                    throw new SecurityException("bounds");
                }
                prefs.edit().putString("pc_base_url", base).apply();
                if (ui != null) ui.updateInfo();
                params = new JSONObject().put("stored", !base.isEmpty()); break;
            }
            default: throw new SecurityException("unknown op");
        }
        return signed(key, cmd.getString("relay_id"), params);
    }

    /** One control from set_controls, checked field by field (the PC is trusted for the layout, not for actions). */
    private JSONObject cleanControl(JSONObject c, boolean v3) throws Exception {
        String id = c.getString("control_id"), label = c.getString("label"), kind = c.optString("kind", "button");
        if (!id.matches("[a-z0-9-]{4,40}") || label.isEmpty() || label.length() > 40) throw new SecurityException("bounds");
        if (!kind.matches(v3 ? "button|confirm|status|label|toggle|slider" : "button|confirm|status|label")) throw new SecurityException("bounds");
        String value = c.has("value") ? c.getString("value") : null;
        if (value != null && value.length() > 40) throw new SecurityException("bounds");
        JSONObject o = new JSONObject().put("control_id", id).put("label", label).put("kind", kind);
        if ("status".equals(kind)) o.put("value", value == null ? "" : value);
        if (!v3) return o;
        for (String k : new String[]{"page", "section"}) {
            String s = c.optString(k, "");
            if (s.length() > 24) throw new SecurityException("bounds");
            if (!s.isEmpty()) o.put(k, s);
        }
        String icon = c.optString("icon", ""), color = c.optString("color", ""), size = c.optString("size", "normal");
        if ((!icon.isEmpty() && !ICONS.contains(icon)) || (!color.isEmpty() && !COLORS.contains(color)) || !size.matches("normal|wide")) throw new SecurityException("bounds");
        if (!icon.isEmpty()) o.put("icon", icon);
        if (!color.isEmpty()) o.put("color", color);
        if ("wide".equals(size)) o.put("size", size);
        if ("slider".equals(kind)) {
            int lo = c.getInt("min"), hi = c.getInt("max"), step = c.optInt("step", 1);
            if (lo >= hi || step < 1 || step > hi - lo || lo < -1000 || hi > 100000) throw new SecurityException("bounds");
            o.put("min", lo).put("max", hi).put("step", step);
            if (c.has("state")) { int st = c.getInt("state"); if (st < lo || st > hi) throw new SecurityException("bounds"); o.put("state", st); }
        } else if ("toggle".equals(kind) && c.has("state")) o.put("state", c.getBoolean("state"));
        return o;
    }

    private JSONObject cleanLayout(JSONObject lay) throws Exception {
        JSONObject o = new JSONObject();
        int cols = lay.optInt("columns", 1);
        if (cols < 1 || cols > 3) throw new SecurityException("bounds");
        o.put("columns", cols);
        JSONObject th = lay.optJSONObject("theme");
        if (th != null) {
            JSONObject t = new JSONObject();
            String accent = th.optString("accent", "cyan"), bgs = th.optString("background", "dark"), den = th.optString("density", "normal");
            int radius = th.optInt("radius", 16);
            if (!COLORS.contains(accent) || !bgs.matches("dark|glass|plain|light") || !den.matches("compact|normal|large") || radius < 0 || radius > 28)
                throw new SecurityException("bounds");
            t.put("accent", accent).put("background", bgs).put("density", den).put("radius", radius);
            o.put("theme", t);
        }
        return o;
    }

    /** On-device editor: one layout edit, sent like a typed command; the PC checks it, saves it and sends the new layout. */
    String submitEdit(JSONObject edit) {
        if (layout() == null) return L.t("This screen has no custom layout yet");
        if (!editable()) return L.t("Editing from this screen is turned off on the PC");
        return submitCommand(LAYOUT_EDIT_TOKEN + edit.toString());
    }

    private JSONObject status() throws Exception {
        JSONObject perms = new JSONObject();
        perms.put("BLUETOOTH_SCAN", scanPermission()).put("BLUETOOTH_CONNECT", BtAudioManager.get(ctx).connectPermission())
                .put("owner_enabled", ownerEnabled()).put("bluetooth_on", bluetoothOn()).put("location_on", locationOn()).put("bluetooth_service", bluetoothServiceEnabled());
        JSONArray caps = new JSONArray();
        if (bleHardware()) { caps.put("ble_scan"); caps.put("glasses_link"); }
        caps.put("bt_audio");
        caps.put("audio_sink");
        caps.put("remote_controls");
        caps.put("command_submit");
        if (NotifListener.accessGranted(ctx)) caps.put("notifications");
        caps.put(Aead.VERSION);
        caps.put("modules");
        caps.put("cards");
        caps.put("controls_v3");
        if (module("sensors")) caps.put("phone_sensors");
        boolean tv = ctx.getPackageManager().hasSystemFeature(PackageManager.FEATURE_LEANBACK);
        boolean watch = ctx.getPackageManager().hasSystemFeature("android.hardware.type.watch");
        return new JSONObject().put("capabilities", caps).put("permissions", perms).put("transports", Transports.status(ctx, nsdListener != null, isRunning())).put("battery_powered", !tv)
                .put("sdk", Build.VERSION.SDK_INT).put("television", tv).put("watch", watch)
                .put("form_factor", watch ? "watch" : (tv ? "tv" : "phone")).put("full_control", fullControl())
                .put("language", L.resolved(ctx)).put("modules", modules()).put("profile", Profiles.current(ctx))
                .put("standalone", StandaloneHub.enabled(ctx)).put("app_version", appVersion()).put("version_code", versionCode())
                .put("ever_paired", everPaired()).put("direct_sync", directSyncEnabled());
    }

    /** What this Companion is, so the PC can say "update available" and offer to install the new APK over adb. */
    private String appVersion() {
        try { return ctx.getPackageManager().getPackageInfo(ctx.getPackageName(), 0).versionName; } catch (Exception e) { return ""; }
    }

    private long versionCode() {
        try {
            android.content.pm.PackageInfo i = ctx.getPackageManager().getPackageInfo(ctx.getPackageName(), 0);
            return Build.VERSION.SDK_INT >= 28 ? i.getLongVersionCode() : i.versionCode;
        } catch (Exception e) { return 0; }
    }

    private synchronized JSONObject pairRequest(JSONObject msg) throws Exception {
        if (failedPairing >= 5) throw new SecurityException("pairing locked; reopen the app");
        // Pairing starts with an on-device owner action: the app must be open on the screen
        // (same consent signal as scans). A backgrounded relay never shows a pairing code.
        if (!foreground) throw new SecurityException("open the OpenBridge Companion app on the device to allow pairing");
        long now = android.os.SystemClock.elapsedRealtime();
        boolean wantDirect = msg.optBoolean("direct", false);
        // Switching a waiting QR pairing to the on-screen code ("Show a code on the device instead") is not churn.
        boolean toTyped = !wantDirect && pendingQr && now <= pendingUntil && !"pc".equals(msg.optString("code_from"));
        if (!toTyped && lastPairRequest > 0 && now - lastPairRequest < PAIR_REQUEST_MIN_INTERVAL_MS) throw new SecurityException("pairing requested too often; wait a moment");
        String pcNonce = msg.optString("pc_nonce");
        if (!pcNonce.matches("[0-9a-f]{16,64}")) throw new SecurityException("bad nonce");
        JSONArray offered = msg.optJSONArray("pake");
        boolean cpace = false;
        for (int i = 0; offered != null && i < offered.length(); i++) cpace |= PAKE.equals(offered.optString(i));
        if (wantDirect) {
            if (!cpace) throw new SecurityException("direct sync requires CPace");
            if (!directSyncEnabled()) throw new SecurityException("direct sync is not enabled on this device");
            lastPairRequest = now;
            pendingQr = false;
            pendingDirect = true;
            pendingCode = hex(bytes(16));
            pendingRelayNonce = hex(bytes(16)); pendingPcNonce = pcNonce; pendingUntil = now + DIRECT_PAIR_TTL_MS;
            pendingPakeScalar = null; pendingPakeShare = null;
            JSONObject hello = new JSONObject().put("protocol", PROTOCOL).put("relay_id", relayId()).put("relay_nonce", pendingRelayNonce).put("declared", status())
                    .put("ever_paired", everPaired()).put("direct_sync", directSyncEnabled());
            byte[] g = Cpace.generator(pendingCode.getBytes(StandardCharsets.US_ASCII), relayId().getBytes(StandardCharsets.US_ASCII), pakeSid());
            pendingPakeScalar = Cpace.randomScalar();
            pendingPakeShare = Cpace.x25519(pendingPakeScalar, g);
            ui.code(null); ui.scan(false);
            ui.status(L.t("Direct sync requested by OpenBridge…"));
            return hello.put("pake", PAKE).put("pake_share", hex(pendingPakeShare)).put("direct_token", pendingCode);
        }
        lastPairRequest = now;
        // QR pairing (CPace only): the code comes from the PC screen, so nothing is shown here and no share is sent yet.
        pendingDirect = false;
        pendingQr = cpace && "pc".equals(msg.optString("code_from"));
        pendingCode = pendingQr ? null : String.format("%06d", random.nextInt(1_000_000));
        pendingRelayNonce = hex(bytes(16)); pendingPcNonce = pcNonce; pendingUntil = android.os.SystemClock.elapsedRealtime() + 120_000;
        JSONObject hello = new JSONObject().put("protocol", PROTOCOL).put("relay_id", relayId()).put("relay_nonce", pendingRelayNonce).put("declared", status())
                .put("ever_paired", everPaired()).put("direct_sync", directSyncEnabled());
        pendingPakeScalar = null; pendingPakeShare = null;
        if (pendingQr) {
            ui.code(null); ui.scan(true);
            return hello.put("pake", PAKE).put("awaiting", "scan");
        }
        if (cpace) {
            // CPace: our share goes out now; it reveals nothing about the code shown on screen.
            byte[] g = Cpace.generator(pendingCode.getBytes(StandardCharsets.US_ASCII), relayId().getBytes(StandardCharsets.US_ASCII), pakeSid());
            pendingPakeScalar = Cpace.randomScalar();
            pendingPakeShare = Cpace.x25519(pendingPakeScalar, g);
            hello.put("pake", PAKE).put("pake_share", hex(pendingPakeShare));
        }
        ui.code(pendingCode);
        return hello;
    }

    /** The PC asks whether the owner scanned its QR code yet; once scanned, our CPace share goes out. */
    private synchronized JSONObject pairPoll(JSONObject msg) throws Exception {
        if (!pendingQr || android.os.SystemClock.elapsedRealtime() > pendingUntil || !msg.optString("pc_nonce").equals(pendingPcNonce))
            throw new SecurityException("no QR pairing in progress");
        JSONObject hello = new JSONObject().put("protocol", PROTOCOL).put("relay_id", relayId()).put("relay_nonce", pendingRelayNonce).put("pake", PAKE);
        if (pendingPakeShare == null) return hello.put("awaiting", "scan");
        return hello.put("pake_share", hex(pendingPakeShare)).put("declared", status());
    }

    /** The owner scanned the PC's QR code (relay and nonce set) or typed its code (both null).
     *  Returns null when accepted, otherwise a short English reason for the screen (L.t translates it). */
    synchronized String scanned(String relay, String nonce, String code) {
        if (!pendingQr || android.os.SystemClock.elapsedRealtime() > pendingUntil) return "No pairing is waiting. Press Pair on the PC, then scan again.";
        if (failedPairing >= 5) return "Pairing locked; reopen the app.";
        if (pendingPakeShare != null) return "This pairing code was already used.";
        if (relay != null && !relay.equals(relayId())) return "This QR code is for another device.";
        if (nonce != null && (nonce.length() < 16 || !pendingPcNonce.startsWith(nonce))) return "This QR code is from an older pairing. Scan the one on the PC now.";
        if (code == null || !code.matches("[0-9]{8,12}")) return "Not an OpenBridge pairing code.";
        try {
            byte[] g = Cpace.generator(code.getBytes(StandardCharsets.US_ASCII), relayId().getBytes(StandardCharsets.US_ASCII), pakeSid());
            pendingPakeScalar = Cpace.randomScalar();
            pendingPakeShare = Cpace.x25519(pendingPakeScalar, g);
        } catch (Exception e) { pendingPakeScalar = null; pendingPakeShare = null; return "Pairing failed on this device; press Pair on the PC again."; }
        pendingCode = code;
        ui.scan(false);
        ui.status(L.t("Code received. Finishing the pairing with your PC…"));
        return null;
    }

    /** A QR pairing whose proof failed (typed code wrong): forget that code so the owner can scan or type again. */
    private void retryQr() {
        if (!pendingQr) return;
        pendingCode = null; pendingPakeScalar = null; pendingPakeShare = null;
        ui.scan(true);
    }

    /** Direct-sync tokens are single-use: invalidate immediately on any failed proof so no retries are possible. */
    private void invalidateDirect() {
        if (!pendingDirect) return;
        pendingCode = null; pendingPakeScalar = null; pendingPakeShare = null; pendingDirect = false;
    }

    byte[] key() {
        String k = prefs.getString("key", null);
        if (k == null) return null;
        if (k.startsWith(KeyVault.PREFIX)) return KeyVault.open(k);
        if (k.matches("[0-9a-fA-F]{64}")) {
            byte[] raw = unhex(k);
            try { prefs.edit().putString("key", KeyVault.seal(raw)).apply(); } catch (Exception ignored) { }
            return raw;
        }
        return null;
    }

    private JSONObject verify(byte[] key, JSONObject msg) throws Exception {
        String mac = msg.optString("mac");
        JSONObject body = new JSONObject(msg.toString()); body.remove("mac");
        if (!MessageDigest.isEqual(hex(hmac(key, Canon.of(body))).getBytes(), mac.getBytes())) throw new SecurityException("bad signature");
        long now = System.currentTimeMillis() / 1000;
        if (!PROTOCOL.equals(body.optString("protocol")) || now < body.getLong("issued_at") - 5 || now > body.getLong("expires_at")) throw new SecurityException("expired");
        String nonce = body.getString("nonce");
        synchronized (seen) {
            if (seen.containsKey(nonce)) throw new SecurityException("replay");
            seen.values().removeIf(exp -> exp < now);
            if (seen.size() >= MAX_NONCES) throw new SecurityException("too many live commands");
            seen.put(nonce, body.getLong("expires_at"));
        }
        return body;
    }

    /** First signed command after pair_request proves the PC knows the code shown on this screen. */
    private synchronized JSONObject confirmPairing(JSONObject msg) throws Exception {
        if (pendingCode == null || android.os.SystemClock.elapsedRealtime() > pendingUntil) {
            invalidateDirect();
            return null;
        }
        boolean wasDirect = pendingDirect;
        byte[] k;
        if (pendingPakeScalar != null) {
            // The PC asked for CPace: a legacy (PBKDF2) proof is refused for this pairing (no downgrade).
            String theirs = msg.optString("pake_share");
            if (!theirs.matches("[0-9a-f]{64}")) { invalidateDirect(); failedPairing++; retryQr(); return null; }
            byte[] ya = unhex(theirs);
            try { k = java.util.Arrays.copyOf(Cpace.isk(pendingPakeScalar, ya, pakeSid(), ya, pendingPakeShare), 32); }
            catch (SecurityException e) { invalidateDirect(); failedPairing++; retryQr(); return null; }
            catch (Exception e) { invalidateDirect(); throw e; }
        } else {
            k = derive(pendingCode, pendingRelayNonce, pendingPcNonce);
        }
        JSONObject body;
        try { body = verify(k, msg); }
        catch (SecurityException e) { invalidateDirect(); failedPairing++; retryQr(); return null; }
        catch (Exception e) { invalidateDirect(); throw e; }
        // Pairing with the on-screen code is the owner's consent: scans are enabled right away (pausable in the app).
        // A1: a fresh pairing must never inherit a stale full_control grant (process death / key loss / re-pair
        // without unpair would otherwise restore full control with no fresh consent). The owner re-allows it
        // explicitly in the app (toggleFullControl dialog); unpair() already clears the same pref.
        // CPace pairings (Companion 0.13+) always support aead1, so enforce aead1 immediately after pairing.
        boolean enforceAead = pendingPakeScalar != null;
        String storedKey = KeyVault.seal(k);
        prefs.edit().putString("key", storedKey).putBoolean("owner_enabled", true).putBoolean("require_aead", enforceAead).putBoolean("full_control", false).apply();
        BgPrefs.set(ctx, BgPrefs.KEY_EVER_PAIRED, true);
        pendingCode = null; pendingPakeScalar = null; pendingPakeShare = null; pendingDirect = false; failedPairing = 0; ui.code(null);
        if (pendingQr) { pendingQr = false; ui.scan(false); }
        synchronized (seen) { seen.clear(); replies.clear(); }   // fresh pairing = fresh message space
        ui.status(L.t(wasDirect ? "Direct sync completed with OpenBridge." : "Paired with OpenBridge. Bluetooth scans are available while this app is open."));
        return body;
    }

    private JSONObject signed(byte[] key, String relayId, JSONObject params) throws Exception {
        long now = System.currentTimeMillis() / 1000;
        JSONObject r = new JSONObject().put("protocol", PROTOCOL).put("relay_id", relayId).put("op", "reply").put("params", params)
                .put("nonce", hex(bytes(12))).put("issued_at", now).put("expires_at", now + 30);
        return r.put("mac", hex(hmac(key, Canon.of(r))));
    }

    @SuppressLint("MissingPermission")
    private JSONArray scan(int seconds) throws Exception {
        if (!bleHardware()) throw new SecurityException("no BLE hardware");
        if (!scanPermission()) throw new SecurityException("BLE scan permission not granted on this device");
        BluetoothManager m = (BluetoothManager) ctx.getSystemService(Context.BLUETOOTH_SERVICE);
        BluetoothAdapter a = m.getAdapter();
        if (!bluetoothServiceEnabled()) throw new SecurityException("The system Bluetooth app is disabled on this device");
        if (a == null || !a.isEnabled()) throw new SecurityException("Bluetooth is off on this device");
        if (!locationOn()) throw new SecurityException("Location is off; Android 11 and older require it for Bluetooth scans");
        BluetoothLeScanner s = a.getBluetoothLeScanner();
        Map<String, JSONObject> found = new LinkedHashMap<>();
        ScanCallback cb = new ScanCallback() {
            @Override public void onScanResult(int type, ScanResult r) {
                synchronized (found) {
                    if (found.size() >= MAX_OBSERVATIONS && !found.containsKey(r.getDevice().getAddress())) return;
                    try {
                        JSONObject o = new JSONObject().put("address", r.getDevice().getAddress()).put("rssi", r.getRssi());
                        if (r.getScanRecord() != null) {
                            String name = r.getScanRecord().getDeviceName();
                            if (name != null) o.put("name", name.length() > 60 ? name.substring(0, 60) : name);
                            JSONArray ids = new JSONArray(); SparseArray<byte[]> md = r.getScanRecord().getManufacturerSpecificData();
                            for (int i = 0; md != null && i < md.size() && i < 8; i++) ids.put(md.keyAt(i));
                            o.put("company_ids", ids);
                            JSONArray uu = new JSONArray();
                            if (r.getScanRecord().getServiceUuids() != null) for (ParcelUuid u : r.getScanRecord().getServiceUuids()) { if (uu.length() < 12) uu.put(u.toString()); }
                            o.put("service_uuids", uu);
                        }
                        found.put(r.getDevice().getAddress(), o);
                    } catch (Exception ignored) { }
                }
            }
        };
        scanning = true;
        ui.status("Scanning Bluetooth LE for " + seconds + " s at OpenBridge's request…");
        s.startScan(null, new ScanSettings.Builder().setScanMode(ScanSettings.SCAN_MODE_LOW_LATENCY).build(), cb);
        try {
            long end = System.currentTimeMillis() + seconds * 1000L;
            while (scanning && System.currentTimeMillis() < end) Thread.sleep(100);
        } finally {
            try { s.stopScan(cb); } catch (Exception ignored) { }
            scanning = false;
        }
        ui.status("Scan finished. " + found.size() + " advertiser(s) reported to OpenBridge.");
        JSONArray out = new JSONArray(); synchronized (found) { for (JSONObject o : found.values()) out.put(o); }
        return out;
    }

    static final String PAKE = "cpace1";
    private byte[] pakeSid() { return (pendingRelayNonce + pendingPcNonce).getBytes(StandardCharsets.US_ASCII); }

    static byte[] derive(String code, String relayNonce, String pcNonce) throws Exception {
        PBEKeySpec spec = new PBEKeySpec(code.toCharArray(), (relayNonce + pcNonce).getBytes(StandardCharsets.UTF_8), 200_000, 256);
        return SecretKeyFactory.getInstance("PBKDF2WithHmacSHA256").generateSecret(spec).getEncoded();
    }
    static byte[] hmac(byte[] key, String body) throws Exception {
        Mac m = Mac.getInstance("HmacSHA256"); m.init(new SecretKeySpec(key, "HmacSHA256")); return m.doFinal(body.getBytes(StandardCharsets.UTF_8));
    }
    private byte[] bytes(int n) { byte[] b = new byte[n]; random.nextBytes(b); return b; }
    static String hex(byte[] b) { StringBuilder s = new StringBuilder(); for (byte x : b) s.append(String.format("%02x", x)); return s.toString(); }
    static byte[] unhex(String s) { byte[] b = new byte[s.length() / 2]; for (int i = 0; i < b.length; i++) b[i] = (byte) Integer.parseInt(s.substring(2 * i, 2 * i + 2), 16); return b; }
}
