<p align="center">
  <img src="docs/assets/brand/mark.svg" width="72" height="72" alt="OpenBridge logo">
</p>

<h1 align="center">OpenBridge</h1>

<p align="center"><b>Any device, controlling any other — on the fly.</b></p>

<p align="center"><sub>Say one sentence. OpenBridge builds the screens and controls a device never had, and links every device to the rest.</sub></p>

<p align="center"><sub>Open source (AGPL-3.0) · runs at home · no cloud account · Android, TV, watch, smart glasses, PC, Home Assistant</sub></p>

<p align="center">
  <a href="https://toskaman.github.io/openbridge/try.html"><img src="https://img.shields.io/badge/Try_it-in_your_browser-7c3aed?style=for-the-badge" alt="Try it in your browser"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-AGPL--3.0-1f6feb?style=for-the-badge" alt="License: AGPL-3.0"></a>
</p>

<p align="center"><sub><a href="README.fr.md">Lire en français</a> · <a href="https://toskaman.github.io/openbridge/">Website</a> · <a href="#quick-start">Quick start</a> · <a href="docs/README.md">All documentation</a></sub></p>

<p align="center"><sub><b>Work in progress.</b> One developer, no company, no funding. Everything described here already works on my own devices; the rest is being built.</sub></p>

---

## The problem

Every brand locks its devices into its own app. So the things you already own cannot work together, and the controls you want do not exist.

OpenBridge is the missing layer between them:

- **It finds your devices** on the network and over Bluetooth, and learns what each one really accepts.
- **It creates the missing controls** from one sentence, on the screen you pick: TV, watch, phone or glasses.
- **It checks its own work.** After every action it reads the device back, and it undoes setting changes exactly.
- **It stays local.** A small AI model runs on your PC. No cloud account, no dashboard to build.
- **It lends what a device lacks.** A PC with no Bluetooth uses the Bluetooth of a phone or a TV; a device with no Wi-Fi uses the Wi-Fi of another one. The feature comes from the device that has it.
- **It has hard limits.** Fixed rules in the code refuse door locks and alarms, whatever the AI says.

## One request, start to finish

> **You, to the TV:** "Put the vacuum buttons on the TV."

| Step | What happens |
|---|---|
| 1 | OpenBridge finds the robot vacuum and the TV, and reads what each one accepts. |
| 2 | It proposes two new buttons for the TV: **Start** and **Back to dock**. Nothing is sent yet. |
| 3 | It waits for your OK. |
| 4 | It sends the request, then reads the vacuum again: *running, confirmed* — or an honest *unverified*. |

**Result:** two buttons on a TV that never had them. No new hardware, no app to install on the TV, no dashboard to build.

A one-shot command (start the vacuum, run a PC command) cannot be undone. A setting change (a light, a Home Assistant entity, an Android setting) is undone exactly.

<p align="center">
  <a href="https://youtu.be/EU9ymzJjFwE" title="Watch the OpenBridge film on YouTube"><img src="docs/assets/readme/film-poster.jpg" width="100%" alt="Watch the OpenBridge film (3 min) on YouTube"></a>
  <br><sub><b><a href="https://youtu.be/EU9ymzJjFwE">Watch the film</a></b> (3 min, YouTube)</sub>
</p>

## What's new

<!-- whatsnew:start (newest first, "YYYY-MM-DD HH:MM" Paris time; update on EVERY change, see AGENTS.md) -->

