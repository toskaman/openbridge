package fr.openbridge.companion;

import android.app.Activity;
import android.bluetooth.BluetoothAdapter;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.res.ColorStateList;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.Drawable;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.LayerDrawable;
import android.graphics.drawable.StateListDrawable;
import android.media.AudioFormat;
import android.media.AudioRecord;
import android.media.MediaRecorder;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.provider.Settings;
import android.speech.tts.TextToSpeech;
import android.speech.tts.UtteranceProgressListener;
import android.text.Editable;
import android.text.SpannableString;
import android.text.Spanned;
import android.text.TextUtils;
import android.text.TextWatcher;
import android.text.style.ForegroundColorSpan;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.inputmethod.EditorInfo;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;
import java.io.ByteArrayOutputStream;
import java.text.SimpleDateFormat;
import java.util.ArrayDeque;
import java.util.Date;
import java.util.Locale;

/**
 * Voice-first companion screen: a living 3D orb reacts to the mic, to speech and to every relay event;
 * typing, live state, controls and setup sit underneath. The relay runs while this app is open and keeps
serving in the background once started (foreground service, notification shown). Bluetooth scans stay
foreground-only by design: opening the app is the owner's consent to scan.
 */
public class MainActivity extends Activity implements RelayServer.Ui {
    // ---- palette (instance fields: loaded from Settings > Appearance in onCreate) ---------------------------
    private int BG_TOP, BG_MID, BG_BOTTOM, GLASS, GLASS_HI, GLASS_LINE, BTN_FILL, BTN_FILL_OFF,
            TEXT, MUTED, FAINT, CYAN, VIOLET, MAGENTA, OK, WARN, INK, ERR, DANGER_INK, FOCUS_RING, BTN_R;
    private boolean LIGHT, HUD;
    private int lookRev;

    private void loadTheme() {
        Themes.Theme t = Themes.apply(this);
        BG_TOP = t.bgTop; BG_MID = t.bgMid; BG_BOTTOM = t.bgBottom;
        GLASS = t.glass; GLASS_LINE = t.glassLine;
        BTN_FILL = Look.BTN_FILL; BTN_FILL_OFF = Look.BTN_FILL_OFF;
        GLASS_HI = t.light ? GLASS : BTN_FILL;
        TEXT = t.text; MUTED = t.muted; FAINT = t.faint;
        CYAN = t.accent; VIOLET = t.accent2; MAGENTA = t.accent2;
        OK = t.ok; WARN = t.warn; INK = t.ink; ERR = t.err;
        DANGER_INK = t.light ? t.err : Look.mix(t.err, t.text, 0.18f);
        FOCUS_RING = t.light ? t.accent : Look.mix(t.accent, t.text, 0.22f);
        BTN_R = Themes.btnRadius(this);
        LIGHT = t.light;
        HUD = Look.HUD;
    }

    /** Tonal surface step derived from GLASS toward TEXT (opaque, hue-consistent on dark and light themes). */
    private int glassA(int alpha) {
        return Look.mix(GLASS, TEXT, Math.max(0f, Math.min(1f, alpha / 255f)));
    }
    private static final int STYLE_NORMAL = 0, STYLE_PRIMARY = 1, STYLE_TOGGLE = 2, STYLE_DANGER = 3;
    /** UI-thread only: SimpleDateFormat is not thread-safe; accessed exclusively inside runOnUiThread in log(). */
    private static final SimpleDateFormat LOG_TIME = new SimpleDateFormat("HH:mm:ss", Locale.getDefault());

    private RelayServer relay;
    private boolean tv, watch;

    // Voice presence
    private VoiceOrbView orb;
    private TextView stateLabel, caption, chip;
    // Input
    private EditText commandInput;
    private GlyphButton mic, send;
    private TextView commandResult;
    // Pairing
    private LinearLayout codeCard, scanRow, pairGuide;
    private TextView pairWifi, pairDirectHint;
    private TextView code, codeHint;
    private static final int QR_SCAN = 41;
    // Controls
    private LinearLayout controlsCard, controlsBox;
    private TextView resultText;
    private String renderedControls = "";
    // Live info
    private TextView linkValue, linkDot, btValue, btDot, scanValue, scanDot, ctrlValue, ctrlDot, deviceLine;
    private LinearLayout feed;
    private final ArrayDeque<String[]> events = new ArrayDeque<>();
    // System
    private LinearLayout systemBody, checklist;
    private TextView systemToggle, statusLine;
    private boolean systemOpen, systemTouched;
    private Button setup, bluetooth, location, permission, enable, unpair, fullctl, background, directSync, messages, language, engoWatchBtn, quitApp;
    private boolean setupRunning;
    private long backgroundLastTap;
    private ScrollView scroll;
    // Live data flows
    private FlowOverlayView flows;
    // Station ambient view (station mode + 10 idle minutes): clock + status + alerts over a black screen.
    private View contentView, ambientView;
    private TextView ambientClock, ambientStatus;
    private long lastTouch;
    private boolean inAmbient;
    private static final java.text.SimpleDateFormat AMBIENT_CLOCK =
            new java.text.SimpleDateFormat("HH:mm", java.util.Locale.getDefault());
    private TextView flowOut, flowIn;
    // Wide-tablet command center: status ribbon + embedded device rows (built only when Look.wide()).
    private TextView ribPc, ribWifi, ribProf, ribBatt, ribGlas, ribRelay;
    private LinearLayout devBox;
    private String devKey = "";
    private Button flowsBtn, oracleBtn;
    private LinearLayout glassesRow;

    // Live state that drives the orb
    private volatile boolean speaking;
    private boolean codeShown, scanning, relayFailed;
    private long thinkingUntil;

    // Voice capture
    private static final int VOICE_PERM = 11;
    private static final int VOICE_RATE = 16000, VOICE_MAX_S = 15;
    private Thread recordThread;
    private volatile boolean recording;
    private volatile int recordGen;
    private TextToSpeech tts;
    private final Handler h = new Handler(android.os.Looper.getMainLooper());
    private boolean started;
    private final Runnable flowsLoop = new Runnable() {
        @Override public void run() {
            if (!started || isFinishing() || isDestroyed()) return;
            renderFlows();
            if (started && !isFinishing() && !isDestroyed()) h.postDelayed(this, 300);
        }
    };
    private final Runnable orbLoop = new Runnable() {
        int tick;
        @Override public void run() {
            if (!started || isFinishing() || isDestroyed()) return;
            if (++tick % 5 == 0) { String s = relay.expirePending(); if (s != null) { showResult(s, null, true); log(s); orb.pulse(); } renderBusy(); refreshDevRows(false); if (tick % 30 == 0) refreshRibbon(); }
            updateOrb();
            if (inAmbient) updateAmbient();
            else if (StationMode.on(MainActivity.this) && lastTouch > 0
                    && android.os.SystemClock.uptimeMillis() - lastTouch > 600_000) enterAmbient();
            if (started && !isFinishing() && !isDestroyed()) h.postDelayed(this, 1000);
        }
    };

    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        CompanionExit.onUserLaunch(this);
        L.init(this);                                   // Settings > Language / Langue: Auto, Français, English
        loadTheme();                                    // Settings > Appearance: theme + button shape
        lookRev = Themes.epoch();
        tv = getPackageManager().hasSystemFeature(PackageManager.FEATURE_LEANBACK);
        watch = getPackageManager().hasSystemFeature("android.hardware.type.watch");
        relay = RelayServer.get(this, this);
        styleSystemBars();

