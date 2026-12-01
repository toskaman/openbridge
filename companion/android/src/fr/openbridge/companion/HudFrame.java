package fr.openbridge.companion;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.ColorFilter;
import android.graphics.Paint;
import android.graphics.PixelFormat;
import android.graphics.Rect;
import android.graphics.drawable.Drawable;
import android.util.TypedValue;

/**
 * Hardware-friendly tactical HUD Drawable: opaque panel fill, crisp 1px perimeter hairline,
 * 4 flush corner L-brackets, and an optional top tick strip. All geometry is computed in
 * onBoundsChange() into pre-allocated float arrays so draw() performs zero allocations,
 * zero path tessellation, zero blur, and zero animation.
 */
public final class HudFrame extends Drawable {
    private final int fillColor;
    private final int hairlineColor;
    private final int bracketColor;
    private final int tickColor;
    private final float bracketLenPx;
    private final float bracketStrokePx;
    private final int tickStepPx;
    private final float minorTickPx;
    private final float majorTickPx;

    private final Paint fillPaint;
    private final Paint linePaint;
    private final Paint bracketPaint;
    private final Paint tickPaint;

    private final Rect drawRect = new Rect();
    private final float[] borderPts = new float[16];
    private final float[] bracketPts = new float[32];
    private float[] tickPts;
    private int tickFloatCount;
    private boolean hasBounds;
    private int masterAlpha = 255;

    private HudFrame(int fillColor, int hairlineColor, int bracketColor,
                     float bracketLenPx, float bracketStrokePx,
                     int tickColor, int tickStepPx, float minorTickPx, float majorTickPx) {
        this.fillColor = fillColor;
        this.hairlineColor = hairlineColor;
        this.bracketColor = bracketColor;
        this.bracketLenPx = Math.max(0f, bracketLenPx);
        this.bracketStrokePx = Math.max(1f, bracketStrokePx);
        this.tickColor = tickColor;
        this.tickStepPx = tickStepPx;
        this.minorTickPx = minorTickPx;
        this.majorTickPx = majorTickPx;

        this.fillPaint = new Paint();
        this.fillPaint.setStyle(Paint.Style.FILL);
        this.fillPaint.setAntiAlias(false);
        this.fillPaint.setColor(fillColor);

        this.linePaint = new Paint();
        this.linePaint.setStyle(Paint.Style.STROKE);
        this.linePaint.setStrokeWidth(1f);
        this.linePaint.setAntiAlias(false);
        this.linePaint.setColor(hairlineColor);

        this.bracketPaint = new Paint();
        this.bracketPaint.setStyle(Paint.Style.STROKE);
        this.bracketPaint.setStrokeWidth(this.bracketStrokePx);
        this.bracketPaint.setStrokeCap(Paint.Cap.BUTT);
        this.bracketPaint.setAntiAlias(false);
        this.bracketPaint.setColor(bracketColor);

        this.tickPaint = new Paint();
        this.tickPaint.setStyle(Paint.Style.STROKE);
        this.tickPaint.setStrokeWidth(1f);
        this.tickPaint.setAntiAlias(false);
        this.tickPaint.setColor(tickColor);
    }

    /** Primary HUD card panel: opaque fill, 1px hairline, 4 corner L-brackets, and top tick ruler. */
    public static HudFrame card(Context c, int fill, int hairline, int bracket) {
        return card(c, fill, hairline, bracket, true);
    }

    /** HUD card panel with explicit toggle for the top tick ruler strip. */
    public static HudFrame card(Context c, int fill, int hairline, int bracket, boolean topTicks) {
        int tickCol = topTicks ? blendForTicks(fill, bracket) : 0;
        return new HudFrame(
                fill,
                hairline,
                bracket,
                dp(c, 10f),
                Math.max(2f, dp(c, 1.5f)),
                tickCol,
                topTicks ? Math.max(8, Math.round(dp(c, 12f))) : 0,
                Math.max(2f, dp(c, 2.5f)),
                Math.max(4f, dp(c, 5f)));
    }

