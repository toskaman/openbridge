package fr.openbridge.companion;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.PorterDuff;
import android.graphics.PorterDuffXfermode;
import android.graphics.LinearGradient;
import android.graphics.RadialGradient;
import android.graphics.RectF;
import android.graphics.Shader;
import android.util.TypedValue;
import android.view.View;

/**
 * Futuristic "voice" presence: a 3D particle sphere that breathes, ripples and spins, with luminous
 * Siri-style ribbons through its equator. Pure Canvas, no libraries, no bitmaps.
 *
 * Inputs (all thread-safe): {@link #setState(int)}, {@link #setLevel(float)} (live mic / speech level 0..1),
 * {@link #pulse()} (something happened) and {@link #bump(float)} (a short burst, e.g. a spoken word).
 */
public class VoiceOrbView extends View {
    public static final int IDLE = 0, LISTENING = 1, THINKING = 2, SPEAKING = 3, ALERT = 4, OFFLINE = 5;

    /** Three colour stops per state: primary, secondary, highlight. */
    private static final int[][] PALETTE = {
            {Color.rgb(64, 196, 255), Color.rgb(124, 77, 255), Color.rgb(0, 229, 255)},     // idle: cyan / violet
            {Color.rgb(0, 229, 255), Color.rgb(41, 121, 255), Color.rgb(29, 233, 182)},     // listening: cyan / blue / mint
            {Color.rgb(179, 136, 255), Color.rgb(101, 31, 255), Color.rgb(0, 176, 255)},    // thinking: violet swirl
            {Color.rgb(255, 79, 216), Color.rgb(140, 91, 255), Color.rgb(255, 158, 94)},    // speaking: magenta / violet / amber
            {Color.rgb(255, 183, 77), Color.rgb(255, 110, 64), Color.rgb(255, 213, 79)},    // alert: amber
            {Color.rgb(96, 110, 140), Color.rgb(70, 78, 110), Color.rgb(120, 140, 170)},    // offline: dim steel
    };

    private static final int LAT = 18, LON = 46;
    private static final int HUD_TICKS = 24;
    private final float[] ux = new float[LAT * LON], uy = new float[LAT * LON], uz = new float[LAT * LON];
    private final float[] lat01 = new float[LAT * LON], lon01 = new float[LAT * LON], poleW = new float[LAT * LON];

    private volatile int state = IDLE;
    private volatile float input;        // last external level 0..1 (decays)
    private volatile float burst;        // short bursts (words, key presses)
    private volatile long pulseAt;       // last event time (ns)

    private final float[][] col = new float[3][3];   // current colours (lerped toward the state palette)
    private final float[][] dcol = new float[3][3];  // draw colours: col, deepened on light themes for contrast
    private float level, energy, spin, think, speakMix, listenMix;
    private float t;
    private long lastNs;
    private boolean light;
    private boolean hud;

    private final Paint dot = new Paint(Paint.ANTI_ALIAS_FLAG), fill = new Paint(Paint.ANTI_ALIAS_FLAG),
            stroke = new Paint(Paint.ANTI_ALIAS_FLAG), glow = new Paint(Paint.ANTI_ALIAS_FLAG),
            mark = new Paint(Paint.ANTI_ALIAS_FLAG), hudPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final PorterDuffXfermode add = new PorterDuffXfermode(PorterDuff.Mode.ADD);
    private final Path path = new Path();
    private final RectF arc = new RectF();
    private final float[] hudOuterTicks = new float[HUD_TICKS * 4];
    private final float[] hudCardinals = new float[4 * 4];
    private float hudLastCx = -1f, hudLastCy = -1f, hudLastBaseR = -1f;
    private final float density;

    // ---- Shader caches & precomputed ribbon tables (perf: no per-frame shader/array allocs) ----
    private static final int RIBBON_STEPS = 72;
    private static final float SHADER_EPS = 0.5f;
    private static final float[] HALO_STOPS = {0f, 0.45f, 1f};
    private static final float[] CORE_STOPS = {0f, 0.35f, 1f};
    private static final float[] FADE_STOPS = {0f, 0.3f, 0.7f, 1f};
    private static final float[] RIBBON_U = new float[RIBBON_STEPS + 1];
    private static final float[] RIBBON_ENV = new float[RIBBON_STEPS + 1];

