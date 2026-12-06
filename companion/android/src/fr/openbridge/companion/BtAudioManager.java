package fr.openbridge.companion;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.bluetooth.BluetoothA2dp;
import android.bluetooth.BluetoothAdapter;
import android.bluetooth.BluetoothClass;
import android.bluetooth.BluetoothDevice;
import android.bluetooth.BluetoothManager;
import android.bluetooth.BluetoothProfile;
import android.bluetooth.le.BluetoothLeScanner;
import android.bluetooth.le.ScanCallback;
import android.bluetooth.le.ScanResult;
import android.bluetooth.le.ScanSettings;
import android.companion.AssociationRequest;
import android.companion.BluetoothDeviceFilter;
import android.companion.CompanionDeviceManager;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.IntentSender;
import android.content.pm.PackageManager;
import android.media.AudioDeviceInfo;
import android.media.AudioManager;
import android.media.MediaRouter;
import android.os.Build;
import android.os.ParcelUuid;
import android.provider.Settings;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.regex.Pattern;

/**
 * Manages Bluetooth Classic / LE Audio earbuds on the phone using documented Android APIs only:
 * - AudioDeviceInfo + BluetoothA2dp proxy inspection
 * - Classic Bluetooth discovery + BLE scan for earbuds
 * - Public BluetoothDevice.createBond() (pairs unbonded earbuds -> Android auto-connects A2DP)
 * - CompanionDeviceManager association picker (Android 8+)
 * - MediaRouter live audio route selection + Settings.ACTION_BLUETOOTH_SETTINGS fallback
 *   when Android restricts BluetoothA2dp.connect() to BLUETOOTH_PRIVILEGED system apps.
 */
final class BtAudioManager {
    private static BtAudioManager instance;

    private final Context ctx;
    private volatile BluetoothA2dp a2dpProxy;
    private final Map<String, JSONObject> lastScanned = new LinkedHashMap<>();

    static synchronized BtAudioManager get(Context ctx) {
        if (instance == null) instance = new BtAudioManager(ctx.getApplicationContext());
        return instance;
    }

    private BtAudioManager(Context ctx) {
        this.ctx = ctx;
        initA2dpProxy();
    }

    private void initA2dpProxy() {
        try {
            BluetoothAdapter a = adapter();
            if (a != null) {
                a.getProfileProxy(ctx, new BluetoothProfile.ServiceListener() {
                    @Override public void onServiceConnected(int profile, BluetoothProfile proxy) {
                        if (profile == BluetoothProfile.A2DP && proxy instanceof BluetoothA2dp) {
                            a2dpProxy = (BluetoothA2dp) proxy;
                        }
                    }
                    @Override public void onServiceDisconnected(int profile) {
                        if (profile == BluetoothProfile.A2DP) a2dpProxy = null;
                    }
                }, BluetoothProfile.A2DP);
            }
        } catch (Exception ignored) { }
    }

    BluetoothAdapter adapter() {
        BluetoothManager bm = (BluetoothManager) ctx.getSystemService(Context.BLUETOOTH_SERVICE);
        return bm != null ? bm.getAdapter() : BluetoothAdapter.getDefaultAdapter();
    }

    boolean connectPermission() {
        return Build.VERSION.SDK_INT < 31
                || ctx.checkSelfPermission("android.permission.BLUETOOTH_CONNECT") == PackageManager.PERMISSION_GRANTED;
    }

    boolean scanPermission() {
        if (Build.VERSION.SDK_INT >= 31) {
            return ctx.checkSelfPermission("android.permission.BLUETOOTH_SCAN") == PackageManager.PERMISSION_GRANTED;
        }
        return ctx.checkSelfPermission("android.permission.ACCESS_FINE_LOCATION") == PackageManager.PERMISSION_GRANTED;
    }

