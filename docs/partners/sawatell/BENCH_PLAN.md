# Sawatell × OpenBridge — Test Bench Plan

> 🇫🇷 [Lire en français](BENCH_PLAN.fr.md)

<p align="center">
  <a href="https://sawatell.shop/"><img src="../../assets/readme/partner-sawatell.svg" width="100%" alt="Official hardware partner: Sawatell, Shelly H&amp;T Gen3, SONOFF SNZB-02LD and SNZB-06P sensors for the OpenBridge test bench"></a>
</p>

<p align="center">
  <a href="https://sawatell.shop/"><img src="https://img.shields.io/badge/Sawatell-sawatell.shop-2dd4bf?style=for-the-badge" alt="Sawatell"></a>
  <a href="https://sawatell.shop/products/shelly-plus-gen3-h-t-capteur-temperature-humidite"><img src="https://img.shields.io/badge/Shelly_H%26T_Gen3-product_page-1f2a52?style=for-the-badge" alt="Shelly H&amp;T Gen3 product page"></a>
  <a href="../../DEVICE_EVIDENCE.json"><img src="https://img.shields.io/badge/Evidence-registry-0b5fa5?style=for-the-badge" alt="Evidence registry"></a>
</p>

This plan describes what OpenBridge will measure on the Sawatell bench, how it will measure it, and what counts as
a pass. It covers the two points Sawatell asked for:

1. **Shelly H&T Gen3 on USB-C power: one report every 5 minutes**, the firmware's USB mode. Shelly documents
   that USB mode reports **regardless of whether the thresholds are met**; the interval is fixed, not a setting.
   The goal is to validate local HTTP and MQTT collection, the CI/CD bench, and cross-device automation scenarios.
   Threshold-triggered reports and the 2-hour periodic report are the battery behaviour, tested separately if
   needed.
2. **A Zigbee coordinator and the SONOFF sensors**: the coordinator is expected from a collaborator; if it does not
   arrive in time, OpenBridge buys one at its own cost.

Status is honest: the Shelly is on the bench and two real runs are verified. The 60-minute live USB-C cadence run
and the physical Mosquitto broker run remain **planned** (both need the sensor awake on USB-C; at the 2026-12-21
audit it was asleep/unreachable). **Update 2026-12-21:** the Zigbee bench is no longer waiting on a coordinator —
a SONOFF ZBDongle-E is running on the W6 bench host under Zigbee2MQTT 2.14.4 (EmberZNet 7.4.4) with an SNZB-03P
motion sensor and an SNZB-04P door sensor joined, and OpenBridge now ships a dedicated SONOFF adapter + fabric
ingest (`src/adapters/sonoff_zigbee.py`). The earlier "expected in the coming weeks" note below is superseded. In parallel, Milestones 1–3 have `EMULATED / SIMULATED + HA` loopback
pre-validation suites and a Home Assistant MQTT YAML config documented in
[sawatell-simulated-suite-11dec.md](../../evidence/sawatell-simulated-suite-11dec.md) — ready to be re-executed on
physical hardware upon arrival without altering any real-hardware pass/fail gate. No physical result is claimed
before it is measured.

## Purpose

- Turn the partner request into pass/fail checks that anyone can rerun.
- Keep every claim backed by a dated evidence file.
- Show Sawatell exactly where its hardware is in the integration, at any time.
- Keep the bench local: no cloud account, no vendor lock-in, no hidden data collection.

## Bench inventory

| Hardware | Role | Status |
|---|---|---|
| **Shelly H&T Gen3** (`S3SN-0U12A`, firmware `1.4.5`) | Wi-Fi temperature and humidity, BLE GATT, BTHome, MQTT | **Received and verified** on 11 Dec 2026 |
| **SONOFF SNZB-02LD** | Zigbee waterproof temperature probe with LCD | Ordered; delivery to confirm |
| **SONOFF SNZB-06P** | Zigbee human presence sensor (5.8 GHz radar) | Ordered; delivery to confirm |
| **Zigbee coordinator** | Zigbee 3.0 USB coordinator for the bench | **Not on the bench**; sourcing plan below |
| **Bench host** | Windows PC and the ChinaPC W6 mini PC for the Zigbee and MQTT side | Available or planned |
| **Local broker** | Mosquitto on the local network, no cloud | Planned for the MQTT run |

