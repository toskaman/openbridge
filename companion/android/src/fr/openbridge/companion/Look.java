package fr.openbridge.companion;

import android.app.Activity;
import android.content.Context;
import android.content.res.ColorStateList;
import android.graphics.Typeface;
import android.graphics.drawable.Drawable;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.LayerDrawable;
import android.graphics.drawable.StateListDrawable;
import android.text.SpannableString;
import android.text.Spanned;
import android.text.style.ForegroundColorSpan;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.Window;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import java.util.Locale;

/** The Companion's editorial look for the secondary pages (Glasses, Settings, Devices, Sensors, AI):
 *  8pt spacing grid, tonal bg-derived surfaces, 1dp hairlines, 3-tier button hierarchy,
 *  and an angular tactical HUD grammar when the Aegis theme is active. */
final class Look {
    // Mutable palette: Themes.apply() refreshes it from Settings > Appearance (defaults = Nebula).
    static int BG_TOP = 0xFF0D111A, BG_BOTTOM = 0xFF141B29,
            GLASS = 0xFF171E2E, GLASS_LINE = 0xFF27324A,
            TEXT = 0xFFECEFF6, MUTED = 0xFF9AA6BF, FAINT = 0xFF808CA4,
            CYAN = 0xFF7AA2F7, VIOLET = 0xFF567FD6, MAGENTA = 0xFF567FD6,
            OK = 0xFF5AC494, WARN = 0xFFE5AE58, INK = 0xFF0B101A,
            ERR = 0xFFEB7475;
    static int BTN_FILL = 0xFF1C2538, BTN_FILL_OFF = 0xFF131926;
    static int BTN_RADIUS = 26;
    static boolean LIGHT;
    static boolean HUD;

    private Look() { }

    static void apply(Context c) { Themes.apply(c); }

    static int dp(Context c, float v) {
        return Math.round(TypedValue.applyDimension(
                TypedValue.COMPLEX_UNIT_DIP, v, c.getResources().getDisplayMetrics()));
    }

    /** Wide tablet (landscape 2-pane layouts) vs phone (single column, byte-identical to before). */
    static boolean wide(Context c) {
        return c.getResources().getConfiguration().smallestScreenWidthDp >= 600;
    }

