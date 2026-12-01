package fr.openbridge.companion;

import android.app.Activity;
import android.content.SharedPreferences;
import android.graphics.Bitmap;
import android.graphics.Color;
import android.graphics.drawable.BitmapDrawable;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.view.KeyEvent;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.SeekBar;
import android.widget.TextView;
import java.util.function.Consumer;

/** Glasses page: what the glasses show right now (drawn from the frames sent to them), the link and battery, big
 *  Next / Open / Back / Home buttons, the phone's volume keys as a remote, brightness, controls in the notification,
 *  and reconnecting the glasses from the phone. */
public class GlassesActivity extends Activity {
    static final String PREFS = "glasses";
    private static final int REQ_POST_NOTIF = 21;
    private static final long LUMA_THROTTLE_MS = 250L;
    private static volatile Consumer<Bitmap> activeMirrorCb;
    private final Handler h = new Handler(Looper.getMainLooper());
    private final Consumer<Bitmap> mirrorCb = this::onMirrorFrame;
    private final Object lumaLock = new Object();
    private int pendingLuma = -1;
    private boolean lumaFlushNow;
    private boolean lumaClosed;
    private Thread lumaWorker;
    private final Object batteryLock = new Object();
    private boolean batteryInFlight;
    private boolean batteryRequested;
    private boolean batteryClosed;
    private Thread batteryWorker;
    private boolean started;
    private GlassesLink link;
    private SharedPreferences prefs;
    private ImageView screen;
    private TextView state, info, mirrorInfo;
    private Button volumeKeys, notifControls, reconnect;
    private volatile boolean connecting;
    /** On a watch (or a phone without the glasses link) the buttons drive the glasses through the paired PC. */
    private boolean viaPc;

    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        L.init(this);
        link = RelayServer.get(this, null).glasses();
        prefs = getSharedPreferences(PREFS, MODE_PRIVATE);
        viaPc = getPackageManager().hasSystemFeature(android.content.pm.PackageManager.FEATURE_WATCH);
        if (viaPc) { buildWatch(); return; }
        LinearLayout col = Look.page(this, L.t("Glasses"), L.t("What your glasses show, and how to drive them from the phone."));