    static boolean isBtOutputType(int type) {
        if (type == AudioDeviceInfo.TYPE_BLUETOOTH_A2DP || type == AudioDeviceInfo.TYPE_BLUETOOTH_SCO) return true;
        if (Build.VERSION.SDK_INT >= 31 && (type == 26 /* TYPE_BLE_HEADSET */ || type == 27 /* TYPE_BLE_SPEAKER */)) return true;
        if (Build.VERSION.SDK_INT >= 33 && type == 30 /* TYPE_BLE_BROADCAST */) return false;
        return false;
    }

    static String outputTypeName(int type) {
        if (type == AudioDeviceInfo.TYPE_BLUETOOTH_A2DP) return "bluetooth_a2dp";
        if (type == AudioDeviceInfo.TYPE_BLUETOOTH_SCO) return "bluetooth_sco";
        if (Build.VERSION.SDK_INT >= 31 && type == 26) return "ble_headset";
        if (Build.VERSION.SDK_INT >= 31 && type == 27) return "ble_speaker";
        if (type == AudioDeviceInfo.TYPE_BUILTIN_SPEAKER) return "speaker";
        if (type == AudioDeviceInfo.TYPE_WIRED_HEADSET || type == AudioDeviceInfo.TYPE_WIRED_HEADPHONES) return "wired";
        return "other_" + type;
    }

    AudioDeviceInfo activeBtAudioOutput() {
        AudioManager am = (AudioManager) ctx.getSystemService(Context.AUDIO_SERVICE);
        if (am == null) return null;
        AudioDeviceInfo fallback = null;
        for (AudioDeviceInfo d : am.getDevices(AudioManager.GET_DEVICES_OUTPUTS)) {
            int t = d.getType();
            if (t == AudioDeviceInfo.TYPE_BLUETOOTH_A2DP) return d;
            if (Build.VERSION.SDK_INT >= 31 && (t == 26 || t == 27)) return d;
            if (t == AudioDeviceInfo.TYPE_BLUETOOTH_SCO && fallback == null) fallback = d;
        }
        return fallback;
    }

    private static boolean isAudioClass(BluetoothClass bc) {
        if (bc == null) return false;
        int maj = bc.getMajorDeviceClass();
        return maj == BluetoothClass.Device.Major.AUDIO_VIDEO || maj == BluetoothClass.Device.Major.WEARABLE;
    }

