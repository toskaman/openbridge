package fr.openbridge.companion;

import android.app.Activity;
import android.app.AlertDialog;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.Drawable;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.StateListDrawable;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.EditText;
import android.widget.HorizontalScrollView;
import android.widget.LinearLayout;
import android.widget.SeekBar;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.List;

/**
 * Layout v3 custom controls on a Companion screen (phone, Android TV, Wear OS): pages as tabs, sections, a grid of
 * 1-3 columns, icons, colors, full-width controls, switches and sliders, themed by the PC (accent, background,
 * corner radius, density). Every action keeps the "hold to send" rule of plain controls: a tap never sends.
 *
 * On-device editor (when the PC allows it): tap Edit, then tap a control to move, restyle or remove it, add one from
 * the palette the PC sent, generate a layout from the devices, or change the columns. Each edit goes to the PC as a
 * typed command; the PC checks it, saves it in the screen's profile and sends the new layout back.
 */
final class CustomControls {
    interface Host {
        /** Queue one press (value: switch 0/1 or slider position, else null). Returns the status text. */
        String press(String controlId, String label, String gesture, JSONObject touch, Integer value);
        boolean busy(String controlId);
        void edit(JSONObject op);
        void message(String text);
    }

    private static final int TEXT = Color.rgb(236, 240, 255), MUTED = Color.rgb(138, 148, 182), INK = Color.rgb(13, 19, 48);

    /** PC theme background, defaulting to the device theme (the host card follows it: Arctic's is light). */
    private static String bg(JSONObject theme) {
        return theme.has("background") ? theme.optString("background", "dark") : (Look.LIGHT ? "light" : "dark");
    }

    /** Text drawn on top of control fills: device ink on Arctic, PC contract otherwise. */
    private static int ink(JSONObject theme) {
        if (!"light".equals(bg(theme))) return TEXT;
        return Look.LIGHT ? Look.TEXT : INK;
    }

    /** Secondary text on the host card (labels, hints): device muted on Arctic. */
    private static int cardMuted() {
        return Look.LIGHT ? Look.MUTED : MUTED;
    }

    private final Activity a;
    private final boolean tv, watch;
    private final Host host;
    private String page;
    private boolean editing;
    private final java.util.Map<String, Integer> sliderDraft = new java.util.HashMap<>();
    private LinearLayout box;
    private JSONArray controls = new JSONArray(), palette = new JSONArray();
    private JSONObject layout = new JSONObject();
    private boolean editable;

    CustomControls(Activity a, boolean tv, boolean watch, Host host) { this.a = a; this.tv = tv; this.watch = watch; this.host = host; }

    static int color(String name, int fallback) {
        switch (name == null ? "" : name) {
            case "cyan": return Color.rgb(56, 219, 205);
            case "violet": return Color.rgb(139, 124, 246);
            case "green": return Color.rgb(52, 211, 153);
            case "amber": return Color.rgb(251, 191, 36);
            case "red": return Color.rgb(248, 113, 113);
            case "blue": return Color.rgb(96, 165, 250);
            case "grey": return Color.rgb(148, 163, 184);
            default: return fallback;
        }
    }

    void render(LinearLayout box, JSONArray controls, JSONObject layout, JSONArray palette, boolean editable) {
        this.box = box; this.controls = controls; this.layout = layout == null ? new JSONObject() : layout;
        this.palette = palette == null ? new JSONArray() : palette; this.editable = editable;
        if (!editable) editing = false;
        redraw();
    }