    /** HUD button frame: angular fill, 1px hairline, 4 corner L-brackets (expanded when focused). */
    public static HudFrame button(Context c, int fill, int hairline, int bracket, boolean focused) {
        float len = focused ? dp(c, 10f) : dp(c, 7f);
        float stroke = focused ? Math.max(3f, dp(c, 2f)) : Math.max(2f, dp(c, 1.25f));
        return new HudFrame(fill, hairline, bracket, len, stroke, 0, 0, 0f, 0f);
    }

    /** HUD control-row rail frame: recessed fill, 1px hairline, and restrained 4-corner brackets. */
    public static HudFrame row(Context c, int fill, int hairline, int bracket) {
        return new HudFrame(
                fill,
                hairline,
                bracket,
                dp(c, 5f),
                Math.max(1f, dp(c, 1f)),
                0, 0, 0f, 0f);
    }

    /** Bottom 1px hairline rule with phosphor left anchor bar and right reticle tick for section headers. */
    public static Drawable sectionRule(Context c, int hairline, int accent) {
        return new RuleDrawable(hairline, accent, dp(c, 18f), Math.max(3f, dp(c, 4f)));
    }

    /** Static faint blueprint grid overlay (1px lines every stepDp at ~4% alpha, zero animation). */
    public static Drawable blueprintGrid(Context c, int lineColor, int stepDp) {
        int stepPx = Math.max(16, Math.round(dp(c, stepDp)));
        return new GridDrawable((0x0B << 24) | (lineColor & 0x00FFFFFF), stepPx);
    }

    @Override
    protected void onBoundsChange(Rect bounds) {
        super.onBoundsChange(bounds);
        int l = bounds.left, t = bounds.top, r = bounds.right, b = bounds.bottom;
        int w = r - l, h = b - t;
        if (w <= 0 || h <= 0) {
            hasBounds = false;
            tickFloatCount = 0;
            return;
        }
        hasBounds = true;
        drawRect.set(l, t, r, b);

        // 1px perimeter hairline aligned to exact physical pixel centers inside bounds
        borderPts[0] = l;        borderPts[1] = t + 0.5f; borderPts[2] = r;        borderPts[3] = t + 0.5f;
        borderPts[4] = l;        borderPts[5] = b - 0.5f; borderPts[6] = r;        borderPts[7] = b - 0.5f;
        borderPts[8] = l + 0.5f; borderPts[9] = t;        borderPts[10] = l + 0.5f; borderPts[11] = b;
        borderPts[12] = r - 0.5f; borderPts[13] = t;      borderPts[14] = r - 0.5f; borderPts[15] = b;

        // 4 flush corner L-brackets (2 segments per corner = 32 floats)
        float bl = Math.min(bracketLenPx, Math.min(w, h) * 0.35f);
        float hs = bracketStrokePx * 0.5f;
        // Top-left
        bracketPts[0] = l;      bracketPts[1] = t + hs; bracketPts[2] = l + bl; bracketPts[3] = t + hs;
        bracketPts[4] = l + hs; bracketPts[5] = t;      bracketPts[6] = l + hs; bracketPts[7] = t + bl;
        // Top-right
        bracketPts[8] = r - bl;  bracketPts[9] = t + hs;  bracketPts[10] = r;      bracketPts[11] = t + hs;
        bracketPts[12] = r - hs; bracketPts[13] = t;      bracketPts[14] = r - hs; bracketPts[15] = t + bl;
        // Bottom-left
        bracketPts[16] = l;      bracketPts[17] = b - hs; bracketPts[18] = l + bl; bracketPts[19] = b - hs;
        bracketPts[20] = l + hs; bracketPts[21] = b - bl; bracketPts[22] = l + hs; bracketPts[23] = b;
        // Bottom-right
        bracketPts[24] = r - bl; bracketPts[25] = b - hs; bracketPts[26] = r;      bracketPts[27] = b - hs;
        bracketPts[28] = r - hs; bracketPts[29] = b - bl; bracketPts[30] = r - hs; bracketPts[31] = b;

        // Optional top tick strip cleanly inset between the top corner brackets
        tickFloatCount = 0;
        if (tickColor != 0 && tickStepPx > 0) {
            float startX = l + bl + tickStepPx;
            float endX = r - bl - tickStepPx;
            if (endX >= startX) {
                int count = (int) ((endX - startX) / tickStepPx) + 1;
                int needed = count * 4;
                if (tickPts == null || tickPts.length < needed) {
                    tickPts = new float[needed];
                }
                int idx = 0;
                for (int i = 0; i < count; i++) {
                    float x = Math.round(startX + i * tickStepPx) + 0.5f;
                    float tickH = ((i & 3) == 0) ? majorTickPx : minorTickPx;
                    tickPts[idx++] = x;
                    tickPts[idx++] = t + 1f;
                    tickPts[idx++] = x;
                    tickPts[idx++] = t + 1f + tickH;
                }
                tickFloatCount = idx;
            }
        }
    }

