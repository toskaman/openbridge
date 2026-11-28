package fr.openbridge.companion;

import android.graphics.Canvas;
import android.graphics.ColorFilter;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.PixelFormat;
import android.graphics.RectF;
import android.graphics.drawable.Drawable;

/**
 * Icons of custom controls (layout v3), one per protocol icon name (src/fabric/relay.py CONTROL_ICONS).
 * Vector strokes on a 20-unit grid, one colour, crisp at any density, same style as PillIcon.
 */
public class ControlIcon extends Drawable {
    private final String name;
    private final int sizePx;
    private final Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Path path = new Path();
    private final RectF r = new RectF();

    public ControlIcon(String name, int color, int sizePx) {
        this.name = name == null ? "" : name; this.sizePx = sizePx;
        p.setColor(color); p.setStrokeCap(Paint.Cap.ROUND); p.setStrokeJoin(Paint.Join.ROUND);
    }

    @Override public int getIntrinsicWidth() { return sizePx; }
    @Override public int getIntrinsicHeight() { return sizePx; }
    @Override public void setAlpha(int a) { p.setAlpha(a); }
    @Override public void setColorFilter(ColorFilter cf) { p.setColorFilter(cf); }
    @Override public int getOpacity() { return PixelFormat.TRANSLUCENT; }

