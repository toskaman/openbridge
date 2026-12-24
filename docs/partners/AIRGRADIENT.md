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

Open-source indoor air quality monitor (AirGradient ONE I-9PSL-DE kit, received 2026-12-10, permanent R&D loan). Live offline MQTT to the W6 Mosquitto LAN listener verified 2026-12-22 with soak test running; full CI report pending.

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
| Partnership agreed | Done, 25 Nov 2026 (order `#AG-ENRWY`) |
| Shipped | Done, 26 Nov 2026 (Thai Post DDP, tracking `LE000174602TH`) |
| AirGradient ONE I-9PSL-DE (`#I-9PSL-DE_kit`) received and assembled | Done, 10 Dec 2026 (registered on the reference test bench — permanent long-term evaluation loan; SHT40/SGP41 modules absent from parcel) |
| Local API adapter, `_airgradient._tcp` mDNS, REST & passive UART stress test and evidence record | Done, 10 Dec 2026 (`387/387` REST reqs OK, `20` UART lines, `led_bar_test` + exact Undo, [evidence](../evidence/airgradient-one-10dec.md)) |
| MQTT discovery and ingest wired (`airgradient/readings/<serialno>` -> device graph, read-only) | Done, 10 Dec 2026 (loopback broker; `tests/fabric/test_mqtt_airgradient.py`) |
| Live offline MQTT broker run | Done, 2026-12-22 (device `mqttBrokerUrl` set via direct operator `PUT /config` to the W6 Mosquitto LAN listener `192.168.1.28:1883` with per-user auth + write-only ACL, no cloud, `configurationControl` left at `"both"`, adapter policy untouched; authenticated `CONNECT` accepted, same-user `SUBSCRIBE` denied by ACL; first publishes observed 2026-12-22 on `airgradient/readings/f85b1b014744`, ×2 in one 115s window at 60s cadence, live `pm`/`co2`/`wifi`, fw `3.3.9`) |
| Multi-hour MQTT soak and first-milestone report to Altair | Multi-hour soak running since `2026-12-22T16:08Z` on W6 (`C:\ProgramData\OpenBridge\airgradient_soak.py`, PID `680`, log `C:\ProgramData\OpenBridge\airgradient-soak.log`, `START 16:08:07Z`, `MSG #1 16:09:03Z`, ~1 msg/min; completion not yet claimed). First-milestone report ready to send once owner sends (Ticket `#1404`; live MQTT part now measured) |
| Entry in the [hardware compatibility report](../HARDWARE_TEST_MATRIX.md) | Done (`airgradient-one-01` recorded in [DEVICE_EVIDENCE.json](../DEVICE_EVIDENCE.json)) |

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
4. **First-milestone report to Altair.** A complete first-milestone technical report sent to Altair
   (`customer-support@airgradient.com`, Ticket `#1404`) once milestone 1 is reached.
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
