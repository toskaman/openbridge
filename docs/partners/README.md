<p align="center">
  <img src="../assets/readme/partner-value.svg" width="100%" alt="Partner with OpenBridge: new features, interoperability, tests and benchmarks, wider compatibility. ENGO case study.">
</p>

# Partner with OpenBridge

> 🇫🇷 [Lire en français](README.fr.md)

**You build connected devices. OpenBridge makes them work with everything around them.**

OpenBridge is a local-first layer that discovers the devices in a home or a company, learns what each one can
*really* do, and lets an AI compose new controls between them: vacuum buttons on a TV, a TV remote on a
watch, alerts in smart glasses. Every action needs the owner's approval and is **checked on the real device**
afterwards. It runs on Windows, Linux, macOS, Android, Android TV and Wear OS, with no runtime dependencies.

For a hardware maker, that means your product stops being an island.

---

## What your company gains

| | What you get | Why it matters |
|---|---|---|
| ✨ | **New features, without new firmware** | OpenBridge composes controls, alerts, voice and cross-device flows on top of what your device already exposes. Your customers get abilities you never shipped. |
| 🔌 | **Interoperability with other brands** | Your device works with TVs, watches, phones, routers, robots and PCs from other vendors, through one consent and verification model, not a pile of one-off integrations. |
| 🧪 | **Complete test suites and benchmarks** | Hundreds of automated tests written for your product (protocol, edge cases, failure paths), plus benchmarks on the real hardware. They keep running on every change, on three operating systems in CI. |
| 📈 | **Wider compatibility** | Your device becomes reachable over USB, Wi-Fi, BLE or through a relay device (a PC without Bluetooth can reach BLE devices through a phone), across 6 platforms and even legacy Windows machines. |
| 🖥️ | **An emulator of your device** | A faithful software model of your product, so your own developers, QA and sales can demo and test without a unit on the desk. |
| 🐞 | **Expert feedback on your API / SDK** | Detailed, reproducible reports from a real-world integrator: quirks, firmware workarounds, documentation gaps. |
| 🧾 | **A public, verified compatibility report** | Every claim is backed by an evidence record. Emulated results are labelled as emulated; only real-device runs count as physical proof. |
| ⭐ | **Visibility** | Your brand featured as a hardware partner on the project page, in the demo videos and in the documentation. |

---

## Current partners