    @Override
    public void draw(Canvas canvas) {
        if (!hasBounds) return;
        if (fillColor != 0) canvas.drawRect(drawRect, fillPaint);
        if (hairlineColor != 0) canvas.drawLines(borderPts, linePaint);
        if (tickFloatCount > 0) canvas.drawLines(tickPts, 0, tickFloatCount, tickPaint);
        if (bracketColor != 0 && bracketLenPx > 0f) canvas.drawLines(bracketPts, bracketPaint);
    }

    @Override
    public void setAlpha(int alpha) {
        masterAlpha = alpha;
        fillPaint.setAlpha(mulAlpha(fillColor >>> 24, alpha));
        linePaint.setAlpha(mulAlpha(hairlineColor >>> 24, alpha));
        bracketPaint.setAlpha(mulAlpha(bracketColor >>> 24, alpha));
        tickPaint.setAlpha(mulAlpha(tickColor >>> 24, alpha));
        invalidateSelf();
    }

    @Override
    public void setColorFilter(ColorFilter colorFilter) {
        fillPaint.setColorFilter(colorFilter);
        linePaint.setColorFilter(colorFilter);
        bracketPaint.setColorFilter(colorFilter);
        tickPaint.setColorFilter(colorFilter);
        invalidateSelf();
    }

    @Override
    @SuppressWarnings("deprecation")
    public int getOpacity() {
        return ((fillColor >>> 24) == 0xFF && masterAlpha == 255)
                ? PixelFormat.OPAQUE
                : PixelFormat.TRANSLUCENT;
    }

    private static int blendForTicks(int fill, int bracket) {
        if ((fill >>> 24) == 0xFF) {
            return Look.mix(fill, bracket, 0.34f);
        }
        return (0x58 << 24) | (bracket & 0x00FFFFFF);
    }

    private static float dp(Context c, float v) {
        return TypedValue.applyDimension(
                TypedValue.COMPLEX_UNIT_DIP, v, c.getResources().getDisplayMetrics());
    }

    private static int mulAlpha(int a, int b) {
        return (a * b + 127) / 255;
    }

    /** Bottom hairline rule with left accent anchor and right vertical micro-tick. */
    private static final class RuleDrawable extends Drawable {
        private final int hairlineColor;
        private final int accentColor;
        private final float anchorPx;
        private final float tickPx;
        private final Paint linePaint;
        private final Paint accentPaint;
        private final float[] linePts = new float[4];
        private final float[] accentPts = new float[8];
        private boolean hasBounds;

        RuleDrawable(int hairlineColor, int accentColor, float anchorPx, float tickPx) {
            this.hairlineColor = hairlineColor;
            this.accentColor = accentColor;
            this.anchorPx = anchorPx;
            this.tickPx = tickPx;

            this.linePaint = new Paint();
            this.linePaint.setStyle(Paint.Style.STROKE);
            this.linePaint.setStrokeWidth(1f);
            this.linePaint.setAntiAlias(false);
            this.linePaint.setColor(hairlineColor);

            this.accentPaint = new Paint();
            this.accentPaint.setStyle(Paint.Style.STROKE);
            this.accentPaint.setStrokeWidth(2f);
            this.accentPaint.setStrokeCap(Paint.Cap.BUTT);
            this.accentPaint.setAntiAlias(false);
            this.accentPaint.setColor(accentColor);
        }

