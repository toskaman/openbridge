# ChinaPC W6: Day 30 report

> **Status: in progress — hardware received, in service.** The W6 is on the bench and running as the
> OpenBridge test-bench server (Windows 10 + OpenBridge + Zigbee2MQTT); since 2026-12-30 it also runs Home Assistant OS in a virtual machine, linked to Zigbee2MQTT. This report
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
| Days in service | 14 on 2026-12-30, counted from the first W6 audit, 2026-12-16, because the arrival day was not recorded. Day 30 is 2027-01-15; not closed before. These are calendar days: the W6 was off or asleep from 2026-12-26, about 00:53, to 2026-12-29, 13:00 (stopped by the owner, see the reboots row) |
| Stack in use (ZHA or Zigbee2MQTT) and why | Zigbee2MQTT 2.14.4 on Windows 10 (W6 kept as OpenBridge server; Home Assistant OS added in a virtual machine on 2026-12-30, [record](../../evidence/chinapc-haos-vm-30dec.md)) |
| Unplanned reboots or freezes | none attributed to the W6 host up to 2026-12-31. The Windows log shows three abrupt stops (event 41, no blue screen code): last activity 12-20 11:14, 12-21 11:12 and 12-26 00:53, restarts 12-20 11:51, 12-21 11:49 and 12-29 13:00, Paris time. The owner confirmed on 2026-12-31 that they caused all three by hand. The 2026-12-21 freeze was the *bridge agent process*, not the host (Day 14, "What went wrong") |
| Automation `door → plug`: openings, plug on, misses | 2026-12-30: Zigbee2MQTT, 30 counted openings, plug on 30 times, no miss; 24 of 30 confirmed by the independent read-back ([phase 2 evidence](../../evidence/chinapc-phase2-30dec.md)). ZHA, 10 of 10, then after an abrupt stop of the virtual machine 1 opening missed and 1 verified ([phase 1 evidence](../../evidence/chinapc-phase1-30dec.md)). The automation was then turned off at the owner's request, so no count builds up after that day |
| Power cuts (planned / unplanned), auto-boot each time | 3 planned cuts on 2026-12-31, with Home Assistant OS on a USB drive: the W6 started without its button 3 times of 3, once only at the second plug-in ([phase 3 evidence](../../evidence/chinapc-phase3-31dec.md)). The three owner stops above are not counted: how the W6 was stopped and started again was not recorded, so they prove nothing about automatic start |
| Recorded cuts in total (bench target 20) | 3 recorded, all on 2026-12-31 |
| Soak samples and API availability | Started on 2026-12-30, one read-only sample every 5 minutes (Home Assistant, door, plug, Zigbee2MQTT) until 2027-01-15; no availability figure before the end. The virtual machine does not start with Windows, so a Windows restart will show as Home Assistant down until it is started again. **Planned stop** on 2026-12-30, 22:22 to 23:37 Paris time, for the ZHA test: samples marked `bridge_offline` in that window are not faults ([record](../../evidence/chinapc-phase1-30dec.md)). **Second planned stop** on 2026-12-31, 12:59 to about 16:05, for the power cut test: Windows was not running, so there are no samples, and the first ones after it can show Home Assistant down. The same day, from about 17:35 to 18:55, a second small virtual machine also ran on the W6 for [another test](../../evidence/magedok-linux-vm-31dec.md) ([record](../../evidence/chinapc-phase3-31dec.md)) |
| Door battery at start and end | first reading kept on 2026-12-31: 100 %, 3.1 V, as reported by the SNZB-04P. End: at day 30 |
| CPU temperature range, if a sensor is configured | not configured |
| ZBDongle-E lost after a reboot | not observed (coordinator enumerated COM3 OK and Z2M bridge `online` on 2026-12-21). After the three power cuts of 2026-12-31 it was found each time; after the third, Zigbee2MQTT then lost it once for under two minutes and recovered alone ([record](../../evidence/chinapc-phase3-31dec.md#what-went-wrong)) |
| Home Assistant / Zigbee2MQTT / firmware updates during the period | Home Assistant OS 18.4 with Core 2026.12.4 installed 2026-12-30 in a virtual machine, no update since; Z2M 2.14.4 and coordinator EmberZNet 7.4.4 [GA] as probed 2026-12-21 |

## OpenBridge on the W6

| Check | Result | Evidence |
|---|---|---|
| Phase 4 repeated on the final setup | PASS, 2 runs of 2 on 2026-12-30 with the plug through Home Assistant ([phase 4 evidence](../../evidence/chinapc-phase4-30dec.md)). Before that, twice on 2026-12-21 against the AirGradient ONE. To be repeated at day 30 | [phase 4 evidence](../../evidence/chinapc-phase4-30dec.md), [21 Dec](../../evidence/airgradient-phase4-21dec.md) |
| Home Assistant soak (`python -m src.cli ha soak --entity switch.<plug> --consent ALLOW`) | 2026-12-30, 20 cycles in 26 s: 40 of 40 actions verified, 20 of them real changes to on; the 20 "turn off" commands found the plug already off | [phase 4 evidence](../../evidence/chinapc-phase4-30dec.md) |
| Exact Undo rate | Through Home Assistant: 22 of 22 undos that had a real change to restore (2 in phase 4, 20 in the soak). AirGradient ONE: 2 of 2 | [phase 4 evidence](../../evidence/chinapc-phase4-30dec.md), [21 Dec](../../evidence/airgradient-phase4-21dec.md) |
| Safety refusals held | Through Home Assistant: 4 of 4 (2 without consent, 2 `unlock`). AirGradient ONE: 6 of 6 (2 without consent, 2 unknown primitives, 2 invalid values) | [phase 4 evidence](../../evidence/chinapc-phase4-30dec.md), [21 Dec](../../evidence/airgradient-phase4-21dec.md) |

## Verdict

Written only from the tables above, once they are filled in. Interim verdict from Day 14 evidence: the W6 is a
viable always-on OpenBridge+Zigbee2MQTT server on Windows 10 as shipped (coordinator firmware current, no
reflash needed). The counted door runs and OpenBridge through Home Assistant passed on 2026-12-30. ZHA passed the
same day in a virtual machine. Three real power cuts passed on 2026-12-31, with one start that needed a second plug-in.
The remaining unknown is the 30-day availability.

## For ChinaPC

What we would change on the W6 or its documentation for Home Assistant users, and what worked well:

- Worked well out of the box: EmberZNet 7.4.4 coordinator + Zigbee2MQTT 2.14.4 on Windows, DHCP reservation
  by hostname, headless-friendly service layout.
- Documentation gaps found while reproducing: the automatic start after a power cut is called *State After G3*
  in the *Boot* menu ([photo](../../evidence/chinapc-phase3-31dec.md#bios-setting)), a name few owners will look for; the direct
  (non-extension) dongle placement worked here, but the USB-3 interference caveat in the guide stands for
  dense RF environments.
- Final W6-owner recommendations land here at day 30, from the filled tables above.