- **[ENGO](ENGO.md)** ([engoeyewear.com](https://www.engoeyewear.com)): heads-up display smart glasses, powered by ActiveLook by Microoled.
- **[Heltec Automation](HELTEC.md)** ([heltec.cn](https://heltec.cn/)): [WiFi LoRa 32 V4](https://heltec.org/project/wifi-lora-32-v4/) V4R8 (`ESP32-S3R8` + `SX1262` + `KCT8103L` FEM), integrated over USB and Wi-Fi STA (`v5 sealed`) with EU868 868 MHz + Meshtastic EU868 LongFast RF preset (`Verified by OpenBridge` badge earned 2026-12-21. [Second-day evidence](../evidence/heltec-v4r8-21dec.md) · [technical feedback](heltec/TECHNICAL_FEEDBACK.md)).
- **[Elecrow](ELECROW.md)** ([elecrow.com](https://www.elecrow.com)): [CrowPanel Advance 4.3-inch](https://www.elecrow.com/crowpanel-advance-4-3-hmi-esp32-800x480-ai-display-ips-touch-artificial-intelligent-screen.html) (ESP32-S3), verified on the real board (badge earned), with an ESP32-H2 module for Matter and Thread (replacement `V1.4` panel received `2026-12-31`; Test 1 Spinel RCP identity and `20/20` channel-toggle stability verified `2027-01-01` — [evidence](../evidence/elecrow-h2-v14-01jan.md); Tests 2–6 not run yet, require host OTBR and a Matter-over-Thread end device).
- **[AirGradient](AIRGRADIENT.md)** ([airgradient.com](https://www.airgradient.com)): [AirGradient ONE Indoor Monitor I-9PSL](https://www.airgradient.com/shop/#!/AirGradient-ONE-Indoor-Monitor-I-9PSL-Kit/p/594725501) (kit), open-source indoor air quality monitor, on the bench and verified over its local API.
- **[ChinaPC](CHINAPC.md)** ([szboxking.com](https://szboxking.com)): W6 mini PC (Intel Celeron N3450) with a Sonoff ZBDongle-E, a Zigbee door sensor and a smart plug. Kit received; the W6 is in service as the OpenBridge and Zigbee2MQTT server on Windows 10. The Home Assistant evaluation is planned and not run ([plan](https://github.com/toskaman/openbridge/issues/243)).
- **[SSK Technology](SSK.md)** ([ssk.cn](https://www.ssk.cn/)): SSK DK204 NVMe/SATA dual-bay cloner docking station for the test bench storage (models, datasets, test images)
- **[Sawatell](SAWATELL.md)** ([sawatell.shop](https://sawatell.shop/)): Shelly H&T Gen3 (Wi-Fi temperature and humidity), on the test bench and verified on real hardware
- **[Kalea Informatique](KALEA.md)** ([kalea-informatique.com](https://www.kalea-informatique.com/)): 7-port USB hub with an on/off button per port, to power and restart the test bench's USB devices one by one (on the bench, badge earned)
- **[RetroGear](RETROGEAR.md)** ([retrogear.gg](https://retrogear.gg/?ref=openbridge-github)): Netherlands-based Circular Tech specialist in retro gaming and emulation handhelds, providing returned Anbernic handhelds for the test bench (not received yet; no test results claimed before arrival).
- **[ThermoCeram](THERMOCERAM.md)** ([thermoceram.fr](https://thermoceram.fr/)): connected dry-inertia electric radiator for local thermal regulation tests over LAN/MQTT/Matter (model Alice, 2,000 W, R&D long-term loan, received 2026-12-22; not tested yet).
- **[ELMICRO Computer](ELMICRO.md)** ([elmicro.com](https://elmicro.com/)): [LAWICEL CANUSB](https://www.canusb.com/) USB-to-CAN interface adapter set with OBD-II cable via Open-Source support pool (accepted 2026-12-15, not received yet; no test results claimed before arrival).
- **[Magedok](MAGEDOK.md)** ([magedok.com](https://www.magedok.com/)): 16-inch 2K industrial monitor donated permanently for the continuous Windows and Linux CI/CD testbed (on the bench; resolution, portrait and full-screen dashboard tested under Windows, Linux on the real monitor not tested yet).
- **[Orange Pi](ORANGEPI.md)** ([orangepi.org](http://www.orangepi.org/)): [Orange Pi 6 Plus](http://www.orangepi.org/html/hardWare/computerAndMicrocontrollers/details/Orange-Pi-6-Plus.html) single-board computer supporting Linux and Windows, from Shenzhen Xunlong Software CO., Limited (agreed 2026-12-24, shipped 2026-12-31, pending arrival; no test results claimed before arrival).

What each partner was promised is tracked in [partners.json](partners.json) and checked in CI ([commitments](COMMITMENTS.md)).

---

## Proof, not promises: the ENGO case study

[ENGO](ENGO.md) (heads-up display smart glasses, built on Microoled's ActiveLook platform) agreed to send a
pair. **Before the glasses even arrived**, OpenBridge delivered:

| Delivered | Details |
|---|---|
| **A pro HUD emulator** | [HUD Studio](engo/19_HUD_STUDIO_EMULATOR.md): pixel-accurate 304×256 MicroOLED with Pixels / OLED / Lens views, frame inspector, metrics, session recording, PNG/GIF export and a JSON control API. |
| **The official app, driving the emulator** | The official ActiveLook Android app (development build) talks to HUD Studio over the same binary protocol, so the real phone-side code path is exercised today. |
| **38 HUD features, in the emulator** | From action receipts and a vacuum radar to a two-phase abort gate and live subtitles, each rendered and measured ([catalogue](engo/18_OPENBRIDGE_NEURAL_SENSORY_EXPANSION.md)). |
| **82 dedicated automated tests** | Protocol encoder, flow control, layouts, gestures, AI bridge and emulator, all green. |
| **19 technical documents** | Hardware specs, BLE protocol manual, full opcode reference, Wireshark dissector, firmware pitfalls, ergonomics benchmark ([hub](engo/README.md)). |

<p align="center">
  <img src="engo/img/hud_studio_overview.png" width="88%" alt="HUD Studio emulating ENGO glasses">
  <br><sub>HUD Studio emulating ENGO glasses. The pair arrived in November 2026; two VERIFIED runs on the real ENGO 3 are in the registry.</sub>
</p>

---

## How it works

<p align="center">
  <img src="../assets/readme/partner-process.svg" width="100%" alt="How a partnership works: send a device, adapter and emulator, tests and benchmarks, verified report">
</p>

**What we ask:** 📦 **hardware to keep**: donated units or a permanent loan, not a time-limited loan. Integration,
regression tests and benchmarks run on every release for the life of the integration, so the device has to stay on
the bench. Plus access to APIs, SDKs or developer documentation, and
a technical contact for integration questions.

**Try it first, for free:** OpenBridge is open source under the [AGPL-3.0](../../LICENSE): your engineers can
install and test it with your products, internally, with no signature and no time limit. What each plan includes
(Community, Partner, OEM, and services such as audits, voice models and skill packs) is on [Plans](PLANS.md).

---

## Who we are looking for

| Category | Examples |
|---|---|
| 🏠 Smart home | plugs, lights, thermostats, locks, sensors, Matter / Thread / Zigbee bridges |
| 🤖 Robots | robot vacuums and mops, lawn mowers, pool robots |
| 📺 Screens | TVs, set-top boxes, projectors, soundbars |
| ⌚ Wearables | watches, smart glasses and HUDs, rings, fitness sensors |
| 🌐 Networking | routers and ISP boxes, mesh Wi-Fi, NAS |
| 🔧 Makers and industry | ESP32 / IoT boards, industrial gateways, test benches |
| 🚗 Mobility | EV chargers, automotive and e-bike interfaces |

---

## Frequently asked questions

**Does OpenBridge change my device's behaviour or settings on its own?**
No. Nothing privileged runs without the owner's explicit approval, every action is verified by reading the
device back, and some categories are blocked by policy (for example, OpenBridge never changes router
settings).

**Does user data go to a cloud?**
No by default. The AI runs locally on the user's machine; OpenBridge ships no paid model. A hosted AI is used
only if the owner connects one by hand ([details](../AI_PROVIDERS.md)).

**Who owns the integration code?**
You do. The integration kit and everything `openbridge partner new` generates (adapter, emulator, tests, checklist)
are **Apache 2.0**, and the code you write is yours, under the licence you choose: you can keep it in your own
repository and ship it. The OpenBridge core it runs on is under the [GNU AGPL-3.0](../../LICENSE): free to use, modify and test, and
a product that ships it follows the AGPL; to ship it without publishing your changes, a written
[commercial licence](PARTNER_LICENSE.md) replaces the AGPL. Details: [licensing](../LICENSING.md).

**Can our documentation stay confidential?**
Working under an NDA can be arranged: what you share confidentially stays out of the public repository, and
only what you approve is published.

---

<p align="center">
  <a href="mailto:info@lepcpro.fr?subject=OpenBridge%3A%20Hardware%20partnership"><img src="https://img.shields.io/badge/📩_Become_a_partner-info@lepcpro.fr-2dd4bf?style=for-the-badge" alt="Become a partner"></a>
  <a href="PLANS.md"><img src="https://img.shields.io/badge/📋_Plans-Evaluation_free_·_Partner_·_OEM-1f2a52?style=for-the-badge" alt="Plans"></a>
  <a href="ENGO.md"><img src="https://img.shields.io/badge/Case_study-ENGO_×_OpenBridge-e7f11f?style=for-the-badge&labelColor=1a1a1a" alt="ENGO case study"></a>
  <a href="../../site/OpenBridge-Partner-Brief.pdf"><img src="https://img.shields.io/badge/📄_Partner_brief-PDF,_1_page-1f2a52?style=for-the-badge" alt="Partner brief (PDF)"></a>
  <a href="https://toskaman.github.io/openbridge/"><img src="https://img.shields.io/badge/🌐_Website-openbridge-0d1330?style=for-the-badge" alt="Project website"></a>
</p>
<p align="center"><sub>Replies in English and French. [Security](../../.github/SECURITY.md) · [Privacy](../PRIVACY.md) · <a href="../../README.md">Back to the project</a>.</sub></p>
