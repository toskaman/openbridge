# ChinaPC W6: Day 14 report

> **Status: partial hardware received (W6 + ZBDongle-E received and verified on Windows 10 host, 2026-12-18); door sensor, smart plug, and HA OS bench (`issue #243`) pending.** This is the template. Every HA OS bench cell stays "not run" until the phase has
> been run on the real W6; then it holds the measured value and a link to the runner's file in
> `artifacts/partners/chinapc/`. Nothing is filled in from emulators or estimates.

Partner: [ChinaPC](../CHINAPC.md) · Plan: [issue #243](https://github.com/toskaman/openbridge/issues/243) ·
How it was run: [W6 reproducibility guide](W6_REPRODUCIBILITY.md)

## Setup

| Item | Value |
|---|---|
| Hardware received | W6 + ZBDongle-E received and verified on Windows 10 host (2026-12-18); door sensor + smart plug / HA OS bench (`issue #243`) pending |
| W6 BIOS version, *Restore on AC Power Loss* path | `American Megatrends Inc. HL0201` (`2026-09-14`); *Restore on AC Power Loss → Power On* setting and screen photo still pending physically |
| Network / DHCP reservation | Static DHCP reservation active on router (Freebox OS, label `ChinaPC-W6`, host `DESKTOP-MO9NGSS`, stable LAN IP reserved) |
| Home Assistant OS / Core version | not run |
| ZBDongle-E firmware (before / after, tool) | initial check on Windows 10 Pro 22H2 (2026-12-18, CP2102N `10c4:ea60`, direct serial probe on `COM3`, `rtscts` off): `EmberZNet 7.4.4.0` / `EZSP v13` / `Gecko Bootloader v2.04.02` (latest official ITEAD `v7.4.4`, no flash needed); not yet re-verified under HA OS |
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