    @SuppressLint("MissingPermission")
    JSONObject status() throws Exception {
        BluetoothAdapter a = adapter();
        boolean btOn = a != null && a.isEnabled();
        JSONObject out = new JSONObject();
        out.put("bluetooth_on", btOn);
        out.put("connect_permission", connectPermission());
        out.put("scan_permission", scanPermission());

        JSONArray a2dpList = new JSONArray();
        JSONArray bondedList = new JSONArray();
        boolean a2dpConnected = false;

        AudioManager am = (AudioManager) ctx.getSystemService(Context.AUDIO_SERVICE);
        AudioDeviceInfo btOut = activeBtAudioOutput();
        if (btOut != null) {
            a2dpConnected = true;
            JSONObject ao = new JSONObject();
            ao.put("name", btOut.getProductName() != null ? btOut.getProductName().toString() : "Bluetooth Audio");
            ao.put("type", outputTypeName(btOut.getType()));
            if (Build.VERSION.SDK_INT >= 28 && btOut.getAddress() != null && !btOut.getAddress().isEmpty()) {
                ao.put("address", btOut.getAddress());
            }
            a2dpList.put(ao);
        }

        if (btOn && connectPermission()) {
            BluetoothA2dp proxy = a2dpProxy;
            if (proxy == null) {
                initA2dpProxy();
                proxy = a2dpProxy;
            }
            if (proxy != null) {
                try {
                    List<BluetoothDevice> con = proxy.getConnectedDevices();
                    if (con != null && !con.isEmpty()) a2dpConnected = true;
                    if (con != null && a2dpList.length() == 0) {
                        for (BluetoothDevice d : con) {
                            a2dpList.put(new JSONObject()
                                    .put("name", d.getName() != null ? d.getName() : d.getAddress())
                                    .put("address", d.getAddress())
                                    .put("type", "bluetooth_a2dp"));
                        }
                    }
                } catch (Exception ignored) { }
            }
            Set<BluetoothDevice> bonded = a.getBondedDevices();
            if (bonded != null) {
                for (BluetoothDevice d : bonded) {
                    boolean audioCls = isAudioClass(d.getBluetoothClass());
                    boolean isCon = false;
                    if (proxy != null) {
                        try { isCon = proxy.getConnectionState(d) == BluetoothProfile.STATE_CONNECTED; }
                        catch (Exception ignored) { }
                    }
                    if (!isCon && btOut != null && Build.VERSION.SDK_INT >= 28 && d.getAddress().equalsIgnoreCase(btOut.getAddress())) {
                        isCon = true;
                    }
                    JSONObject item = new JSONObject();
                    item.put("name", d.getName() != null ? d.getName() : d.getAddress());
                    item.put("address", d.getAddress());
                    item.put("is_audio", audioCls);
                    item.put("connected", isCon);
                    item.put("bond_state", "bonded");
                    bondedList.put(item);
                }
            }
        }

        String activeOut = btOut != null ? outputTypeName(btOut.getType()) : "speaker";
        if (btOut == null && am != null) {
            for (AudioDeviceInfo d : am.getDevices(AudioManager.GET_DEVICES_OUTPUTS)) {
                if (d.getType() == AudioDeviceInfo.TYPE_WIRED_HEADSET || d.getType() == AudioDeviceInfo.TYPE_WIRED_HEADPHONES) {
                    activeOut = "wired"; break;
                }
            }
        }

        out.put("a2dp_connected", a2dpConnected);
        out.put("a2dp_devices", a2dpList);
        out.put("bonded_devices", bondedList);
        out.put("active_output_type", activeOut);
        out.put("stream", AudioRelayService.statusSnapshot());
        return out;
    }

