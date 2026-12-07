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
import android.os.MessageQueue;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.Window;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import java.lang.ref.WeakReference;
import java.util.List;
import java.util.Locale;
import java.util.concurrent.atomic.AtomicBoolean;

/** Coordinates clean full shutdown and re-launch reset for OpenBridge Companion. */
public final class CompanionExit {
    private static final AtomicBoolean QUITTING = new AtomicBoolean(false);
    private static final Object KILL_LOCK = new Object();
    private static final Handler MAIN = new Handler(Looper.getMainLooper());
    private static final long KILL_DELAY_MS = 850L;
    private static final long KILL_IDLE_FALLBACK_MS = 350L;

    private static Runnable pendingKill;
    private static MessageQueue.IdleHandler pendingIdle;
    private static volatile WeakReference<AlertDialog> activeDialog = new WeakReference<>(null);

    private CompanionExit() { }

    /** Resets quit state on user launch and re-requests notification listener binding if enabled. */
    public static void onUserLaunch(Context ctx) {
        if (ctx == null) return;
        QUITTING.set(false);
        cancelPendingKill();
        Context app = ctx.getApplicationContext();
        if (app == null) app = ctx;
        try {
            BgPrefs.setSync(app, BgPrefs.KEY_USER_QUIT, false);
        } catch (Throwable ignored) { }
        try {
            NotifListener.requestRebindIfEnabled(app, true);
        } catch (Throwable ignored) { }
    }

    /** Shows a themed confirmation dialog (Phone, Tablet, TV D-pad, Wear OS 240dp) before full quit. */
    public static void confirmAndQuit(Activity activity) {
        if (activity == null || activity.isFinishing() || activity.isDestroyed() || QUITTING.get()) return;
        AlertDialog prev = activeDialog.get();
        if (prev != null) {
            Window pw = prev.getWindow();
            View decor = pw != null ? pw.getDecorView() : null;
            if (prev.isShowing() && decor != null && decor.isAttachedToWindow()) return;
            activeDialog = new WeakReference<>(null);
        }
        Look.apply(activity);
        L.init(activity);

        Configuration cfg = activity.getResources().getConfiguration();
        int uiModeType = cfg.uiMode & Configuration.UI_MODE_TYPE_MASK;
        boolean isWatch = uiModeType == Configuration.UI_MODE_TYPE_WATCH || cfg.screenWidthDp <= 260;
        boolean isRound = cfg.isScreenRound();
        boolean compact = isWatch || cfg.screenWidthDp < 280;
        int screenW = activity.getResources().getDisplayMetrics().widthPixels;

        ScrollView scroll = new ScrollView(activity);
        scroll.setFillViewport(!isRound);
        scroll.setOverScrollMode(View.OVER_SCROLL_IF_CONTENT_SCROLLS);
        if (isRound) {
            int vPad = Math.round(screenW * 0.16f);
            int hPad = Math.round(screenW * 0.15f);
            scroll.setClipToPadding(false);
            scroll.setPadding(hPad, vPad, hPad, vPad);
        }

        LinearLayout card = Look.card(activity);
        if (compact) {
            int side = Look.dp(activity, 12);
            int vert = Look.dp(activity, 12);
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
            try {
                if (dialog.isShowing()) dialog.dismiss();
            } catch (Throwable ignored) { }
            if (activeDialog.get() == dialog) {
                activeDialog = new WeakReference<>(null);
            }
            quitAll(activity);
        });
        dialog.setOnShowListener(d -> cancelBtn.requestFocus());
        dialog.setOnDismissListener(d -> {
            if (activeDialog.get() == dialog) {
                activeDialog = new WeakReference<>(null);
            }
        });

        dialog.show();
        activeDialog = new WeakReference<>(dialog);

