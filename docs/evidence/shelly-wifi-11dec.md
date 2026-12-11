# Shelly H&T Gen3 (Sawatell) — Real Wi-Fi Provisioning and HTTP Read (2026-12-11)

- **Public Device ID:** `shelly-htg3-01`
- **Model:** Shelly H&T Gen3, model `S3SN-0U12A`
- **Firmware:** `1.4.5`
- **Timestamp (UTC):** `2026-12-11T14:02:46Z`
- **Base commit SHA:** `17f1847256fd57dcc5a267f4383fd1e777be3434` (the commissioning tool, this evidence and
  the status updates were uncommitted in the working tree at run time)
- **Transport:** BLE commissioning (`WiFi.SetConfig`), then local HTTP RPC over Wi-Fi (`ShellyHtG3HttpTransport`)
- **Host:** Windows PC, StarTech BT 5.3 USB adapter; 2.4 GHz WLAN

## Procedure

1. The owner pressed `SEt` to wake the sensor.
2. `src.adapters.shelly_ht_g3_commission.commission_wifi` connected over BLE GATT and sent
   `WiFi.SetConfig` with `config.sta` (`enable: true`, the 2.4 GHz SSID, and the password read from
   a local shell variable). The password was never printed, logged, or returned by the tool.
3. The sensor answered `wifi_status: connected`, `connected: true`, `restart_required: false`.
4. `src.fabric.mdns.discover` found the `_shelly._tcp` service with `gen=3`, `app=HTG3`, `ver=1.4.5`.
5. `ShellyHtG3HttpTransport(...).read_device_info()` and `.read()` read
   `/rpc/Shelly.GetDeviceInfo` and `/rpc/Shelly.GetStatus`.
6. `ShellyHtG3(ShellyHtG3HttpTransport(...)).facts()` returned the same values with
   `source_transport: http_rpc`.

## Observed results

| Field | Value |
|---|---|
| `temperature:0.tC` | **20.8 °C** |
| `humidity:0.rh` | **52.5 %** |
| `wifi.rssi` | **-44 dBm** |
| `devicepower:0.external.present` | `true` (USB-C power) |
| `devicepower:0.battery` | `0 %`, `0.01 V` (with external power) |
| `model` / `firmware` | `S3SN-0U12A` / `1.4.5` |
| `wifi_status` from commissioning | `connected` |
| Adapter `source_transport` | `http_rpc` |
| Adapter `freshness` / `sleep_state` | `fresh` / `awake` |
| `reading_age_s` | `0` |

## Limitations observed on this unit

- One Wi-Fi session; the sensor sleeps between windows and was woken by a button press. The read
  happened while it was awake.
- Battery reads 0 % and 0.01 V while external power is present; the battery compartment was not
  inspected.
- MQTT Gen3 and passive BTHome v2 were not exercised on hardware; they remain emulator-validated.
- The private LAN address and the Wi-Fi password are not recorded here.

## Reproduce

~~~sh
python -m src.adapters.shelly_ht_g3_commission --address <BLE address> --ssid <2.4 GHz SSID> --yes
python -c "from src.adapters.shelly_ht_g3 import ShellyHtG3, ShellyHtG3HttpTransport; print(ShellyHtG3(ShellyHtG3HttpTransport('<LAN address>')).facts())"
~~~

Press `SEt` before the commissioning command, and before an HTTP read if the sensor is asleep.
