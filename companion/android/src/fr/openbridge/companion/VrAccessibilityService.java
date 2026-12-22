package fr.openbridge.companion;

import android.accessibilityservice.AccessibilityService;
import android.accessibilityservice.GestureDescription;
import android.content.Intent;
import android.graphics.Path;
import android.graphics.Rect;
import android.os.Build;
import android.util.DisplayMetrics;
import android.view.Display;
import android.view.WindowManager;
import android.view.accessibility.AccessibilityEvent;

import java.util.concurrent.atomic.AtomicReference;

/** Optional AccessibilityService for OpenBridgeVR touch & navigation control.
 *  Never reads screen content; every gesture and global action requires VrPrefs.isInputAllowed(this). */
public class VrAccessibilityService extends AccessibilityService {
    private static final long MIN_TAP_MS = 20L;
    private static final long MAX_TAP_MS = 1000L;
    private static final long MIN_SWIPE_MS = 50L;
    private static final long MAX_SWIPE_MS = 2000L;

    private static final AtomicReference<VrAccessibilityService> INSTANCE = new AtomicReference<>();

    public static VrAccessibilityService getInstance() {
        return INSTANCE.get();
    }

    public static boolean isEnabled() {
        return INSTANCE.get() != null;
    }

    @Override
    protected void onServiceConnected() {
        super.onServiceConnected();
        INSTANCE.set(this);
    }

    @Override
    public boolean onUnbind(Intent intent) {
        INSTANCE.compareAndSet(this, null);
        return super.onUnbind(intent);
    }

    @Override
    public void onDestroy() {
        INSTANCE.compareAndSet(this, null);
        super.onDestroy();
    }

    @Override
    public void onAccessibilityEvent(AccessibilityEvent event) {
        // Intentionally unused: this service never inspects window content or events.
    }

    @Override
    public void onInterrupt() {
        // No-op.
    }

    /** Injects a tap at normalized coordinates (nx, ny) in [0..1]. */
    public boolean dispatchTap(float nx, float ny) {
        return dispatchTap(nx, ny, 50L);
    }

    /** Injects a tap with custom hold duration at normalized coordinates (nx, ny) in [0..1]. */
    public boolean dispatchTap(float nx, float ny, long durMs) {
        if (!VrPrefs.isInputAllowed(this)) return false;
        if (!Float.isFinite(nx) || !Float.isFinite(ny)) return false;

        int[] size = realScreenSize();
        float x = toPixel(nx, size[0]);
        float y = toPixel(ny, size[1]);
        long duration = clampLong(durMs, MIN_TAP_MS, MAX_TAP_MS);

        Path path = new Path();
        path.moveTo(x, y);
        GestureDescription gesture = new GestureDescription.Builder()
                .addStroke(new GestureDescription.StrokeDescription(path, 0L, duration))
                .build();
        return dispatchGesture(gesture, null, null);
    }

    /** Injects a swipe between normalized coordinates (x1, y1) and (x2, y2) in [0..1]. */
    public boolean dispatchSwipe(float x1, float y1, float x2, float y2, long durMs) {
        if (!VrPrefs.isInputAllowed(this)) return false;
        if (!Float.isFinite(x1) || !Float.isFinite(y1) || !Float.isFinite(x2) || !Float.isFinite(y2)) {
            return false;
        }

        int[] size = realScreenSize();
        float px1 = toPixel(x1, size[0]);
        float py1 = toPixel(y1, size[1]);
        float px2 = toPixel(x2, size[0]);
        float py2 = toPixel(y2, size[1]);
        long duration = clampLong(durMs, MIN_SWIPE_MS, MAX_SWIPE_MS);

        Path path = new Path();
        path.moveTo(px1, py1);
        path.lineTo(px2, py2);
        GestureDescription gesture = new GestureDescription.Builder()
                .addStroke(new GestureDescription.StrokeDescription(path, 0L, duration))
                .build();
        return dispatchGesture(gesture, null, null);
    }

    /** Triggers Android global Back action when VR touch input is authorized. */
    public boolean performBack() {
        if (!VrPrefs.isInputAllowed(this)) return false;
        return performGlobalAction(GLOBAL_ACTION_BACK);
    }

    /** Triggers Android global Home action when VR touch input is authorized. */
    public boolean performHome() {
        if (!VrPrefs.isInputAllowed(this)) return false;
        return performGlobalAction(GLOBAL_ACTION_HOME);
    }

    /** Triggers Android global Recents action when VR touch input is authorized. */
    public boolean performRecents() {
        if (!VrPrefs.isInputAllowed(this)) return false;
        return performGlobalAction(GLOBAL_ACTION_RECENTS);
    }

    private static float toPixel(float norm, int extent) {
        float clamped = Math.max(0f, Math.min(1f, norm));
        int maxPx = Math.max(1, extent - 1);
        return clamped * maxPx;
    }

    private static long clampLong(long val, long min, long max) {
        if (val < min) return min;
        if (val > max) return max;
        return val;
    }

    @SuppressWarnings("deprecation")
    private int[] realScreenSize() {
        try {
            WindowManager wm = (WindowManager) getSystemService(WINDOW_SERVICE);
            if (wm != null) {
                if (Build.VERSION.SDK_INT >= 30) {
                    Rect b = wm.getCurrentWindowMetrics().getBounds();
                    if (b.width() > 0 && b.height() > 0) {
                        return new int[]{b.width(), b.height()};
                    }
                } else {
                    Display d = wm.getDefaultDisplay();
                    if (d != null) {
                        DisplayMetrics dm = new DisplayMetrics();
                        d.getRealMetrics(dm);
                        if (dm.widthPixels > 0 && dm.heightPixels > 0) {
                            return new int[]{dm.widthPixels, dm.heightPixels};
                        }
                    }
                }
            }
        } catch (RuntimeException ignored) { }
        DisplayMetrics dm = getResources().getDisplayMetrics();
        return new int[]{Math.max(1, dm.widthPixels), Math.max(1, dm.heightPixels)};
    }
}
