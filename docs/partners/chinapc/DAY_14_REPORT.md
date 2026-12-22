# ChinaPC W6: Day 14 report

> **Status: in progress — rewritten on the real deployment (2026-12-21).** The W6 was **not** reinstalled with
> Home Assistant OS: it stays on Windows 10 as the bench host running OpenBridge (the role it now fills as the
> only OpenBridge server). The original four-phase plan assumed HAOS/ZHA; that deviation is recorded phase by
> phase below instead of being silently skipped. Cells say "not run" until the phase has been executed on the
> real W6 and measured; nothing is filled from emulators or estimates. Runner files: `artifacts/partners/chinapc/`
> and the session logs quoted inline.

Partner: [ChinaPC](../CHINAPC.md) · Plan: [issue #243](https://github.com/toskaman/openbridge/issues/243) ·
How it was run: [W6 reproducibility guide](W6_REPRODUCIBILITY.md)

## Setup

| Item | Value |
|---|---|
| Hardware received | Yes (kit on hand; W6 `DESKTOP-MO9NGSS` observed on Windows 10 on 2026-12-20 and 2026-12-21) |
| W6 BIOS version, *Restore on AC Power Loss* path | `American Megatrends Inc. HL0201` (`2026-09-14`); *Restore on AC Power Loss → Power On* setting and screen photo still pending physically |
| Network / DHCP reservation | Static DHCP reservation active on router (Freebox OS, label `ChinaPC-W6`, host `DESKTOP-MO9NGSS`, stable LAN IP reserved) |
| Home Assistant OS / Core version | not installed — deviation by design: the W6 runs Windows 10 + OpenBridge as the production test-bench server (see Phase 1) |
| ZBDongle-E firmware (before / after, tool) | Coordinator reported by Zigbee2MQTT: EmberZNet `7.4.4 [GA]`, EZSP 13 (bridge topic `zigbee2mqtt/bridge/info`, probed 2026-12-21) |
| Zigbee2MQTT and Mosquitto versions | Zigbee2MQTT `2.14.4` (probed 2026-12-21); Mosquitto local on the W6, version not recorded |
| Door sensor and smart plug (models) | Joined on Zigbee2MQTT: SONOFF SNZB-04P door sensor (`0xbc932afffe7463a8`), SONOFF SNZB-03P motion sensor (`0xf044d3fffe1191e7`). **Smart plug: none on the bench** (the Phase 2 toggle protocol needs one, or the door sensor exercised by hand) |
| Zigbee channel (ZHA / Zigbee2MQTT) and local Wi-Fi channels | not recorded (channel from the ZBDongle-E default set; read it from `bridge/info` config at run time) |
| Coordinator serial path (`/dev/serial/by-id/...`) and USB port | Windows deployment: `Silicon Labs CP210x USB to UART Bridge (COM3)`, `VID_10C4&PID_EA60`, `Status: OK`, plugged directly into the W6 (documented deviation vs. recommended USB 2.0 extension cable for 2.4 GHz interference mitigation) |
| Availability settings (Z2M passive/active, ZHA battery timeout) | not run |
| OpenBridge version (commit) | Bench host hardened 2026-12-20 (auto-start/auto-recovery, automatic fabric discovery after boot). Fabric snapshot 2026-12-21: 14 devices (AirGradient ONE `I-9PSL`, `Lumière Salon`, Freebox, TVs, phones, BLE advertisers). Server listens on loopback `127.0.0.1:18765` |
| Ports observed 2026-12-21 | `18765` OpenBridge LISTENING; `1883` Mosquitto LISTENING on **127.0.0.1 only** (LAN clients cannot subscribe — security by design, but it means Z2M consumers must run on the W6 itself); `8123` (Home Assistant) absent |
| Runner self-test (`SIMULATED` — not a W6 result) | `pytest tests/unit/test_w6_eval_emulated.py tests/unit/test_partner_commitments.py -q` → `61 passed` (2026-12-20, `SIMULATED`); partner suites `180 passed, 284 subtests` (2026-12-21, emulator scope) |

## Results

| Phase | What passes | Result | Evidence |
|---|---|---|---|
| 1. ZHA | 10 door openings: plug on, read back, lamp seen on | **not run — deviation**: HAOS/ZHA was not installed; the W6 keeps Windows 10 + OpenBridge. Running Phase 1 as written would require wiping the production bench server | — |
| 2. Zigbee2MQTT | same 10, plug read back on Zigbee2MQTT's topic | **partial**: stack proven live on Windows 2026-12-21 (bridge `online`, coordinator EmberZNet 7.4.4, SNZB-03P + SNZB-04P joined). The 10-toggle latency protocol is **not run**: no smart plug on the bench, and both joined devices are sleepy battery sensors (`last_seen` empty at probe time). Ready-to-run script and manual variant (door sensor ×10 by hand) are in the handover pack | bridge/info + bridge/devices retained topics, probed 2026-12-21 |
| 1 vs 2 | latency p50 / p95 / max, success rate, firmware | not run (no HAOS side to compare) | — |
| 3. Power loss | auto-boot, dongle back, automation fires again, with nobody touching anything | **not run as a timed mains-pull protocol**. Service-level auto-start/auto-recovery was hardened 2026-12-20 and the host survived reboots during the bench work; the BIOS *Restore on AC Power Loss* setting and its screen photo are still pending physically | setup table above |
| 4. OpenBridge | refused without consent, change + read-back, exact Undo, safety refusal | **scripted, execution pending**: the protocol (Executor on the W6 against the AirGradient ONE: `airgradient_one_setting` without consent → `BLOCKED/CONSENT_REQUIRED` before anything is sent; with consent → VERIFIED change with raw `/config` read-back; `airgradient_one_undo` → exact restore; unknown primitive + invalid value → `BLOCKED`) is written and ready. Its 2026-12-21 execution was stopped by the PC2 bridge-agent wedge below; it runs unchanged after the agent restart | executor script in the handover pack (`phase4_executor_pc2.py`) |

## ZHA vs Zigbee2MQTT

| | ZHA | Zigbee2MQTT |
|---|---|---|
| Verified / trials | not run (HAOS not installed — deviation) | stack live on Windows; trials pending plug/door exercise |
| Latency p50 / p95 / max (ms) | — | not run |
| Failures | — | none observed at bridge level on 2026-12-21 (`bridge/state: online`) |
| Coordinator firmware | — | EmberZNet 7.4.4 [GA], EZSP 13 |

## What went wrong

- **2026-12-21 — PC2 bridge-agent wedge during Phase 4 prep.** A full-defaults fabric discovery on the W6
  wedged the Windows bridge agent's exec worker (the known foreground BLE-scan hang pattern: even `sys.ping`
  timed out afterwards). Recovery is the documented one: restart `agent.exe` on the W6. Lesson adopted for the
  remaining runs: discovery on the W6 runs with explicit bounded providers (no BLE foreground scan), and
  long scans write to files instead of blocking exec.
- **Broker loopback-only (found by probe).** Mosquitto binds `127.0.0.1:1883`; external subscribers time out.
  Correct for safety, but any Phase 2 measurement must execute on the W6 itself.
- Nothing else failed: Zigbee2MQTT bridge stayed `online`; the door/motion sensors are joined but sleepy, so
  `last_seen` was empty at probe time — battery end devices report on event, which the manual variant absorbs.

## For ChinaPC

Findings that would help W6 owners (BIOS defaults, USB placement, cooling, documentation):

- The W6 comfortably runs the full server stack on Windows 10 (OpenBridge + Zigbee2MQTT + Mosquitto) with the
  ZBDongle-E on a direct USB port; coordinator firmware 7.4.4 [GA] works with the current Zigbee2MQTT `ember`
  driver without flashing.
- Two operational notes for W6-as-server owners: keep the MQTT broker loopback-only if consumers are local
  (it is the safe default we ship), and never run unbounded BLE scans in a blocking exec path (see above) —
  bounded, file-output scans only.
- Pending physically: the BIOS *Restore on AC Power Loss* photo (Phase 3 cannot close without it), and a
  smart plug on the bench for the Phase 2 toggle count. Both are listed in the owner handover pack.
