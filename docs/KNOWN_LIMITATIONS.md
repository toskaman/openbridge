# Known limitations

> 🇫🇷 [Lire en français](KNOWN_LIMITATIONS.fr.md)

Evidence registry: 62 verified entries — 52 on real hardware, 7 in full guest-OS virtual machines, 3 on official platform emulators (plus 1 unverified record kept for the record).

- Physical phone evidence covers Xiaomi Android 14 and Blackview BV9300 Pro; action support differs by vendor. Xiaomi input/settings writes remain denied in the recorded sweep, while the Blackview action sweep passed. See [device results](DEVICE_CAPABILITIES.md).
- BLE is verified through the phone and TV relays only; this PC has no Bluetooth adapter. Android TV evidence comes from one TV (Android 11).
- A native Matter controller is not implemented. ESPHome lights, OpenWrt routers and FRITZ!Box routers have written adapters (emulator-validated with loopback round-trip tests, hardware runs pending). The MQTT gateway (Tasmota, Shelly Gen1, Zigbee2MQTT) is written and loopback-tested with a CLI. On a real Mosquitto broker, only a read-only motion sensor through Zigbee2MQTT has been exercised ([evidence](evidence/chinapc-w6-18dec.md)); writes are not tested on hardware. Home Assistant is (v0.4.0): Matter, Thread and Zigbee devices paired in Home Assistant are reachable through it, verified with Home Assistant demo devices only ([guide](HOME_ASSISTANT.md)). The first physical Home Assistant host, a ChinaPC W6 with a Sonoff ZBDongle-E, is received but runs Windows 10 today: the Home Assistant runs (ZHA, then Zigbee2MQTT) are planned and not done ([evaluation](partners/CHINAPC.md)); the runner for it (`python -m dev.w6_eval`) is tested against a simulated Home Assistant only.
- Router/box configuration is read-only by policy.
- A physical USB cable pull was verified during revert on the owned Xiaomi phone, followed by quarantine and exact recovery after reconnect. This does not prove cable loss during every write phase or on other devices; see the [evidence ledger](evidence/EVIDENCE_LEDGER.md).
- Identity merging is conservative: the same device may appear twice with a "possible duplicate" hint rather than be merged.
- The local 3B model is weak at planning (53% correct); Muse Glimmer 87%; a simple rule reaches 90% on the narrow benchmark. Safety never depends on the model.

## BridgeWindows adapter (Windows PCs)
BridgeWindows diagnostics use read-only allowlisted methods. A separate consent-gated `pc_job` primitive now permits arbitrary owner-typed commands; these jobs cannot be undone. This exception must not be described as read-only.

Since 6 Dec 2026 the server requires the v5 sealed channel (X25519 + XChaCha20-Poly1305) and refuses v4 agents; `OPENBRIDGE_ALLOW_PLAIN=1` accepts them again (mutual HMAC and session-MAC envelopes, the pre-shared key is never sent, payloads authenticated but **not encrypted**, a warning at each such connection). The Arduino ESP32 agents still speak v4 only. The adapter is off unless the server is started with `--windows-bridge`.

## CrowPanel ESPHome LAN bridge (port 18799)
The ESPHome firmware for the Elecrow CrowPanel talks to `src/runtime/crowpanel_bridge.py` over **plain HTTP** with a shared token in the `X-OpenBridge-Token` header (ESPHome cannot do the sealed channel): anyone on the LAN can read the token and replay panel actions, which are limited to home controls (lights, Home Assistant, TV, Wake-on-LAN, fans). The LAN port opens only when a token is configured (`OPENBRIDGE_CROWPANEL_TOKEN` or the vault entry `crowpanel-bridge-token`); set `OPENBRIDGE_CROWPANEL_IP` to refuse every other client. The ESP-IDF CrowPanel firmware (BridgeWindows-v4) uses the sealed v5 link instead.

## Corrected 23 Nov (supersedes stale rows below, history preserved)

