# ChinaPC W6: reproducibility guide

How the W6 evaluation is set up and run, step by step, so that ChinaPC or anyone else can repeat it. Part of the
[ChinaPC W6 evaluation](README.md) ([issue #243](https://github.com/toskaman/openbridge/issues/243)).

> **Status: planned / pending hardware delivery.** Nothing below has been run on the W6 yet. Menu names, versions and
> timings are recorded in the [Day 14 report](DAY_14_REPORT.md) once they have been seen on the real machine.

## What you need

- ChinaPC W6 mini PC (Intel Celeron N3450), wired Ethernet.
- Sonoff ZBDongle-E (EFR32MG21), on a short USB extension cable, away from the W6's USB 3 ports and Wi-Fi antenna
  (USB 3 noise disturbs 2.4 GHz Zigbee).
- One Zigbee door sensor, one Zigbee smart plug, one lamp on the plug.
- A second computer running OpenBridge on the same network, with this repository.

## 1. BIOS: power on after a power cut

Phase 3 needs the W6 to start by itself when power comes back.

1. Start the W6 and enter its BIOS setup (the key is shown at boot; record it).
2. Find the setting usually called **Restore on AC Power Loss** (often under *Chipset* or *Power*; names vary).
3. Set it to **Power On**, save and exit.
4. Record the BIOS version and the exact menu path in the Day 14 report, with a photo of the screen.

Check: shut down from the OS, pull the power cable, plug it back. The W6 must start without pressing the button.

## 2. ZBDongle-E firmware: check before anything else

ZHA and Zigbee2MQTT both talk to the ZBDongle-E as an EmberZNet (EZSP) coordinator.

1. Write down the firmware already on the dongle, as reported by the stack in use:
   - **ZHA:** *Settings → Devices & services → Zigbee Home Automation → Configure*, then download the diagnostics; it
     shows the radio type and firmware.
   - **Zigbee2MQTT:** the *About* page, or the `zigbee2mqtt/bridge/info` topic (the runner records it: coordinator
     type and revision).
2. If it has to be updated, use the flasher recommended on Zigbee2MQTT's adapter page or Sonoff's official one, and check
   there which minimum EmberZNet version the `ember` driver needs at the time of the test.
3. Record the firmware before and after, and the tool used. The same firmware must be used for phases 1 and 2,
   otherwise the comparison compares firmware, not stacks.

## 3. Home Assistant OS and OpenBridge

1. Install Home Assistant OS on the W6 and finish onboarding.
2. Add the **System Monitor** integration and enable its *Last boot* sensor (used in phase 3).
3. In your Home Assistant profile, create a long-lived access token.
4. On the OpenBridge computer: `python -m src.cli ha connect --url http://<w6-address>:8123 --store-token`, then
   `python -m src.cli ha status`.

## 4. Phase 1: ZHA

1. Add the **Zigbee Home Automation** integration with the ZBDongle-E (radio type EZSP). Pair the door sensor and the
   plug. Note their entity ids (`python -m src.cli ha devices`).
2. Create the automation: when the door sensor turns *on* (opened), turn the plug *on*.
3. `python -m dev.w6_eval preflight --stack zha --mqtt-host <broker>` (omit `--mqtt-host` if no broker runs yet).
4. Switch the plug off and close the door, then:
   `python -m dev.w6_eval phase1 --door binary_sensor.<door> --plug switch.<plug> --trials 10 --confirm-lamp --firmware "<as recorded in step 2>"`
5. Open the door when asked; answer whether the lamp is on; close the door and switch the plug off between trials.

Latency is the plug's `last_changed` minus the door's `last_changed`, both stamped by Home Assistant. Under ZHA the
plug is read back with a second Home Assistant read; the report says so (there is no other channel under ZHA).

## 5. Switch cleanly from ZHA to Zigbee2MQTT

Never run both on the dongle at once.

1. Back up Home Assistant.
2. Delete the ZHA integration (*Settings → Devices & services → Zigbee Home Automation → Delete*) and restart Home
   Assistant. Disabling is not enough for the check below.
3. Install the **Mosquitto broker** add-on and the **Zigbee2MQTT** add-on; point Zigbee2MQTT at the ZBDongle-E with the
   `ember` adapter.
4. Pair the door sensor and the plug again in Zigbee2MQTT (a Zigbee network belongs to one coordinator stack), and
   give the plug a friendly name. Recreate the same automation on the new entities.
5. `python -m dev.w6_eval preflight --stack z2m --mqtt-host <w6-address>` must report `zha: false`, `z2m: true`.

To go back to ZHA later: stop the Zigbee2MQTT add-on (and disable its start on boot) first, then add ZHA again.

## 6. Phase 2: Zigbee2MQTT

`python -m dev.w6_eval phase2 --door binary_sensor.<door> --plug switch.<plug> --z2m-plug <friendly name> --mqtt-host <w6-address> --trials 10 --confirm-lamp`

Here the plug is read back on Zigbee2MQTT's own topic, independently of Home Assistant. Then:

`python -m dev.w6_eval compare artifacts/partners/chinapc/phase1-<...>.json artifacts/partners/chinapc/phase2-<...>.json`

## 7. Phase 3: power loss and auto-boot

1. `python -m dev.w6_eval power-before --door ... --plug ... --automation automation.<name> --boot-sensor sensor.system_monitor_last_boot [--mqtt-host ...]`
2. Cut the W6's power at the wall (not the button), wait 30 seconds, restore it. Touch nothing else.
3. Save the USB list once Home Assistant is back: *Settings → System → Hardware → All hardware*, or `ha hardware info`
   in the Terminal & SSH add-on, into `usb.txt`.
4. `python -m dev.w6_eval power-after --before artifacts/partners/chinapc/power-before.json --usb-list usb.txt --trial`
   and open the door once when asked.

PASS needs all of: rebooted after the cut, API back, ZBDongle-E on USB, door and plug available, automation enabled
and firing again (plus the Zigbee2MQTT bridge back online if it was online before). Anything not checked gives
INCOMPLETE, never PASS. Repeat a few times; the Day 30 report counts them.

## 8. Phase 4: OpenBridge end to end

With the plug off and the door closed:

`python -m dev.w6_eval phase4 --plug switch.<plug> [--z2m-plug <name> --mqtt-host <w6-address>] --consent ALLOW`

Through OpenBridge's executor: the change is refused without consent; with consent the plug changes and is read back
(on Zigbee2MQTT's topic when given); Undo restores the exact previous state; an unlock request is refused. Then
switch the plug back as it was if anything failed, and note it.

## What to publish

The JSON and Markdown files the runner writes, the photos of the BIOS and the lamp, the firmware notes, and anything
that went wrong. They go in the [Day 14](DAY_14_REPORT.md) and [Day 30](DAY_30_REPORT.md) reports.
