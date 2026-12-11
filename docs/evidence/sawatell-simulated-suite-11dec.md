# Sawatell × OpenBridge — Simulated & Home Assistant Loopback Pre-Validation Suite (2026-12-11)

> 🇫🇷 [Lire en français](sawatell-simulated-suite-11dec.fr.md)

> **EMULATED / SIMULATED & HOME ASSISTANT LOOPBACK PRE-VALIDATION (NOT REAL HARDWARE)**
>
> Every result in this document comes from deterministic device emulators, a loopback TCP MQTT 3.1.1 broker, and a Home Assistant loopback harness. **None of the runs below are physical hardware measurements**, and none add `VERIFIED` entries to [DEVICE_EVIDENCE.json](../DEVICE_EVIDENCE.json) or [HARDWARE_TEST_MATRIX.md](../HARDWARE_TEST_MATRIX.md).
>
> Physical hardware (**SONOFF SNZB-02LD**, **SONOFF SNZB-06P**, and the **Zigbee 3.0 coordinator**) is expected in the coming weeks, and the **60-minute live USB-C cadence** and **physical Mosquitto broker** runs on the **Shelly H&T Gen3** remain **planned** on the bench. Every simulated and Home Assistant scenario below is ready to be re-executed directly on the physical hardware upon arrival without changing the pass/fail acceptance gates.