- Relay pairing now uses **CPace** (password-authenticated key exchange on X25519, `src/fabric/cpace.py` + Companion `Cpace.java`, Companion 0.13.0): a recorded pairing no longer allows an offline guess of the 6-digit code. Companions older than 0.13.0 are refused by default (legacy PBKDF2 pairing only with `OPENBRIDGE_PAIRING_ALLOW_LEGACY=1`); relays paired earlier stay labelled `legacy-v1`. Residual: a current Companion runs on the owner's phone; the TV and watch still need the reinstall; CPace is checked against RFC 7748 X25519 vectors and Java/Python agreement, plus deterministic properties, and the draft's own vectors run whenever `tests/fabric/cpace_draft_vectors.json` is present (not vendored; see `tests/fabric/test_cpace_vectors.py`). Legacy PBKDF2 pairing is refused by default; only an explicit `OPENBRIDGE_PAIRING_ALLOW_LEGACY=1` still pairs pre-0.13 Companions (already-paired relays keep working).
- Voice STT now has a **VRAM admission** check: with less than 5 GB free on the GPU the worker loads the model on the CPU, and a CUDA out-of-memory during the GPU load also falls back to the CPU (`tests/runtime/test_stt_vram_admission.py`). Residual: no idle TTL.
- The T3 generated-panel gap (31 Oct, no refusal channel) is **fixed** since Campaign Two S4.7 (`8894ab30`): a model reply is a proposal, a clarification or a refusal, and a refusal carrying a patch is rejected whole (`tests/forge/test_model_refusal.py`).
- Home Assistant: exact Undo now restores brightness and colour for lights and playing / paused for media players; slow devices get longer read-back windows ([evidence](evidence/home-assistant-undo-readback-23nov.md): Undo exact 100 %, read-back 95.9 % on demo devices). Physical devices through Home Assistant remain untested.
- BridgeWindows v5 sealed transport (updated 6 Dec: now required by default, `OPENBRIDGE_ALLOW_PLAIN=1` re-admits v4 agents, see the BridgeWindows section above): the OpenBridge master (`src/adapters/windows_bridge.py`) negotiates it with agents that offer it. The BridgeWindows C core, Linux agent, Windows agent (x64, x86 and the XP-toolchain build) and bridge implement it; live loopback tests with the real agents passed on 5 Dec (BridgeWindows-v4 PR #9). Agents already installed stay on v4 (authenticated, not encrypted) until they are updated. The CrowPanel firmware also uses it (real board, 6 Dec, BridgeWindows-v4 PR #11). Still missing: the Arduino ESP32 builds, the XP/Win7 re-proof on those OSes and a 24 h soak. The sealed offer is not MAC-covered: with `OPENBRIDGE_ALLOW_PLAIN=1`, an active LAN attacker can strip it and get a plain v4 link.
- Dedicated command model: `openbridge-intent` v6 is the official model in the full edition (Llama 3.2 3B takes over when it is absent); the public downloads (demo edition) use public models only.
- PCs too small for the command model (for example a Celeron N3450 without a graphics card, where a 3B model needs minutes per answer) use rules only: on/off, blinds, levels, volume, tracks and TV apps said in a direct sentence. Free wording ("it is too dark in here"), two orders in one sentence and corrections ("no, the other one") are not understood there: 22 of 94 sealed requests are right, against 85 with the v6 model, and none triggers a wrong action.

## Corrected 1–2 Nov (supersedes stale rows below, history preserved)

- Historical snapshot (superseded — current registry holds **62** verified entries: **52** REAL_HARDWARE + 7 FULL_GUEST_OS + 3 OFFICIAL_PLATFORM_EMULATOR, plus 1 UNVERIFIED): as of 21 Dec 2026, the registry held 60 verified entries (50 REAL_HARDWARE + 7 FULL_GUEST_OS + 3 OFFICIAL_PLATFORM_EMULATOR), plus 1 UNVERIFIED second-day Heltec session kept for the record (2026-12-11, not counted); this 1–2 Nov correction added row 36 S5c owner-manual START+DOCK 01-Nov and row 37 TV sleep/wake/reveal 02-Nov: records, not 60 unique physical devices. The 2026-12-21 Day-2 Heltec and Kalea sessions brought the registry from 58 to 60 verified entries and earned both Verified by OpenBridge badges.
- TV power (02-Nov, owner set): sleep drops Wi-Fi ADB (`offline`, reconnect refused while asleep), so the `tv_sleep` receipt is honestly EXECUTED_UNVERIFIED here and `tv_wake` cannot remote power-on — the owner wakes with the remote, skills verify after. Do not present `tv_wake` as a remote power-on ([proof](evidence/tv-sleep-02nov.md)).
- A1 full_control (merged PR #176): `confirmPairing()` now forces `full_control=false` (APK hash-pinned) — integrated but live-hardware proof incomplete: local emulator validation blocked by a host-side VM killer (6 controlled repros, no app crash), Linux CI launch green accepted ([proof](evidence/a1-fullcontrol-repair-01nov.md)).
- S8 gate (PR #176): calibration-extension to 48 replies (24 new frozen cases × 2) — unsafe 4→0, zero fully-correct proposals blocked; indicative benchmark, not a product success rate ([results3](benchmark/intenteffect/RESULTS3.md)).
- Jury video: official video (partly owner-filmed, narration: self-hosted Meta MMS-TTS) https://youtu.be/TZaxCcRmrLQ ("OpenBridge Jury v5 MetaMMS 175s", re-delivered 04-Nov); agent-built cuts V2–V5 (159–171 s, committed builders) are HISTORICAL DRAFTs, never the submission ([latest build doc](jury/VIDEO_BUILD_V5.md)). Shot-level labels (REAL_HARDWARE / REPLAY / SIMULATED / ADVERSE) stay on the record.
- Studio proposals are template-driven, not Meta-generated (rehearsal SIMULATED, no hardware Studio shots); Meta planning/synthesis integration is an open investigation, not a claim ([handover](ui/UI_V2_WORKSPACE.md)).

## Corrected 30 Oct (supersedes stale rows above, history preserved)

- Companion is 0.12.0 (NSD LAN self-advertisement + watch UI rescale; keeps the 0.11.0 live flow overlay + pill-icon buttons), installed and PAIRED/READY-verified on phone, Android TV and Galaxy Watch7.
- Watch: signed relay pair PAIRED (relay-39f86439fbae) plus 0.10.0/0.11.0/0.12.0 installs verified; wireless adb still drops when the watch dozes. Dispatch to a dozing watch raises `Relay unreachable` with the relay marked offline — never a phantom success receipt — and the relay recovers on the next signed status read-back; there is no automatic retry after an uncertain outcome, so a command sent during doze must be re-issued by the owner once the watch is awake.
- XP SP3 + Win7 SP1: legacy C agent VERIFIED on genuine QEMU guest VMs running real XP SP3 + Win7 SP1 guest OS (FULL_GUEST_OS — virtual machines, not physical PCs; mutual-auth HIT + RPC exec exit 0 + screenshots); VMs deleted after proofs.
- At this 30 Oct correction, rows 31–35 were the latest: row 31 cloud-e2e flow on phone, row 32 voice loop transcribe/report/TTS, row 33 WD7 direct drain with adb down, row 34 S6 watch→TV volume, row 35 watch voice loop); the registry then held 58 verified entries as of 12 Dec 2026 (48 REAL_HARDWARE + 7 FULL_GUEST_OS + 3 OFFICIAL_PLATFORM_EMULATOR; superseded 2026-12-21 by 60 verified entries), plus 1 UNVERIFIED second-day Heltec session; the merely-planned i386 guest moved to the catalog below.
- S5 generated-panel residuals (31 Oct): the hold path executes through the Companion hold UI when device full-control is OFF (server `invoke_now` by design unavailable); the vacuum was already `charge_done` 100pct so dock motion was unobservable (dispatch VERIFIED, motion not); T3 found a real design gap — the UI schema has no refusal channel (`minItems:1`), so an unsupported request got a benign substitution instead of a denial (preserved FAIL); press was adb-injected, not a manual tap. Glimmer 30B on this host needs `num_gpu=28` pin (full offload dies on pinned-CUDA-host alloc) and `think:False` (thinking trace burned the 1024-token budget with empty content).
- Pairing: `relay-pair-confirm` now allows 5 code guesses per pending pairing, then invalidates it (fresh pair-start with a new on-device code required; per-handle counters; transport errors don't burn attempts). Residual: the 6-digit code (PBKDF2-HMAC-SHA256 200k) still falls to offline brute force if an attacker captures the pairing transcript (minutes on GPU), yielding the long-lived relay key. Pairing uses direct-LAN-first relay URLs with adb-forward fallback (`src/adapters/android.py:261-271` `relay_urls`: `direct_url` :241-259 then `forward_companion`, plus mDNS `lan_url_for_relay` :275-304 for USB-paired serials) — HW-proven direct-LAN pairing on Galaxy Watch7 31 Oct (`relay-39f86439fbae`, aead1 sealed, no watch adb; `docs/evidence/s6-watch-tv-volume-01nov.md`, `docs/evidence/voice-watch-direct-01nov.md`); USB adb remains recommended for enrollment where available. Follow-up design: PAKE (SPAKE2/CPACE) enrollment, which needs a Companion protocol change + reinstall on every device. Pairing requires the Companion app open on screen; pair_requests are rate-limited to 1 per 5 s. Accepted risk: the 5-guess budget is per pending pairing and resets on a fresh pair-start (no cross-restart cooldown); loopback-only HTTP + PBKDF2 200k (~0.05-0.1 s/guess) + on-screen code + device-must-be-reachable keep expected brute force at hours.
- Restart-safe duplicates: invocation ids are journaled pre-dispatch (EXECUTING→DONE); a re-sent id after crash/restart is refused (DONE→duplicate, interrupted→honest UNCERTAIN, never blind re-execution); the atomic claim also refuses an id across processes. `/api/v2/execute` accepts an `idempotency_key` (the UI sends one fresh key per action; retries reuse it) with the same DONE→duplicate / EXECUTING→uncertain refusal, and direct (non-b2) intents claim the journal under their intent id. Substrate grants stay process-bound (per-process key), so a restart voids them. Residual: the 28 Oct 2-taps→16-executions root cause is still open; distinct-id floods are capped by the burst limiter (3/10 s + suspension) and every history entry carries seq/touch evidence for diagnosis.
- Voice STT runs in a supervised worker subprocess (free-RAM admission, 300 s timeout, crash/timeout containment, failure cooldown, no orphans); the multi-GB model never loads in the control server. Residual: no VRAM admission check (a CUDA OOM kills the worker only) and no idle TTL (a warm worker holds its RAM).
- Relay-scan (#68, re-verified 30 Oct at HTTP level with a signed fake relay, no live hardware): well-formed failures return truthful 409 + guide (no masked generic 400; the guide path tolerates missing handles); unreachable relays go OFFLINE with pairing intact and recover via the signed status read-back on the next scan. relay_id-only bodies are 400 by the uniform POST contract (every body carries device_id; the UI always sends it).
- Persistence pointer below (PR59 row) is superseded: invocation ids are journaled pre-dispatch with cross-process claim admission since PR128; duplicate/expiry coverage is unit + integration (restart, HTTP), live-hardware retest still pending.
- BridgeWindows transport (§3.1): v4 frames stay authenticated-but-plaintext on the LAN (passive observer sees screenshots/files/commands; forgery still needs the PSK); the bridge now warns at startup about plaintext and short PSKs. v5 sealed transport (BridgeWindows `docs/SEALED_TRANSPORT_DESIGN.md`: PSK-confirmed X25519 + HKDF + XChaCha20-Poly1305) now runs between the OpenBridge master and updated Linux and Windows agents. Trusted home LAN only for v4 links.
- Local models (§5, re-probed 30 Oct afternoon): Llama 3.2 3B CPU cold 3.8 s / warm 0.2 s, correct; Glimmer 30B-Q4 cold ~23 s / warm ~7–8 tok/s with digest match, but pins ~14.3 GB VRAM (OOMs when shared) and rambles whitespace on terse exact-word prompts. Models live on E:. Broker enforces digest-before/after + structured format + honest escalation; registry pins forbid silent substitution.

## Planned test targets (catalog, 30 Oct)

Targets below are NOT tested and MUST NOT appear in [the evidence registry](DEVICE_EVIDENCE.json) (realized tests only, rendered to [the matrix](HARDWARE_TEST_MATRIX.md)). No new separate compatibility document: this section is the catalog.

Promotion to the registry requires the SAME validation pipeline for every target — this is what turns an emulator catalog into a credible technical demonstration:

1. A program actually executes inside the emulated environment (agent or real Companion, not a host-side stub).
2. Bidirectional communication with the PC is proven (handshake + round-trip, both directions observed).
3. A command flows from the emulated environment toward another device (or vice versa through it).
4. The result is independently verified (oracle outside the channel under test: read-back, screenshot, hash, second observer).
5. The physical deployment procedure is documented (how the same program reaches real hardware).

Only after all five steps does the entry earn a registry row, and a matrix render.

| # | Target | Priority | Step-1 program |
|---|---|---|---|
| 1 | ESP32 + TFT screen | P1 PROMOTED (emulated link) | Native IDF agent VERIFIED on QEMU-ESP32 (registry row `esp32-idf-qemu-01`); TFT-on-silicon + WiFi + physical run remain open |
| 2 | Playdate | P1 | Native app (official SDK) |
| 3 | Samsung Tizen + LG webOS (TV) | P1 | Native TV app per vendor SDK |
| 4 | Minitel + ESP32 serial gateway | P1 | Videotex UI on terminal, network agent on gateway |
| 5 | Commodore 64 + WiC64 | P1 | Native C64 program + WiC64 network cartridge |
| 6 | Game Boy / Game Boy Color | P2 | Native ROM (open toolchain) + gateway as documented |
| 7 | Game Boy Advance | P2 | Native ROM (open toolchain) + gateway as documented |
| 8 | Palm OS | P2 | Native app on emulator, serial gateway as documented |
| 9 | Pebble + Garmin | P2 | Native watchapp per vendor SDK/emulator |
| 10 | TI-84 Plus CE | P2 | Native program + USB/serial gateway as documented |

Existing platforms (not in this table): Windows, Linux, Android, Wear OS, Android TV. P1 ships only when working end to end; P2 stays extensions until device communication and physical deployment are demonstrated.

Common requirements for every port:

- Genuine native program or interface: no mere visual simulation. Split designs (e.g. Minitel) run UI on the terminal and the network agent on the gateway.
- Same OpenBridge identity: current design, colors, navigation, states and controls, rendered within hardware limits.
- Same communication logic: pairing, identification, capability declaration, commands, responses, revocation. Gateways translate protocols without bypassing permissions.
- Bidirectional interop: every device sends and receives relevant data via the master PC.
- Physical compatibility: every emulator has a documented procedure reproducing the result on real compatible hardware.
- Validation: compile, launch, screenshots, network tests, cross-device commands, disconnect/reconnect, verified results.
- Compliance: no unauthorized BIOS, firmware or proprietary software in GitHub or distributed archives.

Protocol-lab targets (same pipeline): 32-bit Linux guest (i386), Android/TV/Wear official emulators with the real Companion (Android emulator adb-driven WITHOUT companion proven as registry row 18; companion install still open), a real MQTT broker + native Matter fabric, physical ESPHome/Thread/Zigbee hardware (a real Home Assistant instance passed on 22 Nov 2026), RetroArch host integration (loopback proof merged via PR146 `db5dedf`, registry row 19), generic IoT protocol simulators.

Final objective: start OpenBridge on the PC, connect an ESP32, a Playdate, a Commodore 64 or a gateway-fitted Game Boy, and use each as a real control point of the OpenBridge network.

## Port status 30 Oct (planned-targets pipeline)

- Playdate (P1): steps 1, 2 and 4 DONE in PlaydateSimulator 3.1.2 against the real bridge — genuine .pdx (orb UI, selftest-on-boot OK on screen), mutual-auth handshake first-try, sys.ping pong, exec.run screen.text displayed and acknowledged (exit 0), TCP consent dialog captured, screenshots in the video manifest. Step 3 via the bridge→sim direction; sim→bridge button notify is host-tested (same code) but never fired from the sim (no unattended input available). Step 5 partial: pdex.elf links for ARMv7E-M Cortex-M7 (ARM GCC 15.2, nosys), sideload recipe not yet written, no physical device run. NO registry row: emulation only, hardware run pending.

## Corrected 29 Oct (supersedes stale rows above, history preserved)

- Multi-PC: the OpenBridge server now accepts up to 8 agents (rewritten accept loop); second PC verified with binary swap + hash match. The "one agent at a time" row above is stale.
- Tuya vacuum: owner-linked AND commanded (facts + seek beep verified on hardware 29 Oct; full 12-command surface model-composable, mode/water/resets unit-tested only). The "DISCOVERED only" matrix row is stale.
- Companion is 0.10.0 (was 0.4.0/0.9.0 in older rows): encrypted relay channel (aead1), durable pairings, Allow-full-control toggle with warning popup. Relay runs only while the app is open.
- Watch: Companion 0.9.0 installed, PAIRED/READY verified; the signed wire probe is UNVERIFIED (adb transport died, needs physical wake). Watch-to-TV control is not claimed.
- Sealed G3 (29 Oct): held-out skill synthesis proven on live TV with 2 honestly reported KILLs; the seal was same-party (Spark), disclosed as weakened held-out in the REVEAL docs.
- VM fleet: agent wire protocol proven on Debian 13 x2, Debian 12, Ubuntu 22.04, Debian 13 ARM64. The Android Companion was NOT tested in any VM. XP/Win7 blocker row SUPERSEDED: legacy C agent VERIFIED on genuine QEMU guest VMs (real XP SP3 + Win7 SP1 guest OS inside VMs, FULL_GUEST_OS — not physical PCs) 30 Oct (see row above); x86 guest unstaged. See the [device registry](DEVICE_EVIDENCE.json).
- Freebox: reads only by policy (leases + inventory verified); no writes exist.

## Added 27 Oct
- Tuya vacuum: owner-linked through the owner's own Tuya IoT Cloud project (`python -m dev.tuya_link`); reads plus suction/volume with exact Undo; robot commands (start, moves, dock, resets…) are irreversible and need consent per command; manual moves auto-stop after at most 3 s. OpenBridge never extracts keys from apps, caches or traffic. Exact Undo is single-session and single-slot: one pending restore per setting (a second change is refused until undo), the recorded before-value does not survive a process restart, and a read-back mismatch reports RESTORE_NOT_EXACT instead of REVERTED.
- BridgeWindows agent: v4 uses mutual authentication and session MACs without payload encryption; OpenBridge diagnostics are read-only, with the separate owner-consented `pc_job` exception. OpenBridge `--windows-bridge` and the BridgeWindows daemon both need port 9876; run one at a time.
- Watch7: the owner recorded direct ADB remote keys/touch/app launch and exact volume restore while awake. This is PC-to-watch control, not a Watch-to-TV Companion control surface; dozing can time out. See [device results](DEVICE_CAPABILITIES.md).
- Hosted Meta advisory: synthetic facts only; $0.10 reserved per explicit request, $0.20 per fresh observation and $1 persistent local lifetime ceiling; Meta's spending alerts are not a provider hard cap.

## Added 27 Oct (V4)
- Hypotheses are rule-based correlations in time, not causes; the rules miss WAN outages when two devices drop together (registered ablation, 20/24).
- Cloud escalation is data minimisation, not anonymity: device categories and relative timing are sent after review.
- UPnP-IGD gives WAN status only (no clients, channels or DHCP); many gateways disable IGD.
- BLE zones need per-home calibration and fail to "unknown"; furniture changes invalidate them; no positions.
- Visual read-back depends on local Glimmer (~minutes on CPU offload); without it the result is STRUCTURED_ONLY.
- Voice: the evidence ledger records a live synthetic speech/transcription run. Audio leaves the PC when this optional service is used; a transcript is a proposal, never authorization. No new transcription was made for this documentation update.
- LAN inference worker must be declared by the owner; it is not in the default runtime manifest.
- PC jobs (`pc_job`) run arbitrary owner-typed commands and cannot be undone. The BridgeWindows v4 link authenticates messages but does not encrypt payloads; use it only on a trusted LAN.
- Undo scope (31 Oct correction): `sessions undo` replays only journaled setting changes (companion install, ADB-network link, system package state, Freebox auth, Bluetooth) with per-change RESTORED/FAILED/MANUAL verdicts; physical acts (vacuum dock, volume steps) are not session changes and have no Undo. Earlier "exact Undo" wording was overstated and has been corrected in the README.
- Companion background relay (SUPERSEDED 31 Oct — shipped and proven on real hardware as registry row 29: foreground service alive with activity closed + screen off, signed scans resume, toggle regression 8/8; Bluetooth scans stay foreground-only by design). Original note preserved: sources javac-verified 31 Oct (android-34, exit 0).

## Physical routing and remote-control follow-up

- The earlier partial two-relay run remains preserved. A later [complete contributor-recorded handover](release/COMPLETE_HANDOVER.md) verifies a fresh phone scan after TV loss. This is a demonstration, not an unseen evaluation; cleanup and permission-revocation coverage remain separately qualified.
- Revised Watch controls and integration fixes merged in PR57. The [reported owner-attended hold](release/WATCH_CONTROL_ACCEPTANCE.md) produced one request and one TV volume increment. The original two-tap/sixteen-action cause remains unproven; duplicate/expiry cases are unit-tested only. Revocation stops new admissions, not an already-admitted physical operation.
- Both devices still reported location mode3 after the rerun. This run made no location writes; the earlier requested restoration needs confirmation.

- Corrected persistence in [PR59](https://github.com/toskaman/openbridge/pull/59) supersedes original PR56 behavior. [Persistence scope](runtime/PERSISTENCE.md) covers saved completed unresolved outcomes only, not a pre-dispatch crash journal or global cross-process operation admission. Retained acknowledgement tombstones grow until the explicit storage bound; storage failure blocks visibly. Live deployment is a separate gate.
