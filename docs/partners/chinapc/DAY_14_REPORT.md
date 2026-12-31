# ChinaPC W6: Day 14 report

> **Status on day 14 (2026-12-30, counted from the first W6 audit on 2026-12-16): phases 1, 2 and 4 pass.
> Phase 3 (mains power cut) passed one day later, on 2026-12-31.** The W6 was **not** reinstalled with
> Home Assistant OS: it stays on Windows 10 as the bench host running OpenBridge (the role it now fills as the
> only OpenBridge server). Phases 1, 2 and 4 ran with Home Assistant OS in a virtual machine on it, phase 3 with
> Home Assistant OS started directly from a USB drive. The original four-phase plan assumed HAOS/ZHA; that deviation is recorded phase by
> phase below instead of being silently skipped. Cells say "not run" until the phase has been executed on the
> real W6 and measured; nothing is filled from emulators or estimates. Runner files: `artifacts/partners/chinapc/`
> and the session logs quoted inline.

Partner: [ChinaPC](../CHINAPC.md) · Plan: [issue #243](https://github.com/toskaman/openbridge/issues/243) ·
How it was run: [W6 reproducibility guide](W6_REPRODUCIBILITY.md)

## In short, on day 14

| Phase | Result |
|---|---|
| 1. ZHA, 10 door openings | **PASS**, 10 of 10, 112 to 405 ms ([phase 1 evidence](../../evidence/chinapc-phase1-30dec.md)) |
| 2. Zigbee2MQTT, 10 door openings | **PASS** on the third run: 10 of 10, 48 to 59 ms. The first two runs failed because of OpenBridge's test tool ([phase 2 evidence](../../evidence/chinapc-phase2-30dec.md)) |
| 3. Mains power cut (2026-12-31) | **PASS**, 3 real cuts of 3, door trial at 58, 74 and 76 ms. After the second cut, the W6 started only at the second plug-in ([phase 3 evidence](../../evidence/chinapc-phase3-31dec.md)) |
| 4. OpenBridge through Home Assistant | **PASS**, 2 runs of 2 ([phase 4 evidence](../../evidence/chinapc-phase4-30dec.md)) |

No fault of the W6, the ZBDongle-E or the Zigbee devices was found in phases 1, 2 and 4. In phase 3, the plug-in
that did not start the W6 has no known cause.

## Setup

| Item | Value |
|---|---|
| Hardware received | Yes, the complete kit, smart plug included (owner-confirmed 2026-12-28). Shipped 2026-12-11; the exact arrival day was not recorded, so no day 0 is claimed. First W6 audit: 2026-12-16 ([report](windows10/W6_WINDOWS10_REPORT.md)) |
| W6 BIOS version, start after a power cut | `American Megatrends Inc. HL0201` (`2026-09-14`). Path: *Boot > State After G3*, set to `S0 State` (on) on 2026-12-31; the value before was not recorded ([photo](../../evidence/chinapc-phase3-31dec.md#bios-setting)) |
| Network / DHCP reservation | Static DHCP reservation active on router (Freebox OS, label `ChinaPC-W6`, host `DESKTOP-MO9NGSS`, stable LAN IP reserved) |
| Home Assistant OS / Core version | Since 2026-12-30, Home Assistant OS 18.4 in a VirtualBox virtual machine, accepted by ChinaPC for the first functional tests; Windows 10 stays the host ([record](../../evidence/chinapc-haos-vm-30dec.md)). Core 2026.12.4 |
| ZBDongle-E firmware (before / after, tool) | Coordinator reported by Zigbee2MQTT: EmberZNet `7.4.4 [GA]`, EZSP 13 (bridge topic `zigbee2mqtt/bridge/info`, probed 2026-12-21) |
| Zigbee2MQTT and Mosquitto versions | Zigbee2MQTT `2.14.4` (probed 2026-12-21); Mosquitto `2.1.4` on the W6 (read 2026-12-31) |
| Door sensor and smart plug (models) | Joined on Zigbee2MQTT: SONOFF SNZB-04P door sensor (`0xbc932afffe7463a8`), SONOFF SNZB-03P motion sensor (`0xf044d3fffe1191e7`). Smart plug: SONOFF S60ZBTPF (`0xa4c1380e3642ffff`), joined 2026-12-30 |
| Zigbee channel (ZHA / Zigbee2MQTT) and local Wi-Fi channels | Channel 25 with both: ZHA reused the Zigbee2MQTT network settings. Strongest 2.4 GHz Wi-Fi networks seen from the W6 on 2026-12-31: channels 1 (91 %) and 11 (66 %), weaker ones on 6. The W6 itself uses Ethernet |
| Coordinator serial path (`/dev/serial/by-id/...`) and USB port | Windows deployment: `Silicon Labs CP210x USB to UART Bridge (COM3)`, `VID_10C4&PID_EA60`, `Status: OK`, plugged directly into the W6 (documented deviation vs. recommended USB 2.0 extension cable for 2.4 GHz interference mitigation) |
| Availability settings (Z2M passive/active, ZHA battery timeout) | not run |
| OpenBridge version (commit) | Bench host hardened 2026-12-20 (auto-start/auto-recovery, automatic fabric discovery after boot). Fabric snapshot 2026-12-21: 14 devices (AirGradient ONE `I-9PSL`, `Lumière Salon`, Freebox, TVs, phones, BLE advertisers). Server listens on loopback `127.0.0.1:18765` |
| Ports | `18765` OpenBridge on loopback; `1883` Mosquitto: loopback only at the first 2026-12-21 probe, with an authenticated LAN listener (per-user login and access list) since 2026-12-22; `8123` (Home Assistant) absent. Since 2026-12-30, Home Assistant answers on loopback only, `127.0.0.1:80` |
| Runner self-test (`SIMULATED` — not a W6 result) | `pytest tests/unit/test_w6_eval_emulated.py tests/unit/test_partner_commitments.py -q` → `61 passed` (2026-12-20, `SIMULATED`); partner suites `180 passed, 284 subtests` (2026-12-21, emulator scope) |

## Results

| Phase | What passes | Result | Evidence |
|---|---|---|---|
| 1. ZHA | 10 door openings: plug on, read back, lamp seen on | **PASS, 2026-12-30**: 10 of 10 verified, in the virtual machine, with the dongle passed to it. Lamp not recorded at each opening | [phase 1 evidence](../../evidence/chinapc-phase1-30dec.md) |
| 2. Zigbee2MQTT | same 10, plug read back on Zigbee2MQTT's topic | **PASS on the third run, 2026-12-30**: 10 of 10 verified. The two earlier runs that day count as FAIL (5 of 10 and 9 of 10): the plug switched on every time, but OpenBridge's own runner missed the read-back, since fixed. The lamp prompt was not used; the person at the door confirmed afterwards that the lamp lit correctly | [evidence](../../evidence/chinapc-phase2-30dec.md) |
| 1 vs 2 | latency p50 / p95 / max, success rate, firmware | p50 / p95 / max: 152 / 405 / 405 ms with ZHA, 52 / 59 / 59 ms with Zigbee2MQTT; 10 of 10 for both; same firmware. The official `compare` refuses the pair because the entity names differ | [phase 1 evidence](../../evidence/chinapc-phase1-30dec.md) |
| 3. Power loss | auto-boot, dongle back, automation fires again, with nobody touching anything | **PASS, 3 cuts of 3, 2026-12-31**, Home Assistant OS 18.4 on a USB drive. Home Assistant answered 415, 515 and 524 s after the network came back, the Zigbee2MQTT bridge after 502, 546 and 577 s, the door sensor and plug after 557, 633 and 667 s. All seven official checks true each time. Reservation: at cut 2 the W6 was plugged in twice before it started | [phase 3 evidence](../../evidence/chinapc-phase3-31dec.md) |
| 4. OpenBridge | refused without consent, change + read-back, exact Undo, safety refusal | **PASS, 2 runs of 2, 2026-12-30**, on the real plug through Home Assistant: `BLOCKED` without consent, change `VERIFIED` on Zigbee2MQTT's topic, Undo exact, `unlock` `BLOCKED`. Under Zigbee2MQTT only, not under ZHA. The same checks had passed twice on 2026-12-21 against the AirGradient ONE ([evidence](../../evidence/airgradient-phase4-21dec.md)) | [phase 4 evidence](../../evidence/chinapc-phase4-30dec.md) |

## ZHA vs Zigbee2MQTT

| | ZHA | Zigbee2MQTT |
|---|---|---|
| Verified / trials | 10 / 10 | 10 / 10 (third run; earlier runs 5 / 10 and 9 / 10) |
| Latency p50 / p95 / max (ms) | 152 / 405 / 405 | 52 / 59 / 59 |
| Failures | none | none on the third run; 5 and 1 `READBACK_MISMATCH` on the first two, caused by the runner |
| Coordinator firmware | same dongle, not reflashed | EmberZNet 7.4.4 [GA], EZSP 13 |

## What went wrong

- **2026-12-31 — phase 3, three incidents in three cuts.** The W6 did not start at the first plug-in after cut 2. Home
  Assistant started the automation once on an old "door open" state after cut 1. Zigbee2MQTT lost the dongle after cut 3
  and was running again in under two minutes without help ([evidence](../../evidence/chinapc-phase3-31dec.md#what-went-wrong)).
- **2026-12-30 — after an abrupt stop of the virtual machine, the first door opening was missed.** Home Assistant still
  showed the door as open. Closing the door corrected it and the next opening worked. An earlier stop did not count: our
  own setup command had been cut short and ZHA had not been saved ([evidence](../../evidence/chinapc-phase1-30dec.md)).
- **2026-12-30 — two phase 2 runs lost to our own runner.** The OpenBridge MQTT client let the broker close a busy link,
  and the runner subscribed to the plug too late. Both are fixed and the failed runs stay published ([evidence](../../evidence/chinapc-phase2-30dec.md)).
- **2026-12-21 — PC2 bridge-agent wedge during Phase 4 prep.** A full-defaults fabric discovery on the W6
  wedged the Windows bridge agent's exec worker (the known foreground BLE-scan hang pattern: even `sys.ping`
  timed out afterwards). Recovery is the documented one: restart `agent.exe` on the W6. It no longer blocks
  anything: Phase 4 ran twice that same evening (20:12 and 20:16 UTC). Lesson adopted for the remaining runs: discovery on the W6 runs with explicit bounded providers (no BLE foreground scan), and
  long scans write to files instead of blocking exec.
- **Broker first loopback-only (found by probe).** Mosquitto was bound to `127.0.0.1:1883` and external subscribers
  timed out. Since 2026-12-22 it also has a LAN listener that requires a login and applies an access list.
- Nothing else failed: Zigbee2MQTT bridge stayed `online`; the door/motion sensors are joined but sleepy, so
  `last_seen` was empty at probe time — battery end devices report on event, which the manual variant absorbs.

## For ChinaPC

Findings that would help W6 owners (BIOS defaults, USB placement, cooling, documentation):

- The W6 comfortably runs the full server stack on Windows 10 (OpenBridge + Zigbee2MQTT + Mosquitto) with the
  ZBDongle-E on a direct USB port; coordinator firmware 7.4.4 [GA] works with the current Zigbee2MQTT `ember`
  driver without flashing.
- Two operational notes for W6-as-server owners: keep the MQTT broker loopback-only if consumers are local, and
  require a login and an access list as soon as it listens on the LAN; never run unbounded BLE scans in a blocking exec path (see above) —
  bounded, file-output scans only.
- The start after a power cut is under *Boot > State After G3*, a name few owners will look for. Naming it in the W6
  documentation, or shipping units for Home Assistant with `S0 State`, would help ([photo](../../evidence/chinapc-phase3-31dec.md#bios-setting)).
- After one cut out of three, the W6 did not start when it was plugged in again, only at the second try. We cannot say
  whether the plug or the W6 was the cause; a check on another unit would help.
