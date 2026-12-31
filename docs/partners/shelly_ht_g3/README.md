# Shelly H&T Gen3 — Complete Integration Guide

> 🇫🇷 [Lire en français](README.fr.md)

<p align="center">
  <a href="https://sawatell.shop/"><img src="../../assets/readme/partner-sawatell.svg" width="100%" alt="Official hardware partner: Sawatell, Shelly H&amp;T Gen3 temperature and humidity sensor"></a>
</p>

<p align="center">
  <a href="https://sawatell.shop/products/shelly-plus-gen3-h-t-capteur-temperature-humidite"><img src="https://img.shields.io/badge/Shelly_H%26T_Gen3-Sawatell-2dd4bf?style=for-the-badge" alt="Shelly H&T Gen3 at Sawatell"></a>
  <a href="../../DEVICE_EVIDENCE.json"><img src="https://img.shields.io/badge/Status-REAL_HARDWARE_VERIFIED-1f2a52?style=for-the-badge" alt="Status: real hardware verified"></a>
  <a href="../../HARDWARE_TEST_MATRIX.md"><img src="https://img.shields.io/badge/Evidence-2_runs-0b5fa5?style=for-the-badge" alt="Two verified runs"></a>
</p>

This page is the full integration guide for the **Shelly H&T Gen3** temperature and humidity sensor, sent to
OpenBridge by hardware partner **[Sawatell](https://sawatell.shop/)** (Poitiers, France). It walks from an
unopened box to a verified local reading, then to the 5-minute reporting cadence requested for the Sawatell test
bench, local HTTP and MQTT collection, and CI/CD checks.

The guide is written for a developer who has never seen the sensor. Every command is ready to copy once you
replace the placeholders. Every status is labelled: **verified on real hardware**, **validated on the emulator**,
or **planned**.

## At a glance

| Item | Value |
|---|---|
| Device | Shelly H&T Gen3, model `S3SN-0U12A`, firmware `1.4.5` on the bench unit |
| Partner | [Sawatell](https://sawatell.shop/), official product page [Shelly Plus / Gen3 H&T](https://sawatell.shop/products/shelly-plus-gen3-h-t-capteur-temperature-humidite) |
| Measured on the real unit | BLE GATT: 18.6 °C, 58.6 % RH. Wi-Fi HTTP: 20.8 °C, 52.5 % RH, RSSI -44 dBm (first run); 20.2 °C, 52.2 % RH, RSSI -46 dBm and a `VERIFIED` Companion screen (cross-device run). 11 Dec 2026 |
| Transports | Local HTTP RPC, BLE GATT RPC, passive BLE BTHome v2, Gen3 MQTT, mDNS discovery |
| Writes | Off by default; one reversible display setting (C/F) is opt-in; Wi-Fi setup is a separate command |
| Network | 2.4 GHz Wi-Fi only; no cloud account, no hub |
| Python | 3.12 or newer; standard library only (BLE needs the optional `bleak` package) |
| Evidence | [BLE run](../../evidence/shelly-ble-11dec.md) · [Wi-Fi run](../../evidence/shelly-wifi-11dec.md) · [registry](../../DEVICE_EVIDENCE.json) |

## Contents

1. [What the integration does](#1-what-the-integration-does)
2. [How it works](#2-how-it-works)
3. [Requirements](#3-requirements)
4. [Install OpenBridge](#4-install-openbridge)
5. [Find the sensor](#5-find-the-sensor)
6. [Read over Bluetooth LE](#6-read-over-bluetooth-le)
7. [Join the Wi-Fi network](#7-join-the-wi-fi-network-one-time-opt-in)
8. [Read over local HTTP](#8-read-over-local-http)
9. [Reporting cadence on USB power](#9-reporting-cadence-on-usb-power-5-minutes)
10. [MQTT](#10-mqtt-optional)
11. [Passive BTHome v2](#11-passive-bthome-v2-optional)
12. [Use the sensor in OpenBridge](#12-use-the-sensor-in-openbridge)
13. [Test bench and CI](#13-test-bench-and-ci)
14. [Troubleshooting](#14-troubleshooting)
15. [Security and privacy](#15-security-and-privacy)
16. [Evidence](#16-evidence)
17. [Support](#17-support)

## 1. What the integration does

OpenBridge reads the sensor **on your own network** and adds freshness, sleep state and provenance metadata.
It never invents a measurement and never changes the device on its own.

### Supported transports

| Transport | Direction | What OpenBridge reads | Status on real hardware |
|---|---|---|---|
| **Local HTTP RPC** | LAN pull | `Shelly.GetStatus`, `Shelly.GetDeviceInfo`, `HT_UI.GetConfig` | **Verified** 11 Dec 2026 |
| **mDNS** (`_shelly._tcp`) | LAN discovery | IP, port, `gen`, `app`, firmware version, device id (hashed in the graph) | **Verified** 11 Dec 2026 |
| **BLE GATT RPC** | Local read-only client | `Shelly.GetStatus`, `Shelly.GetDeviceInfo` | **Verified** 11 Dec 2026 |
| **Passive BLE BTHome v2** | Local passive scan | Temperature, humidity, battery, external power | Decoder emulator-tested; no BTHome advertisement observed on this model |
| **Gen3 MQTT** | Local broker subscription | `status/temperature:0`, `status/humidity:0`, `status/devicepower:0`, `status/wifi`, `events/rpc` | Emulator-validated; real broker planned |

### What OpenBridge can and cannot do

- ✅ Read temperature, humidity, battery level and voltage, external power, Wi-Fi RSSI, model and firmware.
- ✅ Report `freshness`, `sleep_state`, `reading_age_s`, `last_seen_utc` and `source_transport` with every reading.
- ✅ Discover the sensor over mDNS or Bluetooth LE.
- ✅ Change the display unit (C/F) only with `allow_writes=True`, with a read-back and an exact Undo; the runtime keeps writes off.
- ✅ Join a 2.4 GHz Wi-Fi network once, through a separate opt-in command.
- ❌ Change firmware, reboot, reset, or edit MQTT, cloud, BLE, webhooks, scripts, schedules or any other setting.
- ❌ Read while the sensor is in deep sleep. OpenBridge returns the last known reading, clearly aged.

## 2. How it works

The sensor sleeps between wake windows to save battery and avoid self-heating. HTTP port 80 is closed while it
sleeps. OpenBridge treats sleep as a normal state, not an error.

| Step | What happens |
|---|---|
| Discovery | mDNS advertises `_shelly._tcp`; BLE advertises the device name `ShellyHTG3-…` |
| Read | The adapter calls the HTTP RPC or the BLE GATT transport and parses only allow-listed fields |
| Validation | Temperature is bounded to -40…85 °C, humidity to 0…100 %, RSSI to -120…0 dBm |
| Cache | The last valid reading is kept with a monotonic age and an RFC 3339 UTC timestamp |
| Output | `facts()` returns the readings plus freshness metadata; raw `id`, MAC and LAN IP stay private |

The runtime never serves a cached value as if it were live. A sleeping sensor gives `sleep_state:
sleeping_cached` with `reading_age_s`, or `sleeping_no_data` when nothing was ever read.

## 3. Requirements

- **Sensor:** Shelly H&T Gen3 (model `S3SN-0U12A`). Other Shelly Gen3 models are not covered by this adapter.
- **Power:** 4 AA (LR6) 1.5 V batteries, or USB-C power for bench work. USB-C changes the reporting mode.
- **Network:** a 2.4 GHz Wi-Fi network. The H&T Gen3 does not join 5 GHz networks.
- **Host:** Windows, Linux or macOS with Python 3.12 or newer.
- **Bluetooth (optional):** a Bluetooth LE adapter (4.2 or newer) and the optional dependency `bleak>=3.1.0,<4`.
- **Access:** the sensor must be physically reachable to press its `SEt` button once.

## 4. Install OpenBridge

~~~sh
git clone https://github.com/toskaman/openbridge.git
cd openbridge
python -m pip install -e .
python -m pip install "bleak>=3.1.0,<4"   # only for BLE GATT and BLE commissioning
python -m src.cli --version
~~~

OpenBridge runs from the clone; a wheel install is not supported because the application reads files next to
the code. No cloud account is needed.

## 5. Find the sensor

### mDNS

Wake the sensor with a short press on `SEt`, then run a bounded browse:

~~~sh
python -c "from src.fabric import mdns; import json; print(json.dumps(mdns.discover(services=['_shelly._tcp']), indent=2))"
~~~

A healthy answer contains an `instances` entry with `gen: 3`, `app: HTG3`, the firmware version, the port and the
private address. The browse output can also contain the raw device id; OpenBridge hashes it before it enters the
graph. The address is used locally and is never written to public documents.

### Bluetooth LE

A passive BLE scan shows the advertised name `ShellyHTG3-…` while the sensor is awake. On Windows, use a
Bluetooth LE adapter (4.2 or newer) with the correct driver; see [Troubleshooting](#14-troubleshooting). Keep the
BLE address private.

## 6. Read over Bluetooth LE

BLE works without Wi-Fi and without any account. It only works while the sensor is awake.

~~~sh
python -c "from src.adapters.shelly_ht_g3 import ShellyHtG3, ShellyHtG3BleRpcTransport; d=ShellyHtG3(ShellyHtG3BleRpcTransport('<BLE address>', timeout=20)); print(d.facts())"
~~~

Expected output shape (values from the 11 Dec 2026 run):

~~~text
[{'name': 'temperature_c', 'value': 18.6, 'unit': 'C'},
 {'name': 'humidity_pct', 'value': 58.6, 'unit': '%'},
 {'name': 'external_power', 'value': True, 'unit': ''},
 {'name': 'source_transport', 'value': 'ble_gatt_rpc', 'unit': ''},
 {'name': 'freshness', 'value': 'fresh', 'unit': ''},
 {'name': 'sleep_state', 'value': 'awake', 'unit': ''}]
~~~

If the sensor sleeps during the connection, the transport raises `ShellyHtG3Sleeping`. That is expected. Press
`SEt` and read again.

## 7. Join the Wi-Fi network (one-time, opt-in)

The adapter is read-only and never changes Wi-Fi. For the first setup only, a separate command sends
`WiFi.SetConfig` over BLE with the station SSID, the password and `enable: true`.

### Before you start

1. Use a **2.4 GHz** network. A 5 GHz-only network will fail.
2. Press `SEt` once to wake the sensor.
3. Have the BLE address ready.

### Run the command

~~~sh
python -m src.adapters.shelly_ht_g3_commission --address <BLE address> --ssid <2.4 GHz SSID> --yes
~~~

The command prompts for the Wi-Fi password. For scripts, read one line from stdin instead:

~~~sh
printf '%s\n' "$WIFI_PASSWORD" | python -m src.adapters.shelly_ht_g3_commission --address <BLE address> --ssid <2.4 GHz SSID> --password-stdin --yes
~~~

### What the command writes

- It sends only `config.sta` (SSID, password, `enable: true`), then polls `Shelly.GetStatus` until the sensor
  reports an IP address or the settle time expires.
- It never reboots, updates firmware, or changes any other setting.
- The password is never logged, stored or returned.
- On the bench unit the answer was `wifi_status: connected`, `connected: true`, `restart_required: false`.
- If confirmation fails, the configuration stays stored. Wake the sensor and run the command again to check it.

## 8. Read over local HTTP

With Wi-Fi joined, read the sensor by its LAN address:

~~~sh
python -c "from src.adapters.shelly_ht_g3 import ShellyHtG3, ShellyHtG3HttpTransport; print(ShellyHtG3(ShellyHtG3HttpTransport('<LAN address>')).facts())"
~~~

The first Wi-Fi read on the bench returned **20.8 °C**, **52.5 % RH**, **RSSI -44 dBm**, with
`source_transport: http_rpc`, `freshness: fresh`, `sleep_state: awake` and `reading_age_s: 0`.

### Freshness and sleep states

| Field | Meaning |
|---|---|
| `freshness: fresh` | The reading is inside the transport TTL (15 min on USB power, 2 h on battery) |
| `freshness: stale` | The reading is valid but older than the TTL; show it as aged, never as live |
| `sleep_state: awake` | The sensor answered during this read |
| `sleep_state: sleeping_cached` | The sensor did not answer; the last valid reading is returned with its age |
| `sleep_state: sleeping_no_data` | The sensor did not answer and no reading exists; `facts()` is empty |
| `reading_age_s` | Seconds since the last valid reading, from a monotonic clock |
| `source_transport` | `http_rpc`, `ble_gatt_rpc`, `ble_bthome_v2`, `mqtt_gen3` or `http_push` |

An empty answer is honest: OpenBridge never substitutes `0 °C` or `0 %` for a missing measurement.

## 9. Reporting cadence on USB power (5 minutes)

Sawatell asked for **one report every 5 minutes on USB-C power**, to validate local HTTP and MQTT collection, a
predictable CI/CD bench and cross-device automation tests. Shelly documents this as the **USB-powered mode**: the
sensor reports every 5 minutes **regardless of whether the temperature or humidity thresholds are met**. The
interval is fixed by the firmware, so there is no 5-minute setting to change.

On battery, the behaviour is different: a periodic report every 2 hours plus reports triggered when a threshold is
crossed. The bench therefore validates the USB cadence; threshold reporting is a separate battery-mode test if
needed.

**Status: documented behaviour; the 60-minute acceptance run was started on 11 December 2026 at 16:49 local and was still pending at the time of writing. It has not produced a PASS.** This section is a protocol, not a measured result. Sources: [Shelly wake-up schemes](https://support.shelly.cloud/en/support/solutions/articles/103000226308-wake-up-schemes-and-data-reporting-for-shelly-plus-h-t-and-shelly-gen3-h-t-devices) · [Shelly H&T Gen3 specifications](https://www.shelly.com/products/shelly-h-t-gen3-1).

### What the sensor does

- On USB-C power, `DevicePower:0.external.present` is `true` and the sensor reports every 5 minutes, without
  waiting for a threshold change.
- On battery, it wakes at set intervals, reports every 2 hours, and sends an extra report when a temperature or
  humidity threshold is crossed.
- The 5-minute USB interval is pre-set by the firmware; OpenBridge does not change it.
- The sensor keeps sleeping between windows, so an HTTP request can time out even when the cadence is correct.

### What OpenBridge does

- The read-only adapter **observes** the cadence; it does not change the device's sleep or report configuration.
- Every successful read refreshes the cache; every timeout returns the cached reading with an honest age.
- On USB power, the fresh window is 15 minutes, so a 5-minute cadence stays `fresh` between reports.
- For continuous collection, prefer MQTT (the broker receives every report) over tight HTTP polling.

### Bench acceptance test

1. Power the sensor over USB-C and press `SEt` once.
2. Start the collector: MQTT subscription, or an HTTP poll every 30 s that tolerates `ShellyHtG3Sleeping`.
3. Record 60 minutes of timestamps with no manual wake-up.
4. Compare the gaps between reports with the table below.

| Check | Pass condition |
|---|---|
| Samples | At least 10 successful reports in 60 min |
| Median interval | 300 s ± 10 % (270–330 s) |
| Largest gap | 600 s or less |
| Data honesty | No fabricated value during a timeout; `reading_age_s` increases until the next report |
| Freshness | Each new report returns `freshness: fresh` and `sleep_state: awake` |
| Unconditional reports | The 5-minute reports continue with no temperature or humidity change |

Record the result in a new evidence file and in `docs/DEVICE_EVIDENCE.json`. Until then, the 5-minute value is a
bench target, not a verification. The full protocol, including the Zigbee work, is in the
[Sawatell test bench plan](../sawatell/BENCH_PLAN.md).

### Cross-device result (11 Dec 2026)

After one `SEt` press, the live HTTP read returned **20.2 °C / 52.2 % RH / RSSI -46 dBm**, with `fresh/awake` and
USB power. A bounded mDNS browse found `_shelly._tcp` and registered the sensor in the fabric graph. The
`companion_show_sensors` action was `BLOCKED` before that registration and **`VERIFIED`** after it; the paired
Companion displayed `20.2°C · 52.2% · USB`. The full receipt, including the other device results and the exact
limitations, is in [the cross-device evidence](../../evidence/wifi-cross-device-11dec.md).

This run confirms the end-to-end Shelly → OpenBridge → Companion path over local Wi-Fi. It does **not** confirm
the 5-minute cadence: the 60-minute collector was still pending, and HTTP polling cannot wake the sensor. Prefer
MQTT with retained status for the Sawatell cadence, and keep HTTP as an on-demand read.

## 10. MQTT (optional)

MQTT is the best collector for a 5-minute cadence, because the broker receives each report instead of polling a
sleeping HTTP port.

1. The owner enables MQTT on the sensor (Shelly app or web interface) and points it at a local broker. OpenBridge
   never changes this setting.
2. OpenBridge subscribes read-only to `<prefix>/status/temperature:0`, `<prefix>/status/humidity:0`,
   `<prefix>/status/devicepower:0`, `<prefix>/status/wifi` and `<prefix>/events/rpc`.
3. Retained readings survive sleep; the adapter keeps cached values with `max_age=None`.

Status: parser, loopback TCP MQTT 3.1.1 ingest, and Home Assistant loopback E2E (`sensor.shelly_ht_g3_*`) are
**emulated / simulated** (`EMULATED / SIMULATED + HA`, not real hardware) — see
[sawatell-simulated-suite-11dec.md](../../evidence/sawatell-simulated-suite-11dec.md) and the companion Home
Assistant MQTT config [ha_sawatell_mqtt.yaml](../sawatell/tests/homeassistant/ha_sawatell_mqtt.yaml). Both the live
60-minute USB-C cadence run and the physical Mosquitto broker run remain **planned**; see the
[Sawatell test bench plan](../sawatell/BENCH_PLAN.md). The generic setup is in the [MQTT guide](../../MQTT.md).

## 11. Passive BTHome v2 (optional)

OpenBridge includes a decoder for unencrypted BTHome v2 service data (`0xFCD2`) from Shelly sensors. Shelly
documents Bluetooth on the H&T Gen3 for inclusion, and no BTHome advertisement has been captured from this unit, so
treat this path as **unverified on this model**. If a capture shows BTHome, OpenBridge decodes temperature,
humidity, battery, battery voltage and external power, and flags `bthome_encrypted` without guessing when
encryption is on.

- No Wi-Fi and no account are needed.
- The host BLE radio must be on, and the sensor must advertise BTHome.
- Status: decoder and ingest are **validated on the emulator**; a real BTHome capture is planned.
- A repeated beacon with the same `packet_id` does not refresh freshness artificially.

## 12. Use the sensor in OpenBridge

The runtime exposes the read-only primitive `shelly_ht_g3_read`. It returns the same facts, the source label,
the freshness metadata and a short summary such as `USB · 20.8 C · 52.5 %`.

Start the local server in one terminal. It keeps running; press `Ctrl+C` there to stop it:

~~~sh
python -m src.cli serve --port 18765
~~~

Open `http://127.0.0.1:18765` for the local page. The reading comes from the runtime primitive
`shelly_ht_g3_read`, which OpenBridge's sensor features and the paired Companion use (`companion_show_sensors`). If
port 18765 is already used, add `--port 18766` and open the matching address.

In a second terminal, check discovery from the CLI:

~~~sh
python -m src.cli devices discover --providers mdns,ble
python -m src.cli devices list
python -m src.cli devices inspect "<device name>"
~~~

Use the `label` value shown by `devices list`, in quotes; the `key` value is not accepted. `devices list` reads
the CLI snapshot written by `devices discover`, and the page does not read it. Discovery can need a wake window;
press `SEt` if the sensor is asleep.

> **Companion screen:** a press from a Companion now pins its own `relay_id`, so the screen stays on that phone.
> For a direct call, pass an explicit `relay_id`; with several online Companions OpenBridge refuses with
> `AMBIGUOUS_RELAY` instead of selecting the first one. This is unit-tested; it was not re-run on two physical phones.
> Registration in the fabric graph is required: a successful direct adapter read alone is not enough.

Examples of automations the sensor can feed, with the owner's approval:

- Ambient temperature above 24 °C: show an alert on the paired phone or watch, and propose to lower the heating.
- Humidity above 65 %: ask to air the room, with a reminder if the level stays high.
- USB power lost: report that the sensor is now on battery, so the expected cadence changes.

These are examples, not claims of tested automations on this unit. OpenBridge still requires consent for any
action that changes another device, and it reads the other device back after the action.

### On a mixed reality headset

While the Spatial Gateway runs, it asks the sensor every second, because on USB power it answers for about 4 s
every 6 minutes or so. This was measured on the real sensor in the night of 30 to 31 Dec 2026, and the gateway caught
two reports, 6 minutes apart: 20.4 °C, 60.1 % RH, then 20.5 °C, 59.7 % RH. Between two reports the headset receives the last reading with the time it was taken,
for 24 hours at most, and the state `asleep`. The gateway reads only; it changes no setting of the sensor.

## 13. Test bench and CI

Focused tests for this integration:

~~~sh
python -m pytest tests/partners/test_shelly_ht_g3.py tests/partners/test_shelly_ht_g3_commission.py tests/runtime/test_primitives.py tests/fabric/test_ble_discovery.py tests/fabric/test_mqtt.py -v
~~~

Simulated & Home Assistant loopback pre-validation suites (`EMULATED / SIMULATED + HA` — not real hardware, pending
the live 60-minute USB-C cadence and physical Mosquitto broker runs; documented in
[sawatell-simulated-suite-11dec.md](../../evidence/sawatell-simulated-suite-11dec.md) with
[ha_sawatell_mqtt.yaml](../sawatell/tests/homeassistant/ha_sawatell_mqtt.yaml)):

~~~sh
python -m pytest tests/unit/test_shelly_cadence_simulated.py tests/fabric/test_mqtt_z2m_sensors.py docs/partners/sawatell/tests/e2e/test_shelly_mqtt_and_ha.py docs/partners/sawatell/tests/e2e/test_sonoff_zigbee_and_ha.py -v
~~~

Repository-wide checks used by CI:

~~~sh
python -m unittest discover -s tests
python -m dev.device_registry --check
python -m dev.check_docs
~~~

The hardware compatibility report is generated from `docs/DEVICE_EVIDENCE.json`; run
`python -m dev.device_registry --render` after adding evidence, never edit the matrix by hand. The bench plan
lists the planned CI job that measures the 5-minute cadence and stores a receipt for each run.

## 14. Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| mDNS and HTTP find nothing | The sensor is in deep sleep and port 80 is closed | Press `SEt`, then retry during the wake window |
| `ShellyHtG3Sleeping` | Normal deep sleep | Use the cached reading and its `reading_age_s`, or retry after a wake |
| Wi-Fi commissioning fails | 5 GHz network, wrong password, or the sensor slept | Use a 2.4 GHz network, check the password, press `SEt` and retry |
| Windows BLE scan sees no advertisement | Generic Microsoft driver on some Realtek adapters | Install Realtek `1.9.1038.3024` for the StarTech BT 5.3 adapter (`VID_14B0` / `PID_047A`), then re-enumerate it |
| Battery shows `0 %` and `0.01 V` | External USB-C power is present on this unit | Read `external_power: true`; do not treat `0 %` as an empty battery |
| A read returns `[]` | No reading was ever observed and the sensor is asleep | Wake it once; `facts()` is empty on purpose rather than fabricated |

## 15. Security and privacy

- **Read-only by default** (`allow_writes=False`). The runtime primitive refuses writes.
- **Policy refusals:** firmware, OTA, reboot, factory reset, Wi-Fi, MQTT, cloud, auth, BLE, webhooks, scripts,
  KVS and schedules are refused before any request is sent.
- **Two explicit opt-ins:** the display unit (C/F) is a reversible setting that needs `allow_writes=True`, with a
  read-back and an exact Undo; the separate Wi-Fi commissioning command needs `--yes` and writes only the
  station SSID and password.
- **LAN only:** HTTP requests go to local addresses, with no 3xx redirects and a 4 s timeout.
- **Private by default:** the raw `id`, the MAC address and the LAN IP are excluded from `facts()` and public
  evidence, and the graph uses a salted `opaque('shelly_id', …)` identity. **Fixed 11 Dec 2026:** when an mDNS
  label would expose the host name or MAC (`shellyhtg3-<mac>`, a bare 12-hex MAC, or colon/hyphen forms), it is
  replaced by `Shelly H&T Gen3`; a non-identifying friendly TXT name is kept. The host is hashed in the graph;
  the raw id/MAC is not stored. Regression: `tests/unit/test_discovery.py` covers both merge orders and the three
  MAC forms. This fix is unit-tested, not re-run against the live sensor.
- **Secrets:** the Wi-Fi password is read from a prompt or stdin, used once, and never logged or stored.

## 16. Evidence

| Run | What was measured | Record |
|---|---|---|
| BLE GATT, 11 Dec 2026 | 18.6 °C, 58.6 % RH, model `S3SN-0U12A`, firmware `1.4.5`, external power | [shelly-ble-11dec.md](../../evidence/shelly-ble-11dec.md) |
| Wi-Fi + HTTP + mDNS, 11 Dec 2026 | 20.8 °C, 52.5 % RH, RSSI -44 dBm, `wifi_status: connected`, mDNS `HTG3` | [shelly-wifi-11dec.md](../../evidence/shelly-wifi-11dec.md) |
| Cross-device Wi-Fi, 11 Dec 2026 | 20.2 °C, 52.2 % RH, RSSI -46 dBm; mDNS `_shelly._tcp`; `companion_show_sensors` `VERIFIED` on the Companion | [wifi-cross-device-11dec.md](../../evidence/wifi-cross-device-11dec.md) |
| Simulated & HA loopback pre-validation, 11 Dec 2026 (`EMULATED / SIMULATED + HA` — NOT real hardware) | 60-min simulated cadence (12 reports, 300 s median), loopback TCP MQTT 3.1.1, HA E2E + [ha_sawatell_mqtt.yaml](../sawatell/tests/homeassistant/ha_sawatell_mqtt.yaml) (pending live 60-min & physical Mosquitto runs) | [sawatell-simulated-suite-11dec.md](../../evidence/sawatell-simulated-suite-11dec.md) |

The BLE and first Wi-Fi runs are `VERIFIED` in [DEVICE_EVIDENCE.json](../../DEVICE_EVIDENCE.json) and appear in
the generated [HARDWARE_TEST_MATRIX.md](../../HARDWARE_TEST_MATRIX.md). The cross-device run above is a bench
receipt and does not change the registry. Passive BTHome v2, loopback MQTT, the 60-minute simulated cadence, and
the Home Assistant loopback suite remain **emulated / simulated** (they do not alter the registry) pending the live
60-minute USB-C and physical Mosquitto runs.

## 17. Support

- **Hardware and product:** [Sawatell](https://sawatell.shop/), the [Shelly Plus / Gen3 H&T product page](https://sawatell.shop/products/shelly-plus-gen3-h-t-capteur-temperature-humidite).
- **Integration:** [info@lepcpro.fr](mailto:info@lepcpro.fr), with the exact command, the output and the sensor's
  firmware version. Never send the Wi-Fi password or the private LAN address.
- **Partner commitments:** [Sawatell × OpenBridge](../SAWATELL.md) · [commitments](../COMMITMENTS.md) · [test bench plan](../sawatell/BENCH_PLAN.md) · [improvement backlog](IMPROVEMENTS.md).

<p align="center"><sub>Built with the OpenBridge integration kit under Apache 2.0. Shelly H&T Gen3 provided by Sawatell. English is the canonical version of this guide.</sub></p>
