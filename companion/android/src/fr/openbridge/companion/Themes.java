package fr.openbridge.companion;

import android.content.Context;

/**
 * On-device appearance: 9 themes (8 editorial + Aegis tactical HUD) and 3 button shapes, chosen in
 * Settings > Appearance and applied at once (the activity recreates). The PC-driven v3 control theme
 * (accent, light/dark, radius, density) is untouched: this only skins the Companion's own screens.
 */
final class Themes {
    static final String PREFS = "ob_look";

    /** Button shapes. */
    static final int BTN_PILL = 0, BTN_ROUNDED = 1, BTN_SQUARE = 2;

    static final class Theme {
        final String id, name;
        final int bgTop, bgMid, bgBottom, text, muted, faint, accent, accent2, ok, warn, err, ink;
        final int glass, glassLine, btnFill, btnFillOff;
        final boolean light;
        final boolean hud;

        Theme(String id, String name, int bgTop, int bgMid, int bgBottom, int text, int muted, int faint,
              int accent, int accent2, int ok, int warn, int err, int ink,
              int glass, int glassLine, int btnFill, int btnFillOff, boolean light) {
            this(id, name, bgTop, bgMid, bgBottom, text, muted, faint,
                    accent, accent2, ok, warn, err, ink,
                    glass, glassLine, btnFill, btnFillOff, light, false);
        }

        Theme(String id, String name, int bgTop, int bgMid, int bgBottom, int text, int muted, int faint,
              int accent, int accent2, int ok, int warn, int err, int ink,
              int glass, int glassLine, int btnFill, int btnFillOff, boolean light, boolean hud) {
            this.id = id; this.name = name;
            this.bgTop = bgTop; this.bgMid = bgMid; this.bgBottom = bgBottom;
            this.text = text; this.muted = muted; this.faint = faint;
            this.accent = accent; this.accent2 = accent2; this.ok = ok; this.warn = warn; this.err = err; this.ink = ink;
            this.glass = glass; this.glassLine = glassLine; this.btnFill = btnFill; this.btnFillOff = btnFillOff;
            this.light = light;
            this.hud = hud;
        }
    }