- **Classification:** `EMULATED / SIMULATED & HOME ASSISTANT LOOPBACK PRE-VALIDATION (NOT REAL HARDWARE)`
- **Hardware partner:** [Sawatell](https://sawatell.shop/) (Poitiers, France)
- **Date (UTC):** `2026-12-11`
- **Devices modeled:** Shelly H&T Gen3 (`S3SN-0U12A`, firmware `1.4.5`), SONOFF `SNZB-02LD`, SONOFF `SNZB-06P`, SONOFF `ZBDongle-E` (Zigbee 3.0 coordinator)
- **Transports exercised (emulated/loopback):** Emulated HTTP RPC (`ShellyHtG3Emulator`), loopback TCP MQTT 3.1.1 broker (`ShellyGen3Sensor`, `Zigbee2MqttSensor`), Home Assistant loopback E2E (`ZHA` / `Zigbee2MQTT` + MQTT sensor YAML)
- **Registry impact:** None — real-hardware claims stay strictly limited to [shelly-ble-11dec.md](shelly-ble-11dec.md) and [shelly-wifi-11dec.md](shelly-wifi-11dec.md)

## Hardware arrival and real-bench status

| Bench scope | Physical hardware status | Simulated & Home Assistant pre-validation |
|---|---|---|
| Shelly H&T Gen3 — BLE GATT, Wi-Fi commissioning, HTTP RPC, mDNS | `REAL_HARDWARE_VERIFIED` (11 Dec 2026) | Covered by unit/partner suites |
| Milestone 1 — Shelly H&T Gen3 60-min USB-C 5-min cadence | **Planned** (live 60-min capture pending on the bench) | `EMULATED / SIMULATED + HA` pre-validated (`test_shelly_cadence_simulated.py`) |
| Milestone 2 — Shelly H&T Gen3 Mosquitto MQTT + cross-device HA flows | **Planned** (physical Mosquitto broker run pending) | `EMULATED / SIMULATED + HA` pre-validated (`test_shelly_mqtt_and_ha.py`) |
| Milestone 3 — SONOFF `SNZB-02LD`, `SNZB-06P`, Zigbee 3.0 coordinator (`ZBDongle-E`) | **Planned** (physical hardware expected in the coming weeks) | `EMULATED / SIMULATED + HA` pre-validated (`test_mqtt_z2m_sensors.py`, `test_sonoff_zigbee_and_ha.py`) |
| Home Assistant MQTT YAML config | Ready to point at physical Mosquitto + Zigbee2MQTT upon arrival | Pre-validated in [ha_sawatell_mqtt.yaml](../partners/sawatell/tests/homeassistant/ha_sawatell_mqtt.yaml) |

## Milestone 1 (Simulated) — Shelly H&T Gen3 60-minute USB-C 5-minute cadence

- **Modules exercised:** `ShellyHtG3Emulator`, [scripts/verify/shelly_cadence.py](../../scripts/verify/shelly_cadence.py), `tests/unit/test_shelly_cadence_simulated.py`
- **Scope:** Simulated 60-minute USB-C capture validating the exact receipt generator and acceptance thresholds defined in the [Sawatell test bench plan](../partners/sawatell/BENCH_PLAN.md).

| Invariant | Bench threshold | Simulated result (`EMULATED / SIMULATED`) |
|---|---|---|
| Report count in 60 min | At least 10 reports | **12 reports** collected (one per 5-minute wake window) |
| Median interval | 300 s ± 10 % (270–330 s) | **300 s** median |
| Maximum gap | 600 s or less | **300 s** (<= 600 s) |
| Unconditional reporting | Continues with constant temperature and humidity | Confirmed: all 12 USB-mode reports emitted at constant temperature and humidity |
| Sleep honesty | No fabricated value during deep sleep; monotonic age | Confirmed: `ShellyHtG3Sleeping` handled honestly; cached readings age until wake; empty state returns `sleeping_no_data` |
| USB freshness TTL | 15-minute (900 s) USB TTL; wake readings `fresh` | Confirmed: every wake report is `fresh` / `awake`, expiring cleanly past 900 s |
| Privacy (zero PII) | No SSID, password, raw device id, MAC, or LAN IP | Confirmed: zero PII in adapter output, logs, and JSON cadence receipt |

~~~sh
python -m pytest tests/unit/test_shelly_cadence_simulated.py -v
~~~

## Milestone 2 (Simulated + HA) — Loopback TCP MQTT 3.1.1 & Home Assistant E2E (Shelly H&T Gen3)

- **Modules exercised:** Loopback TCP MQTT 3.1.1 broker, `ShellyGen3Sensor` (`src/adapters/mqtt.py`, `src/fabric/mqtt_ingest.py`), Home Assistant loopback E2E (`docs/partners/sawatell/tests/e2e/test_shelly_mqtt_and_ha.py`)
- **Scope:** Full local MQTT ingest over a real loopback TCP MQTT 3.1.1 socket paired with Home Assistant entity synchronization (`sensor.shelly_ht_g3_*`) and consent-gated cross-device actions.

| Invariant | Expected behaviour | Simulated + HA result (`EMULATED / SIMULATED + HA`) |
|---|---|---|
| Loopback TCP MQTT 3.1.1 ingest | Parse `status/temperature:0`, `status/humidity:0`, `status/devicepower:0`, `status/wifi`, `events/rpc` and retained messages across sleep | Confirmed over loopback TCP MQTT 3.1.1 broker with `ShellyGen3Sensor` |
| Home Assistant entity mapping | Expose Shelly readings via `sensor.shelly_ht_g3_*` entities | Confirmed in Home Assistant loopback E2E |
| Read-only enforcement | Sensor adapter and runtime primitive block writes by default (`allow_writes=False`) | Confirmed: unauthorized write attempts refused before transmission |
| Warm room cross-device HA action (`> 24 °C`) | Trigger cross-device HA action only after explicit consent, verify read-back, support exact Undo | Confirmed: consent required, post-action state read back and verified, exact Undo restores prior state |
| Humid room cross-device HA action (`> 65 %`) | Trigger cross-device HA action only after explicit consent, verify read-back, support exact Undo | Confirmed: consent required, post-action state read back and verified, exact Undo restores prior state |
| Freshness and power-loss guards | Surface stale values and USB-to-battery transitions honestly without fabricating live data | Confirmed: stale TTL and `external_power: false` transitions propagated cleanly |

~~~sh
python -m pytest docs/partners/sawatell/tests/e2e/test_shelly_mqtt_and_ha.py -v
~~~

## Milestone 3 (Simulated + HA) — SONOFF SNZB-02LD, SNZB-06P, ZBDongle-E & Home Assistant E2E

- **Modules exercised:** `src/adapters/sonoff_zigbee_emulator.py` (`SNZB-02LD`, `SNZB-06P`, `ZBDongle-E` emulators), `Zigbee2MqttSensor` (`src/adapters/mqtt.py`, `src/fabric/mqtt_ingest.py`), `tests/fabric/test_mqtt_z2m_sensors.py`, `docs/partners/sawatell/tests/e2e/test_sonoff_zigbee_and_ha.py`
- **Scope:** End-to-end Zigbee 3.0 coordinator and SONOFF sensor emulation over a loopback TCP MQTT 3.1.1 broker and Home Assistant loopback harness covering both `ZHA` and `Zigbee2MQTT` integration layouts.

| Invariant | Expected behaviour | Simulated + HA result (`EMULATED / SIMULATED + HA`) |
|---|---|---|
| Zigbee 3.0 coordinator & interview emulation | Emulate `ZBDongle-E` (EFR32MG21) interview, availability, LQI, and `zigbee2mqtt/<name>` topics | Confirmed in `sonoff_zigbee_emulator.py` and loopback TCP MQTT 3.1.1 broker |
| `Zigbee2MqttSensor` ingest | Parse `SNZB-02LD` (temperature, battery, LQI) and `SNZB-06P` (occupancy boolean, LQI) read-only | Confirmed in `test_mqtt_z2m_sensors.py` and `test_sonoff_zigbee_and_ha.py` |
| Home Assistant entities (`ZHA` / `Zigbee2MQTT`) | Expose `sensor.snzb02ld_temperature` and `binary_sensor.snzb06p_occupancy` with `ZHA` and `Zigbee2MQTT` configuration compatibility | Confirmed in Home Assistant loopback E2E |
| Presence-driven HA cross-device automation (`SNZB-06P`) | Require explicit consent before acting on another HA device, verify read-back, and execute exact Undo | Confirmed: consent gated, read-back verified, exact Undo restores prior device state |
| Cold-probe HA cross-device automation (`SNZB-02LD`) | Trigger cold-temperature probe automation with explicit consent, read-back verification, and exact Undo | Confirmed: consent gated, read-back verified, exact Undo restores prior device state |
| Empty-room false-positive guard | Maintain `occupancy: false` with zero false transitions during an empty-room capture window | Confirmed: empty-room guard holds steady with zero spurious presence triggers |
| Radar and IEEE privacy stripping | Reduce presence to a boolean; strip raw 5.8 GHz radar telemetry and Zigbee IEEE addresses from facts, graph, and logs | Confirmed: raw radar payloads and IEEE identifiers stripped before ingest output |

~~~sh
python -m pytest tests/fabric/test_mqtt_z2m_sensors.py docs/partners/sawatell/tests/e2e/test_sonoff_zigbee_and_ha.py -v
~~~

## Home Assistant MQTT YAML configuration

The companion Home Assistant MQTT configuration is published at [docs/partners/sawatell/tests/homeassistant/ha_sawatell_mqtt.yaml](../partners/sawatell/tests/homeassistant/ha_sawatell_mqtt.yaml).

- Defines local MQTT entities for the full Sawatell trio: `sensor.shelly_ht_g3_*` (temperature, humidity, external power, RSSI), `sensor.snzb02ld_temperature`, and `binary_sensor.snzb06p_occupancy`.
- Aligns topic prefixes and availability payloads with local Mosquitto and `Zigbee2MQTT` / `ZHA`, with zero cloud dependency and read-only sensor definitions.
- Pre-validated against the simulated loopback suites above; ready to be loaded directly against the physical Mosquitto broker and Zigbee coordinator as soon as the physical hardware arrives.

## Reproduce the full simulated & Home Assistant suite

~~~sh
python -m pytest tests/unit/test_shelly_cadence_simulated.py tests/fabric/test_mqtt_z2m_sensors.py docs/partners/sawatell/tests/e2e/test_shelly_mqtt_and_ha.py docs/partners/sawatell/tests/e2e/test_sonoff_zigbee_and_ha.py -v
python -m dev.device_registry --check
python -m dev.check_docs
~~~

## Limitations and physical hardware handoff

- **Not physical hardware proof:** Emulators cannot measure real 2.4 GHz RF interference, Shelly H&T Gen3 real-world sleep-clock drift across 60 minutes, physical Mosquitto network/persistence behaviour, real Zigbee LQI/interview stability, `SNZB-02LD` ±0.5 °C reference accuracy, or physical 5.8 GHz radar reflections on `SNZB-06P`.
- **Unchanged real-hardware gates:** Every pass/fail gate in the [Sawatell test bench plan](../partners/sawatell/BENCH_PLAN.md) remains mandatory on physical hardware.
- **Direct handoff on arrival:** As soon as the physical `SONOFF SNZB-02LD`, `SONOFF SNZB-06P`, and Zigbee 3.0 coordinator arrive in the coming weeks — and when the live 60-minute USB-C cadence and physical Mosquitto runs complete on the Shelly H&T Gen3 — the same verification script (`scripts/verify/shelly_cadence.py`), adapters, and Home Assistant YAML will be executed against real hardware to publish separate `REAL_HARDWARE_VERIFIED` evidence files (`docs/evidence/shelly-cadence-<date>.md` and `docs/evidence/sonoff-zigbee-<date>.md`).

**Related:** [Sawatell × OpenBridge](../partners/SAWATELL.md) · [Test bench plan](../partners/sawatell/BENCH_PLAN.md) · [Shelly H&T Gen3 guide](../partners/shelly_ht_g3/README.md) · [Home Assistant MQTT YAML](../partners/sawatell/tests/homeassistant/ha_sawatell_mqtt.yaml)
