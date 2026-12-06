package fr.openbridge.companion;

import android.app.PendingIntent;
import android.appwidget.AppWidgetManager;
import android.appwidget.AppWidgetProvider;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.widget.RemoteViews;
import android.graphics.Typeface;
import android.text.SpannableStringBuilder;
import android.text.Spanned;
import android.text.style.ForegroundColorSpan;
import android.text.style.StyleSpan;
import android.view.View;

import org.json.JSONArray;
import org.json.JSONObject;

/** Station dashboard widget (4x2): PC link pill, top 4 live device rows, Voice / Glasses / Devices links. */
public class DashboardWidget extends AppWidgetProvider {
    private static int id(Context c, String name, String type) { return c.getResources().getIdentifier(name, type, c.getPackageName()); }

    @Override public void onUpdate(Context c, AppWidgetManager m, int[] ids) { update(c, m, ids); }

    static void refreshAll(Context c) {
        try {
            AppWidgetManager m = AppWidgetManager.getInstance(c);
            int[] ids = m.getAppWidgetIds(new ComponentName(c, DashboardWidget.class));
            if (ids.length > 0) update(c, m, ids);
        } catch (Exception ignored) { }
    }

    private static PendingIntent go(Context c, int req, Class<?> cls) {
        return PendingIntent.getActivity(c, req, new Intent(c, cls)
                        .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP),
                PendingIntent.FLAG_IMMUTABLE);
    }

private static void update(Context c, AppWidgetManager m, int[] ids) {
    L.init(c);
    if (BgPrefs.get(c, BgPrefs.KEY_USER_QUIT, false)) {
        RemoteViews v = new RemoteViews(c.getPackageName(), id(c, "widget_dashboard", "layout"));
        v.setTextViewText(id(c, "d_dot", "id"), "\u25CB");
        v.setTextColor(id(c, "d_dot", "id"), 0xFF64748B);
        v.setTextViewText(id(c, "d_pc", "id"), L.t("PC offline"));
        v.setTextColor(id(c, "d_pc", "id"), 0xFF8A94B6);
        v.setTextViewText(id(c, "d_sub", "id"), L.t("Stopped"));
        v.setTextColor(id(c, "d_sub", "id"), 0xFF8A94B6);
        String[] rowNames = {"d_1", "d_2", "d_3", "d_4"};
        v.setViewVisibility(id(c, rowNames[0], "id"), View.VISIBLE);
        v.setTextViewText(id(c, rowNames[0], "id"), formatCardRow(L.t("OpenBridge"), L.t("Stopped"), 0xFF526080));
        for (int i = 1; i < rowNames.length; i++) {
            v.setViewVisibility(id(c, rowNames[i], "id"), View.GONE);
        }
        v.setTextViewText(id(c, "d_voice", "id"), L.t("Voice"));
        v.setTextViewText(id(c, "d_glasses", "id"), L.t("Glasses"));
        v.setTextColor(id(c, "d_glasses", "id"), 0xFFECF0FF);
        v.setTextViewText(id(c, "d_devices", "id"), L.t("Devices"));
        v.setOnClickPendingIntent(id(c, "d_voice", "id"), go(c, 21, MainActivity.class));
        v.setOnClickPendingIntent(id(c, "d_glasses", "id"), go(c, 22, GlassesActivity.class));
        v.setOnClickPendingIntent(id(c, "d_devices", "id"), go(c, 23, DevicesActivity.class));
        v.setOnClickPendingIntent(id(c, "d_root", "id"), go(c, 24, DevicesActivity.class));
        for (int i : ids) {
            try { m.updateAppWidget(i, v); } catch (Exception ignored) { }
        }
        return;
    }
    RelayServer r;
    try { r = RelayServer.get(c, null); } catch (Exception e) { return; }
    boolean paired;
    try { paired = r.paired(); } catch (Exception e) { paired = false; }
    RemoteViews v = new RemoteViews(c.getPackageName(), id(c, "widget_dashboard", "layout"));
    String prof = "";
    try { prof = Profiles.current(c); } catch (Exception ignored) { }
    if (prof == null) prof = "";
    boolean sens;
    try { sens = SensorService.running(); } catch (Exception e) { sens = false; }

    v.setTextViewText(id(c, "d_dot", "id"), paired ? "\u25CF" : "\u25CB");
    v.setTextColor(id(c, "d_dot", "id"), paired ? 0xFF34D399 : 0xFF64748B);
    v.setTextViewText(id(c, "d_pc", "id"), L.t(paired ? "PC online" : "PC offline"));
    v.setTextColor(id(c, "d_pc", "id"), paired ? 0xFFECF0FF : 0xFF8A94B6);
    v.setTextViewText(id(c, "d_sub", "id"), (prof.isEmpty() ? "" : prof + " \u00B7 ") + L.t(sens ? "Live" : "Idle"));
    v.setTextColor(id(c, "d_sub", "id"), sens ? 0xFF6EE7FF : 0xFF8A94B6);

    boolean ready = false;
    String[] rowNames = {"d_1", "d_2", "d_3", "d_4"};
    java.util.List<String[]> items = new java.util.ArrayList<>();
    try {
        JSONArray cards = r.cards();
        ready = "READY".equals(r.glasses().state());
        String gname;
        try { gname = r.glasses().name(); } catch (Exception e) { gname = ""; }
        items.add(new String[]{gname.isEmpty() ? L.t("Glasses") : gname, L.t(ready ? "connected" : "not connected")});
        for (int i = 0; i < cards.length() && items.size() < 3; i++) {
            JSONObject o = cards.optJSONObject(i);
            if (o == null || o.optString("id").equals("glasses")) continue;
            items.add(new String[]{o.optString("title"), o.optString("state")});
        }
        items.add(new String[]{L.t("Sensors"), L.t(sens ? "on" : "off")});
        if (items.isEmpty()) {
            v.setViewVisibility(id(c, rowNames[0], "id"), View.VISIBLE);
            v.setTextViewText(id(c, rowNames[0], "id"), formatCardRow(L.t("No devices"), "", 0xFF526080));
            for (int i = 1; i < rowNames.length; i++) {
                v.setViewVisibility(id(c, rowNames[i], "id"), View.GONE);
            }
        } else {
            for (int i = 0; i < rowNames.length; i++) {
                int rowId = id(c, rowNames[i], "id");
                if (i < items.size()) {
                    String title = items.get(i)[0];
                    String state = items.get(i)[1];
                    v.setViewVisibility(rowId, View.VISIBLE);
                    v.setTextViewText(rowId, formatCardRow(title, state, pickDotColor(state)));
                } else {
                    v.setViewVisibility(rowId, View.GONE);
                }
            }
        }
    } catch (Exception ignored) {
        v.setViewVisibility(id(c, rowNames[0], "id"), View.VISIBLE);
        v.setTextViewText(id(c, rowNames[0], "id"), formatCardRow(L.t("No devices"), "", 0xFF526080));
        for (int i = 1; i < rowNames.length; i++) {
            v.setViewVisibility(id(c, rowNames[i], "id"), View.GONE);
        }
    }

    v.setTextViewText(id(c, "d_voice", "id"), L.t("Voice"));
    v.setTextViewText(id(c, "d_glasses", "id"), (ready ? "\u25CF " : "") + L.t("Glasses"));
    v.setTextColor(id(c, "d_glasses", "id"), ready ? 0xFF6EE7FF : 0xFFECF0FF);
    v.setTextViewText(id(c, "d_devices", "id"), L.t("Devices"));
    v.setOnClickPendingIntent(id(c, "d_voice", "id"), go(c, 21, MainActivity.class));
    v.setOnClickPendingIntent(id(c, "d_glasses", "id"), go(c, 22, GlassesActivity.class));
    v.setOnClickPendingIntent(id(c, "d_devices", "id"), go(c, 23, DevicesActivity.class));
    v.setOnClickPendingIntent(id(c, "d_root", "id"), go(c, 24, DevicesActivity.class));
    for (int i : ids) {
        try { m.updateAppWidget(i, v); } catch (Exception ignored) { }
    }
}