## Milestone 1 — Shelly H&T Gen3: 5-minute cadence

### Setup

1. Power the sensor over USB-C. `DevicePower:0.external.present` must read `true`.
2. Keep the sensor on the 2.4 GHz network already provisioned on 11 Dec 2026.
3. Place the host within good Wi-Fi range. The verified run measured RSSI -44 dBm.
4. Do not press `SEt` during the capture, except to start it.

### Procedure

1. Start one collector for 60 minutes:
   - **Preferred:** a local Mosquitto broker with the sensor publishing Gen3 MQTT topics.
   - **Fallback:** an HTTP poll every 30 s that tolerates `ShellyHtG3Sleeping` and records every answer.
2. Record for each report: UTC time, transport, temperature, humidity, `external_power`, `reading_age_s`,
   `freshness`, `sleep_state`.
3. Keep the raw log. Do not edit timestamps.
4. Run the same capture a second time on another day before calling the cadence stable.

### Acceptance criteria

| Check | Pass condition |
|---|---|
| Reports | At least 10 successful reports in 60 minutes |
| Median interval | 300 s ± 10 % (270–330 s) |
| Largest gap | 600 s or less |
| Unconditional reports | The 5-minute reports continue with no temperature or humidity change |
| Honesty | No invented value during a timeout; the age increases until the next report |
| Freshness | Each new report is `fresh`; USB TTL is 15 minutes |
| Privacy | No SSID, password, raw id, MAC or LAN IP in the log or the evidence file |

### What we record

