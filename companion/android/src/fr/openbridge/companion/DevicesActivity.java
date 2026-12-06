package fr.openbridge.companion;

import android.app.Activity;
import android.bluetooth.BluetoothAdapter;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.pm.PackageManager;
import android.graphics.Typeface;
import android.graphics.drawable.Drawable;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.StateListDrawable;
import android.os.BatteryManager;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.text.TextUtils;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/** Devices page: this tablet (network, relay, battery), one-tap actions, then one card per device with what it
 *  is doing now. The PC sends the cards (op set_cards: TV volume and app, vacuum state and battery, unread
 *  messages...); the glasses and the phone's sensors are added here. PC cards stay display only: actions stay in
 *  Quick controls and the glasses, behind the PC's checks. */
public class DevicesActivity extends Activity {
    // Only Main and Devices sit below Settings in the back stack, so only they watch Themes.epoch().
    private int lookRev;
    private final Handler h = new Handler(Looper.getMainLooper());
    private LinearLayout box, selfBox;
    private TextView age, wifiLine, relayLine, battLine, linkLine, mdnsLine;
    private Button selfBtn;
    private volatile boolean selfTesting;
    private String shown = "";
    private boolean started;
    private boolean destroyed;

    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        lookRev = Themes.epoch();
        L.init(this);
        LinearLayout col = Look.page(this, L.t("Devices"), L.t("What each device is doing, sent by your PC."));

        // ---- this tablet ----
        LinearLayout tc = Look.card(this);
        tc.addView(Look.section(this, L.t("This tablet")));
        wifiLine = metricRow(tc, L.t("Wi-Fi"), false);
        relayLine = metricRow(tc, L.t("Relay"), true);
        relayLine.setText("○ :" + RelayServer.PORT + "  ·  " + L.t("checking…"));
        relayLine.setTextColor(Look.MUTED);
        battLine = metricRow(tc, L.t("Battery"), true);
        linkLine = metricRow(tc, L.t("Link"), true);
        mdnsLine = metricRow(tc, L.t("mDNS"), true);
        Look.add(col, tc, 0);

        // ---- quick actions ----
        LinearLayout qc = Look.card(this);
        qc.addView(Look.section(this, L.t("Quick actions")));
        Button g = Look.button(this, L.t("Glasses"), Look.CYAN, false);
        g.setOnClickListener(v -> startActivity(new Intent(this, GlassesActivity.class)));
        Button au = Look.button(this, L.t("PC Audio"), Look.OK, false);
        au.setOnClickListener(v -> startActivity(new Intent(this, AudioActivity.class)));
        Button s = Look.button(this, L.t("Sensors"), Look.OK, false);
        s.setOnClickListener(v -> startActivity(new Intent(this, SensorsActivity.class)));
        Button st = Look.button(this, L.t("Settings"), Look.VIOLET, false);
        st.setOnClickListener(v -> startActivity(new Intent(this, SettingsActivity.class)));
        Look.add(qc, Look.row(this, g, au), Look.HUD ? 8 : 0);
        Look.add(qc, Look.row(this, s, st), 8);
        Look.add(col, qc, 16);

        // ---- connection self-test ----
        LinearLayout stc = Look.card(this);
        stc.addView(Look.section(this, L.t("Connection test")));
        selfBtn = Look.button(this, L.t("Run connection test"), Look.CYAN, false);
        selfBtn.setOnClickListener(v -> runSelfTest());
        stc.addView(selfBtn);
        selfBox = new LinearLayout(this);
        selfBox.setOrientation(LinearLayout.VERTICAL);
        Look.add(stc, selfBox, 8);
        Look.add(col, stc, 16);

