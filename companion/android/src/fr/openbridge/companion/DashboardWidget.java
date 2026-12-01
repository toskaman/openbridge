package fr.openbridge.companion;

import android.app.PendingIntent;
import android.appwidget.AppWidgetManager;
import android.appwidget.AppWidgetProvider;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.widget.RemoteViews;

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
        RelayServer r;
        try { r = RelayServer.get(c, null); } catch (Exception e) { return; }
        boolean paired;
        try { paired = r.paired(); } catch (Exception e) { paired = false; }
        RemoteViews v = new RemoteViews(c.getPackageName(), id(c, "widget_dashboard", "layout"));
        String prof = "";
        try { prof = Profiles.current(c); } catch (Exception ignored) { }
        v.setTextViewText(id(c, "d_pc", "id"), (paired ? "● " : "○ ") + L.t(paired ? "PC online" : "PC offline")
                + (prof.isEmpty() ? "" : "  ·  " + prof));
        String[] rows = {"", "", "", ""};
        try {
            JSONArray cards = r.cards();
            boolean ready = "READY".equals(r.glasses().state());
            String gname;
            try { gname = r.glasses().name(); } catch (Exception e) { gname = ""; }
            java.util.List<String[]> items = new java.util.ArrayList<>();
            items.add(new String[]{gname.isEmpty() ? L.t("Glasses") : gname,
                    L.t(ready ? "connected" : "not connected")});
            for (int i = 0; i < cards.length() && items.size() < 3; i++) {
                JSONObject o = cards.optJSONObject(i);
                if (o == null || o.optString("id").equals("glasses")) continue;
                items.add(new String[]{o.optString("title"), o.optString("state")});
            }
            boolean sens;
            try { sens = SensorService.running(); } catch (Exception e) { sens = false; }
            items.add(new String[]{L.t("Sensors"), L.t(sens ? "on" : "off")});
            for (int i = 0; i < 4; i++) {
                if (i < items.size()) rows[i] = "● " + items.get(i)[0] + "  ·  " + items.get(i)[1];
            }
        } catch (Exception ignored) { }
        v.setTextViewText(id(c, "d_1", "id"), rows[0]);
        v.setTextViewText(id(c, "d_2", "id"), rows[1]);
        v.setTextViewText(id(c, "d_3", "id"), rows[2]);
        v.setTextViewText(id(c, "d_4", "id"), rows[3]);
        v.setTextViewText(id(c, "d_voice", "id"), L.t("Voice"));
        v.setTextViewText(id(c, "d_glasses", "id"), L.t("Glasses"));
        v.setTextViewText(id(c, "d_devices", "id"), L.t("Devices"));
        v.setOnClickPendingIntent(id(c, "d_voice", "id"), go(c, 21, MainActivity.class));
        v.setOnClickPendingIntent(id(c, "d_glasses", "id"), go(c, 22, GlassesActivity.class));
        v.setOnClickPendingIntent(id(c, "d_devices", "id"), go(c, 23, DevicesActivity.class));
        v.setOnClickPendingIntent(id(c, "d_root", "id"), go(c, 24, DevicesActivity.class));
        for (int i : ids) {
            try { m.updateAppWidget(i, v); } catch (Exception ignored) { }
        }
    }
}
