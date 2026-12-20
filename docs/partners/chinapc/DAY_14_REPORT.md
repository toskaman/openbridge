# ChinaPC W6: Day 14 report

> **Status: planned / bench setup in progress (pending Home Assistant OS install).** This is the template. Every result
> cell says "not run" until the phase has been run on the real W6; then it holds the measured value and a link to the
> runner's file in `artifacts/partners/chinapc/`. Nothing in Results is filled in from emulators or estimates.

Partner: [ChinaPC](../CHINAPC.md) · Plan: [issue #243](https://github.com/toskaman/openbridge/issues/243) ·
How it was run: [W6 reproducibility guide](W6_REPRODUCIBILITY.md)

## Setup

| Item | Value |
|---|---|
| Hardware received | Yes (kit on hand; W6 `DESKTOP-MO9NGSS` observed on Windows 10 on 2026-12-20, ports `8123` and `1883` closed — Home Assistant OS not yet installed) |
| W6 BIOS version, *Restore on AC Power Loss* path | `American Megatrends Inc. HL0201` (`2026-09-14`); *Restore on AC Power Loss → Power On* setting and screen photo still pending physically |
| Network / DHCP reservation | Static DHCP reservation active on router (Freebox OS, label `ChinaPC-W6`, host `DESKTOP-MO9NGSS`, stable LAN IP reserved) |
| Home Assistant OS / Core version | not run (W6 still on Windows 10; HAOS not yet installed) |
| ZBDongle-E firmware (before / after, tool) | not run |
| Zigbee2MQTT and Mosquitto versions | not run |
| Door sensor and smart plug (models) | not run |
| Zigbee channel (ZHA / Zigbee2MQTT) and local Wi-Fi channels | not run |
| Coordinator serial path (`/dev/serial/by-id/...`) and USB port | Linux `/dev/serial/by-id/...` not run (HAOS not yet installed). Observed on Windows 10 (2026-12-20): `Silicon Labs CP210x USB to UART Bridge (COM3)`, `VID_10C4&PID_EA60`, `Status: OK`, plugged directly into the W6 (documented deviation vs. recommended USB 2.0 extension cable for 2.4 GHz interference mitigation) |
| Availability settings (Z2M passive/active, ZHA battery timeout) | not run |
| OpenBridge version (commit) | not run (bench host hardened 2026-12-20: auto-start/auto-recovery with no 72h cap, restart on failure, automatic fabric discovery after boot -> `graph_ready: true`, 24 LAN devices detected) |
| Runner self-test (`SIMULATED` — not a W6 result) | `pytest tests/unit/test_w6_eval_emulated.py tests/unit/test_partner_commitments.py -q` -> `61 passed, 95 subtests passed` (2026-12-20, `SIMULATED`) |

## Results

| Phase | What passes | Result | Evidence |
|---|---|---|---|
| 1. ZHA | 10 door openings: plug on, read back, lamp seen on | not run | |
| 2. Zigbee2MQTT | same 10, plug read back on Zigbee2MQTT's topic | not run | |
| 1 vs 2 | latency p50 / p95 / max, success rate, firmware | not run | |
| 3. Power loss | auto-boot, dongle back, automation fires again, with nobody touching anything | not run | |
| 4. OpenBridge | refused without consent, change + read-back, exact Undo, safety refusal | not run | |

## ZHA vs Zigbee2MQTT

| | ZHA | Zigbee2MQTT |
|---|---|---|
| Verified / trials | not run | not run |
| Latency p50 / p95 / max (ms) | not run | not run |
| Failures | not run | not run |
| Coordinator firmware | not run | not run |

## What went wrong

Nothing run yet. Every failure, retry and workaround goes here, as it happened.

## For ChinaPC

Findings that would help W6 owners (BIOS defaults, USB placement, cooling, documentation). Not written yet.