    @SuppressLint("MissingPermission")
    JSONArray scan(int seconds) throws Exception {
        BluetoothAdapter a = adapter();
        if (a == null || !a.isEnabled()) throw new SecurityException("Bluetooth is off on this phone");
        if (!scanPermission()) throw new SecurityException("Allow Nearby devices (scan) for OpenBridge on the phone");
        if (!connectPermission()) throw new SecurityException("Allow Nearby devices (connect) for OpenBridge on the phone");

        final Map<String, JSONObject> found = new LinkedHashMap<>();
        // Include bonded devices first so user/PC sees them immediately even if not advertising
        Set<BluetoothDevice> bonded = a.getBondedDevices();
        if (bonded != null) {
            BluetoothA2dp proxy = a2dpProxy;
            for (BluetoothDevice d : bonded) {
                if (!isAudioClass(d.getBluetoothClass())) continue;
                boolean isCon = false;
                if (proxy != null) {
                    try { isCon = proxy.getConnectionState(d) == BluetoothProfile.STATE_CONNECTED; } catch (Exception ignored) { }
                }
                found.put(d.getAddress(), new JSONObject()
                        .put("address", d.getAddress())
                        .put("name", d.getName() != null ? d.getName() : "")
                        .put("is_audio", true)
                        .put("bonded", true)
                        .put("connected", isCon)
                        .put("transport", "classic"));
            }
        }

        BroadcastReceiver rx = new BroadcastReceiver() {
            @Override public void onReceive(Context c, Intent intent) {
                if (!BluetoothDevice.ACTION_FOUND.equals(intent.getAction())) return;
                BluetoothDevice d = intent.getParcelableExtra(BluetoothDevice.EXTRA_DEVICE);
                if (d == null || d.getAddress() == null) return;
                short rssi = intent.getShortExtra(BluetoothDevice.EXTRA_RSSI, Short.MIN_VALUE);
                String name = d.getName();
                boolean audioCls = isAudioClass(d.getBluetoothClass());
                boolean isBonded = d.getBondState() == BluetoothDevice.BOND_BONDED;
                if ((name == null || name.isEmpty()) && !audioCls && !isBonded) return;
                synchronized (found) {
                    if (found.size() >= 120 && !found.containsKey(d.getAddress())) return;
                    try {
                        JSONObject o = found.containsKey(d.getAddress()) ? found.get(d.getAddress()) : new JSONObject();
                        o.put("address", d.getAddress());
                        if (name != null && !name.isEmpty()) o.put("name", name);
                        if (rssi != Short.MIN_VALUE) o.put("rssi", (int) rssi);
                        o.put("is_audio", audioCls || o.optBoolean("is_audio", false));
                        o.put("bonded", isBonded);
                        o.put("transport", "classic");
                        found.put(d.getAddress(), o);
                    } catch (Exception ignored) { }
                }
            }
        };

        BluetoothLeScanner le = a.getBluetoothLeScanner();
        ScanCallback leCb = new ScanCallback() {
            @Override public void onScanResult(int callbackType, ScanResult r) {
                BluetoothDevice d = r.getDevice();
                if (d == null || d.getAddress() == null) return;
                String name = r.getScanRecord() != null ? r.getScanRecord().getDeviceName() : null;
                if (name == null) try { name = d.getName(); } catch (Exception ignored) { }
                if (name == null || name.isEmpty()) return;
                boolean hasAudioUuid = false;
                if (r.getScanRecord() != null && r.getScanRecord().getServiceUuids() != null) {
                    for (ParcelUuid u : r.getScanRecord().getServiceUuids()) {
                        String s = u.toString().toLowerCase(Locale.ROOT);
                        // Audio Sink (110b), HFP (111e), BLE Audio ASCS/PACS (184e/1850)
                        if (s.startsWith("0000110b") || s.startsWith("0000111e") || s.startsWith("0000184e") || s.startsWith("00001850")) {
                            hasAudioUuid = true; break;
                        }
                    }
                }
                synchronized (found) {
                    if (found.containsKey(d.getAddress()) || found.size() >= 120) return;
                    try {
                        found.put(d.getAddress(), new JSONObject()
                                .put("address", d.getAddress())
                                .put("name", name)
                                .put("rssi", r.getRssi())
                                .put("is_audio", hasAudioUuid || isAudioClass(d.getBluetoothClass()))
                                .put("bonded", d.getBondState() == BluetoothDevice.BOND_BONDED)
                                .put("transport", "ble"));
                    } catch (Exception ignored) { }
                }
            }
        };

        IntentFilter f = new IntentFilter(BluetoothDevice.ACTION_FOUND);
        if (Build.VERSION.SDK_INT >= 33) ctx.registerReceiver(rx, f, Context.RECEIVER_NOT_EXPORTED);
        else ctx.registerReceiver(rx, f);
        try {
            if (a.isDiscovering()) a.cancelDiscovery();
            a.startDiscovery();
            if (le != null) {
                try { le.startScan(null, new ScanSettings.Builder().setScanMode(ScanSettings.SCAN_MODE_LOW_LATENCY).build(), leCb); }
                catch (Exception ignored) { }
            }
            long end = System.currentTimeMillis() + Math.max(1, Math.min(15, seconds)) * 1000L;
            while (System.currentTimeMillis() < end) Thread.sleep(150);
        } finally {
            try { a.cancelDiscovery(); } catch (Exception ignored) { }
            if (le != null) try { le.stopScan(leCb); } catch (Exception ignored) { }
            try { ctx.unregisterReceiver(rx); } catch (Exception ignored) { }
        }

        List<JSONObject> sorted = new ArrayList<>();
        synchronized (found) {
            lastScanned.clear();
            for (JSONObject o : found.values()) {
                lastScanned.put(o.optString("address"), o);
                sorted.add(o);
            }
        }
        sorted.sort((x, y) -> {
            int c1 = Boolean.compare(y.optBoolean("connected"), x.optBoolean("connected"));
            if (c1 != 0) return c1;
            int c2 = Boolean.compare(y.optBoolean("is_audio"), x.optBoolean("is_audio"));
            if (c2 != 0) return c2;
            return Boolean.compare(y.optBoolean("bonded"), x.optBoolean("bonded"));
        });
        JSONArray out = new JSONArray();
        for (JSONObject o : sorted) out.put(o);
        return out;
    }

