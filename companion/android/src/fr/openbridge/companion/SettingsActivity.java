package fr.openbridge.companion;

import android.app.Activity;
import android.app.TimePickerDialog;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.media.projection.MediaProjectionManager;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.graphics.Typeface;
import android.graphics.drawable.Drawable;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.StateListDrawable;
import android.os.Bundle;
import android.os.SystemClock;
import android.provider.Settings;
import android.text.TextUtils;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.SeekBar;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONObject;

import java.net.Inet4Address;
import java.net.InetAddress;
import java.net.NetworkInterface;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Enumeration;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

/** Settings made on the phone itself: modules, context profiles, which messages reach the glasses, standalone mode,
 *  and diagnostics. Module changes are the same switches the PC sees (get_status) and can flip (set_modules). */
public class SettingsActivity extends Activity {
    private static final int REQ_VR_CAST = 48;
    private static final long APPS_CACHE_TTL_MS = 60_000L;
    private static final Object APPS_CACHE_LOCK = new Object();
    private static volatile AppsCache appsCache;

    private RelayServer relay;
    private LinearLayout profilesBox, appsBox, pairingCard;
    private Button autoBtn, accessBtn, directSyncBtn;
    private Button vrUseBtn, vrInputBtn, vrA11yBtn;
    private TextView vrInfoText;
    private boolean vrStarting;
    private final Map<String, Button> moduleBtns = new HashMap<>();
    private int appsRenderGen;

    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        L.init(this);
        relay = RelayServer.get(this, null);
        LinearLayout col = Look.page(this, L.t("Settings"), L.t("Modules, profiles, messages on the glasses, standalone mode."));
        java.util.List<LinearLayout> cards = new ArrayList<>();

        // ---- appearance ----
        LinearLayout ac = Look.card(this);
        ac.addView(Look.section(this, L.t("Appearance")));
        TextView themeLabel = Look.text(this, Look.HUD ? L.t("Theme").toUpperCase(Locale.ROOT) : L.t("Theme"),
                Look.HUD ? 11 : 13, !Look.HUD, Look.MUTED);
        if (Look.HUD) {
            themeLabel.setTypeface(Typeface.MONOSPACE, Typeface.BOLD);
            themeLabel.setLetterSpacing(0.12f);
        }
        Look.add(ac, themeLabel, Look.HUD ? 10 : 0);
        Themes.Theme cur = Themes.get(this);
        if (Look.wide(this)) {
            // Tablet: theme swatches as a 2-column gallery.
            LinearLayout trow = null;
            for (int i = 0; i < Themes.ALL.length; i++) {
                if (i % 2 == 0) {
                    trow = new LinearLayout(this);
                    trow.setOrientation(LinearLayout.HORIZONTAL);
                    Look.add(ac, trow, 8);
                }
                Themes.Theme t = Themes.ALL[i];
                LinearLayout.LayoutParams tlp = new LinearLayout.LayoutParams(
                        0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
                if (i % 2 == 1) tlp.leftMargin = Look.dp(this, 8);
                trow.addView(themeRow(t, t.id.equals(cur.id)), tlp);
            }
        } else {
            for (int i = 0; i < Themes.ALL.length; i++) {
                Themes.Theme t = Themes.ALL[i];
                boolean on = t.id.equals(cur.id);
                Look.add(ac, themeRow(t, on), 8);
            }
        }
        if (Look.HUD) {
            Look.add(ac, Look.text(this, L.t("Aegis HUD uses fixed angular corners."), 12, false, Look.MUTED), 16);
        } else {
            TextView shapeLabel = Look.text(this, Look.HUD ? L.t("Button shape").toUpperCase(Locale.ROOT) : L.t("Button shape"),
                    Look.HUD ? 11 : 13, !Look.HUD, Look.MUTED);
            if (Look.HUD) {
                shapeLabel.setTypeface(Typeface.MONOSPACE, Typeface.BOLD);
                shapeLabel.setLetterSpacing(0.12f);
            }
            Look.add(ac, shapeLabel, 16);
            int bs = Themes.btnStyle(this);
            String[] shapes = {L.t("Pill"), L.t("Rounded"), L.t("Square")};
            Button[] srow = new Button[3];
            for (int i = 0; i < 3; i++) {
                final int style = i;
                srow[i] = Look.button(this, shapes[i], Look.CYAN, bs == i);
                srow[i].setOnClickListener(v -> { Themes.setBtnStyle(this, style); recreate(); });
            }
            Look.add(ac, Look.row(this, srow), 8);
            Look.add(ac, Look.text(this, L.t("Applies at once, on every screen."), 12, false, Look.FAINT), 10);
        }
        cards.add(ac);

        // ---- modules ----
        LinearLayout mc = Look.card(this);
        mc.addView(Look.section(this, L.t("Modules")));
        for (String m : RelayServer.MODULES) {
            Button t = Look.add(mc, Look.toggle(this, moduleLabel(m), relay.module(m)), 8);
            moduleBtns.put(m, t);
            t.setOnClickListener(v -> {
                boolean on = !(Boolean) v.getTag();
                if ("sensors".equals(m)) { startActivity(new Intent(this, SensorsActivity.class)); return; }
                relay.setModule(m, on);
                Look.setToggle(t, moduleLabel(m), on);
            });
        }
        Look.add(mc, Look.text(this, L.t("The PC sees the same switches (Controls > Modules) and the glasses hide the menus that are off."), 12, false, Look.FAINT), 10);
        cards.add(mc);

        // ---- profiles ----
        LinearLayout pc = Look.card(this);
        pc.addView(Look.section(this, L.t("Profiles")));
        autoBtn = Look.toggle(this, L.t("Switch automatically"), Profiles.auto(this));
        autoBtn.setOnClickListener(v -> { boolean on = !(Boolean) v.getTag(); Profiles.setAuto(this, on); Look.setToggle(autoBtn, L.t("Switch automatically"), on); renderProfiles(); });
        Look.add(pc, autoBtn, Look.HUD ? 8 : 0);
        profilesBox = new LinearLayout(this); profilesBox.setOrientation(LinearLayout.VERTICAL);
        Look.add(pc, profilesBox, 8);
        cards.add(pc);
        renderProfiles();

        // ---- messages ----
        SharedPreferences f = NotifListener.filter(this);
        LinearLayout nc = Look.card(this);
        nc.addView(Look.section(this, L.t("Messages on the glasses")));
        boolean granted = NotifListener.accessGranted(this);
        accessBtn = Look.button(this, granted ? L.t("Notification access: allowed") : L.t("Allow notification access"), granted ? Look.OK : Look.CYAN, false);
        accessBtn.setOnClickListener(v -> startActivity(new Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS)));
        Look.add(nc, accessBtn, Look.HUD ? 8 : 0);
        Button priv = Look.add(nc, Look.toggle(this, L.t("Hide the text (sender only)"), f.getBoolean("private", false)), 8);
        priv.setOnClickListener(v -> { boolean on = !(Boolean) v.getTag(); f.edit().putBoolean("private", on).apply(); Look.setToggle(priv, L.t("Hide the text (sender only)"), on); });
        Button quiet = Look.add(nc, Look.toggle(this, quietLabel(f), f.getBoolean("quiet", false)), 8);
        quiet.setOnClickListener(v -> { boolean on = !(Boolean) v.getTag(); f.edit().putBoolean("quiet", on).apply(); Look.setToggle(quiet, quietLabel(f), on); });
        Button hours = Look.add(nc, Look.button(this, L.t("Change the quiet hours"), Look.MUTED, false), 8);
        hours.setOnClickListener(v -> pickQuiet(f, quiet));
        Look.add(nc, Look.text(this, L.t("Apps whose messages reach the glasses:"), 13, false, Look.MUTED), 14);
        appsBox = new LinearLayout(this); appsBox.setOrientation(LinearLayout.VERTICAL);
        Look.add(nc, appsBox, 6);
        Button more = Look.add(nc, Look.button(this, L.t("Show all apps"), Look.MUTED, false), 8);
        more.setOnClickListener(v -> { renderApps(true); more.setEnabled(false); });
        renderApps(false);
        cards.add(nc);

