package fr.openbridge.companion;

import android.app.Activity;
import android.bluetooth.BluetoothAdapter;
import android.bluetooth.BluetoothDevice;
import android.companion.CompanionDeviceManager;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.view.View;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONObject;

/**
 * Companion screen for PC -> Phone -> Bluetooth Earbuds audio bridge.
 * Lets the owner monitor incoming PC audio, scan & pair earbuds via public createBond() or
 * CompanionDeviceManager, jump to native Bluetooth settings when Android requires a system tap
 * for an already-bonded A2DP device, and guard speaker fallback.
 */
public class AudioActivity extends Activity {
    private static final int REQ_PERM = 71;
    private static final int REQ_CDM = 72;

    private final Handler h = new Handler(Looper.getMainLooper());
    private TextView streamLine, btLine, detailLine, actionMsg;
    private Button scanBtn, cdmBtn, btSettingsBtn, stopStreamBtn, btOnlyToggle;
    private LinearLayout listBox;
    private volatile boolean scanning;
    private volatile boolean destroyed;
    private JSONArray lastScan = new JSONArray();

    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        L.init(this);
        LinearLayout col = Look.page(this, L.t("PC Audio"), L.t("Stream PC music to Bluetooth earbuds over Wi-Fi."));

        // ---- live bridge status ----
        LinearLayout sc = Look.card(this);
        sc.addView(Look.section(this, L.t("Audio bridge")));
        streamLine = Look.add(sc, Look.text(this, L.t("Waiting for PC stream"), 15, true, Look.TEXT), 6);
        btLine = Look.add(sc, Look.text(this, L.t("Checking Bluetooth earbuds…"), 13, false, Look.MUTED), 4);
        detailLine = Look.add(sc, Look.text(this, "", 12, false, Look.FAINT), 4);
        btOnlyToggle = Look.add(sc, Look.toggle(this, L.t("Earbuds only (mute speaker)"), AudioRelayService.isRequireBt()), 10);
        btOnlyToggle.setOnClickListener(v -> {
            boolean next = !AudioRelayService.isRequireBt();
            AudioRelayService.setRequireBt(next);
            btOnlyToggle.setCompoundDrawablesWithIntrinsicBounds(null, null,
                    PillIcon.toggle(next, Look.OK, getResources().getDisplayMetrics().density), null);
        });
        stopStreamBtn = Look.add(sc, Look.button(this, L.t("Stop PC stream"), Look.ERR, false), 8);
        stopStreamBtn.setOnClickListener(v -> {
            AudioRelayService.stopSession(this);
            refreshNow();
        });
        Look.add(col, sc, 0);

        // ---- bluetooth earbuds actions ----
        LinearLayout ac = Look.card(this);
        ac.addView(Look.section(this, L.t("Bluetooth earbuds")));
        scanBtn = Look.button(this, L.t("Scan earbuds"), Look.CYAN, true);
        scanBtn.setOnClickListener(v -> startScan());
        cdmBtn = Look.button(this, L.t("Pair (Android)"), Look.VIOLET, false);
        cdmBtn.setOnClickListener(v -> launchCdm(getIntent().getStringExtra("name_hint")));
        btSettingsBtn = Look.button(this, L.t("Bluetooth settings"), Look.CYAN, false);
        btSettingsBtn.setOnClickListener(v -> BtAudioManager.get(this).openBluetoothSettings());
        Look.add(ac, Look.row(this, scanBtn, cdmBtn), 6);
        Look.add(ac, btSettingsBtn, 8);
        actionMsg = Look.add(ac, Look.text(this, "", 12, false, Look.MUTED), 8);
        Look.add(col, ac, 16);

        // ---- bonded & discovered audio devices ----
        Look.add(col, Look.section(this, L.t("Earbuds and audio devices")), 18);
        listBox = new LinearLayout(this);
        listBox.setOrientation(LinearLayout.VERTICAL);
        Look.add(col, listBox, 6);