    @SuppressLint("MissingPermission")
    JSONObject connect(String address, String nameHint, boolean openSettings, boolean useCdm) throws Exception {
        BluetoothAdapter a = adapter();
        if (a == null || !a.isEnabled()) {
            if (openSettings) openBluetoothSettings();
            throw new SecurityException("Bluetooth is off on this phone");
        }
        if (!connectPermission()) throw new SecurityException("Allow Nearby devices (Bluetooth) on the phone");

        AudioDeviceInfo existing = activeBtAudioOutput();
        if (existing != null && (address == null || address.isEmpty()) && (nameHint == null || nameHint.isEmpty())) {
            return new JSONObject()
                    .put("state", "CONNECTED")
                    .put("method", "already_connected")
                    .put("name", existing.getProductName() != null ? existing.getProductName().toString() : "Bluetooth Audio")
                    .put("output_type", outputTypeName(existing.getType()));
        }

        BluetoothDevice dev = resolveDevice(a, address, nameHint);
        if (dev == null) {
            if (useCdm) {
                launchAudioUi(true, false, nameHint);
                return new JSONObject().put("state", "NEEDS_SYSTEM_PAIR").put("method", "companion_device_manager")
                        .put("detail", "Pick your earbuds on the phone screen.");
            }
            if (openSettings) {
                openBluetoothSettings();
                return new JSONObject().put("state", "SETTINGS_OPENED").put("method", "android_bluetooth_settings")
                        .put("detail", "Select or pair your earbuds in Android Bluetooth settings.");
            }
            throw new IllegalArgumentException("No matching earbuds found; run bt-scan or pass --address");
        }

        String dName = dev.getName() != null ? dev.getName() : dev.getAddress();
        if (isDeviceConnected(dev)) {
            return new JSONObject().put("state", "CONNECTED").put("method", "already_connected")
                    .put("address", dev.getAddress()).put("name", dName);
        }

        // Path 1: Unbonded earbuds -> public BluetoothDevice.createBond(). Android pairs & auto-connects A2DP!
        if (dev.getBondState() == BluetoothDevice.BOND_NONE) {
            try { if (a.isDiscovering()) a.cancelDiscovery(); } catch (Exception ignored) { }
            CountDownLatch latch = new CountDownLatch(1);
            final int[] finalBond = { dev.getBondState() };
            BroadcastReceiver rx = new BroadcastReceiver() {
                @Override public void onReceive(Context c, Intent intent) {
                    BluetoothDevice d = intent.getParcelableExtra(BluetoothDevice.EXTRA_DEVICE);
                    if (d == null || !dev.getAddress().equalsIgnoreCase(d.getAddress())) return;
                    if (BluetoothDevice.ACTION_BOND_STATE_CHANGED.equals(intent.getAction())) {
                        int st = intent.getIntExtra(BluetoothDevice.EXTRA_BOND_STATE, BluetoothDevice.BOND_NONE);
                        finalBond[0] = st;
                        if (st == BluetoothDevice.BOND_BONDED || st == BluetoothDevice.BOND_NONE) latch.countDown();
                    } else if (BluetoothA2dp.ACTION_CONNECTION_STATE_CHANGED.equals(intent.getAction())) {
                        int pst = intent.getIntExtra(BluetoothProfile.EXTRA_STATE, BluetoothProfile.STATE_DISCONNECTED);
                        if (pst == BluetoothProfile.STATE_CONNECTED) latch.countDown();
                    }
                }
            };
            IntentFilter f = new IntentFilter();
            f.addAction(BluetoothDevice.ACTION_BOND_STATE_CHANGED);
            f.addAction(BluetoothA2dp.ACTION_CONNECTION_STATE_CHANGED);
            if (Build.VERSION.SDK_INT >= 33) ctx.registerReceiver(rx, f, Context.RECEIVER_NOT_EXPORTED);
            else ctx.registerReceiver(rx, f);
            boolean started;
            try {
                started = dev.createBond();
                if (started) latch.await(6, TimeUnit.SECONDS);
            } finally {
                try { ctx.unregisterReceiver(rx); } catch (Exception ignored) { }
            }
            if (isDeviceConnected(dev)) {
                return new JSONObject().put("state", "CONNECTED").put("method", "create_bond_autoconnect")
                        .put("address", dev.getAddress()).put("name", dName);
            }
            if (finalBond[0] == BluetoothDevice.BOND_BONDED) {
                return new JSONObject().put("state", "BONDED_CONNECTING").put("method", "create_bond")
                        .put("address", dev.getAddress()).put("name", dName)
                        .put("detail", "Paired. Android is connecting A2DP audio.");
            }
            if (started) {
                return new JSONObject().put("state", "BONDING_PENDING").put("method", "create_bond")
                        .put("address", dev.getAddress()).put("name", dName)
                        .put("detail", "Accept the Bluetooth pairing prompt on your phone.");
            }
        }

        // Path 2: Already bonded earbuds -> try public MediaRouter route selection (no BLUETOOTH_PRIVILEGED needed)
        if (tryMediaRouterSelect(dName)) {
            Thread.sleep(600);
            if (isDeviceConnected(dev)) {
                return new JSONObject().put("state", "CONNECTED").put("method", "media_router")
                        .put("address", dev.getAddress()).put("name", dName);
            }
        }

        // Path 3: Documented Android 13+ fallback when BluetoothA2dp.connect() requires BLUETOOTH_PRIVILEGED:
        // open CompanionDeviceManager or native Bluetooth settings / Media Output Switcher on the phone.
        if (useCdm) {
            launchAudioUi(true, false, dName);
            return new JSONObject().put("state", "NEEDS_SYSTEM_CONNECT").put("method", "companion_device_manager")
                    .put("address", dev.getAddress()).put("name", dName)
                    .put("detail", "Confirm earbuds in the system chooser on your phone.");
        }
        if (openSettings) openBluetoothSettings();
        return new JSONObject()
                .put("state", "NEEDS_SYSTEM_CONNECT")
                .put("method", openSettings ? "android_bluetooth_settings" : "system_required")
                .put("bonded", dev.getBondState() == BluetoothDevice.BOND_BONDED)
                .put("address", dev.getAddress())
                .put("name", dName)
                .put("detail", "Already paired: power on earbuds (auto-connect) or tap them in Android Bluetooth settings / media output chip.");
    }