- `2026-12-18 21:05` **ChinaPC W6 R&D hardware benchmark & full OpenBridge + HA + MQTT + Zigbee test campaign (`263/263 PASS` on W6):** saved `chinapc-w6-rd-benchmark-v1` (`REAL_HARDWARE`, `measured_at_utc: 2026-12-18T20:03:28Z`) correcting storage to **`ShiJi 128GB SATA SSD`** (`119.24 GB`, NOT eMMC; `156.19 MB/s` `fsync` write / `740.51 MB/s` OS-cached read; `C:` `85.46 GB` free), logging double SMBIOS/Baseboard mismatch (`UNIQCELL Q15.6` vs `MEDIACOM GTZS`), `Celeron N3450` (`TZ01_0 = 47.1 °C`, idle `0% / 1.21% / 0.14%`), RAM `2662.3/5993.4 MB` (`44.4%`, `3331 MB` free), `Secure Boot: False` / `TPM: present=false` (`4/4` 24h errors = `TPM-WMI 1801`), `C:\Test_Tool` (`854` files / `596.5 MB`), `EEE=Enabled`, `ZBDongle-E` on `USB\ROOT_HUB30 Port_#0002`, `0` PnP errors, and `n=20` live stack latencies (`openbridge-server` `p50=76.72 ms`, `zigbee2mqtt` `p50=32.05 ms`, `mosquitto` `p50=1.43 ms`, MQTT pub/sub `p50=62.5 ms`). Verified live CLI on W6 and ran **`263/263` loopback/emulated tests directly on W6** (`150/150` core, `10/10` Sawatell E2E, `91/91` AirGradient HA, `12/12` flagship/chaos/no-local-leaks; `291/291` on dev); bare-metal HA OS (`issue #243`), door/plug devices, Day 14/30 soak, and next retained `snzb03p_motion` payload remain `not run`. [Benchmark JSON](docs/partners/chinapc/windows10/logs/w6_rd_benchmark_2026-12-18.json) · [Evidence](docs/evidence/chinapc-w6-18dec.md) · [Technical Feedback](docs/partners/chinapc/TECHNICAL_FEEDBACK.md).
- `2026-12-18 20:52` **Real app-less SONOFF `SNZB-03P` Zigbee 3.0 pairing on ChinaPC W6 & OpenBridge CLI `z2m_sensor` fix:** paired a real `SNZB-03P` (`vendor: SONOFF`, `manufacturer: eWeLink`, `date_code: 20231018`, `software_build_id: 2.2.1`, `EndDevice`, `supported: true`) directly on `ZBDongle-E` (`COM3`, `Zigbee2MQTT 2.14.4`, channel `25`) with zero Android app (`permit_join` `20:49:32` (`254s`) -> joined `20:49:35` -> configured `20:49:40` to `20:49:43`, renamed `snzb03p_motion` with `retain: true`, closed `20:50:21` `[STACK STATUS] Network closed.`, persistent after Z2M restart `20:51:00` with `Currently 1 devices are joined.` and `availability: online`); live MQTT telemetry verified (`occupancy: true`, `motion_timeout: 60`, `battery: 100%`, `voltage: 2900 mV`, `linkquality: 204` to `220`). Fixed `src/cli.py` to expose `z2m_sensor` (`Zigbee2MqttSensor`, already in `src/adapters/mqtt.py`) in `choices` / `cmd_mqtt_read` / `cmd_mqtt_do` (`openbridge mqtt read --host 127.0.0.1 --port 1883 --family z2m_sensor --id snzb03p_motion` -> `read_only: True`, `READ_RC=0`; `openbridge mqtt do` with `--family z2m_sensor` and `--consent ALLOW` -> `MQTT_REFUSED`, `DO_RC=2`), added `C:\ProgramData\OpenBridge\read_snzb03p.cmd`, and noted that `retain: true` publishes on the next motion/timeout event. [Evidence](docs/evidence/chinapc-w6-18dec.md) · [Host guide](docs/partners/chinapc/W6_OPENBRIDGE_HOST.md).
- `2026-12-18 20:25` **Full OpenBridge host LIVE on ChinaPC W6 (`DESKTOP-MO9NGSS`, Win10 22H2) & R&D deliverables:** `OpenBridge 0.7.0` (`4b634e2`, `[all]`, Python `3.14.11`), `Mosquitto 2.1.4` (`127.0.0.1:1883`), and `Zigbee2MQTT 2.14.4` (`Node v24.24.0`, `COM3`, `EmberZNet 7.4.4 [GA]`, `EZSP v13`, channel `25`, `rtscts: false`, `127.0.0.1:8080`) running via 3 persistent boot tasks (`HTTP 200`, `openbridge doctor` `required_global: READY`, `SMOKE_RC=0`, `2884/5993 MB` RAM with `3110 MB` free, `85.47 GB` disk free). R&D findings (`TECHNICAL_FEEDBACK.md`): real physical RAM `4×1.5 GB` (`6.0 GB` / `5993 MB` vs `8 GB` expected), generic SMBIOS, BIOS `AMI HL0201` (`2026-09-14`), `UNIQCELL Q15.6`, factory residual `C:\Test_Tool`, `TPM-WMI 1801`, `GbE 100 Mbps`, missing factory CP210x driver, and SM Bus `5AD4`. Added app-less `SNZB-03P` guide (`W6_OPENBRIDGE_HOST.md`), [evidence](docs/evidence/chinapc-w6-18dec.md), [architecture SVG](docs/assets/partners/chinapc-w6-architecture.svg), and [host installer](scripts_w6/w6_install_openbridge_host.ps1) (`-DryRun`).