        // ---- live screen ----
        LinearLayout sc = Look.card(this);
        sc.addView(Look.section(this, L.t("On the glasses now")));
        screen = new ImageView(this);
        screen.setAdjustViewBounds(true);
        screen.setScaleType(ImageView.ScaleType.FIT_CENTER);
        screen.setBackground(Look.round(this, Color.BLACK, Look.GLASS_LINE, 14));
        int p = Look.dp(this, 6);
        screen.setPadding(p, p, p, p);
        sc.addView(screen, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, Look.dp(this, 230)));
        mirrorInfo = Look.add(sc, Look.text(this, "", 12, false, Look.FAINT), 6);

        // ---- navigation ----
        LinearLayout nav = Look.card(this);
        nav.addView(Look.section(this, L.t("Navigate")));
        Button next = nav("next", L.t("Next"), true), open = nav("ok", L.t("Open"), true),
                back = nav("back", L.t("Back"), false), home = nav("home", L.t("Home"), false);
        nav.addView(Look.row(this, next, open));
        Look.add(nav, Look.row(this, back, home), 8);
        volumeKeys = Look.add(nav, Look.toggle(this, L.t("Volume keys: up = next, down = back"), prefs.getBoolean("volume_keys", true)), 10);
        volumeKeys.setOnClickListener(v -> { boolean on = !(Boolean) v.getTag(); prefs.edit().putBoolean("volume_keys", on).apply(); Look.setToggle(volumeKeys, L.t("Volume keys: up = next, down = back"), on); });
        notifControls = Look.add(nav, Look.toggle(this, L.t("Controls in the notification and lock screen"), GlassesRemoteService.running(this)), 8);
        notifControls.setOnClickListener(v -> {
            boolean on = !(Boolean) v.getTag();
            if (on) {
                if (android.os.Build.VERSION.SDK_INT >= 33
                        && checkSelfPermission("android.permission.POST_NOTIFICATIONS") != android.content.pm.PackageManager.PERMISSION_GRANTED) {
                    requestPermissions(new String[]{"android.permission.POST_NOTIFICATIONS"}, REQ_POST_NOTIF);
                    return;
                }
                GlassesRemoteService.start(this);
                prefs.edit().putBoolean("remote_service", true).apply();
                Look.setToggle(notifControls, L.t("Controls in the notification and lock screen"), true);
            } else {
                GlassesRemoteService.stop(this);
                prefs.edit().putBoolean("remote_service", false).apply();
                Look.setToggle(notifControls, L.t("Controls in the notification and lock screen"), false);
            }
        });
        Look.add(nav, Look.text(this, L.t("With the notification controls on, the volume keys drive the glasses even with the screen off."), 12, false, Look.FAINT), 6);

        // ---- link ----
        LinearLayout lk = Look.card(this);
        lk.addView(Look.section(this, L.t("Link")));
        state = Look.text(this, "", 18, true, Look.TEXT);
        lk.addView(state);
        info = Look.add(lk, Look.text(this, "", 13, false, Look.MUTED), 4);
        Look.add(lk, Look.text(this, L.t("Brightness"), 13, false, Look.MUTED), 12);
        SeekBar luma = new SeekBar(this);
        luma.setMax(15);
        luma.setProgress(prefs.getInt("luma", 12));
        luma.getProgressDrawable().mutate().setTint(Look.CYAN);
        luma.getThumb().mutate().setTint(Look.CYAN);
        luma.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
            @Override public void onProgressChanged(SeekBar s, int v, boolean user) { if (user) setLuma(v, false); }
            @Override public void onStartTrackingTouch(SeekBar s) { }
            @Override public void onStopTrackingTouch(SeekBar s) { setLuma(s.getProgress(), true); }
        });
        Look.add(lk, luma, 4);
        boolean autoInit = prefs.getBoolean("luma_auto", true);
        Button autoBtn = Look.toggle(this, L.t("Auto brightness (light sensor)"), autoInit);
        autoBtn.setOnClickListener(v -> {
            boolean on = !(Boolean) v.getTag();
            prefs.edit().putBoolean("luma_auto", on).apply();
            Look.setToggle(autoBtn, L.t("Auto brightness (light sensor)"), on);
            new Thread(() -> {
                try {
                    if (link != null) {
                        link.writeLocal(AL.autoBright(on));
                        if (!on) link.writeLocal(AL.luma(prefs.getInt("luma", 12)));
                    }
                } catch (Exception ignored) {}
            }, "ob-luma-auto").start();
        });
        Look.add(lk, autoBtn, 10);
        Look.add(lk, Look.text(this, L.t("Turn off in dark rooms for full manual slider control."), 12, false, Look.FAINT), 6);
        reconnect = Look.add(lk, Look.button(this, L.t("Reconnect the glasses"), Look.CYAN, false), 12);
        reconnect.setOnClickListener(v -> reconnect());
        Look.add(lk, Look.text(this, L.t("Close the ENGO app first: the glasses accept one connection at a time."), 12, false, Look.FAINT), 6);
        if (Look.wide(this)) {
            // Tablet: mirror + link left, remote pad right (tap nav while watching the mirror).
            LinearLayout row = new LinearLayout(this);
            row.setOrientation(LinearLayout.HORIZONTAL);
            LinearLayout left = new LinearLayout(this);
            left.setOrientation(LinearLayout.VERTICAL);
            left.addView(sc);
            Look.add(left, lk, 14);
            row.addView(left, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
            LinearLayout.LayoutParams rlp = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
            rlp.leftMargin = Look.dp(this, 14);
            row.addView(nav, rlp);
            col.addView(row);
        } else {
            Look.add(col, sc, 0);
            Look.add(col, nav, 14);
            Look.add(col, lk, 14);
        }

        activeMirrorCb = mirrorCb;
        GlassesLink.MIRROR.setListener(mirrorCb::accept);
        if (GlassesLink.MIRROR.last() != null) show(GlassesLink.MIRROR.last());
    }

    @Override protected void onStart() {
        super.onStart();
        if (viaPc) return;
        started = true;
        h.removeCallbacks(tick);
        h.post(tick);
    }

    @Override protected void onStop() {
        if (!viaPc) {
            started = false;
            h.removeCallbacks(tick);
        }
        super.onStop();
    }

    private Button nav(String ev, String label, boolean primary) {
        Button b = Look.button(this, label, Look.MAGENTA, primary);
        b.setMinHeight(Look.dp(this, 64));
        b.setTextSize(18);
        final String word = "ok".equals(ev) ? "open" : ev;
        b.setOnClickListener(v -> press(viaPc ? word : ev));
        return b;
    }

    /** Watch: four big buttons and the crown (turn = next / back); presses go to the PC, which drives the glasses. */
    private void buildWatch() {
        LinearLayout col = Look.page(this, L.t("Glasses"), L.t("Turn the crown: next / back"));
        Button next = nav("next", L.t("Next"), true), open = nav("ok", L.t("Open"), true),
                back = nav("back", L.t("Back"), false), home = nav("home", L.t("Home"), false);
        col.addView(Look.row(this, back, next));
        Look.add(col, Look.row(this, home, open), 8);
        info = Look.add(col, Look.text(this, "", 12, false, Look.MUTED), 8);
    }

    @Override public boolean onGenericMotionEvent(android.view.MotionEvent e) {
        if (e.getAction() == android.view.MotionEvent.ACTION_SCROLL && e.isFromSource(android.view.InputDevice.SOURCE_ROTARY_ENCODER)) {
            float d = -e.getAxisValue(android.view.MotionEvent.AXIS_SCROLL);
            long now = System.currentTimeMillis();
            if (Math.abs(d) > 0.5f && now - lastCrown > 350) { lastCrown = now; press(d > 0 ? "next" : "back"); }
            return true;
        }
        return super.onGenericMotionEvent(e);
    }
    private long lastCrown;

    private void press(String ev) {
        if (viaPc) {
            RelayServer r = RelayServer.get(this, null);
            if (!r.paired()) { info.setText(L.t("Pair with your PC first.")); return; }
            String s = r.submitCommand(ev);           // "next", "open", "back", "home": the PC's glasses hub presses it
            info.setText(L.t(s));
            return;
        }
        if (!"READY".equals(link.state())) { info.setText(L.t("The glasses are not connected.")); return; }
        link.button(ev);          // to the PC, or to the phone's own hub in standalone mode (GlassesLink tap)
    }

    private void setLuma(int v, boolean immediate) {
        prefs.edit().putInt("luma", v).apply();
        synchronized (lumaLock) {
            if (lumaClosed) return;
            pendingLuma = v;
            if (immediate) lumaFlushNow = true;
            if (lumaWorker == null) {
                lumaWorker = new Thread(this::lumaLoop, "glasses-luma");
                lumaWorker.setDaemon(true);
                lumaWorker.start();
            }
            lumaLock.notifyAll();
        }
    }

    private void lumaLoop() {
        long lastWrite = 0L;
        boolean written = false;
        while (true) {
            int val;
            synchronized (lumaLock) {
                while (true) {
                    if (lumaClosed && pendingLuma < 0) return;
                    if (pendingLuma >= 0) {
                        long waitMs = (!written || lumaFlushNow || lumaClosed) ? 0L
                                : LUMA_THROTTLE_MS - (SystemClock.uptimeMillis() - lastWrite);
                        if (waitMs <= 0L) {
                            val = pendingLuma;
                            pendingLuma = -1;
                            lumaFlushNow = false;
                            break;
                        }
                        try { lumaLock.wait(waitMs); } catch (InterruptedException e) { if (lumaClosed) return; }
                    } else {
                        try { lumaLock.wait(); } catch (InterruptedException e) { if (lumaClosed) return; }
                    }
                }
            }
            try { link.writeLocal(AL.luma(val)); } catch (Exception ignored) { }
            lastWrite = SystemClock.uptimeMillis();
            written = true;
        }
    }

    private void requestBattery() {
        synchronized (batteryLock) {
            if (batteryClosed || batteryInFlight || batteryRequested) return;
            batteryRequested = true;
            if (batteryWorker == null) {
                batteryWorker = new Thread(this::batteryLoop, "glasses-battery");
                batteryWorker.setDaemon(true);
                batteryWorker.start();
            }
            batteryLock.notifyAll();
        }
    }

    private void batteryLoop() {
        while (true) {
            synchronized (batteryLock) {
                while (!batteryRequested && !batteryClosed) {
                    try { batteryLock.wait(); } catch (InterruptedException e) { if (batteryClosed) return; }
                }
                if (batteryClosed) return;
                batteryRequested = false;
                batteryInFlight = true;
            }
            int bat = -1;
            try { bat = link.battery(); } catch (Exception ignored) { }
            final int b = bat;
            boolean closed;
            synchronized (batteryLock) {
                batteryInFlight = false;
                closed = batteryClosed;
            }
            if (!closed && !isDestroyed() && !isFinishing()) {
                h.post(() -> {
                    if (!isDestroyed() && !isFinishing() && !connecting) {
                        info.setText(b >= 0 ? L.t("Battery") + " " + b + " %" : L.t("Battery unknown"));
                    }
                });
            }
        }
    }

    @Override public void onRequestPermissionsResult(int req, String[] perms, int[] res) {
        super.onRequestPermissionsResult(req, perms, res);
        if (req != REQ_POST_NOTIF || notifControls == null) return;
        boolean granted = res != null && res.length > 0 && res[0] == android.content.pm.PackageManager.PERMISSION_GRANTED;
        if (granted) {
            GlassesRemoteService.start(this);
            prefs.edit().putBoolean("remote_service", true).apply();
            Look.setToggle(notifControls, L.t("Controls in the notification and lock screen"), true);
        } else {
            prefs.edit().putBoolean("remote_service", false).apply();
            Look.setToggle(notifControls, L.t("Controls in the notification and lock screen"), false);
        }
    }

    private void reconnect() {
        if (connecting) return;
        connecting = true;
        reconnect.setEnabled(false);
        info.setText(L.t("Connecting…"));
        new Thread(() -> {
            String msg;
            try { link.connect(link.lastAddress(), "ENGO", 8);
                try { link.writeLocal(AL.gestureOn()); } catch (Exception ignored) {}
                try { link.writeLocal(AL.clear()); } catch (Exception ignored) {}
                try { link.writeLocal(AL.autoBright(prefs.getBoolean("luma_auto", true))); } catch (Exception ignored) {}
                setLuma(prefs.getInt("luma", 12), true); msg = L.t("Connected."); }
            catch (Exception e) { msg = e.getMessage() == null ? L.t("Not connected.") : e.getMessage(); }
            final String m = msg;
            h.post(() -> { connecting = false; reconnect.setEnabled(true); info.setText(m); });
        }, "glasses-reconnect").start();
    }

    private void onMirrorFrame(Bitmap bm) {
        h.post(() -> {
            if (!isDestroyed() && activeMirrorCb == mirrorCb) show(bm);
        });
    }

    private void show(Bitmap bm) {
        if (bm == null) return;
        BitmapDrawable d = new BitmapDrawable(getResources(), bm);
        d.setFilterBitmap(false);
        screen.setImageDrawable(d);
        mirrorInfo.setText(L.t("Updated live from the frames sent to the glasses") + " · " + GlassesLink.MIRROR.frames);
    }

    private final Runnable tick = new Runnable() {
        @Override public void run() {
            if (!started || isFinishing() || isDestroyed()) return;
            String st = link.state();
            boolean ready = "READY".equals(st);
            String name = link.name().isEmpty() ? link.lastName() : link.name();
            state.setText((name.isEmpty() ? L.t("Glasses") : name) + " · " + L.t(ready ? "connected" : "not connected"));
            state.setTextColor(ready ? Look.OK : Look.MUTED);
            if (ready && !connecting) {
                requestBattery();
            }
            if (GlassesLink.MIRROR.last() == null) mirrorInfo.setText(L.t("Nothing shown yet: the picture appears as soon as something is sent to the glasses."));
            if (started && !isFinishing() && !isDestroyed()) h.postDelayed(this, 2000);
        }
    };

    @Override public boolean onKeyDown(int code, KeyEvent e) {
        if (prefs.getBoolean("volume_keys", true) && "READY".equals(link.state())) {
            if (code == KeyEvent.KEYCODE_VOLUME_UP) { press("next"); return true; }
            if (code == KeyEvent.KEYCODE_VOLUME_DOWN) { press("back"); return true; }
        }
        return super.onKeyDown(code, e);
    }

    @Override protected void onDestroy() {
        if (viaPc) { super.onDestroy(); return; }
        started = false;
        h.removeCallbacks(tick);
        synchronized (lumaLock) {
            lumaClosed = true;
            lumaLock.notifyAll();
        }
        synchronized (batteryLock) {
            batteryClosed = true;
            batteryLock.notifyAll();
        }
        if (activeMirrorCb == mirrorCb) {
            activeMirrorCb = null;
            GlassesLink.MIRROR.setListener(null);
        }
        super.onDestroy();
    }
}