    @SuppressLint("MissingPermission")
    private BluetoothDevice resolveDevice(BluetoothAdapter a, String address, String nameHint) {
        if (address != null && BluetoothAdapter.checkBluetoothAddress(address.toUpperCase(Locale.ROOT))) {
            return a.getRemoteDevice(address.toUpperCase(Locale.ROOT));
        }
        String hint = nameHint == null ? "" : nameHint.trim().toLowerCase(Locale.ROOT);
        Set<BluetoothDevice> bonded = a.getBondedDevices();
        if (bonded != null) {
            for (BluetoothDevice d : bonded) {
                String n = d.getName() == null ? "" : d.getName().toLowerCase(Locale.ROOT);
                if (!hint.isEmpty() && n.contains(hint)) return d;
            }
            if (hint.isEmpty()) {
                for (BluetoothDevice d : bonded) if (isAudioClass(d.getBluetoothClass())) return d;
            }
        }
        synchronized (lastScanned) {
            for (JSONObject o : lastScanned.values()) {
                String n = o.optString("name", "").toLowerCase(Locale.ROOT);
                String addr = o.optString("address", "");
                if (BluetoothAdapter.checkBluetoothAddress(addr) && (!hint.isEmpty() ? n.contains(hint) : o.optBoolean("is_audio"))) {
                    return a.getRemoteDevice(addr);
                }
            }
        }
        return null;
    }