        Window w = dialog.getWindow();
        if (w != null) {
            w.setBackgroundDrawable(new ColorDrawable(Color.TRANSPARENT));
            if (isRound) {
                w.setLayout(WindowManager.LayoutParams.MATCH_PARENT,
                        WindowManager.LayoutParams.MATCH_PARENT);
            } else {
                int margin = Look.dp(activity, compact ? 12 : 24);
                int maxW = Look.dp(activity, compact ? 240 : 420);
                int targetW = Math.max(Look.dp(activity, 180), Math.min(screenW - margin * 2, maxW));
                targetW = Math.min(Math.max(1, screenW - Look.dp(activity, 8)), targetW);
                w.setLayout(targetW, ViewGroup.LayoutParams.WRAP_CONTENT);
            }
        }
    }

    /** Persists user-quit flag, stops all subsystems and services, clears notifications/tasks, and exits cleanly. */
    public static void quitAll(Context ctx) {
        if (ctx == null) return;
        Context resolvedApp = ctx.getApplicationContext();
        final Context appCtx = resolvedApp != null ? resolvedApp : ctx;
        if (Looper.myLooper() != Looper.getMainLooper()) {
            MAIN.post(() -> quitAll(appCtx));
            return;
        }
        if (!QUITTING.compareAndSet(false, true)) return;

        AlertDialog dlg = activeDialog.get();
        if (dlg != null) {
            activeDialog = new WeakReference<>(null);
            try {
                if (dlg.isShowing()) dlg.dismiss();
            } catch (Throwable ignored) { }
        }

        Context app = appCtx;

        try {
            BgPrefs.setSync(app, BgPrefs.KEY_USER_QUIT, true);
        } catch (Throwable ignored) { }

        try { DashboardWidget.refreshAll(app); } catch (Throwable ignored) {}
        try { GlassesWidget.refreshAll(app); } catch (Throwable ignored) {}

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

        cancelPendingKill();

        final Runnable[] stage1Ref = new Runnable[1];
        final Runnable[] killTaskRef = new Runnable[1];
        final Runnable killTask = () -> {
            boolean shouldKill;
            synchronized (KILL_LOCK) {
                shouldKill = QUITTING.get() && pendingKill == killTaskRef[0];
                if (shouldKill) {
                    MAIN.removeCallbacks(killTaskRef[0]);
                    pendingKill = null;
                    if (pendingIdle != null) {
                        try {
                            Looper.getMainLooper().getQueue().removeIdleHandler(pendingIdle);
                        } catch (Throwable ignored) { }
                        pendingIdle = null;
                    }
                }
            }
            if (shouldKill) {
                android.os.Process.killProcess(android.os.Process.myPid());
            }
        };
        killTaskRef[0] = killTask;

        final Runnable stage1 = () -> {
            final MessageQueue.IdleHandler idle = () -> {
                killTask.run();
                return false;
            };
            synchronized (KILL_LOCK) {
                if (!QUITTING.get() || pendingKill != stage1Ref[0]) return;
                pendingKill = killTask;
                pendingIdle = idle;
                MAIN.postDelayed(killTask, KILL_IDLE_FALLBACK_MS);
                try {
                    Looper.getMainLooper().getQueue().addIdleHandler(idle);
                } catch (Throwable ignored) { }
            }
        };
        stage1Ref[0] = stage1;

        synchronized (KILL_LOCK) {
            if (!QUITTING.get()) return;
            pendingKill = stage1;
            MAIN.postDelayed(stage1, KILL_DELAY_MS);
        }
    }

    private static void cancelPendingKill() {
        synchronized (KILL_LOCK) {
            if (pendingKill != null) {
                MAIN.removeCallbacks(pendingKill);
                pendingKill = null;
            }
            if (pendingIdle != null) {
                try {
                    Looper.getMainLooper().getQueue().removeIdleHandler(pendingIdle);
                } catch (Throwable ignored) { }
                pendingIdle = null;
            }
        }
    }

    private static void stopServiceQuietly(Context app, Class<?> svcClass) {
        try {
            app.stopService(new Intent(app, svcClass));
        } catch (Throwable ignored) { }
    }
}