    /** Full-screen page: subtle vertical depth, scrolling column on 8pt grid, editorial/HUD header. */
    static LinearLayout page(Activity a, String title, String subtitle) {
        Themes.Theme th = Themes.apply(a);
        if (a.getActionBar() != null) a.getActionBar().hide();
        styleSystemBars(a.getWindow());

        ScrollView sv = new ScrollView(a);
        sv.setFillViewport(true);
        sv.setOverScrollMode(View.OVER_SCROLL_IF_CONTENT_SCROLLS);
        GradientDrawable bgGrad = new GradientDrawable(
                GradientDrawable.Orientation.TOP_BOTTOM,
                new int[]{BG_TOP, th.bgMid, BG_BOTTOM});
        if (HUD) {
            sv.setBackground(new LayerDrawable(new Drawable[]{
                    bgGrad,
                    HudFrame.blueprintGrid(a, CYAN, 56)
            }));
        } else {
            sv.setBackground(bgGrad);
        }

        LinearLayout col = new LinearLayout(a);
        col.setOrientation(LinearLayout.VERTICAL);
        int side = dp(a, 16);
        col.setPadding(side, dp(a, 24), side, dp(a, 32));
        if (wide(a)) {
            // Center the column at a readable max width; the gradient/grid background stays full-bleed.
            int maxW = Math.min(a.getResources().getDisplayMetrics().widthPixels - side * 2, dp(a, 840));
            LinearLayout center = new LinearLayout(a);
            center.setOrientation(LinearLayout.HORIZONTAL);
            center.setGravity(Gravity.CENTER_HORIZONTAL);
            center.addView(col, new LinearLayout.LayoutParams(maxW, ViewGroup.LayoutParams.WRAP_CONTENT));
            sv.addView(center);
        } else {
            sv.addView(col);
        }
        a.setContentView(sv);

        boolean hasSub = subtitle != null && !subtitle.isEmpty();
        if (HUD) {
            String safeTitle = (title != null) ? title.toUpperCase(Locale.ROOT) : "";
            TextView t = text(a, safeTitle, 22, false, TEXT);
            t.setTypeface(Typeface.MONOSPACE, Typeface.BOLD);
            t.setLetterSpacing(0.08f);
            if (!hasSub) {
                t.setPadding(0, 0, 0, dp(a, 10));
                t.setBackground(HudFrame.sectionRule(a, GLASS_LINE, CYAN));
            }
            LinearLayout.LayoutParams tlp = new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            if (!hasSub) tlp.bottomMargin = dp(a, 16);
            col.addView(t, tlp);

            if (hasSub) {
                TextView s = text(a, subtitle, 12, false, MUTED);
                s.setTypeface(Typeface.MONOSPACE, Typeface.NORMAL);
                s.setLetterSpacing(0.03f);
                s.setPadding(0, dp(a, 4), 0, dp(a, 10));
                s.setBackground(HudFrame.sectionRule(a, GLASS_LINE, CYAN));
                LinearLayout.LayoutParams slp = new LinearLayout.LayoutParams(
                        ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
                slp.bottomMargin = dp(a, 16);
                col.addView(s, slp);
            }
        } else {
            TextView t = text(a, title, 26, true, TEXT);
            t.setLetterSpacing(-0.02f);
            if (!hasSub) t.setPadding(0, 0, 0, dp(a, 16));
            col.addView(t);

            if (hasSub) {
                TextView s = text(a, subtitle, 14, false, MUTED);
                s.setPadding(0, dp(a, 4), 0, dp(a, 16));
                col.addView(s);
            }
        }
        a.getWindow().setBackgroundDrawable(null);
        return col;
    }

    /** Editorial card (or angular bracketed HUD frame when Aegis is active). */
    static LinearLayout card(Context c) {
        LinearLayout l = new LinearLayout(c);
        l.setOrientation(LinearLayout.VERTICAL);
        int pad = dp(c, 16);
        if (HUD) {
            l.setPadding(pad, dp(c, 18), pad, pad);
            l.setBackground(HudFrame.card(c, GLASS, GLASS_LINE, CYAN));
            return l;
        }
        l.setPadding(pad, pad, pad, pad);
        int cardRadius = BTN_RADIUS <= 4 ? 8 : 16;
        l.setBackground(round(c, GLASS, GLASS_LINE, cardRadius));
        return l;
    }

    /** Adds `v` to `parent` with a vertical gap above it. */
    static <V extends View> V add(LinearLayout parent, V v, int gapDp) {
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        lp.topMargin = dp(parent.getContext(), gapDp);
        parent.addView(v, lp);
        return v;
    }

    /** Micro-caps section label (in HUD mode: monospace '// LABEL' with a bottom hairline rule). */
    static TextView section(Context c, String s) {
        if (HUD) {
            String upper = (s != null) ? s.toUpperCase(Locale.ROOT) : "";
            String full = "// " + upper;
            SpannableString styled = new SpannableString(full);
            styled.setSpan(new ForegroundColorSpan(CYAN), 0, 3, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
            styled.setSpan(new ForegroundColorSpan(MUTED), 3, full.length(), Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
            TextView t = text(c, "", 11, false, MUTED);
            t.setText(styled);
            t.setTypeface(Typeface.MONOSPACE, Typeface.BOLD);
            t.setLetterSpacing(0.14f);
            t.setPadding(0, dp(c, 2), 0, dp(c, 6));
            t.setBackground(HudFrame.sectionRule(c, GLASS_LINE, CYAN));
            return t;
        }
        TextView t = text(c, s.toUpperCase(Locale.ROOT), 11, true, MUTED);
        t.setLetterSpacing(0.16f);
        t.setPadding(0, 0, 0, dp(c, 8));
        return t;
    }

    static TextView text(Context c, String s, int sp, boolean bold, int color) {
        TextView t = new TextView(c);
        t.setText(s);
        t.setTextSize(TypedValue.COMPLEX_UNIT_SP, sp);
        t.setTextColor(color);
        t.setLineSpacing(0f, 1.25f);
        if (bold) t.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        return t;
    }

    /**
     * Button (levels 1 & 2):
     * - primary = true: confident solid accent fill with contrast-checked ink.
     * - primary = false: hairline button on tonal BTN_FILL surface with subtle accent-tinted 1dp stroke.
     */
    static Button button(Context c, String s, int accent, boolean primary) {
        if (HUD) return hudButton(c, s, accent, primary);

        Button b = baseButton(c);
        b.setText(s);
        int r = BTN_RADIUS;
        int solidAccent = (accent != 0) ? (0xFF000000 | accent) : CYAN;
        boolean neutral = (accent == 0 || accent == MUTED || accent == FAINT);

        int enabledText;
        GradientDrawable idle;
        GradientDrawable pressed;
        GradientDrawable focused;

        if (primary) {
            enabledText = inkFor(solidAccent);
            int pressFill = mix(solidAccent, LIGHT ? TEXT : BG_TOP, 0.18f);
            int focusFill = mix(solidAccent, LIGHT ? TEXT : BG_TOP, 0.14f);
            idle = round(c, solidAccent, solidAccent, r);
            pressed = round(c, pressFill, pressFill, r);
            focused = stroke(c, focusFill, TEXT, r, 1.5f);
        } else {
            enabledText = TEXT;
            int idleLine = neutral ? GLASS_LINE : mix(GLASS_LINE, solidAccent, LIGHT ? 0.36f : 0.44f);
            int pressTarget = neutral ? TEXT : solidAccent;
            int pressFill = mix(BTN_FILL, pressTarget, LIGHT ? 0.10f : 0.14f);
            int pressLine = mix(GLASS_LINE, pressTarget, 0.68f);
            int ringSource = neutral ? CYAN : solidAccent;
            int ringColor = LIGHT ? ringSource : mix(ringSource, TEXT, 0.20f);
            int focusFill = mix(BTN_FILL, ringColor, 0.10f);
            idle = round(c, BTN_FILL, idleLine, r);
            pressed = round(c, pressFill, pressLine, r);
            focused = stroke(c, focusFill, ringColor, r, 1.5f);
        }

        b.setTextColor(buttonTextColors(enabledText));
        b.setBackground(states(c, idle, pressed, focused, r));
        return b;
    }

    /** Level 3 — On / off toggle row: keeps On/Off labels and updates both copy and surface on toggle. */
    static Button toggle(Context c, String label, boolean on) {
        Button b = baseButton(c);
        if (HUD) {
            b.setTypeface(Typeface.MONOSPACE, Typeface.NORMAL);
            b.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
            b.setLetterSpacing(0.03f);
        }
        b.setGravity(Gravity.CENTER_VERTICAL | Gravity.START);
        b.setPadding(dp(c, 16), dp(c, 12), dp(c, 16), dp(c, 12));
        setToggle(b, label, on);
        return b;
    }

    static void setToggle(Button b, String label, boolean on) {
        String safeLabel = (label != null) ? label : "";
        String state = (on ? L.t("On") : L.t("Off")).replace(' ', '\u00a0');
        String indicator = HUD
                ? (on ? ("[\u25a0\u00a0" + state.toUpperCase(Locale.ROOT) + "]")
                      : ("[\u25a1\u00a0" + state.toUpperCase(Locale.ROOT) + "]"))
                : (on ? ("\u25cf\u00a0" + state) : ("\u25cb\u00a0" + state));
        String full = safeLabel + "   " + indicator;
        SpannableString styled = new SpannableString(full);
        int split = safeLabel.length();
        styled.setSpan(new ForegroundColorSpan(on ? TEXT : MUTED), 0, split, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
        styled.setSpan(new ForegroundColorSpan(on ? OK : MUTED), split, full.length(), Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
        b.setText(styled);
        b.setTextColor(buttonTextColors(on ? TEXT : MUTED));
        b.setBackground(HUD ? hudToggleBackground(b.getContext(), on) : toggleBackground(b.getContext(), on));
        b.setTag(on);
        b.setContentDescription(safeLabel + ", " + L.t(on ? "On" : "Off"));
    }

    /** Dialog builder matching the active theme (pale dialogs on Arctic, dark elsewhere). */
    static android.app.AlertDialog.Builder dialog(Context c) {
        return new android.app.AlertDialog.Builder(c, LIGHT
                ? android.R.style.Theme_DeviceDefault_Light_Dialog_Alert
                : android.R.style.Theme_DeviceDefault_Dialog_Alert);
    }

    /** TimePickerDialog theme matching the active theme. */
    static int pickerTheme() {
        return LIGHT ? android.R.style.Theme_DeviceDefault_Light_Dialog_Alert
                : android.R.style.Theme_DeviceDefault_Dialog_Alert;
    }

    /** Row of equal-width buttons separated by an 8dp gap (framed in a HUD rail when Aegis is active). */
    static LinearLayout row(Context c, Button... bs) {
        LinearLayout r = new LinearLayout(c);
        r.setOrientation(LinearLayout.HORIZONTAL);
        if (HUD) {
            int pad = dp(c, 4);
            r.setPadding(pad, pad, pad, pad);
            r.setBackground(HudFrame.row(c, BTN_FILL_OFF, GLASS_LINE, mix(GLASS_LINE, CYAN, 0.42f)));
        }
        int gap = dp(c, HUD ? 6 : 8);
        for (int i = 0; i < bs.length; i++) {
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                    0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
            if (i > 0) lp.leftMargin = gap;
            r.addView(bs[i], lp);
        }
        return r;
    }

    /** Rounded surface with a crisp 1dp hairline border. */
    static GradientDrawable round(Context c, int fill, int strokeColor, int radiusDp) {
        return stroke(c, fill, strokeColor, radiusDp, 1f);
    }

    /** Retained for caller compatibility; uses BTN_RADIUS without neon defaults. */
    static GradientDrawable gradient(Context c, int a, int b) {
        GradientDrawable d = new GradientDrawable(GradientDrawable.Orientation.LEFT_RIGHT, new int[]{a, b});
        d.setCornerRadius(dp(c, BTN_RADIUS));
        return d;
    }

    static GradientDrawable stroke(Context c, int fill, int strokeColor, int radiusDp, float strokeDp) {
        GradientDrawable d = new GradientDrawable();
        d.setColor(fill);
        d.setCornerRadius(dp(c, radiusDp));
        d.setStroke(Math.max(1, dp(c, strokeDp)), strokeColor);
        return d;
    }

    /** Linear RGB blend between two opaque colors (t in [0, 1]). */
    static int mix(int a, int b, float t) {
        float f = Math.max(0f, Math.min(1f, t));
        int ar = (a >> 16) & 0xFF, ag = (a >> 8) & 0xFF, ab = a & 0xFF;
        int br = (b >> 16) & 0xFF, bg = (b >> 8) & 0xFF, bb = b & 0xFF;
        int r = Math.round(ar + (br - ar) * f);
        int g = Math.round(ag + (bg - ag) * f);
        int bl = Math.round(ab + (bb - ab) * f);
        return 0xFF000000 | (r << 16) | (g << 8) | bl;
    }

    /** Picks INK or TEXT for whichever yields higher WCAG contrast on `bg`. */
    static int inkFor(int bg) {
        double bgLum = luminance(bg);
        return contrast(bgLum, luminance(INK)) >= contrast(bgLum, luminance(TEXT)) ? INK : TEXT;
    }

    private static Button baseButton(Context c) {
        Button b = new Button(c);
        b.setAllCaps(false);
        b.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
        b.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        b.setLetterSpacing(0.01f);
        int minH = dp(c, 48);
        b.setMinHeight(minH);
        b.setMinimumHeight(minH);
        b.setPadding(dp(c, 16), dp(c, 12), dp(c, 16), dp(c, 12));
        b.setStateListAnimator(null);
        b.setElevation(0f);
        return b;
    }

    private static Button hudButton(Context c, String s, int accent, boolean primary) {
        Button b = baseButton(c);
        b.setAllCaps(true);
        b.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
        b.setTypeface(Typeface.MONOSPACE, Typeface.BOLD);
        b.setLetterSpacing(0.06f);
        b.setText(s);

        int solidAccent = (accent != 0) ? (0xFF000000 | accent) : CYAN;
        boolean neutral = (accent == 0 || accent == MUTED || accent == FAINT);

        int enabledText;
        Drawable idle;
        Drawable pressed;
        Drawable focused;
        Drawable disabled = HudFrame.button(c, BTN_FILL_OFF, GLASS_LINE, GLASS_LINE, false);

        if (primary) {
            enabledText = inkFor(solidAccent);
            int pressFill = mix(solidAccent, BG_TOP, 0.20f);
            int focusFill = mix(solidAccent, BG_TOP, 0.12f);
            idle = HudFrame.button(c, solidAccent, solidAccent, mix(solidAccent, TEXT, 0.35f), false);
            pressed = HudFrame.button(c, pressFill, TEXT, TEXT, false);
            focused = HudFrame.button(c, focusFill, TEXT, TEXT, true);
        } else {
            enabledText = TEXT;
            int bracketAccent = neutral ? CYAN : solidAccent;
            int idleLine = neutral ? GLASS_LINE : mix(GLASS_LINE, solidAccent, 0.45f);
            int idleBracket = mix(idleLine, bracketAccent, 0.65f);
            int pressFill = mix(BTN_FILL, bracketAccent, 0.16f);
            int focusFill = mix(BTN_FILL, bracketAccent, 0.12f);
            int focusBracket = mix(bracketAccent, TEXT, 0.35f);
            idle = HudFrame.button(c, BTN_FILL, idleLine, idleBracket, false);
            pressed = HudFrame.button(c, pressFill, bracketAccent, TEXT, false);
            focused = HudFrame.button(c, focusFill, bracketAccent, focusBracket, true);
        }

        b.setTextColor(buttonTextColors(enabledText));
        b.setBackground(hudStates(idle, pressed, focused, disabled));
        return b;
    }

    private static StateListDrawable hudToggleBackground(Context c, boolean on) {
        Drawable idle;
        Drawable pressed;
        Drawable focused;
        Drawable disabled = HudFrame.button(c, BTN_FILL_OFF, GLASS_LINE, GLASS_LINE, false);

        if (on) {
            int idleFill = mix(BTN_FILL, OK, 0.10f);
            int idleLine = mix(GLASS_LINE, OK, 0.48f);
            int pressFill = mix(idleFill, OK, 0.14f);
            int focusFill = mix(idleFill, OK, 0.12f);
            idle = HudFrame.button(c, idleFill, idleLine, OK, false);
            pressed = HudFrame.button(c, pressFill, OK, TEXT, false);
            focused = HudFrame.button(c, focusFill, OK, mix(OK, TEXT, 0.35f), true);
        } else {
            int idleBracket = mix(GLASS_LINE, MUTED, 0.45f);
            int focusFill = mix(BTN_FILL, CYAN, 0.10f);
            idle = HudFrame.button(c, BTN_FILL_OFF, GLASS_LINE, idleBracket, false);
            pressed = HudFrame.button(c, BTN_FILL, mix(GLASS_LINE, CYAN, 0.55f), CYAN, false);
            focused = HudFrame.button(c, focusFill, CYAN, mix(CYAN, TEXT, 0.30f), true);
        }
        return hudStates(idle, pressed, focused, disabled);
    }

    private static StateListDrawable toggleBackground(Context c, boolean on) {
        int r = BTN_RADIUS;
        int idleFill;
        int idleLine;
        int pressFill;
        int pressLine;
        int ringColor;

        if (on) {
            int base = LIGHT ? GLASS : BTN_FILL;
            idleFill = mix(base, OK, LIGHT ? 0.06f : 0.08f);
            idleLine = mix(GLASS_LINE, OK, LIGHT ? 0.42f : 0.45f);
            pressFill = mix(idleFill, OK, 0.14f);
            pressLine = mix(GLASS_LINE, OK, 0.72f);
            ringColor = LIGHT ? OK : mix(OK, TEXT, 0.22f);
        } else {
            idleFill = BTN_FILL_OFF;
            idleLine = GLASS_LINE;
            pressFill = BTN_FILL;
            pressLine = mix(GLASS_LINE, CYAN, 0.45f);
            ringColor = LIGHT ? CYAN : mix(CYAN, TEXT, 0.22f);
        }

        GradientDrawable idle = round(c, idleFill, idleLine, r);
        GradientDrawable pressed = round(c, pressFill, pressLine, r);
        GradientDrawable focused = stroke(c, mix(idleFill, ringColor, 0.10f), ringColor, r, 1.5f);
        return states(c, idle, pressed, focused, r);
    }

    private static StateListDrawable states(Context c, GradientDrawable idle,
                                            GradientDrawable pressed, GradientDrawable focused, int radiusDp) {
        StateListDrawable st = new StateListDrawable();
        st.addState(new int[]{android.R.attr.state_pressed}, pressed);
        st.addState(new int[]{android.R.attr.state_focused}, focused);
        st.addState(new int[]{-android.R.attr.state_enabled}, round(c, BTN_FILL_OFF, GLASS_LINE, radiusDp));
        st.addState(new int[]{}, idle);
        return st;
    }

    private static StateListDrawable hudStates(Drawable idle, Drawable pressed,
                                               Drawable focused, Drawable disabled) {
        StateListDrawable st = new StateListDrawable();
        st.addState(new int[]{android.R.attr.state_pressed}, pressed);
        st.addState(new int[]{android.R.attr.state_focused}, focused);
        st.addState(new int[]{-android.R.attr.state_enabled}, disabled);
        st.addState(new int[]{}, idle);
        return st;
    }

    private static ColorStateList buttonTextColors(int enabledColor) {
        return new ColorStateList(
                new int[][]{new int[]{-android.R.attr.state_enabled}, new int[]{}},
                new int[]{FAINT, enabledColor});
    }

    @SuppressWarnings("deprecation")
    private static void styleSystemBars(Window w) {
        // API 26 ignores LIGHT_NAVIGATION_BAR: keep a dark nav bar there so icons stay visible on light themes.
        boolean darkNav = LIGHT && android.os.Build.VERSION.SDK_INT < 27;
        w.setStatusBarColor(BG_TOP);
        w.setNavigationBarColor(darkNav ? TEXT : BG_BOTTOM);
        View decor = w.getDecorView();
        int flags = decor.getSystemUiVisibility();
        int lightMask = View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR | View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR;
        decor.setSystemUiVisibility(LIGHT ? (flags | lightMask) : (flags & ~lightMask));
    }

    private static double luminance(int color) {
        double r = linearize(((color >> 16) & 0xFF) / 255.0);
        double g = linearize(((color >> 8) & 0xFF) / 255.0);
        double b = linearize((color & 0xFF) / 255.0);
        return 0.2126 * r + 0.7152 * g + 0.0722 * b;
    }

    private static double linearize(double channel) {
        return channel <= 0.03928 ? channel / 12.92 : Math.pow((channel + 0.055) / 1.055, 2.4);
    }

    private static double contrast(double l1, double l2) {
        double hi = Math.max(l1, l2), lo = Math.min(l1, l2);
        return (hi + 0.05) / (lo + 0.05);
    }
}
