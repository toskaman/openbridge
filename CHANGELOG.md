# What's new in OpenBridge

The newest changes first. Planned work is in the [roadmap](ROADMAP.md).

## Unreleased

- 🤝 **[SSK Technology](https://www.ssk.cn/): SSK DK204 received on the test bench (6 Dec 2026).** Updated partner documentation ([SSK.md](docs/partners/SSK.md)), `partners.json`, commitments, compatibility matrix, partner banner SVG, README (EN/FR), and website (`site/index.html`, `site/compatibility.html`, `site/js/i18n.js`) to reflect arrival of the dual-bay M.2 NVMe / SATA cloner docking station (shipped from France, no SSDs included); real-hardware benchmarks planned next.
- 📶 **Elecrow CrowPanel 0.2: dual USB + Wi-Fi STA TCP transport & Verified badge.** Added NVS Wi-Fi config (`panel.set_wifi` RPC, password never echoed), `WIFI_PS_NONE` STA client + USB UART0 fallback arbiter, PSRAM LVGL/lwIP memory layout (`163 KB` free DIRAM), emulator/adapter tests, and [setup tutorial](docs/tutorials/06-crowpanel-control-panel.md). Verified live on real hardware over USB (`p50 19.5 ms`) and unplugged/gatewayless Wi-Fi TCP (`p50 4.46 ms`, `reconnect 1.41 s`, `500 ms` PCM audio, refusals) -> `elecrow-crowpanel43-01` earned the `Verified by OpenBridge` badge (3 runs, 2 UTC days: [Wi-Fi evidence](docs/evidence/crowpanel-43-wifi-06dec.md)).
- 🔒 **Elecrow CrowPanel: v5 sealed link.** The panel firmware (BridgeWindows-v4 PR #11) offers the v5 sealed channel; on the real board it is used with a master that allows or requires it, `sys.ping` p50 19.5 ms (v4: 93 ms), reconnection 15/15 sealed. [Evidence addendum](docs/evidence/crowpanel-43-features-05dec.md), setup guide and KNOWN_LIMITATIONS updated.
- 🖥️ **Elecrow CrowPanel 0.2: approval dialog, devices list, audio, fast reconnection.** `CrowPanel.confirm()` / `approve()` (fail-closed Approve / Reject on the panel, decisions kept apart from tile taps), `approve_workflow_step()` (panel as workflow approver), `set_devices()` / `set_view()`, `tone()` / `mic_level()` / `record()`; `WindowsBridge.FLATTEN_PARAMS` lets the CrowPanel ride the v5 sealed channel when a panel offers it; emulator support for all of it, tests in `tests/partners/test_crowpanel_confirm.py` and `test_crowpanel_audio.py`. Firmware 0.2 in BridgeWindows-v4 #10 (gateway resync: reconnection 3.7 s instead of 61 s). Real-board run: [evidence](docs/evidence/crowpanel-43-features-05dec.md); [setup guide](docs/tutorials/06-crowpanel-control-panel.md); [technical feedback for Elecrow](docs/partners/elecrow/TECHNICAL_FEEDBACK.md); CrowPanel rows in the [hardware compatibility report](docs/HARDWARE_TEST_MATRIX.md).
- 📡 **Elecrow ESP32-H2: blocked by a board fault.** Module factory firmware (`esp_ot_cli`, USB console only) backed up and replaced by Espressif `ot_rcp`; CrowPanel firmware frees GPIO19/20 from the native USB PHY and adds `wm.passthrough` (BridgeWindows-v4 #10). The function switch was on `00` during the earlier probes, and on the test board either switch ON cuts the 3.3 V rail; details in [ESP32-H2 notes](docs/partners/elecrow/ESP32-H2_MATTER_THREAD.md).
- 📊 **Per-device benchmark reports.** `dev/device_bench.py` measures latency, success rate, refusal correctness and honesty (a device that ignores a write is never reported done) for the integration-kit adapters and the CrowPanel against their emulators, writes `docs/benchmark/devices/` (Markdown + JSON, with CI run link and commit), and merges the curated real-hardware runs from `hardware_runs.json`. CI job `bench` runs it with `--check` and uploads the `device-bench` artifact. Tests: `tests/unit/test_device_bench.py`.
- 🖥️ **Elecrow CrowPanel Advance 4.3 as an OpenBridge control panel.** `src/adapters/crowpanel.py` (`CrowPanel`, panel-only allowlist, params kept nested so a tile `id` cannot clobber the JSON-RPC id; `PanelLoop` binds tiles to callables), `src/adapters/crowpanel_emulator.py`, `tests/partners/test_crowpanel.py` (11 tests). Firmware in BridgeWindows-v4 `agents/esp32-ob/crowpanel`. Real-board runs incl. taps on the screen: [evidence](docs/evidence/crowpanel-43-05dec.md).
- 🔒 **v5 sealed channel in the Windows-bridge master.** `WindowsBridge` negotiates v5 (dual-stack, `require_sealed`), seals every frame with `src/fabric/sealed.py` (new `psk_from_token`), drops on any bad record, rotates after 24 h or 1 GiB; `tests/runtime/test_windows_bridge_sealed.py` (11 tests). Live-tested against the real C Linux agent: capture shows no plaintext, tamper drops the link, old agents get plain or are refused. BridgeWindows agents for Windows (x64, x86, XP build) and Linux implement it (BridgeWindows-v4 #9); `OPENBRIDGE_REQUIRE_SEALED=1` refuses plain agents.
- 🤝 **New hardware partner: [Kalea Informatique](https://www.kalea-informatique.com/).** A 7-port USB hub with an on/off button per port, to power and restart the test bench's USB devices one by one. [Partner page](docs/partners/KALEA.md)
- 🖥️ **Elecrow CrowPanel 4.3" Hub & Bluetooth PC audio relay (Elecrow):** auto-started `CrowPanelBridge` with Web UI composer, `stt_local` voice routing, vault-backed token lookup, strict CrowPanel primitive allowlist, English localization, and sanitized 4-tab LVGL firmware ([evidence](docs/evidence/elecrow-crowpanel-43-04dec.md)); added PC WASAPI loopback audio streaming to Companion `0.37.0` (`pc_audio.py`, `AudioActivity`, `AudioRelayService`, `BtAudioManager`), synced `docs/api/openapi.json` (`126` paths), and added Play Store `37.txt` metadata.

- 🛡️ **Security, transaction and governance hardening (ENGO, ActiveLook by Microoled, Heltec Automation, Elecrow, AirGradient, ChinaPC, SSK Technology, Sawatell, LattePanda by DFRobot):** `_pc_job` now gates behind `_pc_full_control` (`pc_full_control.json`) and `_pc_open_url` adds explicit shell-metacharacter rejection; `WindowsBridge` isolates pre-handshake TCP sockets with a bounded semaphore to eliminate LAN slowloris DoS and guards in-flight replies against duplicate overwrites; `TransactionEngine._hash` binds `adapter.field`, `DeviceAgent` serializes `execute`/`undo` transitions and handles pre-journal `prepare()` failures cleanly, and `command_drain` drops duplicate dead oracle code and caps worker concurrency (`MAX_WORKERS=16`); Companion (`KeyVault.java`, `RelayServer.java`) wraps pairing keys in Android Keystore (`AES/GCM/NoPadding`) and enforces `require_aead` immediately on CPace pairing; `StateStore` adds crash-drill failpoints verified by `dev/crash_drill.py --target state`; `scripts/verify/bench.py` tightens sub-second regression ceilings and adds `state_claim`; added [docs/CLA.md](docs/CLA.md) + updated `CONTRIBUTING.md`/`docs/LICENSING.md` for clean dual-licensing, and added `package-data` + `fast` extra to `pyproject.toml`.

- 🎛️ **Demo interop: 100 simulated devices, every button verified.** Stateful fleet (79 Home Assistant, 20 MQTT, 1 Tuya) through the real adapters; new B2 skills `home_set`/`home_command`/`home_undo` with HA+MQTT providers and 8 device profiles, so on-demand Companion UIs cover every device; each generated control is pressed (toggle/slider/button/confirm) with exact Undo, spoken FR/EN orders run owner-allowed, NLU fallback never misroutes (24/24), and `dev/interop_matrix_100.py` reports READY. Also fixes `set_volume` read-back at 0. [Evidence](docs/evidence/interop-100-04dec.md)

- 🎙️ **Voix sans PC, NLU v4 :** le modèle téléphone (Qwen3.5-0.8B) passe de 0,935 à **184/184** sur le test gelé ; GGUF Q4_K_M à 184/184 (510 Mo, aucune perte vs q8_0), choisi pour `intent.gguf` tablette. [Protocole edge](docs/EDGE_VOICE_PLAN.md).

- 🧭 README (EN/FR) opens with one sentence on the problem and six feature lines; the three intro paragraphs they replace are gone. New 1280×640 social preview image `docs/assets/readme/social-preview.png` (name, logo, one line on what it does), set as the repository link preview.

## v0.6.0: 3 December 2026

Everything below shipped since 0.5.0. Hardware partners: ENGO, ActiveLook by Microoled, Heltec Automation, Elecrow,
AirGradient, ChinaPC, SSK Technology, Sawatell, LattePanda by DFRobot.

- 📥 **Install in one command, demo edition:** `scripts/install/install.ps1` (Windows: the zip with Python included, SHA-256 checked), `scripts/install/install.sh` (Linux and macOS, Python 3.12+), a Docker image (`ghcr.io/toskaman/openbridge`, published on the host loopback only) and `pyproject.toml` (`pip install -e .` adds `openbridge` and `openbridge-server`). The downloads run the **demo edition** (`src/runtime/edition.py`): public models only (Llama 3.2 3B when installed, else no model), never OpenBridge's own trained command model; a clone is the full edition. `openbridge edition`, `openbridge version` (now 0.6.0) and the offline demo say which edition runs. `install.yml` installs it on fresh Windows, Ubuntu and macOS runners and in Docker on every pull request; `docker.yml` publishes the image for each release. `python -m src.server --host` exists for the container; requests are still only answered on `127.0.0.1:<port>`.
- 🛡️ **Threat model and permissions:** [docs/THREAT_MODEL.md](docs/THREAT_MODEL.md) (STRIDE per trust boundary, what protects it, known gaps; no external review yet) and [docs/PERMISSIONS.md](docs/PERMISSIONS.md) (what OpenBridge may do, who approves it, how to turn it off). The industrial HUD answer callback (`--webhook-callback`) is now limited to the local network, with no proxy and no redirect.
- 🤝 **Contributor docs:** [CONTRIBUTING.md](CONTRIBUTING.md), [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) (Contributor Covenant 2.1) and a one-page [architecture](docs/ARCHITECTURE.md).
- 🧹 **Docs clean-up:** a current / history split in [docs/README.md](docs/README.md); hackathon-era pages moved to `docs/archive/`; ROADMAP, support policy (0.6.x supported, 0.5.x critical fixes until 3 March 2027) and risk register brought up to date (CPace pairing is required by default).
- ✅ **Tests that depended on the machine:** the `pc_place_file` tests no longer need a LAN interface and the Meta-only network trace no longer breaks behind an HTTPS proxy; the full suite passes in sandboxes and containers too.
- 📰 README "What's new" (EN/FR) trimmed to the 5 newest entries; everything older stays under "Older updates", full history in this CHANGELOG.
- 🤝 **New hardware partner: [LattePanda by DFRobot](https://www.lattepanda.com/).** A [LattePanda 3 Delta](https://www.lattepanda.com/lattepanda-3-delta) sponsored for the test bench (ENGO link over its own Bluetooth 5.2, site gateway for the industrial HUD, Arduino inputs). Logo in the partner strip, banner, partner page, commitments and website. [Partner page](docs/partners/LATTEPANDA.md)
- 🖼️ **Industrial screens: real ENGO 3 footage replaces the emulator renders** in `docs/INDUSTRIAL_HUD.md` and ENGO dossier 27 (`docs/img/industrial_screens.jpg`, filmed 3 Dec 2026). Fix from the real pair (ENGO, ActiveLook by Microoled): the proximity state label (DANGER) is kept 12 px clear of the flashing side bar, which cut its last letter.
- 🎥 **Industrial screens on a real ENGO 3 Photochromic (ENGO, ActiveLook by Microoled)**: the four demos shown and filmed through the lens over the phone link on 3 Dec 2026 (alarm, forklift, procedure, connector; 0 dropped frames). Taps sent by the control port; temple tap on these screens still to verify. [docs/evidence/engo3-industrial-03dec.md](docs/evidence/engo3-industrial-03dec.md)
- 🏭 **Industrial screens on ENGO / ActiveLook by Microoled glasses** (`src/glasses/industrial.py`, `src/glasses/industrial_feed.py`): `openbridge.hud/1` messages (alarm, clear, proximity, procedure, info) from MQTT (`openbridge/hud/in/#`, answers on `openbridge/hud/out/…`), an HTTP webhook (`POST /hud`, `GET /hud/state`, `GET /hud/events`, token off localhost, optional callback) and a read-only Modbus TCP poller (thresholds with hysteresis); alarm screen with ack by double tap and reaction time, vehicle radar with caution / danger rings and NO SIGNAL on a silent tag, step-by-step procedure with timed report, site message card, Site entry on the home carousel. `openbridge glasses run --site --mqtt --webhook --modbus`, `openbridge glasses hud`. 21 new tests (emulator and loopback, SIMULATED). [docs/INDUSTRIAL_HUD.md](docs/INDUSTRIAL_HUD.md), ENGO dossier [27](docs/partners/engo/27_INDUSTRIAL_LIGHT_AR.md), demo kit [openbridge-industrial-hud](https://github.com/toskaman/openbridge-industrial-hud).
- ✨ **Redesigned “Try it” page** (`site/try.html`, new `site/css/try.css`): animated hero and explainer, live five-step pipeline (ask, plan, approve, act, verify), guided tour, typing indicator, animated TV / robot / watch with control beams, safety scenarios runnable from cards, simulation-vs-real table and FAQ. Fully translated (EN/FR), respects reduced motion, still no network requests.
- 🧭 **Install page for new devices** (`openbridge install-page`, Connect a device → Open the install page): a LAN page that recognises the visiting device from its browser and offers the matching agent or Companion from the hardware matrix, with SHA-256 and verified/experimental status. Zero-typing enrollment: the computer asks to connect, the owner approves it on the OpenBridge PC (4-digit code on both screens), and the page hands out `agent.provision` once, to that address, so the agent connects by itself. Private-LAN only, Host-checked, rate-limited, strict CSP, time-limited. Discovered computers and phones without a client offer it first; visitors are matched by IP or listed on their own. [docs/INSTALL_PAGE.md](docs/INSTALL_PAGE.md)
- 🤝 **New hardware partner: [Sawatell](https://sawatell.shop/).** Shelly H&T Gen3 (Wi-Fi temperature and humidity), SONOFF SNZB-02LD (Zigbee waterproof temperature probe) and SONOFF SNZB-06P (Zigbee presence sensor) for the test bench. [Partner page](docs/partners/SAWATELL.md)
- 🎬 New version of the 3-minute OpenBridge film: README links now point to https://youtu.be/EU9ymzJjFwE.
- 🤝 **New hardware partner: [SSK Technology](https://www.ssk.cn/).** An NVMe/SATA docking station for the test bench storage (models, datasets, test images). [Partner page](docs/partners/SSK.md)
- Companion 0.36.0: premium home widgets redesign (dark glass, status pills, colored state dots, refined buttons).
- Companion 0.35.0: glasses auto-brightness toggle (manual slider control in dark rooms); connect clears stale on-lens banner and applies saved brightness.
- Fixed PC-to-relay Bluetooth scans over Wi-Fi failing with a misleading replay error by giving scans a timeout covering their full duration on every URL while keeping fail-fast timeouts for short operations.
- Companion 0.34.0: Settings toggle for relay keep-awake (CPU + Wi-Fi locks) with immediate apply while serving.
- Companion 0.33.0: transport endpoint detection (Devices Link/mDNS rows, transports in relay status for PC failover); no Bluetooth PC-link transport (Wi-Fi/mDNS + ADB cover all cases).
- Companion 0.32.0: full background operation (relay, glasses remote, sensors, wake word survive screen-off, Doze and reboot via persisted toggles + BootReceiver), wake/Wi-Fi locks while serving, battery-optimization exemption prompt, notification-listener rebind.
- README (EN/FR) rewritten in plain words after reader feedback, checked against Wikipedia's "Signs of AI writing": the project explained from the devices it runs on, a "Do I need this if I use Home Assistant?" answer, jargon replaced (read-back, exact Undo, consent), no slogan, hero banner, stats table or concept animation (files kept), no bold-label lists. Partner strip and cards (ENGO, ActiveLook by Microoled, Heltec Automation, Elecrow, AirGradient, ChinaPC) unchanged; ChinaPC W6 added to the hardware table as "hardware on its way".
- New hardware partner ChinaPC (szboxking.com): W6 mini PC (Celeron N3450) with a Sonoff ZBDongle-E, Zigbee door sensor and smart plug, evaluated as a Home Assistant host ([#243](https://github.com/toskaman/openbridge/issues/243)). Partner page, Day 14 / Day 30 report templates and a reproducibility guide (`docs/partners/chinapc/`); `python -m dev.w6_eval` runs and logs the four phases (ZHA, Zigbee2MQTT + comparison, power loss and auto-boot, OpenBridge consent / read-back / exact Undo / refusal); `HomeAssistant.config()` reads `/api/config`. Partner credited in the README, quickstart, compatibility report, website, store texts and CI step names alongside ENGO, ActiveLook by Microoled, Heltec Automation, Elecrow and AirGradient. Status: planned, pending hardware delivery; no result claimed.
- README (EN/FR) reordered for newcomers: a plain one-paragraph summary, a first-person note on the test hardware, "Try it in 2 minutes" moved up, AGPL-3.0 badge, partner strip relabelled "Hardware partners" with every credit kept (ENGO, ActiveLook by Microoled, Heltec Automation, Elecrow, AirGradient). Hackathon-era documents carry a "historical record" note; dead links to removed licence files unlinked.
- Relicensed the OpenBridge core from PolyForm Strict 1.0.0 to the GNU AGPL-3.0 (`AGPL-3.0-only`), with a commercial licence as the alternative ([licensing](docs/LICENSING.md)); the integration kit stays Apache 2.0. Removed `CONTRIBUTIONS.md`, the hackathon evaluation permission and the 90-day evaluation licence; plans, partner pages (ENGO, ActiveLook by Microoled, Heltec Automation, Elecrow, AirGradient), site footers, SBOM and kit headers updated. Earlier versions keep the licence they were published under.
- QR-code pairing for the Companion: PC-chosen code shown as a QR code (`src/runtime/qr.py`, `src/fabric/pairing_qr.py`), `pair_poll`, `openbridge://pair` link on Companion 0.17.0, typed fallback kept (#230).
- Nightly hardware bench (`dev/nightly_bench.py`) that picks the attached device with a paired Companion, and store listing texts in `fastlane/metadata/android` (EN/FR); F-Droid is not possible under PolyForm Strict (#236, #231).
- 🇫🇷 **French PC interface (closes #237; ENGO, ActiveLook by Microoled, Heltec Automation, Elecrow, AirGradient):** new [`src/ui/i18n.js`](src/ui/i18n.js) translates the page from [`src/ui/i18n/fr.json`](src/ui/i18n/fr.json) (about 1,000 sentences and 48 patterns for sentences with numbers or names): every text node and the placeholder / aria-label / title attributes, including text the app adds later (MutationObserver), with no change to the views' code. **FR / EN** switch in the top bar (per browser, defaulting to the browser language); the page stays hidden at most 1.5 s while translating. [`tests/unit/test_ui_french.py`](tests/unit/test_ui_french.py) fails when a visible sentence of the page, Home, Devices or Custom controls has no French entry. Checked in Chromium (fr-FR): Home, Devices, Custom controls and the demo editor have no English sentence left; no horizontal overflow at 390 px; `ui_v2_smoke` and `fabric_smoke` pass (English).
- 🧩 **Device profiles as JSON, What's new in the app, Companion release workflow (ENGO, ActiveLook by Microoled, Heltec Automation, Elecrow, AirGradient):** the per-category recipes of Generate moved to `*.obdev.json` files ([`src/runtime/device_profiles.py`](src/runtime/device_profiles.py), built-ins in `src/runtime/device_profiles/`, your own in the `device-profiles` folder or `OPENBRIDGE_DEVICE_PROFILES_DIR`), matched by category, then manufacturer or model pattern (most specific wins, yours over built-in), checked like custom UI controls, with a published [JSON Schema](docs/schemas/openbridge-device.schema.json) and `GET /api/v2/device_profiles` listing files with errors (closes #233). Home shows the 3 latest README "What's new" entries in the browser's language (`GET /api/v2/whats_new`, [`src/runtime/whats_new.py`](src/runtime/whats_new.py)); the Companion shows "New in 0.16.0" once after an update (closes #235). [`.github/workflows/companion-release.yml`](.github/workflows/companion-release.yml) builds, signs with the owner's key (`COMPANION_KEYSTORE_B64` / `COMPANION_KEYSTORE_PASS` secrets, `OPENBRIDGE_KEYSTORE` for `dev.build_companion`) and attaches the APK, its version file and SHA-256 to the `companion-v<version>` release (part of #231; F-Droid next). Generate now waits (12 s at most) for a probe started by the last discovery, so measured sliders are not missed (found by the bench on the real phone). Tests: [`tests/runtime/test_device_profiles.py`](tests/runtime/test_device_profiles.py), [`tests/unit/test_whats_new_in_app.py`](tests/unit/test_whats_new_in_app.py) (SIMULATED_VERIFIED). Docs: [DEVICE_PROFILES.md](docs/DEVICE_PROFILES.md), ANDROID_COMPANION "Releases".
- 🏷️ **Device names and aliases in every order (ENGO, ActiveLook by Microoled, Heltec Automation, Elecrow, AirGradient):** new [`src/runtime/device_names.py`](src/runtime/device_names.py) and **Rename…** on the device page (name, up to 8 other names, "run on/off orders from my Companion", Wake-on-LAN MAC for computers; `GET/POST /api/v2/device_names`, stored under `device_names`). Names replace the discovered label everywhere (the original is kept and still understood) and are resolved by every parser (`command.resolve_targets_ex`). A short "<verb> <name>" order is parsed by rules before any model: FR/EN verbs, case, accents, articles and politeness ignored, "PC 1" = "PC1", number words ("PC un"), spelled letters from speech-to-text ("pé cé un", "u esse bé"), one-letter slips on names of 5+ characters, never another number; equal matches ask "Lequel : …?". Typed or spoken on a paired Companion, the order runs through approve/execute only for devices the owner allowed (never high risk, never a PC shutdown); otherwise it is reported. New skills `tv_wake`/`tv_sleep` in the command catalog and `pc.wake` with the `wake_on_lan` primitive (magic packet, honest EXECUTED_UNVERIFIED). adb forwards left by an earlier server run are reused instead of piling up. Real phone run (Blackview BV9300 Pro): "demarre le PC2" understood, "demarre le pc un" run and refused for the missing MAC, two names asked back ([evidence](docs/evidence/device-names-28nov.md), matrix row `device-names-phone`). Docs: [DEVICE_NAMES.md](docs/DEVICE_NAMES.md), tutorial 5. Tests: [`tests/runtime/test_device_names.py`](tests/runtime/test_device_names.py), parity rows in `test_nl_intent_routing`, `test_companion_forward` (SIMULATED_VERIFIED); OpenAPI regenerated.
- 🔎 **Feature discovery, first steps and a hardware bench (ENGO, ActiveLook by Microoled, Heltec Automation, Elecrow, AirGradient):** after each discovery, [`src/runtime/auto_probe.py`](src/runtime/auto_probe.py) runs the read-only capability probe once on every Android phone, TV or watch attached over adb (background, through the router, `OPENBRIDGE_AUTO_PROBE=0` to turn off), so measured features such as an exact volume slider are ready without a manual step; Generate gives phones a Volume slider and sizes every volume slider to the measured range. Already-paired Companions are re-read on each discovery (version, language, capabilities) without a restart. Home suggests "Make your own Companion screen" and "Update the Companion" when they apply; the pairing button now says **Pair the Companion** (it said "Use as Bluetooth relay"). Four task tutorials ([`docs/tutorials`](docs/tutorials/README.md)) with screenshots from the real phone run. [`dev/companion_bench.py`](dev/companion_bench.py) ([guide](docs/HARDWARE_BENCH.md)) installs, generates, long-presses controls found on the phone's screen and checks both the phone's result line and the PC's record; first run on a Blackview BV9300 Pro: update 0.15 -> 0.16 from the PC, 2/2 presses EXECUTED, lines in French ([evidence](docs/evidence/companion-bench-28nov.md), matrix row `companion-bench-phone`). The Companion's orb and flow overlay honour Android's "Remove animations" setting (accessibility; also lets the bench read the screen). ROADMAP gains an "Everyday use" track. Tests: [`tests/runtime/test_auto_probe.py`](tests/runtime/test_auto_probe.py), [`tests/unit/test_companion_bench.py`](tests/unit/test_companion_bench.py), `test_relay_store` (SIMULATED_VERIFIED).
- ⬆️ **Companion updates from the PC (0.16.0; ENGO, ActiveLook by Microoled, Heltec Automation, Elecrow, AirGradient):** the Companion's signed status now carries `app_version` and `version_code` (manifest 0.16.0 / 16); `python -m dev.build_companion` writes `openbridge-companion.json` (version, size, sha256) next to the APK; new [`src/runtime/companion_update.py`](src/runtime/companion_update.py) (`GET /api/v2/companion/updates`, `POST /api/v2/companion/update {relay_id, consent: true}`) compares them and reuses the existing `adb install -r` path with its retries and guidance. The Controls page shows "Companion 0.16.0 is ready" with **Update now** when the screen is attached over adb. The PC also keeps each screen's form factor from its status, so a watch gets watch layouts in the on-device editor. [docs/ANDROID_COMPANION.md](docs/ANDROID_COMPANION.md) gains an install / update / pair table. Tests: [`tests/runtime/test_companion_update.py`](tests/runtime/test_companion_update.py) (SIMULATED_VERIFIED); OpenAPI regenerated.
- 🧭 **Clear messages and fewer dead presses (ENGO, ActiveLook by Microoled, Heltec Automation, Elecrow, AirGradient):** result lines on a Companion are plain sentences in the screen's language, reported by its signed status (new [`src/runtime/plain_text.py`](src/runtime/plain_text.py), FR/EN; route codes such as `lease_stale` never reach the screen; on-device edit replies too). A press on a device idle past its 60 s lease re-proves it with one `adb devices` (`server.refresh_presence`) and runs; a slider on a never-measured volume runs the read-only capability probe once, then sets the value (`RemoteControls._ready_routes`). After discovery, a paired Companion's mDNS announcement is folded into its adb entry (`Registry.merge`, `discovery.merge_paired`; the adb key is kept). `openbridge serve` now starts the same owner server as `python -m src.server` (`server.owner_server`: pairings, PC consent, remembered adb devices) and the start line no longer claims "SIMULATED; read-only" on a server that drives real devices. Offline or unauthorized adb devices are named for what they are instead of "Android · slot N". Tests: [`tests/runtime/test_owner_server.py`](tests/runtime/test_owner_server.py), [`tests/fabric/test_registry_merge.py`](tests/fabric/test_registry_merge.py), new cases in `test_remote_controls.py` and `test_control_layout_v3.py` (SIMULATED_VERIFIED). Docs: TROUBLESHOOTING (message table), HEADLESS_DEPLOYMENT, DEVICE_IDENTITY_AND_DEDUPLICATION.
- 📱 **Layout v3 run on a real phone (Blackview BV9300 Pro, Android 13), with the fixes it found:** rendering, hold-to-send, confirm and on-device edits verified end to end ([evidence](docs/evidence/companion-layout-v3-28nov.md), matrix row `companion-layout-v3-phone`). Fixes: the PC now refreshes a Companion's capabilities from every signed `get_status` (an updated app no longer needs re-pairing to get layout v3; [`src/server.py`](src/server.py), test in [`tests/fabric/test_relay_store.py`](tests/fabric/test_relay_store.py)); "Add" picks from the palette last sent to the screen, so a 60 s USB lease no longer removes an offered control, and the control goes on the tab the screen shows; a button no longer stays on "Sending…" after the answer; French strings for the editor. Android TV and Wear OS (and ENGO 3 by [ENGO](https://www.engoeyewear.com) / [ActiveLook by Microoled](https://www.activelook.net) actions on them) not yet run on hardware.
- 📱 **Companion renders custom UI and edits it on the screen (layout v3):** the Android Companion (phone, Android TV, Wear OS) draws pages as tabs, sections, a 1-3 column grid (one on round watches), 30 vector icons ([`ControlIcon.java`](companion/android/src/fr/openbridge/companion/ControlIcon.java)), colors, full-width controls, switches, sliders and the PC theme ([`CustomControls.java`](companion/android/src/fr/openbridge/companion/CustomControls.java)); a press on a switch or slider carries its value and the position is shown only once the PC reports the action ran. Every action stays a long press (sliders: drag or D-pad, then hold **Set**). **On-device editor:** move, restyle, remove, add from a palette the PC sends (`set_palette`, labels and ids only, no action), regenerate or change the columns; each edit is the typed command `__layout_edit__:{json}` checked and saved in the active profile on the PC, then sent back ([`src/runtime/custom_ui.py`](src/runtime/custom_ui.py), `POST /api/v2/control_profiles/device_edit` to turn it off per screen, a switch on the Controls page). ENGO 3 ([ENGO](https://www.engoeyewear.com) / [ActiveLook by Microoled](https://www.activelook.net)) actions placed on a phone or watch screen use the same rendering. Tests: [`tests/runtime/test_custom_ui.py`](tests/runtime/test_custom_ui.py) (SIMULATED_VERIFIED, FakeCompanion); the APK builds with `python -m dev.build_companion`; phone run in the next entry.
- ✅ **"What's new" can no longer be forgotten:** a new `whats-new` CI job ([`dev/check_whats_new.py`](dev/check_whats_new.py), run on every pull request) fails when a change adds no dated entry to README.md and README.fr.md or no CHANGELOG line; AGENTS.md rule 7 records it. Covered in [`tests/unit/test_whats_new.py`](tests/unit/test_whats_new.py).
- 🎛️ **Custom UI for every Companion screen (layout v3):** profiles gain pages (tabs), sections, icons, colors, sizes, a theme (accent, background, radius, density) and a column count, plus two new control types: switches (an "on" and an "off" action on the same device) and sliders (one integer option moved within the owner's range, snapped to its step). Up to 32 controls per screen for Companions that report `controls_v3`; older Companions keep plain buttons and are asked to update before switches, sliders or more than 12 buttons ([`src/fabric/relay.py`](src/fabric/relay.py), [`src/runtime/remote_controls.py`](src/runtime/remote_controls.py), [`src/runtime/control_profiles.py`](src/runtime/control_profiles.py)). The device still never receives a skill, target or parameter: a press carries only the control id and, for a switch or slider, a position the PC checks against the grant. **Generate from my devices** proposes a full screen from the devices with a ready route (`POST /api/v2/control_profiles/generate`). **Custom UI files** ([`src/runtime/custom_ui.py`](src/runtime/custom_ui.py)): one readable `*.obui.json` file per screen (pages > sections > controls), a folder on the PC, import/export, server-side validation, opt-in live reload with owner consent, and a published [JSON Schema](docs/schemas/openbridge-ui.schema.json) with an [example](docs/examples/custom-ui/living-room.obui.json). ENGO 3 ([ENGO](https://www.engoeyewear.com) / [ActiveLook by Microoled](https://www.activelook.net)) actions can be placed like any other. The Controls page gains the type/look step, a theme panel, a themed live preview with tabs, "Edit as JSON" and a Files dialog. Tests: [`tests/runtime/test_control_layout_v3.py`](tests/runtime/test_control_layout_v3.py), [`tests/runtime/test_custom_ui.py`](tests/runtime/test_custom_ui.py) (SIMULATED_VERIFIED, FakeCompanion).
- 💡 **Manual brightness wins over auto (ENGO, ActiveLook by Microoled):** measured on the real ENGO 3, the ALS auto light sensor visibly overrode any manual level, so `Hub.apply_control` luma ops and the no-hub fallback now switch ALS off first (`als_on` re-enables auto). Covered in [`tests/unit/test_engo_watch_controls.py`](tests/unit/test_engo_watch_controls.py).
- 🕶️ **Oracle answers reach the glasses again (ENGO, ActiveLook by Microoled):** [`src/adapters/activelook.py`](src/adapters/activelook.py) `push_oracle_answer()` called `self._send`, a helper that never existed, so every Oracle card to the glasses raised `AttributeError`; it now uses the normal `send()` path like the 46 other push methods. Proven live on a real ENGO 3 over the phone's Bluetooth (link READY, card batch accepted, wearer confirmed "= 12" on the display, brightness set to 13). [`tests/unit/test_voice_oracle.py`](tests/unit/test_voice_oracle.py) no longer stubs the transport, so the test covers the real send path.
- 🔧 **Reliability fixes and lint cleanup (ENGO, ActiveLook by Microoled):** [`src/adapters/mqtt.py`](src/adapters/mqtt.py) matches the real SUBACK packet type and raises when the broker refuses a subscription, and `discover()` ignores stale cache entries (covered by `Freshness` in [`tests/fabric/test_mqtt.py`](tests/fabric/test_mqtt.py)); [`src/ai/mic_oracle.py`](src/ai/mic_oracle.py) moves transcription off the audio callback onto a worker thread with an `on_error` channel (covered by [`tests/unit/test_mic_oracle.py`](tests/unit/test_mic_oracle.py)); [`src/adapters/activelook.py`](src/adapters/activelook.py) gains the missing `COLOR_WHITE` so the first-responder EXPECTANT screen renders instead of raising `NameError` (regression test in `test_engo_killer_features.py`); [`src/fabric/netguard.py`](src/fabric/netguard.py) matches `extra_names`/`extra_suffixes` case-insensitively; plus unused-import, unused-variable and f-string cleanup across `src/` and `tests/`.
- 🧪 **AI model pinned to every device class (ENGO, ActiveLook by Microoled):** new [`tests/unit/test_ai_device_matrix.py`](tests/unit/test_ai_device_matrix.py) (73 tests, no model / network / hardware) locks the official command model identity, tier routing, the LAN scheduler, FR+EN voice intents, discovery grounding, composer skill audiences, the voice Oracle, the universal microphone connector, the ENGO AI bridge, visual read-back, local STT bounds, partner voice profiles, custom providers and adapter presence to each device class. Fix: [`src/runtime/composer.py`](src/runtime/composer.py) `SKILL_AUDIENCE` now declares every skill (`view_image` → android, `pc_open_url`/`pc_place_file`/`pc_wallpaper` → computer, `engo_control` → fabric, `tv_sleep`/`tv_wake` → tv) instead of silently telling the model that unlisted skills run on any linked device. Gain: [`src/ai/oracle.py`](src/ai/oracle.py) answers spoken English math with "divided" and "minus" instantly (< 1 ms, no LLM round-trip).
- ⌚ **Full ENGO 3 / ActiveLook by Microoled controls on Wear OS watches (strict watch detection & on-the-fly text/voice activation):** added [`src/glasses/watch_controls.py`](src/glasses/watch_controls.py) with 4 bilingual (FR/EN) watch pages (`main`, `screens`, `display`, `align`, each `<= 12` controls including live ENGO status header) routed through OpenBridge's signed `RemoteControls` + `Router` + `Executor` rails (`engo_control` skill). Extended [`src/adapters/activelook.py`](src/adapters/activelook.py) (`cmd_power`, `cmd_shift`, `cmd_als_enable`), [`src/glasses/hub.py`](src/glasses/hub.py) (`open_screen`, `apply_control`, `control_summary`, `screen_on` redraw guard), [`src/glasses/cli.py`](src/glasses/cli.py) (`watch-controls`), [`src/runtime/api_v2.py`](src/runtime/api_v2.py) (`GET`/`POST /api/v2/engo_watch_controls`), and bilingual FR/EN NL parsing in `companion_commands.py`, `command_drain.py` and `command.py`. Watch UI & Web Options (`RelayServer.java` `watch`/`form_factor`, `MainActivity.java` `ENGO 3 Controls`, `controls_view.js`, `settings_view.js`) stay completely hidden when no Wear OS watch is detected. Covered by [`tests/unit/test_engo_watch_controls.py`](tests/unit/test_engo_watch_controls.py). [Glasses](docs/GLASSES.md) · [ENGO partner page](docs/partners/ENGO.md)
- 📱 **OpenBridge Companion 0.15.0.** New pages: **Glasses** (live copy of the glasses' screen drawn from the frames sent to them, Next / Open / Back / Home, volume keys as next / back, brightness, reconnect; optional ongoing notification with the same buttons and the volume keys with the screen off; quick settings tiles "Glasses: next" and "Oracle"; home-screen widget; crown and buttons on a watch, sent to the PC), **Devices** (cards pushed by the PC, relay op `set_cards`), **Sensors** (phone GPS, compass, fall alert, Bluetooth heart rate / running / cycling / power / trainer sensors, relay op `get_sensors`, off by default; visual Oracle: a photo + a question answered by a local vision model, `Oracle.vision_answer`), **Settings** (six modules: Oracle, Messages, Sport, TV, Vacuum, Phone sensors — the glasses hide the menus that are off; profiles Home / Bike / Work by hand or by Wi-Fi, sport sensor or time window; which apps reach the glasses, sender only, quiet hours; standalone mode; diagnostics with relay answer times and export). **Standalone mode**: after 20 s without the PC the phone draws the clock, messages, sport and Oracle answers itself (Java panel with the measured ENGO 3 rules), then hands back (event `RESUMED`) and the PC collects the sessions (`get_sessions`). **AI on the phone**: `libobai.so` (llama.cpp + whisper.cpp sharing one ggml, NDK 27, arm64, `python -m dev.build_companion_ai`), Qwen3.5-2B general model, whisper base speech-to-text, and a command model fine-tuned on the PC (Qwen3.5-0.8B LoRA: `make_phone_dataset.py`, `train_lora.py --no-think --system`, `eval_phone.py`, `export_gguf.py`), pushed with `openbridge companion ai push`; "Auto" answers on the phone only when the PC is away; optional "OK Bridge" wake word; summaries of long messages. Safety: the phone's own orders only change this phone and the glasses; standalone, sport, brightness and module orders need their words; no profile or voice order switches the phone sensors on. PC side: `src/glasses/phone_feed.py` (modules, cards, sensors, sessions), modules TV / vacuum / sport / messages switched by voice only with "module" or "menu" (so "éteins la télé" still turns the TV off). [Companion](docs/ANDROID_COMPANION.md#0150-27-november-2026) · [evidence](docs/evidence/companion-015-27nov.md)
- 🕶️ **ENGO 3 tap latency and missing gestures traced to the firmware.** Measured on the real pair: a double tap takes ~2 s to register and 3-4 taps collapse into one event; on OpenBridge's side a tap becomes an action in under 100 ms (the phone relay wakes the PC on the gesture notification, the UI redraws within 50 ms), and `GestureDecoder.TAP_WINDOW` is not on the ENGO 3 path (tap mode calls `tap_next` directly). The debounce and single-event-per-burst are in the glasses' closed firmware, updated only through ActiveLook's signed OTA service (`fw.activelook.net`, per-account token), with no BLE firmware-read and no debounce command. Recorded in [suggestions for ENGO](docs/partners/engo/ENGO_FEATURE_REQUESTS.md) with a "Firmware and delivery" section and a new request I9 (cut the tap latency); OpenBridge can validate any candidate build on real hardware the same day. [Glasses](docs/GLASSES.md)
- 🕶️ **Every glasses screen laid out for the real ENGO 3** (visible window x 12-284 / y 4-234, fonts 24 / 38 / 64 / 82 px): status bar, lists, messages, TV hub (2 x 3 tiles), volume, apps, remote, power, vacuum, voice, Oracle (3 lines per page), sport dashboard, navigation, Ghost, intervals, settings, calibration, banners, toasts and alerts. Titles and rows use the 38 px font and fall back to 24 px when the text would not fit; bottom hints are short and, on the ENGO 3, say "tap next, say open". The older demo screens (push_* features, ENGO AI bridge, HUD Studio features, the emulator's own demo buttons) go through `to_native` in the ActiveLook adapter: logical frames become native ones (mirrored axes, text rotation 4) and their colour ids become palette colours on the ENGO 3, so they show upright in the glasses and the emulator. Emulator lines keep their direction. New: [suggestions for ENGO](docs/partners/engo/ENGO_FEATURE_REQUESTS.md) (more tap gestures, accented and smaller fonts, two connections at once), kept up to date by rule (AGENTS.md); evidence record `engo3-phone-link-26nov` (real hardware). Correction: the visible width is ~292 px, not ~258 px. [Glasses](docs/GLASSES.md)
- 🔌 **Optional Companion modules, starting with the Oracle:** relay op `set_modules`, the Companion hides the Oracle when it is off; switched from Controls > Modules (`/api/v2/companion_modules`), `openbridge glasses module oracle on|off`, or a typed / spoken "active / retire l'Oracle" on the Companion. [Glasses](docs/GLASSES.md)
- 🕶️ **ENGO 3 through the phone's Bluetooth** (`openbridge glasses run --link phone [--mirror]`, Companion 0.14.0): the phone holds the ActiveLook link for a PC without Bluetooth. Measured on a real ENGO 3: mirrored axes + text rotation 4, 81-colour red-green palette, visible width ~258 px, ASCII-only fonts; HUD Studio now draws the same way. Input: the ENGO 3 only reports a double tap on the temple, so double tap = next, the home menu opens after 3 s, and Next / Open / Back / Home come from Companion buttons or the voice. Oracle: phones without a speech service record, the PC transcribes; long answers are paged. Fixes: the CLI hub now loads the owner's phone pairings; a failed glasses start releases the controller lock. [Glasses](docs/GLASSES.md)
- **Hardware partner visibility in logs & GitHub CI (ENGO, ActiveLook by Microoled, Heltec Automation, Elecrow, AirGradient):** added rule #6 in `AGENTS.md` requiring explicit partner names in all OpenBridge logs, CI steps/output, benchmarks, commits, and PRs; added a dedicated partner-logging step in `.github/workflows/verify.yml` and log output verification in `tests/unit/test_partner_commitments.py`.
- **VoiceAI Oracle for ENGO 3 & multi-device microphones:** added [`src/ai/oracle.py`](src/ai/oracle.py) (local `<1 ms` math evaluator, `ddgs` `lite` web search with 120s cache & speculative partial-transcript prefetch, `127.0.0.1` HTTP/1.1 keep-alive for warm Ollama/Groq/Gemini Flash, 60s TTL answer cache) and [`src/ai/mic_oracle.py`](src/ai/mic_oracle.py) (pure-Python energy VAD + universal mic client for PC/USB/Bluetooth mics). Integrated `OracleScreen` and `Hub.oracle()` in `src/glasses/` + `push_oracle_answer()` in `src/adapters/activelook.py`, `POST /api/v2/voice/oracle` & `GET /api/v2/voice/oracle/status` in `api_v2.py`, long-polling wakeup (`wait_ms=3000`) in `RelayServer.java` & `command_drain.py`, and the continuous `OracleVoiceActivity` screen (`Oracle ENGO` button) in the Android/Wear OS Companion.
- **New hardware partner: [AirGradient](https://www.airgradient.com).** AirGradient is sending an [AirGradient ONE Indoor Monitor I-9PSL (Kit)](https://www.airgradient.com/shop/#!/AirGradient-ONE-Indoor-Monitor-I-9PSL-Kit/p/594725501): PM2.5, CO₂, TVOC, NOx, temperature and humidity on an ESP32-C3, read over its local API, for air-aware alerts and automations. Credited in the README, the installation guide, the compatibility report and the website; checked in CI. [Partner page](docs/partners/AIRGRADIENT.md)
- **Custom controls:** a new Controls page lets you build your own buttons for each paired screen (TV, watch, phone): pick a device, pick what the button does, name it. Buttons are saved as profiles ("Movie night", "Cleaning"), several per screen, and sent to the screen in one click after a confirmation. You can copy what an AI proposal installed into a profile and edit it, reorder by drag and drop, and the active profile comes back by itself after a Companion or PC restart. Same safety path as the Studio: every button is checked again by the server when sent. [Guide](docs/CUSTOM_CONTROLS.md)
- **What's new on the front page:** a dated, timed log of every update just above the demo, older entries folded away; kept up to date on every change (rule in AGENTS.md, checked by `tests/unit/test_whats_new.py`).
- **New hardware partner: [Elecrow](https://www.elecrow.com).** The [CrowPanel Advance 4.3-inch](https://www.elecrow.com/crowpanel-advance-4-3-hmi-esp32-800x480-ai-display-ips-touch-artificial-intelligent-screen.html)
  (ESP32-S3) and an ESP32-H2 module join the bench, for an OpenBridge control panel and Matter / Thread testing.
  [Partner page](docs/partners/ELECROW.md)
- **Partner commitments are now enforced in CI:** [partners.json](docs/partners/partners.json) lists what each
  partner was promised; a test fails if a credit or a promised report goes missing.
- **Cleaner repository:** light and dark illustrations, lighter demo clips, and working notes moved to `docs/internal/`.
- 🧭 **A shorter, more professional README:** one headline, two buttons, a row of proof figures and the partner logos up top; the French version moves to [README.fr.md](README.fr.md), and the longer sections move to [Why OpenBridge](docs/WHY_OPENBRIDGE.md) and [Hardware partners](docs/partners/HARDWARE_PARTNERS.md). The website gains Heltec and the same two sections.
- 🗣️ **Partner voice adapter, measured:** trained on the fictional Acme brand from the official v4 model, it gets 98.6 %
  of held-out Acme requests right (official model: 45.1 %) with no loss on the base test sets.
  [Results](docs/PARTNER_VOICE_MODEL.md#example-results-the-fictional-acme-brand-24-november-2026)
- 📡 **New hardware partner: [Heltec Automation](https://heltec.cn/).** Heltec is sending a WiFi LoRa 32 V4 board
  (ESP32-S3 + SX1262 LoRa): the first physical ESP32 for the agent, so far verified on QEMU only. [README](README.md#-heltec-automation)
- 🥽 **Tested on the PICO headset emulator:** the Companion pairs with PICO OS 6 (official PICO Emulator 6.2.1), runs
  a signed relay round trip and is refused once revoked. The emulator image crashes hardware-accelerated apps, so
  `python -m dev.build_companion --software-rendering` makes a test-only build; `cloud_e2e.py` now handles multi-display
  focus, system dialogs and offline emulators. [Guide](docs/PICO_EMULATOR.md)
- 🧠 **OpenBridge's own model v4 is now the official one:** trained on household chores, it gets 88 % of
  hand-written chore requests right (v3: 47 %) and never runs one as a command; home requests held out: 93.2 %
  (v3: 90.2 %). Two hand-written requests regressed and are listed. `train_lora.py --vram-fraction` keeps training
  fast on Windows. [Details](docs/AI_TRAINING.md#v4-24-november-2026-household-chores-now-the-official-model)

- ✨ **Skills wired end to end:** saved skills now run in the server (`SkillService`: state ticks from Home Assistant
  every 15 s, schedules every minute), from the app (Workflows → Saved skills: approve, run, enable / disable,
  remove) and from buttons on a paired watch, phone or TV (at-most-once per press).
  `GET /api/v2/library`, `POST /api/v2/library/*`, `POST /api/v2/remote_controls/skills`. [Guide](docs/SKILLS.md)
- 🔌 **Two new adapters from the kit:** ESPHome lights over the local `web_server` REST API (on/off, brightness,
  toggle; OTA/restart/config refused) and OpenWrt routers over local LuCI JSON-RPC (uptime, WAN, load, DHCP leases;
  read-only by policy like the Freebox). Both are emulator-validated with loopback round-trip tests (18 tests);
  hardware runs are the next step. [ESPHome](docs/partners/esphome_light/README.md) ·
  [OpenWrt](docs/partners/openwrt_router/README.md)
- 🧪 **Advanced tests:** chaos-network suite for the Home Assistant client (refused/timeout/truncated/reset links,
  hostile shapes — all fail closed as `HAError`), adversarial fuzz for every file-driven parser (640 mutated cases;
  found and fixed 3 untyped-error bugs in skills/packs import), deterministic CPace properties plus a loader for the
  draft's own vectors, and micro-benchmarks with ceilings in CI (`scripts/verify/bench.py`).
- 🩹 **Fixes:** the emulator-harness timeout test now passes on Windows (POSIX script path + launch guard), and the
  local API accepts dict queries without a Python 3.14 deprecation warning.
- 🗣️ **3 new home skills:** `home.cover_stop` (stop blinds mid-travel), `home.vacuum_start` and `home.vacuum_dock`
  (robot vacuums through Home Assistant; "robot" in the request picks them, plain "vacuum" keeps the native Tuya
  skills). Wired into `ha say` domains, FR/EN voice training families and the end-to-end battery.
- 📦 **New `energy-saver` skill pack:** "Eco evening" (light to 30 %, standby plug off), nightly standby cull at 1:00,
  "Back to full light". Installs by role, unapproved as always. [Guide](docs/SKILL_PACKS.md)
- 💡 **`create suggest --save [N]`:** save suggested automations as unapproved skill proposals (all, or one by number).
  Fixed `from_suggestion` to consume the real `suggest_recipes` shape (it expected a format nothing produced).
- 🤖 **Vacuum paths unified in docs:** native `vacuum.*` (+ ENGO glasses grant) vs `home.vacuum_start/pause/dock`
  through Home Assistant — "vacuum" picks native, "robot …" picks HA. New `home.vacuum_pause` completes the HA trio
  (registry, `ha say`, voice families, battery).
- 🔌 **FRITZ!Box adapter from the kit:** local TR-064 SOAP (digest auth), uptime, WAN, hosts, Wi-Fi clients,
  model and firmware; read-only by policy. Emulator-validated with loopback round-trip tests (8 tests).
  [Guide](docs/partners/fritzbox_router/README.md)
- 🔐 **BridgeWindows v5 sealed-transport core:** pure-Python XChaCha20-Poly1305 + HKDF + PSK-confirmed X25519
  handshake and record layer (`src/fabric/sealed.py`, 19 tests), verified byte-for-byte against libsodium,
  `cryptography` and PyCryptodome; C backend auto-used when installed (same wire bytes). C agent, negotiation
  and live proofs remain; v4 stays the shipping transport.
- 🧱 **Matter phase 0:** TLV codec with hand-derived vectors, fuzz and an official-vector loader
  (`src/fabric/matter_tlv.py`), plus the phased controller plan (PASE/CASE → commissioning → clusters).
  [Plan](docs/MATTER_PLAN.md)
- 🗺️ **Companion platforms surveyed:** what a port needs (protocol checklist) and verdicts for 10 OS families —
  Linux tray first, one web kit for Tizen + webOS TVs, Swift core for iOS + macOS, AAOS variant, Playdate
  prototype; HarmonyOS phones blocked, KaiOS thin-client only. [Plan](docs/COMPANION_PLATFORMS.md)
- 📡 **MQTT gateway:** Tasmota, Shelly Gen1 and Zigbee2MQTT devices over a local broker (stdlib MQTT 3.1.1
  subset, typed on/off/brightness/toggle with read-back and exact Undo, discovery, graph ingest). 14 loopback
  tests. [Guide](docs/MQTT.md)
- 🏠 **7 new Home Assistant actions:** light colour temperature + colour, fan speed, media next/previous/mute,
  thermostat mode — each gated by device capabilities, read back, exactly undone, voiced in FR/EN (`ha say`
  domains, training families, battery) and soaked.
- 🔒 **Legacy pairing cut:** PBKDF2 pairing refused by default (offline-guessable); CPace required unless the
  owner sets `OPENBRIDGE_PAIRING_ALLOW_LEGACY=1` for the transition. Already-paired relays unaffected.
- 🧰 **One LAN guard** (`src/fabric/netguard.py`) replaces 5 copies; partner kit ships a loopback HTTP fake
  (`tests/partners/httpfake.py`, 3 adapter suites refactored onto it); ESPHome covers switches, sensors,
  covers and climate reads.
- 📜 **OpenAPI 3.0 for `/api/v2`** (102 paths, `docs/api/openapi.json`, coverage-enforced by tests) for
  third-party companions and clients.
- 🌙 **Overnight hardening:** `openbridge mqtt discover|do` CLI (passwords via env only); discovery and gateway
  ingests stay alive at the registry caps (new devices counted as capped, merges still apply); the session
  journal keeps every OPEN change plus the newest 200 closed ones instead of growing forever; voice-profile
  and skills-bundle parsers fail typed on hostile shapes (found by extended fuzz); endurance report counts
  capped devices. [Night evidence](docs/evidence/overnight-24nov.md)

- 🏃 **Sport on the glasses:** running and cycling dashboards, interval workouts (`--workout 6x400@4:15`), a Ghost
  of a previous session and GPX navigation (next turn, distance left, off-route, arrival). Standard Bluetooth sensors
  are decoded: heart rate, running and cycling speed and cadence, power, smart trainers. Tested on simulated data
  and in HUD Studio; real outings come with the glasses. [Guide](docs/GLASSES.md#sport)
- 🇫🇷 🇬🇧 **Français / English:** Settings → Language on the glasses, `openbridge glasses set --lang fr|en|auto`,
  an optional separate glasses language (`--hud-lang`) and units (`--units`); the Companion app has the same switch.
  The PC web interface is still English-only.
- 📶 **Steadier Bluetooth to the glasses:** writes sized to the link, no writing while the glasses ask to pause,
  stale screens dropped instead of queued, bounded reconnection, and one OpenBridge process at a time
  (`--takeover` to switch). Unit-tested; to measure on the real pair.
- 📋 **ENGO dossier 20–25:** master product spec, a 334-feature traceability matrix generated from a registry (0
  validated on real hardware yet, by design), the real-hardware validation procedure, the manufacturer package,
  the data contracts and the compatibility matrix. [ENGO folder](docs/partners/engo/README.md)

- 🕶️ **ENGO glasses hub:** `openbridge glasses run` puts messages (Discord, Telegram, SMS, Messages), a TV remote
  (volume, apps, arrows, play/pause, sleep/wake), the robot vacuum and voice commands from the phone's mic on ENGO
  glasses, in a new line-icon design. One wave: next; two: open; three: back. Nothing acts before a one-time grant
  on the PC; every action is a typed primitive through the gate. Companion: notification access and
  `get_notifications`. Verified end to end in HUD Studio; real glasses next. [Guide](docs/GLASSES.md)

- 🧠 **OpenBridge's own model is now the official one, everywhere:** `openbridge ask`, the app's command box and
  the Companions' voice understand requests with `openbridge-intent` (v3) first, and fall back to the general
  Llama 3.2 3B only when it is not installed. Each answer says which model understood it; `openbridge models list`
  checks the install against the pinned digest. [Details](docs/AI_TRAINING.md#the-official-model-everywhere-a-request-is-understood)
- 🗑️ **« Sors les poubelles » no longer empties the robot vacuum:** a robot-vacuum or TV command whose request never
  names the device is now asked back instead of run, whatever the model. New training data for chores (French, US
  and UK English) for the next model version. [Details](docs/AI_TRAINING.md#honest-limits)

## v0.5.0: 23 November 2026

> **A demo release**, like the previous ones: it is not yet the final version with OpenBridge's dedicated model wired
> into every part of the app. Supported until three months after 0.6.0 ([support policy](docs/SUPPORT.md)).

### For companies
- 🆓 **Free 90-day evaluation licence** for any company: install it, test it with your products, in your lab and CI,
  no signature needed. Evaluation licence (replaced by the AGPL-3.0 on 30 Nov 2026) · [Plans](docs/partners/PLANS.md)
  (Community, Evaluation, Partner, OEM) · a [source-available option](docs/archive/LICENSING_FSL_OPTION.md) under study.
- 🧰 **Bring your device, leave with an integration:** `openbridge partner new NAME --from-openapi FILE`, or the
  [Integrate page](https://toskaman.github.io/openbridge/integrate.html) in the browser, turns an OpenAPI description
  into an adapter, an emulator and passing tests. The page and the command line write byte-identical files (tested).
- 📦 **Skill packs:** ready-made cross-brand features (Cinema, Leaving home, Quiet cleaning, Good morning, Good night)
  installed by role on your own devices, in French and English, always waiting for your approval. Partner packs
  follow the same format. `openbridge skills packs / install-pack`. [Guide](docs/SKILL_PACKS.md)
- 🗣️ **A voice model per partner:** a voice profile teaches OpenBridge a brand's product names, phrasings and
  mishearings, offline; a generator writes the training lines for a partner adapter. [Guide](docs/PARTNER_VOICE_MODEL.md)
- 📈 **Quality reports, opt-in:** success rate and latency per device model and firmware, firmware regressions flagged
  across homes. Off by default, nothing identifying, never sent by OpenBridge. [Guide](docs/QUALITY_REPORTS.md)
- ✅ **Verified by OpenBridge:** a label earned from public real-hardware evidence only, never sold, renewed by new runs.
  [Rules](docs/partners/VERIFIED.md) · [neutral benchmark](docs/partners/BENCHMARK.md) ·
  [API audits](docs/partners/AUDIT.md) · [co-marketing](docs/partners/CO_MARKETING.md)
- 🧩 **`openbridge skills ...`** to list, approve, run, export and import saved skills from the command line.

### Release quality
- 📜 [Support policy](docs/SUPPORT.md), [GDPR page](docs/GDPR.md), and a **CycloneDX SBOM** attached to every
  Windows download, attested with Sigstore like the download itself.

### Also in this release
- ⚖️ **Licensing made explicit for partners:** the OpenBridge core stays under PolyForm Strict 1.0.0; the integration
  kit (`openbridge partner new` and every file it generates, plus the integration guide) is now **Apache 2.0**, and a
  partner's own code stays under the partner's licence. A [partner licence term sheet](docs/partners/PARTNER_LICENSE.md)
  (English and French) describes the written licence for using the core commercially. [Licensing](docs/LICENSING.md)

- 🧠 **Devices that learn:** every action updates a per-device profile (success rate, latency, states seen).
  `openbridge learn report`. [Guide](docs/DEVICE_LEARNING.md)
- ✨ **New features from what works:** `openbridge create suggest` combines proven capabilities into
  cross-device features such as Cinema mode or Leaving home.
- 🔗 **Devices that talk to each other:** `openbridge links add / approve / watch`. Edge-triggered, approved by
  you, cooldowns and a loop guard, every firing read back.
- 🧪 **Long soak test:** `openbridge ha soak`. 1 480 actions on a real Home Assistant: 92.8 % verified.
  Four bugs found and fixed. [Evidence](docs/evidence/device-learning-soak-22nov.md)
- 🧩 **Skill library:** features created by the AI (or suggested, or written by hand) are saved as recipes that run
  with **no AI model**: manual, on a device state change, or on a schedule; exportable to a signed file, importable
  elsewhere (always re-approved). [Guide](docs/SKILLS.md)
- ↩️ **Exact Undo, really exact:** lights come back with their brightness and colour, media players playing or paused.
  Slow devices (vacuums, locks, blinds, media players) get longer read-back windows, stretched by the latency
  OpenBridge has learned. On the real Home Assistant (demo devices): Undo exact 84.3 % → **100 %**, verified
  92.8 % → **95.9 %**. [Evidence](docs/evidence/home-assistant-undo-readback-23nov.md)
- 🏠 **`ha soak --entity`** to test only the devices you choose on a real home, plus a
  [procedure](docs/HOME_ASSISTANT.md#test-with-your-real-devices) for Zigbee and Matter bulbs and plugs.
- 🔐 **CPace pairing:** a recorded pairing no longer lets anyone guess the 6-digit code offline (Companion 0.13.0;
  older Companions still pair, with a warning). Voice recognition checks free GPU memory and falls back to the CPU.
- 🌐 **Tailscale-friendly:** devices and Home Assistant reached through a WireGuard mesh count as local.
  [How to use OpenBridge from outside](docs/SKILLS.md#using-openbridge-over-the-internet)
- 🧠 **Dedicated model, v2 data:** 2 433 training examples and an independent test set written by hand, never trained on.
- 🗣️ **Talk to your home: `openbridge ha say "..."`** in French, US English or UK English. OpenBridge's own model
  (Llama 3.2 3B, trained on 30 kinds of home devices) understands, the gate checks, Home Assistant acts, the
  result is read back. 13 new skills: on/off, brightness, temperature, play/pause/volume, blinds, lock, undo, plus
  **creating a new device link by voice**, suggesting features and reporting what was learned. Hand-written home
  requests: **100 %** (Llama 3.1 8B: 16.7 %); 47 / 47 spoken requests understood on a real Home Assistant, 30 / 30
  actions verified, a link created by voice fired for real; about 1 s per request through Ollama. [Details and limits](docs/AI_TRAINING.md)

## v0.4.0: 22 November 2026

### New in this release
- 🏠 **Home Assistant bridge:** everything your Home Assistant knows joins OpenBridge, Matter, Zigbee and Thread
  devices included. Allowlisted actions per device, consent per action, read-back before “done”, exact Undo. OpenBridge
  never unlocks a door, never moves a garage door or a gate, never touches an alarm, and never lists cameras or people.
  Verified on a real Home Assistant instance with its demo devices (13/13). [Guide](docs/HOME_ASSISTANT.md)
- 🧰 **Partner integration kit:** `openbridge partner new "Your Device"` writes an adapter, an emulator, a graph entry,
  tests that pass on day one and a checklist. [Guide](docs/INTEGRATE_YOUR_DEVICE.md)
- 🪟 **Windows download:** a 15 MB zip with Python included; unzip and double-click. Built in CI, smoke-tested and
  published with Sigstore build provenance.
- 🔐 **Security signals:** CodeQL analysis on every change, OpenSSF Scorecard, signed commits and tags.
- 🎮 **Website:** in-browser simulation, Compatibility and Benchmarks pages, French and English.
- ⌨️ **`openbridge demo`:** the offline demo under a plain name (`judge demo` still works).

### Earlier in November

### Partners
- 🤝 **Partner program launched:** [what a hardware partner gains](docs/partners/README.md), how a
  partnership works, and the ENGO case study. Partners keep their hardware: donated units or a permanent loan,
  never a time-limited one.
- 🕶️ **ENGO joins as the first hardware partner** (ActiveLook heads-up display smart glasses).
- 🖥️ **HUD Studio:** a professional emulator of the ENGO glasses, with Pixels / OLED / Lens views, a frame
  inspector, metrics, session recording, PNG / GIF export and a control API. The official ActiveLook Android app
  drives it over the real binary protocol.
- ✨ **38 HUD features** and **82 dedicated tests**, all emulator-validated while the glasses are on their way.
- 📘 **The ENGO technical dossier is now fully in English** (19 documents).

### Product
- 🔓 **No paid AI models any more.** The built-in AI runs locally, for free.
- 🔌 **Connect your own AI or API by hand:** any OpenAI-compatible server or Ollama (LM Studio, llama.cpp,
  OpenRouter presets), from the Settings screen or with `openbridge ai`. Keys stay in the Windows vault or an
  environment variable, and requests to any AI outside this PC need your consent.
- 🧭 **New onboarding** on the home screen, and clearer empty states.

### Project
- 🧪 **CI:** the HUD renderer tests run in a dedicated job; the main suite stays dependency-free on Linux,
  Windows and macOS.
- 🔐 [Security policy](SECURITY.md), [privacy note](docs/PRIVACY.md), commercial and partner
  [licensing](docs/LICENSING.md), [roadmap](ROADMAP.md) and this changelog.
- 🌐 New project website and a one-page partner brief (PDF).
- 💡 Concept published: [OpenBridge without a PC](docs/concepts/PC_LESS_OPENBRIDGE.md) (description only, not
  integrated).
- ⚖️ Licensing clarified: [PolyForm Strict 1.0.0](LICENSE) only.

## v0.3.2: 4 November 2026
- 🎬 Official 3-minute demo video, re-voiced, linked from the project page.

## v0.3.0 and v0.3.1: 3 November 2026
- ✅ Release freeze: every claim in the README is backed by the
  [evidence registry](docs/DEVICE_EVIDENCE.json) and the [hardware test matrix](docs/HARDWARE_TEST_MATRIX.md).
- 📺 TV power controls (sleep and wake, read back on the device).

## v0.2.0: 1 November 2026
- 📺 **AI-made control panels on the TV:** vacuum buttons generated on demand, pressed on a real Android TV,
  with the robot's state read back.
- ⌚ **The watch becomes a TV remote:** volume controls created on a Galaxy Watch7, drive the TV, then removed.
- 🗣️ Voice requests from the phone, TV and watch, transcribed locally on the PC.
- 📶 Direct Wi-Fi pairing for the companions, no USB debugging needed.
- 🧩 Capability transplant, control migration, workflow composer, adaptive routing, device diagnostics and
  portable dashboards.
- 🛡️ Permission center, hardware intelligence (measurements and benchmarks), stress and failure-matrix tests.

## Late October 2026
- 🤖 Robot vacuum (Tuya, local network): start, pause, dock, locate, with state read back.
- 🌐 Freebox Delta router: network inventory, read-only by policy.
- 💻 Remote agents on Windows PCs, plus Windows XP, Windows 7 and Linux guests; native ESP32 agent.
- 📱 Android / Android TV / Wear OS companion with signed, sealed, replay-protected pairing.
- 🧠 Local AI tiers on the PC, with strict validation of every AI proposal.

## v0.1.0 previews: 26–27 October 2026
- 🚀 First public previews: local device workspace, physical action verification, capability forge.
