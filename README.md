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

<p align="center"><sub>Current release: core v0.8.0 · Android Companion 0.42.0 · <a href="docs/partners/PLANS.md">Commercial licensing &amp; hardware partnerships</a> · <a href="mailto:info@lepcpro.fr?subject=OpenBridge%3A%20Commercial%20licensing">info@lepcpro.fr</a></sub></p>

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
  <a href="https://youtu.be/HESx2HJ7bas" title="Watch the OpenBridge film on YouTube"><img src="docs/assets/readme/film-poster.jpg" width="100%" alt="Watch the OpenBridge film (3 min) on YouTube"></a>
  <br><sub><b><a href="https://youtu.be/HESx2HJ7bas">Watch the film</a></b> (3 min, YouTube)</sub>
</p>

## What's new

<!-- whatsnew:start (newest first, "YYYY-MM-DD HH:MM" Paris time; update on EVERY change, see AGENTS.md) -->

- `2026-12-28 22:35` **OpenBridge 0.8.0 prepared:** the version moves from 0.7.0 to 0.8.0 with everything merged since 13 December, and the Android Companion moves to 0.42.0.
- `2026-12-28 22:34` **The Linux and macOS install command works again:** it asked for a file that no release had; the next releases publish it, the command checks it, and uninstalling never touches your data.
- `2026-12-28 22:33` **`pip install .` gives the complete application:** a third of the read routes and `openbridge backup` failed once installed; every command, page and route is now checked from a clean install.
- `2026-12-28 22:40` **Safer ChinaPC W6 automation and stricter local security:** the hallway light is switched off after a stop or a power cut, an unplugged Zigbee dongle is detected, installers keep an existing `mosquitto.conf`, and the phone update port opens only for a paired phone.
- `2026-12-28 22:50` **Partner pages tell where each device really is:** the README, the website and every partner page now agree, in English and French, on what is received, tested, not run yet or still pending arrival.
- `2026-12-28 22:45` **One language at a time in the PC interface:** the Connect assistant (Tuya, Home Assistant, Windows bridge) is in English when the interface is in English, Create, Explore, Workflows, Settings, Demo replay and Diagnostics are now in French when it is in French, and suggested automations show their description instead of “[object Object]”.
- `2026-12-25 01:33` **CI green-up: non-blocking server startup, race & runner fixes:** moved fabric discovery and startup warmups/APK server bind off the main thread before `serve_forever()` in `src/server.py` (fixing macOS `TimeoutError` / `no UI in 60s`), started the WindowsBridge keeper inside `_auth_lock` (`src/adapters/windows_bridge.py`, fixing `test_keeper_stops_on_close`), waited for both `bridge/state` and `bridge/info` with `5.0s` headroom in `dev/w6_eval.py` (fixing `test_slow_retained_delivery_still_reads_bridge`), switched `scripts/verify/clean_install_check.py` to a temp log file with `PYTHONUNBUFFERED=1`, `ProxyHandler({})`, `5s` timeout, and failure log dump, and rebalanced `install.yml` + `browser-macos` to `macos-15-intel`.
- `2026-12-25 00:40` **Cleanroom release-pack secret scan fix:** `tests/runtime/test_api_v2_secret_redact.py` now assembles synthetic secret test strings dynamically, unblocking `cleanroom.yml` / `scripts/release_pack.py app` without weakening scanner rules.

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
    <td colspan="3" align="center"><sub><a href="https://www.engoeyewear.com">ENGO</a> × <a href="https://www.activelook.net">ActiveLook</a> · <a href="https://heltec.cn/">Heltec</a> <a href="https://heltec.org/project/wifi-lora-32-v4/">WiFi LoRa 32 V4</a> · <a href="https://www.elecrow.com">Elecrow</a> <a href="https://www.elecrow.com/crowpanel-advance-4-3-hmi-esp32-800x480-ai-display-ips-touch-artificial-intelligent-screen.html">CrowPanel Advance 4.3-inch</a> + ESP32-H2 · <a href="https://www.airgradient.com">AirGradient</a> <a href="https://www.airgradient.com/shop/#!/AirGradient-ONE-Indoor-Monitor-I-9PSL-Kit/p/594725501">ONE I-9PSL</a> · <a href="https://szboxking.com">ChinaPC</a> W6 + Zigbee kit (<a href="docs/partners/CHINAPC.md">in service on Windows 10</a>) · <a href="https://www.ssk.cn/">SSK</a> DK204 · <a href="https://sawatell.shop/">Sawatell</a> Shelly H&amp;T Gen3 · <a href="https://www.kalea-informatique.com/">Kalea Informatique</a> 7-port USB hub · <a href="https://retrogear.gg/?ref=openbridge-github">RetroGear</a> emulation handhelds (<a href="docs/partners/RETROGEAR.md">Anbernic, pending arrival</a>) · <a href="https://thermoceram.fr/">ThermoCeram</a> connected dry-inertia radiator (<a href="docs/partners/THERMOCERAM.md">received, not tested yet</a>) · <a href="https://elmicro.com/">ELMICRO</a> <a href="https://www.canusb.com/">LAWICEL CANUSB</a> (<a href="docs/partners/ELMICRO.md">pending arrival</a>) · <a href="https://www.magedok.com/">Magedok</a> 16-inch 2K industrial monitor (<a href="docs/partners/MAGEDOK.md">on the bench</a>) · <a href="https://esphome.io">ESPHome</a> local light protocol (<a href="docs/partners/esphome_light/README.md">CrowPanel panels &amp; ESPHome lights</a>)</sub></td>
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
| [Elecrow CrowPanel Advance 4.3](docs/partners/ELECROW.md) | Touch control panel over USB and Wi-Fi (Verified by OpenBridge badge earned; ESP32-H2 tests blocked by a panel fault) | real device |
| [Heltec WiFi LoRa 32 V4](docs/partners/HELTEC.md) | 868 MHz LoRa and Meshtastic EU868, over USB and Wi-Fi (Verified by OpenBridge badge earned 2026-12-21) | real device |
| Windows XP, Windows 7, Linux | Small agent | virtual machines |
| ESP32, Pixel 6, PICO OS 6 | Native agent and companion app | official emulators |
| AirGradient ONE | Air quality readings for alerts and automations, over its local API (verified on the real device, 2026-12-10; live MQTT observed 2026-12-22, evidence file pending) | real device |
| ChinaPC W6 with a Zigbee kit | OpenBridge + Zigbee2MQTT server on Windows 10 with door/motion sensors (complete kit received; Home Assistant and smart-plug tests not run; Day 14/30 reports in progress) | in progress |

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
