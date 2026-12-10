<h1 align="center">OpenBridge</h1>

<p align="center">Connect the devices you already own, let them control each other, and give them features they never had.</p>

<p align="center">
  <a href="https://toskaman.github.io/openbridge/try.html"><img src="https://img.shields.io/badge/Try_it-in_your_browser-7c3aed?style=for-the-badge" alt="Try it in your browser"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-AGPL--3.0-1f6feb?style=for-the-badge" alt="License: AGPL-3.0"></a>
</p>

<p align="center"><sub><a href="README.fr.md">Lire en français</a> · <a href="https://toskaman.github.io/openbridge/">Website</a></sub></p>

**The problem:** every brand locks its devices into its own app, so the things you already own can't work together and the controls you want don't exist.

- 🗣️ **New controls from one sentence.** "Put the vacuum buttons on the TV", "make my watch a TV remote": OpenBridge builds it on the devices you have.
- 🏠 **Runs at home.** A small AI model runs on a PC in your home. No cloud account needed.
- ✅ **You stay in charge.** It waits for your OK, checks on the device that it worked, and undoes setting changes exactly. One-shot commands (start the vacuum, run a PC command) can't be undone.
- 🔒 **Hard limits.** Fixed rules in the code refuse door locks and alarms, whatever the AI says.
- 🔌 **Works with what you have.** Android phones, TVs and watches, Home Assistant, MQTT, routers, ENGO smart glasses, PCs.
- 📦 **Demo edition in one command.** Windows, Linux, macOS or Docker; full edition from source. Open source (AGPL-3.0).

## Three ways to run OpenBridge

Pick a path. The install commands are below.

<!-- install-facts:start -->