    static final Theme[] ALL = {
        // Nebula — calm midnight slate with luminous cornflower accent
        new Theme("nebula", "Nebula",
                0xFF0D111A, 0xFF101520, 0xFF141B29,
                0xFFECEFF6, 0xFF9AA6BF, 0xFF808CA4,
                0xFF7AA2F7, 0xFF567FD6,
                0xFF5AC494, 0xFFE5AE58, 0xFFEB7475, 0xFF0B101A,
                0xFF171E2E, 0xFF27324A,
                0xFF1C2538, 0xFF131926, false),
        // Abyss — true-black OLED with obsidian surfaces and glacial ice accent
        new Theme("abyss", "Abyss",
                0xFF000000, 0xFF000000, 0xFF07090D,
                0xFFF2F5F9, 0xFF96A0B0, 0xFF767F8F,
                0xFF8CC8E8, 0xFF5E9AB8,
                0xFF5CC698, 0xFFE2AE5C, 0xFFEA7878, 0xFF040609,
                0xFF0E1116, 0xFF232934,
                0xFF151A22, 0xFF0A0C10, false),
        // Arctic — warm rag paper light surface with deep petrol ink
        new Theme("arctic", "Arctic",
                0xFFF7F4ED, 0xFFF3EFE6, 0xFFECE6DA,
                0xFF1B1E23, 0xFF52565E, 0xFF62666D,
                0xFF1F4E5F, 0xFF346B7E,
                0xFF176045, 0xFF945610, 0xFFB03636, 0xFFFAF8F4,
                0xFFFCFBF8, 0xFFD8D1C4,
                0xFFEAE4D8, 0xFFEFECE3, true),
        // Sunset — warm umber dusk with terracotta ochre accent
        new Theme("sunset", "Sunset",
                0xFF17100E, 0xFF1C1310, 0xFF221613,
                0xFFF5ECE6, 0xFFBDAAA0, 0xFF96847B,
                0xFFE08B60, 0xFFB86843,
                0xFF6BC292, 0xFFEAB35C, 0xFFED7A70, 0xFF170E0B,
                0xFF251A16, 0xFF3F2D27,
                0xFF2E201B, 0xFF1E1512, false),
        // Forest — deep pine green with aged brushed brass accent
        new Theme("forest", "Forest",
                0xFF0B1410, 0xFF0F1A15, 0xFF13211B,
                0xFFEAF0EC, 0xFF9DB1A6, 0xFF809289,
                0xFFCCA96A, 0xFF9E804B,
                0xFF65C491, 0xFFE2AF5B, 0xFFE67C73, 0xFF0C1410,
                0xFF15241D, 0xFF284035,
                0xFF1C2E26, 0xFF111D17, false),
        // Crimson — deep oxblood leather with muted rose-garnet accent
        new Theme("crimson", "Crimson",
                0xFF160C0E, 0xFF1C1013, 0xFF221317,
                0xFFF5ECEE, 0xFFC0A1A8, 0xFF9C838A,
                0xFFE68391, 0xFFB65968,
                0xFF66C697, 0xFFE5B05E, 0xFFF07E7E, 0xFF160A0D,
                0xFF26161B, 0xFF422730,
                0xFF301C22, 0xFF1D1014, false),
        // Royal — smoked plum velvet with muted satin gold accent
        new Theme("royal", "Royal",
                0xFF120E18, 0xFF17121F, 0xFF1D1627,
                0xFFF1EDF7, 0xFFB2A7C4, 0xFF8C839E,
                0xFFD9B76E, 0xFFAD8E4E,
                0xFF64C498, 0xFFE4B35E, 0xFFEB7B80, 0xFF130E1A,
                0xFF211A2C, 0xFF382D4A,
                0xFF2A2238, 0xFF191422, false),
        // Mono — machined architectural graphite with platinum silver accent
        new Theme("mono", "Mono",
                0xFF111214, 0xFF151619, 0xFF191B1F,
                0xFFF0F1F3, 0xFFA4A8B0, 0xFF858991,
                0xFFD8DCE3, 0xFFA4AAB4,
                0xFF6DC498, 0xFFDFB164, 0xFFE67E7E, 0xFF111214,
                0xFF1D1F23, 0xFF31353C,
                0xFF25282D, 0xFF17181B, false),
        // Aegis — tactical FUI HUD with monochrome phosphor mint-cyan on near-black blue
        new Theme("aegis", "Aegis",
                0xFF020507, 0xFF03080C, 0xFF050D12,
                0xFFE2FAF2, 0xFF7CA89C, 0xFF5D877C,
                0xFF4DF5C0, 0xFF28B890,
                0xFF4DF5C0, 0xFFFFB020, 0xFFFF4D5A, 0xFF02080A,
                0xFF060E13, 0xFF193C38,
                0xFF08141B, 0xFF040A0E, false, true),
    };

    private Themes() { }

    /** Bumped on every theme/shape change; activities snapshot it in onCreate() and recreate() in onResume(). */
    private static int epoch;

    static int epoch() { return epoch; }

    static Theme get(Context c) {
        String id = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getString("theme", "nebula");
        for (Theme t : ALL) if (t.id.equals(id)) return t;
        return ALL[0];
    }

    static void setTheme(Context c, String id) {
        c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putString("theme", id).apply();
        epoch++;
    }

    static int btnStyle(Context c) {
        return c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getInt("btn", BTN_PILL);
    }

    static void setBtnStyle(Context c, int style) {
        c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putInt("btn", style).apply();
        epoch++;
    }

    /** Corner radius in dp for the chosen button shape. */
    static int btnRadius(Context c) {
        switch (btnStyle(c)) {
            case BTN_ROUNDED: return 12;
            case BTN_SQUARE: return 4;
            default: return 26;
        }
    }

    /** Push the saved theme into Look's palette (secondary pages) and return it (main screen fields). */
    static Theme apply(Context c) {
        Theme t = get(c);
        Look.BG_TOP = t.bgTop; Look.BG_BOTTOM = t.bgBottom;
        Look.GLASS = t.glass; Look.GLASS_LINE = t.glassLine;
        Look.TEXT = t.text; Look.MUTED = t.muted; Look.FAINT = t.faint;
        Look.CYAN = t.accent; Look.VIOLET = t.accent2; Look.MAGENTA = t.accent2;
        Look.OK = t.ok; Look.WARN = t.warn; Look.INK = t.ink; Look.ERR = t.err;
        Look.LIGHT = t.light; Look.HUD = t.hud;
        Look.BTN_FILL = t.btnFill; Look.BTN_FILL_OFF = t.btnFillOff;
        Look.BTN_RADIUS = btnRadius(c);
        return t;
    }
}
