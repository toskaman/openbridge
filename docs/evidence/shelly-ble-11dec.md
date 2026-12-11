# Shelly H&T Gen3 (Sawatell) — Real Hardware BLE Read (2026-12-11)

- **Public Device ID:** `shelly-htg3-01`
- **Model:** Shelly H&T Gen3, model `S3SN-0U12A`
- **Firmware:** `1.4.5` (`20241011-121127/1.4.5-gbf870ca`)
- **Timestamp (UTC):** `2026-12-11T12:55:31Z`
- **Commit SHA:** `17f1847256fd57dcc5a267f4383fd1e777be3434`
- **Transport:** BLE GATT RPC through `ShellyHtG3BleRpcTransport` in `src/adapters/shelly_ht_g3.py`
- **Host:** Windows PC, StarTech BT 5.3 USB adapter, Realtek driver `1.9.1038.3024`

## Procedure

1. The owner pressed the `SEt` button once to wake the sensor (`sys.wakeup_reason = {boot: deepsleep_wake, cause: button}`).
2. A passive BLE scan found the sensor by its advertised name at RSSI -50 dBm.
3. `Shelly.GetStatus` was read over the GATT RPC characteristics (service `5f6d4f53-…`).
4. `Shelly.GetDeviceInfo` returned model `S3SN-0U12A` and firmware `1.4.5` over the same GATT link.
5. `ShellyHtG3(ShellyHtG3BleRpcTransport(<BLE address>)).facts()` read the same device.

## Observed results

| Field | Value |
|---|---|
| `temperature:0.tC` | **18.6 °C** |
| `humidity:0.rh` | **58.6 %** |
| `devicepower:0.external.present` | `true` (USB-C power) |
| `devicepower:0.battery` | `0 %`, `0.0 V` (observed with external power present) |
| `wifi.status` | `disconnected`, `ssid` null |
| Adapter `source_transport` | `ble_gatt_rpc` |
| Adapter `freshness` / `sleep_state` | `fresh` / `awake` |
| Adapter `model` / `firmware` | `S3SN-0U12A` / `1.4.5` |


## Limitations observed on this unit

- At the time of this BLE run the sensor was not provisioned on Wi-Fi (`wifi.status: disconnected`);
  HTTP RPC and mDNS were exercised later in [shelly-wifi-11dec.md](shelly-wifi-11dec.md). MQTT and
  passive BTHome v2 remain emulator-validated.
- One session; the raw GATT read and the adapter facts matched. The sensor sleeps between reporting windows and was woken by a button press.
- Battery reads 0 % and 0.0 V while external power is present; the run did not inspect the battery compartment.

## Reproduce

~~~sh
python -c "from src.adapters.shelly_ht_g3 import ShellyHtG3, ShellyHtG3BleRpcTransport; print(ShellyHtG3(ShellyHtG3BleRpcTransport('<BLE address>', timeout=20)).facts())"
~~~

Press `SEt` to wake the sensor before the read.
