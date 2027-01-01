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

<p align="center"><sub><a href="README.fr.md">Lire en français</a> · <a href="https://toskaman.github.io/openbridge/">Website</a> · <a href="docs/START_HERE.md">Start here (5 min)</a> · <a href="#quick-start">Quick start</a> · <a href="docs/README.md">All documentation</a></sub></p>

<p align="center"><sub>Current release: core v0.8.0 · Android Companion 0.43.0 · <a href="docs/partners/PLANS.md">Commercial licensing &amp; hardware partnerships</a> · <a href="mailto:info@lepcpro.fr?subject=OpenBridge%3A%20Commercial%20licensing">info@lepcpro.fr</a></sub></p>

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
  <a href="https://youtu.be/usHpHUufpgY" title="Watch the OpenBridge film on YouTube"><img src="docs/assets/readme/film-poster.jpg" width="100%" alt="Watch the OpenBridge film (3 min) on YouTube"></a>
  <br><sub><b><a href="https://youtu.be/usHpHUufpgY">Watch the film</a></b> (3 min, YouTube)</sub>
</p>

## What's new

<!-- whatsnew:start (newest first, "YYYY-MM-DD HH:MM" Paris time; update on EVERY change, see AGENTS.md) -->

- `2027-01-01 20:30` **Mac tests without the long wait:** every change is now tested on an Intel Mac, because GitHub often has no free Apple silicon Mac. The same tests run on Apple silicon (`macos-26`) every week, and a run that got no machine is asked again, up to three times. Updates of the GitHub actions now come in one pull request. Two tests no longer fail when another part of the run reads the clock.
- `2027-01-01 18:40` **Safer readers for network devices:** a device could hide a forbidden XML document behind another text encoding, or stop a reader with an odd answer; both are now refused. Discovery listens only on the home network card. The phone app lost an unused voice path without encryption. Every CI install is hash-locked, and random packets are tried on the readers every week.
- `2027-01-01 16:31` **Partner bench re-verification (read-only):** AirGradient ONE W6 MQTT soak (`574/574` msgs, `9.97 h`) and live REST/UART/MQTT checks recorded ([evidence](docs/evidence/airgradient-mqtt-2027-01-01.md)); Heltec V4R8 `v5 sealed` check verified (`tx_count 0->1`, `exec.run` refused; OLED photo added, [evidence](docs/evidence/heltec-v4r8-2027-01-01.md)); Kalea VL822 (`SS_5G`, `COM13`/`COM15` retained, [evidence](docs/evidence/kalea-vl822-2027-01-01.md)) and SSK DK204 read-only health/duplicate-serial checks updated ([evidence](docs/evidence/ssk-dk204-2027-01-01.md)). The device serial is hidden in the evidence.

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
    <td width="33%" align="center"><a href="http://www.orangepi.org/"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/partners/orangepi-white.svg"><img src="docs/assets/partners/orangepi-black.svg" width="180" alt="Orange Pi"></picture></a></td>
    <td></td>
  </tr>
  <tr>
    <td colspan="3" align="center"><sub><a href="https://www.engoeyewear.com">ENGO</a> × <a href="https://www.activelook.net">ActiveLook</a> · <a href="https://heltec.cn/">Heltec</a> <a href="https://heltec.org/project/wifi-lora-32-v4/">WiFi LoRa 32 V4</a> · <a href="https://www.elecrow.com">Elecrow</a> <a href="https://www.elecrow.com/crowpanel-advance-4-3-hmi-esp32-800x480-ai-display-ips-touch-artificial-intelligent-screen.html">CrowPanel Advance 4.3-inch</a> + ESP32-H2 · <a href="https://www.airgradient.com">AirGradient</a> <a href="https://www.airgradient.com/shop/#!/AirGradient-ONE-Indoor-Monitor-I-9PSL-Kit/p/594725501">ONE I-9PSL</a> · <a href="https://szboxking.com">ChinaPC</a> W6 + Zigbee kit (<a href="docs/partners/CHINAPC.md">in service on Windows 10</a>) · <a href="https://www.ssk.cn/">SSK</a> DK204 · <a href="https://sawatell.shop/">Sawatell</a> Shelly H&amp;T Gen3 · <a href="https://www.kalea-informatique.com/">Kalea Informatique</a> 7-port USB hub · <a href="https://retrogear.gg/?ref=openbridge-github">RetroGear</a> emulation handhelds (<a href="docs/partners/RETROGEAR.md">Anbernic, pending arrival</a>) · <a href="https://thermoceram.fr/">ThermoCeram</a> connected dry-inertia radiator (<a href="docs/partners/THERMOCERAM.md">received, not tested yet</a>) · <a href="https://elmicro.com/">ELMICRO</a> <a href="https://www.canusb.com/">LAWICEL CANUSB</a> (<a href="docs/partners/ELMICRO.md">pending arrival</a>) · <a href="https://www.magedok.com/">Magedok</a> 16-inch 2K industrial monitor (<a href="docs/partners/MAGEDOK.md">on the bench</a>) · <a href="http://www.orangepi.org/">Orange Pi</a> <a href="http://www.orangepi.org/html/hardWare/computerAndMicrocontrollers/details/Orange-Pi-6-Plus.html">Orange Pi 6 Plus</a> (<a href="docs/partners/ORANGEPI.md">pending arrival</a>) · <a href="https://esphome.io">ESPHome</a> local light protocol (<a href="docs/partners/esphome_light/README.md">CrowPanel panels &amp; ESPHome lights</a>)</sub></td>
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

