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

| Path | Python | OpenBridge trained model |
|---|---|---|
| **Simulation** — [open in your browser](https://toskaman.github.io/openbridge/try.html) · no install, no device, no model | — | — |
| **Demo edition** — [one command](#demo-edition-one-command), Windows zip or Docker | Windows: 3.14 included · Linux/macOS: 3.12+ · Docker: 3.14 | **No** — public models only |
| **Full edition** — [from source](#full-edition-from-source): `git clone`, then `python -m src.server` | 3.14 · standard library only | **Yes, if installed (not bundled)** |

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

- `2026-12-08 18:30` **New homepage: three ways to run OpenBridge, and 49 verified entries.** The homepage now compares the simulation, the one-command demo edition and the full edition from source, with the public proof figure aligned to the registry: **49 verified entries** — **39 real hardware**, **7 VM**, **3 official emulators**. [Website](https://toskaman.github.io/openbridge/) · [Registry](docs/DEVICE_EVIDENCE.json)
- `2026-12-08 14:35` **Soak cycle integration tests: bounded failures and real tree cleanup.** `run_cycle` is now a module-level function covered by seven integration tests for the timestamp before `Popen`, process exit and non-timeout errors, the 124 timeout path, `Popen` failure, and a real parent/grandchild tree that must stop before the cycle returns; no 9-hour soak is launched. [Runner](scripts/verify/nightly_soak.py) · [Tests](tests/integration/test_nightly_soak_cycle.py)
- `2026-12-08 14:01` **Read-only CLI execution matrix: 15 strict read-only commands plus 5 first-use initializers, 20 snapshots.** The CLI classifies read-only commands by surface (identity, catalog, local state, history, evidence, devices) and runs 20 against temporary private/evidence roots with explicit seeds, network/subprocess/Core/vault guards and byte-for-byte state checks. Each JSON result is normalized and pinned in [snapshots.json](tests/cli/snapshots.json); no `src/` file was changed. [Matrix](tests/cli/read_only_matrix.py) · [Tests](tests/unit/test_cli_read_only_matrix.py)
- `2026-12-08 13:17` **E2E smoke manifest and bounded orchestrator.** All 24 browser smokes now have a manifest with `hermetic`, `hardware` and `manual` modes; 20 are hermetic, 19 start their own server and one needs none, while the three real-device/network checks and the external-server check stay opt-in. The orchestrator runs selected scripts sequentially with a per-script timeout, tree cleanup, logs and a JSON summary. [Manifest](tests/e2e/smoke_manifest.py) · [Runner](tests/e2e/run_smokes.py)
- `2026-12-08 12:54` **Test infrastructure: hermetic read-only CLI checks and a safer nightly runner.** Eight read-only CLI commands now run end to end with temporary private/evidence roots, network and subprocess guards and byte-for-byte state checks; the nightly runner records real timestamps, bounds each cycle, cleans the process tree on timeout or error, and only passes when F90 metrics, duration and graceful shutdown agree. The 20 hermetic browser smokes share one locale policy; 19 start their own HTTP server through the shared helper, and `control_consent` needs none. [Read-only tests](tests/unit/test_cli_read_only.py) · [Runner](scripts/verify/nightly_soak.py)

<details>
<summary>Older updates</summary>

- `2026-12-07 17:52` **2,733-scenario interoperability matrix.** Deterministic tests now drive the real Home Assistant, MQTT and Tuya adapters through every mapped domain/action, 1,440 value boundaries, exact Undo, policy refusals, 11 transport-fault rows and 920 French/English name or room orders; all 221 unique Home Assistant action pairs also pass through the real Executor consent/receipt path. The matrix exposed and fixed fuzzy name matches that could confuse a room word or a short device word with another device. All transports are simulated and labelled as such. [Matrix](tests/interop/SCENARIO_MATRIX.md)

- `2026-12-07 17:17` **Companion confirmations are visible at a glance.** Press results render above the quick controls as a green ✓ pill when the PC confirmed the action (restores and duplicate replays count as success), a red ! pill for a refusal, or an amber … reminder while a timeout waits for a late result; a late success replaces the reminder, a new profile clears the old pill, and the timeout copy is localized. The web home heading balances its two lines instead of leaving a lone “?”, and the composer placeholder no longer clips. Covered by result-contract and compiled-CSS tests. [Companion relay](companion/android/src/fr/openbridge/companion/RelayServer.java)
- `2026-12-07 15:40` **Companion presses: no more false "Not confirmed".** A completed press now confirms to the phone before optional status pushes, retries a lost result on the next signed poll, and the Companion accepts a result up to 60 s late, while unknown or revoked controls get an explicit refusal instead of disappearing from PC history; regression covers five presses with one lost result, the phone success line and five PC history rows. [Code](src/runtime/remote_controls.py)
- `2026-12-07 02:24` **SSK DK204 Pro validation: `53.1k IOPS`, `45.25 GiB` SHA-256 & byte-level SCSI VPD/BOS audit.** Measured [SSK Technology](https://www.ssk.cn/)'s DK204 on Windows `UASPStor` (`446.42 MiB/s` single Q8 read, `444.62` R / `413.75 MiB/s` W dual-bay, `27,091` single / `53,085.6` dual 4K Q32 IOPS, `45.25 GiB` SHA-256 verified over `300s` stress + `60s` cooldown at `39–41 °C`, `0` errors) plus Linux `usbip` BOT (`130.68 MiB/s` raw read, `1,637 IOPS` BOT serialization, `smartctl` `Data Units` audit), proved `SuperSpeedPlus 10Gbps` BOS + Windows `EX_V2 flags=0xb` capability, and isolated identical SCSI `VPD 0x80`/`0x83` (`012345678976` / `0x32031301c8934f14`) & Linux BOT discard `0B` vs `VPD 0xB2 LBPU=1`; bare-metal Linux `uas`, `10 Gbps` Gen 2, SATA & offline clone remain planned. [Evidence](docs/evidence/ssk-dk204-06dec.md) · [Technical feedback](docs/partners/ssk/TECHNICAL_FEEDBACK.md)
- `2026-12-06 23:00` **To do if you use the Elecrow CrowPanel with ESPHome: set its token on the PC.** Since the security update, OpenBridge opens the panel's network port only when the PC knows the panel's token: put the same value as `ob_hub_token` in `OPENBRIDGE_CROWPANEL_TOKEN` (or the OpenBridge vault), then restart OpenBridge, or the panel can no longer connect. The native CrowPanel firmware is not affected. [How](docs/partners/ELECROW.md#esphome-panel-set-the-token-on-the-pc-required-since-6-dec-2026)
- `2026-12-06 21:30` **Security audit follow-up: encrypted bridge by default, safer CrowPanel Wi-Fi bridge.** OpenBridge now refuses PC agents that cannot encrypt their link (`OPENBRIDGE_ALLOW_PLAIN=1` lets old ones in, with a warning each time); the Elecrow CrowPanel Wi-Fi bridge opens its network port only once you set its token, takes the token from a header only and can be locked to the panel's address; slow or stuck clients can no longer tie up the local server (200 at once leave normal requests answered in under 1 s); outside contributions need a signed CLA; the PC audio module now passes its tests on Linux and macOS. [Threat model](docs/THREAT_MODEL.md) · [Changelog](CHANGELOG.md)
- `2026-12-06 16:16` **SSK DK204 received on the test bench.** The SSK DK204 dual-bay M.2 NVMe / SATA cloner docking station from [SSK Technology](https://www.ssk.cn/) arrived on the test bench (shipped from France) for local AI models, datasets and test images; real-hardware benchmarks pending. [Partner page](docs/partners/SSK.md)
- `2026-12-06 15:25` **Elecrow CrowPanel goes wireless (`Verified by OpenBridge`).** The CrowPanel Advance 4.3 firmware now supports both USB serial and direct Wi-Fi TCP over the encrypted `v5 sealed` channel (`panel.set_wifi` saves Wi-Fi credentials in NVS without echoing passwords, `p50 4.46 ms` over Wi-Fi, `1.41 s` reconnect). Real-hardware Wi-Fi + USB runs on `2026-12-05` and `2026-12-06` earned `elecrow-crowpanel43-01` its Verified badge. [Evidence](docs/evidence/crowpanel-43-wifi-06dec.md) · [Setup guide](docs/tutorials/06-crowpanel-control-panel.md)
- `2026-12-06 13:30` **Elecrow CrowPanel 4.3" Hub & Bluetooth PC audio relay:** auto-started `CrowPanelBridge` with Web UI prompts, local voice STT routing, sanitized 4-tab LVGL template, and hardened `/api/v2/crowpanel/*`; plus WASAPI PC loopback audio streaming to Companion `0.37.0` (`AudioActivity`, `BtAudioManager`, Keystore vault) with validated `/api/v2/audio/*` OpenAPI contracts. [Elecrow notes](docs/partners/ELECROW.md)
- `2026-12-06 12:30` **Elecrow CrowPanel link is now encrypted.** The panel firmware speaks the v5 sealed channel with OpenBridge, also when OpenBridge requires it; replies come back about 5 times faster than with the old link (19.5 ms instead of 93 ms) and reconnection still takes under 4 s. Tested on the real board. [Evidence](docs/evidence/crowpanel-43-features-05dec.md)
- `2026-12-05 23:55` **Elecrow CrowPanel: approve on the screen, devices list, microphone.** OpenBridge can now ask for an Approve / Reject on the panel (only a real tap approves), show a list of devices with their state, and record the panel's microphone. Reconnection takes under 4 s instead of a minute, and buttons no longer shake when pressed. Tested on the real board; the speaker was not heard (none connected). [Evidence](docs/evidence/crowpanel-43-features-05dec.md) · [Setup guide](docs/tutorials/06-crowpanel-control-panel.md)
- `2026-12-05 21:45` **Elecrow ESP32-H2 module: blocked by a board fault.** The module now runs Espressif's Thread radio firmware (its factory firmware is backed up), but on the test CrowPanel the switch that connects the module turns the whole board off, so nothing is verified yet; to be reported to Elecrow. [Notes](docs/partners/elecrow/ESP32-H2_MATTER_THREAD.md)
- `2026-12-05 20:15` **Benchmark reports per device.** Each device now has a public report with its latency, success rate and whether every forbidden action was refused, run against its emulator in CI on every change, next to the runs recorded on real hardware (CrowPanel, Windows agents, phone). Emulator numbers are labelled as such. [Reports](docs/benchmark/devices/README.md)

- `2026-12-05 19:30` **Security, transaction and governance hardening:** `pc_job` now enforces per-PC full-control consent, `WindowsBridge` v4 drops unauthenticated slowloris sockets before handshake, `TransactionEngine` binds snapshot hashes to each adapter field, `DeviceAgent` prevents concurrent double-execute and safe-handles pre-journal failures, `StateStore` adds crash-drill failpoints, `Companion` wraps pairing keys in Android Keystore and locks `aead1` immediately after CPace pairing, `bench.py` tightens sub-second ceilings, and [docs/CLA.md](docs/CLA.md) backs dual licensing. [Changelog](CHANGELOG.md)
- `2026-12-05 18:25` **Elecrow CrowPanel: OpenBridge on the touch screen.** The CrowPanel Advance 4.3 now runs an OpenBridge firmware with up to 8 tiles; OpenBridge sends the tiles over USB and each tap can drive any device it controls. Tested on the real board: tiles drawn, taps on the screen reach OpenBridge, tile loops ran without error. [Evidence](docs/evidence/crowpanel-43-05dec.md) · [Partner page](docs/partners/ELECROW.md)
- `2026-12-05 18:20` **PC agents: encrypted link (v5).** OpenBridge and the BridgeWindows agents for Windows (including the XP build) and Linux now agree on an encrypted channel (X25519, XChaCha20-Poly1305) when both support it; a capture of the link shows no readable content and a modified byte cuts it. Older agents keep the authenticated-but-unencrypted link until updated. [Limitations](docs/KNOWN_LIMITATIONS.md)
- `2026-12-04 18:55` **New hardware partner: Kalea Informatique.** [Kalea Informatique](https://www.kalea-informatique.com/), a French brand of computer components, connectivity and interfaces since 2006, is sending a 7-port USB hub with an on/off button per port: the test bench can power and restart its USB devices (ESP32 boards, Zigbee dongle, phones) one by one. [Partner page](docs/partners/KALEA.md)
- `2026-12-04 13:55` **100 simulated devices drive every button green.** A stateful fleet (79 Home Assistant, 20 MQTT, 1 Tuya) runs through the real adapters; new `home_set`/`home_command`/`home_undo` skills give every device on-demand Companion buttons, each pressed and exactly undone in tests, plus spoken orders and a readiness report. [Evidence](docs/evidence/interop-100-04dec.md)
- `2026-12-03 22:35` **Phone voice model v4: 184/184, half the size.** The on-device command model (Qwen3.5-0.8B) now answers every frozen test prompt; the Q4_K_M build (510 MB, no loss vs q8_0) is the tablet `intent.gguf`. [Edge protocol](docs/EDGE_VOICE_PLAN.md)
- `2026-12-03 17:50` **The README now says what problem OpenBridge solves.** One sentence on the problem and six lines on what it does, right at the top, and links to the repo now show a proper preview image instead of GitHub's default card. [Preview image](docs/assets/readme/social-preview.png)
- `2026-12-03 15:27` **OpenBridge 0.6.0: install in one command.** Windows, Linux, macOS or Docker, tested on fresh machines in CI. The downloads are the demo edition (public AI models only, never OpenBridge's own trained model); the full edition runs from source. Also new: a [threat model](docs/THREAT_MODEL.md), [permissions](docs/PERMISSIONS.md), [contributing guide](CONTRIBUTING.md), [architecture](docs/ARCHITECTURE.md) and cleaner docs. [Changelog](CHANGELOG.md)
- `2026-12-03 11:15` **New hardware partner: LattePanda by DFRobot.** The LattePanda team is sponsoring a [LattePanda 3 Delta](https://www.lattepanda.com/lattepanda-3-delta) (Intel N5105, Wi-Fi 6, Bluetooth 5.2, Arduino co-processor) for the test bench: the ENGO glasses over its own Bluetooth instead of the phone relay, and a small site gateway for the industrial screens. Hardware on its way. [Partner page](docs/partners/LATTEPANDA.md)
- `2026-12-03 01:30` **Real footage instead of the emulator for the industrial screens.** The guide and the ENGO dossier now show frames filmed on a real ENGO 3 Photochromic; the demo videos show the real glasses beside the scenario. Fix found on the real pair: the DANGER label no longer runs under the flashing side bar. [Guide](docs/INDUSTRIAL_HUD.md)
- `2026-12-03 00:58` **Industrial screens filmed on a real ENGO 3.** The four demos (machine alarm, forklift with NO SIGNAL, lockout procedure, site messages) ran on an ENGO 3 Photochromic through the phone link and were filmed through the lens; the double taps came from the PC, the wearer was holding the camera. [Evidence](docs/evidence/engo3-industrial-03dec.md) · [videos](https://github.com/toskaman/openbridge-industrial-hud/tree/main/docs/media/real)
- `2026-12-02 23:40` **Industrial screens on ENGO glasses.** Machine alarms acknowledged with a double tap, forklifts approaching (with NO SIGNAL when a tag goes silent), and lockout procedures followed step by step with a timed report. Site systems send short JSON messages over MQTT, an HTTP webhook or Modbus TCP; every answer goes back to them. Shown in the HUD Studio emulator, not yet filmed on the real pair. `openbridge glasses run --site`. [Guide](docs/INDUSTRIAL_HUD.md) · [demo kit and videos](https://github.com/toskaman/openbridge-industrial-hud)
- `2026-12-02 19:40` **New “Try it” page.** The [in-browser simulation](https://toskaman.github.io/openbridge/try.html) now explains what OpenBridge does, plays a guided tour, lights up each step (ask, plan, approve, act, verify) as it happens, and adds animated devices, safety scenarios you can run in one click, a simulation-vs-real comparison and an FAQ. Still no network, no trackers.
- `2026-12-02 17:15` **Install page for new devices.** Open one address on a new laptop, PC, Raspberry Pi or Android device: OpenBridge recognises it from its browser (Windows 64-bit, ARM64, XP/7, Linux, Android) and offers the matching agent or Companion. Nothing to type: approve the computer on your OpenBridge PC (same code on both screens) and the agent connects by itself. Discovered devices without a client offer it first, and a device that opens the page appears in Connect a device. `openbridge install-page`. [Guide](docs/INSTALL_PAGE.md)
- `2026-12-02 15:15` **New hardware partner: Sawatell.** Sawatell (Poitiers, France), a home automation, connected security and IoT specialist, is sending a Shelly H&T Gen3 (Wi-Fi temperature and humidity), a SONOFF SNZB-02LD (Zigbee waterproof temperature probe) and a SONOFF SNZB-06P (Zigbee presence sensor) for the test bench. [Partner page](docs/partners/SAWATELL.md)
- `2026-12-02 13:50` **New version of the film:** the 3-minute OpenBridge film on YouTube is now [the latest version](https://youtu.be/EU9ymzJjFwE).
- `2026-12-02 12:35` **SSK Technology logo:** the official SSK logo (transparent) now shows in the partner strip, the partner banner and on the website. [Partner page](docs/partners/SSK.md)
- `2026-12-02 12:10` **New hardware partner: SSK Technology.** SSK, a storage specialist for over 24 years, is sending an NVMe/SATA docking station for the test bench: the drives for local AI models, datasets and test images. [Partner page](docs/partners/SSK.md)
- `2026-12-02 01:20` **Premium home widgets redesign.** Both the Dashboard and Glasses home widgets now feature dark glass cards, header status pills, colored state dots on device rows, and refined action buttons. Companion 0.36.0.
- `2026-12-02 00:35` **Glasses auto-brightness toggle and clean connect:** disable the ambient light sensor in dark rooms for full manual slider control; connecting now clears the stale on-lens banner and applies your saved brightness right away. Companion 0.35.0.
- `2026-12-02 00:05` **Fixed relay Bluetooth scans over Wi-Fi:** PC-to-relay scans no longer fail with a misleading replay error; each scan now gets a timeout covering its full duration on every URL, while short operations keep fail-fast behavior.
- `2026-12-01 22:15` **Relay keep-awake toggle in Settings:** choose whether to hold CPU and Wi-Fi locks so the relay stays reachable with the screen off, or turn it off to save battery; applies immediately while serving. Companion 0.34.0.
- `2026-12-01 21:58` **Companion shows its reachable endpoints:** the Devices page now displays a Link row (Wi-Fi address, USB-ADB, or LAN) and mDNS state; the relay also reports its transport endpoints to the PC for failover. Companion 0.33.0.
- `2026-12-01 21:55` **Full background operation in the Companion:** relay, glasses remote, sensors, and wake word now survive screen-off, Doze, and reboot (owner toggles restore automatically); holds wake and Wi-Fi locks while serving and prompts for battery-optimization exemption. Companion 0.32.0.
- `2026-11-30 12:57` **Plainer README:** what OpenBridge does, in a few sentences from the desk where it is tested, when Home Assistant is enough, and what runs on real hardware. Less jargon, no slogan.
- `2026-11-30 12:35` **New hardware partner: ChinaPC.** A W6 mini PC with a Sonoff ZBDongle-E is on its way, to test Home Assistant with ZHA, then Zigbee2MQTT, a power cut, and OpenBridge on top; `python -m dev.w6_eval` measures each phase, with Day 14 and Day 30 reports. Nothing measured yet. [ChinaPC](docs/partners/CHINAPC.md)
- `2026-11-30 01:20` **A clearer front page:** one plain sentence on what OpenBridge does, who builds it and on which devices, and "Try it in 2 minutes" right after the film. Partner credits unchanged.
- `2026-11-30 00:54` **OpenBridge is now open source (GNU AGPL-3.0):** use, modify and share it freely, companies included; a commercial licence stays available for closed products, and the 90-day evaluation licence is no longer needed. [Licensing](docs/LICENSING.md)
- `2026-11-29 01:35` **Pair the Companion with a QR code:** the PC shows a QR code, the phone scans it and is paired, nothing to type (TVs and watches type the code printed under it); same CPace security, valid 2 minutes and once. Companion 0.17.0.
- `2026-11-29 01:16` **Nightly hardware bench:** `python -m dev.nightly_bench` presses a real Companion control on the bench phone every night (Windows scheduled task) and keeps the result in `artifacts/bench/`; store texts for the Companion are ready in `fastlane/metadata`.
- `2026-11-29 01:06` **The PC interface speaks French:** press **FR** at the top (or use a browser set to French) and Home, Devices, Custom controls, the assistant and the Companion pages switch to French; a test keeps new text from shipping untranslated. [Docs](docs/README.md)
- `2026-11-28 19:57` **Device profiles you can write, news inside the app, signed Companion releases:** what "Generate from my devices" proposes now comes from small JSON files (add one for your own device model, no code), the PC's Home page shows these updates, the Companion says what is new after an update, and a release workflow publishes the signed APK. [Device profiles](docs/DEVICE_PROFILES.md)
- `2026-11-28 19:48` **Name your devices, then just say it:** rename any device ("PC1", "Port USB lampe", "Télé du salon"), add other names, and type or say "démarre le PC1" or "allume le port USB lampe" on the PC or a Companion; numbers in words, spelled letters and small speech-to-text slips are understood, Wake-on-LAN starts named PCs, and orders run from the phone only for devices you allow. [Guide](docs/DEVICE_NAMES.md)
- `2026-11-28 18:34` **Ready out of the box, and tested every night if you want:** after discovery OpenBridge measures what each Android device can do by itself (so a phone gets its volume slider), Home suggests the next step (make your screen, update the Companion), four short tutorials with real screenshots, and a hardware bench that presses buttons on a real phone and checks the result. [Tutorials](docs/tutorials/README.md)
- `2026-11-28 18:17` **Update the Companion from the PC:** Companion 0.16.0 reports its version, the PC says when a screen is behind, and **Update now** on the Controls page installs the new app over USB or Wi-Fi debugging, keeping the pairing and your screens. [Companion guide](docs/ANDROID_COMPANION.md#0160-28-november-2026)
- `2026-11-28 18:15` **Clear messages, fewer dead presses:** the Companion now says what went wrong in plain words and in its own language (French or English), a device idle for a minute is re-checked instead of refused, a volume slider measures the volume range by itself, a paired phone is no longer listed twice, and `openbridge serve` loads your pairings like `python -m src.server`. [Troubleshooting](docs/TROUBLESHOOTING.md#what-the-companion-screen-says-after-a-press)
- `2026-11-28 17:18` **Custom screens tested on a real phone:** on a Blackview BV9300 Pro, the new layout, buttons, confirm step and on-device editing (move, add on the current tab, remove) all worked end to end; the run also fixed an updated Companion being treated as old until re-paired. [Evidence](docs/evidence/companion-layout-v3-28nov.md)
- `2026-11-28 16:17` **Custom screens on phones, TVs and watches:** the Companion now shows your custom layout (tabs, sections, columns, icons, colors, switches, sliders, theme) and has its own **Edit** mode: move, restyle, remove or add controls right on the screen, saved on the PC. [Guide](docs/CUSTOM_CONTROLS.md#on-the-companion)
- `2026-11-28 15:59` **Your own Companion screens:** custom controls now have pages (tabs), sections per device, icons, colors, switches, sliders and a theme, a "Generate from my devices" button, and every screen is one readable JSON file you can edit (live reload, JSON Schema). [Guide](docs/CUSTOM_CONTROLS.md)
- `2026-11-27 15:55` **Manual brightness finally wins:** on the real ENGO 3 ([ENGO](https://www.engoeyewear.com) / [ActiveLook by Microoled](https://www.activelook.net)), the auto light sensor visibly overrode any manual level, so setting a brightness now switches auto off first (re-enable it with the ALS button).
- `2026-11-27 15:30` **Oracle answers reach the glasses again:** pushing an answer card to the ENGO 3 ([ENGO](https://www.engoeyewear.com) / [ActiveLook by Microoled](https://www.activelook.net)) crashed calling a send helper that never existed; it now uses the normal send path, proven live on real hardware with a card shown and confirmed in the glasses.
- `2026-11-27 14:15` **Reliability fixes and cleanup:** a refused MQTT subscription now raises instead of hanging, discovery ignores stale devices, the microphone loop no longer stalls audio and reports errors, and the first-responder EXPECTANT screen ([ENGO](https://www.engoeyewear.com) / [ActiveLook by Microoled](https://www.activelook.net)) renders instead of crashing; plus case-insensitive local names and a full unused-import cleanup.
- `2026-11-27 13:45` **AI model pinned to every device class:** a 73-test matrix now locks the official command model, voice intents, discovery grounding and the Oracle to each device class, and fixes the model being told phone/PC/glasses skills work on any device ([ENGO](https://www.engoeyewear.com) / [ActiveLook by Microoled](https://www.activelook.net) controls included); spoken English math like "12 divided by 4" now answers instantly. [Matrix](tests/unit/test_ai_device_matrix.py)
- `2026-11-27 12:30` **Full ENGO 3 controls on Wear OS watches ([ENGO](https://www.engoeyewear.com) × [ActiveLook by Microoled](https://www.activelook.net)):** summon all ENGO 3 controls (navigation, 9 HUD screens, display power, brightness, ALS, tap/gesture toggle, 180° rotation, optical alignment shift, privacy and inbox) onto a Wear OS watch by text, voice or options, with watch menus hidden whenever no watch is detected. [Glasses](docs/GLASSES.md) · [Partner page](docs/partners/ENGO.md)
- `2026-11-27 01:00` **OpenBridge Companion 0.15: glasses page, phone sensors, standalone mode and AI on the phone:** a live copy of what the glasses show, the volume keys as a remote, quick tiles and a widget; device cards; six modules the glasses follow; profiles (home, bike, work); the phone's GPS and sport sensors for the sport screens; a visual Oracle; the phone drives the glasses alone when the PC is away; and a small model, speech-to-text and a command model trained on the PC, running on the phone with no network. [Companion](docs/ANDROID_COMPANION.md#0150-27-november-2026)
- `2026-11-26 20:30` **ENGO 3 tap latency traced to the firmware:** the ~2 s before a double tap registers, and the way extra taps are ignored, are the glasses' own tap detection, not OpenBridge (our path is under 100 ms). Documented, with a concrete firmware ask, in the [suggestions for ENGO](docs/partners/engo/ENGO_FEATURE_REQUESTS.md).
- `2026-11-26 18:50` **Every glasses screen redrawn for the real ENGO 3:** messages, TV, sport, navigation, settings and the voice screen now fit the panel with its real font sizes; the older ENGO demo screens show upright and in colour too, and the emulator no longer draws them upside down. What we'd like from ENGO next is in a [suggestions file](docs/partners/engo/ENGO_FEATURE_REQUESTS.md). [Glasses](docs/GLASSES.md)
- `2026-11-26 16:10` **The Oracle becomes an optional module per Companion:** switch it on or off from the PC (Controls > Modules, or `openbridge glasses module oracle on|off`) or by saying "active / retire l'Oracle" on the phone. [Glasses](docs/GLASSES.md)
- `2026-11-26 15:45` **ENGO 3 glasses driven through the phone:** a PC without Bluetooth uses the phone's; ask the Oracle out loud on the phone, the answer appears on the glasses, in colour. [Glasses](docs/GLASSES.md)
- `2026-11-25 23:58` **Partner visibility in logs & GitHub CI:** hardware partner names (ENGO, ActiveLook by Microoled, Heltec Automation, Elecrow, AirGradient) are logged explicitly on every CI run and enforced in `AGENTS.md`.
- `2026-11-25 16:15` **VoiceAI Oracle for ENGO 3 & multi-mic devices:** instant local math, cached web search, warm local LLM, long-polling Android/Wear OS relay (`Oracle ENGO`), and universal mic connector (`mic_oracle`) rendered on the ENGO 3 HUD.
- `2026-11-25 13:20` **AirGradient joins as hardware partner:** an AirGradient ONE (I-9PSL) indoor monitor brings air quality to OpenBridge, read over its local API. [Partner page](docs/partners/AIRGRADIENT.md)
- `2026-11-25 12:50` **Custom controls:** build your own buttons for your TV, watch or phone, save them as profiles and switch in one click. [Guide](docs/CUSTOM_CONTROLS.md)
- `2026-11-25 00:55` **What's new** on the front page: every update, with date and time.
- `2026-11-24 20:03` **Elecrow joins as hardware partner:** CrowPanel Advance 4.3" (ESP32-S3) and ESP32-H2 for Matter / Thread. Partner promises are now checked in CI.
- `2026-11-24 16:28` **New README:** shorter, proof figures up top, French in [README.fr.md](README.fr.md).
- `2026-11-24 15:07` **Heltec Automation joins as hardware partner:** a WiFi LoRa 32 V4 board takes the ESP32 agent from QEMU to real hardware.
- `2026-11-24 14:38` **Partner voice adapter measured:** 98.6 % of a brand's requests understood (45.1 % before), no loss elsewhere. [Results](docs/PARTNER_VOICE_MODEL.md)
- `2026-11-24 13:48` **Tested on the PICO OS 6 headset emulator:** pairing, signed round trip, revoked relay refused. [Guide](docs/PICO_EMULATOR.md)
- `2026-11-24 12:44` **OpenBridge's own voice model v4 is official**, now also trained on household chores. [Training](docs/AI_TRAINING.md)
- `2026-11-23 20:27` **ENGO glasses:** sport and navigation views, French / English.
- `2026-11-23 19:10` **ENGO glasses hub:** messages, TV, vacuum and voice in your field of view. [Glasses](docs/GLASSES.md)
- `2026-11-23 14:48` **Asks back when unsure:** the voice model checks with you instead of guessing.
- `2026-11-23 13:55` **Release 0.5.0 and partner offer:** free 90-day evaluation licence, integrate a device from its OpenAPI. [Plans](docs/partners/PLANS.md)

</details>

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
| Tuya robot vacuum | Start, pause, back to base, with its state checked after | the real device |
| Freebox Delta | List of devices on the network (read only) | the real device |
| Windows PCs | Remote agent; each job needs your OK | the real devices |
| ENGO 3 glasses | Menus and messages in the glasses, through the phone | the real device |
| Windows XP, Windows 7, Linux | Small agent | virtual machines |
| ESP32, Pixel 6, PICO OS 6 | Native agent and companion app | official emulators |
| Elecrow CrowPanel Advance 4.3 | Touch control panel, live hub actions (2 Day-1 runs verified; 2nd-day badge run + ESP32-H2 pending) | the real device ([evidence](docs/evidence/elecrow-crowpanel-43-04dec.md)) |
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