    static {
        for (int j = 0; j <= RIBBON_STEPS; j++) {
            float u = -1f + 2f * j / RIBBON_STEPS;
            RIBBON_U[j] = u;
            RIBBON_ENV[j] = (float) Math.pow(4f / (4f + Math.pow(u * 2.2f, 4)), 4);
        }
    }

    private final Shader[] radialShaders = new Shader[2];
    private final float[] radialCx = new float[2], radialCy = new float[2], radialR = new float[2];
    private final int[] radialC0 = new int[2], radialC1 = new int[2];
    private final int[] radialColors = new int[3];

    private final Shader[] fadeShaders = new Shader[6];
    private final float[] fadeCx = new float[6], fadeSpan = new float[6];
    private final int[] fadeColor = new int[6];
    private final int[] fadeColors = new int[4];

    public VoiceOrbView(Context c) {
        super(c);
        density = TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, 1, c.getResources().getDisplayMetrics());
        dot.setXfermode(add); fill.setXfermode(add); stroke.setXfermode(add); glow.setXfermode(add);
        fill.setStyle(Paint.Style.FILL);
        stroke.setStyle(Paint.Style.STROKE); stroke.setStrokeCap(Paint.Cap.ROUND);
        hudPaint.setStyle(Paint.Style.STROKE); hudPaint.setStrokeCap(Paint.Cap.BUTT);
        int i = 0;
        for (int a = 0; a < LAT; a++) {
            double th = Math.PI * (a + 0.5) / LAT;
            for (int b = 0; b < LON; b++, i++) {
                double ph = 2 * Math.PI * (b + (a % 2) * 0.5) / LON;
                ux[i] = (float) (Math.sin(th) * Math.cos(ph));
                uy[i] = (float) Math.cos(th);
                uz[i] = (float) (Math.sin(th) * Math.sin(ph));
                lat01[i] = (float) a / LAT; lon01[i] = (float) b / LON;
                poleW[i] = (float) Math.pow(Math.sin(th), 1.5);   // calmer poles: no loops where meridians converge
            }
        }
        for (int k = 0; k < 3; k++) setRgb(col[k], PALETTE[IDLE][k]);
        setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO);
    }

    public void setState(int s) { if (s != state) { state = s; pulseAt = System.nanoTime(); if (!moving()) postInvalidate(); } }
    public int state() { return state; }
    /** Live amplitude 0..1 (mic RMS, speech envelope). Call as often as you like from any thread. */
    public void setLevel(float l) { input = Math.max(0f, Math.min(1f, l)); }
    /** Something happened: a ring ripples out and the sphere flares. */
    public void pulse() { pulseAt = System.nanoTime(); burst = Math.max(burst, 0.6f); if (!moving()) postInvalidate(); }
    /** Short burst of motion (a spoken word, a typed key). */
    public void bump(float b) { burst = Math.max(burst, Math.min(1f, b)); }

    /** Light theme: additive glow would vanish on a pale background, so draw dense normal-blend colours. */
    public void setLight(boolean l) {
        if (l == light) return;
        light = l;
        dot.setXfermode(l ? null : add); fill.setXfermode(l ? null : add);
        stroke.setXfermode(l ? null : add); glow.setXfermode(l ? null : add);
        invalidate();
    }

    /** Tactical HUD mode: adds a static thin reticle ring, 4 cardinal ticks, and an outer tick ring around the orb. */
    public void setHud(boolean h) {
        if (h == hud) return;
        hud = h;
        invalidate();
    }

    @Override protected void onAttachedToWindow() { super.onAttachedToWindow(); lastNs = 0; postInvalidateOnAnimation(); }

    @Override protected void onDraw(Canvas c) {
        long now = System.nanoTime();
        float dt = lastNs == 0 ? 0.016f : Math.min(0.05f, (now - lastNs) / 1e9f);
        lastNs = now; t += dt;
        int s = state;

        // ---- dynamics -------------------------------------------------------------------------------
        float in = input; input = in * (float) Math.pow(0.25, dt);           // external level fades if not refreshed
        float b = burst; burst = b * (float) Math.pow(0.04, dt);
        float synth = 0f;
        if (s == SPEAKING) synth = 0.28f + 0.30f * Math.abs((float) (Math.sin(t * 8.7) * Math.sin(t * 3.1 + 1)));
        else if (s == THINKING) synth = 0.18f + 0.08f * (float) Math.sin(t * 2.4);
        else if (s == IDLE || s == OFFLINE) synth = 0.04f + 0.03f * (float) Math.sin(t * 1.1);
        else if (s == ALERT) synth = 0.25f + 0.15f * (float) Math.sin(t * 4);
        float target = Math.min(1f, Math.max(in, synth) + b * 0.6f);
        level += (target - level) * Math.min(1f, dt * (target > level ? 14f : 5f));
        float base = s == OFFLINE ? 0.05f : s == IDLE ? 0.12f : s == THINKING ? 0.45f : 0.3f;
        energy += (base + level * 0.7f - energy) * Math.min(1f, dt * 4f);
        think += ((s == THINKING ? 1f : 0f) - think) * Math.min(1f, dt * 3f);
        speakMix += ((s == SPEAKING ? 1f : 0f) - speakMix) * Math.min(1f, dt * 3f);
        listenMix += ((s == LISTENING ? 1f : 0f) - listenMix) * Math.min(1f, dt * 3f);
        spin += dt * (0.25f + 1.6f * think + 0.6f * energy);
        for (int k = 0; k < 3; k++) lerpRgb(col[k], PALETTE[s][k], Math.min(1f, dt * 3.5f));
        for (int k = 0; k < 3; k++) {  // light themes: deepen brights so they read on pale paper
            float f = light ? 0.58f : 1f;
            dcol[k][0] = col[k][0] * f; dcol[k][1] = col[k][1] * f; dcol[k][2] = col[k][2] * f;
        }
        float pulseAge = (now - pulseAt) / 1e9f;
        float pulse = pulseAge < 1.4f ? 1f - pulseAge / 1.4f : 0f;

        // ---- geometry -------------------------------------------------------------------------------
        int w = getWidth(), h = getHeight();
        float cx = w / 2f, cy = h / 2f;
        float baseR = Math.min(w, h) * 0.30f;
        float R = baseR * (1f + 0.06f * level + 0.05f * pulse * pulse);
        if (Float.isNaN(level) || Float.isNaN(energy)) { level = 0f; energy = 0f; }   // never let a bad frame poison later ones
        if (!(R >= 1f)) {                       // not laid out yet (0x0 on some TVs): RadialGradient needs radius > 0
            if (isAttachedToWindow() && getVisibility() == VISIBLE) postInvalidateOnAnimation();
            return;
        }

        // Ambient halo
        float haloR = R * (2.0f + 0.5f * energy);
        int haloC0 = argb(0.34f + 0.3f * energy, dcol[1]);
        int haloC1 = argb(0.12f + 0.1f * energy, dcol[0]);
        glow.setShader(radialCached(0, cx, cy, haloR, haloC0, haloC1, HALO_STOPS));
        c.drawCircle(cx, cy, haloR, glow);

        // Expanding event ring
        if (pulse > 0f) {
            float pr = R * (1.05f + (1f - pulse) * 0.95f);
            stroke.setShader(null); stroke.setStrokeWidth(density * (1f + 3f * pulse));
            stroke.setColor(argb(0.55f * pulse, dcol[2])); c.drawCircle(cx, cy, pr, stroke);
            stroke.setColor(argb(0.25f * pulse, dcol[0])); c.drawCircle(cx, cy, pr * 0.92f, stroke);
        }

        // 3D particle sphere
        float tilt = 0.42f + 0.12f * (float) Math.sin(t * 0.35);
        float cY = (float) Math.cos(spin), sY = (float) Math.sin(spin), cX = (float) Math.cos(tilt), sX = (float) Math.sin(tilt);
        float amp = 0.035f + 0.26f * energy;
        float focal = 3.2f;
        for (int i = 0; i < ux.length; i++) {
            float la = lat01[i], lo = lon01[i];
            float n = (float) (Math.sin(lo * 18.85 + t * 2.1 + la * 6.0) * Math.cos(la * 12.6 - t * 1.4)) * 0.55f
                    + (float) Math.sin(la * 25.1 + lo * 12.57 - t * 3.3) * (0.25f + 0.55f * level)
                    + (float) Math.sin(lo * 37.7 - t * 5.0 + la * 3.0) * 0.35f * think;
            float d = 1f + amp * n * poleW[i];
            float x = ux[i] * d, y = uy[i] * d, z = uz[i] * d;
            float x1 = x * cY + z * sY, z1 = -x * sY + z * cY;           // spin around Y
            float y2 = y * cX - z1 * sX, z2 = y * sX + z1 * cX;          // tilt around X
            float k = focal / (focal - z2);
            float depth = (z2 + 1.25f) / 2.5f;                           // 0 = back, 1 = front
            if (depth < 0f) depth = 0f; else if (depth > 1f) depth = 1f;
            float mix = (lo + t * 0.04f + la * 0.3f) % 1f;
            int rgb = tri(mix, depth);
            float alpha = 0.10f + 0.85f * depth * depth;
            dot.setColor(argb(alpha * (0.75f + 0.25f * energy), rgb));
            c.drawCircle(cx + x1 * R * k, cy + y2 * R * k, density * (0.7f + 1.7f * depth) * k, dot);
        }

        // Inner core
        float coreR = R * (0.62f + 0.18f * level);
        int coreC0 = argb(0.55f + 0.35f * level, mixWhite(dcol[2], 0.55f));
        int coreC1 = argb(0.30f, dcol[0]);
        fill.setShader(radialCached(1, cx, cy, coreR, coreC0, coreC1, CORE_STOPS));
        c.drawCircle(cx, cy, coreR, fill);
        fill.setShader(null);

        // Siri-style ribbons through the equator
        float span = R * 1.55f;
        float ribbonAmp = R * (0.03f + 0.62f * level * (0.45f + 0.55f * Math.max(listenMix, speakMix)) + 0.10f * think);
        for (int r = 0; r < 3; r++) {
            float freq = 1.6f + r * 0.55f, speed = 2.4f + r * 1.3f, ph = r * 2.1f;
            float a = ribbonAmp * (1f - r * 0.22f);
            path.reset();
            for (int j = 0; j <= RIBBON_STEPS; j++) {
                float u = RIBBON_U[j];
                float yv = (float) Math.sin(u * Math.PI * freq + t * speed + ph) * a * RIBBON_ENV[j];
                float px = cx + u * span;
                if (j == 0) path.moveTo(px, cy + yv); else path.lineTo(px, cy + yv);
            }
            for (int j = RIBBON_STEPS; j >= 0; j--) {
                float u = RIBBON_U[j];
                float yv = (float) Math.sin(u * Math.PI * freq + t * speed + ph + 0.9f) * a * RIBBON_ENV[j] * 0.35f;
                path.lineTo(cx + u * span, cy - yv);
            }
            path.close();
            int fillCol = argb(0.22f + 0.25f * level, dcol[r]);
            int strokeCol = argb(0.45f + 0.4f * level, mixWhite(dcol[r], 0.25f));
            fill.setShader(fadeCached(r * 2, cx, span, fillCol));
            c.drawPath(path, fill);
            stroke.setShader(fadeCached(r * 2 + 1, cx, span, strokeCol));
            stroke.setStrokeWidth(density * 1.4f);
            c.drawPath(path, stroke);
            fill.setShader(null); stroke.setShader(null);
        }

        // Central presence mark: crisp logo above the ribbons, pulsing with the voice level
        drawMark(c, cx, cy, R);

        // Static tactical HUD reticle framing the orb (zero per-frame allocations or shaders)
        if (hud) drawHudReticle(c, cx, cy, baseR);

        // Thinking: orbiting arcs
        if (think > 0.02f) {
            float ar = R * 1.22f;
            arc.set(cx - ar, cy - ar, cx + ar, cy + ar);
            stroke.setStrokeWidth(density * 2.2f);
            stroke.setColor(argb(0.75f * think, dcol[2]));
            c.drawArc(arc, (t * 220f) % 360f, 70f, false, stroke);
            stroke.setColor(argb(0.55f * think, dcol[0]));
            c.drawArc(arc, (t * 220f + 180f) % 360f, 40f, false, stroke);
            ar = R * 1.32f; arc.set(cx - ar, cy - ar, cx + ar, cy + ar);
            stroke.setStrokeWidth(density * 1.2f);
            stroke.setColor(argb(0.4f * think, dcol[1]));
            c.drawArc(arc, 360f - (t * 140f) % 360f, 110f, false, stroke);
        }

        if (isAttachedToWindow() && getVisibility() == VISIBLE && moving()) postInvalidateOnAnimation();
    }

    /** "Remove animations" (Accessibility) or animator scale 0: the orb is drawn still and redrawn only on changes. */
    static boolean moving() { return android.animation.ValueAnimator.areAnimatorsEnabled(); }

    /** Central presence mark (lens reticle): the orb's crisp logo, readable on dark and light themes. */
    private void drawMark(Canvas c, float cx, float cy, float R) {
        float pulse = 1f + 0.10f * level + 0.06f * energy;
        float ring = R * 0.16f * pulse;
        int accent = Color.rgb(clamp(dcol[2][0]), clamp(dcol[2][1]), clamp(dcol[2][2]));
        mark.setStyle(Paint.Style.STROKE);
        mark.setStrokeWidth(Math.max(1f, density * 1.6f));
        mark.setColor((0xE6 << 24) | (accent & 0xFFFFFF));
        c.drawCircle(cx, cy, ring, mark);
        mark.setStyle(Paint.Style.FILL);
        mark.setColor((0xFF << 24) | (accent & 0xFFFFFF));
        c.drawCircle(cx, cy, Math.max(1.5f, R * 0.028f * pulse), mark);
        float inR = R * 0.24f * pulse, outR = R * 0.30f * pulse;
        mark.setStrokeWidth(Math.max(1f, density * 1.2f));
        mark.setColor((0x99 << 24) | (accent & 0xFFFFFF));
        c.drawLine(cx - outR, cy, cx - inR, cy, mark);
        c.drawLine(cx + inR, cy, cx + outR, cy, mark);
        c.drawLine(cx, cy - outR, cx, cy - inR, mark);
        c.drawLine(cx, cy + inR, cx, cy + outR, mark);
        mark.setShader(null);
    }

    /** Static HUD reticle: thin inner ring, 4 cardinal ticks, and outer 24-tick ring; cached by bounds. */
    private void drawHudReticle(Canvas c, float cx, float cy, float baseR) {
        float innerR = baseR * 1.36f;
        float outerR = baseR * 1.50f;
        if (cx != hudLastCx || cy != hudLastCy || baseR != hudLastBaseR) {
            hudLastCx = cx;
            hudLastCy = cy;
            hudLastBaseR = baseR;

            float cIn = baseR * 1.27f;
            float cOut = baseR * 1.45f;
            hudCardinals[0] = cx;        hudCardinals[1] = cy - cOut; hudCardinals[2] = cx;        hudCardinals[3] = cy - cIn;
            hudCardinals[4] = cx;        hudCardinals[5] = cy + cIn;  hudCardinals[6] = cx;        hudCardinals[7] = cy + cOut;
            hudCardinals[8] = cx - cOut; hudCardinals[9] = cy;        hudCardinals[10] = cx - cIn; hudCardinals[11] = cy;
            hudCardinals[12] = cx + cIn; hudCardinals[13] = cy;       hudCardinals[14] = cx + cOut;hudCardinals[15] = cy;

            float tInMinor = baseR * 1.47f;
            float tOutMinor = baseR * 1.53f;
            float tInMajor = baseR * 1.45f;
            float tOutMajor = baseR * 1.56f;
            int idx = 0;
            for (int i = 0; i < HUD_TICKS; i++) {
                double ang = (2.0 * Math.PI * i) / HUD_TICKS;
                float cos = (float) Math.cos(ang);
                float sin = (float) Math.sin(ang);
                boolean major = (i % 6) == 0;
                float r0 = major ? tInMajor : tInMinor;
                float r1 = major ? tOutMajor : tOutMinor;
                hudOuterTicks[idx++] = cx + cos * r0;
                hudOuterTicks[idx++] = cy + sin * r0;
                hudOuterTicks[idx++] = cx + cos * r1;
                hudOuterTicks[idx++] = cy + sin * r1;
            }
        }

        int hi = Color.rgb(clamp(dcol[2][0]), clamp(dcol[2][1]), clamp(dcol[2][2]));
        int pri = Color.rgb(clamp(dcol[0][0]), clamp(dcol[0][1]), clamp(dcol[0][2]));

        hudPaint.setStrokeWidth(Math.max(1f, density * 0.75f));
        hudPaint.setColor((0x38 << 24) | (pri & 0xFFFFFF));
        c.drawCircle(cx, cy, outerR, hudPaint);

        hudPaint.setStrokeWidth(Math.max(1f, density * 0.9f));
        hudPaint.setColor((0x66 << 24) | (pri & 0xFFFFFF));
        c.drawLines(hudOuterTicks, hudPaint);

        hudPaint.setStrokeWidth(Math.max(1f, density * 1.1f));
        hudPaint.setColor((0x88 << 24) | (hi & 0xFFFFFF));
        c.drawCircle(cx, cy, innerR, hudPaint);

        hudPaint.setStrokeWidth(Math.max(1.5f, density * 1.6f));
        hudPaint.setColor((0xCC << 24) | (hi & 0xFFFFFF));
        c.drawLines(hudCardinals, hudPaint);
    }

    /** Cached radial gradient (slot 0 = halo, slot 1 = core); rebuilds only on >0.5px geometry or colour change. */
    private Shader radialCached(int slot, float cx, float cy, float r, int c0, int c1, float[] stops) {
        if (radialShaders[slot] == null
                || Math.abs(cx - radialCx[slot]) > SHADER_EPS
                || Math.abs(cy - radialCy[slot]) > SHADER_EPS
                || Math.abs(r - radialR[slot]) > SHADER_EPS
                || c0 != radialC0[slot]
                || c1 != radialC1[slot]) {
            radialCx[slot] = cx;
            radialCy[slot] = cy;
            radialR[slot] = r;
            radialC0[slot] = c0;
            radialC1[slot] = c1;
            radialColors[0] = c0;
            radialColors[1] = c1;
            radialColors[2] = Color.TRANSPARENT;
            radialShaders[slot] = new RadialGradient(cx, cy, r, radialColors, stops, Shader.TileMode.CLAMP);
        }
        return radialShaders[slot];
    }

    /** Cached horizontal fade (slots 0..5 = 3 ribbons x fill/stroke); rebuilds only on >0.5px geometry or colour change. */
    private Shader fadeCached(int slot, float cx, float span, int color) {
        if (fadeShaders[slot] == null
                || Math.abs(cx - fadeCx[slot]) > SHADER_EPS
                || Math.abs(span - fadeSpan[slot]) > SHADER_EPS
                || color != fadeColor[slot]) {
            fadeCx[slot] = cx;
            fadeSpan[slot] = span;
            fadeColor[slot] = color;
            int clear = color & 0x00FFFFFF;
            fadeColors[0] = clear;
            fadeColors[1] = color;
            fadeColors[2] = color;
            fadeColors[3] = clear;
            fadeShaders[slot] = new LinearGradient(cx - span, 0, cx + span, 0, fadeColors, FADE_STOPS, Shader.TileMode.CLAMP);
        }
        return fadeShaders[slot];
    }

    // ---- colour helpers ---------------------------------------------------------------------------
    private int tri(float m, float depth) {
        float[] a, bb; float f;
        if (m < 0.5f) { a = dcol[0]; bb = dcol[1]; f = m * 2f; } else { a = dcol[1]; bb = dcol[2]; f = (m - 0.5f) * 2f; }
        f = f * f * (3 - 2 * f);
        float lift = 0.25f * depth * depth;                      // front particles catch the light
        return Color.rgb(clamp((a[0] + (bb[0] - a[0]) * f) * (1 - lift) + 255 * lift),
                clamp((a[1] + (bb[1] - a[1]) * f) * (1 - lift) + 255 * lift),
                clamp((a[2] + (bb[2] - a[2]) * f) * (1 - lift) + 255 * lift));
    }
    private static int mixWhite(float[] c, float f) { return Color.rgb(clamp(c[0] + (255 - c[0]) * f), clamp(c[1] + (255 - c[1]) * f), clamp(c[2] + (255 - c[2]) * f)); }
    private static int argb(float a, float[] c) { return Color.argb(clamp(a * 255), clamp(c[0]), clamp(c[1]), clamp(c[2])); }
    private static int argb(float a, int rgb) { return (clamp(a * 255) << 24) | (rgb & 0xFFFFFF); }
    private static int clamp(float v) { return v < 0 ? 0 : v > 255 ? 255 : Math.round(v); }
    private static void setRgb(float[] o, int c) { o[0] = Color.red(c); o[1] = Color.green(c); o[2] = Color.blue(c); }
    private static void lerpRgb(float[] o, int c, float f) { o[0] += (Color.red(c) - o[0]) * f; o[1] += (Color.green(c) - o[1]) * f; o[2] += (Color.blue(c) - o[2]) * f; }
}
