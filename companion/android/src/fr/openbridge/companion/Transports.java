package fr.openbridge.companion;

import android.bluetooth.BluetoothAdapter;
import android.bluetooth.BluetoothManager;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.net.wifi.WifiInfo;
import android.net.wifi.WifiManager;
import android.os.BatteryManager;
import android.os.Build;
import android.provider.Settings;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.FileReader;
import java.net.Inet4Address;
import java.net.InetAddress;
import java.net.NetworkInterface;
import java.util.Enumeration;

/** SecurityException-proof probe of companion reachability endpoints (no new permissions). */
final class Transports {
    static final int RELAY_PORT = 47800;
    private static final String RELAY_PORT_HEX = String.format("%04X", RELAY_PORT);
    private static volatile Boolean relayListeningOverride;

    private Transports() {}

    static void setRelayListening(boolean listening) {
        relayListeningOverride = listening;
    }

    static JSONObject status(Context ctx, boolean nsdOn) {
        return status(ctx, nsdOn, detectRelayListening(nsdOn));
    }

    static JSONObject status(Context ctx, boolean nsdOn, boolean relayListening) {
        Context app = ctx != null ? ctx.getApplicationContext() : null;
        JSONObject out = new JSONObject();
        try {
            out.put("wifi", probeWifi(app));
            out.put("mdns", nsdOn);
            out.put("usb_adb", probeUsbAdb(app));
            out.put("bluetooth", probeBluetooth(app));
            out.put("relay", new JSONObject()
                    .put("listening", relayListening)
                    .put("port", RELAY_PORT));
        } catch (JSONException ignored) {}
        return out;
    }

    private static JSONObject probeWifi(Context app) {
        boolean connected = false;
        String ssid = "";
        String ip = "";
        try {
            if (app != null) {
                WifiManager wm = (WifiManager) app.getSystemService(Context.WIFI_SERVICE);
                if (wm != null && wm.isWifiEnabled()) {
                    WifiInfo info = wm.getConnectionInfo();
                    if (info != null) {
                        int ipInt = info.getIpAddress();
                        if (ipInt != 0) {
                            ip = formatIpv4(ipInt);
                        }
                        ssid = cleanSsid(info.getSSID());
                        connected = !ip.isEmpty() || info.getNetworkId() != -1;
                    }
                    if (ip.isEmpty()) {
                        ip = fallbackWlanIpv4();
                        if (!ip.isEmpty()) connected = true;
                    }
                }
            }
        } catch (Exception ignored) {}
        JSONObject wifi = new JSONObject();
        try {
            wifi.put("connected", connected);
            wifi.put("ssid", ssid);
            wifi.put("ip", ip);
            wifi.put("port", RELAY_PORT);
        } catch (JSONException ignored) {}
        return wifi;
    }

    private static JSONObject probeUsbAdb(Context app) {
        boolean enabled = false;
        boolean connected = false;
        try {
            if (app != null) {
                enabled = Settings.Global.getInt(
                        app.getContentResolver(), Settings.Global.ADB_ENABLED, 0) == 1;
            }
        } catch (Exception ignored) {}
        try {
            if (app != null) {
                Intent usb = app.registerReceiver(
                        null, new IntentFilter("android.hardware.usb.action.USB_STATE"));
                if (usb != null && usb.hasExtra("connected")) {
                    connected = usb.getBooleanExtra("connected", false)
                            || usb.getBooleanExtra("adb", false);
                } else {
                    Intent batt = app.registerReceiver(
                            null, new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
                    if (batt != null) {
                        int plugged = batt.getIntExtra(BatteryManager.EXTRA_PLUGGED, 0);
                        connected = (plugged & BatteryManager.BATTERY_PLUGGED_USB) != 0;
                    }
                }
            }
        } catch (Exception ignored) {}
        JSONObject usbAdb = new JSONObject();
        try {
            usbAdb.put("enabled", enabled);
            usbAdb.put("connected", connected);
        } catch (JSONException ignored) {}
        return usbAdb;
    }

    private static JSONObject probeBluetooth(Context app) {
        boolean present = false;
        boolean on = false;
        try {
            BluetoothAdapter adapter = null;
            if (app != null) {
                BluetoothManager bm = (BluetoothManager) app.getSystemService(Context.BLUETOOTH_SERVICE);
                if (bm != null) adapter = bm.getAdapter();
            }
            if (adapter == null && Build.VERSION.SDK_INT < 31) {
                adapter = BluetoothAdapter.getDefaultAdapter();
            }
            if (adapter != null) {
                present = true;
                on = adapter.isEnabled();
            }
        } catch (Exception ignored) {}
        JSONObject bt = new JSONObject();
        try {
            bt.put("present", present);
            bt.put("on", on);
        } catch (JSONException ignored) {}
        return bt;
    }

    private static boolean detectRelayListening(boolean nsdOn) {
        Boolean override = relayListeningOverride;
        if (override != null) return override;
        for (String proc : new String[]{"/proc/net/tcp", "/proc/net/tcp6"}) {
            try (BufferedReader br = new BufferedReader(new FileReader(proc))) {
                String line;
                while ((line = br.readLine()) != null) {
                    String[] cols = line.trim().split("\\s+");
                    if (cols.length >= 4
                            && cols[1].endsWith(":" + RELAY_PORT_HEX)
                            && "0A".equalsIgnoreCase(cols[3])) {
                        return true;
                    }
                }
            } catch (Exception ignored) {}
        }
        return nsdOn;
    }

    private static String formatIpv4(int ip) {
        return (ip & 0xFF) + "."
                + ((ip >>> 8) & 0xFF) + "."
                + ((ip >>> 16) & 0xFF) + "."
                + ((ip >>> 24) & 0xFF);
    }

    private static String cleanSsid(String raw) {
        if (raw == null) return "";
        String s = raw.trim();
        if (s.length() >= 2 && s.startsWith("\"") && s.endsWith("\"")) {
            s = s.substring(1, s.length() - 1);
        }
        if (s.isEmpty() || "<unknown ssid>".equalsIgnoreCase(s) || "0x".equalsIgnoreCase(s)) {
            return "";
        }
        return s;
    }

    private static String fallbackWlanIpv4() {
        try {
            Enumeration<NetworkInterface> ifaces = NetworkInterface.getNetworkInterfaces();
            while (ifaces != null && ifaces.hasMoreElements()) {
                NetworkInterface nif = ifaces.nextElement();
                String name = nif.getName();
                if (name == null || !name.startsWith("wlan") || !nif.isUp() || nif.isLoopback()) {
                    continue;
                }
                Enumeration<InetAddress> addrs = nif.getInetAddresses();
                while (addrs.hasMoreElements()) {
                    InetAddress addr = addrs.nextElement();
                    if (addr instanceof Inet4Address && !addr.isLoopbackAddress() && !addr.isLinkLocalAddress()) {
                        String host = addr.getHostAddress();
                        if (host != null && !host.isEmpty()) return host;
                    }
                }
            }
        } catch (Exception ignored) {}
        return "";
    }
}