        // ---- standalone ----
        LinearLayout sc = Look.card(this);
        sc.addView(Look.section(this, L.t("Standalone mode")));
        Button sa = Look.toggle(this, L.t("Drive the glasses from the phone when the PC is away"), StandaloneHub.enabled(this));
        sa.setOnClickListener(v -> { boolean on = !(Boolean) v.getTag(); StandaloneHub.setEnabled(this, on); Look.setToggle(sa, L.t("Drive the glasses from the phone when the PC is away"), on); });
        Look.add(sc, sa, Look.HUD ? 8 : 0);
        Look.add(sc, Look.text(this, L.t("After 20 s without the PC, the phone shows the clock, messages, sport and Oracle answers on the glasses. The PC takes over again by itself, and gets the sport sessions."), 12, false, Look.FAINT), 8);
        cards.add(sc);

        // ---- station ----
        LinearLayout stc = Look.card(this);
        stc.addView(Look.section(this, L.t("Station")));
        Button stm = Look.toggle(this, L.t("Station mode (desk display)"), StationMode.on(this));
        stm.setOnClickListener(v -> { boolean on = !(Boolean) v.getTag(); StationMode.set(this, on); Look.setToggle(stm, L.t("Station mode (desk display)"), on); });
        stc.addView(stm);
        Look.add(stc, Look.text(this, L.t("Keeps the screen on; dims to a clock after 10 idle minutes."), 12, false, Look.FAINT), 8);
        Button rka = Look.toggle(this, L.t("Keep relay awake (CPU + Wi-Fi)"), BgPrefs.get(this, BgPrefs.KEY_RELAY_AWAKE, true));
        rka.setOnClickListener(v -> {
            boolean on = !(Boolean) v.getTag();
            BgPrefs.set(this, BgPrefs.KEY_RELAY_AWAKE, on);
            Look.setToggle(rka, L.t("Keep relay awake (CPU + Wi-Fi)"), on);
            if (RelayService.running(this)) RelayService.start(this);
        });
        Look.add(stc, rka, 12);
        Look.add(stc, Look.text(this, L.t("Uses more battery; keeps the relay reachable with the screen off."), 12, false, Look.FAINT), 8);
        cards.add(stc);

