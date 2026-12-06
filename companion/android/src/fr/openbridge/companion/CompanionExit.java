package fr.openbridge.companion;

import android.app.Activity;
import android.app.ActivityManager;
import android.app.AlertDialog;
import android.app.NotificationManager;
import android.content.Context;
import android.content.Intent;
import android.content.res.Configuration;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.ColorDrawable;
import android.os.Handler;
import android.os.Looper;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.Window;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import java.util.List;
import java.util.Locale;
import java.util.concurrent.atomic.AtomicBoolean;

/** Coordinates clean full shutdown and re-launch reset for OpenBridge Companion. */
public final class CompanionExit {
    private static final AtomicBoolean QUITTING = new AtomicBoolean(false);

    private CompanionExit() { }

    /** Resets quit state on user launch and re-requests notification listener binding if enabled. */
    public static void onUserLaunch(Context ctx) {
        if (ctx == null) return;
        QUITTING.set(false);
        Context app = ctx.getApplicationContext();
        if (app == null) app = ctx;
        BgPrefs.setSync(app, BgPrefs.KEY_USER_QUIT, false);
        NotifListener.requestRebindIfEnabled(app);
    }

    /** Shows a themed confirmation dialog (Phone, Tablet, TV D-pad, Wear OS 240dp) before full quit. */
    public static void confirmAndQuit(Activity activity) {
        if (activity == null || activity.isFinishing() || activity.isDestroyed()) return;
        Look.apply(activity);
        L.init(activity);

        Configuration cfg = activity.getResources().getConfiguration();
        int uiModeType = cfg.uiMode & Configuration.UI_MODE_TYPE_MASK;
        boolean isWatch = uiModeType == Configuration.UI_MODE_TYPE_WATCH || cfg.screenWidthDp <= 260;
        boolean isRound = cfg.isScreenRound();
        boolean compact = isWatch || cfg.screenWidthDp < 280;

        ScrollView scroll = new ScrollView(activity);
        scroll.setFillViewport(true);
        scroll.setOverScrollMode(View.OVER_SCROLL_IF_CONTENT_SCROLLS);

        LinearLayout card = Look.card(activity);
        if (compact) {
            int side = Look.dp(activity, isRound ? 14 : 12);
            int vert = Look.dp(activity, isRound ? 18 : 12);
            card.setPadding(side, vert, side, vert);
        }

        String rawTitle = L.t("Quit completely");
        TextView titleView;
        if (Look.HUD) {
            titleView = Look.text(activity, rawTitle.toUpperCase(Locale.ROOT), compact ? 13 : 16, false, Look.TEXT);
            titleView.setTypeface(Typeface.MONOSPACE, Typeface.BOLD);
            titleView.setLetterSpacing(0.06f);
        } else {
            titleView = Look.text(activity, rawTitle, compact ? 15 : 19, true, Look.TEXT);
        }
        if (compact) titleView.setGravity(Gravity.CENTER_HORIZONTAL);
        card.addView(titleView, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        TextView bodyView = Look.text(
                activity,
                L.t("Stop all background services (relay, sensors, audio, wake word) and close OpenBridge?"),
                compact ? 12 : 14,
                false,
                Look.MUTED);
        if (compact) bodyView.setGravity(Gravity.CENTER_HORIZONTAL);
        Look.add(card, bodyView, compact ? 6 : 10);

        Button cancelBtn = Look.button(activity, L.t("Cancel"), 0, false);
        Button quitBtn = Look.button(activity, L.t("Quit"), Look.ERR, true);

        int cancelId = View.generateViewId();
        int quitId = View.generateViewId();
        cancelBtn.setId(cancelId);
        quitBtn.setId(quitId);
        cancelBtn.setFocusable(true);
        quitBtn.setFocusable(true);
        cancelBtn.setFocusableInTouchMode(false);
        quitBtn.setFocusableInTouchMode(false);

        if (compact) {
            int minH = Look.dp(activity, 38);
            int padH = Look.dp(activity, 10);
            int padV = Look.dp(activity, 8);
            for (Button btn : new Button[]{cancelBtn, quitBtn}) {
                btn.setTextSize(TypedValue.COMPLEX_UNIT_SP, Look.HUD ? 12 : 13);
                btn.setMinHeight(minH);
                btn.setMinimumHeight(minH);
                btn.setPadding(padH, padV, padH, padV);
            }
            cancelBtn.setNextFocusDownId(quitId);
            quitBtn.setNextFocusUpId(cancelId);
            Look.add(card, cancelBtn, 10);
            Look.add(card, quitBtn, 8);
        } else {
            cancelBtn.setNextFocusRightId(quitId);
            quitBtn.setNextFocusLeftId(cancelId);
            Look.add(card, Look.row(activity, cancelBtn, quitBtn), 16);
        }

        scroll.addView(card, new ViewGroup.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        AlertDialog dialog = Look.dialog(activity)
                .setView(scroll)
                .setCancelable(true)
                .create();
        dialog.setCanceledOnTouchOutside(true);

        cancelBtn.setOnClickListener(v -> dialog.dismiss());
        quitBtn.setOnClickListener(v -> {
            dialog.dismiss();
            quitAll(activity);
        });
        dialog.setOnShowListener(d -> cancelBtn.requestFocus());

        dialog.show();

        Window w = dialog.getWindow();
        if (w != null) {
            w.setBackgroundDrawable(new ColorDrawable(Color.TRANSPARENT));
            int screenW = activity.getResources().getDisplayMetrics().widthPixels;
            int margin = Look.dp(activity, compact ? 12 : 24);
            int maxW = Look.dp(activity, compact ? 240 : 420);
            int targetW = Math.max(Look.dp(activity, 180), Math.min(screenW - margin * 2, maxW));
            w.setLayout(targetW, ViewGroup.LayoutParams.WRAP_CONTENT);
        }
    }

    /** Persists user-quit flag, stops all subsystems and services, clears notifications/tasks, and exits cleanly. */
    public static void quitAll(Context ctx) {
        if (ctx == null) return;
        if (!QUITTING.compareAndSet(false, true)) return;

        Context app = ctx.getApplicationContext();
        if (app == null) app = ctx;

        BgPrefs.setSync(app, BgPrefs.KEY_USER_QUIT, true);

        try { NotifListener.requestUnbindForQuit(); } catch (Throwable ignored) { }
        try { StandaloneHub.stopIfCreated(); } catch (Throwable ignored) { }
        try { Profiles.stopAuto(); } catch (Throwable ignored) { }
        try { PhoneSensors.stopIfCreated(); } catch (Throwable ignored) { }
        try { RelayServer.stopIfCreated(); } catch (Throwable ignored) { }

        stopServiceQuietly(app, RelayService.class);
        stopServiceQuietly(app, AudioRelayService.class);
        stopServiceQuietly(app, GlassesRemoteService.class);
        stopServiceQuietly(app, SensorService.class);
        stopServiceQuietly(app, WakeService.class);

        NotificationManager nm = (NotificationManager) app.getSystemService(Context.NOTIFICATION_SERVICE);
        if (nm != null) {
            try {
                nm.cancelAll();
            } catch (Throwable ignored) { }
        }

        try {
            ActivityManager am = (ActivityManager) app.getSystemService(Context.ACTIVITY_SERVICE);
            if (am != null) {
                List<ActivityManager.AppTask> tasks = am.getAppTasks();
                if (tasks != null) {
                    for (ActivityManager.AppTask task : tasks) {
                        if (task != null) {
                            try {
                                task.finishAndRemoveTask();
                            } catch (Throwable ignored) { }
                        }
                    }
                }
            }
        } catch (Throwable ignored) { }

        if (ctx instanceof Activity) {
            try {
                ((Activity) ctx).finishAndRemoveTask();
            } catch (Throwable ignored) { }
        }

        new Handler(Looper.getMainLooper()).postDelayed(() -> {
            if (QUITTING.get()) {
                android.os.Process.killProcess(android.os.Process.myPid());
                System.exit(0);
            }
        }, 400L);
    }

    private static void stopServiceQuietly(Context app, Class<?> svcClass) {
        try {
            app.stopService(new Intent(app, svcClass));
        } catch (Throwable ignored) { }
    }
}