<!-- whatsnew:end -->

<sub>Times are Paris time (CET). Full history: [CHANGELOG](CHANGELOG.md).</sub>

## Hardware partners

<!-- partners:start (promised to partners, checked in CI: see docs/partners/COMMITMENTS.md) -->
<table align="center">
  <tr>
    <td width="33%" align="center"><a href="https://www.engoeyewear.com"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/partners/engo-white.png"><img src="docs/assets/partners/engo-black.png" width="168" alt="ENGO smart glasses"></picture></a></td>
    <td width="33%" align="center"><a href="https://www.activelook.net"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/partners/activelook-white.svg"><img src="docs/assets/partners/activelook-black.svg" width="180" alt="ActiveLook by Microoled"></picture></a></td>
    <td width="33%" align="center"><a href="https://heltec.cn/"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/partners/heltec-white.svg"><img src="docs/assets/partners/heltec-black.svg" width="175" alt="Heltec Automation"></picture></a></td>
  </tr>
  <tr>
    <td width="33%" align="center"><a href="https://www.elecrow.com"><img src="docs/assets/partners/elecrow.png" width="180" alt="Elecrow"></a></td>
    <td width="33%" align="center"><a href="https://www.airgradient.com"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/partners/airgradient-white.svg"><img src="docs/assets/partners/airgradient-color.svg" width="92" alt="AirGradient"></picture></a></td>
    <td width="33%" align="center"><a href="https://szboxking.com"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/partners/chinapc-white.png"><img src="docs/assets/partners/chinapc-black.png" width="180" alt="ChinaPC"></picture></a></td>
  </tr>
  <tr>
    <td width="33%" align="center"><a href="https://www.ssk.cn/"><img src="docs/assets/partners/ssk.png" width="90" alt="SSK Technology"></a></td>
    <td width="33%" align="center"><a href="https://sawatell.shop/"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/partners/sawatell-plate.png"><img src="docs/assets/partners/sawatell.png" width="115" alt="Sawatell"></picture></a></td>
    <td width="33%" align="center"><a href="https://www.kalea-informatique.com/"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/partners/kalea-white.png"><img src="docs/assets/partners/kalea.png" width="180" alt="Kalea Informatique"></picture></a></td>
  </tr>
  <tr>
    <td width="33%" align="center"><a href="https://retrogear.gg/?ref=openbridge-github"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/partners/retrogear-white.svg"><img src="docs/assets/partners/retrogear-black.svg" width="180" alt="RetroGear"></picture></a></td>
    <td width="33%" align="center"><a href="https://thermoceram.fr/"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/partners/thermoceram-white.png"><img src="docs/assets/partners/thermoceram-black.png" width="180" alt="ThermoCeram"></picture></a></td>
    <td width="33%" align="center"><a href="https://elmicro.com/"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/partners/elmicro-white.svg"><img src="docs/assets/partners/elmicro-black.svg" width="180" alt="ELMICRO Computer - LAWICEL CANUSB"></picture></a></td>
  </tr>
  <tr>
    <td width="33%" align="center"><a href="https://www.magedok.com/"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/partners/magedok-white.png"><img src="docs/assets/partners/magedok-black.png" width="180" alt="Magedok"></picture></a></td>
    <td></td>
    <td></td>
  </tr>
  <tr>
    <td colspan="3" align="center"><sub><a href="https://www.engoeyewear.com">ENGO</a> × <a href="https://www.activelook.net">ActiveLook</a> · <a href="https://heltec.cn/">Heltec</a> <a href="https://heltec.org/project/wifi-lora-32-v4/">WiFi LoRa 32 V4</a> · <a href="https://www.elecrow.com">Elecrow</a> <a href="https://www.elecrow.com/crowpanel-advance-4-3-hmi-esp32-800x480-ai-display-ips-touch-artificial-intelligent-screen.html">CrowPanel Advance 4.3-inch</a> + ESP32-H2 · <a href="https://www.airgradient.com">AirGradient</a> <a href="https://www.airgradient.com/shop/#!/AirGradient-ONE-Indoor-Monitor-I-9PSL-Kit/p/594725501">ONE I-9PSL</a> · <a href="https://szboxking.com">ChinaPC</a> W6 + ZBDongle-E · <a href="https://www.ssk.cn/">SSK</a> DK204 · <a href="https://sawatell.shop/">Sawatell</a> Shelly H&amp;T Gen3 + SONOFF SNZB-02LD + SNZB-06P · <a href="https://www.kalea-informatique.com/">Kalea Informatique</a> 7-port USB hub · <a href="https://retrogear.gg/?ref=openbridge-github">RetroGear</a> <a href="https://retrogear.gg/en/collections/emulation-handhelds?ref=openbridge-github">emulation handhelds</a> (<a href="docs/partners/RETROGEAR.md">Anbernic, pending arrival</a>) · <a href="https://thermoceram.fr/">ThermoCeram</a> connected dry-inertia radiator (<a href="docs/partners/THERMOCERAM.md">pending arrival</a>) · <a href="https://elmicro.com/">ELMICRO</a> <a href="https://www.canusb.com/">LAWICEL CANUSB</a> (<a href="docs/partners/ELMICRO.md">pending arrival</a>) · <a href="https://www.magedok.com/">Magedok</a> 16-inch 2K industrial monitor (<a href="docs/partners/MAGEDOK.md">pending arrival, Amazon Logistics FR3310287056</a>)</sub></td>
  </tr>
