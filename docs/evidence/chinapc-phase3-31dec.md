# ChinaPC W6 phase 3: three real power cuts, 31 Dec 2026

## In short

- **Phase 3 passes.** The power supply of the W6 was unplugged three times while Home Assistant OS was running directly
  on it. Each time the W6 started again without anyone pressing its button, and a real door opening switched the plug on.
- **One reservation.** After the second cut, plugging the W6 back in did nothing. It started when it was unplugged and
  plugged in a second time. The cause is not known; a plug not fully inserted is possible.
- **The return is slow:** 11 to 13 minutes before everything was available. Home Assistant OS ran from a USB flash
  drive, which may explain it, but this was not verified.

## Results

| | Before the cuts | Cut 1 | Cut 2 | Cut 3 |
|---|---|---|---|---|
| Cut seen on the network (Paris time) | - | 13:54:40 | 15:03:18 | 15:18:21 |
| W6 starts without its button | - | Yes | Yes, at the second plug-in | Yes, at the first plug-in |
| W6 back on the network | - | 2 min 06 s | 2 min 49 s | 1 min 26 s |
| Home Assistant answers | - | 9 min 01 s | 11 min 24 s | 10 min 10 s |
| Zigbee2MQTT online | - | 10 min 28 s | 11 min 55 s | 11 min 03 s |
| Door sensor and plug available | - | 11 min 23 s | 13 min 22 s | 12 min 33 s |
| Door opened: plug on after | 69 ms | 58 ms | 74 ms | 76 ms |
| Official evaluation | - | **PASS**, 7 of 7 | **PASS**, 7 of 7 | **PASS**, 7 of 7 |

All times are counted from the cut, so they include the time the W6 stayed unplugged: about 30 s was planned, and about
one minute, then a second plug-in, for cut 2.

The seven checks: W6 restarted, Home Assistant back, dongle on USB, Zigbee devices available, automation enabled,
automation fired after a real door opening, Zigbee2MQTT bridge back.

## What went wrong

- **Cut 2, first plug-in without effect.** Described above. It did not happen again on cut 3. Three cuts are
  too few to say how often this occurs.
- **Cut 1, automation started without a door opening.** At 14:05:09, Home Assistant received an old "door open" state,
  saved before the cut, and started the automation. This comes from the Home Assistant history only. It did not happen
  on cuts 2 and 3. Owners who switch heavier loads this way should know about it.
- **Cut 3, Zigbee2MQTT lost the dongle once.** At 15:31:17 it reported `ASH_ERROR_TIMEOUTS` and stopped. Home Assistant
  restarted it, and it was running again at 15:33:08 without any help. The door was opened after that.
- **Windows came back one hour late.** Home Assistant OS sets the hardware clock to UTC, while Windows expects local
  time. A time synchronisation fixed it. This concerns anyone who alternates the two systems; it is not a W6 fault.

The file systems of the USB drive were repaired automatically at each start. No disk error and no database error was
found in the logs.

## BIOS setting

![W6 BIOS, Boot menu, State After G3 set to S0 State](chinapc-phase3-31dec/bios-state-after-g3.webp)

- Path: **Boot > State After G3**. The W6 does not use the name *Restore on AC Power Loss*.
- `S0 State`: the W6 starts as soon as power returns. `S5 State`: it stays off until its button is pressed.
- The owner set it to `S0 State` for this test. The value before the change was not recorded.
- The red notes on the photo were added by the owner.

## For R&D: setup and method

| Item | Value |
|---|---|
| Machine | ChinaPC W6, BIOS `HL0201`, Ethernet, 2 storage devices: internal disk with Windows (not used) and the USB drive |
| System | Home Assistant OS 18.4, Core 2026.12.4, on a Kingston DataTraveler 3.0 USB flash drive |
| Zigbee | Sonoff ZBDongle-E, EmberZNet 7.4.4 [GA], Zigbee2MQTT 2.14.4, Mosquitto app 7.1.3 |
| Devices | SNZB-04P door sensor, S60ZBTPF plug with a lamp |
| Cut | Power supply unplugged at the wall by the owner; the plug and the network stayed powered |

- The USB drive had been prepared on another computer with a copy of the Zigbee network, so nothing was paired again.
- Both automations are set to be on at every start (`initial_state: true`). A rehearsal without the W6 had shown that
  they could otherwise come back turned off after a cut.
- The checks are the functions of `python -m dev.w6_eval` (`wait_ready`, `snapshot`, `run_trial`, `evaluate_power`),
  called from a script on a second computer that also detected the cut and the return on the network.
- The state of Zigbee2MQTT was read through Home Assistant, not on a separate MQTT connection. The start time in the
  reports comes from the Home Assistant Supervisor. It is about two and a half minutes later than the first line of the
  system log, so `uptime_s` in the reports is too short.
- The door was opened only after everything was available, to time a normal opening.

Raw reports, with the serial number of the dongle removed: [before the cuts](chinapc-phase3-31dec/baseline.json),
[cut 1](chinapc-phase3-31dec/power-loss-1.json), [cut 2](chinapc-phase3-31dec/power-loss-2.json),
[cut 3](chinapc-phase3-31dec/power-loss-3.json).

## What this does not show

- Home Assistant OS on the internal disk, which should be the normal installation: neither its speed nor its recovery.
- Recovery with ZHA after a real cut. Only an abrupt stop of a virtual machine was tried ([record](chinapc-phase1-30dec.md)).
- Recovery of the Windows installation, which was not running during the cuts.
- Long-term reliability of the automatic start.
