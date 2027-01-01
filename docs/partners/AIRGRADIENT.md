# AirGradient × OpenBridge

> 🇫🇷 [Lire en français](AIRGRADIENT.fr.md)

<p align="center">
  <a href="https://www.airgradient.com"><img src="../assets/readme/partner-airgradient.svg" width="100%" alt="Official hardware partner: AirGradient, AirGradient ONE Indoor Monitor I-9PSL-DE kit (SKU #I-9PSL-DE_kit)"></a>
</p>

**[AirGradient](https://www.airgradient.com)** is an OpenBridge hardware partner. AirGradient makes open-source
air quality monitors: open hardware designs, open firmware, and a documented local API on the monitor itself.

| Hardware | Role in OpenBridge |
|---|---|
| **[AirGradient ONE Indoor Monitor I-9PSL-DE (Display Edition DIY kit, SKU #I-9PSL-DE_kit)](https://www.airgradient.com/shop/#!/AirGradient-ONE-Indoor-Monitor-I-9PSL-Kit/p/594725501)** | Indoor monitor on an ESP32-C3: PM1 / PM2.5 / PM10, CO₂, TVOC and NOx indexes, temperature and humidity, with an OLED screen and an LED bar. Kept permanently on the OpenBridge reference test bench (permanent Long-Term Evaluation Loan for R&D). Target: air quality as a source OpenBridge can read on the local network and turn into alerts and owner-approved automations. |

## Summary

Open-source indoor air quality monitor (AirGradient ONE I-9PSL-DE kit, received 2026-12-10, permanent R&D loan). REST and UART bench done 2026-12-10. Live offline MQTT to the bench broker observed 2026-12-22; its evidence file is not published yet, so it is not counted as verified.

## What we are building

1. **Discovery and local REST readings.** Find the monitor on the local network (it announces itself over mDNS)
   and read its current values from its local API (`/measures/current`), with no cloud account.
2. **Offline local MQTT.** The monitor also publishes each reading on `airgradient/readings/<serialno>`;
   OpenBridge discovers that topic and puts the monitor in the device graph read-only, fully offline and
   with no cloud dependency. Settings stay on the local REST path: MQTT is a reading channel here, never
   a control channel.
3. **Air quality on every screen.** Show readings on the TV, the watch, the phone or the ENGO glasses, and as
   buttons or status lines in [custom controls](../CUSTOM_CONTROLS.md).
4. **Alerts and automations, with consent.** For example a reminder on the watch when CO₂ climbs, or the robot
   vacuum and a purifier scheduled around fine dust. Every action still goes through approval and read-back.
5. **Read-only by default.** The local API stays strictly read-only (`/measures/current`) by default; writing
   monitor settings (`PUT /config` for LED bar, display, calibration) remains out of scope until validated on
   real hardware and explicitly requested.
6. **Pinout documentation.** Document the ESP32-C3 / I-9PSL-DE hardware pinouts and connections observed on
   the assembled kit.
7. **UART, local REST and MQTT stress tests & long-term reliability.** Run reproducible stress tests across
   UART, local REST and offline MQTT paths, followed by long-term reliability monitoring on the reference test
   bench.

## Status

| Step | Status |
|---|---|
| Partnership agreed | Done, 25 Nov 2026 |
| Shipped | Done, 26 Nov 2026 (tracked shipment) |
| AirGradient ONE I-9PSL-DE (`#I-9PSL-DE_kit`) received and assembled | Done, 10 Dec 2026 (registered on the reference test bench — permanent long-term evaluation loan; SHT40/SGP41 modules absent from parcel) |
| Local API adapter, `_airgradient._tcp` mDNS, REST & passive UART stress test and evidence record | Done, 10 Dec 2026 (`387/387` REST reqs OK, `20` UART lines, `led_bar_test` + exact Undo, [evidence](../evidence/airgradient-one-10dec.md)) |
| Consent, read-back and exact Undo through the W6 | Done, 21 Dec 2026 (two runs, device `/config` read independently, [evidence](../evidence/airgradient-phase4-21dec.md)) |
| MQTT discovery and ingest wired (`airgradient/readings/<serialno>` -> device graph, read-only) | Done, 10 Dec 2026 (loopback broker; `tests/fabric/test_mqtt_airgradient.py`) |
| Live offline MQTT broker run | Observed 2026-12-22, evidence file pending: with the monitor pointed at the bench's own Mosquitto broker (login and access list, no cloud), readings arrived on the monitor's `airgradient/readings/…` topic about once a minute. No dated evidence file is published yet, so this is not counted as a verified run. The previous attempt, on 2026-12-21, had received nothing ([evidence](../evidence/airgradient-phase4-21dec.md)) |
| Multi-hour MQTT soak | Started 2026-12-22; no result published yet |
| First-milestone report to AirGradient | Not sent yet. It will carry the REST and UART results and the MQTT evidence |
| Entry in the [hardware compatibility report](../HARDWARE_TEST_MATRIX.md) | Done (`airgradient-one-01` recorded in [DEVICE_EVIDENCE.json](../DEVICE_EVIDENCE.json)) |

**Follow-up, 2027-01-01.** W6 MQTT soak (2026-12-22 to 2026-12-23): `574/574` messages over `9.97 h`, single `1570 s` gap (`#43`→`#44`), boot `0/0`, `2` `EOFError` reconnects on 2026-12-24, SHT40/SGP41 absent; live 2027-01-01 check: REST HTTP `200`, UART `767 B` via Kalea, live MQTT publish OK ([evidence](../evidence/airgradient-mqtt-2027-01-01.md)).

As for every device, nothing is claimed before it is verified on the real hardware. Example values shown in
illustrations are labelled as examples.

## What OpenBridge committed to

These commitments are tracked in [partners.json](partners.json) and checked in CI
([COMMITMENTS.md](COMMITMENTS.md)), so they cannot silently disappear.

1. **Partner credit and GitHub visibility.** AirGradient is listed as a hardware partner in the README partner
   section ([github.com/toskaman/openbridge](https://github.com/toskaman/openbridge)), with links to
   airgradient.com and to the AirGradient ONE I-9PSL-DE (`#I-9PSL-DE_kit`) product page, plus partner logo and
   link on the maintainer's GitHub profile ([github.com/toskaman](https://github.com/toskaman)).
2. **Credit in the repository and reports.** AirGradient is credited in the [README](../../README.md), the
   [installation guide](../QUICKSTART.md), the [hardware compatibility report](../HARDWARE_TEST_MATRIX.md) and
   on the project website.
3. **Native driver, pinout docs and bench validation.** Native OpenBridge driver (local REST `/measures/current`
   read-only by default + offline local MQTT), pinout documentation, UART / local REST / MQTT stress tests, and
   long-term reliability tests on the reference test bench.
4. **First-milestone report.** A complete first-milestone technical report sent to AirGradient once milestone 1 is
   reached.
5. **Demo videos and physical hackathons.** Featuring the real AirGradient ONE hardware in OpenBridge
   demonstration videos and physical hackathons.
6. **Brand and co-marketing governance.** Governed by [CO_MARKETING.md](CO_MARKETING.md). The logo
   (`partner-airgradient.svg`) and this partner page are published in the context of the open-source hardware
   kit; AirGradient confirmed the use of its logo and links on 16 December 2026 (see
   [Media authorization](#media-authorization)).

## Media authorization

Confirmed on 16 December 2026 by AirGradient to the OpenBridge author: **OpenBridge may use the AirGradient logo and
the links to airgradient.com and the AirGradient ONE I-9PSL-DE kit** in the README, the documentation, the project
website and OpenBridge demo videos. Test results shown with the logo stay limited to what was measured on the real
hardware.

## Contact

info@lepcpro.fr (English or French).