    void redraw() {
        if (box == null) return;
        box.removeAllViews();
        JSONObject theme = layout.optJSONObject("theme"); if (theme == null) theme = new JSONObject();
        int accent = color(theme.optString("accent", "cyan"), color("cyan", 0));
        int cols = watch ? 1 : Math.max(1, Math.min(3, layout.optInt("columns", tv ? 3 : 1)));
        if (editable) box.addView(editBar(accent));
        // pages (tabs)
        LinkedHashSet<String> pages = new LinkedHashSet<>();
        for (int i = 0; i < controls.length(); i++) { JSONObject c = controls.optJSONObject(i); if (c != null) pages.add(c.optString("page", "")); }
        if (page == null || !pages.contains(page)) page = pages.isEmpty() ? "" : pages.iterator().next();
        if (pages.size() > 1) box.addView(tabs(new ArrayList<>(pages), accent));
        // sections and grid
        String section = null; LinearLayout row = null; int inRow = 0;
        for (int i = 0; i < controls.length(); i++) {
            JSONObject c = controls.optJSONObject(i);
            if (c == null || !page.equals(c.optString("page", ""))) continue;
            String sec = c.optString("section", "");
            if (!sec.isEmpty() && !sec.equals(section)) {
                TextView h = text(sec.toUpperCase(java.util.Locale.ROOT), watch ? 11 : 12, true,
                        Look.LIGHT ? Look.mix(accent, Look.TEXT, 0.4f) : accent);
                h.setLetterSpacing(0.12f); h.setPadding(dp(4), dp(10), dp(4), dp(4)); if (watch) h.setGravity(Gravity.CENTER);
                box.addView(h); row = null; inRow = 0;
            }
            section = sec;
            String kind = c.optString("kind", "button");
            boolean full = cols == 1 || "wide".equals(c.optString("size")) || "slider".equals(kind) || "label".equals(kind) || "status".equals(kind);
            View v = control(c, i, theme, accent);
            if (full) {
                LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
                lp.setMargins(0, dp(3), 0, dp(3)); box.addView(v, lp); row = null; inRow = 0; continue;
            }
            if (row == null || inRow >= cols) {
                row = new LinearLayout(a); row.setOrientation(LinearLayout.HORIZONTAL); row.setWeightSum(cols); inRow = 0;
                box.addView(row, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
            }
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
            lp.setMargins(dp(3), dp(3), dp(3), dp(3)); row.addView(v, lp); inRow++;
        }
        if (controls.length() == 0) box.addView(text(editing ? L.t("Tap Add to put your first control here.") : L.t("No controls yet."), 13, false, cardMuted()));
    }

    // ---------- pieces ----------
    private View editBar(int accent) {
        LinearLayout bar = new LinearLayout(a); bar.setOrientation(watch ? LinearLayout.VERTICAL : LinearLayout.HORIZONTAL);
        bar.setGravity(Gravity.CENTER_VERTICAL); bar.setPadding(0, 0, 0, dp(6));
        Button edit = chip(editing ? L.t("Done") : L.t("Edit"), editing, accent);
        edit.setOnClickListener(v -> { editing = !editing; host.message(editing ? L.t("Edit mode: tap a control to change it") : L.t("Edit mode off")); redraw(); });
        bar.addView(edit);
        if (editing) {
            Button add = chip(L.t("Add"), false, accent); add.setOnClickListener(v -> addDialog()); bar.addView(add);
            Button gen = chip(L.t("Generate"), false, accent); gen.setOnClickListener(v -> Look.dialog(a)
                    .setTitle(L.t("Generate from my devices"))
                    .setMessage(L.t("Replace this screen with a layout made from the devices your PC found? You can edit it afterwards."))
                    .setNegativeButton(L.t("Cancel"), null)
                    .setPositiveButton(L.t("Generate"), (d, w) -> op("generate")).show());
            bar.addView(gen);
            if (!watch) { Button col = chip(L.t("Columns"), false, accent); col.setOnClickListener(v -> pick(L.t("Columns"), new String[]{"1", "2", "3"}, i -> {
                try { host.edit(new JSONObject().put("op", "columns").put("n", i + 1)); } catch (Exception ignored) { } })); bar.addView(col); }
        }
        if (watch) return bar;
        HorizontalScrollView sc = new HorizontalScrollView(a); sc.setHorizontalScrollBarEnabled(false); sc.addView(bar);
        return sc;
    }

    private View tabs(List<String> pages, int accent) {
        LinearLayout row = new LinearLayout(a); row.setOrientation(LinearLayout.HORIZONTAL); row.setPadding(0, dp(2), 0, dp(6));
        for (String pg : pages) {
            Button t = chip(pg.isEmpty() ? L.t("Main") : pg, pg.equals(page), accent);
            t.setOnClickListener(v -> { page = pg; redraw(); });
            row.addView(t);
        }
        HorizontalScrollView sc = new HorizontalScrollView(a); sc.setHorizontalScrollBarEnabled(false); sc.addView(row);
        return sc;
    }

    private View control(JSONObject c, int index, JSONObject theme, int accent) {
        String id = c.optString("control_id"), label = c.optString("label"), kind = c.optString("kind", "button");
        int col = color(c.optString("color", ""), accent);
        if ("label".equals(kind)) { TextView t = text(label, 13, true, cardMuted()); t.setPadding(dp(4), dp(4), 0, dp(2)); return t; }
        if ("status".equals(kind)) {
            String v = c.optString("value", "");
            int doneCol = Look.LIGHT ? Look.OK : Color.rgb(105, 240, 174);
            TextView t = text(label + "  ·  " + (v.isEmpty() ? L.t("no result yet") : v), 13, false, v.startsWith("done") ? doneCol : cardMuted());
            t.setPadding(dp(4), dp(2), 0, dp(2)); t.setFocusable(true); return t;
        }
        if ("slider".equals(kind)) return slider(c, index, theme, col);
        boolean busy = host.busy(id);
        Button b = new Button(a); b.setAllCaps(false); b.setStateListAnimator(null); b.setFocusable(true);
        b.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        b.setTextSize(TypedValue.COMPLEX_UNIT_SP, size(theme, 15));
        b.setMinHeight(dp(height(theme))); b.setMinimumHeight(dp(height(theme)));
        b.setPadding(dp(12), 0, dp(12), 0); b.setCompoundDrawablePadding(dp(8));
        b.setTextColor(ink(theme));
        boolean on = c.optBoolean("state", false);
        b.setText(busy ? L.t("Sending…") : label); b.setEnabled(!busy || editing);
        b.setGravity(Gravity.CENTER);
        ControlIcon icon = c.has("icon") ? new ControlIcon(c.optString("icon"), col, dp(20)) : null;
        PillIcon sw = "toggle".equals(kind) ? PillIcon.toggle(on, col, dp(1)) : null;
        b.setCompoundDrawablesRelativeWithIntrinsicBounds(icon, null, sw, null);
        b.setBackground(states(theme, col, on && "toggle".equals(kind)));
        if (editing) { b.setOnClickListener(v -> editDialog(c, index)); return b; }
        final JSONObject[] down = new JSONObject[1];
        b.setOnTouchListener((v, e) -> {
            if (e.getActionMasked() == MotionEvent.ACTION_DOWN) {
                try { down[0] = new JSONObject().put("tool", e.getToolType(0)).put("pressure", Math.round(e.getPressure() * 100) / 100.0)
                        .put("size", Math.round(e.getSize() * 100) / 100.0).put("down_ms", 0).put("t", e.getEventTime()); } catch (Exception ignored) { }
            }
            return false;
        });
        b.setOnClickListener(v -> host.message("confirm".equals(kind) ? L.t("Hold, then confirm") : L.t("Hold the control to send")));
        b.setOnLongClickListener(v -> {
            JSONObject touch = down[0]; down[0] = null;
            try { if (touch != null) { touch.put("down_ms", android.os.SystemClock.uptimeMillis() - touch.getLong("t")); touch.remove("t"); } } catch (Exception ignored) { }
            String gesture = touch == null ? "key" : "long_press";
            if ("confirm".equals(kind)) {
                Look.dialog(a).setTitle(L.t("Confirm")).setMessage(String.format(L.t("Run \"%s\" now?"), label))
                        .setNegativeButton(L.t("Cancel"), (d, w) -> host.message(L.t("Cancelled")))
                        .setPositiveButton(L.t("Run"), (d, w) -> { host.press(id, label, "confirm", touch, null); redraw(); }).show();
                return true;
            }
            host.press(id, label, gesture, touch, "toggle".equals(kind) ? (on ? 0 : 1) : null);
            redraw();
            return true;
        });
        return b;
    }

    /** Slider: drag (or D-pad left/right on a TV) to choose, then hold Set to send that position once. */
    private View slider(JSONObject c, int index, JSONObject theme, int col) {
        String id = c.optString("control_id"), label = c.optString("label");
        int lo = c.optInt("min", 0), hi = c.optInt("max", 100), step = Math.max(1, c.optInt("step", 1));
        int current = c.has("state") ? c.optInt("state") : lo;
        Integer draft = sliderDraft.get(id);
        int shown = draft != null ? draft : current;
        int fillInk = ink(theme);
        LinearLayout wrap = new LinearLayout(a); wrap.setOrientation(LinearLayout.VERTICAL);
        wrap.setPadding(dp(12), dp(8), dp(12), dp(8)); wrap.setBackground(states(theme, col, false));
        LinearLayout head = new LinearLayout(a); head.setGravity(Gravity.CENTER_VERTICAL);
        if (c.has("icon")) { View ic = new View(a); ic.setBackground(new ControlIcon(c.optString("icon"), col, dp(18))); head.addView(ic, new LinearLayout.LayoutParams(dp(18), dp(18))); }
        TextView name = text(label, (int) size(theme, 15), true, fillInk); name.setPadding(dp(6), 0, 0, 0);
        head.addView(name, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));
        TextView val = text(String.valueOf(shown), 14, true, Look.LIGHT ? Look.mix(col, Look.TEXT, 0.35f) : col); head.addView(val);
        boolean busy = host.busy(id);
        Button set = new Button(a); set.setAllCaps(false); set.setText(busy ? L.t("Sending…") : L.t("Set")); set.setEnabled(!busy);
        set.setTextColor(fillInk); set.setMinHeight(dp(36)); set.setMinimumHeight(dp(36)); set.setPadding(dp(12), 0, dp(12), 0);
        final boolean initialDirty = draft != null;
        set.setBackground(states(theme, col, initialDirty)); set.setFocusable(true);
        LinearLayout.LayoutParams sl = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, dp(36)); sl.leftMargin = dp(8);
        head.addView(set, sl);
        wrap.addView(head);
        SeekBar bar = new SeekBar(a); bar.setMax((hi - lo) / step); bar.setProgress((shown - lo) / step); bar.setFocusable(true);
        Drawable pd = bar.getProgressDrawable();
        if (pd != null) pd.mutate().setTint(col);
        Drawable th = bar.getThumb();
        if (th != null) th.mutate().setTint(col);
        bar.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
            private boolean dirty = initialDirty;
            @Override public void onProgressChanged(SeekBar s, int p, boolean user) {
                if (!user) return;
                int v = Math.min(hi, lo + p * step); sliderDraft.put(id, v); val.setText(String.valueOf(v));
                boolean changed = v != current;
                if (changed != dirty) {
                    dirty = changed;
                    set.setBackground(states(theme, col, changed));
                }
            }
            @Override public void onStartTrackingTouch(SeekBar s) { }
            @Override public void onStopTrackingTouch(SeekBar s) { host.message(String.format(L.t("Hold Set to send %s"), sliderDraft.get(id))); }
        });
        wrap.addView(bar, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(32)));
        if (editing) {
            bar.setEnabled(false); set.setText(L.t("Edit"));
            set.setOnClickListener(v -> editDialog(c, index)); wrap.setOnClickListener(v -> editDialog(c, index));
            return wrap;
        }
        set.setOnClickListener(v -> host.message(L.t("Hold Set to send")));
        set.setOnLongClickListener(v -> {
            Integer d = sliderDraft.get(id);
            host.press(id, label, "long_press", null, d != null ? d : current);
            sliderDraft.remove(id); redraw();
            return true;
        });
        return wrap;
    }

    // ---------- editor ----------
    private interface Pick { void on(int index); }

    private void pick(String title, String[] items, Pick p) {
        Look.dialog(a).setTitle(title).setItems(items, (d, w) -> p.on(w)).setNegativeButton(L.t("Cancel"), null).show();
    }

    private void op(String name) { try { host.edit(new JSONObject().put("op", name)); } catch (Exception ignored) { } }

    private void editDialog(JSONObject c, int index) {
        String id = c.optString("control_id");
        boolean wide = "wide".equals(c.optString("size"));
        String[] items = {L.t("Move up"), L.t("Move down"), L.t("Icon…"), L.t("Color…"), wide ? L.t("Normal width") : L.t("Full width"), L.t("Section…"), L.t("Page…"), L.t("Remove")};
        pick(c.optString("label"), items, w -> {
            try {
                JSONObject e = new JSONObject().put("id", id);
                switch (w) {
                    case 0: host.edit(e.put("op", "move").put("to", Math.max(0, index - 1))); break;
                    case 1: host.edit(e.put("op", "move").put("to", index + 1)); break;
                    case 2: {
                        String[] icons = RelayServer.ICONS.toArray(new String[0]); java.util.Arrays.sort(icons);
                        String[] names = new String[icons.length + 1]; names[0] = L.t("No icon"); System.arraycopy(icons, 0, names, 1, icons.length);
                        pick(L.t("Icon"), names, i -> look(id, "icon", i == 0 ? "" : names[i])); break;
                    }
                    case 3: {
                        String[] colors = {"", "cyan", "violet", "green", "amber", "red", "blue", "grey"};
                        String[] shown = {L.t("Theme color"), L.t("cyan"), L.t("violet"), L.t("green"), L.t("amber"), L.t("red"), L.t("blue"), L.t("grey")};
                        pick(L.t("Color"), shown, i -> look(id, "color", colors[i])); break;
                    }
                    case 4: look(id, "size", wide ? "normal" : "wide"); break;
                    case 5: ask(L.t("Section"), c.optString("section", ""), s -> look(id, "section", s)); break;
                    case 6: ask(L.t("Page (tab)"), c.optString("page", ""), s -> look(id, "page", s)); break;
                    default:
                        Look.dialog(a).setTitle(String.format(L.t("Remove \"%s\"?"), c.optString("label")))
                                .setMessage(L.t("It disappears from this screen; your PC keeps the profile so you can add it back."))
                                .setNegativeButton(L.t("Cancel"), null)
                                .setPositiveButton(L.t("Remove"), (d, x) -> { try { host.edit(new JSONObject().put("op", "remove").put("id", id)); } catch (Exception ignored) { } })
                                .show();
                }
            } catch (Exception ignored) { }
        });
    }

    private interface Text { void on(String value); }

    private void ask(String title, String value, Text t) {
        EditText in = new EditText(a); in.setSingleLine(true); in.setText(value); in.setSelectAllOnFocus(true);
        in.setFilters(new android.text.InputFilter[]{new android.text.InputFilter.LengthFilter(24)});
        Look.dialog(a).setTitle(title).setView(in).setNegativeButton(L.t("Cancel"), null)
                .setPositiveButton(L.t("Save"), (d, w) -> t.on(in.getText().toString().trim())).show();
    }

    private void look(String id, String key, String value) {
        try { host.edit(new JSONObject().put("op", "look").put("id", id).put(key, value)); } catch (Exception ignored) { }
    }

    private void addDialog() {
        if (palette.length() == 0) { host.message(L.t("Nothing to add: your PC has no other ready control for this screen")); return; }
        String[] names = new String[palette.length()];
        for (int i = 0; i < palette.length(); i++) {
            JSONObject p = palette.optJSONObject(i);
            String sec = p.optString("section", "");
            names[i] = (sec.isEmpty() ? "" : sec + " · ") + p.optString("label") + ("toggle".equals(p.optString("kind")) ? L.t("  (switch)") : "slider".equals(p.optString("kind")) ? L.t("  (slider)") : "");
        }
        pick(L.t("Add a control"), names, i -> {
            try { JSONObject e = new JSONObject().put("op", "add").put("palette", palette.getJSONObject(i).getString("palette_id")); if (page != null && !page.isEmpty()) e.put("page", page); host.edit(e); } catch (Exception ignored) { }
        });
    }

    // ---------- look ----------
    private float size(JSONObject theme, int base) {
        String d = theme.optString("density", "normal");
        float s = tv ? base + 3 : watch ? base - 1 : base;
        return "compact".equals(d) ? s - 2 : "large".equals(d) ? s + 2 : s;
    }

    private int height(JSONObject theme) {
        String d = theme.optString("density", "normal");
        int h = tv ? 60 : watch ? 46 : 52;
        return "compact".equals(d) ? h - 10 : "large".equals(d) ? h + 12 : h;
    }

    private StateListDrawable states(JSONObject theme, int col, boolean on) {
        int radius = dp(theme.optInt("radius", 18));
        String b = bg(theme);
        boolean light = "light".equals(b);
        int rgb = col & 0x00FFFFFF;
        int fill = on ? (0x40000000 | rgb) : light ? (Look.LIGHT ? Look.BTN_FILL : Color.rgb(233, 238, 247))
                : "plain".equals(b) ? Color.TRANSPARENT
                : "glass".equals(b) ? (Look.LIGHT ? Color.argb(26, 30, 41, 59) : Color.argb(26, 255, 255, 255))
                : (Look.LIGHT ? Color.argb(16, 30, 41, 59) : Color.argb(16, 255, 255, 255));
        int stroke = on ? (0xCC000000 | rgb) : (0x66000000 | rgb);
        GradientDrawable idle = shape(fill, stroke, radius, 1);
        GradientDrawable pressed = shape(0x55000000 | rgb, 0xFF000000 | rgb, radius, 1);
        GradientDrawable focused = shape(0x33000000 | rgb, light ? col : Color.WHITE, radius, 2);   // TV remote focus ring
        StateListDrawable s = new StateListDrawable();
        s.addState(new int[]{android.R.attr.state_pressed}, pressed);
        s.addState(new int[]{android.R.attr.state_focused}, focused);
        s.addState(new int[]{-android.R.attr.state_enabled}, shape(
                Look.LIGHT ? Look.BTN_FILL_OFF : Color.argb(8, 255, 255, 255),
                Look.LIGHT ? Look.GLASS_LINE : Color.argb(36, 255, 255, 255), radius, 1));
        s.addState(new int[]{}, idle);
        return s;
    }

    private GradientDrawable shape(int fill, int stroke, int radiusPx, int strokeDp) {
        GradientDrawable d = new GradientDrawable(); d.setColor(fill); d.setCornerRadius(radiusPx); d.setStroke(dp(strokeDp), stroke); return d;
    }

    private Button chip(String s, boolean on, int accent) {
        Button b = new Button(a); b.setAllCaps(false); b.setText(s); b.setSingleLine(true); b.setStateListAnimator(null); b.setFocusable(true);
        b.setTextSize(TypedValue.COMPLEX_UNIT_SP, watch ? 12 : 13);
        b.setTextColor(on ? (Look.LIGHT ? Look.inkFor(accent) : Color.WHITE) : cardMuted());
        b.setMinHeight(dp(watch ? 34 : 38)); b.setMinimumHeight(dp(watch ? 34 : 38)); b.setPadding(dp(14), 0, dp(14), 0);
        b.setBackground(states(new JSONObject(), accent, on));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        lp.setMargins(0, dp(2), dp(6), dp(2)); b.setLayoutParams(lp);
        return b;
    }

    private TextView text(String s, int sp, boolean bold, int color) {
        TextView t = new TextView(a); t.setText(s); t.setTextSize(TypedValue.COMPLEX_UNIT_SP, sp); t.setTextColor(color);
        if (bold) t.setTypeface(Typeface.DEFAULT_BOLD);
        return t;
    }

    private int dp(int v) { return Math.round(TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v, a.getResources().getDisplayMetrics())); }
}