The HTTP fallback is measured by `scripts/verify/shelly_cadence.py`; it counts one report per wake window and
writes the JSON receipt with `--out`. A new file `docs/evidence/shelly-cadence-<date>.md` with the raw timestamps,
the computed gaps, the firmware, the commit, the host and the result. A matching `VERIFIED` entry goes into
`docs/DEVICE_EVIDENCE.json`, then the hardware matrix is regenerated. Until that exists, the 5-minute cadence is a **documented firmware behaviour**, not
a measurement on this bench. Sources: [Shelly wake-up schemes](https://support.shelly.cloud/en/support/solutions/articles/103000226308-wake-up-schemes-and-data-reporting-for-shelly-plus-h-t-and-shelly-gen3-h-t-devices) · [Shelly H&T Gen3 specifications](https://www.shelly.com/products/shelly-h-t-gen3-1).

**Simulated pre-validation (`EMULATED / SIMULATED + HA`, not real hardware):** `tests/unit/test_shelly_cadence_simulated.py`
exercises `ShellyHtG3Emulator` with `scripts/verify/shelly_cadence.py` across a simulated 60-minute USB-C capture
(12 reports, 300 s median, max gap 300 s <= 600 s, unconditional reporting, sleep honesty, 15-min USB TTL, zero
PII); see [sawatell-simulated-suite-11dec.md](../../evidence/sawatell-simulated-suite-11dec.md). The real-hardware
pass/fail criteria above remain unchanged until the live capture completes on the bench.

## Milestone 2 — Local collection and automation

### HTTP collection

- Read `Shelly.GetStatus` during wake windows; never retry in a tight loop.
- Check that a sleeping sensor returns `sleeping_cached` with an age, and `sleeping_no_data` when nothing was read.
- Confirm the runtime summary and the source label (`Shelly H&T Gen3 local HTTP`).

### MQTT collection

- The owner enables MQTT on the sensor and points it at the local broker. OpenBridge does not change this setting.
- Subscribe to `<prefix>/status/temperature:0`, `status/humidity:0`, `status/devicepower:0`, `status/wifi`
  and `events/rpc`.
- Confirm retained values survive a sleep window and that the parser accepts both full and partial notifications.
- Status today: **emulator-validated** (`EMULATED / SIMULATED + HA`). Loopback TCP MQTT 3.1.1 ingest with `ShellyGen3Sensor`, Home Assistant loopback E2E (`sensor.shelly_ht_g3_*`), and [ha_sawatell_mqtt.yaml](tests/homeassistant/ha_sawatell_mqtt.yaml) are pre-validated in `docs/partners/sawatell/tests/e2e/test_shelly_mqtt_and_ha.py` (see [sawatell-simulated-suite-11dec.md](../../evidence/sawatell-simulated-suite-11dec.md)). The physical Mosquitto broker run remains the real-hardware acceptance check.

### CI/CD bench

- Add a bench job that reads the sensor, checks the latest freshness and runs the focused Shelly tests.
- When the sensor is absent, the job must report `SKIPPED` with a clear reason, never a false pass.
- Store a JSON receipt per run: UTC time, firmware, transport, values, age, commit, result.
- Keep the public CI independent of the private LAN: public runs use the emulator; bench runs stay local or on a
  self-hosted runner.

### Cross-device scenarios

| Scenario | Trigger | Expected result | Status |
|---|---|---|---|
| Warm room alert | Temperature above 24 °C | Alert on the paired phone or watch, with consent | Planned |
| Humid room reminder | Humidity above 65 % | Spoken or displayed reminder to air the room | Planned |
| USB power lost | `external_power` becomes `false` | The expected cadence changes; the UI says the sensor is on battery | Planned |
| Stale data guard | Sensor asleep for longer than the TTL | The value is shown as stale, never as live | Planned |
| Cross-brand flow | Shelly reading drives another partner device | Consent, action, read-back and exact Undo on the other device | Planned |

Each scenario needs the other device on the bench. Until then, its physical bench status stays `Planned`, with no
screenshot presented as real-hardware proof. In `EMULATED / SIMULATED + HA` loopback, the warm (`> 24 °C`) and
humid (`> 65 %`) Home Assistant cross-device flows (explicit consent, read-back verification, exact Undo, and
read-only sensor enforcement) are pre-validated in `docs/partners/sawatell/tests/e2e/test_shelly_mqtt_and_ha.py` and documented in
[sawatell-simulated-suite-11dec.md](../../evidence/sawatell-simulated-suite-11dec.md).

## Milestone 3 — Zigbee bench (SONOFF)

### Coordinator requirement

- **Zigbee 3.0**, USB, local only, no vendor cloud.
- Supported by **Zigbee2MQTT** or **ZHA** on the bench host.
- Enough range for one room, with a USB extension cable to move the coordinator away from the host and USB 3 ports.
- A fixed Zigbee channel, chosen away from the Wi-Fi 2.4 GHz channel in use (for example Zigbee 15/20/25).

| Candidate | Chip | Why | Status |
|---|---|---|---|
| **SONOFF ZBDongle-E** | EFR32MG21 | Zigbee 3.0, widely supported by Zigbee2MQTT and ZHA, easy to source | Recommended |
| **SONOFF ZBDongle-P** | CC2652P | Proven alternative if the E model is out of stock | Fallback |

Superseded 2026-12-21: a SONOFF ZBDongle-E **is** on the bench (on the W6 host, COM3, EmberZNet 7.4.4 [GA]),
running Zigbee2MQTT 2.14.4 with SNZB-03P + SNZB-04P joined. No coordinator result is claimed for the ZBDongle-P
fallback (not on the bench).

### Sourcing plan

1. Sawatell's collaborator is expected to send a compatible coordinator. OpenBridge waits for a shipping
   confirmation.
2. **Decision point: 18 Dec 2026.** If no shipping confirmation has arrived by then, OpenBridge buys a
   SONOFF ZBDongle-E at its own cost.
3. The purchase is made by OpenBridge, not by Sawatell: **no cost and no action for Sawatell**.
4. The receipt and the model are recorded in the bench inventory; the coordinator stays on the bench for the life of
   the integration.

This is a proposed schedule, not a commitment made by Sawatell.

### Integration steps

1. Record the coordinator model, chip and firmware version.
2. Install Zigbee2MQTT (pinned version) on the bench host, with the local Mosquitto broker; no cloud.
3. Permit join for a bounded window, interview the SNZB-02LD and SNZB-06P, then close the network.
4. Name both devices, and confirm their `zigbee2mqtt/<name>` state topics and availability topics.
5. Map the sensor fields in OpenBridge's local MQTT ingest:
   - SNZB-02LD: temperature, battery, link quality.
   - SNZB-06P: occupancy or presence boolean, battery, link quality.
6. Keep the mapping read-only. Any automation that reacts to presence needs the owner's consent.
7. Write the evidence file and add the registry entry.

### Acceptance criteria

| Check | Pass condition |
|---|---|
| Interview | Both sensors complete an interview; model, firmware and LQI are recorded |
| SNZB-02LD accuracy | Reading within ±0.5 °C of a reference thermometer in the same room, over 30 minutes |
| SNZB-02LD events | A real temperature change produces a report in Zigbee2MQTT and in OpenBridge |
| SNZB-06P detection | Presence detected in 3 s or less at normal walking distance |
| SNZB-06P false positives | No occupancy event in a 30-minute empty-room capture |
| Stability | 30 minutes without a device drop; the coordinator log shows no interview failure |
| Privacy | Presence is reduced to a boolean; no raw radar data, no camera, no cloud, no long retention |
| Evidence | A dated evidence file, a registry entry, a regenerated matrix, and a partner report |

**Simulated + Home Assistant pre-validation (`EMULATED / SIMULATED + HA`, not real hardware):** Ahead of physical
hardware delivery in the coming weeks, `src/adapters/sonoff_zigbee_emulator.py` (`SNZB-02LD`, `SNZB-06P`,
`ZBDongle-E`), `Zigbee2MqttSensor` (`tests/fabric/test_mqtt_z2m_sensors.py`), loopback TCP MQTT 3.1.1 + Home
Assistant `ZHA`/`Zigbee2MQTT` E2E (`docs/partners/sawatell/tests/e2e/test_sonoff_zigbee_and_ha.py`), and
[ha_sawatell_mqtt.yaml](tests/homeassistant/ha_sawatell_mqtt.yaml) pre-validate `sensor.snzb02ld_temperature`,
`binary_sensor.snzb06p_occupancy`, presence-driven and cold-probe consent/read-back/Undo flows, the empty-room
false-positive guard, and radar/IEEE privacy stripping (see
[sawatell-simulated-suite-11dec.md](../../evidence/sawatell-simulated-suite-11dec.md)). Every physical acceptance
criterion above remains untouched and mandatory once the real hardware arrives.

### Privacy

The SNZB-06P measures presence, which is sensitive in a home. OpenBridge keeps the presence value local, reduces it
to the minimum needed, never records raw radar data, and asks for consent before another device reacts. The owner
can disable the automation at any time.

## Schedule

| Date | Milestone | Status |
|---|---|---|
| 11 Dec 2026 | Shelly BLE GATT, Wi-Fi commissioning, HTTP RPC and mDNS verified | **Done** |
| 12–16 Dec 2026 | 60-minute cadence capture on USB-C, first run | Planned |
| 17–19 Dec 2026 | Real Mosquitto broker run and MQTT acceptance | Planned |
| 18 Dec 2026 | Zigbee coordinator decision point | Settled early: ZBDongle-E already on the W6 bench (see update above) |
| 22–31 Dec 2026 | Zigbee coordinator, Zigbee2MQTT and SONOFF integration | In progress 2026-12-21: Z2M 2.14.4 live, SNZB-03P/04P joined, SONOFF adapter+ingest shipped; counted event/latency runs pending |
| January 2027 | Second cadence run, overnight soak, partner report | Planned |

Dates are targets for a small bench. A hardware delay moves the dependent rows; it does not change the acceptance
criteria.

## Deliverables

| Deliverable | Where | Status |
|---|---|---|
| Complete Shelly integration guide | [shelly_ht_g3/README.md](../shelly_ht_g3/README.md) | Published |
| Improvement and optimization backlog | [shelly_ht_g3/IMPROVEMENTS.md](../shelly_ht_g3/IMPROVEMENTS.md) | Published |
| Sawatell partner page | [SAWATELL.md](../SAWATELL.md) | Published |
| Real BLE evidence | [shelly-ble-11dec.md](../../evidence/shelly-ble-11dec.md) | Published, `VERIFIED` |
| Real Wi-Fi and HTTP evidence | [shelly-wifi-11dec.md](../../evidence/shelly-wifi-11dec.md) | Published, `VERIFIED` |
| Cadence evidence | `docs/evidence/shelly-cadence-<date>.md` | Planned (real hardware) |
| Zigbee evidence | `docs/evidence/sonoff-zigbee-<date>.md` | Planned (real hardware) |
| Bench receipt generator | [shelly_cadence.py](../../../scripts/verify/shelly_cadence.py) | Published |
| Simulated & HA pre-validation report | [sawatell-simulated-suite-11dec.md](../../evidence/sawatell-simulated-suite-11dec.md) | Published (`EMULATED / SIMULATED + HA`, not real hardware) |
| Home Assistant MQTT YAML config | [ha_sawatell_mqtt.yaml](tests/homeassistant/ha_sawatell_mqtt.yaml) | Published (`EMULATED / SIMULATED + HA`, ready for physical bench) |
| Simulated & HA verification test suites | `tests/unit/test_shelly_cadence_simulated.py`, `tests/fabric/test_mqtt_z2m_sensors.py`, `docs/partners/sawatell/tests/e2e/test_shelly_mqtt_and_ha.py`, `docs/partners/sawatell/tests/e2e/test_sonoff_zigbee_and_ha.py` | Published (`EMULATED / SIMULATED + HA`) |

## Risks

| Risk | Impact | Mitigation |
|---|---|---|
| Zigbee coordinator does not arrive | Zigbee milestone slips | Decision point on 18 Dec 2026; OpenBridge buys a ZBDongle-E |
| SONOFF delivery slips | Zigbee milestone slips | Coordinator firmware and Zigbee2MQTT can be validated first with one test device |
| Zigbee2MQTT breaking change | Integration stops after an update | Pin the version, record it in the evidence, upgrade deliberately |
| 2.4 GHz interference | Missed reports, lower LQI | Fixed Zigbee channel, USB extension, Wi-Fi channel review, RSSI/LQI recorded |
| Owner does not enable MQTT | The preferred collector is unavailable | HTTP fallback with honest sleep states; MQTT stays opt-in |
| Sensor sleeps during a test | Timeouts look like failures | Treat sleep as a normal state, measure over 60 minutes, never fake a value |

## Contacts

- **Sawatell:** [sawatell.shop](https://sawatell.shop/), product page [Shelly Plus / Gen3 H&T](https://sawatell.shop/products/shelly-plus-gen3-h-t-capteur-temperature-humidite).
- **OpenBridge integration:** [info@lepcpro.fr](mailto:info@lepcpro.fr).
- **Related:** [Sawatell × OpenBridge](../SAWATELL.md) · [commitments](../COMMITMENTS.md) · [Shelly guide](../shelly_ht_g3/README.md) · [backlog](../shelly_ht_g3/IMPROVEMENTS.md).