OpenBridge then opens in your browser by itself. If it does not, open http://127.0.0.1:18765 manually, or launch *OpenBridge* from the Start menu. You can also [download the Windows zip](https://github.com/toskaman/openbridge/releases/latest/download/OpenBridge-Windows-x64.zip) (about 18 MB, Python included), unzip it and double-click *Start OpenBridge*.

If Windows SmartScreen says "Windows protected your PC": click *More info*, then *Run anyway*. The one-command installer above verifies the SHA-256 of the download before running anything.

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

**Editions (`src/runtime/edition.py`):** OpenBridge defines 6 tiers — `demo` (public downloads, public models only), `full` / `community` (public open-source source builds, full local capabilities including OpenBridge's own command model when installed), and the commercial/license-backed tiers `pro`, `enterprise`, and `oem` unlocked via `OB1.*` offline signed licenses (`fleet_ota`, `cloud_relay`, `rbac`, `siem_audit`, `oem_sdk`). See [docs/ARCHITECTURE.md#editions](docs/ARCHITECTURE.md#editions) and [commercial plans](docs/partners/PLANS.md).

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
<summary><b>Open the device list</b> — 13 devices, 62 verified results (52 on real hardware, 7 in virtual machines, 3 on emulators)</summary>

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
| [Elecrow CrowPanel Advance 4.3](docs/partners/ELECROW.md) | Touch control panel over USB and Wi-Fi (Verified by OpenBridge badge earned); replacement V1.4 received 2026-12-31, ESP32-H2 (`ot_rcp`) Test 1 Spinel identity & 20/20 stability verified 2027-01-01 (Tests 2–6 not run yet) | real device |
| [Heltec WiFi LoRa 32 V4](docs/partners/HELTEC.md) | 868 MHz LoRa and Meshtastic EU868, over USB and Wi-Fi (Verified by OpenBridge badge earned 2026-12-21) | real device |
| Windows XP, Windows 7, Linux | Small agent | virtual machines |
| ESP32, Pixel 6, PICO OS 6 | Native agent and companion app | official emulators |
| AirGradient ONE | Air quality readings for alerts and automations, over its local API (verified on the real device, 2026-12-10; live MQTT observed 2026-12-22, evidence file pending) | real device |
| ChinaPC W6 with a Zigbee kit | OpenBridge + Zigbee2MQTT server on Windows 10 with door/motion sensors (complete kit received; ZHA and Zigbee2MQTT door tests and OpenBridge through Home Assistant passed; 3 real power cuts passed with Home Assistant OS on a USB drive; Day 30 report in progress) | in progress |

<!-- device-rows:end -->

Each result has a record in the [evidence registry](docs/DEVICE_EVIDENCE.json): **62 verified entries** — **52 on real hardware**, **7 in full guest-OS virtual machines**, **3 on official platform emulators**. Emulator runs are marked as such and never counted as hardware proof. See also the [known limitations](docs/KNOWN_LIMITATIONS.md).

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

[Start here (5 min)](docs/START_HERE.md) · [Quickstart](docs/QUICKSTART.md) · [Tutorials (one task each)](docs/tutorials/README.md) · [Connect your own device](docs/INTEGRATE_YOUR_DEVICE.md) · [Contributing](.github/CONTRIBUTING.md) · [Security](.github/SECURITY.md) · [Privacy](docs/PRIVACY.md) · [All documentation](docs/README.md)

## Acknowledgements

- Thank you to [Simon Peyton Jones](https://en.wikipedia.org/wiki/Simon_Peyton_Jones) for supporting OpenBridge. For a project built by one person, it means a lot.
- Special thanks to [TOWINIA](https://www.okpcbarcelona.com) for generously offering a hosted test server environment for OpenBridge. Although we ultimately opted for a different setup better suited to our specific workflow, we truly appreciate seeing companies actively support and invest in open-source initiatives.

## About me

I'm an independent developer (AMD ROCm Certified Associate) and I work on OpenBridge alone. My other projects are on [my GitHub profile](https://github.com/toskaman). Contact: [info@lepcpro.fr](mailto:info@lepcpro.fr?subject=OpenBridge).

---

<sub>"OpenBridge" is a working name; the project will be renamed later. License: open source under the [GNU AGPL-3.0](LICENSE). The integration kit is [Apache 2.0](LICENSES/Apache-2.0.txt). Companies that cannot follow the AGPL can get a [commercial licence](docs/partners/PARTNER_LICENSE.md). [Licensing details](docs/LICENSING.md) · [Third-party notices](docs/THIRD_PARTY.md) · [Changelog](CHANGELOG.md) · [Previous README versions](docs/archive/README_HISTORY.md)</sub>
