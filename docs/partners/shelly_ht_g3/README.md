# Shelly H&T Gen3 — OpenBridge Integration

> 🇫🇷 [Lire en français](README.fr.md)

Hardware partner: **[Sawatell](https://sawatell.shop/)** — product page:
**[Shelly Plus / Gen3 H&T](https://sawatell.shop/products/shelly-plus-gen3-h-t-capteur-temperature-humidite)**
(see also [Sawatell × OpenBridge](../SAWATELL.md)).

> **Validation status:** `SIMULATED_VERIFIED` (emulator, loopback HTTP RPC, BTHome v2 frame vectors,
> fake-broker MQTT Gen3, mDNS discovery, and runtime primitive tests). Real-hardware evidence will
> be recorded in [DEVICE_EVIDENCE.json](../../DEVICE_EVIDENCE.json) and published in
> [HARDWARE_TEST_MATRIX.md](../../HARDWARE_TEST_MATRIX.md) only after a verified run on the physical sensor.

## Supported transports

| Transport | Mode | Details | Deep-sleep behavior |
|---|---|---|---|
| **Shelly Gen3 HTTP RPC** | Local LAN pull (read-only by default) | `GET /rpc/Shelly.GetStatus`, `GET /rpc/Shelly.GetDeviceInfo`, `GET /rpc/HT_UI.GetConfig` (LAN-only, no 3xx redirects) | Timeouts while asleep fall back to the last-known cache with `reading_age_s`, `last_seen_utc`, `freshness`, and `sleep_state` — never fabricated |
| **Passive BLE + BTHome v2** | Local passive scan (`0xFCD2`) | Decodes unencrypted BTHome v2 service data (`temperature_c`, `humidity_pct`, `battery_pct`, `battery_v`, `external_power`); flags `bthome_encrypted` without guessing | Works while Wi-Fi is asleep when BTHome beacons are active and host BLE radio is enabled |
| **MQTT Gen2+/Gen3** | Local LAN broker (read-only) | Subscribes to `<prefix>/status/temperature:0`, `humidity:0`, `devicepower:0`, `wifi`, and `<prefix>/events/rpc` ([MQTT guide](../../MQTT.md)) | Preserves cached retained readings across sleep (`max_age=None`); emulator-validated, real Mosquitto broker not yet tested |
| **mDNS (`_shelly._tcp`)** | Local LAN passive discovery | Discovers IP, port, and salted `shelly_id` during wake windows | Non-blocking opportunistic probe classifies sleeping timeouts without failing discovery |

## Deep-sleep and wake-up procedure

Shelly H&T Gen3 sleeps between reporting windows to avoid self-heating and preserve battery life, closing HTTP port 80 while asleep:

1. **Button wake (`SEt`)**: press the physical button on the back/inside the enclosure (labeled `SEt`) to wake the sensor immediately for configuration or an instant local HTTP RPC / mDNS read.
2. **USB-C external power**: powering the sensor via USB-C sets `external_power = true` (`DevicePower:0.external.present`), which shortens the wake/report interval (typically every 5 minutes when powered over USB-C). The USB port is used for power only — OpenBridge does not use a serial console or flashing path.
3. **Honest caching**: when HTTP port 80 times out during deep sleep, OpenBridge never invents a reading (`0 °C` / `0 %`). If no reading has been observed yet, it reports `sleep_state = sleeping_no_data` with empty facts; if a prior reading exists, it reports `sleep_state = sleeping_cached` with `reading_age_s`, `last_seen_utc`, and `freshness` (`fresh` vs `stale`).

## Safety, privacy, and policy

- **Read-only by default** (`allow_writes=False`): runtime primitive `shelly_ht_g3_read` only reads measurements and freshness metadata.
- **Refused by `POLICY`**: firmware updates, OTA, reboot, factory reset, Wi-Fi, MQTT, Cloud, Auth, BLE, webhooks, scripts, KVS, and schedules are refused before any network request is sent.
- **Private by default**: raw `id`, MAC address, and private LAN IP are excluded from `facts()`, graph snapshots, and public evidence; graph identity uses salted `opaque('shelly_id', ...)`.

## Files and verification

- Adapter: [src/adapters/shelly_ht_g3.py](../../../src/adapters/shelly_ht_g3.py)
- Emulator: [src/adapters/shelly_ht_g3_emulator.py](../../../src/adapters/shelly_ht_g3_emulator.py)
- Graph ingest: [src/fabric/shelly_ht_g3_ingest.py](../../../src/fabric/shelly_ht_g3_ingest.py)
- Tests: [tests/partners/test_shelly_ht_g3.py](../../../tests/partners/test_shelly_ht_g3.py)

~~~sh
python -m pytest tests/partners/test_shelly_ht_g3.py tests/runtime/test_primitives.py tests/fabric/test_ble_discovery.py tests/fabric/test_mqtt.py -v
~~~