        // ---- air quality voice ----
        LinearLayout vc = Look.card(this);
        vc.addView(Look.section(this, L.t("Air quality voice")));
        Button sayAlerts = Look.toggle(this, L.t("Speak the air quality alerts"), Voice.enabled(this));
        sayAlerts.setOnClickListener(v -> {
            boolean on = !(Boolean) v.getTag();
            Voice.setEnabled(this, on);
            Look.setToggle(sayAlerts, L.t("Speak the air quality alerts"), on);
        });
        Look.add(vc, sayAlerts, Look.HUD ? 8 : 0);
        final String[] langValues = {Voice.LANG_AUTO, "fr", "en"};
        final String[] langLabels = {L.t("Auto"), "Français", "English"};
        Button[] langRow = new Button[3];
        for (int i = 0; i < 3; i++) {
            langRow[i] = Look.button(this, langLabels[i], Look.CYAN, Voice.lang(this).equals(langValues[i]));
            final String value = langValues[i];
            langRow[i].setOnClickListener(v -> {
                Voice.setLang(this, value);
                recreate();
            });
        }
        Look.add(vc, Look.row(this, langRow), 8);
        final TextView volLabel = Look.text(this, L.t("Volume") + ": " + Voice.volume(this) + " %", 13, false, Look.MUTED);
        SeekBar vol = new SeekBar(this);
        vol.setMax(100);
        vol.setProgress(Voice.volume(this));
        vol.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
            @Override public void onProgressChanged(SeekBar bar, int value, boolean fromUser) {
                Voice.setVolume(SettingsActivity.this, value);
                volLabel.setText(L.t("Volume") + ": " + value + " %");
            }
            @Override public void onStartTrackingTouch(SeekBar bar) { }
            @Override public void onStopTrackingTouch(SeekBar bar) { }
        });
        Look.add(vc, volLabel, 10);
        Look.add(vc, vol, 2);
        Button testVoice = Look.button(this, L.t("Test the voice"), Look.CYAN, false);
        testVoice.setOnClickListener(v -> {
            String speech = "fr".equals(Voice.resolvedLang(this))
                    ? "Ceci est un test. Quelqu'un vape ou fume. Il faut aérer."
                    : "This is a test. Someone is vaping or smoking. Open the windows.";
            Voice.sayNow(this, speech, Voice.resolvedLang(this));
        });
        Look.add(vc, testVoice, 10);
        Look.add(vc, Look.text(this, L.t("The PC decides when a threshold is crossed and sends the sentence. This phone speaks it at the volume above; the switch and the volume stay on this phone."), 12, false, Look.FAINT), 8);
        cards.add(vc);

        // ---- pairing ----
        pairingCard = Look.card(this);
        pairingCard.addView(Look.section(this, L.t("Pairing")));
        directSyncBtn = Look.toggle(this, L.t("Direct sync without code"), relay.everPaired() && relay.directSyncEnabled());
        directSyncBtn.setOnClickListener(v -> {
            if (!relay.everPaired()) {
                pairingCard.setVisibility(View.GONE);
                return;
            }
            if (relay.directSyncEnabled()) {
                relay.setDirectSync(false);
                Look.setToggle(directSyncBtn, L.t("Direct sync without code"), false);
                return;
            }
            Look.dialog(this)
                    .setTitle(L.t("Allow direct sync without code?"))
                    .setMessage(L.t("Any OpenBridge PC on your local network will be able to pair without typing a code while the app is open on screen. Full PC control still stays off by default."))
                    .setPositiveButton(L.t("Enable"), (d, w) -> {
                        relay.setDirectSync(true);
                        Look.setToggle(directSyncBtn, L.t("Direct sync without code"), true);
                    })
                    .setNegativeButton(L.t("Cancel"), null)
                    .show();
        });
        Look.add(pairingCard, directSyncBtn, Look.HUD ? 8 : 0);
        Look.add(pairingCard, Look.text(this, L.t("Sync with OpenBridge in one click without typing a 6-digit code (available after pairing this device at least once)."), 12, false, Look.MUTED), 8);
        pairingCard.setVisibility(relay.everPaired() ? View.VISIBLE : View.GONE);
        cards.add(pairingCard);

        // ---- app update ----
        LinearLayout uc = Look.card(this);
        uc.addView(Look.section(this, L.t("App update")));
        Button upd = Look.button(this, L.t("Check for updates"), Look.CYAN, false);
        upd.setOnClickListener(v -> SelfUpdater.checkNow(this, relay, true));
        Look.add(uc, upd, 8);
        Look.add(uc, Look.text(this, L.t("The PC serves signed updates; the phone verifies them and asks before installing."), 12, false, Look.FAINT), 8);
        cards.add(uc);

        // ---- vr ----
        LinearLayout vrc = Look.card(this);
        vrc.addView(Look.section(this, vrStr("vr_title", "Use in VR", "Utiliser en VR")));
        boolean vrOnInit = VrPrefs.isAuthorized(this) && VrScreenService.isRunning();
        vrUseBtn = Look.toggle(this, vrStr("vr_title", "Use in VR", "Utiliser en VR"), vrOnInit);
        vrUseBtn.setOnClickListener(v -> {
            boolean currentlyOn = VrPrefs.isAuthorized(this) && (VrScreenService.isRunning() || vrStarting);
            if (currentlyOn) {
                vrStarting = false;
                VrPrefs.revoke(this);
                VrScreenService.stop(this);
                refreshVrCard();
                return;
            }
            MediaProjectionManager mpm = (MediaProjectionManager) getSystemService(Context.MEDIA_PROJECTION_SERVICE);
            if (mpm == null) {
                android.widget.Toast.makeText(this, vrStr("vr_cast_denied", "Screen capture permission was not granted.", "Autorisation de capture d'écran refusée."), android.widget.Toast.LENGTH_SHORT).show();
                return;
            }
            startActivityForResult(mpm.createScreenCaptureIntent(), REQ_VR_CAST);
        });
        Look.add(vrc, vrUseBtn, Look.HUD ? 8 : 0);

        vrInputBtn = Look.toggle(this, vrStr("vr_input_title", "Allow touch control in VR", "Autoriser le contrôle tactile en VR"), vrOnInit && VrPrefs.isInputAllowed(this));
        vrInputBtn.setOnClickListener(v -> {
            boolean wantOn = !(Boolean) v.getTag();
            if (!VrPrefs.isAuthorized(this)) {
                android.widget.Toast.makeText(this, vrStr("vr_enable_first", "Enable Use in VR first.", "Activez d'abord Utiliser en VR."), android.widget.Toast.LENGTH_SHORT).show();
                refreshVrCard();
                return;
            }
            VrPrefs.setInputAllowed(this, wantOn);
            refreshVrCard();
            if (wantOn && !VrAccessibilityService.isEnabled()) {
                Look.dialog(this)
                        .setTitle(vrStr("vr_a11y_dialog_title", "Enable touch control?", "Activer le contrôle tactile ?"))
                        .setMessage(vrStr("vr_a11y_dialog_msg",
                                "To interact with this phone from OpenBridgeVR, enable OpenBridge VR touch control in Android Accessibility settings. No screen content is ever read.",
                                "Pour interagir avec ce téléphone depuis OpenBridgeVR, activez « Contrôle tactile VR OpenBridge » dans les paramètres d'accessibilité Android. Aucun contenu d'écran n'est lu."))
                        .setPositiveButton(vrStr("vr_open_settings", "Open settings", "Ouvrir les paramètres"),
                                (d, w) -> startActivity(new Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS)))
                        .setNegativeButton(vrStr("vr_cancel", "Cancel", "Annuler"), null)
                        .show();
            }
        });
        Look.add(vrc, vrInputBtn, 8);

        boolean a11yInit = VrAccessibilityService.isEnabled();
        vrA11yBtn = Look.button(this,
                a11yInit
                        ? vrStr("vr_a11y_btn_allowed", "VR accessibility service: active", "Service d'accessibilité VR : actif")
                        : vrStr("vr_a11y_btn_allow", "Enable VR accessibility service", "Activer le service d'accessibilité VR"),
                a11yInit ? Look.OK : Look.CYAN, false);
        vrA11yBtn.setOnClickListener(v -> startActivity(new Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS)));
        Look.add(vrc, vrA11yBtn, 8);

        vrInfoText = Look.text(this, "", 12, false, Look.MUTED);
        vrInfoText.setTypeface(Typeface.MONOSPACE);
        Look.add(vrc, vrInfoText, 10);

        Button vrCopyBtn = Look.button(this, vrStr("vr_token_copy", "Copy token", "Copier le jeton"), Look.CYAN, false);
        vrCopyBtn.setOnClickListener(v -> {
            ClipboardManager cm = (ClipboardManager) getSystemService(Context.CLIPBOARD_SERVICE);
            if (cm != null) {
                cm.setPrimaryClip(ClipData.newPlainText("OpenBridge VR Token", VrPrefs.token(this)));
                android.widget.Toast.makeText(this, vrStr("vr_token_copied", "VR token copied.", "Jeton VR copié."), android.widget.Toast.LENGTH_SHORT).show();
            }
        });
        Button vrRegenBtn = Look.button(this, vrStr("vr_token_regen", "Regenerate token", "Régénérer le jeton"), Look.MUTED, false);
        vrRegenBtn.setOnClickListener(v -> {
            VrPrefs.regenerateToken(this);
            refreshVrCard();
            android.widget.Toast.makeText(this, vrStr("vr_token_regenerated", "New VR token generated; previous headsets disconnected.", "Nouveau jeton VR généré ; les casques précédents sont révoqués."), android.widget.Toast.LENGTH_SHORT).show();
        });
        Look.add(vrc, Look.row(this, new Button[]{vrCopyBtn, vrRegenBtn}), 8);
        Look.add(vrc, Look.text(this, vrStr("vr_help",
                "Shares this phone screen with OpenBridgeVR on your local Wi-Fi. Turning this off or tapping the notification revokes access at once.",
                "Partage l'écran de ce téléphone avec OpenBridgeVR sur votre Wi-Fi local. Couper ce bouton ou la notification révoque l'accès immédiatement."), 12, false, Look.FAINT), 8);
        refreshVrCard();
        cards.add(vrc);

        // ---- more ----
        LinearLayout dc = Look.card(this);
        dc.addView(Look.section(this, L.t("More")));
        Button diag = Look.button(this, L.t("Diagnostics and log"), Look.CYAN, false);
        diag.setOnClickListener(v -> startActivity(new Intent(this, DiagnosticsActivity.class)));
        Look.add(dc, diag, Look.HUD ? 8 : 0);
        Button ai = Look.add(dc, Look.button(this, L.t("AI on this phone"), Look.VIOLET, false), 8);
        ai.setOnClickListener(v -> startActivity(new Intent(this, AiActivity.class)));
        Button quit = Look.add(dc, Look.button(this, L.t("Quit app"), Look.ERR, true), 12);
        quit.setFocusable(true);
        quit.setFocusableInTouchMode(false);
        quit.setContentDescription(L.t("Quit app"));
        quit.setOnClickListener(v -> CompanionExit.confirmAndQuit(this));
        Look.add(dc, Look.text(this, L.t("Stops the relay, glasses remote, sensors, audio bridge and wake word."), 12, false, Look.MUTED), 8);
        cards.add(dc);
        if (Look.wide(this)) {
            // Tablet: two card columns (appearance+modules+profiles | messages+standalone+station+pairing+more).
            LinearLayout row = new LinearLayout(this);
            row.setOrientation(LinearLayout.HORIZONTAL);
            LinearLayout left = new LinearLayout(this);
            left.setOrientation(LinearLayout.VERTICAL);
            LinearLayout right = new LinearLayout(this);
            right.setOrientation(LinearLayout.VERTICAL);
            for (int i = 0; i < cards.size(); i++) {
                LinearLayout parent = i < 3 ? left : right;
                int gap = (i == 0 || i == 3) ? 0 : 16;
                Look.add(parent, cards.get(i), gap);
            }
            row.addView(left, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
            LinearLayout.LayoutParams rlp = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
            rlp.leftMargin = Look.dp(this, 14);
            row.addView(right, rlp);
            col.addView(row);
        } else {
            for (int i = 0; i < cards.size(); i++) Look.add(col, cards.get(i), i == 0 ? 0 : 16);
        }
    }

    @Override protected void onResume() {
        super.onResume();
        if (accessBtn != null) {
            boolean granted = NotifListener.accessGranted(this);
            accessBtn.setText(granted ? L.t("Notification access: allowed") : L.t("Allow notification access"));
        }
        if (relay != null) {
            for (Map.Entry<String, Button> e : moduleBtns.entrySet()) {
                String m = e.getKey();
                Look.setToggle(e.getValue(), moduleLabel(m), relay.module(m));
            }
            if (pairingCard != null) {
                pairingCard.setVisibility(relay.everPaired() ? View.VISIBLE : View.GONE);
            }
            if (directSyncBtn != null) {
                Look.setToggle(directSyncBtn, L.t("Direct sync without code"), relay.everPaired() && relay.directSyncEnabled());
            }
        }
        if (autoBtn != null) {
            Look.setToggle(autoBtn, L.t("Switch automatically"), Profiles.auto(this));
        }
        if (profilesBox != null) {
            renderProfiles();
        }
        refreshVrCard();
    }

    @Override protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode == REQ_VR_CAST) {
            if (resultCode == RESULT_OK && data != null) {
                vrStarting = true;
                VrPrefs.setAuthorized(this, true);
                VrScreenService.start(this, resultCode, data);
            } else {
                vrStarting = false;
                VrPrefs.revoke(this);
                android.widget.Toast.makeText(this, vrStr("vr_cast_denied", "Screen capture permission was not granted.", "Autorisation de capture d'écran refusée."), android.widget.Toast.LENGTH_SHORT).show();
            }
            refreshVrCard();
        }
    }

    private void refreshVrCard() {
        if (vrUseBtn == null) return;
        if (VrScreenService.isRunning()) {
            vrStarting = false;
        }
        boolean vrOn = VrPrefs.isAuthorized(this) && (VrScreenService.isRunning() || vrStarting);
        Look.setToggle(vrUseBtn, vrStr("vr_title", "Use in VR", "Utiliser en VR"), vrOn);
        if (vrInputBtn != null) {
            Look.setToggle(vrInputBtn, vrStr("vr_input_title", "Allow touch control in VR", "Autoriser le contrôle tactile en VR"), vrOn && VrPrefs.isInputAllowed(this));
            vrInputBtn.setAlpha(vrOn ? 1.0f : 0.55f);
        }
        if (vrA11yBtn != null) {
            boolean a11yOn = VrAccessibilityService.isEnabled();
            vrA11yBtn.setText(a11yOn
                    ? vrStr("vr_a11y_btn_allowed", "VR accessibility service: active", "Service d'accessibilité VR : actif")
                    : vrStr("vr_a11y_btn_allow", "Enable VR accessibility service", "Activer le service d'accessibilité VR"));
        }
        if (vrInfoText != null) {
            String url = "http://" + localIpv4() + ":" + VrPrefs.port(this);
            String tok = maskToken(VrPrefs.token(this));
            vrInfoText.setText(vrStr("vr_url_label", "Local VR URL", "URL VR locale") + ": " + url
                    + "\n" + vrStr("vr_token_label", "VR token", "Jeton VR") + ": " + tok);
        }
    }

    private String vrStr(String resName, String en, String fr) {
        int id = getResources().getIdentifier(resName, "string", getPackageName());
        if (id != 0) {
            try { return getString(id); } catch (RuntimeException ignored) { }
        }
        return "fr".equalsIgnoreCase(Locale.getDefault().getLanguage()) ? fr : en;
    }

    private static String maskToken(String token) {
        if (token == null || token.isEmpty()) return "-";
        if (token.length() <= 8) return "••••";
        return token.substring(0, 4) + "••••" + token.substring(token.length() - 4);
    }

    private static String localIpv4() {
        String fallback = null;
        try {
            Enumeration<NetworkInterface> ifaces = NetworkInterface.getNetworkInterfaces();
            while (ifaces != null && ifaces.hasMoreElements()) {
                NetworkInterface ni = ifaces.nextElement();
                if (!ni.isUp() || ni.isLoopback() || ni.isVirtual()) continue;
                String name = ni.getName() == null ? "" : ni.getName().toLowerCase(Locale.ROOT);
                boolean wifiLike = name.startsWith("wlan") || name.startsWith("wifi") || name.startsWith("eth");
                Enumeration<InetAddress> addrs = ni.getInetAddresses();
                while (addrs.hasMoreElements()) {
                    InetAddress addr = addrs.nextElement();
                    if (!(addr instanceof Inet4Address) || addr.isLoopbackAddress()) continue;
                    String ip = addr.getHostAddress();
                    if (ip == null || ip.isEmpty()) continue;
                    if (wifiLike && addr.isSiteLocalAddress()) return ip;
                    if (fallback == null && addr.isSiteLocalAddress()) fallback = ip;
                }
            }
        } catch (Exception ignored) { }
        return fallback != null ? fallback : "<phone-ip>";
    }

    private LinearLayout themeRow(Themes.Theme t, boolean selected) {
        int accent = 0xFF000000 | t.accent;
        int fg = selected ? Look.inkFor(accent) : Look.TEXT;

        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        int hPad = Look.dp(this, 14);
        int vPad = Look.dp(this, 11);
        row.setPadding(hPad, vPad, hPad, vPad);
        row.setMinimumHeight(Look.dp(this, 56));
        row.setClickable(true);
        row.setFocusable(true);

        Drawable idle;
        Drawable pressed;
        Drawable focused;
        if (Look.HUD) {
            if (selected) {
                int pressFill = Look.mix(accent, Look.BG_TOP, 0.20f);
                int focusFill = Look.mix(accent, Look.BG_TOP, 0.12f);
                idle = HudFrame.button(this, accent, accent, Look.mix(accent, Look.TEXT, 0.35f), false);
                pressed = HudFrame.button(this, pressFill, Look.TEXT, Look.TEXT, false);
                focused = HudFrame.button(this, focusFill, Look.TEXT, Look.TEXT, true);
            } else {
                int idleLine = Look.mix(Look.GLASS_LINE, accent, 0.45f);
                int idleBracket = Look.mix(idleLine, accent, 0.65f);
                int pressFill = Look.mix(Look.BTN_FILL, accent, 0.16f);
                int focusFill = Look.mix(Look.BTN_FILL, accent, 0.12f);
                int focusBracket = Look.mix(accent, Look.TEXT, 0.35f);
                idle = HudFrame.button(this, Look.BTN_FILL, idleLine, idleBracket, false);
                pressed = HudFrame.button(this, pressFill, accent, Look.TEXT, false);
                focused = HudFrame.button(this, focusFill, accent, focusBracket, true);
            }
        } else {
            int r = Math.min(Look.BTN_RADIUS, 16);
            if (selected) {
                int edge = Look.mix(accent, fg, 0.22f);
                int pressFill = Look.mix(accent, Look.LIGHT ? Look.TEXT : Look.BG_TOP, 0.16f);
                int focusFill = Look.mix(accent, Look.BG_TOP, 0.14f);
                idle = Look.stroke(this, accent, edge, r, 1.25f);
                pressed = Look.round(this, pressFill, pressFill, r);
                focused = Look.stroke(this, focusFill, Look.TEXT, r, 1.5f);
            } else {
                int idleLine = Look.mix(Look.GLASS_LINE, accent, Look.LIGHT ? 0.40f : 0.48f);
                int pressFill = Look.mix(Look.BTN_FILL, accent, Look.LIGHT ? 0.10f : 0.14f);
                int pressLine = Look.mix(Look.GLASS_LINE, accent, 0.72f);
                int ring = Look.LIGHT ? accent : Look.mix(accent, Look.TEXT, 0.20f);
                int focusFill = Look.mix(Look.BTN_FILL, ring, 0.10f);
                idle = Look.round(this, Look.BTN_FILL, idleLine, r);
                pressed = Look.round(this, pressFill, pressLine, r);
                focused = Look.stroke(this, focusFill, ring, r, 1.5f);
            }
        }

        StateListDrawable st = new StateListDrawable();
        st.addState(new int[]{android.R.attr.state_pressed}, pressed);
        st.addState(new int[]{android.R.attr.state_focused}, focused);
        st.addState(new int[]{}, idle);
        row.setBackground(st);

        row.addView(swatchBadge(t.bgMid, accent, selected ? fg : accent));

        LinearLayout copy = new LinearLayout(this);
        copy.setOrientation(LinearLayout.VERTICAL);
        TextView name;
        if (Look.HUD) {
            name = Look.text(this, t.name.toUpperCase(Locale.ROOT), 14, false, fg);
            name.setTypeface(Typeface.MONOSPACE, Typeface.BOLD);
            name.setLetterSpacing(0.08f);
        } else {
            name = Look.text(this, t.name, 15, true, fg);
        }
        name.setMaxLines(1);
        name.setEllipsize(TextUtils.TruncateAt.END);
        copy.addView(name);

        String subKey = themeSubtitle(t.id);
        if (!subKey.isEmpty()) {
            TextView sub = Look.text(this, L.t(subKey), Look.HUD ? 11 : 12, false, selected ? fg : Look.MUTED);
            if (Look.HUD) {
                sub.setTypeface(Typeface.MONOSPACE, Typeface.NORMAL);
                sub.setLetterSpacing(0.02f);
            }
            if (selected) sub.setAlpha(0.88f);
            sub.setMaxLines(2);
            sub.setEllipsize(TextUtils.TruncateAt.END);
            Look.add(copy, sub, 2);
        }

        LinearLayout.LayoutParams clp = new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        clp.leftMargin = Look.dp(this, 12);
        clp.rightMargin = Look.dp(this, 10);
        row.addView(copy, clp);

        TextView mark = Look.text(this, Look.HUD ? (selected ? "■" : "□") : (selected ? "●" : "○"),
                14, false, selected ? fg : Look.FAINT);
        if (Look.HUD) mark.setTypeface(Typeface.MONOSPACE, Typeface.BOLD);
        row.addView(mark, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        final String id = t.id;
        row.setOnClickListener(v -> { Themes.setTheme(this, id); recreate(); });
        row.setContentDescription(t.name + ", " + L.t(subKey) + (selected ? ", " + L.t("selected") : ""));
        return row;
    }

    private FrameLayout swatchBadge(int bgMid, int accent, int ringColor) {
        int outerSize = Look.dp(this, 28);
        int innerSize = Look.dp(this, 10);
        FrameLayout badge = new FrameLayout(this);

        if (Look.HUD) {
            badge.setBackground(HudFrame.row(this, 0xFF000000 | bgMid, ringColor, ringColor));
            View dot = new View(this);
            dot.setBackgroundColor(accent);
            badge.addView(dot, new FrameLayout.LayoutParams(innerSize, innerSize, Gravity.CENTER));
        } else {
            GradientDrawable outer = new GradientDrawable();
            outer.setShape(GradientDrawable.OVAL);
            outer.setColor(0xFF000000 | bgMid);
            outer.setStroke(Math.max(1, Look.dp(this, 1.5f)), ringColor);
            badge.setBackground(outer);

            View dot = new View(this);
            GradientDrawable inner = new GradientDrawable();
            inner.setShape(GradientDrawable.OVAL);
            inner.setColor(accent);
            dot.setBackground(inner);
            badge.addView(dot, new FrameLayout.LayoutParams(innerSize, innerSize, Gravity.CENTER));
        }
        badge.setLayoutParams(new LinearLayout.LayoutParams(outerSize, outerSize));
        return badge;
    }

    private static String themeSubtitle(String id) {
        switch (id) {
            case "nebula": return "Midnight slate, cornflower blue";
            case "abyss": return "True black, glacial ice";
            case "arctic": return "Warm paper, petrol ink";
            case "sunset": return "Umber dusk, terracotta";
            case "forest": return "Deep pine, aged brass";
            case "crimson": return "Oxblood, rose garnet";
            case "royal": return "Smoked plum, satin gold";
            case "mono": return "Graphite, platinum";
            case "aegis": return "Tactical HUD, phosphor on black";
            default: return "";
        }
    }

    static String moduleLabel(String m) {
        switch (m) {
            case "oracle": return L.t("Oracle");
            case "messages": return L.t("Messages");
            case "sport": return L.t("Sport");
            case "tv": return L.t("TV");
            case "vacuum": return L.t("Vacuum");
            case "sensors": return L.t("Phone sensors");
            default: return m;
        }
    }

    private void renderProfiles() {
        profilesBox.removeAllViews();
        JSONArray l = Profiles.list(this);
        String cur = Profiles.current(this);
        for (int i = 0; i < l.length(); i++) {
            JSONObject p = l.optJSONObject(i);
            if (p == null) continue;
            String id = p.optString("id");
            boolean on = id.equals(cur);
            Button bt = Look.add(profilesBox, Look.button(this, (on ? "● " : "○ ") + Profiles.label(id, p.optString("name")) + "   ·   " + ruleText(p.optJSONObject("rule")), on ? Look.OK : Look.MUTED, false), 6);
            bt.setOnClickListener(v -> {
                if (Profiles.auto(this)) { Profiles.setAuto(this, false); Look.setToggle(autoBtn, L.t("Switch automatically"), false); }
                Profiles.apply(this, id, false);
                renderProfiles();
            });
            bt.setOnLongClickListener(v -> { editRule(l, p); return true; });
        }
        Look.add(profilesBox, Look.text(this, L.t("Tap to use a profile now; hold to change its rule."), 12, false, Look.FAINT), 8);
    }

    private String ruleText(JSONObject r) {
        if (r == null) return L.t("by hand");
        switch (r.optString("type")) {
            case "sensor": return L.t("when a sport sensor connects");
            case "wifi": return r.optString("ssid").isEmpty() ? L.t("on a Wi-Fi network (to set)") : L.t("on Wi-Fi") + " " + r.optString("ssid");
            case "time": return r.optString("from") + "-" + r.optString("to");
            default: return L.t("by hand");
        }
    }

    private void editRule(JSONArray l, JSONObject p) {
        JSONObject r = p.optJSONObject("rule");
        if (r == null) return;
        try {
            switch (r.optString("type")) {
                case "wifi": {
                    String now = Profiles.ssid(this);
                    if (now.isEmpty()) {
                        requestPermissions(new String[]{"android.permission.ACCESS_FINE_LOCATION"}, 41);
                        android.widget.Toast.makeText(this, L.t("Connect to the network first (Android needs location access to read its name)."), android.widget.Toast.LENGTH_LONG).show();
                        return;
                    }
                    r.put("ssid", now);
                    break;
                }
                case "time": {
                    int from = Profiles.minutes(r.optString("from"));
                    new TimePickerDialog(this, Look.pickerTheme(), (tp, h, m) -> {
                        try { r.put("from", String.format(Locale.ROOT, "%02d:%02d", h, m)); } catch (Exception ignored) { }
                        int to = Profiles.minutes(r.optString("to"));
                        new TimePickerDialog(this, Look.pickerTheme(), (tp2, h2, m2) -> {
                            try { r.put("to", String.format(Locale.ROOT, "%02d:%02d", h2, m2)); Profiles.save(this, l); } catch (Exception ignored) { }
                            renderProfiles();
                        }, to / 60, to % 60, true).show();
                    }, from / 60, from % 60, true).show();
                    return;
                }
                default: return;
            }
            Profiles.save(this, l);
            renderProfiles();
        } catch (Exception ignored) { }
    }

    private String quietLabel(SharedPreferences f) {
        int a = f.getInt("quiet_from", 22 * 60), b = f.getInt("quiet_to", 7 * 60);
        return String.format(Locale.ROOT, "%s %02d:%02d-%02d:%02d", L.t("Quiet hours"), a / 60, a % 60, b / 60, b % 60);
    }

    private void pickQuiet(SharedPreferences f, Button quiet) {
        int a = f.getInt("quiet_from", 22 * 60);
        new TimePickerDialog(this, Look.pickerTheme(), (tp, h, m) -> {
            f.edit().putInt("quiet_from", h * 60 + m).apply();
            int b = f.getInt("quiet_to", 7 * 60);
            new TimePickerDialog(this, Look.pickerTheme(), (tp2, h2, m2) -> {
                f.edit().putInt("quiet_to", h2 * 60 + m2).apply();
                Look.setToggle(quiet, quietLabel(f), f.getBoolean("quiet", false));
            }, b / 60, b % 60, true).show();
        }, a / 60, a % 60, true).show();
    }

    private void renderApps(boolean all) {
        final int gen = ++appsRenderGen;
        List<AppEntry> hit = freshAppsCache();
        if (hit != null) {
            bindApps(hit, all);
            return;
        }
        appsBox.removeAllViews();
        appsBox.addView(Look.text(this, L.t("Loading apps…"), 13, false, Look.MUTED));
        final PackageManager pm = getApplicationContext().getPackageManager();
        final String selfPkg = getPackageName();
        Thread t = new Thread(() -> {
            List<AppEntry> loaded = loadAppsCached(pm, selfPkg);
            runOnUiThread(() -> {
                if (!isDestroyed() && gen == appsRenderGen) {
                    bindApps(loaded, all);
                }
            });
        }, "ob-settings-apps");
        t.setDaemon(true);
        t.start();
    }

    private void bindApps(List<AppEntry> allApps, boolean all) {
        appsBox.removeAllViews();
        SharedPreferences f = NotifListener.filter(this);
        Set<String> chosen = new HashSet<>(NotifListener.chosen(this));
        int shown = 0;
        for (AppEntry a : allApps) {
            boolean known = NotifListener.APPS.contains(a.pkg) || chosen.contains(a.pkg);
            if (!all && !known) continue;
            if (all && !known && a.system && !a.pkg.contains("messag")) continue;
            shown++;
            Button t = Look.add(appsBox, Look.toggle(this, a.label, chosen.contains(a.pkg)), 6);
            t.setOnClickListener(v -> {
                boolean on = !(Boolean) v.getTag();
                Set<String> s = new HashSet<>(NotifListener.chosen(this));
                if (on) s.add(a.pkg); else s.remove(a.pkg);
                f.edit().putStringSet("apps", s).apply();
                Look.setToggle(t, a.label, on);
            });
        }
        if (shown == 0) appsBox.addView(Look.text(this, L.t("No messaging app found."), 13, false, Look.MUTED));
    }

    private static List<AppEntry> freshAppsCache() {
        AppsCache c = appsCache;
        if (c != null && (SystemClock.elapsedRealtime() - c.atMs) < APPS_CACHE_TTL_MS) {
            return c.entries;
        }
        return null;
    }

    private static List<AppEntry> loadAppsCached(PackageManager pm, String selfPkg) {
        synchronized (APPS_CACHE_LOCK) {
            List<AppEntry> hit = freshAppsCache();
            if (hit != null) return hit;
            List<AppEntry> apps = new ArrayList<>();
            Set<String> seen = new HashSet<>();
            Intent main = new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER);
            List<ResolveInfo> infos;
            try {
                infos = pm.queryIntentActivities(main, 0);
            } catch (RuntimeException ignored) {
                return Collections.emptyList();
            }
            if (infos != null) {
                for (ResolveInfo ri : infos) {
                    if (ri == null || ri.activityInfo == null) continue;
                    String pkg = ri.activityInfo.packageName;
                    if (pkg == null || !seen.add(pkg) || pkg.equals(selfPkg)) continue;
                    boolean sys = ri.activityInfo.applicationInfo != null
                            && (ri.activityInfo.applicationInfo.flags & ApplicationInfo.FLAG_SYSTEM) != 0;
                    apps.add(new AppEntry(String.valueOf(ri.loadLabel(pm)), pkg, sys));
                }
            }
            Collections.sort(apps, (x, y) -> x.label.compareToIgnoreCase(y.label));
            List<AppEntry> frozen = Collections.unmodifiableList(apps);
            appsCache = new AppsCache(frozen, SystemClock.elapsedRealtime());
            return frozen;
        }
    }

    private static final class AppEntry {
        final String label;
        final String pkg;
        final boolean system;

        AppEntry(String label, String pkg, boolean system) {
            this.label = label;
            this.pkg = pkg;
            this.system = system;
        }
    }

    private static final class AppsCache {
        final List<AppEntry> entries;
        final long atMs;

        AppsCache(List<AppEntry> entries, long atMs) {
            this.entries = entries;
            this.atMs = atMs;
        }
    }
}