        @Override
        protected void onBoundsChange(Rect bounds) {
            super.onBoundsChange(bounds);
            int l = bounds.left, t = bounds.top, r = bounds.right, b = bounds.bottom;
            int w = r - l, h = b - t;
            if (w <= 0 || h <= 0) {
                hasBounds = false;
                return;
            }
            hasBounds = true;
            float y = b - 0.5f;
            linePts[0] = l; linePts[1] = y; linePts[2] = r; linePts[3] = y;

            float aw = Math.min(anchorPx, w * 0.4f);
            float th = Math.min(tickPx, h);
            accentPts[0] = l;        accentPts[1] = b - 1f; accentPts[2] = l + aw;   accentPts[3] = b - 1f;
            accentPts[4] = r - 1f;   accentPts[5] = b - th; accentPts[6] = r - 1f;   accentPts[7] = b;
        }

        @Override
        public void draw(Canvas canvas) {
            if (!hasBounds) return;
            canvas.drawLines(linePts, linePaint);
            canvas.drawLines(accentPts, accentPaint);
        }

        @Override
        public void setAlpha(int alpha) {
            linePaint.setAlpha(mulAlpha(hairlineColor >>> 24, alpha));
            accentPaint.setAlpha(mulAlpha(accentColor >>> 24, alpha));
            invalidateSelf();
        }

        @Override
        public void setColorFilter(ColorFilter colorFilter) {
            linePaint.setColorFilter(colorFilter);
            accentPaint.setColorFilter(colorFilter);
            invalidateSelf();
        }

        @Override
        @SuppressWarnings("deprecation")
        public int getOpacity() {
            return PixelFormat.TRANSLUCENT;
        }
    }

    /** Static 1px viewport blueprint grid batched into a single drawLines() call. */
    private static final class GridDrawable extends Drawable {
        private final int lineColor;
        private final int stepPx;
        private final Paint gridPaint;
        private float[] pts;
        private int floatCount;

        GridDrawable(int lineColor, int stepPx) {
            this.lineColor = lineColor;
            this.stepPx = stepPx;
            this.gridPaint = new Paint();
            this.gridPaint.setStyle(Paint.Style.STROKE);
            this.gridPaint.setStrokeWidth(1f);
            this.gridPaint.setAntiAlias(false);
            this.gridPaint.setColor(lineColor);
        }

        @Override
        protected void onBoundsChange(Rect bounds) {
            super.onBoundsChange(bounds);
            int l = bounds.left, t = bounds.top, r = bounds.right, b = bounds.bottom;
            int w = r - l, h = b - t;
            if (w <= 0 || h <= 0) {
                floatCount = 0;
                return;
            }
            int vCount = Math.max(0, (w - 1) / stepPx);
            int hCount = Math.max(0, (h - 1) / stepPx);
            int needed = (vCount + hCount) * 4;
            if (needed == 0) {
                floatCount = 0;
                return;
            }
            if (pts == null || pts.length < needed) {
                pts = new float[needed];
            }
            int idx = 0;
            for (int x = l + stepPx; x < r; x += stepPx) {
                float px = x + 0.5f;
                pts[idx++] = px; pts[idx++] = t;
                pts[idx++] = px; pts[idx++] = b;
            }
            for (int y = t + stepPx; y < b; y += stepPx) {
                float py = y + 0.5f;
                pts[idx++] = l; pts[idx++] = py;
                pts[idx++] = r; pts[idx++] = py;
            }
            floatCount = idx;
        }

        @Override
        public void draw(Canvas canvas) {
            if (floatCount > 0) {
                canvas.drawLines(pts, 0, floatCount, gridPaint);
            }
        }

        @Override
        public void setAlpha(int alpha) {
            gridPaint.setAlpha(mulAlpha(lineColor >>> 24, alpha));
            invalidateSelf();
        }

        @Override
        public void setColorFilter(ColorFilter colorFilter) {
            gridPaint.setColorFilter(colorFilter);
            invalidateSelf();
        }

        @Override
        @SuppressWarnings("deprecation")
        public int getOpacity() {
            return PixelFormat.TRANSLUCENT;
        }
    }
}
