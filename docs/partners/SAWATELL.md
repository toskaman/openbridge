# Sawatell × OpenBridge

> 🇫🇷 [Lire en français](SAWATELL.fr.md)

<p align="center">
  <a href="https://sawatell.shop/"><img src="../assets/readme/partner-sawatell.svg" width="100%" alt="Official hardware partner: Sawatell, Shelly H&amp;T Gen3 temperature and humidity sensor on the OpenBridge test bench"></a>
</p>

**[Sawatell](https://sawatell.shop/)** (Poitiers, France) designs and installs home automation, connected security
and IoT solutions for homes and businesses, with certified, interoperable brands. Sawatell gave
OpenBridge a **Shelly H&T Gen3**, which is on the test bench and verified on real hardware. The two SONOFF sensors
below are part of the Zigbee test plan; they were not supplied by Sawatell and are not on the bench.

| Hardware | Role in OpenBridge | Documentation |
|---|---|---|
| **[Shelly H&T Gen3](https://sawatell.shop/products/shelly-plus-gen3-h-t-capteur-temperature-humidite)** | Wi-Fi temperature and humidity sensor with an e-paper display. A Wi-Fi sensor with no hub, read locally over HTTP, Bluetooth LE or MQTT. | [Complete integration guide](shelly_ht_g3/README.md) |
| **SONOFF SNZB-02LD** | Zigbee waterproof temperature probe with an LCD screen (fridge, aquarium, pipes). Planned for the Zigbee bench; not supplied by Sawatell, not on the bench. | [Test bench plan](sawatell/BENCH_PLAN.md) |
| **SONOFF SNZB-06P** | Zigbee human presence sensor (5.8 GHz radar). Presence becomes information other devices can react to, with consent. Planned for the Zigbee bench; not supplied by Sawatell, not on the bench. | [Test bench plan](sawatell/BENCH_PLAN.md) |

## Summary

French IoT distributor (Poitiers) that gave OpenBridge a Shelly H&T Gen3 (real-hardware Bluetooth LE and Wi-Fi HTTP evidence published). Integration guides published; the 60-minute cadence run, the physical MQTT run and the SONOFF tests are not run yet.

## Current status

| Step | Status |
|---|---|
| Partnership confirmed by Sawatell | Done, 2 Dec 2026 |
| Shelly H&T Gen3 delivered | Received on the bench, 11 Dec 2026 |
| Follow-up report sent to Sawatell | Done, 12 Dec 2026 |
| BLE GATT read | `REAL_HARDWARE_VERIFIED`: 18.6 °C, 58.6 % RH, model `S3SN-0U12A`, firmware `1.4.5` |
| Wi-Fi commissioning, HTTP RPC and mDNS | `REAL_HARDWARE_VERIFIED`: 20.8 °C, 52.5 % RH, RSSI -44 dBm, `wifi_status: connected` |
| 5-minute reporting on USB-C power | **Not run yet** on real hardware: Shelly USB mode reports every 5 minutes regardless of thresholds; the 60-minute acceptance run has not been done. `EMULATED / SIMULATED + HA`: 60-min 12-report cadence pre-validated (`test_shelly_cadence_simulated.py`) |
| Real MQTT broker and passive BTHome v2 | **Not run yet** on real hardware: no Shelly run on a physical Mosquitto broker and no real BTHome capture. `EMULATED / SIMULATED + HA`: loopback TCP MQTT 3.1.1 + Home Assistant E2E pre-validated (`test_shelly_mqtt_and_ha.py`) |
| Zigbee coordinator | **On the bench:** a SONOFF ZBDongle-E runs Zigbee2MQTT on the ChinaPC W6 ([evidence, 21 Dec](../evidence/sonoff-w6-21dec.md)). Nothing is needed from Sawatell |
| SONOFF SNZB-02LD and SNZB-06P | **Not on the bench** and not supplied by Sawatell; no real-hardware run. `EMULATED / SIMULATED + HA`: sensor emulators and `Zigbee2MqttSensor` ingest pre-validated |
| Zigbee integration | **Not run yet** with these two sensors. `EMULATED / SIMULATED + HA`: loopback MQTT 3.1.1 + Home Assistant `ZHA`/`Zigbee2MQTT` E2E pre-validated (`test_sonoff_zigbee_and_ha.py`) |
| Simulated & Home Assistant pre-validation | `EMULATED / SIMULATED + HA` (not real hardware): Milestones 1–3 suites, [simulated report](../evidence/sawatell-simulated-suite-11dec.md) and [HA MQTT YAML](sawatell/tests/homeassistant/ha_sawatell_mqtt.yaml) published, ready to re-run on physical hardware |
| Partner documents | Guide, test bench plan, improvement backlog and simulated/HA pre-validation report published |

All real-hardware claims are recorded in [DEVICE_EVIDENCE.json](../DEVICE_EVIDENCE.json) and in the generated
[HARDWARE_TEST_MATRIX.md](../HARDWARE_TEST_MATRIX.md). Emulated results stay labelled as emulated.

## Test bench plan

Sawatell asked for two things. Both are written as pass/fail checks in the
**[Sawatell × OpenBridge test bench plan](sawatell/BENCH_PLAN.md)**:

1. **Shelly H&T Gen3 on USB-C power: one report every 5 minutes.** This is the firmware's USB mode: it reports
   regardless of threshold changes, and the interval is not a setting. On battery, the sensor adds
   threshold-triggered reports and a 2-hour periodic report. The plan validates local HTTP and MQTT collection,
   the CI/CD bench and cross-device automation scenarios. Pass condition: at least 10 reports in 60 minutes,
   median interval 300 s ± 10 %, largest gap 600 s or less, and no fabricated value.
2. **Zigbee bench:** a Zigbee 3.0 coordinator, then the SNZB-02LD and SNZB-06P over Zigbee2MQTT. The coordinator is
   settled: a SONOFF ZBDongle-E runs on the ChinaPC W6. The two sensors are still missing.

The plan also lists the evidence files and the risks. No result is claimed before the hardware run exists.

## Documents

| Document | What it contains |
|---|---|
| [Shelly H&T Gen3 complete integration guide](shelly_ht_g3/README.md) | Install, discovery, BLE read, Wi-Fi commissioning, HTTP, 5-minute cadence, MQTT, BTHome, runtime, CI/CD, troubleshooting, security |
| [Shelly H&T Gen3 improvement backlog](shelly_ht_g3/IMPROVEMENTS.md) | 25 prioritized improvements with acceptance checks, plus what is deliberately not planned |
| [Sawatell × OpenBridge test bench plan](sawatell/BENCH_PLAN.md) | 5-minute cadence protocol, local collection, CI/CD, Zigbee coordinator and SONOFF integration |
| [BLE evidence](../evidence/shelly-ble-11dec.md) | First real read, 18.6 °C and 58.6 % RH, with the procedure |
| [Wi-Fi evidence](../evidence/shelly-wifi-11dec.md) | Commissioning, mDNS and HTTP read, 20.8 °C and 52.5 % RH, with the limitations |
| [Simulated & Home Assistant pre-validation suite (11 Dec 2026)](../evidence/sawatell-simulated-suite-11dec.md) | `EMULATED / SIMULATED + HA` (not real hardware): Milestones 1–3 simulated cadence, loopback TCP MQTT 3.1.1, SONOFF Zigbee emulators, and Home Assistant E2E ready to re-run on physical hardware |
| [Home Assistant MQTT configuration (YAML)](sawatell/tests/homeassistant/ha_sawatell_mqtt.yaml) | `EMULATED / SIMULATED + HA`: local MQTT sensor and binary_sensor definitions for Shelly H&T Gen3, SONOFF SNZB-02LD and SNZB-06P |

## What OpenBridge committed to

- Credit Sawatell as a hardware partner, with a link to [sawatell.shop](https://sawatell.shop/), in the README, the
  hardware compatibility report and the project website (checked in CI, see [COMMITMENTS.md](COMMITMENTS.md)).
- Never publish results that were not measured on the real sensors.
- Publish the 5-minute cadence protocol and the Zigbee plan before the runs, then publish the measured results with
  their limits.
- Keep the integration local and read-only by default: no cloud account, no vendor lock-in, no hidden data
  collection.
- Provide the Zigbee coordinator at no cost to Sawatell: done, a ZBDongle-E is on the bench.

## Contact

Hardware partnership: [info@lepcpro.fr](mailto:info@lepcpro.fr).