        // ---- per-device cards ----
        Look.add(col, Look.section(this, L.t("Your devices")), 20);
        box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        Look.add(col, box, Look.HUD ? 8 : 0);
        age = Look.add(col, Look.text(this, "", 12, false, Look.FAINT), 12);
        if (Look.HUD) {
            age.setTypeface(Typeface.MONOSPACE, Typeface.NORMAL);
            age.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11);
            age.setLetterSpacing(0.06f);
        }
    }

    private boolean isWide() {
        return getResources().getConfiguration().smallestScreenWidthDp >= 600;
    }

    private TextView metricRow(LinearLayout parent, String label, boolean topDivider) {
        if (topDivider) {
            View div = new View(this);
            div.setBackgroundColor(Look.HUD ? Look.GLASS_LINE : Look.mix(Look.GLASS_LINE, Look.GLASS, 0.35f));
            LinearLayout.LayoutParams dlp = new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, Look.HUD ? 1 : Math.max(1, Look.dp(this, 1)));
            dlp.topMargin = Look.dp(this, 8);
            dlp.bottomMargin = Look.dp(this, 8);
            parent.addView(div, dlp);
        }
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);

        TextView key;
        TextView val;
        if (Look.HUD) {
            key = Look.text(this, label != null ? label.toUpperCase(Locale.ROOT) : "", 11, false, Look.MUTED);
            key.setTypeface(Typeface.MONOSPACE, Typeface.BOLD);
            key.setLetterSpacing(0.10f);
            val = Look.text(this, "", 13, false, Look.TEXT);
            val.setTypeface(Typeface.MONOSPACE, Typeface.BOLD);
            val.setLetterSpacing(0.03f);
        } else {
            key = Look.text(this, label, 13, false, Look.MUTED);
            val = Look.text(this, "", 14, true, Look.TEXT);
        }
        row.addView(key, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        val.setGravity(Gravity.END);
        val.setMaxLines(1);
        val.setEllipsize(TextUtils.TruncateAt.END);
        LinearLayout.LayoutParams vlp = new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        vlp.leftMargin = Look.dp(this, 12);
        row.addView(val, vlp);

        LinearLayout.LayoutParams rlp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        if (Look.HUD && !topDivider) rlp.topMargin = Look.dp(this, 8);
        parent.addView(row, rlp);
        return val;
    }

    private static int tone(String t) {
        switch (t) {
            case "ok": return Look.OK;
            case "warn": return Look.WARN;
            case "alert": return Look.ERR;
            case "muted": return Look.MUTED;
            default: return Look.CYAN;
        }
    }

    private LinearLayout deviceCard(String title, String state, String detail, int colour, Class<?> open) {
        LinearLayout c = Look.card(this);
        boolean tinted = colour != Look.MUTED && colour != Look.FAINT;

        if (Look.HUD) {
            int bracketCol = tinted ? colour : Look.mix(Look.GLASS_LINE, Look.CYAN, 0.55f);
            int idleLine = tinted ? Look.mix(Look.GLASS_LINE, colour, 0.42f) : Look.GLASS_LINE;
            if (open != null) {
                int pressFill = Look.mix(Look.GLASS, bracketCol, 0.14f);
                int focusFill = Look.mix(Look.GLASS, bracketCol, 0.10f);
                int focusBracket = Look.mix(bracketCol, Look.TEXT, 0.35f);
                Drawable idle = HudFrame.card(this, Look.GLASS, idleLine, bracketCol, true);
                Drawable pressed = HudFrame.card(this, pressFill, bracketCol, Look.TEXT, true);
                Drawable focused = HudFrame.button(this, focusFill, bracketCol, focusBracket, true);
                StateListDrawable st = new StateListDrawable();
                st.addState(new int[]{android.R.attr.state_pressed}, pressed);
                st.addState(new int[]{android.R.attr.state_focused}, focused);
                st.addState(new int[]{}, idle);
                c.setBackground(st);
                c.setClickable(true);
                c.setFocusable(true);
                c.setOnClickListener(v -> startActivity(new Intent(this, open)));
            } else {
                c.setBackground(HudFrame.card(this, Look.GLASS, idleLine, bracketCol, true));
            }
        } else {
            int cardRadius = Look.BTN_RADIUS <= 4 ? 8 : 16;
            int idleLine = tinted ? Look.mix(Look.GLASS_LINE, colour, Look.LIGHT ? 0.30f : 0.36f) : Look.GLASS_LINE;
            if (open != null) {
                int pressFill = Look.mix(Look.GLASS, colour, Look.LIGHT ? 0.08f : 0.12f);
                int pressLine = Look.mix(Look.GLASS_LINE, colour, 0.65f);
                int ringSource = tinted ? colour : Look.CYAN;
                int ring = Look.LIGHT ? ringSource : Look.mix(ringSource, Look.TEXT, 0.20f);
                GradientDrawable idle = Look.round(this, Look.GLASS, idleLine, cardRadius);
                GradientDrawable pressed = Look.round(this, pressFill, pressLine, cardRadius);
                GradientDrawable focused = Look.stroke(this, Look.mix(Look.GLASS, ring, 0.10f), ring, cardRadius, 1.5f);
                StateListDrawable st = new StateListDrawable();
                st.addState(new int[]{android.R.attr.state_pressed}, pressed);
                st.addState(new int[]{android.R.attr.state_focused}, focused);
                st.addState(new int[]{}, idle);
                c.setBackground(st);
                c.setClickable(true);
                c.setFocusable(true);
                c.setOnClickListener(v -> startActivity(new Intent(this, open)));
            } else {
                c.setBackground(Look.round(this, Look.GLASS, idleLine, cardRadius));
            }
        }
        if (open != null) c.setContentDescription(title + ", " + state);

        LinearLayout head = new LinearLayout(this);
        head.setOrientation(LinearLayout.HORIZONTAL);
        head.setGravity(Gravity.CENTER_VERTICAL);
        TextView t;
        if (Look.HUD) {
            t = Look.text(this, title != null ? title.toUpperCase(Locale.ROOT) : "", 14, false, Look.TEXT);
            t.setTypeface(Typeface.MONOSPACE, Typeface.BOLD);
            t.setLetterSpacing(0.06f);
        } else {
            t = Look.text(this, title, 16, true, Look.TEXT);
        }
        head.addView(t, new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        if (open != null) {
            TextView chev = Look.text(this, "›", 18, false, Look.HUD ? Look.CYAN : Look.FAINT);
            if (Look.HUD) chev.setTypeface(Typeface.MONOSPACE, Typeface.BOLD);
            LinearLayout.LayoutParams clp = new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            clp.leftMargin = Look.dp(this, 8);
            head.addView(chev, clp);
        }
        c.addView(head, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        TextView stView = Look.text(this, (Look.HUD ? "■ " : "● ") + state, Look.HUD ? 12 : 13, !Look.HUD, colour);
        if (Look.HUD) {
            stView.setTypeface(Typeface.MONOSPACE, Typeface.BOLD);
            stView.setLetterSpacing(0.04f);
        }
        Look.add(c, stView, 6);
        if (detail != null && !detail.isEmpty()) {
            TextView dtView = Look.text(this, detail, Look.HUD ? 12 : 13, false, Look.MUTED);
            if (Look.HUD) {
                dtView.setTypeface(Typeface.MONOSPACE, Typeface.NORMAL);
                dtView.setLetterSpacing(0.02f);
            }
            Look.add(c, dtView, 4);
        }
        return c;
    }

    private void renderDeviceCards(List<View> items, boolean wide) {
        box.removeAllViews();
        if (wide) {
            int gap = Look.dp(this, 12);
            for (int i = 0; i < items.size(); i += 2) {
                LinearLayout row = new LinearLayout(this);
                row.setOrientation(LinearLayout.HORIZONTAL);
                row.setBaselineAligned(false);
                row.addView(items.get(i), new LinearLayout.LayoutParams(
                        0, ViewGroup.LayoutParams.MATCH_PARENT, 1f));
                LinearLayout.LayoutParams rlp = new LinearLayout.LayoutParams(
                        0, ViewGroup.LayoutParams.MATCH_PARENT, 1f);
                rlp.leftMargin = gap;
                if (i + 1 < items.size()) {
                    row.addView(items.get(i + 1), rlp);
                } else {
                    row.addView(new View(this), rlp);
                }
                Look.add(box, row, i == 0 ? 0 : 12);
            }
        } else {
            for (int i = 0; i < items.size(); i++) {
                Look.add(box, items.get(i), i == 0 ? 0 : 10);
            }
        }
    }

    private final Runnable tick = new Runnable() {
        @Override public void run() {
            if (!started || destroyed) return;
            wifiLine.setText(wifiName());
            battLine.setText(battery());
            RelayServer r = RelayServer.get(DevicesActivity.this, null);
            boolean ok = r.isRunning();
            relayLine.setText((ok ? "● " : "○ ") + ":" + RelayServer.PORT + "  ·  "
                    + (ok ? L.t("listening") : L.t("not running")));
            relayLine.setTextColor(ok ? Look.OK : Look.MUTED);
            try {
                JSONObject tr = Transports.status(DevicesActivity.this, r.isNsdOn(), ok);
                JSONObject wifi = tr.optJSONObject("wifi");
                JSONObject usb = tr.optJSONObject("usb_adb");
                String ip = wifi != null ? wifi.optString("ip", "") : "";
                boolean wifiOn = wifi != null && wifi.optBoolean("connected", false);
                boolean usbReady = usb != null && usb.optBoolean("enabled", false) && usb.optBoolean("connected", false);
                linkLine.setText(!ip.isEmpty() ? (ip + ":" + Transports.RELAY_PORT)
                        : usbReady ? "USB-ADB"
                        : wifiOn ? L.t("LAN only")
                        : L.t("Offline"));
                mdnsLine.setText(tr.optBoolean("mdns", false) ? L.t("announced") : L.t("Off"));
            } catch (Exception ignored) { }
            JSONArray cards = r.cards();
            GlassesLink g = r.glasses();
            boolean wide = isWide();
            long at0 = r.cardsAt();
            long ageSec0 = at0 == 0 ? -1 : (System.currentTimeMillis() - at0) / 1000;
            boolean stale = ageSec0 > 60;   // PC cards only: glasses/sensors rows are live local state
            String key = cards.toString() + "|" + g.name() + "|" + g.state() + "|" + SensorService.running() + "|" + wide + "|" + stale;
            if (!key.equals(shown)) {
                shown = key;
                List<View> items = new ArrayList<>();
                boolean ready = "READY".equals(g.state());
                items.add(deviceCard(
                        g.name().isEmpty() ? L.t("Glasses") : g.name(),
                        L.t(ready ? "connected" : "not connected"),
                        "",
                        ready ? Look.OK : Look.MUTED,
                        GlassesActivity.class));
                for (int i = 0; i < cards.length(); i++) {
                    JSONObject c = cards.optJSONObject(i);
                    if (c == null || c.optString("id").equals("glasses")) continue;
                    items.add(deviceCard(
                            c.optString("title"),
                            c.optString("state") + (stale ? "  ·  " + L.t("Stale") : ""),
                            c.optString("detail"),
                            stale ? Look.FAINT : tone(c.optString("tone")),
                            null));
                }
                items.add(deviceCard(
                        L.t("Phone sensors"),
                        SensorService.running() ? L.t("on") : L.t("off"),
                        "",
                        SensorService.running() ? Look.OK : Look.MUTED,
                        SensorsActivity.class));
                JSONObject audioSt = AudioRelayService.statusSnapshot();
                boolean audioOn = audioSt.optBoolean("running", false);
                String audioDetail = audioSt.optBoolean("bt_connected", false) ? audioSt.optString("bt_device", "") : "";
                items.add(deviceCard(
                        L.t("PC Audio"),
                        audioOn ? L.t("Streaming PC audio") : L.t("Waiting for PC stream"),
                        audioDetail,
                        audioOn ? Look.OK : Look.MUTED,
                        AudioActivity.class));
                renderDeviceCards(items, wide);
                if (cards.length() == 0) {
                    Look.add(box, Look.text(DevicesActivity.this,
                            L.t("The PC sends the other devices while OpenBridge runs on it (glasses hub)."),
                            13, false, Look.MUTED), 12);
                }
            }
            long at = r.cardsAt();
            long ageSec = at == 0 ? -1 : Math.max(0, (System.currentTimeMillis() - at) / 1000);
            if (at == 0) age.setText("");
            else if (ageSec > 120) age.setText(L.t("Stale - PC offline?"));
            else age.setText(L.t("Updated") + " " + ageSec + " s" + (ageSec > 60 ? "  ·  " + L.t("Stale") : ""));
            h.postDelayed(this, 2000);
        }
    };

    private String wifiName() {
        String ssid = Profiles.ssid(this);
        return ssid.isEmpty() ? L.t("Unknown") : ssid;
    }

    private String battery() {
        Intent bat = registerReceiver(null, new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
        if (bat == null) return L.t("Unknown");
        int level = bat.getIntExtra(BatteryManager.EXTRA_LEVEL, -1);
        int scale = bat.getIntExtra(BatteryManager.EXTRA_SCALE, 0);
        if (level < 0 || scale <= 0) return L.t("Unknown");
        int pct = level * 100 / scale;
        int st = bat.getIntExtra(BatteryManager.EXTRA_STATUS, -1);
        boolean charging = st == BatteryManager.BATTERY_STATUS_CHARGING || st == BatteryManager.BATTERY_STATUS_FULL;
        return pct + " %" + (charging ? "  ·  " + L.t("charging") : "");
    }

    /** 5-point connection self-test, off the UI thread: Wi-Fi, relay, pairing, Bluetooth, glasses. */
    private void runSelfTest() {
        if (selfTesting) return;
        selfTesting = true;
        selfBtn.setEnabled(false);
        selfBtn.setText(L.t("Testing…"));
        new Thread(() -> {
            String ssid = Profiles.ssid(DevicesActivity.this);
            RelayServer r = RelayServer.get(DevicesActivity.this, null);
            boolean wifiOk = !ssid.isEmpty();
            boolean relayOk = r.isRunning();
            boolean pairedOk = r.paired();
            boolean bleOk = getPackageManager().hasSystemFeature(PackageManager.FEATURE_BLUETOOTH_LE);
            String btDetail;
            try {
                BluetoothAdapter a = BluetoothAdapter.getDefaultAdapter();
                btDetail = a == null ? L.t("Unknown") : L.t(a.isEnabled() ? "On" : "Off");
                if (a != null && !a.isEnabled()) bleOk = false;
            } catch (Exception e) { btDetail = L.t("Unknown"); }   // API 31+ without BLUETOOTH_CONNECT
            boolean glassesOk = "READY".equals(r.glasses().state());
            final String[][] rows = {
                {L.t("Wi-Fi"), wifiOk ? "1" : "0", wifiOk ? ssid : L.t("Unknown")},
                {L.t("Relay"), relayOk ? "1" : "0", ":" + RelayServer.PORT},
                {L.t("Paired"), pairedOk ? "1" : "0", ""},
                {L.t("Bluetooth"), bleOk ? "1" : "0", btDetail},
                {L.t("Glasses"), glassesOk ? "1" : "0", L.t(glassesOk ? "connected" : "not connected")},
            };
            h.post(() -> {
                selfTesting = false;
                if (destroyed) return;
                selfBtn.setEnabled(true);
                selfBtn.setText(L.t("Run connection test"));
                selfBox.removeAllViews();
                for (int i = 0; i < rows.length; i++) {
                    boolean pass = "1".equals(rows[i][1]);
                    String s = (Look.HUD ? "■ " : "● ") + rows[i][0]
                            + (rows[i][2].isEmpty() ? "" : "  ·  " + rows[i][2]);
                    TextView t = Look.text(this, s, 13, false, pass ? Look.OK : Look.ERR);
                    if (Look.HUD) t.setTypeface(Typeface.MONOSPACE, Typeface.NORMAL);
                    t.setContentDescription(rows[i][0] + ": " + (pass ? "pass" : "fail"));
                    Look.add(selfBox, t, i == 0 ? 0 : 4);
                }
            });
        }, "self-test").start();
    }

    @Override protected void onStart() {
        super.onStart();
        started = true;
        h.removeCallbacks(tick);
        h.post(tick);
    }

    @Override protected void onResume() {
        super.onResume();
        if (lookRev != Themes.epoch()) recreate();   // theme/shape changed in Settings
        StationMode.apply(this);
    }

    @Override protected void onPause() {
        StationMode.clear(this);
        super.onPause();
    }

    @Override protected void onStop() {
        started = false;
        h.removeCallbacks(tick);
        super.onStop();
    }

    @Override protected void onDestroy() {
        started = false;
        destroyed = true;
        h.removeCallbacks(tick);
        super.onDestroy();
    }
}
