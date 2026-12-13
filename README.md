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

- `2026-12-13 18:40` **The French contributing guide states the same "What's new" rule as the English one:** it now says the block holds 3 dated items and no undated line, that the test and the gate fail over three, and that `python -m dev.check_whats_new --fix` cuts both READMEs back. [Guide](.github/CONTRIBUTING.fr.md)
- `2026-12-13 18:30` **The changelog names the commit the work really sits on:** the `18:10` entry cited `8452df907`, from before the second rebase; it now cites `ff40b93a4` and 65 commits, and every other hash in both changelogs was checked to be a commit on `main`. [CHANGELOG](CHANGELOG.md)
- `2026-12-13 18:30` **The v5 training scripts got a cleanup pass:** `train_lora.py` now refuses a bad corpus and a bad `--resume` before it imports torch, keeps the older checkpoint when a save is cut short, and loads an existing adapter through one code path; `wait_for_run.py` lost two options it did not need and its poll counter; the tests lost the redundant cases and gained the two startup refusals. [Trainer](dev/ai_training/train_lora.py) · [Waiter](dev/ai_training/wait_for_run.py) · [Tests](tests/unit/test_train_lora_encoding.py)
- `2026-12-13 17:52` **What's new trim repaired:** the block is back to exactly three dated entries via the sanctioned trim tool. [Gate](dev/check_whats_new.py)
- `2026-12-13 17:25` **Dependabot pip bumps applied together:** tinytuya 1.21.2, pillow 13.0.0 and piper-tts 1.9.0 land in one combined change, preflight pin and current docs aligned. [Project metadata](pyproject.toml) · [Preflight](src/runtime/preflight.py)
- `2026-12-13 17:20` **Forge installs the Meshtastic crypto dependency like Verify:** its isolated morning failure was a missing `cryptography` package, now installed by the job. [Forge workflow](.github/workflows/forge.yml)
- **The demo image builds again and Verify queues less:** the trailing comment that broke the Dockerfile parse moved above `FROM`; Verify push runs cover `main` only, superseded PR runs cancel, and every job is time-bounded. [Dockerfile](Dockerfile) · [Verify workflow](.github/workflows/verify.yml)
- **Dependabot PRs no longer fail the What's new gate:** the CI job skips `dependabot[bot]` manifest bumps (full tests still run), mirroring the CLA exemption; the rule is unchanged for human changes. [Workflow](.github/workflows/verify.yml)
- **Pending queue, snapshot and capability lifecycle write atomically:** the last CLI stores join tmp+replace; remaining direct writes are deliberate outputs or a tolerant cache. [CLI](src/cli.py)
- **The CLI capability store writes atomically:** staged candidates join tmp+replace like every other store. [CLI](src/cli.py)
- **Pulled phone sport sessions write atomically:** the glasses phone feed's last direct write joins tmp+replace; the remaining direct writes are deliberate one-shot outputs. [Glasses phone feed](src/glasses/phone_feed.py)
- **Home Assistant config and glasses heartbeat now write atomically:** the last two direct writes join the tmp+replace protocol; a refined audit also confirms every network open carries an explicit timeout. [Home Assistant adapter](src/adapters/home_assistant.py) · [Glasses transport](src/glasses/transport.py)
- **Conversation CLI test mocks at the bound name:** it now stubs `cli.build_opener`, the opener factory the module actually calls. [Conversation context tests](tests/runtime/test_conversation_context.py)
- **Closure proof caught one last redirect follower:** a CLI intent call with a local `urlopen` import now refuses too; 28 sites verified, TTS download the only documented exception. [CLI](src/cli.py)
- **All atomic store writes share the Windows-contention retry:** fifteen sibling sites join the voice save on one bounded-retry helper; persistent refusal still propagates. [Shared atomic replace](src/fabric/atomic_write.py)
- **Voice settings save survives Windows write contention:** the atomic replace now retries briefly instead of losing the write when another process holds the file. [Voice settings save](src/voice.py)
- **Oracle urllib openers share the TLS context:** the last implicit HTTPS sites aligned; every opener in `src/` now refuses redirects and shares the verifying context. [Oracle](src/ai/oracle.py)
- **Endurance leak check fixed to the real invariant:** no surviving extra thread (<= 0), instead of an exact zero that unrelated daemon exits broke. [Endurance test](tests/fabric/test_endurance.py)
- **Two AI-matrix mocks realigned:** they now stub the opener factory the oracle code actually calls, instead of a bypassed `urlopen`. [AI device matrix tests](tests/unit/test_ai_device_matrix.py)
- **Redirect audit closed:** preflight probe and generated partner adapters refuse too; only the credential-free TTS voice download still follows, documented in code. [Preflight](src/runtime/preflight.py) · [Partner kit](src/partner_kit.py)
- **The oracle refuses redirects on both HTTP transports:** key-bearing cloud calls can no longer be carried off-endpoint by a 302. [Oracle](src/ai/oracle.py)
- **The CLI refuses redirects everywhere too:** all four HTTP sites aligned on the sibling patron, chat calls now on the shared TLS context. [CLI](src/cli.py)
- **ESPHome and OpenWrt transports refuse redirects:** an exhaustive opener audit found the last bare-`urlopen` sites still following 3xx; both now refuse like every other adapter. [ESPHome transport](src/adapters/esphome_light.py) · [OpenWrt transport](src/adapters/openwrt_router.py)
- **FRITZ!Box TR-064 refuses redirects:** its Digest opener was the last one still following them; authenticated SOAP calls can no longer be carried off-router. [FRITZ!Box transport](src/adapters/fritzbox_router.py)
- **FRITZ!Box real TR-064 transport now has a loopback interop test:** Digest-auth SOAP over HTTP, optional-service faults and fail-closed answers pinned. [FRITZ!Box interop tests](tests/unit/test_fritzbox_interop.py)
- **OpenWrt real transport now has a loopback interop test:** LuCI JSON-RPC over HTTP, lease-file fallback and fail-closed answers pinned. [OpenWrt interop tests](tests/unit/test_openwrt_interop.py)
- **The guidance retry test polls for its state:** no more fixed 0.15 s sleep before asserting RETRYING. [Guidance tests](tests/fabric/test_guidance.py)
- **Two tests synchronize on real state instead of fixed sleeps:** primitive hang/concurrency tests wait on events; the HUD phone-feature test polls status with a deadline. [Primitive tests](tests/runtime/test_primitives.py) · [HUD studio tests](tests/unit/test_hud_studio.py)
- **SSDP description fetch refuses redirects:** the last opener still following them now refuses like every other adapter. [SSDP fetch](src/fabric/ssdp.py)
- **HTTP-guard full-server tests de-flaked:** they now synchronize on handler state, not just the connection semaphore (failed only under full-suite load). [HTTP guard tests](tests/unit/test_http_guard.py)
- **The shared TLS context uses the public SSL API:** same verifying defaults, no private urllib internals. [Shared TLS context](src/fabric/netguard.py)
- **Piper imports follow the piper-tts rename:** `piper_tts` first with `piper` fallback; voice suite verified on 1.8 and 1.9. [TTS](src/tts.py)
- **TV settle time is a ctx seam (`tv_settle_s`):** production default stays 2 s; fake-device tests now run in milliseconds. [Primitives](src/runtime/primitives.py)
- **The chaos timeout test stops waiting out its sleeping handler:** threading fake server, 5.00 s → 0.51 s. [Chaos network test](tests/fabric/test_chaos_network.py)
- **CLI probe tests are hermetic:** models/doctor tests stub the local-model probe instead of dialing a real endpoint (file now 0.53 s). [CLI tests](tests/unit/test_cli.py)
- **MQTT subscribe waits for its SUBACK:** no more fixed 0.3 s drain per filter (discovery subscribe phase 2.1 s → ~0.4 s locally). [MQTT client](src/adapters/mqtt.py)
- **The CLI parser tree is built once per process:** in-process invocations no longer rebuild ~150 leaves each time (surface tests 11 s → 0.45 s). [CLI entry point](src/cli.py)
- **Local-model, custom-provider and MCP calls share the TLS context too:** the last per-call openers no longer rebuild the OS trust store. [Local model client](src/ai/local_meta.py)
- **One shared TLS context for every adapter opener:** centralized in netguard, now covering Freebox, UPnP IGD, SSDP and relay as well. [Shared TLS context](src/fabric/netguard.py)
- **DLNA and Home Assistant share one TLS context:** no more OS trust-store reload per call (wire tests 5.4 s → under 0.6 s locally). [DLNA adapter](src/adapters/dlna.py)
- **Timed-out STT workers are discarded promptly:** terminate first instead of a 5 s grace join (timeout test 12.2 s → 2.4 s locally). [STT worker](src/ai/stt_local.py)
- **Voice stop really interrupts playback on Windows:** async winsound playback from a temp file, so stop and shutdown no longer wait out the sentence. [Voice player](src/voice.py)
- **Training-corpus generation is ~3× faster, byte-identical output:** regex tokenization plus memoization in the dataset builder (15.5 s → 5.4 s locally). [Dataset builder](dev/ai_training/make_dataset.py)
- **The CLI parity ask test is hermetic:** it no longer probes a real local Ollama (51.7 s → 5.1 s locally, no 120 s chat risk if a pinned model answers). [Parity test](tests/unit/test_cli_parity.py)
- **UPnP IGD tested over real HTTP on loopback:** fake gateway description + SOAP, masked external IP, redirect and non-XML refused. [UPnP IGD interop test](tests/unit/test_upnp_igd_interop.py)
- **ESPHome light transport tested over real HTTP:** loopback fake web_server, typed settings with exact Undo, raw serial kept out of the snapshot. [ESPHome interop test](tests/unit/test_esphome_light_interop.py)
- **Freebox ingest tested end to end over real HTTP:** loopback fake Freebox OS API, official app authorization, registry links observe-only, write capabilities BLOCKED. [Freebox interop test](tests/unit/test_freebox_interop.py)
- **The SBOM test follows pyproject pins dynamically:** bleak/pillow/playwright versions are read from `pyproject.toml`, so Dependabot bumps no longer break the test on stale literals. [SBOM test](tests/unit/test_sbom.py)
- **Discovery edges pinned by tests:** SSDP USN dedup and scope filtering through the real discover loop, mDNS without an A record yielding no endpoint, and the Cast empty-host refusal. [Tests](tests/unit/test_parser_robustness.py)
- **Home Assistant ingest-to-control tested over real HTTP:** loopback HA API -> registry ingest (snapshot asserted free of entity ids and URL) -> verified Executor actions and exact Undo through the real adapter. [Tests](tests/unit/test_ha_ingest_interop.py)
- **Every CI action and the Docker base pinned by SHA/digest:** 83 workflow `uses:` lines and the Python base image now resolve to immutable commits, closing the 93 pinned-dependency alerts; Dependabot keeps the pins current. [Workflows](.github/workflows/verify.yml) · [Dockerfile](Dockerfile)
- **Remaining simple CodeQL alerts fixed or suppressed with reasons:** a latent identity-escape bug in the partner contrast script, a no-op apostrophe normalisation in its i18n audit, a tighter harness stub mode, a length guard in the followup parser, and seven justified `codeql[...]` suppressions. [Contrast script](docs/partners/airgradient_one/tests/frontend/scripts/contrast.mjs)
- **The What's new gate can trim itself, Dependabot declared:** `dev.check_whats_new --fix` keeps the three newest dated entries in both READMEs; weekly github-actions and pip updates are now configured. [Gate](dev/check_whats_new.py) · [Dependabot](.github/dependabot.yml)
- **Discovery parsers fail closed, emulator surfaces contracted:** `ssdp.parse_description` returns `None` on malformed XML as documented; robustness, contract and wire-edge tests pin the parsers and all eight adapter/emulator pairs. [Parser](src/fabric/ssdp.py) · [Tests](tests/unit/test_parser_robustness.py)
- **Three CodeQL code alerts fixed at the root:** the Oracle math evaluator drops `eval` for an allowlisted AST walker, the Companion module toggle uses spread, and CrowPanel LAN calls refuse redirects through one shared opener. [Oracle](src/ai/oracle.py) · [CrowPanel bridge](src/runtime/crowpanel_bridge.py)
- **Each Executor now owns its runner table:** replacing a runner on one instance can no longer leak into every other Executor in the process. [Executor](src/runtime/primitives.py)
- **Media discovery tested from the wire bytes up:** hand-built mDNS and SSDP packets flow through the real parsers and ingests into verified Executor operations on the wire emulators, plus raw CASTV2 and SOAP clients written in the test file. [Tests](tests/unit/test_media_discovery_interop.py)
- **A routing test no longer leaks its media spies:** it mutated the shared `Executor.RUNNERS` dict without restoring it, poisoning later `media_set` calls in the same process; the spies now sit in an instance dict. [Test](tests/runtime/test_media_routing_cast_dlna.py)
- **The accidental Pillow 13 bump is reverted:** a wrong PR number merged Dependabot's pillow 12.2.0 to 13.0.0 bump during the audit and broke `test_sbom`; the pin is back to 12.2.0 pending deliberate review. [SBOM test](tests/unit/test_sbom.py)
- **The README "What's new" block is trimmed back to three dated entries:** the block had grown to eight stamped entries, out of order after a conflicted rebase, which failed `test_whats_new` in the full suite; the three newest stay dated and older entries continue as undated history, the full timestamped record staying in [CHANGELOG](CHANGELOG.md). [Test](tests/unit/test_whats_new.py)
- **The DLNA wire emulator refuses DOCTYPE-bearing SOAP:** an audit found CodeQL's `py/xml-bomb` alert on its XML parse; it now faults `<!DOCTYPE`/`<!ENTITY` bodies before parsing, like the real adapter, with a regression test. [Emulator](src/adapters/dlna_wire_emulator.py)
- **Cast and DLNA proven over the wire, with load:** TLS CASTV2 and HTTP SOAP wire emulators on loopback drive the real adapters end to end — verified volume/mute with exact Undo, transport commands, loading one media URL on each, the full primitives stack, and media_player entities through Home Assistant; `python -m dev.media_wire_demo` prints the run. No real device yet. [Cast emulator](src/adapters/cast_wire_emulator.py) · [DLNA emulator](src/adapters/dlna_wire_emulator.py) · [Tests](tests/unit/test_media_wire_emulation.py)
- **The corpus check is now part of the documented path:** `docs/AI_TRAINING.md` and its French version run `python dev/ai_training/make_dataset_v5.py --check --out <folder>` before the baseline evaluation and the fine-tune, so a stale corpus stops the path with `STALE` and exit code 1 instead of staying an extra command to remember. [Guide](docs/AI_TRAINING.md) · [Builder](dev/ai_training/make_dataset_v5.py)
- **The README hardware table is generated from `docs/DEVICE_ROWS.json`:** the 13 hardware table rows in `README.md` and `README.fr.md` are now generated from `docs/DEVICE_ROWS.json`, whose `public_device_id` links and tested environments are verified against `docs/DEVICE_EVIDENCE.json`, with `--check` keeping both READMEs in sync; the table header and row wording do not change. [Generator](scripts/site/device_rows.py) · [Rows](docs/DEVICE_ROWS.json)
- **The v5 corpus is fingerprinted and the LoRA token window is measured:** `make_dataset_v5.py` now writes `manifest.json` (per-file SHA-256, line count and normalized-EOL fingerprint) with `--check` (exits 1 and prints `STALE` on drift, catching folders like the first `data_v5` built without `help.tutorial`) and `--write-manifest`. `train_lora.py` now sizes the window from the loaded corpus rounded up to 64 (measured on `data_v5b` with `llama-3.2-3b-instruct`: 4 738 rows, max 3 094, p99 3 081, 127 over 3 072, every row over the old 2 560 default, window 3 136), keeping `--max-len` and the `unsupervised` guard before step 1. [Dataset](dev/ai_training/make_dataset_v5.py) · [Trainer](dev/ai_training/train_lora.py)
- **The README device numbers follow the evidence registry:** the dropdown summary and the paragraph now say 58 verified results (48 on real hardware, 7 in virtual machines, 3 on emulators) instead of 56 and 46, and the changelog no longer links the local `readme-review/` folder, so the documentation check passes on a clean clone. [Registry](docs/DEVICE_EVIDENCE.json)
- **The site icons can be rebuilt, and a gate checks them:** `python -m dev.build_brand_icons` regenerates `mark-180/192/512.png` from `mark.png` on the site colour; `--check`, now part of `dev.check_all`, verifies that each file exists, is a square PNG of the right size and has no alpha channel, and prints SKIP when Pillow is absent. [Script](dev/build_brand_icons.py)
- **CI now runs where a real adb exists:** a new `adb` job installs the Android platform tools on Ubuntu and runs `scripts/verify/adb_smoke.py`, which checks that `adb version` answers, that discovery waits for a device instead of failing, that `adb devices -l` is read, and that a capture on an absent serial is refused. Until now the unit tests only ran without adb. [Job](.github/workflows/verify.yml) · [Check](scripts/verify/adb_smoke.py)
 with one request, start to finish:** the page opens with a plain promise and a "Work in progress" line, adds a four-step example with what can and cannot be undone, states that a device lends the Bluetooth or Wi-Fi another one lacks, puts the 9 partner logos in a 3 × 3 grid, and hides the install commands and the 13-device table behind three dropdowns; `README.fr.md` follows the same order, and the CI blocks for install facts, partners and "What's new" are unchanged. [README](README.md)
 lists the new `ui_generate` primitive:** the v5 corpus change added `ui.generate` to `capabilities list` but did not regenerate `tests/cli/snapshots.json`, so the matrix test failed on Windows, Linux and macOS; the snapshot is regenerated and the only changed line is that primitive. [Snapshot](tests/cli/snapshots.json)
 a home-screen icon and a web manifest:** `site/manifest.webmanifest` lists `mark-192.png` and `mark-512.png`, generated from `docs/assets/brand/mark.png` on the site colour, and all six pages link `mark-180.png` as the iOS icon and the manifest itself; a site test checks the three files exist. [Manifest](site/manifest.webmanifest)
 every local gate:** `python -m dev.check_all` starts the documentation, "What's new", install-facts, web-theme, README-media and device-registry checks as separate processes, names each result, adds the unit tests with `--tests`, and says when the pre-commit hook is not installed. The anchor-regression test now builds its page in a temporary folder, so a failed run leaves no file in `docs/`. [Gate](dev/check_all.py)
 fails cleanly when adb is missing:** `AndroidAdapter` asks `_require_executable()` first, so `screencap`, `pull_file`, `push_file`, `shell`, `install_companion` and `forward_companion` raise `ADB operation unavailable` instead of handing `None` to the runner; the install endpoint already turns that into `DEVICE_UNAVAILABLE`. [Adapter](src/adapters/android.py) · [Test](tests/unit/test_android_no_adb.py)
 “What's new” entry, and a pre-commit hook enforces it:** `AGENTS.md` now says the rule covers tests, CI, documentation, translations and rules files, and `scripts/git-hooks/pre-commit` runs `python -m dev.check_whats_new --staged`, so a local commit without an entry is blocked. `dev/check_docs.py` skips local preview folders, and the README film poster is the new design. [Hook](scripts/git-hooks/pre-commit)
 install and debugging questions, and test what a device can do:** the new skill `help.tutorial` maps a question to one of 20 topic ids and the PC reads the answer from the tutorials, `TROUBLESHOOTING.md` and `INSTALL_FACTS.json`, validated before it is shown; `capability_probe` joins the voice catalog, so "teste ce que la TV sait faire" works, also without a model. [Help](src/runtime/tutorial_help.py) · [Tests](tests/runtime/test_help_tutorial.py) · [Training](docs/AI_TRAINING.md)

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