</table>
<!-- partners:end -->

<p align="center"><sub><a href="docs/partners/HARDWARE_PARTNERS.md">More about the partners →</a></sub></p>

## Quick start

Three ways to run it. Pick one.

<a id="try-it-in-2-minutes-no-hardware-needed"></a>

<!-- install-facts:start -->

| Path | Python | OpenBridge trained model |
|---|---|---|
| **Simulation** — [open in your browser](https://toskaman.github.io/openbridge/try.html) · no install, no device, no model | — | — |
| **Demo edition** — [one command](#demo-edition-one-command), Windows zip or Docker | Windows: 3.14 included · Linux/macOS: 3.12+ · Docker: 3.14 | **No** — public models only |
| **Full edition** — [from source](#full-edition-from-source): `git clone`, then `python -m src.server` | 3.12+ · standard library only | **Yes, if installed (not bundled)** |

<!-- install-facts:end -->

### Demo edition (one command)

Install in one command. No administrator rights. Each installer checks the result with the offline demo.

<details>
<summary><b>Show the install commands</b> — Windows, Linux and macOS, Docker</summary>

```sh
# Windows (PowerShell): downloads the zip with Python included and checks its SHA-256
irm https://raw.githubusercontent.com/toskaman/openbridge/main/scripts/install/install.ps1 | iex

# Linux and macOS (needs Python 3.12 or newer)
curl -fsSL https://raw.githubusercontent.com/toskaman/openbridge/main/scripts/install/install.sh | sh

# Docker (published on your machine only)
docker run --rm -p 127.0.0.1:18765:18765 ghcr.io/toskaman/openbridge:latest
```

Then open http://127.0.0.1:18765. You can also [download the Windows zip](https://github.com/toskaman/openbridge/releases/latest) (about 15 MB, Python included), unzip it and double-click *Start OpenBridge*.

The downloads are the **demo edition**: public models only (Llama 3.2 3B if you install it in Ollama, otherwise no model at all). They never use OpenBridge's own trained model.

</details>

### Full edition (from source)

Python 3.12 or newer, no other package needed.

<details>
<summary><b>Show the commands</b> — clone, offline demo, server</summary>

```sh
git clone https://github.com/toskaman/openbridge.git
cd openbridge
python -m src.cli demo      # offline demo, no devices required
python -m src.server        # then open http://127.0.0.1:18765
```

The full edition uses `openbridge-intent` first when it is installed; otherwise the public Llama 3.2 3B or the deterministic parser. `python -m pip install .` (or `python -m pip install -e .` for editable development) installs the `openbridge` and `openbridge-server` commands.

</details>

## How it works

1. **Discover.** OpenBridge looks for devices on your network, and over Bluetooth through a phone or a TV.
2. **Ask.** You say or type what you want, from the PC, a phone, the TV or a watch.
3. **Approve.** It proposes the change or the new buttons, and waits for your OK.
4. **Verify.** It sends the command, reads the device again, and keeps what it needs to undo a setting change.

More detail: [why OpenBridge, and what is already built](docs/WHY_OPENBRIDGE.md).

<p align="center">
  <img src="docs/assets/readme/interop-demo.svg" alt="Animated demo: a watch, tablet, laptop, phone, fridge, VR headset and smart glasses gain new skills and drive lights, a coffee machine, a smart plug and a robot vacuum" width="100%">
  <br><sub><i>Some scenes are concept previews. What is verified on real hardware is in the table below.</i></sub>
</p>

## See it in action

<p align="center"><sub>Filmed with a phone in front of the real devices, late October and early November 2026.</sub></p>

<table>
  <tr>
    <th width="33%" align="center">The TV starts the vacuum</th>
    <th width="33%" align="center">The watch as a TV remote</th>
    <th width="33%" align="center">A refusal</th>
  </tr>
  <tr>
    <td width="33%" align="center"><img src="docs/assets/readme/demo-tv-vacuum.webp" width="170" alt="Saying 'start vacuum' to the TV starts the robot vacuum"><br><sub>The TV had no vacuum buttons before.</sub></td>
    <td width="33%" align="center"><img src="docs/assets/readme/demo-watch-creates-tv-controls.webp" width="170" alt="Asking the watch for TV volume buttons, then using them"><br><sub>I ask for volume, then use it.</sub></td>
    <td width="33%" align="center"><img src="docs/assets/readme/demo-refused.webp" width="170" alt="OpenBridge refusing an action because the device state is stale"><br><sub>It could not confirm the vacuum's state, so it did nothing and said why.</sub></td>
  </tr>
</table>

<p align="center">
  <a href="https://youtu.be/TZaxCcRmrLQ" title="Watch the demo on YouTube"><img src="docs/assets/readme/demo-poster.jpg" width="50%" alt="Demo: I ask the TV, or the watch, and the robot vacuum starts"></a>
  <br><sub><a href="https://youtu.be/TZaxCcRmrLQ"><b>Watch the full demo</b></a> (3 min, YouTube) — the same devices, in one take.</sub>
</p>

## Proven on real hardware

I build it alone and test it on my own devices. This is what works today.

<details>
<summary><b>Open the device list</b> — 13 devices, 58 verified results (48 on real hardware, 7 in virtual machines, 3 on emulators)</summary>

<!-- device-rows:start -->

| Device | What works | Tested on |
|---|---|---|
| Android TV | Control panels made on request, voice requests, volume | real device |
| Samsung Galaxy Watch7 | Voice requests, buttons added and removed live | real device |
| Android phones (Xiaomi, Blackview) | Companion app, pairing, Bluetooth relay | real devices |
| [Tuya robot vacuum](docs/TUYA_LOCAL.md) | Start, pause, back to base, with its state checked | real device |
| Freebox Delta | List of devices on the network (read only) | real device |
| Windows PCs | Remote agent; each job needs your OK | real devices |
| ENGO 3 glasses | Menus and messages in the glasses, through the phone | real device |
| [Elecrow CrowPanel Advance 4.3](docs/evidence/elecrow-crowpanel-43-04dec.md) | Touch panel, live hub actions (2 runs on day 1; second-day badge run and ESP32-H2 pending) | real device |
| [Heltec WiFi LoRa 32 V4](docs/partners/HELTEC.md) | 868 MHz LoRa and Meshtastic EU868, over USB and Wi-Fi (4 runs on day 1; badge pending) | real device |
| Windows XP, Windows 7, Linux | Small agent | virtual machines |
| ESP32, Pixel 6, PICO OS 6 | Native agent and companion app | official emulators |
| AirGradient ONE | Air quality readings for alerts and automations, over its local API | in progress |
| ChinaPC W6 with a Zigbee kit | Home Assistant host with a door sensor and a smart plug | W6 + ZBDongle-E live on Win10 host; door/plug/HA bench pending |

<!-- device-rows:end -->

Each result has a record in the [evidence registry](docs/DEVICE_EVIDENCE.json): **58 verified entries** — **48 on real hardware**, **7 in full guest-OS virtual machines**, **3 on official platform emulators**. Emulator runs are marked as such and never counted as hardware proof. See also the [known limitations](docs/KNOWN_LIMITATIONS.md).

</details>

Tried it with something else? [Tell me what breaks](https://github.com/toskaman/openbridge/issues).

## OpenBridge and Home Assistant

Home Assistant runs the automations you set up. OpenBridge uses its devices ([guide](docs/HOME_ASSISTANT.md)) and adds two things it does not have:

- new controls made from a sentence, on the screen you pick, with no dashboard to build;
- a check on the device after every action, and an exact undo for setting changes (lights, Home Assistant, MQTT, Tuya, Android settings).

<a id="for-device-makers"></a>
## For device makers

If you make connected devices and want them to work with OpenBridge, I can write the integration, an emulator of your device and tests that run on every release. In return I ask for hardware I can keep and a technical contact. More in the [partner program](docs/partners/README.md), or write to [info@lepcpro.fr](mailto:info@lepcpro.fr?subject=OpenBridge%3A%20Hardware%20partnership).

## Documentation

[Quickstart](docs/QUICKSTART.md) · [Tutorials (one task each)](docs/tutorials/README.md) · [Connect your own device](docs/INTEGRATE_YOUR_DEVICE.md) · [Contributing](.github/CONTRIBUTING.md) · [Security](.github/SECURITY.md) · [Privacy](docs/PRIVACY.md) · [All documentation](docs/README.md)

## Acknowledgements

- Thank you to [Simon Peyton Jones](https://en.wikipedia.org/wiki/Simon_Peyton_Jones) for supporting OpenBridge. For a project built by one person, it means a lot.
- Special thanks to [TOWINIA](https://www.okpcbarcelona.com) for generously offering a hosted test server environment for OpenBridge. Although we ultimately opted for a different setup better suited to our specific workflow, we truly appreciate seeing companies actively support and invest in open-source initiatives.

## About me

I'm an independent developer (AMD ROCm Certified Associate) and I work on OpenBridge alone. My other projects are on [my GitHub profile](https://github.com/toskaman). Contact: [info@lepcpro.fr](mailto:info@lepcpro.fr?subject=OpenBridge).

---

<sub>"OpenBridge" is a working name; the project will be renamed later. License: open source under the [GNU AGPL-3.0](LICENSE). The integration kit is [Apache 2.0](LICENSES/Apache-2.0.txt). Companies that cannot follow the AGPL can get a [commercial licence](docs/partners/PARTNER_LICENSE.md). [Licensing details](docs/LICENSING.md) · [Third-party notices](docs/THIRD_PARTY.md) · [Changelog](CHANGELOG.md) · [Previous README versions](docs/archive/README_HISTORY.md)</sub>
