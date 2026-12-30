# ChinaPC W6 phase 2: door sensor to smart plug with Zigbee2MQTT, 30 Dec 2026

## In short

- **Phase 2 passes.** On the third run, ten real door openings out of ten switched the plug on, and each one was
  confirmed on a second, independent channel. The delay was 48 to 59 ms.
- **Two earlier runs the same day count as FAIL** (5 of 10, then 9 of 10). The plug switched on every time, but our own
  test tool could not confirm it. Both faults were in OpenBridge, not in the W6, the Sonoff dongle or the devices.
- **The comparison with ZHA is still to do.** Phase 1 has not been run.

## Results

| Run (UTC start) | Verified | Delay p50 / p95 / max of the verified trials | Official result |
|---|---|---|---|
| 1 (13:56) | 5 of 10 | 52 / 61 / 61 ms | **FAIL** |
| 2 (15:32) | 9 of 10 | 62 / 78 / 78 ms | **FAIL** |
| 3 (15:36) | 10 of 10 | 52 / 59 / 59 ms | **PASS** |

Over the 30 openings, verified or not, Home Assistant recorded the plug as on every time, 48 to 134 ms after the door
(p50 55 ms, p95 78 ms).

## For R&D: setup and method

| Item | Value |
|---|---|
| Host | ChinaPC W6, Celeron N3450, Windows 10 Pro |
| Home Assistant | OS 18.4, Core 2026.12.4, in a VirtualBox virtual machine ([record](chinapc-haos-vm-30dec.md)) |
| Zigbee | Zigbee2MQTT 2.14.4 on Windows, Sonoff ZBDongle-E, EmberZNet 7.4.4 [GA], `ember` driver, channel 25 |
| Broker | Mosquitto on Windows. Home Assistant reaches it at `10.0.2.2:1883` through the NAT of the virtual machine |
| Door sensor | SONOFF SNZB-04P, `binary_sensor.snzb04p_contact` |
| Smart plug | SONOFF S60ZBTPF, `switch.s60_plug`, mains 238 V, with a lamp of about 3.8 W |
| Automations | Door open: plug on. Door closed for 5 s: plug off |
| Runner | `python -m dev.w6_eval phase2 --door ... --plug ... --z2m-plug s60_plug --mqtt-host 127.0.0.1 --trials 10` |

- **Delay:** plug `last_changed` minus door `last_changed`, both stamped by Home Assistant. It covers the automation, the
  Zigbee command and the plug's answer. It does not include the time from the magnet to Home Assistant.
- **Independent check:** the runner reads the plug on Zigbee2MQTT's own topic. Without it a trial is not verified.
- **Power:** first non-zero reading of the plug's meter after each opening, from the Home Assistant history. The plug
  sends power at intervals, so a missing reading is not a failure. There is one for 25 of the 30 openings.
- `--confirm-lamp` was not used, so the reports say nothing about the lamp. The person at the door confirmed afterwards
  that the lamp lit correctly during the tests.

| Trial | Run 1 | Run 2 | Run 3 |
|---|---|---|---|
| 1 | 52 ms, verified, 3.74 W | 134 ms, **not verified**, no reading | 52 ms, verified, 3.76 W |
| 2 | 50 ms, verified, 3.72 W | 78 ms, verified, 3.74 W | 58 ms, verified, 3.72 W |
| 3 | 61 ms, verified, 3.54 W | 56 ms, verified, 3.72 W | 48 ms, verified, no reading |
| 4 | 51 ms, verified, 3.77 W | 67 ms, verified, 3.76 W | 51 ms, verified, 3.76 W |
| 5 | 52 ms, verified, 3.79 W | 59 ms, verified, no reading | 59 ms, verified, 3.74 W |
| 6 | 50 ms, **not verified**, 3.75 W | 60 ms, verified, 3.79 W | 54 ms, verified, 3.74 W |
| 7 | 50 ms, **not verified**, 3.76 W | 66 ms, verified, no reading | 55 ms, verified, 3.77 W |
| 8 | 68 ms, **not verified**, no reading | 64 ms, verified, 3.84 W | 50 ms, verified, 3.84 W |
| 9 | 53 ms, **not verified**, 3.79 W | 62 ms, verified, 3.80 W | 56 ms, verified, 3.80 W |
| 10 | 53 ms, **not verified**, 3.78 W | 55 ms, verified, 3.76 W | 49 ms, verified, 3.72 W |

Raw reports: [run 1](chinapc-phase2-30dec/phase2-20261230T135801Z.json),
[run 2](chinapc-phase2-30dec/phase2-20261230T153417Z.json), [run 3](chinapc-phase2-30dec/phase2-20261230T153814Z.json).

## What went wrong

- **Run 1, trials 6 to 10.** Mosquitto closed the connection used for the independent check. The OpenBridge MQTT client
  counted received messages as activity and never sent its keep-alive on a busy link, and the runner did not serve the
  connection while it waited for the door. After the fix, on the W6, the link survives 70 s of waiting; the old code
  loses it.
- **Run 2, trial 1.** The runner subscribed to the plug only at the first check and missed its message, which is not
  retained. It now subscribes before the first trial. In a rehearsal on the W6 without the door, the first check worked
  6 times out of 6, against 1 out of 6 with the old order.
- Runs 2 and 3 used a corrected copy of the tool on the W6, before the fix was merged.

Phase 4 passed later the same day ([record](chinapc-phase4-30dec.md)), after the two automations were turned off.

## Still to do

1. Phase 1: the same ten openings with ZHA, then the comparison. Zigbee2MQTT must be stopped during that window.
2. Phase 3: mains power cut, on a spare drive or another W6.