        handleExtras(getIntent());
    }

    @Override protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        handleExtras(intent);
    }

    private void handleExtras(Intent i) {
        if (i == null) return;
        if (i.getBooleanExtra("trigger_cdm", false)) {
            i.removeExtra("trigger_cdm");
            h.post(() -> launchCdm(i.getStringExtra("name_hint")));
        } else if (i.getBooleanExtra("open_bt_settings", false)) {
            i.removeExtra("open_bt_settings");
            BtAudioManager.get(this).openBluetoothSettings();
        }
    }

    private boolean ensurePermissions() {
        if (Build.VERSION.SDK_INT >= 31) {
            boolean needConn = checkSelfPermission("android.permission.BLUETOOTH_CONNECT") != PackageManager.PERMISSION_GRANTED;
            boolean needScan = checkSelfPermission("android.permission.BLUETOOTH_SCAN") != PackageManager.PERMISSION_GRANTED;
            if (needConn || needScan) {
                requestPermissions(new String[]{"android.permission.BLUETOOTH_CONNECT", "android.permission.BLUETOOTH_SCAN"}, REQ_PERM);
                return false;
            }
        }
        return true;
    }

    private void launchCdm(String hint) {
        if (!ensurePermissions()) return;
        actionMsg.setText(L.t("Opening Android pairing chooser…"));
        BtAudioManager.requestCompanionAssociation(this, hint, REQ_CDM, err -> runOnUiThread(() -> actionMsg.setText(err)));
    }

    private void startScan() {
        if (scanning || !ensurePermissions()) return;
        scanning = true;
        scanBtn.setEnabled(false);
        scanBtn.setText(L.t("Scanning…"));
        actionMsg.setText(L.t("Put your earbuds in pairing mode nearby…"));
        new Thread(() -> {
            try {
                JSONArray found = BtAudioManager.get(this).scan(8);
                lastScan = found;
                runOnUiThread(() -> {
                    actionMsg.setText(found.length() + " " + L.t("device(s) found"));
                    renderList(found);
                });
            } catch (Exception e) {
                runOnUiThread(() -> actionMsg.setText(e.getMessage() == null ? L.t("Scan failed") : e.getMessage()));
            } finally {
                scanning = false;
                runOnUiThread(() -> {
                    scanBtn.setEnabled(true);
                    scanBtn.setText(L.t("Scan earbuds"));
                });
            }
        }, "bt-audio-scan").start();
    }

    private void connectDevice(String addr, String name) {
        if (!ensurePermissions()) return;
        actionMsg.setText(L.t("Connecting") + " " + (name == null || name.isEmpty() ? addr : name) + "…");
        new Thread(() -> {
            try {
                JSONObject res = BtAudioManager.get(this).connect(addr, name, true, false);
                String st = res.optString("state");
                String msg = "CONNECTED".equals(st) ? L.t("Earbuds connected!")
                        : "BONDING_PENDING".equals(st) ? L.t("Confirm Bluetooth pairing prompt.")
                        : L.t("Tap earbuds in Bluetooth settings to connect.");
                runOnUiThread(() -> {
                    actionMsg.setText(msg);
                    refreshNow();
                });
            } catch (Exception e) {
                runOnUiThread(() -> actionMsg.setText(e.getMessage() == null ? L.t("Connection failed") : e.getMessage()));
            }
        }, "bt-audio-connect").start();
    }

    private final Runnable tick = new Runnable() {
        @Override public void run() {
            if (destroyed) return;
            refreshNow();
            h.postDelayed(this, 1000);
        }
    };

    private void refreshNow() {
        try {
            JSONObject st = BtAudioManager.get(this).status();
            JSONObject stream = st.optJSONObject("stream");
            boolean running = stream != null && stream.optBoolean("running", false);
            boolean cli = stream != null && stream.optBoolean("client_connected", false);
            long kb = stream != null ? stream.optLong("bytes_received", 0) / 1024 : 0;
            streamLine.setText(running
                    ? (cli ? "● " + L.t("Streaming PC audio") + " (" + kb + " KB)" : "● " + L.t("Ready for PC stream"))
                    : "○ " + L.t("Waiting for PC stream"));
            streamLine.setTextColor(running ? (cli ? Look.OK : Look.CYAN) : Look.MUTED);
            stopStreamBtn.setVisibility(running ? View.VISIBLE : View.GONE);

            boolean a2dp = st.optBoolean("a2dp_connected", false);
            JSONArray devs = st.optJSONArray("a2dp_devices");
            String dName = (devs != null && devs.length() > 0) ? devs.optJSONObject(0).optString("name", "") : "";
            if (a2dp) {
                btLine.setText("● " + L.t("Earbuds connected") + (dName.isEmpty() ? "" : " · " + dName));
                btLine.setTextColor(Look.OK);
            } else if (!st.optBoolean("bluetooth_on", false)) {
                btLine.setText("○ " + L.t("Bluetooth is off"));
                btLine.setTextColor(Look.ERR);
            } else {
                btLine.setText("○ " + L.t("No Bluetooth earbuds connected"));
                btLine.setTextColor(Look.WARN);
            }
            detailLine.setText(L.t("Output") + ": " + st.optString("active_output_type", "speaker")
                    + " · :" + AudioRelayService.AUDIO_PORT);
            if (!scanning && lastScan.length() == 0) {
                renderList(st.optJSONArray("bonded_devices"));
            }
        } catch (Exception ignored) { }
    }

    private void renderList(JSONArray items) {
        listBox.removeAllViews();
        if (items == null || items.length() == 0) {
            Look.add(listBox, Look.text(this, L.t("No paired earbuds yet. Tap Scan earbuds."), 13, false, Look.MUTED), 4);
            return;
        }
        for (int i = 0; i < items.length(); i++) {
            JSONObject o = items.optJSONObject(i);
            if (o == null) continue;
            String name = o.optString("name", "");
            String addr = o.optString("address", "");
            boolean con = o.optBoolean("connected", false);
            boolean bonded = o.optBoolean("bonded", false) || "bonded".equals(o.optString("bond_state"));
            String title = name.isEmpty() ? addr : name;
            String sub = addr + (con ? " · " + L.t("connected") : bonded ? " · " + L.t("paired") : "");
            Button b = Look.button(this, title + "\n" + sub, con ? Look.OK : Look.CYAN, con);
            b.setOnClickListener(v -> connectDevice(addr, name));
            Look.add(listBox, b, i == 0 ? 0 : 8);
        }
    }

    @Override protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode == REQ_CDM && resultCode == RESULT_OK && data != null) {
            BluetoothDevice dev = data.getParcelableExtra(CompanionDeviceManager.EXTRA_DEVICE);
            if (dev != null) {
                connectDevice(dev.getAddress(), null);
            }
        }
    }

    @Override protected void onResume() {
        super.onResume();
        h.removeCallbacks(tick);
        h.post(tick);
    }

    @Override protected void onPause() {
        h.removeCallbacks(tick);
        super.onPause();
    }

    @Override protected void onDestroy() {
        destroyed = true;
        h.removeCallbacks(tick);
        super.onDestroy();
    }
}
