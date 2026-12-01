package fr.openbridge.companion;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.RectF;
import android.util.TypedValue;
import android.view.View;

/** Round, focusable icon button drawn on Canvas (mic, stop, send): no bitmaps, crisp at any size, D-pad friendly. */
public class GlyphButton extends View {
    public static final int MIC = 0, STOP = 1, SEND = 2;
    private int glyph;
    private int accent;
    private boolean active;
    private boolean light;
    private final Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Path path = new Path();
    private final RectF r = new RectF();
    private final float dp;

    public GlyphButton(Context c, int glyph, int accent) {
        super(c);
        this.glyph = glyph; this.accent = accent;
        dp = TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, 1, c.getResources().getDisplayMetrics());
        setFocusable(true); setClickable(true);
        setContentDescription(L.t(glyph == SEND ? "Send" : glyph == STOP ? "Stop recording" : "Speak"));
    }

    public void setGlyph(int g) { if (g == glyph) return; glyph = g; setContentDescription(L.t(g == SEND ? "Send" : g == STOP ? "Stop recording" : "Speak")); invalidate(); }
    /** Active = filled with the accent colour (recording, or text ready to send). */
    public void setActive(boolean a) { if (a != active) { active = a; invalidate(); } }
    public void setAccent(int a) { accent = a; invalidate(); }
    /** Light theme: dark idle ring and glyph so the button stays visible on a pale bar. */
    public void setLight(boolean l) { if (l != light) { light = l; invalidate(); } }
    @Override protected void drawableStateChanged() { super.drawableStateChanged(); invalidate(); }

    @Override protected void onDraw(Canvas c) {
        float w = getWidth(), h = getHeight(), cx = w / 2f, cy = h / 2f;
        float rad = Math.min(w, h) / 2f - dp * 2.5f;
        if (rad <= 0f) return;

        boolean enabled = isEnabled(), focus = isFocused(), pressed = isPressed();
        boolean matchLook = (light == Look.LIGHT);
        int baseFill = matchLook ? Look.BTN_FILL : (light ? 0xFFE8EEF5 : 0xFF1C2538);
        int offFill = matchLook ? Look.BTN_FILL_OFF : (light ? 0xFFF1F5F9 : 0xFF131926);
        int baseLine = matchLook ? Look.GLASS_LINE : (light ? 0xFFCBD5E1 : 0xFF27324A);
        int baseText = matchLook ? Look.TEXT : (light ? 0xFF0F172A : 0xFFECEFF6);
        int baseBg = matchLook ? Look.BG_TOP : (light ? 0xFFF8FAFC : 0xFF0D111A);
        int baseFaint = matchLook ? Look.FAINT : (light ? 0xFF94A3B8 : 0xFF6D7A96);
        int solidAccent = (accent != 0) ? (0xFF000000 | accent) : (matchLook ? Look.CYAN : 0xFF7AA2F7);

        int fillColor;
        int strokeColor;
        float strokeWidth = dp;
        int haloColor = 0;
        int ink;

        if (!enabled) {
            fillColor = offFill;
            strokeColor = baseLine;
            ink = baseFaint;
        } else if (active) {
            if (pressed) {
                fillColor = Look.mix(solidAccent, light ? baseText : baseBg, 0.18f);
                strokeColor = fillColor;
            } else if (focus) {
                fillColor = Look.mix(solidAccent, baseBg, 0.14f);
                strokeColor = baseText;
                strokeWidth = dp * 1.75f;
                haloColor = alphaColor(solidAccent, light ? 72 : 96);
            } else {
                fillColor = solidAccent;
                strokeColor = solidAccent;
            }
            ink = inkFor(fillColor, light ? baseBg : 0xFF0B101A, baseText);
        } else {
            int ringColor = light ? solidAccent : Look.mix(solidAccent, baseText, 0.22f);
            if (pressed) {
                fillColor = Look.mix(baseFill, solidAccent, light ? 0.14f : 0.18f);
                strokeColor = Look.mix(baseLine, solidAccent, 0.72f);
            } else if (focus) {
                fillColor = Look.mix(baseFill, ringColor, 0.12f);
                strokeColor = ringColor;
                strokeWidth = dp * 1.75f;
                haloColor = alphaColor(ringColor, light ? 68 : 88);
            } else {
                fillColor = baseFill;
                strokeColor = Look.mix(baseLine, solidAccent, light ? 0.36f : 0.44f);
            }
            ink = baseText;
        }

        // TV D-pad outer focus halo (contained within view bounds)
        if (haloColor != 0) {
            p.setStyle(Paint.Style.STROKE);
            p.setStrokeWidth(dp * 2f);
            p.setColor(haloColor);
            c.drawCircle(cx, cy, rad + dp * 1.25f, p);
        }

        // Disc fill
        p.setStyle(Paint.Style.FILL);
        p.setColor(fillColor);
        c.drawCircle(cx, cy, rad, p);

        // Crisp hairline or focused ring
        p.setStyle(Paint.Style.STROKE);
        p.setStrokeWidth(Math.max(1f, strokeWidth));
        p.setColor(strokeColor);
        c.drawCircle(cx, cy, rad, p);

        // Centered vector glyph
        p.setColor(ink);
        float u = rad * 0.52f;
        if (glyph == MIC) {
            p.setStyle(Paint.Style.FILL);
            r.set(cx - u * 0.36f, cy - u * 0.94f, cx + u * 0.36f, cy + u * 0.24f);
            c.drawRoundRect(r, u * 0.36f, u * 0.36f, p);
            p.setStyle(Paint.Style.STROKE);
            p.setStrokeWidth(Math.max(dp * 1.75f, u * 0.17f));
            p.setStrokeCap(Paint.Cap.ROUND);
            r.set(cx - u * 0.68f, cy - u * 0.54f, cx + u * 0.68f, cy + u * 0.60f);
            c.drawArc(r, 0, 180, false, p);
            c.drawLine(cx, cy + u * 0.60f, cx, cy + u * 0.92f, p);
            c.drawLine(cx - u * 0.36f, cy + u * 0.92f, cx + u * 0.36f, cy + u * 0.92f, p);
            p.setStrokeCap(Paint.Cap.BUTT);
        } else if (glyph == STOP) {
            p.setStyle(Paint.Style.FILL);
            r.set(cx - u * 0.46f, cy - u * 0.46f, cx + u * 0.46f, cy + u * 0.46f);
            c.drawRoundRect(r, u * 0.18f, u * 0.18f, p);
        } else {
            p.setStyle(Paint.Style.FILL);
            path.reset();
            path.moveTo(cx - u * 0.70f, cy - u * 0.78f);
            path.lineTo(cx + u * 0.85f, cy);
            path.lineTo(cx - u * 0.70f, cy + u * 0.78f);
            path.lineTo(cx - u * 0.42f, cy);
            path.close();
            c.drawPath(path, p);
        }
    }

    private int inkFor(int bg, int altInk, int textInk) {
        if (light == Look.LIGHT) return Look.inkFor(bg);
        double bgLum = luminance(bg);
        return contrast(bgLum, luminance(altInk)) >= contrast(bgLum, luminance(textInk)) ? altInk : textInk;
    }

    private static int alphaColor(int rgb, int alpha) {
        return Color.argb(alpha, Color.red(rgb), Color.green(rgb), Color.blue(rgb));
    }

    private static double luminance(int color) {
        double r = linearize(((color >> 16) & 0xFF) / 255.0);
        double g = linearize(((color >> 8) & 0xFF) / 255.0);
        double b = linearize((color & 0xFF) / 255.0);
        return 0.2126 * r + 0.7152 * g + 0.0722 * b;
    }

    private static double linearize(double ch) {
        return ch <= 0.03928 ? ch / 12.92 : Math.pow((ch + 0.055) / 1.055, 2.4);
    }

    private static double contrast(double l1, double l2) {
        double hi = Math.max(l1, l2), lo = Math.min(l1, l2);
        return (hi + 0.05) / (lo + 0.05);
    }

    static int lighten(int c, float f) {
        return Color.rgb(Math.round(Color.red(c) + (255 - Color.red(c)) * f), Math.round(Color.green(c) + (255 - Color.green(c)) * f),
                Math.round(Color.blue(c) + (255 - Color.blue(c)) * f));
    }
}