    @SuppressLint("MissingPermission")
    private boolean isDeviceConnected(BluetoothDevice dev) {
        BluetoothA2dp proxy = a2dpProxy;
        if (proxy != null) {
            try {
                if (proxy.getConnectionState(dev) == BluetoothProfile.STATE_CONNECTED) return true;
            } catch (Exception ignored) { }
        }
        AudioDeviceInfo bt = activeBtAudioOutput();
        if (bt != null) {
            if (Build.VERSION.SDK_INT >= 28 && dev.getAddress().equalsIgnoreCase(bt.getAddress())) return true;
            String n = dev.getName();
            CharSequence pn = bt.getProductName();
            if (n != null && pn != null && n.equalsIgnoreCase(pn.toString())) return true;
        }
        return false;
    }

    private boolean tryMediaRouterSelect(String targetName) {
        try {
            MediaRouter mr = (MediaRouter) ctx.getSystemService(Context.MEDIA_ROUTER_SERVICE);
            if (mr == null) return false;
            int count = mr.getRouteCount();
            for (int i = 0; i < count; i++) {
                MediaRouter.RouteInfo r = mr.getRouteAt(i);
                if (r == null || !r.isEnabled()) continue;
                CharSequence rn = r.getName(ctx);
                if (rn != null && targetName != null && rn.toString().toLowerCase(Locale.ROOT).contains(targetName.toLowerCase(Locale.ROOT))) {
                    mr.selectRoute(MediaRouter.ROUTE_TYPE_LIVE_AUDIO, r);
                    return true;
                }
            }
        } catch (Exception ignored) { }
        return false;
    }

    void openBluetoothSettings() {
        Intent i = new Intent(Settings.ACTION_BLUETOOTH_SETTINGS).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        if (i.resolveActivity(ctx.getPackageManager()) != null) ctx.startActivity(i);
    }

    void launchAudioUi(boolean triggerCdm, boolean openBtSettings, String nameHint) {
        Intent i = new Intent(ctx, AudioActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        if (triggerCdm) i.putExtra("trigger_cdm", true);
        if (openBtSettings) i.putExtra("open_bt_settings", true);
        if (nameHint != null && !nameHint.isEmpty()) i.putExtra("name_hint", nameHint);
        ctx.startActivity(i);
    }

    /** Official Android CompanionDeviceManager pairing picker (API 26+). */
    static void requestCompanionAssociation(Activity act, String nameHint, int reqCode, java.util.function.Consumer<String> onError) {
        try {
            CompanionDeviceManager cdm = act.getSystemService(CompanionDeviceManager.class);
            if (cdm == null) { onError.accept("CompanionDeviceManager unavailable"); return; }
            BluetoothDeviceFilter.Builder fb = new BluetoothDeviceFilter.Builder();
            if (nameHint != null && !nameHint.trim().isEmpty()) {
                fb.setNamePattern(Pattern.compile(".*" + Pattern.quote(nameHint.trim()) + ".*", Pattern.CASE_INSENSITIVE));
            }
            AssociationRequest req = new AssociationRequest.Builder()
                    .addDeviceFilter(fb.build())
                    .setSingleDevice(false)
                    .build();
            cdm.associate(req, new CompanionDeviceManager.Callback() {
                @Override public void onDeviceFound(IntentSender chooserLauncher) {
                    try {
                        act.startIntentSenderForResult(chooserLauncher, reqCode, null, 0, 0, 0);
                    } catch (Exception e) {
                        onError.accept("Chooser launch failed: " + e.getMessage());
                    }
                }
                @Override public void onFailure(CharSequence error) {
                    onError.accept(error == null ? "Association cancelled" : error.toString());
                }
            }, null);
        } catch (Exception e) {
            onError.accept(e.getMessage() == null ? e.getClass().getSimpleName() : e.getMessage());
        }
    }
}
