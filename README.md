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

- `2026-12-14 20:36` **Simple wins wave: French conformance pair, coverage census, fast pure suites, and audits (SIMULATED, ChinaPC SZBOX W6 + Sonoff ZBDongle-E):** the partner conformance matrix now exists in French too (107 documentation pairs checked). A census of 247 source modules finds only 2 with no test import at all; 101 modules lack a dedicated test file, ranked in `docs/evidence/UNCOVERED_MODULES.md` for future waves. Four new fast pure suites pin previously untested helpers (hypotheses, fabric diagnosis, voice validation, model resolution: 70 tests in milliseconds). A link sweep over 469 relative links in the main documents finds zero broken links. The device registry audit lists 16 real adapters without a dedicated row and one split CrowPanel identity to reconcile. A draft extension of the intent corpus (12 new labeled French requests, clearly marked unvalidated) is ready for review, and the Day 14 and Day 30 protocol is checked command by command against the real CLI help: every cited command and option exists, with five wording gaps listed for correction. The second full local run covers 4362 tests; its 14 remaining failures are exactly the ones isolated in the previous wave (owner work in progress in model selection, the CrowPanel test file, and the OpenAPI spec, plus the intentionally red intent-model evaluation), with the voice admission and partner-kit undo failures fixed. Still simulated on loopback: the Day 14, Day 30, device evidence and hardware matrix files stay untouched while the ChinaPC W6 and Sonoff ZBDongle-E are in transit.
- `2026-12-14 20:09` **Real voice and model measurements, hostile discovery, and two planner bugs fixed (local measurements, ChinaPC SZBOX W6 + Sonoff ZBDongle-E):** speech recognition is now measured on real French speech: the cached faster-whisper base model, through the repository voice path, scores a mean word error rate of 0.348 on eight FLEURS samples, and the noise curve goes from 0.316 clean to 1.0 at 0 dB. The shipped intent model is measured honestly and found short: 8 of 12 fixed French requests exact, 11 of 12 valid labels, warm median answer 0.293 s with cold calls up to 170 s; that test stays red on this machine until the model improves, and skips where no local model exists. A seeded fuzz of about 4700 malformed discovery announcements found and fixed real crashes in the mDNS, SSDP and BLE ingest paths and in AI discovery validation; a bogus XML encoding now returns None as the contract promises. A hostile capability battery found five defects in manifest validation and fixed them with atomic refusals. The planner fault catalog found two real bugs, both fixed: model calls had no planner-side deadline (the declared broker timeout is now honored, with the lock held until the abandoned call ends), and a broker reply without usage counters escaped as a raw KeyError instead of a typed refusal. Partner adapters pass a shared conformance battery (25 tests over three adapters) with a requirement-to-test traceability matrix for manufacturers. The remaining Forge failures are isolated to work in progress in the model selection module, not to this machine's environment. Everything stays simulated on loopback except these local model and voice measurements: the Day 14, Day 30, device evidence and hardware matrix files remain untouched while the ChinaPC W6 and the Sonoff ZBDongle-E are in transit.
- `2026-12-14 19:33` **The bench gains door and plug emulators, a live local LLM probe, and a full-suite run (SIMULATED except the local model probe, ChinaPC SZBOX W6 + Sonoff ZBDongle-E):** the Sonoff emulators now cover the bench hardware itself: a door contact sensor that stays silent after a reboot until its first event, and a smart plug whose return after a power cut follows its recorded `power_on_behavior` (off, on or previous). The shared loopback HTTP fake can now answer sequenced failures, truncate its body, or reset the connection, and the MQTT test brokers record their socket errors instead of swallowing them. Two real model probes run on this machine: a live local Ollama test measured 92 s and 60 s answers from two installed models (an anti-hang guard, not a speed claim), and the voice model finder now actually finds the cached faster-whisper snapshot it missed before when the cache home already ended in `hub`. The pairing code passes the official CPace draft test vectors for the first time, with a clause by clause parity audit against the Android twin. The renderer prompt regression is fixed on the code side: the default prompt carries the full live skill catalog again, with the top-N selection kept as an explicit option. The clean-install check picks a free port by itself, because its old default collided with the CrowPanel bridge port on this machine. A first full local run covers 4284 tests: the 16 failures it shows were isolated one by one and are pre-existing (owner work in progress and this machine's Ollama environment), none from this wave. The generated site and the wheel package were rebuilt. Nothing here is measured on the real W6: the Day 14, Day 30, device evidence and hardware matrix files stay untouched while the ChinaPC W6 and the Sonoff ZBDongle-E are in transit.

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
    <td colspan="3" align="center"><sub><a href="https://www.engoeyewear.com">ENGO</a> × <a href="https://www.activelook.net">ActiveLook</a> · <a href="https://heltec.cn/">Heltec</a> <a href="https://heltec.org/project/wifi-lora-32-v4/">WiFi LoRa 32 V4</a> · <a href="https://www.elecrow.com">Elecrow</a> <a href="https://www.elecrow.com/crowpanel-advance-4-3-hmi-esp32-800x480-ai-display-ips-touch-artificial-intelligent-screen.html">CrowPanel Advance 4.3-inch</a> + ESP32-H2 · <a href="https://www.airgradient.com">AirGradient</a> <a href="https://www.airgradient.com/shop/#!/AirGradient-ONE-Indoor-Monitor-I-9PSL-Kit/p/594725501">ONE I-9PSL</a> · <a href="https://szboxking.com">ChinaPC</a> W6 + ZBDongle-E · <a href="https://www.ssk.cn/">SSK</a> DK204 · <a href="https://sawatell.shop/">Sawatell</a> Shelly H&amp;T Gen3 + SONOFF SNZB-02LD + SNZB-06P · <a href="https://www.kalea-informatique.com/">Kalea Informatique</a> 7-port USB hub</sub></td>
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
| **Full edition** — [from source](#full-edition-from-source): `git clone`, then `python -m src.server` | 3.14 · standard library only | **Yes, if installed (not bundled)** |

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

Python 3.14, no other package needed.

<details>
<summary><b>Show the commands</b> — clone, offline demo, server</summary>

```sh
git clone https://github.com/toskaman/openbridge.git
cd openbridge
python -m src.cli demo      # offline demo, no devices required
python -m src.server        # then open http://127.0.0.1:18765
```

The full edition uses `openbridge-intent` first when it is installed; otherwise the public Llama 3.2 3B or the deterministic parser. `python -m pip install -e .` adds the `openbridge` and `openbridge-server` commands.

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
| ChinaPC W6 with a Zigbee kit | Home Assistant host with a door sensor and a smart plug | hardware on its way |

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
