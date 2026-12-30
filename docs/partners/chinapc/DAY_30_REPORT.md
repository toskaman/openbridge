# ChinaPC W6: Day 30 report

> **Status: in progress — hardware received, in service.** The W6 is on the bench and running as the
> OpenBridge test-bench server (Windows 10 + OpenBridge + Zigbee2MQTT); since 2026-12-30 it also runs Home Assistant OS in a virtual machine, without any Zigbee device yet. This report
> closes at 30 days of service with the measurements below filled from runs on the
> real W6 only (each with its runner file). Until then cells say "not run" — nothing is estimated.

Partner: [ChinaPC](../CHINAPC.md) · Plan: [issue #243](https://github.com/toskaman/openbridge/issues/243) ·
First results: [Day 14 report](DAY_14_REPORT.md)

Deviation carried over from Day 14: the stack in service is **Zigbee2MQTT on Windows**, not Home Assistant OS
(the W6 was kept on Windows 10 as the OpenBridge server). Rows that assumed HAOS are marked as such instead of
being silently dropped.

## Thirty days on the bench

| Item | Value |
|---|---|
| Days in service | Counted from the first W6 audit, 2026-12-16, because the arrival day was not recorded; not closed yet |
| Stack in use (ZHA or Zigbee2MQTT) and why | Zigbee2MQTT 2.14.4 on Windows 10 (W6 kept as OpenBridge server; Home Assistant OS added in a virtual machine on 2026-12-30, [record](../../evidence/chinapc-haos-vm-30dec.md)) |
| Unplanned reboots or freezes | none attributed to the W6 host during the December bench sessions; the 2026-12-21 freeze was the *bridge agent process*, not the host (Day 14, "What went wrong") |
| Automation `door → plug`: openings, plug on, misses | not run (smart plug received but no run with it recorded; door sensor SNZB-04P joined and reporting on event) |
| Power cuts (planned / unplanned), auto-boot each time | not run as a timed protocol; BIOS *Restore on AC Power Loss* setting + photo still pending physically |
| Recorded cuts in total (bench target 20) | 0 recorded |
| Soak samples and API availability | server up across the December sessions (fabric snapshot served 2026-12-21); counted soak not started |
| Door battery at start and end | at start: reported by the joined SNZB-04P on its next event, recorded then |
| CPU temperature range, if a sensor is configured | not configured |
| ZBDongle-E lost after a reboot | not observed (coordinator enumerated COM3 OK and Z2M bridge `online` on 2026-12-21) |
| Home Assistant / Zigbee2MQTT / firmware updates during the period | Home Assistant OS 18.4 with Core 2026.12.4 installed 2026-12-30 in a virtual machine, no update since; Z2M 2.14.4 and coordinator EmberZNet 7.4.4 [GA] as probed 2026-12-21 |

## OpenBridge on the W6

| Check | Result | Evidence |
|---|---|---|
| Phase 4 repeated on the final setup | Run twice on 2026-12-21 against the AirGradient ONE (consent refusal, change + read-back, exact Undo, safety refusals); not run through Home Assistant with the plug | [evidence](../../evidence/airgradient-phase4-21dec.md) |
| Home Assistant soak (`python -m src.cli ha soak --entity switch.<plug> --consent ALLOW`) | not run — Home Assistant OS has been installed since 2026-12-30 with the plug joined; the soak itself is not started. The Phase 2 run passed that day ([evidence](../../evidence/chinapc-phase2-30dec.md)) | — |
| Exact Undo rate | 2 of 2 on the AirGradient ONE (2026-12-21); no Home Assistant figure | [evidence](../../evidence/airgradient-phase4-21dec.md) |
| Safety refusals held | 6 of 6 in the same two runs (2 without consent, 2 unknown primitives, 2 invalid values); no Home Assistant figure | [evidence](../../evidence/airgradient-phase4-21dec.md) |

## Verdict

Written only from the tables above, once they are filled in. Interim verdict from Day 14 evidence: the W6 is a
viable always-on OpenBridge+Zigbee2MQTT server on Windows 10 as shipped (coordinator firmware current, no
reflash needed); the remaining Day-30 unknowns are the timed power-loss protocol and the counted toggle runs,
neither of them blocked by the hardware.

## For ChinaPC

What we would change on the W6 or its documentation for Home Assistant users, and what worked well:

- Worked well out of the box: EmberZNet 7.4.4 coordinator + Zigbee2MQTT 2.14.4 on Windows, DHCP reservation
  by hostname, headless-friendly service layout.
- Documentation gaps found while reproducing: the BIOS *Restore on AC Power Loss* path on this unit still
  needs its screen photo (menu name varies by BIOS build — owners should photograph it once); the direct
  (non-extension) dongle placement worked here, but the USB-3 interference caveat in the guide stands for
  dense RF environments.
- Final W6-owner recommendations land here at day 30, from the filled tables above.
