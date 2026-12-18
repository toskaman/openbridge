# ChinaPC W6: Day 30 report

> **Status: partial hardware received (W6 + ZBDongle-E received and verified on Windows 10 host, 2026-12-18); door sensor, smart plug, and HA OS bench (`issue #243`) pending.** This is the template. Every HA OS bench cell stays "not run" until filled in thirty days after the
> HA OS bench starts, from runs on the real W6 only, each with its file from `artifacts/partners/chinapc/`.

Partner: [ChinaPC](../CHINAPC.md) · Plan: [issue #243](https://github.com/toskaman/openbridge/issues/243) ·
First results: [Day 14 report](DAY_14_REPORT.md)

## Thirty days on the bench

| Item | Value |
|---|---|
| Days in service | not run |
| Stack in use (ZHA or Zigbee2MQTT) and why | not run |
| Unplanned reboots or freezes | not run |
| Automation `door → plug`: openings, plug on, misses | not run |
| Power cuts (planned / unplanned), auto-boot each time | not run |
| Recorded cuts in total (bench target 20) | not run |
| Soak samples and API availability | not run |
| Door battery at start and end | not run |
| CPU temperature range, if a sensor is configured | not run |
| ZBDongle-E lost after a reboot | not run |
| Home Assistant / Zigbee2MQTT / firmware updates during the period | not run |

## OpenBridge on the W6

| Check | Result | Evidence |
|---|---|---|
| Phase 4 repeated on the final setup | not run | |
| Home Assistant soak (`python -m src.cli ha soak --entity switch.<plug> --consent ALLOW`) | not run | |
| Exact Undo rate | not run | |
| Safety refusals held | not run | |

## Verdict

Written only from the tables above, once they are filled in. Not written yet.

## For ChinaPC

What we would change on the W6 or its documentation for Home Assistant users, and what worked well. Not written yet.