| Path | Python | OpenBridge trained model |
|---|---|---|
| **Simulation** — [open in your browser](https://toskaman.github.io/openbridge/try.html) · no install, no device, no model | — | — |
| **Demo edition** — [one command](#demo-edition-one-command), Windows zip or Docker | Windows: 3.14 included · Linux/macOS: 3.12+ · Docker: 3.14 | **No** — public models only |
| **Full edition** — [from source](#full-edition-from-source): `git clone`, then `python -m src.server` | 3.14 · standard library only | **Yes, if installed (not bundled)** |

<!-- install-facts:end -->

The full edition uses `openbridge-intent` first when it is installed; otherwise the public Llama 3.2 3B or the deterministic parser. The demo edition never uses it.

<p align="center">
  <a href="https://youtu.be/EU9ymzJjFwE" title="Watch the OpenBridge film on YouTube"><img src="docs/assets/readme/film-poster.jpg" width="100%" alt="Watch the OpenBridge film (3 min) on YouTube"></a>
  <br><sub><b><a href="https://youtu.be/EU9ymzJjFwE">Watch the film</a></b> (3 min, YouTube)</sub>
</p>

I build it alone and test it on my own devices: [see what works on real hardware](#proven-on-real-hardware). Tried it with something else? [Tell me what breaks](https://github.com/toskaman/openbridge/issues).

## OpenBridge and Home Assistant

Home Assistant runs the automations you set up. OpenBridge can use its devices ([guide](docs/HOME_ASSISTANT.md)) and adds what it doesn't have:

- new controls made from a sentence, on the screen you pick (TV, watch, phone, glasses), with no dashboard to build;
- a check on the device after every action, and an exact undo for setting changes (lights, Home Assistant, MQTT, Tuya, Android settings). Home Assistant has no built-in undo.

## Try it in 2 minutes (no hardware needed)

In your browser, with no install: the [simulation](https://toskaman.github.io/openbridge/try.html). There is also a [compatibility list](https://toskaman.github.io/openbridge/compatibility.html) and [benchmarks](https://toskaman.github.io/openbridge/benchmarks.html).

### Demo edition (one command)

Install in one command (demo edition, no administrator rights; each installer checks the result with the offline demo):

```sh
# Windows (PowerShell): downloads the zip with Python included and checks its SHA-256
irm https://raw.githubusercontent.com/toskaman/openbridge/main/scripts/install/install.ps1 | iex

# Linux and macOS (needs Python 3.12 or newer)
curl -fsSL https://raw.githubusercontent.com/toskaman/openbridge/main/scripts/install/install.sh | sh

# Docker (published on your machine only)
docker run --rm -p 127.0.0.1:18765:18765 ghcr.io/toskaman/openbridge:latest
```

Then open http://127.0.0.1:18765. You can also [download the Windows zip](https://github.com/toskaman/openbridge/releases/latest)
(about 15 MB, Python included), unzip it and double-click *Start OpenBridge*.

The downloads are the **demo edition**: public AI models only (Llama 3.2 3B if you install it in Ollama, otherwise no
model at all), never OpenBridge's own trained model.

### Full edition (from source)

The **full edition** runs from source (Python 3.14, no other package needed):

```sh
git clone https://github.com/toskaman/openbridge.git
cd openbridge
python -m src.cli demo      # offline demo, no devices required
python -m src.server        # then open http://127.0.0.1:18765
```

`python -m pip install -e .` adds the `openbridge` and `openbridge-server` commands. How to contribute:
[CONTRIBUTING.md](CONTRIBUTING.md).

Documentation: [quickstart](docs/QUICKSTART.md), [tutorials](docs/tutorials/README.md), [connect your own device](docs/INTEGRATE_YOUR_DEVICE.md), [security](SECURITY.md), [privacy](docs/PRIVACY.md), [everything else](docs/README.md).

<!-- partners:start (promised to partners, checked in CI: see docs/partners/COMMITMENTS.md) -->
<p align="center">
  <sub><b>Hardware partners</b></sub>
  <br><br>
  <a href="https://www.engoeyewear.com"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/partners/engo-white.png"><img src="docs/assets/partners/engo-black.png" height="34" alt="ENGO smart glasses"></picture></a>
  &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;
  <a href="https://www.activelook.net"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/partners/activelook-white.svg"><img src="docs/assets/partners/activelook-black.svg" height="40" alt="ActiveLook by Microoled"></picture></a>
  &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;
  <a href="https://heltec.cn/"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/partners/heltec-white.svg"><img src="docs/assets/partners/heltec-black.svg" height="40" alt="Heltec Automation"></picture></a>
  <br><br>
  <a href="https://www.elecrow.com"><img src="docs/assets/partners/elecrow.png" height="32" alt="Elecrow"></a>
  &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;
  <a href="https://www.airgradient.com"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/partners/airgradient-white.svg"><img src="docs/assets/partners/airgradient-color.svg" height="40" alt="AirGradient"></picture></a>
  &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;
  <a href="https://szboxking.com"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/partners/chinapc-white.png"><img src="docs/assets/partners/chinapc-black.png" height="34" alt="ChinaPC"></picture></a>
  &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;
  <a href="https://www.ssk.cn/"><img src="docs/assets/partners/ssk.png" height="38" alt="SSK Technology"></a>
  &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;
  <a href="https://sawatell.shop/"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/partners/sawatell-plate.png"><img src="docs/assets/partners/sawatell.png" height="38" alt="Sawatell"></picture></a>
  &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;
  <a href="https://www.lattepanda.com/"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/partners/lattepanda-white.svg"><img src="docs/assets/partners/lattepanda-black.svg" height="38" alt="LattePanda by DFRobot"></picture></a>
  &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;
  <a href="https://www.kalea-informatique.com/"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/partners/kalea-white.png"><img src="docs/assets/partners/kalea.png" height="22" alt="Kalea Informatique"></picture></a>
  <br><sub><a href="https://www.engoeyewear.com">ENGO</a> × <a href="https://www.activelook.net">ActiveLook</a> · <a href="https://heltec.cn/">Heltec</a> <a href="https://heltec.org/project/wifi-lora-32-v4/">WiFi LoRa 32 V4</a> · <a href="https://www.elecrow.com">Elecrow</a> <a href="https://www.elecrow.com/crowpanel-advance-4-3-hmi-esp32-800x480-ai-display-ips-touch-artificial-intelligent-screen.html">CrowPanel Advance 4.3-inch</a> + ESP32-H2 · <a href="https://www.airgradient.com">AirGradient</a> <a href="https://www.airgradient.com/shop/#!/AirGradient-ONE-Indoor-Monitor-I-9PSL-Kit/p/594725501">ONE Indoor Monitor I-9PSL</a> · <a href="https://szboxking.com">ChinaPC</a> W6 mini PC + ZBDongle-E · <a href="https://www.ssk.cn/">SSK</a> DK204 NVMe/SATA docking station · <a href="https://sawatell.shop/">Sawatell</a> Shelly H&amp;T Gen3 + SONOFF SNZB-02LD + SNZB-06P · <a href="https://www.lattepanda.com/">LattePanda</a> by <a href="https://www.dfrobot.com/">DFRobot</a> <a href="https://www.lattepanda.com/lattepanda-3-delta">LattePanda 3 Delta</a> · <a href="https://www.kalea-informatique.com/">Kalea Informatique</a> 7-port USB hub with per-port switches</sub>
</p>
<!-- partners:end -->

---

## What's new

<!-- whatsnew:start (newest first, "YYYY-MM-DD HH:MM" Paris time; update on EVERY change, see AGENTS.md) -->

- `2026-12-10 16:30` **Air quality: ask with your own words, get a plain answer.** The Air quality page answers questions such as "Quelle est la qualité de l'air ?", "Y a-t-il des particules ?" or "Faut-il aérer ?" with a plain level (bon, moyen or mauvais in French; good, medium or bad in English) and what to do, without numbers; only a direct question about the thresholds states them. French and English, offline, 62 tested phrasings, and the answer is spoken with the same local voice when it is on. [Guide](docs/AIR_QUALITY.md)
- `2026-12-10 16:25` **Install table and Tuya local page: readable on every screen.** The home page and both READMEs compare the simulation, demo edition and full edition in one installation table, with the Python version and the trained model for each path. The Tuya local page documents the 12 data points, two reversible settings, 12 typed commands, a safe `status()` dump and the compatibility limits; its tables and navigation fit phones, tablets and desktops in French and English. [Install table](https://toskaman.github.io/openbridge/#install) · [Tuya local](https://toskaman.github.io/openbridge/tuya-local.html)
- `2026-12-10 16:20` **Air quality voice alerts (AirGradient ONE): PM2.5 and CO2 said out loud.** The Air quality page reads the AirGradient ONE on your own network and speaks a sentence when PM2.5 goes above 500 µg/m³ (someone is vaping or smoking, air the room), CO2 above 1500 ppm (a lot of CO2, not enough fresh air) and CO2 at 1800 ppm or more (dangerous, open everything at once, headaches and confusion can follow). French and English, with a 63 MB Piper neural voice on the PC, Windows speech as fallback and the browser voice as last resort; a volume slider and an on/off switch on the PC and in the Companion (0.38.0). Read-only: nothing is sent to a cloud. [Guide](docs/AIR_QUALITY.md)
- `2026-12-10 12:40` **AirGradient ONE (`I-9PSL-DE`) native local integration & live hardware proof.** Added `_airgradient._tcp` mDNS discovery, `airgradient_one` local REST adapter (read-only by default, salted serial pseudonymization, opt-in reversible settings + Undo, offline MQTT parser), `airgradient_one_emulator`, runtime primitives, and `airgradient_bench.py` verified on real `I-9PSL-DE_kit` hardware (`387/387` HTTP requests, passive USB-CDC UART, `led_bar_test` + Undo; `SHT40`/`SGP41` absent from kit). [Partner](docs/partners/AIRGRADIENT.md) · [Evidence](docs/evidence/airgradient-one-10dec.md)
- `2026-12-09 13:25` **Heltec WiFi LoRa 32 V4R8 (868 MHz LoRa + Meshtastic preset)** — Dual USB (`COM13`) and Wi-Fi STA TCP `v5 sealed` (`X25519 + HKDF-SHA256 + XChaCha20-Poly1305`) hardware verification on [Heltec Automation](https://heltec.cn/)'s [WiFi LoRa 32 V4](https://heltec.org/project/wifi-lora-32-v4/), with `SX1262` + `KCT8103L` FEM 868 MHz control, Meshtastic EU868 LongFast preset (`869.525 MHz SF11 BW250`, `0x24B4`) + 16-byte OTA header helpers, `heltec_lora_emulator`, `heltec_lora_ingest`, and `TECHNICAL_FEEDBACK.md` for Heltec R&D (Day 1 of >=2 UTC days verified; 2nd 868 MHz node OTA RX pending). [Partner](docs/partners/HELTEC.md) · [Tutorial](docs/tutorials/07-heltec-wifi-lora-v4.md)

<!-- whatsnew:end -->

<sub>Times are Paris time (CET). Full history: [CHANGELOG](CHANGELOG.md).</sub>

---

## See it in action

<sub>Filmed with a phone pointed at the real devices, late October and early November 2026.</sub>

<table>
  <tr>
    <td align="center" width="33%">
      <img src="docs/assets/readme/demo-tv-vacuum.webp" width="260" alt="Saying 'start vacuum' to the TV starts the robot vacuum"><br>
      <b>Talking to the TV starts the vacuum</b><br>
      <sub>The TV had no vacuum buttons before.</sub>
    </td>
    <td align="center" width="33%">
      <img src="docs/assets/readme/demo-watch-creates-tv-controls.webp" width="260" alt="Asking the watch for TV volume buttons, then using them"><br>
      <b>The watch as a TV remote</b><br>
      <sub>I ask for volume buttons, then use them.</sub>
    </td>
    <td align="center" width="33%">
      <img src="docs/assets/readme/demo-refused.webp" width="260" alt="OpenBridge refusing an action because the device state is stale"><br>
      <b>A refusal</b><br>
      <sub>It could not confirm the vacuum's state, so it did nothing and said why.</sub>
    </td>
  </tr>
</table>

<p align="center">
  <a href="https://youtu.be/TZaxCcRmrLQ" title="Watch the demo on YouTube"><img src="docs/assets/readme/demo-poster.jpg" width="70%" alt="Demo: I ask the TV, or the watch, and the robot vacuum starts"></a>
  <br><sub><a href="https://youtu.be/TZaxCcRmrLQ">Watch the full demo</a> (3 min, YouTube), filmed with a phone on the real devices.</sub>
</p>

## How it works

1. OpenBridge looks for devices on your network, and over Bluetooth through a phone or a TV, and notes what each one accepts.
2. You ask for something, typed or spoken, from the PC, a phone, the TV or a watch.
3. It proposes the change or the new buttons and waits for your OK.
4. It sends the command, reads the device again to check the result, and, for a setting change, keeps what it needs to undo it.

More detail: [why OpenBridge, and what is already built](docs/WHY_OPENBRIDGE.md).

<p align="center">
  <img src="docs/assets/readme/interop-demo.svg" alt="Animated demo: a watch, tablet, laptop, phone, fridge, VR headset and smart glasses gain new skills and drive lights, a coffee machine, a smart plug and a robot vacuum" width="100%">
  <br><sub><i>Some scenes are concept previews. What is verified on real hardware is listed under <a href="#proven-on-real-hardware">Proven on real hardware</a>.</i></sub>
</p>

## Proven on real hardware

| Device | What OpenBridge does with it | Tested on |
|---|---|---|
| Android TV | Control panels made on request, voice requests, volume | the real device |
| Samsung Galaxy Watch7 | Voice requests, buttons added and removed live | the real device |
| Android phones (Xiaomi, Blackview) | Companion app, pairing, Bluetooth relay | the real devices |
| [Tuya robot vacuum](docs/TUYA_LOCAL.md) | Start, pause, back to base, with its state checked after | the real device |
| Freebox Delta | List of devices on the network (read only) | the real device |
| Windows PCs | Remote agent; each job needs your OK | the real devices |
| ENGO 3 glasses | Menus and messages in the glasses, through the phone | the real device |
| Windows XP, Windows 7, Linux | Small agent | virtual machines |
| ESP32, Pixel 6, PICO OS 6 | Native agent and companion app | official emulators |
| Elecrow CrowPanel Advance 4.3 | Touch control panel, live hub actions (2 Day-1 runs verified; 2nd-day badge run + ESP32-H2 pending) | the real device ([evidence](docs/evidence/elecrow-crowpanel-43-04dec.md)) |
| [Heltec WiFi LoRa 32 V4](https://heltec.org/project/wifi-lora-32-v4/) (V4R8) | 868 MHz LoRa (`SX1262` + `KCT8103L` FEM) + Meshtastic EU868 LongFast preset over USB (`COM13`) & Wi-Fi STA TCP `v5 sealed` (Day 1 of >=2 UTC days verified; 2nd 868 MHz node OTA RX pending) | the real device ([partner](docs/partners/HELTEC.md) · [tutorial](docs/tutorials/07-heltec-wifi-lora-v4.md)) |
| AirGradient ONE (I-9PSL) | Air quality readings for alerts and automations, over its local API | integration in progress |
| ChinaPC W6 with a Zigbee kit | Home Assistant host with a door sensor and a smart plug | hardware on its way |

Each result has a record in the [evidence registry](docs/DEVICE_EVIDENCE.json). The registry currently holds **49 verified entries**: **39 on real hardware**, **7 in full guest-OS virtual machines**, and **3 on official platform emulators**. Emulator runs are marked as such and are not counted as hardware proof. Also see the [known limitations](docs/KNOWN_LIMITATIONS.md).

## Hardware partners

<p align="center">
  <a href="https://www.engoeyewear.com"><img src="docs/assets/readme/partner-engo.svg" width="100%" alt="Official hardware partner: ENGO smart glasses, powered by ActiveLook by Microoled"></a>
</p>

<p align="center">
  <a href="https://heltec.cn/"><img src="docs/assets/readme/partner-heltec.svg" width="100%" alt="Official hardware partner: Heltec Automation, WiFi LoRa 32 V4 development board"></a>
</p>

<p align="center">
  <a href="https://www.elecrow.com"><img src="docs/assets/readme/partner-elecrow.svg" width="100%" alt="Official hardware partner: Elecrow, CrowPanel Advance 4.3-inch (ESP32-S3) and ESP32-H2 module"></a>
</p>

<p align="center">
  <a href="https://www.airgradient.com"><img src="docs/assets/readme/partner-airgradient.svg" width="100%" alt="Official hardware partner: AirGradient, AirGradient ONE Indoor Monitor I-9PSL kit"></a>
</p>

<p align="center">
  <a href="https://szboxking.com"><img src="docs/assets/readme/partner-chinapc.svg" width="100%" alt="Official hardware partner: ChinaPC, W6 mini PC (Celeron N3450) with a Sonoff ZBDongle-E for Home Assistant and Zigbee"></a>
</p>

<p align="center">
  <a href="https://www.ssk.cn/"><img src="docs/assets/readme/partner-ssk.svg" width="100%" alt="Official hardware partner: SSK Technology, SSK DK204 NVMe/SATA docking station for the OpenBridge test bench"></a>
</p>

<p align="center">
  <a href="https://sawatell.shop/"><img src="docs/assets/readme/partner-sawatell.svg" width="100%" alt="Official hardware partner: Sawatell, Shelly H&amp;T Gen3, SONOFF SNZB-02LD and SNZB-06P sensors for the OpenBridge test bench"></a>
</p>

<p align="center">
  <a href="https://www.lattepanda.com/"><img src="docs/assets/readme/partner-lattepanda.svg" width="100%" alt="Official hardware partner: LattePanda by DFRobot, LattePanda 3 Delta x86 single-board computer for the OpenBridge test bench"></a>
</p>

<p align="center">
  <a href="https://www.kalea-informatique.com/"><img src="docs/assets/readme/partner-kalea.svg" width="100%" alt="Official hardware partner: Kalea Informatique, 7-port USB hub with an on/off button per port for the OpenBridge test bench"></a>
</p>

<p align="center"><a href="docs/partners/HARDWARE_PARTNERS.md">Learn more about our partners →</a></p>

## Acknowledgements

- Thank you to [Simon Peyton Jones](https://en.wikipedia.org/wiki/Simon_Peyton_Jones) for supporting OpenBridge. For a project built by one person, it means a lot.
- Special thanks to [TOWINIA](https://www.okpcbarcelona.com) for generously offering a hosted test server environment for OpenBridge. Although we ultimately opted for a different setup better suited to our specific workflow, we truly appreciate seeing companies actively support and invest in open-source initiatives.

<a id="for-device-makers"></a>
## For device makers

If you make connected devices and want them to work with OpenBridge, I can write the integration, an emulator of your device and tests that run on every release. In return I ask for hardware I can keep and a technical contact. More in the [partner program](docs/partners/README.md), or write to [info@lepcpro.fr](mailto:info@lepcpro.fr?subject=OpenBridge%3A%20Hardware%20partnership).

## About me

I'm an independent developer (AMD ROCm Certified Associate) and I work on OpenBridge alone. My other projects are on [my GitHub profile](https://github.com/toskaman). Contact: [info@lepcpro.fr](mailto:info@lepcpro.fr?subject=OpenBridge).

---

<sub>"OpenBridge" is a working name; the project will be renamed later. License: open source under the [GNU AGPL-3.0](LICENSE). The integration kit is [Apache 2.0](LICENSES/Apache-2.0.txt). Companies that cannot follow the AGPL can get a [commercial licence](docs/partners/PARTNER_LICENSE.md). [Licensing details](docs/LICENSING.md) · [Third-party notices](THIRD_PARTY.md) · [Changelog](CHANGELOG.md) · [Previous README versions](docs/archive/README_HISTORY.md)</sub>