    @Override public void draw(Canvas c) {
        float w = getBounds().width(), h = getBounds().height();
        if (w <= 0 || h <= 0) return;
        c.save(); c.translate(getBounds().left, getBounds().top);
        float s = Math.min(w, h) / 20f, x = w / 2f, y = h / 2f;
        p.setStyle(Paint.Style.STROKE); p.setStrokeWidth(1.8f * s);
        path.reset();
        switch (name) {
            case "power":
                r.set(x - 6.5f * s, y - 5.5f * s, x + 6.5f * s, y + 7.5f * s); c.drawArc(r, -60, 300, false, p);
                c.drawLine(x, y - 8 * s, x, y - 1 * s, p); break;
            case "play": fill(); tri(x - 4 * s, y - 6.5f * s, x - 4 * s, y + 6.5f * s, x + 6.5f * s, y, c); break;
            case "pause": c.drawLine(x - 3.5f * s, y - 6 * s, x - 3.5f * s, y + 6 * s, p); c.drawLine(x + 3.5f * s, y - 6 * s, x + 3.5f * s, y + 6 * s, p); break;
            case "stop": r.set(x - 5.5f * s, y - 5.5f * s, x + 5.5f * s, y + 5.5f * s); fill(); c.drawRoundRect(r, 1.5f * s, 1.5f * s, p); break;
            case "home": case "dock":
                path.moveTo(x - 7 * s, y - 0.5f * s); path.lineTo(x, y - 7 * s); path.lineTo(x + 7 * s, y - 0.5f * s);
                path.moveTo(x - 5 * s, y - 2 * s); path.lineTo(x - 5 * s, y + 6.5f * s); path.lineTo(x + 5 * s, y + 6.5f * s); path.lineTo(x + 5 * s, y - 2 * s);
                if ("dock".equals(name)) { path.moveTo(x - 2 * s, y + 6.5f * s); path.lineTo(x - 2 * s, y + 2 * s); path.lineTo(x + 2 * s, y + 2 * s); path.lineTo(x + 2 * s, y + 6.5f * s); }
                c.drawPath(path, p); break;
            case "back":
                path.moveTo(x - 2 * s, y - 6 * s); path.lineTo(x - 7 * s, y - 1.5f * s); path.lineTo(x - 2 * s, y + 3 * s);
                path.moveTo(x - 7 * s, y - 1.5f * s); path.quadTo(x + 7 * s, y - 2 * s, x + 5 * s, y + 6.5f * s); c.drawPath(path, p); break;
            case "up": chevron(c, x, y, 0, -1, s); break;
            case "down": chevron(c, x, y, 0, 1, s); break;
            case "left": chevron(c, x, y, -1, 0, s); break;
            case "right": chevron(c, x, y, 1, 0, s); break;
            case "plus": c.drawLine(x - 6 * s, y, x + 6 * s, y, p); c.drawLine(x, y - 6 * s, x, y + 6 * s, p); break;
            case "minus": c.drawLine(x - 6 * s, y, x + 6 * s, y, p); break;
            case "volume": case "mute":
                path.moveTo(x - 7.5f * s, y - 2.5f * s); path.lineTo(x - 4 * s, y - 2.5f * s); path.lineTo(x + 0.5f * s, y - 6.5f * s);
                path.lineTo(x + 0.5f * s, y + 6.5f * s); path.lineTo(x - 4 * s, y + 2.5f * s); path.lineTo(x - 7.5f * s, y + 2.5f * s); path.close();
                c.drawPath(path, p);
                if ("volume".equals(name)) { r.set(x - 1 * s, y - 5 * s, x + 7 * s, y + 5 * s); c.drawArc(r, -50, 100, false, p); }
                else { c.drawLine(x + 3 * s, y - 3 * s, x + 8 * s, y + 3 * s, p); c.drawLine(x + 8 * s, y - 3 * s, x + 3 * s, y + 3 * s, p); }
                break;
            case "light":
                r.set(x - 5 * s, y - 7.5f * s, x + 5 * s, y + 2.5f * s); c.drawArc(r, 140, 260, false, p);
                c.drawLine(x - 2.5f * s, y + 4.5f * s, x + 2.5f * s, y + 4.5f * s, p); c.drawLine(x - 1.5f * s, y + 7 * s, x + 1.5f * s, y + 7 * s, p); break;
            case "fan":
                for (int i = 0; i < 3; i++) {
                    c.save(); c.rotate(i * 120, x, y);
                    r.set(x - 2.5f * s, y - 8 * s, x + 2.5f * s, y - 1 * s); c.drawOval(r, p); c.restore();
                }
                break;
            case "clean":
                r.set(x - 7 * s, y - 7 * s, x + 7 * s, y + 7 * s); c.drawOval(r, p);
                r.set(x - 2.5f * s, y - 2.5f * s, x + 2.5f * s, y + 2.5f * s); c.drawOval(r, p);
                c.drawLine(x - 5 * s, y - 4 * s, x - 2 * s, y - 2 * s, p); break;
            case "search":
                r.set(x - 7 * s, y - 7 * s, x + 3 * s, y + 3 * s); c.drawOval(r, p); c.drawLine(x + 2 * s, y + 2 * s, x + 7 * s, y + 7 * s, p); break;
            case "tv":
                r.set(x - 8 * s, y - 6 * s, x + 8 * s, y + 4.5f * s); c.drawRoundRect(r, 2 * s, 2 * s, p);
                c.drawLine(x - 4 * s, y + 7.5f * s, x + 4 * s, y + 7.5f * s, p); break;
            case "app":
                for (int i = 0; i < 4; i++) {
                    float ox = (i % 2 == 0 ? -1 : 1) * 3.8f * s, oy = (i < 2 ? -1 : 1) * 3.8f * s;
                    r.set(x + ox - 2.8f * s, y + oy - 2.8f * s, x + ox + 2.8f * s, y + oy + 2.8f * s); c.drawRoundRect(r, 1.2f * s, 1.2f * s, p);
                }
                break;
            case "star":
                for (int i = 0; i < 10; i++) {
                    double a = Math.PI * i / 5 - Math.PI / 2; float rad = (i % 2 == 0 ? 8 : 3.5f) * s;
                    float px = x + (float) Math.cos(a) * rad, py = y + (float) Math.sin(a) * rad + 0.8f * s;
                    if (i == 0) path.moveTo(px, py); else path.lineTo(px, py);
                }
                path.close(); c.drawPath(path, p); break;
            case "bolt":
                path.moveTo(x + 2 * s, y - 8 * s); path.lineTo(x - 5 * s, y + 1 * s); path.lineTo(x, y + 1 * s);
                path.lineTo(x - 2 * s, y + 8 * s); path.lineTo(x + 5 * s, y - 1 * s); path.lineTo(x, y - 1 * s); path.close(); c.drawPath(path, p); break;
            case "glasses":
                r.set(x - 8.5f * s, y - 3 * s, x - 1.5f * s, y + 3.5f * s); c.drawRoundRect(r, 2.5f * s, 2.5f * s, p);
                r.set(x + 1.5f * s, y - 3 * s, x + 8.5f * s, y + 3.5f * s); c.drawRoundRect(r, 2.5f * s, 2.5f * s, p);
                c.drawLine(x - 1.5f * s, y - 0.5f * s, x + 1.5f * s, y - 0.5f * s, p); break;
            case "info":
                r.set(x - 8 * s, y - 8 * s, x + 8 * s, y + 8 * s); c.drawOval(r, p);
                c.drawLine(x, y - 1 * s, x, y + 4.5f * s, p); c.drawPoint(x, y - 4.5f * s, p); break;
            case "moon":
                path.addCircle(x, y, 7 * s, Path.Direction.CW); c.save(); Path cut = new Path(); cut.addCircle(x + 4 * s, y - 3 * s, 6 * s, Path.Direction.CW);
                c.clipOutPath(cut); c.drawPath(path, p); c.restore(); break;
            case "sun":
                r.set(x - 3.5f * s, y - 3.5f * s, x + 3.5f * s, y + 3.5f * s); c.drawOval(r, p);
                for (int i = 0; i < 8; i++) { double a = Math.PI * i / 4; c.drawLine(x + (float) Math.cos(a) * 6 * s, y + (float) Math.sin(a) * 6 * s,
                        x + (float) Math.cos(a) * 8.5f * s, y + (float) Math.sin(a) * 8.5f * s, p); }
                break;
            case "lock":
                r.set(x - 6 * s, y - 1 * s, x + 6 * s, y + 8 * s); c.drawRoundRect(r, 1.5f * s, 1.5f * s, p);
                r.set(x - 4 * s, y - 8 * s, x + 4 * s, y + 1 * s); c.drawArc(r, 180, 180, false, p);
                c.drawLine(x - 4 * s, y - 3.5f * s, x - 4 * s, y - 1 * s, p); c.drawLine(x + 4 * s, y - 3.5f * s, x + 4 * s, y - 1 * s, p); break;
            case "bell":
                path.moveTo(x - 6.5f * s, y + 4 * s); path.quadTo(x - 5 * s, y + 2 * s, x - 5 * s, y - 2 * s);
                path.quadTo(x - 5 * s, y - 7.5f * s, x, y - 7.5f * s); path.quadTo(x + 5 * s, y - 7.5f * s, x + 5 * s, y - 2 * s);
                path.quadTo(x + 5 * s, y + 2 * s, x + 6.5f * s, y + 4 * s); path.close(); c.drawPath(path, p);
                c.drawLine(x - 1.5f * s, y + 7 * s, x + 1.5f * s, y + 7 * s, p); break;
            case "web":
                r.set(x - 8 * s, y - 8 * s, x + 8 * s, y + 8 * s); c.drawOval(r, p);
                r.set(x - 3.5f * s, y - 8 * s, x + 3.5f * s, y + 8 * s); c.drawOval(r, p);
                c.drawLine(x - 8 * s, y, x + 8 * s, y, p); break;
            default:
                r.set(x - 2.5f * s, y - 2.5f * s, x + 2.5f * s, y + 2.5f * s); fill(); c.drawOval(r, p);
        }
        c.restore();
    }

    private void fill() { p.setStyle(Paint.Style.FILL); }

    private void tri(float ax, float ay, float bx, float by, float cx, float cy, Canvas c) {
        path.reset(); path.moveTo(ax, ay); path.lineTo(bx, by); path.lineTo(cx, cy); path.close(); c.drawPath(path, p);
    }

    private void chevron(Canvas c, float x, float y, int dx, int dy, float s) {
        if (dy != 0) { path.moveTo(x - 6 * s, y - dy * 3 * s); path.lineTo(x, y + dy * 3 * s); path.lineTo(x + 6 * s, y - dy * 3 * s); }
        else { path.moveTo(x - dx * 3 * s, y - 6 * s); path.lineTo(x + dx * 3 * s, y); path.lineTo(x - dx * 3 * s, y + 6 * s); }
        c.drawPath(path, p);
    }
}