        // ---- presence: header + orb + state + caption --------------------------------------------------
        LinearLayout header = new LinearLayout(this); header.setGravity(Gravity.CENTER_VERTICAL);
        LinearLayout titles = new LinearLayout(this); titles.setOrientation(LinearLayout.VERTICAL);
        TextView brand = text("OPENBRIDGE", 11, true, CYAN); brand.setLetterSpacing(0.24f);
        if (HUD) brand.setTypeface(Typeface.MONOSPACE, Typeface.BOLD);
        titles.addView(brand);
        TextView companionTitle = HUD
                ? text(L.t("Companion").toUpperCase(Locale.ROOT), tv ? 22 : watch ? 18 : 20, false, TEXT)
                : text(L.t("Companion"), tv ? 26 : watch ? 20 : 24, true, TEXT);
        if (HUD) {
            companionTitle.setTypeface(Typeface.MONOSPACE, Typeface.BOLD);
            companionTitle.setLetterSpacing(0.08f);
        } else {
            companionTitle.setLetterSpacing(-0.02f);
        }
        titles.addView(companionTitle);
        chip = text("", HUD ? 11 : 12, !HUD, MUTED); chip.setPadding(dp(12), dp(6), dp(12), dp(6));
        if (HUD) {
            chip.setTypeface(Typeface.MONOSPACE, Typeface.BOLD);
            chip.setLetterSpacing(0.10f);
        } else {
            chip.setLetterSpacing(0.08f);
        }
        if (watch) {
            // 240dp round screen: titles and status chip stacked and centered, never side by side.
            header.setOrientation(LinearLayout.VERTICAL); header.setGravity(Gravity.CENTER_HORIZONTAL);
            brand.setGravity(Gravity.CENTER);
            TextView comp = (TextView) titles.getChildAt(1); comp.setGravity(Gravity.CENTER);
            titles.setGravity(Gravity.CENTER_HORIZONTAL);
            header.addView(titles);
            LinearLayout.LayoutParams chipLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            chipLp.topMargin = dp(8); chipLp.gravity = Gravity.CENTER_HORIZONTAL;
            header.addView(chip, chipLp);
        } else {
            header.addView(titles, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));
            header.addView(chip);
        }
        // Settings entry point, always one tap away (the pages grid sits far below on tablets).
        Button gearBtn = button("", PillIcon.GEAR, CYAN, STYLE_NORMAL);
        gearBtn.setContentDescription(L.t("Settings"));
        gearBtn.setGravity(Gravity.CENTER);   // icon-only: center the gear, drop the text padding
        int gp = dp(12);
        gearBtn.setPadding(gp, dp(8), gp, dp(8));
        gearBtn.setCompoundDrawablePadding(0);
        gearBtn.setMinHeight(dp(48)); gearBtn.setMinimumHeight(dp(48));
        gearBtn.setMinWidth(dp(48)); gearBtn.setMinimumWidth(dp(48));
        gearBtn.setFocusable(true);
        gearBtn.setOnClickListener(v -> startActivity(new Intent(this, SettingsActivity.class)));
        Button quitBtn = button("", PillIcon.POWER, ERR, STYLE_DANGER);
        quitBtn.setContentDescription(L.t("Quit app"));
        quitBtn.setGravity(Gravity.CENTER);
        quitBtn.setPadding(gp, dp(8), gp, dp(8));
        quitBtn.setCompoundDrawablePadding(0);
        quitBtn.setMinHeight(dp(48)); quitBtn.setMinimumHeight(dp(48));
        quitBtn.setMinWidth(dp(48)); quitBtn.setMinimumWidth(dp(48));
        quitBtn.setFocusable(true);
        quitBtn.setOnClickListener(v -> CompanionExit.confirmAndQuit(this));
        if (watch) {
            LinearLayout hdrBtns = new LinearLayout(this);
            hdrBtns.setOrientation(LinearLayout.HORIZONTAL);
            hdrBtns.setGravity(Gravity.CENTER);
            hdrBtns.addView(gearBtn);
            LinearLayout.LayoutParams qlp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            qlp.leftMargin = dp(8);
            hdrBtns.addView(quitBtn, qlp);
            LinearLayout.LayoutParams hlp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            hlp.topMargin = dp(6); hlp.gravity = Gravity.CENTER_HORIZONTAL;
            header.addView(hdrBtns, hlp);
        } else {
            LinearLayout.LayoutParams glp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            glp.leftMargin = dp(8);
            header.addView(gearBtn, glp);
            LinearLayout.LayoutParams qlp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            qlp.leftMargin = dp(8);
            header.addView(quitBtn, qlp);
        }

        orb = new VoiceOrbView(this);
        orb.setLight(LIGHT);
        orb.setHud(HUD);
        orb.setOnClickListener(v -> toggleRecord());          // tap the orb to talk
        orb.setFocusable(false);

        stateLabel = text("", 12, !HUD, CYAN); stateLabel.setGravity(Gravity.CENTER); stateLabel.setLetterSpacing(0.24f);
        if (HUD) stateLabel.setTypeface(Typeface.MONOSPACE, Typeface.BOLD);
        caption = text("", tv ? 24 : 20, false, TEXT, "sans-serif-light"); caption.setGravity(Gravity.CENTER);
        caption.setLineSpacing(0f, 1.25f); caption.setPadding(dp(8), dp(8), dp(8), 0); caption.setMaxLines(4);

        // ---- input bar -------------------------------------------------------------------------------
        LinearLayout bar = new LinearLayout(this); bar.setGravity(Gravity.CENTER_VERTICAL);
        bar.setPadding(dp(watch ? 12 : 16), dp(6), dp(watch ? 6 : 8), dp(6));
        bar.setBackground(HUD
                ? HudFrame.button(this, GLASS_HI, GLASS_LINE, CYAN, false)
                : round(GLASS_HI, GLASS_LINE, BTN_R <= 4 ? 8 : Math.max(24, BTN_R)));
        commandInput = new EditText(this); commandInput.setHint(watch ? L.t("Ask OpenBridge…") : L.t("Ask OpenBridge…  e.g. Start my vacuum"));
        commandInput.setTextColor(TEXT); commandInput.setHintTextColor(FAINT); commandInput.setBackground(null);
        if (HUD) {
            commandInput.setTypeface(Typeface.MONOSPACE);
            commandInput.setTextSize(TypedValue.COMPLEX_UNIT_SP, tv ? 17 : watch ? 13 : 14);
        } else {
            commandInput.setTextSize(TypedValue.COMPLEX_UNIT_SP, tv ? 19 : watch ? 14 : 16);
        }
        commandInput.setSingleLine(true);
        commandInput.setImeOptions(EditorInfo.IME_ACTION_SEND);
        commandInput.setOnEditorActionListener((v, id, e) -> {
            if (id == EditorInfo.IME_ACTION_SEND || (e != null && e.getKeyCode() == KeyEvent.KEYCODE_ENTER && e.getAction() == KeyEvent.ACTION_DOWN)) { sendCommand(); return true; }
            return false;
        });
        commandInput.addTextChangedListener(new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int a, int c, int d) { }
            @Override public void onTextChanged(CharSequence s, int a, int c, int d) { orb.bump(0.22f); }
            @Override public void afterTextChanged(Editable s) { send.setActive(s.toString().trim().length() > 0); }
        });
        bar.addView(commandInput, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));
        int gs = dp(tv ? 56 : watch ? 40 : 48);
        int gGap = dp(watch ? 4 : 8);
        mic = new GlyphButton(this, GlyphButton.MIC, MAGENTA);
        mic.setLight(LIGHT);
        mic.setOnClickListener(v -> toggleRecord());
        LinearLayout.LayoutParams micLp = new LinearLayout.LayoutParams(gs, gs); micLp.leftMargin = gGap;
        bar.addView(mic, micLp);
        send = new GlyphButton(this, GlyphButton.SEND, CYAN);
        send.setLight(LIGHT);
        send.setOnClickListener(v -> sendCommand());
        LinearLayout.LayoutParams sendLp = new LinearLayout.LayoutParams(gs, gs); sendLp.leftMargin = gGap;
        bar.addView(send, sendLp);
        commandResult = text("", HUD ? 12 : 13, false, MUTED); commandResult.setGravity(Gravity.CENTER); commandResult.setPadding(0, dp(8), 0, 0);
        commandResult.setMaxLines(2); commandResult.setEllipsize(TextUtils.TruncateAt.END);
        if (HUD) commandResult.setTypeface(Typeface.MONOSPACE);

        // ---- live flows: legend + toggle ---------------------------------------------------------------
        LinearLayout legend = new LinearLayout(this); legend.setGravity(Gravity.CENTER);
        if (watch) legend.setOrientation(LinearLayout.VERTICAL);
        flowOut = text("", HUD ? 11 : 12, !HUD, flowInk(FlowOverlayView.C_OUT));
        flowIn = text("", HUD ? 11 : 12, !HUD, flowInk(FlowOverlayView.C_IN));
        int legendRadius = BTN_R <= 4 ? 6 : 16;
        for (TextView tv0 : new TextView[]{flowOut, flowIn}) {
            int col = tv0 == flowOut ? FlowOverlayView.C_OUT : FlowOverlayView.C_IN;
            tv0.setPadding(dp(12), dp(6), dp(12), dp(6));
            tv0.setMaxLines(2); tv0.setEllipsize(TextUtils.TruncateAt.END);   // narrow rails wrap instead of clipping
            if (HUD) {
                tv0.setTypeface(Typeface.MONOSPACE, Typeface.BOLD);
                tv0.setLetterSpacing(0.04f);
                tv0.setBackground(HudFrame.row(this,
                        Look.mix(GLASS, col, 0.12f),
                        Look.mix(GLASS_LINE, col, 0.45f),
                        col));
            } else {
                tv0.setBackground(round(Look.mix(GLASS, col, LIGHT ? 0.10f : 0.14f),
                        Look.mix(GLASS_LINE, col, 0.48f), legendRadius));
            }
            LinearLayout.LayoutParams lp0 = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            if (tv0 == flowIn) { if (watch) lp0.topMargin = dp(8); else lp0.leftMargin = dp(8); }
            legend.addView(tv0, lp0);
        }
        flowsBtn = button(L.t("View flows"), PillIcon.FLOWS, FlowOverlayView.C_OUT, STYLE_TOGGLE);
        flowsBtn.setOnClickListener(v -> {
            boolean on = !flows.showFlows();
            flows.setShowFlows(on);
            getSharedPreferences("ui", MODE_PRIVATE).edit().putBoolean("show_flows", on).apply();
            setToggle(flowsBtn, on);
            log(on ? L.t("Flow view on") : L.t("Flow view off"));
        });
        oracleBtn = button(L.t("Oracle ENGO"), PillIcon.SPARK, MAGENTA, STYLE_PRIMARY);
        oracleBtn.setOnClickListener(v -> {
            String lang = "fr".equals(L.resolved(this)) ? "fr-FR" : "en-US";
            startActivity(new Intent(this, OracleVoiceActivity.class).putExtra("oracle_lang", lang));
        });
        LinearLayout flowRow = new LinearLayout(this); flowRow.setOrientation(LinearLayout.VERTICAL); flowRow.setGravity(Gravity.CENTER_HORIZONTAL);
        flowRow.setPadding(0, dp(16), 0, 0);
        flowRow.addView(legend);
        LinearLayout.LayoutParams obl = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        obl.topMargin = dp(8);
        flowRow.addView(oracleBtn, obl);
        oracleBtn.setVisibility(RelayServer.get(this, null).moduleOracle() ? View.VISIBLE : View.GONE);
        // Glasses navigation: the ENGO 3 has a single input (double tap = next); open / back / home come from here.
        glassesRow = new LinearLayout(this); glassesRow.setGravity(Gravity.CENTER_HORIZONTAL);
        String[][] gbs = new String[][]{{"next", L.t("Next")}, {"ok", L.t("Open")}, {"back", L.t("Back")}, {"home", L.t("Home")}};
        // Narrow phones (<420dp, FR labels): 2x2 pad so labels never wrap; else a single row of 4.
        boolean narrowPad = getResources().getConfiguration().screenWidthDp < 420;
        glassesRow.setOrientation(narrowPad ? LinearLayout.VERTICAL : LinearLayout.HORIZONTAL);
        LinearLayout padRow = null;
        for (int i = 0; i < gbs.length; i++) {
            if (narrowPad && i % 2 == 0) {
                padRow = new LinearLayout(this); padRow.setOrientation(LinearLayout.HORIZONTAL);
                LinearLayout.LayoutParams prl = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
                if (i > 0) prl.topMargin = dp(8);
                glassesRow.addView(padRow, prl);
            }
            String[] gb = gbs[i];
            Button bt = button(gb[1], PillIcon.SPARK, MAGENTA, STYLE_PRIMARY);
            final String ev = gb[0];
            bt.setOnClickListener(v -> RelayServer.get(this, null).glasses().button(ev));
            LinearLayout.LayoutParams gl = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
            if (narrowPad ? i % 2 == 1 : i > 0) gl.leftMargin = dp(8);
            (narrowPad ? padRow : glassesRow).addView(bt, gl);
        }
        LinearLayout.LayoutParams grl = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        grl.topMargin = dp(8);
        flowRow.addView(glassesRow, grl);
        glassesRow.setVisibility("READY".equals(RelayServer.get(this, null).glasses().state()) ? View.VISIBLE : View.GONE);
        // Pages: glasses (live screen, remote), devices, phone sensors, settings (modules, profiles, messages, AI).
        LinearLayout pages = new LinearLayout(this); pages.setOrientation(LinearLayout.VERTICAL);
        Object[][] defs = tv ? new Object[][]{{L.t("Devices"), DevicesActivity.class}, {L.t("Settings"), SettingsActivity.class}}
                : watch ? new Object[][]{{L.t("Glasses"), GlassesActivity.class}, {L.t("Devices"), DevicesActivity.class}}
                : new Object[][]{{L.t("Glasses"), GlassesActivity.class}, {L.t("PC Audio"), AudioActivity.class},
                                 {L.t("Devices"), DevicesActivity.class}, {L.t("Sensors"), SensorsActivity.class},
                                 {L.t("Settings"), SettingsActivity.class}};
        LinearLayout prow = null;
        for (int i = 0; i < defs.length; i++) {
            if (i % 2 == 0) {
                prow = new LinearLayout(this); prow.setOrientation(LinearLayout.HORIZONTAL);
                LinearLayout.LayoutParams rowLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
                if (i > 0) rowLp.topMargin = dp(8);
                pages.addView(prow, rowLp);
            }
            Button pb = button((String) defs[i][0], pageIcon((Class<?>) defs[i][1]), VIOLET, STYLE_NORMAL);
            final Class<?> target = (Class<?>) defs[i][1];
            pb.setOnClickListener(v -> startActivity(new Intent(this, target)));
            LinearLayout.LayoutParams pl = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
            if (i % 2 == 1) pl.leftMargin = dp(8);
            prow.addView(pb, pl);
        }
        LinearLayout.LayoutParams pgl = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        pgl.topMargin = dp(8);
        flowRow.addView(pages, pgl);
        LinearLayout.LayoutParams fbl = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        fbl.topMargin = dp(8);
        flowRow.addView(flowsBtn, fbl);
        flows = new FlowOverlayView(this);
        flows.setAnchor(orb);
        flows.setShowFlows(getSharedPreferences("ui", MODE_PRIVATE).getBoolean("show_flows", true));
        setToggle(flowsBtn, flows.showFlows());

        // ---- pairing code ----------------------------------------------------------------------------
        codeCard = card(); codeCard.setGravity(Gravity.CENTER_HORIZONTAL); codeCard.setVisibility(View.GONE);
        codeCard.setBackground(HUD
                ? HudFrame.card(this, Look.mix(GLASS, WARN, 0.10f), Look.mix(GLASS_LINE, WARN, 0.55f), WARN, true)
                : round(Look.mix(GLASS, WARN, LIGHT ? 0.08f : 0.12f),
                        Look.mix(GLASS_LINE, WARN, 0.55f), cardRadius()));
        codeHint = text(L.t("ENTER THIS CODE IN OPENBRIDGE ON YOUR PC"), 11, !HUD, WARN); codeHint.setGravity(Gravity.CENTER);
        if (HUD) {
            codeHint.setTypeface(Typeface.MONOSPACE, Typeface.BOLD);
            codeHint.setLetterSpacing(0.14f);
        } else {
            codeHint.setLetterSpacing(0.16f);
        }
        code = HUD
                ? text("", tv ? 54 : 44, false, TEXT)
                : text("", tv ? 64 : 52, false, TEXT, "sans-serif-thin");
        if (HUD) code.setTypeface(Typeface.MONOSPACE, Typeface.BOLD);
        code.setGravity(Gravity.CENTER); code.setLetterSpacing(0.18f);
        // QR pairing: the PC shows a QR code; scan it here (or type the code printed under it on TVs and watches).
        scanRow = new LinearLayout(this); scanRow.setGravity(Gravity.CENTER); scanRow.setVisibility(View.GONE);
        scanRow.setPadding(0, dp(8), 0, 0);
        Button scanQr = button(L.t("Scan the QR code"), true), typeCode = button(L.t("Type the code"), false);
        scanQr.setOnClickListener(v -> startQrScan()); typeCode.setOnClickListener(v -> typePairCode());
        if (!tv && !watch) scanRow.addView(scanQr);
        LinearLayout.LayoutParams typeLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        if (!tv && !watch) typeLp.leftMargin = dp(8);
        scanRow.addView(typeCode, typeLp);
        codeCard.addView(codeHint); codeCard.addView(code); codeCard.addView(scanRow);

        // ---- guided pairing (shown only while unpaired): 3 plain steps, no jargon ----------------------
        pairGuide = card();
        pairGuide.addView(sectionTitle(L.t("PAIR WITH YOUR PC"), null));
        pairGuide.addView(text("1.  " + L.t("Open OpenBridge on your PC"), 14, false, TEXT));
        pairWifi = text("", 14, false, TEXT);
        pairGuide.addView(pairWifi);
        pairGuide.addView(text("3.  " + L.t("Click Pair on the PC, then scan its QR code"), 14, false, TEXT));
        LinearLayout pairBtns = new LinearLayout(this);
        pairBtns.setOrientation(LinearLayout.HORIZONTAL);
        Button gScan = button(L.t("Scan the QR code"), PillIcon.GRID, CYAN, STYLE_PRIMARY);
        gScan.setOnClickListener(v -> startQrScan());
        Button gType = button(L.t("Type the code"), -1, CYAN, STYLE_NORMAL);
        gType.setOnClickListener(v -> typePairCode());
        if (!tv && !watch) pairBtns.addView(gScan, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        LinearLayout.LayoutParams gtl = new LinearLayout.LayoutParams(
                (!tv && !watch) ? 0 : ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        if (!tv && !watch) gtl.leftMargin = dp(8);
        pairBtns.addView(gType, gtl);
        LinearLayout.LayoutParams pbl = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        pbl.topMargin = dp(12);
        pairGuide.addView(pairBtns, pbl);
        pairDirectHint = text(L.t("Direct sync enabled: click Sync without code in OpenBridge on your PC."), 12, false, CYAN);
        LinearLayout.LayoutParams pdhl = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        pdhl.topMargin = dp(10);
        pairDirectHint.setVisibility(View.GONE);
        pairGuide.addView(pairDirectHint, pdhl);
        pairGuide.setVisibility(View.GONE);

        // ---- controls --------------------------------------------------------------------------------
        controlsCard = card(); controlsCard.setVisibility(View.GONE);
        resultText = text("", 13, false, OK); resultText.setPadding(dp(12), dp(8), dp(12), dp(8));
        if (HUD) resultText.setTypeface(Typeface.MONOSPACE);
        resultText.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        resultText.setVisibility(View.GONE);
        controlsCard.addView(resultText);
        controlsCard.addView(sectionTitle(L.t("QUICK CONTROLS"), L.t("hold to send")));
        controlsBox = new LinearLayout(this); controlsBox.setOrientation(LinearLayout.VERTICAL); controlsCard.addView(controlsBox);

        // ---- live info -------------------------------------------------------------------------------
        LinearLayout live = card();
        live.addView(sectionTitle(L.t("LIVE"), null));
        TextView[] t;
        if (watch) {
            // Round 240dp screens: one full-width tile per row, no hyphenated values.
            LinearLayout col = new LinearLayout(this); col.setOrientation(LinearLayout.VERTICAL);
            t = tile(col, L.t("LINK")); linkValue = t[0]; linkDot = t[1];
            t = tile(col, L.t("BLUETOOTH")); btValue = t[0]; btDot = t[1];
            t = tile(col, L.t("SCANS")); scanValue = t[0]; scanDot = t[1];
            t = tile(col, L.t("CONTROLS")); ctrlValue = t[0]; ctrlDot = t[1];
            live.addView(col);
        } else {
            LinearLayout r1 = new LinearLayout(this), r2 = new LinearLayout(this);
            t = tile(r1, L.t("LINK")); linkValue = t[0]; linkDot = t[1];
            t = tile(r1, L.t("BLUETOOTH")); btValue = t[0]; btDot = t[1];
            t = tile(r2, L.t("SCANS")); scanValue = t[0]; scanDot = t[1];
            t = tile(r2, L.t("CONTROLS")); ctrlValue = t[0]; ctrlDot = t[1];
            live.addView(r1); live.addView(spacer(8)); live.addView(r2);
        }
        deviceLine = text("", HUD ? 11 : 12, false, FAINT); deviceLine.setPadding(dp(2), dp(12), 0, 0);
        if (HUD) {
            deviceLine.setTypeface(Typeface.MONOSPACE);
            deviceLine.setLetterSpacing(0.03f);
        }
        live.addView(deviceLine);

        LinearLayout activity = card();
        activity.addView(sectionTitle(L.t("ACTIVITY"), null));
        feed = new LinearLayout(this); feed.setOrientation(LinearLayout.VERTICAL); activity.addView(feed);

        // ---- system & permissions (collapsible) ------------------------------------------------------
        LinearLayout system = card();
        LinearLayout sysHead = new LinearLayout(this); sysHead.setGravity(Gravity.CENTER_VERTICAL);
        sysHead.setFocusable(true); sysHead.setClickable(true); sysHead.setPadding(dp(4), dp(8), dp(4), dp(8));
        sysHead.setBackground(focusOnly(BTN_R <= 4 ? 6 : 12));
        TextView sysTitle = HUD
                ? hudMicroLabel(L.t("SYSTEM & PERMISSIONS"))
                : text(L.t("SYSTEM & PERMISSIONS"), 11, true, MUTED);
        if (!HUD) sysTitle.setLetterSpacing(0.16f);
        sysHead.addView(sysTitle, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));
        systemToggle = text(L.t("Show"), HUD ? 12 : 13, !HUD, CYAN);
        if (HUD) {
            systemToggle.setTypeface(Typeface.MONOSPACE, Typeface.BOLD);
            systemToggle.setLetterSpacing(0.06f);
        }
        sysHead.addView(systemToggle);
        sysHead.setOnClickListener(v -> { systemTouched = true; systemOpen = !systemOpen; renderSystem(); });
        system.addView(sysHead);
        systemBody = new LinearLayout(this); systemBody.setOrientation(LinearLayout.VERTICAL);
        if (HUD) systemBody.setPadding(0, dp(6), 0, 0);
        checklist = new LinearLayout(this); checklist.setOrientation(LinearLayout.VERTICAL); systemBody.addView(checklist);
        systemBody.addView(spacer(8));
        setup = button(L.t("Set up everything"), PillIcon.GEAR, CYAN, STYLE_PRIMARY);
        bluetooth = button(L.t("Turn on Bluetooth"), PillIcon.BLUETOOTH, CYAN, STYLE_NORMAL);
        location = button(String.format(L.t("Turn on location (needed by Android %s)"), Build.VERSION.RELEASE), PillIcon.PIN, CYAN, STYLE_NORMAL);
        permission = button(L.t("Allow Bluetooth scanning"), PillIcon.SHIELD, CYAN, STYLE_NORMAL);
        enable = button(L.t("Bluetooth scans"), PillIcon.HOLD, OK, STYLE_TOGGLE);
        unpair = button(L.t("Remove pairing"), PillIcon.UNLINK, ERR, STYLE_DANGER);
        fullctl = button(L.t("Full control"), PillIcon.FLOWS, WARN, STYLE_TOGGLE);
        background = button(L.t("Background relay"), PillIcon.BOLT, CYAN, STYLE_TOGGLE);
        directSync = button(L.t("Direct sync without code"), PillIcon.BOLT, CYAN, STYLE_TOGGLE);
        messages = button(L.t("Messages on my glasses"), PillIcon.SPARK, CYAN, STYLE_NORMAL);
        messages.setOnClickListener(v -> {
            // Android asks the owner directly; OpenBridge cannot grant this to itself.
            startActivity(new Intent("android.settings.ACTION_NOTIFICATION_LISTENER_SETTINGS"));
            log("Allow \"OpenBridge glasses messages\" to show Discord, Telegram and SMS on your glasses");
        });
        language = button(L.label(this), PillIcon.SPARK, CYAN, STYLE_NORMAL);
        language.setOnClickListener(v -> { L.cycle(this); recreate(); });     // applied at once, no restart
        for (Button x : new Button[]{language, setup, bluetooth, location, permission, enable, fullctl, background}) { systemBody.addView(x); systemBody.addView(spacer(8)); }
        LinearLayout.LayoutParams dslp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        dslp.bottomMargin = dp(8);
        directSync.setVisibility(View.GONE);
        systemBody.addView(directSync, dslp);
        systemBody.addView(messages); systemBody.addView(spacer(8));
        if (watch) {
            engoWatchBtn = button(L.t("ENGO 3 Controls"), PillIcon.GLASSES, MAGENTA, STYLE_PRIMARY);
            engoWatchBtn.setOnClickListener(v -> {
                String msg = relay.submitCommand("__engo_watch_controls__:toggle");
                log(RelayServer.isSent(msg) ? L.t("Requested ENGO 3 controls…") : L.t(msg));
            });
            systemBody.addView(engoWatchBtn);
            systemBody.addView(spacer(8));
        }
        systemBody.addView(unpair);
        systemBody.addView(spacer(8));
        quitApp = button(L.t("Quit app"), PillIcon.POWER, ERR, STYLE_DANGER);
        quitApp.setOnClickListener(v -> CompanionExit.confirmAndQuit(this));
        systemBody.addView(quitApp);
        systemBody.addView(spacer(8));
        statusLine = text(L.t("Starting…"), 12, false, FAINT);
        if (HUD) statusLine.setTypeface(Typeface.MONOSPACE);
        systemBody.addView(statusLine);
        system.addView(systemBody);

        TextView footer = text(L.t("Scans run only while this app is open, only on a signed request from your paired PC, and never use location data. ")
                + L.t("The relay itself can run in the background (notification shown). Voice is sent only to your paired PC."), 12, false, FAINT);
        footer.setPadding(dp(4), dp(4), dp(4), 0);

        // ---- assemble --------------------------------------------------------------------------------
        int pad = dp(tv ? 32 : watch ? 24 : 16);
        LinearLayout info = new LinearLayout(this); info.setOrientation(LinearLayout.VERTICAL);
        if (tv) {
            LinearLayout root = new LinearLayout(this); root.setOrientation(LinearLayout.HORIZONTAL);
            root.setBackground(bg()); root.setPadding(pad, dp(24), pad, dp(24));
            LinearLayout left = new LinearLayout(this); left.setOrientation(LinearLayout.VERTICAL);
            left.addView(header);
            left.addView(orb, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1));
            left.addView(stateLabel); left.addView(caption); left.addView(spacer(16));
            left.addView(bar); left.addView(commandResult); left.addView(flowRow);
            root.addView(left, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.MATCH_PARENT, 1.15f));
            for (View v : new View[]{pairGuide, codeCard, controlsCard, live, activity, system, footer}) { info.addView(v); info.addView(spacer(16)); }
            scroll = new ScrollView(this); scroll.setVerticalScrollBarEnabled(false);
            scroll.setOverScrollMode(View.OVER_SCROLL_IF_CONTENT_SCROLLS); scroll.addView(info);
            LinearLayout.LayoutParams rl = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.MATCH_PARENT, 1); rl.leftMargin = dp(32);
            root.addView(scroll, rl);
            setContentView(withFlows(root));
            getWindow().setBackgroundDrawable(null);
        } else if (Look.wide(this)) {
            LinearLayout root = new LinearLayout(this); root.setOrientation(LinearLayout.VERTICAL);
            root.setBackground(bg()); root.setPadding(pad, dp(16), pad, dp(16));
            // Top status ribbon: PC · Wi-Fi · profile · battery · glasses.
            LinearLayout ribbon = card();
            LinearLayout rrow = new LinearLayout(this); rrow.setOrientation(LinearLayout.HORIZONTAL);
            ribPc = ribCell(rrow, L.t("PC")); ribWifi = ribCell(rrow, L.t("Wi-Fi"));
            ribProf = ribCell(rrow, L.t("Profile")); ribBatt = ribCell(rrow, L.t("Battery"));
            ribGlas = ribCell(rrow, L.t("Glasses")); ribRelay = ribCell(rrow, L.t("Relay"));
            ribbon.addView(rrow);
            root.addView(ribbon);
            LinearLayout split = new LinearLayout(this); split.setOrientation(LinearLayout.HORIZONTAL);
            LinearLayout.LayoutParams splitLp = new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f);
            splitLp.topMargin = dp(16);
            // Left rail ~38%: presence + voice.
            LinearLayout left = new LinearLayout(this); left.setOrientation(LinearLayout.VERTICAL);
            left.addView(header);
            int orbHw = Math.min(dp(300), Math.round(getResources().getDisplayMetrics().heightPixels * 0.30f));
            FrameLayout orbBoxW = new FrameLayout(this);
            orbBoxW.addView(orb, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, orbHw));
            left.addView(orbBoxW, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, orbHw));
            left.addView(stateLabel); left.addView(caption); left.addView(spacer(12));
            left.addView(bar); left.addView(commandResult); left.addView(flowRow);
            split.addView(left, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.MATCH_PARENT, 0.38f));
            // Right workspace ~62%: devices first, then everything else scrolls.
            LinearLayout devCard = card();
            devCard.addView(sectionTitle(L.t("DEVICES"), L.t("tap to manage")));
            devBox = new LinearLayout(this); devBox.setOrientation(LinearLayout.VERTICAL);
            devCard.addView(devBox);
            devCard.setOnClickListener(v -> startActivity(new Intent(this, DevicesActivity.class)));
            for (View v : new View[]{devCard, pairGuide, codeCard, controlsCard, live, activity, system, footer}) { info.addView(v); info.addView(spacer(16)); }
            scroll = new ScrollView(this); scroll.setVerticalScrollBarEnabled(false);
            scroll.setOverScrollMode(View.OVER_SCROLL_IF_CONTENT_SCROLLS); scroll.addView(info);
            LinearLayout.LayoutParams wrl = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.MATCH_PARENT, 0.62f);
            wrl.leftMargin = dp(16);
            split.addView(scroll, wrl);
            root.addView(split, splitLp);
            setContentView(withFlows(root));
            getWindow().setBackgroundDrawable(null);
            refreshDevRows(true);
        } else {
            info.setPadding(pad, dp(24), pad, dp(32));
            info.addView(header);
            int orbH = Math.min(dp(360), Math.round(getResources().getDisplayMetrics().heightPixels * 0.42f));
            FrameLayout orbBox = new FrameLayout(this);
            orbBox.addView(orb, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, orbH));
            info.addView(orbBox, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, orbH));
            info.addView(stateLabel); info.addView(caption); info.addView(spacer(16));
            info.addView(bar); info.addView(commandResult); info.addView(flowRow); info.addView(spacer(16));
            for (View v : new View[]{pairGuide, codeCard, controlsCard, live, activity, system, footer}) { info.addView(v); info.addView(spacer(16)); }
            scroll = new ScrollView(this); scroll.setBackground(bg()); scroll.setVerticalScrollBarEnabled(false);
            scroll.setOverScrollMode(View.OVER_SCROLL_IF_CONTENT_SCROLLS); scroll.addView(info);
            setContentView(withFlows(scroll));
            getWindow().setBackgroundDrawable(null);
            scroll.getViewTreeObserver().addOnScrollChangedListener(() -> {
                if (flows != null && flows.getVisibility() == View.VISIBLE && flows.showFlows()) flows.invalidate();
            });   // comets follow the orb
        }

        setup.setOnClickListener(v -> { setupRunning = true; nextSetupStep(); });
        bluetooth.setOnClickListener(v -> turnOnBluetooth());
        location.setOnClickListener(v -> startActivity(new Intent(Settings.ACTION_LOCATION_SOURCE_SETTINGS)));
        permission.setOnClickListener(v -> requestScanPermission());
        enable.setOnClickListener(v -> { relay.setOwnerEnabled(!relay.ownerEnabled()); log(relay.ownerEnabled() ? L.t("Scans resumed") : L.t("Scans paused by you")); refresh(); });
        unpair.setOnClickListener(v -> { relay.unpair(); controls(new org.json.JSONArray()); refresh(); });
        fullctl.setOnClickListener(v -> toggleFullControl());
        background.setOnClickListener(v -> {
            long now = System.currentTimeMillis();
            if (now - backgroundLastTap < 1000) return;   // one tap = one toggle; extra taps while the service converges are dropped
            backgroundLastTap = now;
            boolean willRun;
            if (RelayService.running(this)) { RelayService.stop(this); relay.start(); log(L.t("Background relay stopped")); willRun = false; }
            else { RelayService.start(this); BatteryExempt.request(this); log(L.t("Background relay started")); willRun = true; }
            setToggle(background, willRun);
            background.setContentDescription("Background relay, " + (willRun ? "on" : "off"));
            h.postDelayed(this::refresh, 600);            // re-render once the service state has converged
        });
        directSync.setOnClickListener(v -> {
            if (!relay.everPaired()) {
                refresh();
                return;
            }
            if (relay.directSyncEnabled()) {
                relay.setDirectSync(false);
                refresh();
                return;
            }
            Look.dialog(this)
                    .setTitle(L.t("Allow direct sync without code?"))
                    .setMessage(L.t("Any OpenBridge PC on your local network will be able to pair without typing a code while the app is open on screen. Full PC control still stays off by default."))
                    .setPositiveButton(L.t("Enable"), (d, w) -> {
                        relay.setDirectSync(true);
                        refresh();
                    })
                    .setNegativeButton(L.t("Cancel"), null)
                    .show();
        });

        relay.start();
        if (BgPrefs.get(this, BgPrefs.KEY_RELAY, true)) RelayService.start(this);
        refresh(); controls(relay.controls());
        setCaption(relay.paired() ? L.t("Hi. Ask me anything — type, or tap the orb to talk.") : L.t("Open OpenBridge on your PC to pair this device."));
        log(L.t("Companion started"));
        showWhatsNew();
        try {
            tts = new TextToSpeech(this, st -> {
                if (st != TextToSpeech.SUCCESS) { tts = null; return; }
                int r = tts.setLanguage(Locale.getDefault());
                if (r == TextToSpeech.LANG_MISSING_DATA || r == TextToSpeech.LANG_NOT_SUPPORTED) tts.setLanguage(Locale.ENGLISH);
                tts.setOnUtteranceProgressListener(new UtteranceProgressListener() {
                    @Override public void onStart(String id) { speaking = true; runOnUiThread(MainActivity.this::updateOrb); }
                    @Override public void onDone(String id) { speaking = false; runOnUiThread(MainActivity.this::updateOrb); }
                    @Override public void onError(String id) { speaking = false; runOnUiThread(MainActivity.this::updateOrb); }
                    @Override public void onStop(String id, boolean interrupted) { speaking = false; runOnUiThread(MainActivity.this::updateOrb); }
                    @Override public void onRangeStart(String id, int start, int end, int frame) { orb.bump(0.55f + Math.min(0.4f, (end - start) * 0.05f)); }
                });
            });
        } catch (Exception e) { tts = null; }   // no TTS engine: results still show as text
        if (!getSharedPreferences("ui", MODE_PRIVATE).getBoolean("setup_offered", false)) {
            getSharedPreferences("ui", MODE_PRIVATE).edit().putBoolean("setup_offered", true).apply();
            setupRunning = true; nextSetupStep();      // first launch: walk through the system dialogs once
        }
        // Cold start from a scanned QR code (the camera may have killed our process): same handling as onNewIntent.
        // Fresh creations only (b == null): rotation recreates with the same intent and must not replay the link.
        if (b == null && getIntent() != null && getIntent().getData() != null) handlePairLink(getIntent().getData());
        publishShortcuts();
        // Launcher shortcut deep links arrive here (secondary activities stay non-exported by design).
        if (b == null && getIntent() != null) {
            String target = getIntent().getStringExtra("ob_target");
            if ("devices".equals(target)) startActivity(new Intent(this, DevicesActivity.class));
            else if ("glasses".equals(target)) startActivity(new Intent(this, GlassesActivity.class));
        }
    }

    /** Launcher long-press shortcuts (dynamic: localizable labels, trampoline for private activities). */
    private void publishShortcuts() {
        try {
            android.content.pm.ShortcutManager sm = getSystemService(android.content.pm.ShortcutManager.class);
            if (sm == null) return;
            int icon = getResources().getIdentifier("ic_launcher", "mipmap", getPackageName());
            java.util.List<android.content.pm.ShortcutInfo> list = new java.util.ArrayList<>();
            list.add(new android.content.pm.ShortcutInfo.Builder(this, "voice")
                    .setShortLabel(L.t("Voice")).setIcon(android.graphics.drawable.Icon.createWithResource(this, icon))
                    .setIntent(new Intent(this, MainActivity.class).setAction(Intent.ACTION_VIEW)).build());
            list.add(new android.content.pm.ShortcutInfo.Builder(this, "devices")
                    .setShortLabel(L.t("Devices")).setIcon(android.graphics.drawable.Icon.createWithResource(this, icon))
                    .setIntent(new Intent(this, MainActivity.class).setAction(Intent.ACTION_VIEW).putExtra("ob_target", "devices")).build());
            list.add(new android.content.pm.ShortcutInfo.Builder(this, "glasses")
                    .setShortLabel(L.t("Glasses")).setIcon(android.graphics.drawable.Icon.createWithResource(this, icon))
                    .setIntent(new Intent(this, MainActivity.class).setAction(Intent.ACTION_VIEW).putExtra("ob_target", "glasses")).build());
            sm.setDynamicShortcuts(list);
        } catch (Exception ignored) { }
    }

    // =================================================================================================
    // Orb state
    // =================================================================================================
    private void updateOrb() {
        int s; String label; int color;
        boolean thinking = System.currentTimeMillis() < thinkingUntil;
        if (recording) { s = VoiceOrbView.LISTENING; label = L.t("LISTENING"); color = CYAN; }
        else if (speaking) { s = VoiceOrbView.SPEAKING; label = L.t("SPEAKING"); color = MAGENTA; }
        else if (thinking || scanning) { s = VoiceOrbView.THINKING; label = scanning && !thinking ? L.t("SCANNING NEARBY") : L.t("THINKING"); color = VIOLET; }
        else if (codeShown) { s = VoiceOrbView.ALERT; label = L.t("PAIRING"); color = WARN; }
        else if (relayFailed) { s = VoiceOrbView.OFFLINE; label = L.t("OFFLINE"); color = MUTED; }
        else if (flows != null && relay.paired() && (flows.activity(FlowOverlayView.OUT) > 0.22f || flows.activity(FlowOverlayView.IN) > 0.22f)) {
            boolean o = flows.activity(FlowOverlayView.OUT) > 0.22f, i = flows.activity(FlowOverlayView.IN) > 0.22f;
            s = o ? VoiceOrbView.SPEAKING : VoiceOrbView.LISTENING;
            label = o && i ? L.t("EXCHANGING") : o ? L.t("SENDING") : L.t("RECEIVING");
            color = o && i ? WARN : flowInk(o ? FlowOverlayView.C_OUT : FlowOverlayView.C_IN);
        }
        else { s = VoiceOrbView.IDLE; label = relay.paired() ? L.t("READY") : L.t("WAITING FOR YOUR PC"); color = relay.paired() ? CYAN : MUTED; }
        orb.setState(s);
        stateLabel.setText(label); stateLabel.setTextColor(color);
        mic.setGlyph(recording ? GlyphButton.STOP : GlyphButton.MIC); mic.setActive(recording);
        if (!thinking && thinkingUntil != 0) {
            // The PC never answered: stop showing a stale "working on it" once we are READY again.
            thinkingUntil = 0;
            setCaption(relay.paired() ? L.t("Hi. Ask me anything — type, or tap the orb to talk.") : L.t("Open OpenBridge on your PC to pair this device."));
            log(L.t("No answer from the PC — timed out."));
        }
    }

    private void setCaption(String s) {
        if (s == null || s.equals(caption.getText().toString())) return;
        caption.animate().cancel();
        caption.animate().alpha(0f).translationY(dp(6)).setDuration(140).withEndAction(() -> {
            caption.setText(s); caption.setTranslationY(-dp(6));
            caption.animate().alpha(1f).translationY(0).setDuration(260).start();
        }).start();
    }

    /** Activity feed, newest first, 6 rows. */
    private void log(String msg) {
        if (msg == null || msg.isEmpty()) return;
        runOnUiThread(() -> {
            String[] top = events.peekFirst();
            if (top != null && top[1].equals(msg)) return;
            events.addFirst(new String[]{LOG_TIME.format(new Date()), msg});
            while (events.size() > 6) events.removeLast();
            feed.removeAllViews();
            int i = 0;
            for (String[] e : events) {
                LinearLayout row = new LinearLayout(this); row.setPadding(0, dp(8), 0, dp(8));
                View bead = new View(this);
                if (HUD) {
                    bead.setBackgroundColor(i == 0 ? CYAN : GLASS_LINE);
                } else {
                    bead.setBackground(round(i == 0 ? CYAN : GLASS_LINE, Color.TRANSPARENT, 4));
                }
                LinearLayout.LayoutParams bl = new LinearLayout.LayoutParams(dp(6), dp(6)); bl.topMargin = dp(6); bl.rightMargin = dp(12);
                row.addView(bead, bl);
                TextView time = text(e[0], 12, false, FAINT, "monospace"); time.setPadding(0, 0, dp(12), 0);
                row.addView(time);
                row.addView(text(e[1], 13, false, i == 0 ? TEXT : MUTED), new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));
                feed.addView(row); i++;
            }
        });
    }

    // =================================================================================================
    // Typed and spoken commands
    // =================================================================================================
    /** One unmistakable glyph per destination page (no more all-SPARK grid). */
    private static int pageIcon(Class<?> target) {
        if (target == GlassesActivity.class) return PillIcon.GLASSES;
        if (target == AudioActivity.class) return PillIcon.PLAY;
        if (target == DevicesActivity.class) return PillIcon.GRID;
        if (target == SensorsActivity.class) return PillIcon.BOLT;
        return PillIcon.GEAR;
    }

    /** Best-effort tactile tick (keyboards, sends, holds, toggles). Silent on devices without a vibrator. */
    private void tap() {
        try {
            View v = getCurrentFocus();
            if (v == null) v = getWindow().getDecorView();
            v.performHapticFeedback(android.view.HapticFeedbackConstants.VIRTUAL_KEY);
        } catch (Exception ignored) { }
    }

    private void sendCommand() {
        String typed = commandInput.getText().toString().trim();
        String s = relay.submitCommand(typed);
        commandResult.setText(s);
        tap();
        if (RelayServer.isSent(s)) {
            commandInput.setText("");
            setCaption("“" + typed + "”");
            log("You: " + typed);
            thinkingUntil = System.currentTimeMillis() + 25_000;
            orb.pulse(); updateOrb();
        }
    }

    /** Device-side voice: record raw PCM16 here, the PC transcribes with local Meta STT and
        reports back; this device speaks the report. Sound never leaves this flow except to the paired PC. */
    private void toggleRecord() {
        tap();
        if (recording) { stopRecord(false); return; }
        if (!relay.paired()) { commandResult.setText(L.t("Pair with your PC first.")); orb.pulse(); return; }
        if (tts != null && speaking) { try { tts.stop(); } catch (Exception ignored) { } speaking = false; }
        if (checkSelfPermission("android.permission.RECORD_AUDIO") != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{"android.permission.RECORD_AUDIO"}, VOICE_PERM); return;
        }
        startRecord();
    }

    private void startRecord() {
        int min = AudioRecord.getMinBufferSize(VOICE_RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT);
        if (min <= 0) { commandResult.setText(L.t("Voice recording is not supported on this device.")); return; }
        final AudioRecord rec;
        AudioRecord created = null;
        try {
            created = new AudioRecord(MediaRecorder.AudioSource.MIC, VOICE_RATE, AudioFormat.CHANNEL_IN_MONO,
                    AudioFormat.ENCODING_PCM_16BIT, Math.max(min * 2, VOICE_RATE * 2));
            if (created.getState() != AudioRecord.STATE_INITIALIZED) throw new IllegalStateException("init");
            rec = created;
        } catch (Exception e) {
            if (created != null) { try { created.release(); } catch (Exception ignored) { } }
            commandResult.setText(L.t("Microphone unavailable."));
            return;
        }
        final int gen = ++recordGen;
        final int cap = VOICE_RATE * 2 * VOICE_MAX_S;
        final ByteArrayOutputStream pcm = new ByteArrayOutputStream(cap);
        recording = true;
        updateOrb();
        setCaption(L.t("I'm listening…"));
        commandResult.setText(L.t("Tap the orb or Stop to send (15 s max)."));
        recordThread = new Thread(() -> {
            short[] buf = new short[VOICE_RATE / 20];              // 50 ms chunks: the orb follows your voice closely
            byte[] raw = new byte[buf.length * 2];
            try {
                rec.startRecording();
                while (recording && recordGen == gen && pcm.size() < cap) {
                    int n = rec.read(buf, 0, buf.length);
                    if (n <= 0) break;
                    double sum = 0;
                    for (int i = 0; i < n; i++) { raw[2 * i] = (byte) buf[i]; raw[2 * i + 1] = (byte) (buf[i] >> 8); sum += (double) buf[i] * buf[i]; }
                    pcm.write(raw, 0, n * 2);
                    double rms = Math.sqrt(sum / n) / 32768.0;
                    double db = 20 * Math.log10(Math.max(rms, 1e-6));    // ~ -55 dB silence .. -10 dB loud speech
                    if (recording && recordGen == gen) orb.setLevel((float) Math.max(0, Math.min(1, (db + 55) / 42)));
                }
            } catch (Exception ignored) {
            } finally {
                try { rec.stop(); } catch (Exception ignored) { }
                try { rec.release(); } catch (Exception ignored) { }
            }
            final byte[] clip = pcm.toByteArray();
            final boolean capped = pcm.size() >= cap;
            runOnUiThread(() -> stopRecord(gen, clip, capped));
        }, "openbridge-voice");
        recordThread.start();
    }

    /** UI-thread stop (tap): the reader thread finishes and queues. Cancel (pause) drops the clip. */
    private void stopRecord(boolean cancel) {
        recording = false;
        if (cancel) recordGen++;
        updateOrb();
        if (cancel) commandResult.setText(L.t("Voice cancelled."));
    }

    private void stopRecord(int gen, byte[] clip, boolean capped) {
        if (gen != recordGen) return;
        recording = false;
        updateOrb();
        if (clip == null || clip.length < 16000) { commandResult.setText(L.t("Too short — hold a little longer.")); setCaption(L.t("I didn't catch that.")); return; }
        String s = relay.submitVoice(clip);
        commandResult.setText((capped ? "15 s limit — " : "") + s);
        if (RelayServer.isSent(s)) {
            log("You spoke (" + (clip.length / (VOICE_RATE * 2)) + " s)");
            setCaption(L.t("Got it — working on it…"));
            thinkingUntil = System.currentTimeMillis() + 25_000;
            orb.pulse(); updateOrb();
        }
    }

    private void releaseRecorder() {
        recording = false;
        recordGen++;
    }

    // =================================================================================================
    // Setup flow (unchanged behaviour: every step is an Android system dialog the owner answers)
    // =================================================================================================
    private void nextSetupStep() {
        if (!setupRunning) return;
        if (!relay.bleHardware()) { setupRunning = false; refresh(); return; }
        if (!relay.scanPermission()) { requestScanPermission(); return; }
        if (!relay.bluetoothOn()) { turnOnBluetooth(); return; }
        if (!relay.locationOn()) { setupRunning = false; startActivity(new Intent(Settings.ACTION_LOCATION_SOURCE_SETTINGS)); return; }
        setupRunning = false; refresh();
    }

    @SuppressWarnings("deprecation")
    private void turnOnBluetooth() {
        if (!relay.bluetoothServiceEnabled()) {
            setupRunning = false; status("The system Bluetooth app is disabled on this device. Re-enable it in Settings > Apps > See all apps > Show system apps > Bluetooth.");
            Intent apps = new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, android.net.Uri.parse("package:com.android.bluetooth"));
            if (apps.resolveActivity(getPackageManager()) != null) startActivity(apps);
            return;
        }
        BluetoothAdapter a = ((android.bluetooth.BluetoothManager) getSystemService(BLUETOOTH_SERVICE)).getAdapter();
        if (a == null) { status(L.t("No Bluetooth adapter on this device.")); return; }
        if (Build.VERSION.SDK_INT < 33) {
            // Owner tapped the button: documented direct enable (Android 12 and older), no extra screen.
            if (Build.VERSION.SDK_INT >= 31 && checkSelfPermission("android.permission.BLUETOOTH_CONNECT") != PackageManager.PERMISSION_GRANTED) {
                requestPermissions(new String[]{"android.permission.BLUETOOTH_CONNECT"}, 2); return;
            }
            try {
                if (a.enable()) { status(L.t("Turning Bluetooth on…")); h.postDelayed(() -> { refresh(); nextSetupStep(); }, 2500); return; }
            } catch (SecurityException ignored) { }
        }
        if (Build.VERSION.SDK_INT >= 31 && checkSelfPermission("android.permission.BLUETOOTH_CONNECT") != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{"android.permission.BLUETOOTH_CONNECT"}, 2); return;
        }
        Intent ask = new Intent(BluetoothAdapter.ACTION_REQUEST_ENABLE);       // Android 13+: system dialog, owner decides
        if (ask.resolveActivity(getPackageManager()) != null) { startActivityForResult(ask, 3); return; }
        Intent settings = new Intent(Settings.ACTION_BLUETOOTH_SETTINGS);
        if (settings.resolveActivity(getPackageManager()) != null) { setupRunning = false; startActivity(settings); return; }
        setupRunning = false;
        status(tv ? L.t("Turn Bluetooth on in Settings > Remotes & Accessories, then come back.") : L.t("Turn Bluetooth on from the quick settings panel, then come back."));
    }

    /** Standing consent for PC-initiated control. Turning it on shows a warning first; turning it off is instant. */
    private void toggleFullControl() {
        if (!relay.paired()) { commandResult.setText(L.t("Pair with your PC first.")); Toast.makeText(this, L.t("Pair with your PC first."), Toast.LENGTH_LONG).show(); log("Full control needs pairing first"); orb.pulse(); return; }
        if (relay.fullControl()) { relay.setFullControl(false); log(L.t("Full control revoked on this device")); refresh(); return; }
        Look.dialog(this)
                .setTitle(L.t("Allow full control?"))
                .setMessage(L.t("OpenBridge on your PC will be able to send ALL commands to this device's controls without asking you each time. Only allow this on your own devices. You can revoke it here at any moment."))
                .setNegativeButton(L.t("Cancel"), (d, w) -> { })
                .setPositiveButton(L.t("Allow"), (d, w) -> { relay.setFullControl(true); log(L.t("Full control allowed on this device")); orb.pulse(); refresh(); })
                .show();
    }

    private void requestScanPermission() {
        String perm = Build.VERSION.SDK_INT >= 31 ? "android.permission.BLUETOOTH_SCAN" : "android.permission.ACCESS_FINE_LOCATION";
        android.content.SharedPreferences ui = getSharedPreferences("ui", MODE_PRIVATE);
        if (ui.getBoolean("asked_" + perm, false) && !shouldShowRequestPermissionRationale(perm)) {
            // Android will not show the dialog again ("Don't ask again"): open this app's permission page instead.
            status(L.t("Android blocked the request dialog. Allow the permission on the page that just opened."));
            startActivity(new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, android.net.Uri.parse("package:" + getPackageName())));
            setupRunning = false; return;
        }
        ui.edit().putBoolean("asked_" + perm, true).apply();
        requestPermissions(new String[]{perm}, 1);
    }

    @Override public void onRequestPermissionsResult(int r, String[] p, int[] g) {
        boolean granted = g.length > 0 && g[0] == PackageManager.PERMISSION_GRANTED;
        if (r == 2 && granted) { turnOnBluetooth(); return; }
        if (r == VOICE_PERM) {
            if (granted) startRecord(); else commandResult.setText(L.t("Microphone declined — type instead."));
            return;
        }
        if (!granted) setupRunning = false;     // owner declined: stop asking
        refresh(); nextSetupStep();
    }
    @Override protected void onActivityResult(int r, int c, Intent d) {
        if (r == QR_SCAN) {
            String link = c == RESULT_OK && d != null ? d.getStringExtra("SCAN_RESULT") : null;
            if (link != null) handlePairLink(android.net.Uri.parse(link));
            return;
        }
        if (c != RESULT_OK) setupRunning = false;
        refresh(); nextSetupStep();
    }

    @Override protected void onNewIntent(Intent i) {
        super.onNewIntent(i); setIntent(i);
        CompanionExit.onUserLaunch(this);
        if (i != null && i.getData() != null) handlePairLink(i.getData());
    }

    /** openbridge://pair?r=<relay id>&n=<pairing nonce>&c=<code>, from the QR code on the PC (camera app or scanner). */
    private void handlePairLink(android.net.Uri u) {
        if (u == null || !"openbridge".equals(u.getScheme()) || !"pair".equals(u.getHost())) {
            Toast.makeText(this, L.t("Not an OpenBridge pairing code."), Toast.LENGTH_LONG).show(); return;
        }
        String why = relay.scanned(u.getQueryParameter("r"), u.getQueryParameter("n"), u.getQueryParameter("c"));
        pairOutcome(why);
    }

    private void pairOutcome(String why) {
        if (why == null) { setCaption(L.t("Code received. Finishing the pairing with your PC…")); orb.pulse(); }
        else { setCaption(L.t(why)); Toast.makeText(this, L.t(why), Toast.LENGTH_LONG).show(); }
        log(why == null ? L.t("Pairing code received from the PC") : L.t(why));
    }

    /** A QR scanner app if one is installed, else the camera (it opens the link), else typing. */
    private void startQrScan() {
        Intent z = new Intent("com.google.zxing.client.android.SCAN").putExtra("SCAN_MODE", "QR_CODE_MODE");
        if (z.resolveActivity(getPackageManager()) != null) { startActivityForResult(z, QR_SCAN); return; }
        Intent cam = new Intent(android.provider.MediaStore.INTENT_ACTION_STILL_IMAGE_CAMERA);
        if (cam.resolveActivity(getPackageManager()) != null) {
            Toast.makeText(this, L.t("Point the camera at the QR code on the PC, then open the link it shows."), Toast.LENGTH_LONG).show();
            startActivity(cam); return;
        }
        typePairCode();
    }

    private void typePairCode() {
        EditText in = new EditText(this);
        in.setInputType(android.text.InputType.TYPE_CLASS_NUMBER); in.setHint("12345 67890");
        Look.dialog(this)
                .setTitle(L.t("Code shown on the PC"))
                .setView(in)
                .setNegativeButton(L.t("Cancel"), (d, w) -> { })
                .setPositiveButton(L.t("Pair"), (d, w) -> pairOutcome(relay.scanned(null, null, in.getText().toString().replaceAll("[^0-9]", ""))))
                .show();
    }

    @Override protected void onStart() {
        super.onStart();
        started = true;
        h.removeCallbacks(flowsLoop);
        h.removeCallbacks(orbLoop);
        h.postDelayed(flowsLoop, 300);
        h.postDelayed(orbLoop, 1000);
    }
    @Override protected void onResume() {
        super.onResume();
        if (lookRev != Themes.epoch()) { recreate(); return; }   // theme/shape changed in Settings
        StationMode.apply(this);
        lastTouch = android.os.SystemClock.uptimeMillis();
        relay = RelayServer.get(this, this); relay.foreground = true; relay.start(); refresh();
        SelfUpdater.maybeCheck(this, relay);
    }
    @Override protected void onPause() { if (recording) stopRecord(true); relay.foreground = false; exitAmbient(); StationMode.clear(this); super.onPause(); }
    @Override protected void onStop() {
        started = false;
        h.removeCallbacks(flowsLoop);
        h.removeCallbacks(orbLoop);
        super.onStop();
    }
    @Override protected void onDestroy() {
        if (h != null) h.removeCallbacksAndMessages(null);
        try { releaseRecorder(); } catch (Exception ignored) { }
        try { RelayServer.release(this); } catch (Exception ignored) { }
        if (tts != null) { try { tts.shutdown(); } catch (Exception ignored) { } }
        super.onDestroy();
    }

    // =================================================================================================
    // Live state
    // =================================================================================================
    private void refresh() {
        runOnUiThread(() -> {
            boolean ble = relay.bleHardware(), on = relay.bluetoothOn(), loc = relay.locationOn(), perm = relay.scanPermission(),
                    paired = relay.paired(), enabled = relay.ownerEnabled();

            // Header chip
            String chipText = paired ? L.t("PAIRED") : codeShown ? L.t("PAIRING") : L.t("NOT PAIRED");
            int chipColor = paired ? OK : codeShown ? WARN : MUTED;
            chip.setText((HUD ? "■  " : "●  ") + chipText); chip.setTextColor(chipColor);
            if (HUD) {
                chip.setBackground(HudFrame.row(this,
                        Look.mix(GLASS, chipColor, 0.12f),
                        Look.mix(GLASS_LINE, chipColor, 0.45f),
                        chipColor));
            } else {
                chip.setBackground(round(Look.mix(GLASS, chipColor, LIGHT ? 0.10f : 0.14f),
                        Look.mix(GLASS_LINE, chipColor, 0.45f), BTN_R <= 4 ? 6 : 20));
            }

            refreshRibbon();
            refreshDevRows(false);
            RelayService.refresh(this);
            refreshWidgets();

            // Guided pairing card (unpaired only) + live Wi-Fi step
            pairGuide.setVisibility(paired || codeShown ? View.GONE : View.VISIBLE);
            String pssid = Profiles.ssid(this);
            pairWifi.setText("2.  " + L.t("Put both on the same Wi-Fi") + " (" + L.t("this tablet") + ": "
                    + (pssid.isEmpty() ? L.t("Unknown") : pssid) + ")");
            pairDirectHint.setVisibility(!paired && !codeShown && relay.everPaired() && relay.directSyncEnabled() ? View.VISIBLE : View.GONE);

            // Live tiles
            setTile(linkValue, linkDot, paired ? L.t("Paired") : codeShown ? L.t("Pairing…") : relayFailed ? L.t("Offline") : L.t("Not paired"),
                    paired ? OK : codeShown ? WARN : relayFailed ? WARN : MUTED);
            setTile(btValue, btDot, !ble ? L.t("No BLE") : on ? L.t("On") : L.t("Off"), !ble ? MUTED : on ? OK : WARN);
            setTile(scanValue, scanDot, !paired || !ble ? "—" : scanning ? L.t("Scanning") : enabled ? L.t("Allowed") : L.t("Paused"),
                    scanning ? VIOLET : paired && ble && enabled ? OK : MUTED);
            int n = relay.controls().length();
            setTile(ctrlValue, ctrlDot, n == 0 ? L.t("None") : n + " " + L.t(n == 1 ? "control" : "controls"), n > 0 ? CYAN : MUTED);
            String id = relay.relayId();
            deviceLine.setText((tv ? "Android TV" : watch ? L.t("Watch") : L.t("Phone")) + " · Android " + Build.VERSION.RELEASE + " · " + id.substring(0, Math.min(14, id.length())) + " · " + L.t("relay") + " :" + RelayServer.PORT + " · " + lanIp());

            // Checklist
            checklist.removeAllViews();
            row(L.t("Bluetooth LE hardware"), ble, ble ? L.t("Available") : L.t("Not present"));
            if (!relay.bluetoothServiceEnabled()) row(L.t("System Bluetooth app"), false, L.t("Disabled in Settings"));
            row("Bluetooth", on, on ? L.t("On") : L.t("Off"));
            if (Build.VERSION.SDK_INT < 31) row(L.t("Location services"), loc, loc ? L.t("On") : L.t("Off (Android 11 and older)"));
            row(L.t("Scan permission"), perm, perm ? L.t("Granted") : L.t("Not granted yet"));
            row(L.t("Paired with a PC"), paired, paired ? L.t("Yes") : L.t("Not yet"));
            if (paired) row(L.t("Scans"), enabled, enabled ? L.t("While this app is open") : L.t("Paused by you"));
            if (paired) row(L.t("Full control"), relay.fullControl(), relay.fullControl() ? L.t("Allowed — the PC may act without asking") : L.t("Off"));
            boolean ready = !ble || (on && loc && perm);
            setup.setVisibility(ble && !ready ? View.VISIBLE : View.GONE);
            bluetooth.setVisibility(ble && !on ? View.VISIBLE : View.GONE);
            location.setVisibility(ble && !loc ? View.VISIBLE : View.GONE);
            permission.setVisibility(ble && !perm ? View.VISIBLE : View.GONE);
            enable.setText(L.t("Bluetooth scans")); setToggle(enable, enabled);
            enable.setVisibility((ready || paired) ? View.VISIBLE : View.GONE);
            fullctl.setText(L.t("Full control")); setToggle(fullctl, relay.fullControl());
            fullctl.setVisibility((ready || paired) ? View.VISIBLE : View.GONE);
            boolean bg = RelayService.running(this);
            background.setText(L.t("Background relay")); setToggle(background, bg);
            background.setContentDescription("Background relay, " + (bg ? "on" : "off"));
            boolean ds = relay.everPaired() && relay.directSyncEnabled();
            directSync.setText(L.t("Direct sync without code")); setToggle(directSync, ds);
            directSync.setContentDescription(L.t("Direct sync without code") + ", " + (ds ? "on" : "off"));
            directSync.setVisibility(relay.everPaired() ? View.VISIBLE : View.GONE);
            unpair.setVisibility((ready || paired) ? View.VISIBLE : View.GONE);
            unpair.setEnabled(paired);
            if (!systemTouched) systemOpen = !ready || !paired;
            renderSystem();
            updateOrb();

            View first = setup.getVisibility() == View.VISIBLE ? setup : bluetooth.getVisibility() == View.VISIBLE ? bluetooth : location.getVisibility() == View.VISIBLE ? location
                    : permission.getVisibility() == View.VISIBLE ? permission : null;
            if (first == null && paired) first = commandInput;
            if (first != null && getCurrentFocus() == null && tv) first.requestFocus();
        });
    }

    private void renderSystem() {
        systemBody.setVisibility(systemOpen ? View.VISIBLE : View.GONE);
        systemToggle.setText(systemOpen ? L.t("Hide") : L.t("Show"));
    }

    private static String lanIpCache = "";
    private static long lanIpAt;

    /** First non-loopback IPv4 (what to type on the PC when auto-discovery fails), cached 30 s. */
    private static String lanIp() {
        long now = android.os.SystemClock.uptimeMillis();
        if (now - lanIpAt < 30_000 && !lanIpCache.isEmpty()) return lanIpCache;
        lanIpAt = now;
        try {
            java.util.Enumeration<java.net.NetworkInterface> nis = java.net.NetworkInterface.getNetworkInterfaces();
            while (nis != null && nis.hasMoreElements()) {
                java.util.Enumeration<java.net.InetAddress> ads = nis.nextElement().getInetAddresses();
                while (ads.hasMoreElements()) {
                    java.net.InetAddress a = ads.nextElement();
                    if (!a.isLoopbackAddress() && a instanceof java.net.Inet4Address) {
                        lanIpCache = a.getHostAddress();
                        return lanIpCache;
                    }
                }
            }
        } catch (Exception ignored) { }
        lanIpCache = "";
        return "";
    }

    private void row(String label, boolean ok, String value) {
        LinearLayout r = new LinearLayout(this); r.setGravity(Gravity.CENTER_VERTICAL); r.setPadding(0, dp(8), 0, dp(8));
        int c = ok ? OK : WARN;
        TextView dot = text(ok ? "✓" : "!", 13, !HUD, c); dot.setGravity(Gravity.CENTER);
        if (HUD) {
            dot.setTypeface(Typeface.MONOSPACE, Typeface.BOLD);
            dot.setBackground(HudFrame.row(this, Look.mix(GLASS, c, 0.14f), Look.mix(GLASS_LINE, c, 0.45f), c));
        } else {
            dot.setBackground(round(Look.mix(GLASS, c, LIGHT ? 0.12f : 0.16f),
                    Look.mix(GLASS_LINE, c, 0.40f), 12));
        }
        r.addView(dot, new LinearLayout.LayoutParams(dp(24), dp(24)));
        TextView l = text(label, 15, false, TEXT); l.setPadding(dp(12), 0, dp(8), 0);
        r.addView(l, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));
        TextView val = text(value, HUD ? 12 : 13, false, ok ? MUTED : WARN);
        if (HUD) val.setTypeface(Typeface.MONOSPACE);
        r.addView(val);
        checklist.addView(r);
    }

    /** Once after an update: what is new in this version (the PC's README log carries the full history). */
    private void showWhatsNew() {
        android.content.SharedPreferences p = getSharedPreferences("whats_new", MODE_PRIVATE);
        String now;
        try { now = getPackageManager().getPackageInfo(getPackageName(), 0).versionName; } catch (Exception e) { return; }
        String seen = p.getString("seen", "");
        p.edit().putString("seen", now).apply();
        if (seen.isEmpty() || seen.equals(now)) return;   // first install or already shown
        String body = "• " + L.t("9 themes, 3 button shapes: Nebula, Arctic, Aegis HUD…") + "\n\n"
                + "• " + L.t("Devices is now a station: tablet status, quick actions, self-test.") + "\n\n"
                + "• " + L.t("Home widget, quick tiles and a live relay notification.") + "\n\n"
                + "• " + L.t("Pair by scanning the QR code shown on the PC: nothing to type.");
        Look.dialog(this).setTitle(L.t("New in") + " " + now).setMessage(body)
                .setPositiveButton("OK", null).show();
    }

    // =================================================================================================
    // RelayServer.Ui
    // =================================================================================================
    /** Controls the owner authorized on the PC; each press sends one request, the PC verifies and reports back. */
    @Override public void glassesState(String st) {
        runOnUiThread(() -> { if (glassesRow != null) glassesRow.setVisibility("READY".equals(st) ? View.VISIBLE : View.GONE); });
    }

    @Override public void modulesChanged() {
        runOnUiThread(() -> { if (oracleBtn != null) oracleBtn.setVisibility(RelayServer.get(this, null).moduleOracle() ? View.VISIBLE : View.GONE); });
    }

    @Override public void cardsChanged() {
        runOnUiThread(() -> { refreshDevRows(false); refreshWidgets(); });
    }

    /** Layout v3 renderer and on-device editor (null until the PC sends a v3 layout). */
    private CustomControls custom;
    private String customBusy = "";

    private CustomControls custom() {
        if (custom == null) custom = new CustomControls(this, tv, watch, new CustomControls.Host() {
            @Override public String press(String id, String label, String gesture, org.json.JSONObject touch, Integer value) {
                orb.bump(0.3f);
                tap();
                String s = relay.press(id, gesture, touch, value);
                customBusy = busySignature(relay.controls());       // the control now shows "Sending…"; the answer redraws it
                if (s != null) {
                    showResult(s, null);
                    if (RelayServer.isSent(s)) { log("Pressed " + label + (value == null ? "" : " (" + value + ")")); thinkingUntil = System.currentTimeMillis() + 20_000; orb.pulse(); updateOrb(); }
                }
                return s;
            }
            @Override public boolean busy(String id) { return relay.busy(id); }
            @Override public void edit(org.json.JSONObject op) {
                String s = relay.submitEdit(op);
                if (s != null) { showResult(s, null); log("Layout edit: " + op.optString("op") + " — " + s); }
            }
            @Override public void message(String text) { showResult(text, null); }
        });
        return custom;
    }

    /** Layout v3: the PC sent a new palette or switched on-device editing on or off. */
    @Override public void paletteChanged() { runOnUiThread(() -> { if (relay.layout() != null) controls(relay.controls()); }); }

    @Override public void controls(org.json.JSONArray c) {
        runOnUiThread(() -> {
            String signature = controlsSignature(c);
            if (!signature.equals(renderedControls)) { renderedControls = signature; showResult(null, null); }
            org.json.JSONObject v3 = relay.layout();
            if (v3 != null) {                                       // layout v3: pages, sections, grid, look, switches, sliders
                custom().render(controlsBox, c, v3, relay.palette(), relay.editable());
                if (c.length() > 0) maybeShowHoldTip();
                customBusy = busySignature(c);
                controlsCard.setVisibility(controlsVisible(c.length(), relay.editable()) ? View.VISIBLE : View.GONE);
                relay.markRendered(relay.layoutRevision());
                refresh();
                return;
            }
            custom = null;
            int before = controlsBox.getChildCount();
            controlsBox.removeAllViews();
            int actions = 0;
            for (int i = 0; i < c.length(); i++) {
                org.json.JSONObject o = c.optJSONObject(i); if (o == null) continue;
                String id = o.optString("control_id"), label = o.optString("label"), kind = o.optString("kind", "button");
                if ("label".equals(kind)) {                         // layout v2: information only, never an action
                    TextView t = text(label, 13, true, MUTED); t.setPadding(dp(2), dp(4), 0, dp(2));
                    controlsBox.addView(t); controlsBox.addView(spacer(4)); continue;
                }
                if ("status".equals(kind)) {                        // last outcome of another control, pushed by the PC
                    String v = o.optString("value", "");
                    TextView t = text(label + "  ·  " + (v.isEmpty() ? L.t("no result yet") : v), 13, false, v.startsWith("done") ? OK : v.isEmpty() ? FAINT : WARN);
                    t.setPadding(dp(2), dp(2), 0, dp(2)); t.setFocusable(true);
                    controlsBox.addView(t); controlsBox.addView(spacer(6)); continue;
                }
                actions++;
                final boolean confirm = "confirm".equals(kind);
                Button b = button(label, PillIcon.HOLD, CYAN, STYLE_NORMAL);
                b.setTag(new String[]{id, label});
                // Hold to send: a tap does nothing, so stray or phantom touches (watch off the wrist) never send a command.
                final org.json.JSONObject[] down = new org.json.JSONObject[1];
                b.setOnTouchListener((v, e) -> {
                    if (e.getActionMasked() == android.view.MotionEvent.ACTION_DOWN) {
                        try { down[0] = new org.json.JSONObject().put("tool", e.getToolType(0)).put("pressure", Math.round(e.getPressure() * 100) / 100.0)
                                .put("size", Math.round(e.getSize() * 100) / 100.0).put("down_ms", 0).put("t", e.getEventTime()); } catch (Exception ignored) { }
                        orb.bump(0.3f);
                    }
                    return false;                                   // keep the normal click / long-click handling
                });
                b.setOnClickListener(v -> showResult(confirm ? L.t("Hold, then confirm") : L.t("Hold the button to send"), null));
                b.setOnLongClickListener(v -> {
                    org.json.JSONObject touch = down[0];
                    try { if (touch != null) { touch.put("down_ms", android.os.SystemClock.uptimeMillis() - touch.getLong("t")); touch.remove("t"); } } catch (Exception ignored) { }
                    down[0] = null;
                    if (confirm) {                                  // the PC refuses a confirm control without this step
                        Look.dialog(this)
                                .setTitle(L.t("Confirm"))
                                .setMessage(String.format(L.t("Run \"%s\" now?"), label))
                                .setNegativeButton(L.t("Cancel"), (d, w) -> showResult(L.t("Cancelled"), null))
                                .setPositiveButton(L.t("Run"), (d, w) -> sendPress(id, label, "confirm", touch))
                                .show();
                        return true;
                    }
                    sendPress(id, label, touch == null ? "key" : "long_press", touch);
                    return true;
                });
                controlsBox.addView(b); controlsBox.addView(spacer(8));
            }
            if (actions > 0) maybeShowHoldTip();
            controlsCard.setVisibility(controlsVisible(c.length(), false) ? View.VISIBLE : View.GONE);
            if (before != controlsBox.getChildCount() && actions > 0) { log(actions + " " + L.t(actions == 1 ? "control" : "controls") + " " + L.t("authorized by your PC")); orb.pulse(); }
            relay.markRendered(relay.layoutRevision());             // ACK: this revision is on screen
            renderBusy();
            refresh();
        });
    }

    /** One-time discovery tip: hold-to-send is invisible until explained. */
    private void maybeShowHoldTip() {
        android.content.SharedPreferences ui = getSharedPreferences("ui", MODE_PRIVATE);
        if (ui.getBoolean("hold_hint_shown", false)) return;
        ui.edit().putBoolean("hold_hint_shown", true).apply();
        TextView tip = text(L.t("Tip: hold a button to send — a tap never sends."), 12, false, FAINT);
        tip.setPadding(dp(2), 0, 0, dp(6));
        controlsBox.addView(tip, 0);
    }

    private void sendPress(String id, String label, String gesture, org.json.JSONObject touch) {
        tap();
        String s = relay.press(id, gesture, touch);
        if (s != null) {
            showResult(s, null);
            if (RelayServer.isSent(s)) { log("Pressed " + label); thinkingUntil = System.currentTimeMillis() + 20_000; orb.pulse(); updateOrb(); }
        }
        renderBusy();                                               // feedback on the button itself: L.t("Sending…"), disabled
    }

    /** Neutral result line (layout edits, hints): no green/red claim. */
    @Override public void result(String text) {
        runOnUiThread(() -> showResult(text, null));
    }

    /** Signed press outcome: green check for a confirmed action, red warning for a refusal, amber while a timeout is still unconfirmed. */
    @Override public void result(String text, boolean ok) {
        runOnUiThread(() -> {
            showResult(text, ok); renderBusy();
            thinkingUntil = 0; setCaption(text); log(text); orb.pulse(); updateOrb();
        });
    }

    /** Keep the card up for an editable v3 layout or a result that must remain readable with zero controls. */
    private boolean controlsVisible(int count, boolean editable) {
        return count > 0 || editable || resultText.getVisibility() == View.VISIBLE;
    }

    /** A new profile/layout must not inherit the previous profile's green confirmation. */
    private static String controlsSignature(org.json.JSONArray c) {
        StringBuilder b = new StringBuilder();
        if (c != null) for (int i = 0; i < c.length(); i++) {
            org.json.JSONObject o = c.optJSONObject(i);
            if (o != null) b.append(o.optString("control_id")).append('|').append(o.optString("label")).append('\n');
        }
        return b.toString();
    }

    private void showResult(String text, Boolean ok) { showResult(text, ok, false); }

    private void showResult(String text, Boolean ok, boolean waiting) {
        if (resultText == null) return;
        if (text == null || text.isEmpty()) {
            resultText.setText("");
            resultText.setVisibility(View.GONE);
            return;
        }
        String prefix = waiting ? "… " : ok == null ? "" : ok ? "✓ " : "! ";
        int tone = waiting ? WARN : ok == null ? MUTED : ok ? OK : ERR;
        int fill = waiting ? alphaColor(WARN, LIGHT ? 26 : 22) : ok == null ? GLASS : alphaColor(ok ? OK : ERR, LIGHT ? 26 : 22);
        int edge = waiting ? alphaColor(WARN, 132) : ok == null ? GLASS_LINE : alphaColor(ok ? OK : ERR, 132);
        resultText.setText(prefix + text);
        resultText.setTextColor(tone);
        resultText.setBackground(round(fill, edge, 10));
        resultText.setPadding(dp(12), dp(8), dp(12), dp(8));
        resultText.setVisibility(View.VISIBLE);
        if (controlsCard != null) controlsCard.setVisibility(View.VISIBLE);
    }

    @Override public void commandResult(String text) { commandResult(text, false); }

    @Override public void updateInfo() { SelfUpdater.checkNow(this, relay, false); }

    /** Voice-originated reports are spoken on this device; typed ones stay silent. */
    @Override public void commandResult(String text, boolean voice) {
        runOnUiThread(() -> {
            commandResult.setText("");
            thinkingUntil = 0;
            setCaption(text); log("OpenBridge: " + text); orb.pulse();
            if (voice && tts != null && text != null && !text.isEmpty()) {
                try { speaking = true; tts.speak(text, TextToSpeech.QUEUE_FLUSH, null, "ob-voice"); }
                catch (Exception ignored) { speaking = false; }
            }
            updateOrb();
        });
    }

    /** One press in flight per control: the button shows L.t("Sending…") and ignores presses until the PC answers or 20 s pass. */
    private void renderBusy() {
        if (custom != null && relay.layout() != null) {                 // v3 screen: redraw only when a busy state changed
            String sig = busySignature(relay.controls());
            if (!sig.equals(customBusy)) { customBusy = sig; custom.redraw(); }
            return;
        }
        for (int i = 0; i < controlsBox.getChildCount(); i++) {
            View v = controlsBox.getChildAt(i);
            if (!(v instanceof Button) || !(v.getTag() instanceof String[])) continue;
            String[] tag = (String[]) v.getTag(); boolean busy = relay.busy(tag[0]);
            ((Button) v).setText(busy ? L.t("Sending…") : tag[1]); v.setEnabled(!busy);
        }
    }

    private String busySignature(org.json.JSONArray c) {
        StringBuilder b = new StringBuilder();
        for (int i = 0; i < c.length(); i++) { org.json.JSONObject o = c.optJSONObject(i); if (o != null && relay.busy(o.optString("control_id"))) b.append(o.optString("control_id")).append(','); }
        return b.toString();
    }

    /** Relay thread: one message crossed the link. */
    @Override public void flow(boolean out, String label, int bytes) {
        FlowOverlayView f = flows;
        if (f != null) f.flow(out ? FlowOverlayView.OUT : FlowOverlayView.IN, label, bytes);
    }

    private void renderFlows() {
        if (flows == null) return;
        flowOut.setText("↑ " + L.t("OUT") + "  " + flows.messages(FlowOverlayView.OUT) + " " + L.t("msgs") + "  ·  " + FlowOverlayView.human(Math.round(flows.bytesPerSecond(FlowOverlayView.OUT))) + "/s");
        flowIn.setText("↓ " + L.t("IN") + "  " + flows.messages(FlowOverlayView.IN) + " " + L.t("msgs") + "  ·  " + FlowOverlayView.human(Math.round(flows.bytesPerSecond(FlowOverlayView.IN))) + "/s");
        float ao = flows.activity(FlowOverlayView.OUT), ai = flows.activity(FlowOverlayView.IN);
        flowOut.setAlpha(0.55f + 0.45f * Math.min(1f, ao)); flowIn.setAlpha(0.55f + 0.45f * Math.min(1f, ai));
        if (ao > 0.02f || ai > 0.02f || L.t("SENDING").contentEquals(stateLabel.getText()) || L.t("RECEIVING").contentEquals(stateLabel.getText())
                || L.t("EXCHANGING").contentEquals(stateLabel.getText())) updateOrb();
    }

    /** Content + touch-transparent flow layer on top (comets may cross the whole screen). */
    private View withFlows(View content) {
        contentView = content;
        FrameLayout frame = new FrameLayout(this);
        frame.addView(content, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        frame.addView(flows, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        ambientView = ambientOverlay();
        ambientView.setVisibility(View.GONE);
        frame.addView(ambientView, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        return frame;
    }

    /** Black ambient overlay: mono clock, orb status line, critical alerts count. Built once, static. */
    private View ambientOverlay() {
        LinearLayout l = new LinearLayout(this);
        l.setOrientation(LinearLayout.VERTICAL);
        l.setGravity(Gravity.CENTER);
        l.setBackgroundColor(Color.BLACK);
        ambientClock = text("--:--", 64, false, TEXT, "monospace");
        ambientClock.setGravity(Gravity.CENTER);
        l.addView(ambientClock);
        ambientStatus = text("", 14, false, MUTED, "monospace");
        ambientStatus.setGravity(Gravity.CENTER);
        ambientStatus.setPadding(0, dp(12), 0, 0);
        l.addView(ambientStatus);
        return l;
    }

    private void enterAmbient() {
        if (inAmbient || contentView == null) return;
        inAmbient = true;
        contentView.setVisibility(View.GONE);
        flows.setVisibility(View.GONE);
        updateAmbient();
        ambientView.setVisibility(View.VISIBLE);
        android.view.WindowManager.LayoutParams lp = getWindow().getAttributes();
        lp.screenBrightness = 0.1f;
        getWindow().setAttributes(lp);
    }

    private void exitAmbient() {
        if (!inAmbient) return;
        inAmbient = false;
        ambientView.setVisibility(View.GONE);
        contentView.setVisibility(View.VISIBLE);
        flows.setVisibility(View.VISIBLE);
        android.view.WindowManager.LayoutParams lp = getWindow().getAttributes();
        lp.screenBrightness = -1f;
        getWindow().setAttributes(lp);
    }

    private void updateAmbient() {
        if (!inAmbient) return;
        ambientClock.setText(AMBIENT_CLOCK.format(new java.util.Date()));
        int alerts = 0;
        try {
            org.json.JSONArray cards = relay.cards();
            for (int i = 0; i < cards.length(); i++) {
                org.json.JSONObject c = cards.optJSONObject(i);
                if (c != null && "alert".equals(c.optString("tone"))) alerts++;
            }
        } catch (Exception ignored) { }
        if (!"READY".equals(relay.glasses().state())) alerts++;
        ambientStatus.setText(stateLabel.getText() + "   ·   " + alerts + " " + L.t("alerts"));
    }

    @Override public boolean dispatchTouchEvent(android.view.MotionEvent e) {
        if (e != null && e.getActionMasked() == android.view.MotionEvent.ACTION_DOWN) {
            lastTouch = android.os.SystemClock.uptimeMillis();
            if (inAmbient) exitAmbient();
        }
        return super.dispatchTouchEvent(e);
    }

    @Override public void status(String text) {
        runOnUiThread(() -> {
            exitAmbient();   // a relay event wakes the desk display
            statusLine.setText(text);
            if (text.startsWith("Scanning")) scanning = true;
            else if (text.startsWith("Scan finished") || text.startsWith("Pairing removed")) scanning = false;
            relayFailed = text.startsWith("Relay could not start");
            if (text.startsWith("Paired with")) setCaption(L.t("Paired. Ask me anything — type, or tap the orb to talk."));
            if (text.startsWith("Pairing removed")) setCaption(L.t("Pairing removed. Open OpenBridge on your PC to pair again."));
            log(text); orb.pulse(); refresh();
        });
    }

    @Override public void nsd(boolean ok, int err) {
        if (ok) { log(L.t("Found automatically on your network")); return; }
        String ip = lanIp();
        log(L.t("Not found automatically (network err ") + err + L.t("). On the PC, use address: ") + (ip.isEmpty() ? L.t("Unknown") : ip));
    }

    @Override public void scan(boolean waiting) {
        runOnUiThread(() -> {
            scanRow.setVisibility(waiting ? View.VISIBLE : View.GONE);
            code.setVisibility(waiting ? View.GONE : View.VISIBLE);
            codeHint.setText(L.t(waiting ? "PAIRING: SCAN THE QR CODE ON YOUR PC" : "ENTER THIS CODE IN OPENBRIDGE ON YOUR PC"));
            codeCard.setVisibility(waiting || codeShown ? View.VISIBLE : View.GONE);
            if (waiting) {
                log(L.t("Pairing requested by a PC"));
                setCaption(L.t(tv || watch ? "Type the code shown under the QR code on your PC." : "Scan the QR code shown on your PC."));
                orb.pulse();
                if (scroll != null) scroll.post(() -> scroll.smoothScrollTo(0, tv ? 0 : Math.max(0, codeCard.getTop() - dp(120))));
            }
            refresh();
        });
    }

    @Override public void code(String c) {
        runOnUiThread(() -> {
            codeShown = c != null;
            if (c != null) { scanRow.setVisibility(View.GONE); code.setVisibility(View.VISIBLE); codeHint.setText(L.t("ENTER THIS CODE IN OPENBRIDGE ON YOUR PC")); }
            codeCard.setVisibility(c == null && scanRow.getVisibility() != View.VISIBLE ? View.GONE : View.VISIBLE);
            code.setText(c == null ? "" : c.substring(0, 3) + " " + c.substring(3));
            code.setContentDescription(c == null ? null : "Pairing code " + c);
            if (c != null) {
                log(L.t("Pairing requested by a PC"));
                setCaption(L.t("Enter the code shown below on your PC."));
                orb.pulse();
                if (scroll != null) scroll.post(() -> scroll.smoothScrollTo(0, tv ? 0 : Math.max(0, codeCard.getTop() - dp(120))));
            }
            refresh();
        });
    }

    // =================================================================================================
    // View helpers (aligned with Look.java editorial tokens & 8pt spacing rhythm + Aegis HUD grammar)
    // =================================================================================================
    private TextView hudMicroLabel(String title) {
        String upper = title != null ? title.toUpperCase(Locale.ROOT) : "";
        String full = "// " + upper;
        SpannableString styled = new SpannableString(full);
        styled.setSpan(new ForegroundColorSpan(CYAN), 0, 3, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
        styled.setSpan(new ForegroundColorSpan(MUTED), 3, full.length(), Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
        TextView t = text("", 11, false, MUTED);
        t.setText(styled);
        t.setTypeface(Typeface.MONOSPACE, Typeface.BOLD);
        t.setLetterSpacing(0.14f);
        return t;
    }

    private TextView[] tile(LinearLayout rowParent, String label) {
        LinearLayout t = new LinearLayout(this); t.setOrientation(LinearLayout.VERTICAL);
        t.setPadding(dp(12), dp(12), dp(12), dp(12));
        if (HUD) {
            t.setBackground(HudFrame.row(this, BTN_FILL_OFF, GLASS_LINE, Look.mix(GLASS_LINE, CYAN, 0.55f)));
        } else {
            t.setBackground(round(BTN_FILL_OFF, GLASS_LINE, BTN_R <= 4 ? 6 : 12));
        }
        LinearLayout top = new LinearLayout(this); top.setGravity(Gravity.CENTER_VERTICAL);
        TextView dot = text(HUD ? "■" : "●", HUD ? 8 : 9, false, MUTED); dot.setPadding(0, 0, dp(6), 0);
        if (HUD) dot.setTypeface(Typeface.MONOSPACE);
        TextView l = HUD
                ? text(label != null ? label.toUpperCase(Locale.ROOT) : "", 10, false, MUTED)
                : text(label, 11, true, MUTED);
        if (HUD) {
            l.setTypeface(Typeface.MONOSPACE, Typeface.BOLD);
            l.setLetterSpacing(0.14f);
        } else {
            l.setLetterSpacing(0.16f);
        }
        top.addView(dot); top.addView(l); t.addView(top);
        TextView v = HUD
                ? text("—", tv ? 16 : 14, false, TEXT)
                : text("—", tv ? 18 : 16, true, TEXT);
        if (HUD) {
            v.setTypeface(Typeface.MONOSPACE, Typeface.BOLD);
            v.setLetterSpacing(0.04f);
        }
        v.setPadding(0, dp(4), 0, 0); t.addView(v);
        LinearLayout.LayoutParams lp;
        if (rowParent.getOrientation() == LinearLayout.VERTICAL) {
            lp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            if (rowParent.getChildCount() > 0) lp.topMargin = dp(8);
        } else {
            lp = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1);
            if (rowParent.getChildCount() > 0) lp.leftMargin = dp(8);
        }
        rowParent.addView(t, lp);
        return new TextView[]{v, dot};
    }
    private void setTile(TextView value, TextView dot, String s, int color) { value.setText(s); dot.setTextColor(color); }

    /** Wide ribbon cell: micro label over a bold value, equal widths, single line each. */
    private TextView ribCell(LinearLayout row, String label) {
        LinearLayout c = new LinearLayout(this);
        c.setOrientation(LinearLayout.VERTICAL);
        TextView k = text(label.toUpperCase(java.util.Locale.ROOT), 10, true, MUTED);
        k.setGravity(Gravity.CENTER_HORIZONTAL);
        k.setSingleLine(true);
        if (HUD) k.setTypeface(Typeface.MONOSPACE, Typeface.BOLD);
        c.addView(k);
        TextView v = text("—", 14, true, TEXT);
        v.setGravity(Gravity.CENTER_HORIZONTAL);
        v.setSingleLine(true);
        v.setEllipsize(TextUtils.TruncateAt.END);
        c.addView(v);
        row.addView(c, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        return v;
    }

    private void refreshRibbon() {
        if (ribPc == null) return;
        boolean paired = relay.paired();
        ribPc.setText(paired ? L.t("PC online") : L.t("PC offline"));
        ribPc.setTextColor(paired ? OK : MUTED);
        String ssid = Profiles.ssid(this);
        ribWifi.setText(ssid.isEmpty() ? L.t("Unknown") : ssid);
        ribWifi.setTextColor(ssid.isEmpty() ? MUTED : TEXT);
        String prof = Profiles.current(this);
        ribProf.setText(prof.isEmpty() ? "—" : prof);
        ribProf.setTextColor(TEXT);
        ribBatt.setText(battPct());
        ribGlas.setText(L.t("READY".equals(relay.glasses().state()) ? "connected" : "not connected"));
        ribGlas.setTextColor("READY".equals(relay.glasses().state()) ? OK : MUTED);
        boolean run = relay.isRunning();
        ribRelay.setText(":" + RelayServer.PORT + " " + L.t(run ? "listening" : "Off"));
        ribRelay.setTextColor(run ? OK : MUTED);
    }

    private String battPct() {
        try {
            android.content.Intent bat = registerReceiver(null,
                    new android.content.IntentFilter(android.content.Intent.ACTION_BATTERY_CHANGED));
            if (bat == null) return "—";
            int l = bat.getIntExtra(android.os.BatteryManager.EXTRA_LEVEL, -1);
            int s = bat.getIntExtra(android.os.BatteryManager.EXTRA_SCALE, 0);
            return (l < 0 || s <= 0) ? "—" : (l * 100 / s) + " %";
        } catch (Exception e) { return "—"; }
    }

    /** Embedded device rows for the wide workspace; rebuilt only when the device signature changes. */
    private void refreshDevRows(boolean force) {
        if (devBox == null) return;
        org.json.JSONArray cards = relay.cards();
        GlassesLink g = relay.glasses();
        boolean sens = SensorService.running();
        String key = cards.toString() + "|" + g.name() + "|" + g.state() + "|" + sens;
        if (!force && key.equals(devKey)) return;
        devKey = key;
        devBox.removeAllViews();
        addDevRow(g.name().isEmpty() ? L.t("Glasses") : g.name(),
                L.t("READY".equals(g.state()) ? "connected" : "not connected"),
                "READY".equals(g.state()) ? OK : MUTED);
        int shown = 0;
        for (int i = 0; i < cards.length() && shown < 4; i++) {
            org.json.JSONObject c = cards.optJSONObject(i);
            if (c == null || c.optString("id").equals("glasses")) continue;
            int col;
            switch (c.optString("tone")) {
                case "ok": col = OK; break;
                case "warn": col = WARN; break;
                case "alert": col = ERR; break;
                case "muted": col = MUTED; break;
                default: col = CYAN;
            }
            addDevRow(c.optString("title"), c.optString("state"), col);
            shown++;
        }
        addDevRow(L.t("Phone sensors"), L.t(sens ? "on" : "off"), sens ? OK : MUTED);
    }

    private void addDevRow(String title, String state, int color) {
        TextView t = text((HUD ? "■ " : "● ") + title + "  ·  " + state, 13, false, color);
        t.setPadding(dp(2), dp(5), 0, dp(5));
        t.setOnClickListener(v -> startActivity(new Intent(this, DevicesActivity.class)));
        devBox.addView(t);
    }

    private String widgetKey = "";

    /** Push home-screen widgets only when device state actually changed (refresh() runs often). */
    private void refreshWidgets() {
        String key = relay.cards().toString() + "|" + relay.glasses().state() + "|" + relay.paired();
        if (key.equals(widgetKey)) return;
        widgetKey = key;
        GlassesWidget.refreshAll(this);
        DashboardWidget.refreshAll(this);
    }

    private LinearLayout sectionTitle(String title, String hint) {
        LinearLayout r = new LinearLayout(this); r.setGravity(Gravity.CENTER_VERTICAL);
        if (HUD) {
            r.setPadding(0, dp(2), 0, dp(6));
            r.setBackground(HudFrame.sectionRule(this, GLASS_LINE, CYAN));
            LinearLayout.LayoutParams rlp = new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            rlp.bottomMargin = dp(8);
            r.setLayoutParams(rlp);
            r.addView(hudMicroLabel(title), new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));
            if (hint != null) {
                TextView ht = text(hint, 10, false, FAINT);
                ht.setTypeface(Typeface.MONOSPACE);
                ht.setLetterSpacing(0.04f);
                r.addView(ht);
            }
            return r;
        }
        r.setPadding(0, 0, 0, dp(8));
        TextView t = text(title, 11, true, MUTED); t.setLetterSpacing(0.16f);
        r.addView(t, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));
        if (hint != null) r.addView(text(hint, 11, false, FAINT));
        return r;
    }

    private LinearLayout card() {
        LinearLayout c = new LinearLayout(this); c.setOrientation(LinearLayout.VERTICAL);
        int pad = dp(16);
        if (HUD) {
            c.setPadding(pad, dp(18), pad, pad);
            c.setBackground(HudFrame.card(this, GLASS, GLASS_LINE, CYAN));
            return c;
        }
        c.setPadding(pad, pad, pad, pad);
        c.setBackground(round(GLASS, GLASS_LINE, cardRadius()));
        return c;
    }

    private int cardRadius() { return BTN_R <= 4 ? 8 : 16; }

    private Button button(String s, boolean primary) { return button(s, -1, CYAN, primary ? STYLE_PRIMARY : STYLE_NORMAL); }

    /** Pill/editorial button (or angular mono HUD button when Aegis is active): vector icon, role surface, states. */
    private Button button(String s, int icon, int accent, int style) {
        Button b = new Button(this);
        b.setText(s);
        if (HUD) {
            b.setAllCaps(true);
            b.setTextSize(TypedValue.COMPLEX_UNIT_SP, tv ? 15 : watch ? 12 : 13);
            b.setTypeface(Typeface.MONOSPACE, Typeface.BOLD);
            b.setLetterSpacing(0.06f);
        } else {
            b.setAllCaps(false);
            b.setTextSize(TypedValue.COMPLEX_UNIT_SP, tv ? 18 : watch ? 14 : 15);
            b.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
            b.setLetterSpacing(0.01f);
        }
        int minH = dp(tv ? 56 : 48);
        b.setMinHeight(minH); b.setMinimumHeight(minH);
        b.setFocusable(true); b.setStateListAnimator(null); b.setElevation(0f);
        b.setGravity(Gravity.CENTER_VERTICAL | Gravity.START);
        b.setPadding(dp(watch ? 12 : 16), dp(12), dp(watch ? 12 : 16), dp(12));
        b.setCompoundDrawablePadding(dp(watch ? 8 : 12));
        b.setTag(R_ROLE, new int[]{icon, accent, style});
        styleButton(b, false);
        return b;
    }
    private static final int R_ROLE = 0x7e0b0001;   // 0x7e namespace: never collides with AAPT2's 0x7f ids

    private void setToggle(Button b, boolean on) { styleButton(b, on); }

    private void styleButton(Button b, boolean on) {
        int[] role = (int[]) b.getTag(R_ROLE);
        int icon = role[0], acc = role[1], style = role[2];
        boolean primary = style == STYLE_PRIMARY, danger = style == STYLE_DANGER, toggle = style == STYLE_TOGGLE;
        int solidAccent = (acc != 0) ? (0xFF000000 | acc) : CYAN;
        boolean neutral = (acc == 0 || acc == MUTED || acc == FAINT);

        int enabledText;
        int iconColor;
        Drawable idle;
        Drawable pressed;
        Drawable focused;
        Drawable disabled;

        if (HUD) {
            disabled = HudFrame.button(this, BTN_FILL_OFF, GLASS_LINE, GLASS_LINE, false);
            if (primary) {
                enabledText = Look.inkFor(solidAccent);
                iconColor = enabledText;
                int pressFill = Look.mix(solidAccent, BG_TOP, 0.20f);
                int focusFill = Look.mix(solidAccent, BG_TOP, 0.12f);
                idle = HudFrame.button(this, solidAccent, solidAccent, Look.mix(solidAccent, TEXT, 0.35f), false);
                pressed = HudFrame.button(this, pressFill, TEXT, TEXT, false);
                focused = HudFrame.button(this, focusFill, TEXT, TEXT, true);
            } else if (danger) {
                enabledText = DANGER_INK;
                iconColor = DANGER_INK;
                int idleFill = Look.mix(BTN_FILL, ERR, 0.08f);
                int idleLine = Look.mix(GLASS_LINE, ERR, 0.52f);
                int pressFill = Look.mix(BTN_FILL, ERR, 0.20f);
                int focusFill = Look.mix(idleFill, ERR, 0.14f);
                idle = HudFrame.button(this, idleFill, idleLine, ERR, false);
                pressed = HudFrame.button(this, pressFill, ERR, TEXT, false);
                focused = HudFrame.button(this, focusFill, ERR, Look.mix(ERR, TEXT, 0.35f), true);
            } else if (toggle) {
                if (on) {
                    enabledText = TEXT;
                    iconColor = solidAccent;
                    int idleFill = Look.mix(BTN_FILL, solidAccent, 0.10f);
                    int idleLine = Look.mix(GLASS_LINE, solidAccent, 0.48f);
                    int pressFill = Look.mix(idleFill, solidAccent, 0.14f);
                    int focusFill = Look.mix(idleFill, solidAccent, 0.12f);
                    idle = HudFrame.button(this, idleFill, idleLine, solidAccent, false);
                    pressed = HudFrame.button(this, pressFill, solidAccent, TEXT, false);
                    focused = HudFrame.button(this, focusFill, solidAccent, Look.mix(solidAccent, TEXT, 0.35f), true);
                } else {
                    enabledText = MUTED;
                    iconColor = MUTED;
                    int idleBracket = Look.mix(GLASS_LINE, MUTED, 0.45f);
                    int focusFill = Look.mix(BTN_FILL, solidAccent, 0.10f);
                    idle = HudFrame.button(this, BTN_FILL_OFF, GLASS_LINE, idleBracket, false);
                    pressed = HudFrame.button(this, BTN_FILL, Look.mix(GLASS_LINE, solidAccent, 0.55f), solidAccent, false);
                    focused = HudFrame.button(this, focusFill, solidAccent, Look.mix(solidAccent, TEXT, 0.30f), true);
                }
            } else {
                enabledText = TEXT;
                iconColor = TEXT;
                int bracketAccent = neutral ? CYAN : solidAccent;
                int idleLine = neutral ? GLASS_LINE : Look.mix(GLASS_LINE, solidAccent, 0.45f);
                int idleBracket = Look.mix(idleLine, bracketAccent, 0.65f);
                int pressFill = Look.mix(BTN_FILL, bracketAccent, 0.16f);
                int focusFill = Look.mix(BTN_FILL, bracketAccent, 0.12f);
                int focusBracket = Look.mix(bracketAccent, TEXT, 0.35f);
                idle = HudFrame.button(this, BTN_FILL, idleLine, idleBracket, false);
                pressed = HudFrame.button(this, pressFill, bracketAccent, TEXT, false);
                focused = HudFrame.button(this, focusFill, bracketAccent, focusBracket, true);
            }
        } else {
            disabled = glass(BTN_FILL_OFF, GLASS_LINE);
            if (primary) {
                enabledText = Look.inkFor(solidAccent);
                iconColor = enabledText;
                int pressFill = Look.mix(solidAccent, LIGHT ? TEXT : BG_TOP, 0.18f);
                int focusFill = Look.mix(solidAccent, BG_TOP, 0.14f);
                idle = glass(solidAccent, solidAccent);
                pressed = glass(pressFill, pressFill);
                focused = focusDrawable(focusFill, TEXT, solidAccent);
            } else if (danger) {
                enabledText = DANGER_INK;
                iconColor = DANGER_INK;
                int idleFill = Look.mix(BTN_FILL, ERR, LIGHT ? 0.05f : 0.08f);
                int idleLine = Look.mix(GLASS_LINE, ERR, LIGHT ? 0.45f : 0.55f);
                int pressFill = Look.mix(BTN_FILL, ERR, LIGHT ? 0.14f : 0.20f);
                int pressLine = Look.mix(GLASS_LINE, ERR, 0.80f);
                int ringColor = LIGHT ? ERR : Look.mix(ERR, TEXT, 0.22f);
                int focusFill = Look.mix(idleFill, ringColor, 0.12f);
                idle = glass(idleFill, idleLine);
                pressed = glass(pressFill, pressLine);
                focused = focusDrawable(focusFill, ringColor, ringColor);
            } else if (toggle) {
                int ringColor = LIGHT ? solidAccent : Look.mix(solidAccent, TEXT, 0.22f);
                if (on) {
                    enabledText = TEXT;
                    iconColor = LIGHT ? Look.mix(solidAccent, TEXT, 0.22f) : solidAccent;
                    int base = LIGHT ? GLASS : BTN_FILL;
                    int idleFill = Look.mix(base, solidAccent, LIGHT ? 0.06f : 0.08f);
                    int idleLine = Look.mix(GLASS_LINE, solidAccent, LIGHT ? 0.42f : 0.45f);
                    int pressFill = Look.mix(idleFill, solidAccent, 0.14f);
                    int pressLine = Look.mix(GLASS_LINE, solidAccent, 0.72f);
                    int focusFill = Look.mix(idleFill, ringColor, 0.10f);
                    idle = glass(idleFill, idleLine);
                    pressed = glass(pressFill, pressLine);
                    focused = focusDrawable(focusFill, ringColor, ringColor);
                } else {
                    enabledText = MUTED;
                    iconColor = MUTED;
                    int pressLine = Look.mix(GLASS_LINE, solidAccent, 0.45f);
                    int focusFill = Look.mix(BTN_FILL_OFF, ringColor, 0.10f);
                    idle = glass(BTN_FILL_OFF, GLASS_LINE);
                    pressed = glass(BTN_FILL, pressLine);
                    focused = focusDrawable(focusFill, ringColor, ringColor);
                }
            } else {
                enabledText = TEXT;
                iconColor = TEXT;
                int idleLine = neutral ? GLASS_LINE : Look.mix(GLASS_LINE, solidAccent, LIGHT ? 0.36f : 0.44f);
                int pressTarget = neutral ? TEXT : solidAccent;
                int pressFill = Look.mix(BTN_FILL, pressTarget, LIGHT ? 0.10f : 0.14f);
                int pressLine = Look.mix(GLASS_LINE, pressTarget, 0.68f);
                int ringSource = neutral ? CYAN : solidAccent;
                int ringColor = LIGHT ? ringSource : Look.mix(ringSource, TEXT, 0.20f);
                int focusFill = Look.mix(BTN_FILL, ringColor, 0.10f);
                idle = glass(BTN_FILL, idleLine);
                pressed = glass(pressFill, pressLine);
                focused = focusDrawable(focusFill, ringColor, ringColor);
            }
        }

        b.setTextColor(new ColorStateList(
                new int[][]{new int[]{-android.R.attr.state_enabled}, new int[]{}},
                new int[]{FAINT, enabledText}));
        PillIcon left = icon >= 0 ? new PillIcon(icon, iconColor, dp(1)) : null;
        PillIcon right = toggle ? PillIcon.toggle(on, acc, dp(1)) : null;
        b.setCompoundDrawablesRelativeWithIntrinsicBounds(left, null, right, null);

        StateListDrawable states = new StateListDrawable();
        states.addState(new int[]{android.R.attr.state_pressed}, pressed);
        states.addState(new int[]{android.R.attr.state_focused}, focused);
        states.addState(new int[]{-android.R.attr.state_enabled}, disabled);
        states.addState(new int[]{}, idle);
        b.setBackground(states);
    }

    /** Crisp 1.5dp editorial focus border inside a subtle outer TV D-pad focus halo, honoring BTN_R. */
    private LayerDrawable focusDrawable(int fill, int ringColor, int haloColor) {
        int outerRadius = BTN_R <= 4 ? BTN_R + 2 : BTN_R + 3;
        GradientDrawable halo = stroke(Color.TRANSPARENT, alphaColor(haloColor, LIGHT ? 64 : 92), outerRadius, 3f);
        GradientDrawable inner = stroke(fill, ringColor, BTN_R, 1.5f);
        LayerDrawable ld = new LayerDrawable(new Drawable[]{halo, inner});
        int inset = dp(2);
        ld.setLayerInset(1, inset, inset, inset, inset);
        ld.setPadding(0, 0, 0, 0);
        return ld;
    }

    /** Tonal flat surface honoring BTN_R with a crisp 1dp hairline edge. */
    private GradientDrawable glass(int fill, int strokeColor) {
        return round(fill, strokeColor, BTN_R);
    }

    private StateListDrawable focusOnly(int radius) {
        StateListDrawable s = new StateListDrawable();
        if (HUD) {
            s.addState(new int[]{android.R.attr.state_pressed},
                    HudFrame.row(this, Look.mix(GLASS, CYAN, 0.14f), CYAN, TEXT));
            s.addState(new int[]{android.R.attr.state_focused},
                    HudFrame.button(this, Look.mix(GLASS, CYAN, 0.10f), CYAN, Look.mix(CYAN, TEXT, 0.35f), true));
            s.addState(new int[]{}, HudFrame.sectionRule(this, GLASS_LINE, CYAN));
            return s;
        }
        s.addState(new int[]{android.R.attr.state_pressed},
                round(glassA(LIGHT ? 16 : 20), Color.TRANSPARENT, radius));
        s.addState(new int[]{android.R.attr.state_focused},
                stroke(Look.mix(GLASS, FOCUS_RING, 0.12f), FOCUS_RING, radius, 1.5f));
        s.addState(new int[]{}, round(Color.TRANSPARENT, Color.TRANSPARENT, radius));
        return s;
    }

    private Drawable bg() {
        GradientDrawable grad = new GradientDrawable(GradientDrawable.Orientation.TOP_BOTTOM, new int[]{BG_TOP, BG_MID, BG_BOTTOM});
        if (HUD) {
            return new LayerDrawable(new Drawable[]{grad, HudFrame.blueprintGrid(this, CYAN, 56)});
        }
        return grad;
    }
    private GradientDrawable round(int fill, int strokeColor, int radiusDp) {
        return stroke(fill, strokeColor, radiusDp, 1f);
    }
    private GradientDrawable stroke(int fill, int strokeColor, int radiusDp, float strokeDp) {
        GradientDrawable d = new GradientDrawable();
        d.setColor(fill);
        d.setCornerRadius(dp(radiusDp));
        d.setStroke(Math.max(1, dp(strokeDp)), strokeColor);
        return d;
    }
    private int flowInk(int c) { return LIGHT ? Look.mix(c, TEXT, 0.45f) : c; }
    private static int alphaColor(int rgb, int alpha) {
        return Color.argb(alpha, Color.red(rgb), Color.green(rgb), Color.blue(rgb));
    }
    @SuppressWarnings("deprecation")
    private void styleSystemBars() {
        // API 26 ignores LIGHT_NAVIGATION_BAR: keep a dark nav bar there so icons stay visible on light themes.
        getWindow().setStatusBarColor(BG_TOP);
        getWindow().setNavigationBarColor(LIGHT && android.os.Build.VERSION.SDK_INT < 27 ? TEXT : BG_BOTTOM);
        View decor = getWindow().getDecorView();
        int flags = decor.getSystemUiVisibility();
        int lightMask = View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR | View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR;
        decor.setSystemUiVisibility(LIGHT ? (flags | lightMask) : (flags & ~lightMask));
    }
    private TextView text(String s, int size, boolean bold, int color) { return text(s, size, bold, color, null); }
    private TextView text(String s, int size, boolean bold, int color, String family) {
        TextView t = new TextView(this); t.setText(s); t.setTextSize(TypedValue.COMPLEX_UNIT_SP, size); t.setTextColor(color);
        t.setLineSpacing(0f, 1.25f);
        if (family != null) t.setTypeface(Typeface.create(family, bold ? Typeface.BOLD : Typeface.NORMAL));
        else if (bold) t.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        return t;
    }
    private View spacer(int h) { View v = new View(this); v.setLayoutParams(new LinearLayout.LayoutParams(1, dp(h))); return v; }
    private int dp(float v) { return Math.round(TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v, getResources().getDisplayMetrics())); }
}
