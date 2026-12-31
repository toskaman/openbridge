# ChinaPC W6 phase 1: door sensor to smart plug with ZHA, 30 Dec 2026

## In short

- **Phase 1 passes.** Ten real door openings out of ten switched the plug on, in 112 to 405 ms.
- **ZHA was slower than Zigbee2MQTT that day:** median 152 ms against 52 ms. The two runs were made seven hours apart and
  the W6 load was not recorded during either, so this is an observation, not a verdict on ZHA.
- **The automation works again after an abrupt stop of the virtual machine.** This is a simulated power loss: the W6
  itself was not cut. The real cuts were done the next day ([phase 3](chinapc-phase3-31dec.md)).

## Results

| | ZHA (phase 1) | Zigbee2MQTT ([phase 2](chinapc-phase2-30dec.md), third run) |
|---|---|---|
| Verified | **10 of 10** | 10 of 10 |
| Delay p50 / p95 / max | 152 / 405 / 405 ms | 52 / 59 / 59 ms |
| Delay min / mean | 112 / 190 ms | 48 / 53 ms |
| Confirmation of the plug | Second read in Home Assistant | Zigbee2MQTT's own topic |
| Official result | **PASS** | **PASS** (runs 1 and 2: FAIL) |

The delay is the time between the two state changes seen by Home Assistant: door open, then plug on.

The official `compare` command answers `INSUFFICIENT_DATA`: it refuses to compare runs whose entity names differ, and
the names change with the Zigbee stack. The door sensor, plug and dongle are physically the same.

## Abrupt stop of the virtual machine (simulated power loss)

| Stop (Paris time) | What came back | Result |
|---|---|---|
| 1 (22:30:58) | Home Assistant after 322 s, but **without ZHA** | Not valid, our own mistake |
| 2 (22:40:28) | Home Assistant after 384 s, ZHA, door and plug after 406 s, both automations on | One door opening: **VERIFIED**, 426 ms |

- **Stop 1.** Our setup command had been cut short while ZHA was being added. ZHA worked, but its entry was missing after
  the restart, most likely because it had never been saved. We added ZHA again without interruption and repeated the stop.
- **First opening missed after stop 2.** Home Assistant still showed the door as open, although it was closed. Opening it
  changed nothing for Home Assistant, so the automation did not start. Closing the door corrected the state, and the next
  opening, the one measured above, worked. The same can happen after a real power cut.
- **Slow return.** The return took 322 and 384 s, against 72 to 75 s in the [midday tests](chinapc-haos-vm-30dec.md). The
  W6 processor read 96 % after stop 1, with the dashboard browser using a large part of it. The cause is not established.

## For R&D: setup and method

| Item | Value |
|---|---|
| Home Assistant | OS 18.4, Core 2026.12.4, in a VirtualBox virtual machine on the W6 (2 GB of RAM, 2 cores) |
| Coordinator | Sonoff ZBDongle-E, EmberZNet 7.4.4 [GA] (read by Zigbee2MQTT, not reflashed), passed to the virtual machine over USB |
| Devices | SNZB-04P door sensor, S60ZBTPF plug |
| Command | `python -m dev.w6_eval phase1 --door binary_sensor.ewelink_snzb_04p --plug switch.sonoff_s60zbtpf --mqtt-host 127.0.0.1 --trials 10` |
| Automations | Door open: plug on. Door closed for 5 s: plug off. Both set to be on at every start (`initial_state: true`) |

- **No new pairing.** ZHA was set up with "reuse settings" and kept the existing Zigbee network. The door sensor and the
  plug appeared on their own within two minutes.
- Zigbee2MQTT was stopped from 22:22:21 to 23:36:28, so the two stacks never shared the dongle. The official preflight
  reported ZHA alone before the run.
- For the opening after stop 2, the tool waited up to 30 minutes for the operator instead of 3. Nothing else was changed.
- Afterwards ZHA and its automations were removed and the dongle went back to Windows. Zigbee2MQTT resumed the same
  network with its three devices, and the plug answered.
- The Day 30 collection ran during this window. Its samples taken while Zigbee2MQTT was stopped are marked
  `bridge_offline`: this is a planned stop, not a fault.

Raw reports: [preflight](chinapc-phase1-30dec/preflight-20261230T212812Z.json),
[ten openings](chinapc-phase1-30dec/phase1-20261230T213039Z.json),
[opening after stop 2](chinapc-phase1-30dec/after-vm-stop-20261230T223536Z.json),
[comparison refused by the tool](chinapc-phase1-30dec/compare-20261230T223724Z.json).

## What this does not show

- The W6 did not lose power: no automatic start of the machine, no BIOS setting, no return of the dongle after a real cut.
- The lamp was not recorded at each opening; the plug state was.
- Ten openings on one evening say nothing about stability over weeks.