private static CharSequence formatCardRow(String title, String state, int dotColor) {
    SpannableStringBuilder sb = new SpannableStringBuilder();
    sb.append("\u25CF ");
    sb.setSpan(new ForegroundColorSpan(dotColor), 0, 1, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
    int titleStart = sb.length();
    sb.append(title == null ? "" : title);
    sb.setSpan(new ForegroundColorSpan(0xFFECF0FF), titleStart, sb.length(), Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
    sb.setSpan(new StyleSpan(Typeface.BOLD), titleStart, sb.length(), Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
    if (state != null && !state.isEmpty()) {
        int sepStart = sb.length();
        sb.append("  \u00B7  ").append(state);
        sb.setSpan(new ForegroundColorSpan(0xFF8A94B6), sepStart, sb.length(), Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
    }
    return sb;
}

private static int pickDotColor(String state) {
    if (state == null || state.isEmpty()) return 0xFF6EE7FF;
    String s = state.toLowerCase(java.util.Locale.ROOT);
    if (s.contains("err") || s.contains("fail") || s.contains("alert")) return 0xFFF87171;
    if (s.contains("not ") || s.contains("non ") || s.contains("disconnect") || s.contains("d\u00E9connect")
            || s.contains("off") || s.contains("down") || s.contains("hors")
            || s.contains("inact") || s.contains("d\u00E9sact") || s.contains("\u00E9teint") || s.contains("arr\u00EAt")) {
        return 0xFF526080;
    }
    if (s.contains("warn") || s.contains("busy") || s.contains("low") || s.contains("faible")) return 0xFFFBBF24;
    if (s.equals("on") || s.contains("ok") || s.contains("live") || s.contains("actif") || s.contains("activ")
            || s.contains("connect") || s.contains("ready") || s.contains("pr\u00EAt") || s.contains("online")) {
        return 0xFF34D399;
    }
    return 0xFF6EE7FF;
}
}
