# ChinaPC W6: reproducibility guide

How the W6 evaluation is set up and run, step by step, so that ChinaPC or anyone else can repeat it. Part of the
[ChinaPC W6 evaluation](README.md) ([issue #243](https://github.com/toskaman/openbridge/issues/243)).

> **Status (updated 2026-12-18):** The real W6 (`DESKTOP-MO9NGSS`) and Sonoff ZBDongle-E (`10c4:ea60`, `COM3`, `EmberZNet 7.4.4.0` / `EZSP v13`) are received and verified on Windows 10 Pro 22H2 with OpenBridge `0.7.0 [all]`, Mosquitto `2.1.4`, Zigbee2MQTT `2.14.4`, and an app-less `SNZB-03P` motion sensor ([host guide](W6_OPENBRIDGE_HOST.md), [evidence](../../evidence/chinapc-w6-18dec.md)). The **Home Assistant OS bare-metal** steps below (ZHA vs Zigbee2MQTT, power-loss BIOS menu, door sensor & smart plug) remain `not run` and are recorded in the [Day 14 report](DAY_14_REPORT.md) once executed.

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
2. If it has to be updated, use the flasher recommended on Zigbee2MQTT's adapter page or Sonoff's official one.
   Zigbee2MQTT's `ember` driver needs EmberZNet NCP firmware 7.4.4 or newer on the ZBDongle-E. The older `ezsp`
   driver is deprecated. Leave `rtscts` off in the Zigbee2MQTT serial configuration: the ZBDongle-E board does not
   wire CTS and RTS, so only software flow control is available on this dongle. The runner flags a bridge reported
   below 7.4.4 in `diagnose` layer 3.
3. Before any flash, back up the Zigbee network. Download the ZHA network backup (ZHA Configure, Download backup)
   or refresh Zigbee2MQTT's `coordinator_backup.json`. Flashing a coordinator can erase the network stored in the
   dongle; the backup is what restores it on the same stack. Only the `ember` (and `zstack`) adapters write that
   file: the deprecated `ezsp` driver cannot back up a coordinator, which is one more reason the firmware update
   comes first. The backup file contains the network key: keep it with the private bench notes, and publish only
   that it exists and when it was refreshed, never its content. Record the exact firmware file name flashed,
   including any flow-control variant in it (hardware-flow and software-flow builds exist for this dongle under
   different file names); a variant mismatched with the board wiring shows up as coordinator resets under load.
4. Record the firmware before and after, and the tool used. The same firmware must be used for phases 1 and 2,
   otherwise the comparison compares firmware, not stacks. The `compare` command now says so itself: different
   firmware or different entities between phases gives an `incomparable` verdict, not a winner.

> **Verified on the received ChinaPC W6 (2026-12-18, Windows 10 Pro 22H2 / `DESKTOP-MO9NGSS`):** The delivered
> Sonoff Zigbee 3.0 USB Dongle Plus V2 (ZBDongle-E) uses the Silicon Labs CP2102N USB-UART bridge (`10c4:ea60`,
> `USB\VID_10C4&PID_EA60`, port `COM3` on Windows; other batches use the CH9102F `1a86:55d4` bridge). An initial
> Windows driver error (`CM_PROB_FAILED_INSTALL`) was fixed by installing Silicon Labs CP210x driver `11.5.0.417`
> (`2025-12-10`, `silabser.inf` -> `oem40.inf`, `CM_PROB_NONE`, included in `w6_driver_pack/`). A direct serial probe
> on `COM3` (`DTR=True, RTS=True` for the CP2102N auto-bootloader, without `rtscts`) reported **Gecko Bootloader
> `v2.04.02`** and live firmware **EmberZNet `7.4.4.0`** (`EZSP v13` / `ezspProto = 13`, `stackType = 0x02`,
> `build = 0`, `type = 0xAA`). This already matches the latest official ITEAD release (`v7.4.4` /
> `ncp-uart-sw_EZNet7.4.4_V1.0.0.gbl`) and meets Zigbee2MQTT's `ember >= 7.4.4` requirement, so no flash is needed
> for the official baseline. Re-check under Home Assistant OS once installed.

## 3. Home Assistant OS and OpenBridge

1. Install Home Assistant OS on the W6 and finish onboarding.
2. Give the W6 a stable address: a DHCP reservation for its MAC address on the router (recommended, so every
   network setting stays in one place), or a static address outside the DHCP pool. The runner URL must not move
   between phases. Check the clock on both machines at the same instant (`timedatectl` on the W6, terminal clock
   on the runner machine): Home Assistant OS syncs by NTP, and an offset of more than a few seconds goes into
   the Day 14 setup notes, because trial stamps are compared across the two clocks.
3. Before Day 0, set the recorder retention for the bench: `recorder: purge_keep_days: 40` (or more) in
   `configuration.yaml`. The default is 10 days, which would purge the Day 30 history before the report is
   written. Record the value kept.
4. In Zigbee2MQTT, enable the log file (`advanced.log_directory` with rotation on, level `info` unless a debug
   session is open) before Day 0, so incidents survive add-on restarts; copy the log file into the evidence at
   every incident, before rotation overwrites it. Record the effective `transmit_power` and, when present, the
   herdsman stack `END_DEVICE_POLL_TIMEOUT` value: both stay at their defaults unless a measured reason is
   written down first, one variable at a time.
5. Add the **System Monitor** integration and enable its *Last boot* sensor (used in phase 3).
6. In your Home Assistant profile, create a long-lived access token.
7. On the OpenBridge computer: `python -m src.cli ha connect --url http://<w6-address>:8123 --store-token`, then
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

1. Back up Home Assistant, and download the ZHA network backup (*Settings → Devices & services → Zigbee Home
   Automation → Configure → Download backup*). Keep the file with the Day 14 evidence: it is the way back if the
   switch has to be undone.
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

PASS needs every required check to pass: rebooted after the cut, API back, ZBDongle-E on USB, door and plug
available, automation enabled and firing again, plus the Zigbee2MQTT bridge back online if it was online before
and the plug's `power_on_behavior` outcome if that setting is known after the cut. A present check that is false
gives FAIL and a required check left null gives INCOMPLETE, never PASS. Optional checks the runner omits (the plug
setting unknown after the cut, or the bridge not online before it) do not by themselves block PASS. Repeat a few
times; the Day 30 report counts them.

`power-after` does not stop at the first answering API. It measures three waits from the same start instant and
records each one: `api_wait_s` (Home Assistant REST answers), `z2m_wait_s` (the bridge is freshly `online`, not
only a retained message), and `entities_wait_s` (the plug is out of `unavailable` and `unknown`). A battery door
sensor can stay in `unknown` after the reboot until its first physical opening. The runner reports that as
`battery_unknown` instead of failing the recovery, and the trial in the same run proves the sensor again when the
door actually opens. A door that is `unavailable`, not `unknown`, still fails. If the plug carries a
`power_on_behavior` setting, the runner classifies the observed state against it (`off`, `on`, or `previous`),
reading that setting from the after-cut snapshot (`after.plug.power_on_behavior`), instead of guessing what
the plug should do after power returns. Recording the plug's setting before the cut (Zigbee2MQTT device page, or
the switch entity attributes in Home Assistant) is kept for traceability only; it is not an input to the
classification.

## 8. Phase 4: OpenBridge end to end

With the plug off and the door closed:

`python -m dev.w6_eval phase4 --plug switch.<plug> [--z2m-plug <name> --mqtt-host <w6-address>] --consent ALLOW`

Through OpenBridge's executor: the change is refused without consent; with consent the plug changes and is read back
(on Zigbee2MQTT's topic when given); Undo restores the exact previous state; an unlock request is refused. Then
switch the plug back as it was if anything failed, and note it.

## 9. When something does not come back: layered diagnosis

Run this before touching anything:

`python -m dev.w6_eval diagnose --door binary_sensor.<door> --plug switch.<plug> --mqtt-host <w6-address> --wifi-channel <bench 2.4 GHz channel> --usb-list usb.txt`

The command is read-only. It writes a `diagnose` report and names the first failing layer. Each finding is marked
OBSERVED (read from the host, the API, the broker, or the USB list) or INFERRED (the runner's conclusion, with its
basis). Nothing is inferred from silence: a layer that was not probed is reported as not checked.

| Layer | What it reads | Typical fault | Recovery it points to |
|---|---|---|---|
| 1. Host, LAN, Home Assistant REST | `GET /api/`, then `/api/config` and `/api/states` | The W6 does not answer at all | Software if the OS answers out of band. If the OS is frozen, recovery needs on-site or out-of-band access: the BIOS check in section 1, or a JetKVM console. A frozen OS cannot be distinguished from a powered-off host from the LAN alone, and the report says so |
| 2. Integrations and entities | Loaded components, door and plug states | Entities `unavailable`; or ZHA and Zigbee2MQTT both live on the ZBDongle-E | Restart the failing integration, or stop one stack (section 5). A door in `unknown` with the plug available is reported as a sleeping battery sensor, not as this layer failing |
| 3. Broker and bridge | TCP connect, `zigbee2mqtt/bridge/state`, `zigbee2mqtt/bridge/info`, the device topic | Broker unreachable; bridge `offline`; or a retained `online` that no fresh `bridge/info` and no available entity confirms | Restart Mosquitto or the Zigbee2MQTT add-on. The runner trusts a retained `online` only when fresh metadata or available entities cross-check it |
| 4. USB hardware | `ha hardware info` or `lsusb` text, looking for `10c4:ea60` (CP2102N, observed on the received W6) or `1a86:55d4` (CH9102F, depending on batch) | ZBDongle-E absent after reboot; or only a bare `/dev/ttyACM<n>` path listed | Reseat the dongle (see the checklist below). A bare `ttyACM` path gives a drift warning: pin the coordinator by its `/dev/serial/by-id/...` path in ZHA or Zigbee2MQTT so the number cannot move to another USB serial device at the next reboot |

Two guards sit under every phase. A trial whose plug timestamp predates the door timestamp is recorded as
`CLOCK_SKEW` with no latency, because a clock jump right after a reboot (NTP catching up) would otherwise produce a
negative or shifted latency that looks like a measurement. A plug change that was applied but not verified is recorded
as UNCERTAIN in phase 4: the runner neither resends the command nor undoes it blindly, and the report says to inspect
the plug first.

### Field checklist (apply before phase 3, re-check after any failure)

- Sonoff ZBDongle-E on a short USB extension cable, in a USB 2.0 port when the W6 offers one, away from USB 3 ports
  and the Wi-Fi antenna. USB 3 signalling raises 2.4 GHz noise around the dongle.
- Coordinator pinned by `/dev/serial/by-id/...`, never by a bare `/dev/ttyACM<n>` name, in both ZHA and Zigbee2MQTT
  configuration.
- Zigbee channel chosen against fixed local Wi-Fi: pin the 2.4 GHz access points to channels 1, 6 or 11 at 20 MHz
  width (never automatic 40 MHz), then put Zigbee on channel 15, 20 or 25, which fall between the Wi-Fi channels.
  Avoid the Zigbee2MQTT default channel 11 (it overlaps Wi-Fi channel 1) and channel 26 (reduced transmit power in
  some regions, and some devices refuse it). Pass the bench Wi-Fi channel to the diagnosis
  (`diagnose --wifi-channel 6 ...`): layer 3 then computes the exact guard or overlap in MHz from the band edges
  (Zigbee 15 against Wi-Fi 6 leaves 1 MHz; Zigbee 11 sits 2 MHz inside Wi-Fi 1) and names the widest-guarded
  Zigbee channel. Without `--wifi-channel`, layer 3 keeps the standing warnings on 11 and 26. Record the channel
  in use from `zigbee2mqtt/bridge/info` (`network.channel`), the Wi-Fi channel in use and the computed MHz value
  in the Day 14 notes.
- Availability timeouts recorded before the trials, because they decide what `unavailable` and `unknown` mean:
  Zigbee2MQTT availability (off by default; when on, mains devices are pinged after 10 minutes and battery devices
  are marked offline after 1500 minutes, about 25 hours) and ZHA battery timeout (21600 s, 6 hours, by default;
  raise it for a sleepy door sensor or record the value kept). Close joining (`permit_join`) outside pairing
  windows; `diagnose` layer 3 warns when it stays open.
- `last_seen` enabled in Zigbee2MQTT (`advanced.last_seen: ISO_8601_local`): the setting defaults to `disable`,
  and without it device payloads carry no `last_seen`, so Home Assistant timestamps for sleepy battery devices go
  stale and look like a dead sensor. `diagnose` layer 3 warns (`last_seen_disabled`) when the probed device
  payload has no `last_seen` key, and reads the retained `zigbee2mqtt/<device>/availability` topic: `offline`
  there with a healthy bridge means one device silent past its check-in window, reported as a warning with that
  meaning spelled out, never as a dead bridge.
- Mosquitto persistence checked: retained discovery and bridge messages must survive a broker restart
  (`persistence true` with a data folder on disk). Without it, a broker restart wipes retained messages and every
  MQTT entity goes `unknown` until Zigbee2MQTT republishes. Note the result in the Day 14 setup notes.
- USB autosuspend checked for the dongle after the first boot and after the first cut: the dongle's
  `power/control` entry in sysfs should read `on`, and the HA log should carry no USB disconnect for `10c4:ea60`
  (CP2102N, observed on the received W6) or `1a86:55d4` (CH9102F, depending on batch) while the bench idles. A dongle
  that vanishes at idle looks exactly like a dead coordinator in layer 4.
- Recorder database after a cut checked beyond startup: if Home Assistant found the SQLite database unrecoverable
  it sets it aside and starts a new one, which resets history while the API looks healthy. A moved-aside database
  file after a cut is a phase 3 failure to report, not a recovery. When the recovered database is in doubt, the
  exact repair path is: stop Home Assistant; copy `home-assistant_v2.db` together with its `-wal` and `-shm`
  side files (the WAL files carry committed writes and belong with the database); run
  `sqlite3 <copy> "PRAGMA integrity_check;"` on the copy (the answer must be `ok`); only on failure rebuild with
  `sqlite3 <copy> ".recover" | sqlite3 home-assistant_v2.db.fix`, re-check the new file, then swap it in while
  Home Assistant is still stopped. Keep the command outputs with the phase 3 evidence. Note that a recorder
  purge deletes rows without shrinking the file, so 30 days of growth is measured on the file size itself.
- Plug `power_on_behavior` set deliberately before the cut (`off`, `on`, or `previous`); section 7 reads the setting back from the after-cut snapshot, and the before-cut recording is kept for traceability.
- Recorder retention ready before Day 0: `purge_keep_days` at 40 or more (section 3). With the default of 10, the
  Day 30 history the operator log counts from would be purged mid-bench. Recheck the value at period end.
- Stable W6 address and synced clocks: DHCP reservation or static address outside the pool (section 3), NTP
  synced on the W6 and on the runner machine, Day 14 offset recorded. A moved address or a skewed runner clock
  invalidates comparisons that look like bench faults.
- One variable at a time: `transmit_power` and the herdsman stack poll timeout stay at their recorded defaults
  unless a measured reason is written first. A sleepy device dropping one to two hours after joining, with
  `0xe9` errors in the Zigbee2MQTT log, is the child-aging shape: copy the log lines and the recorded stack
  value into the evidence before changing anything.
- BIOS *Restore on AC Power Loss* set to Power On (section 1), with the menu path and a photo recorded on Day 14.
- A way to reach a frozen OS without travelling: a JetKVM (or equivalent IP-KVM) console on the W6, tested once
  before it is needed. Layer 1 of `diagnose` is the command that tells you that you need it.

### Still to prove on the real ChinaPC W6

The runner logic behind this section is covered by emulated tests (SIMULATED, `tests/unit/test_w6_eval_emulated.py`):
loopback HTTP and TCP servers in hostile modes, with no W6 and no dongle. On 2026-12-18, an initial Windows 10 Pro
22H2 inspection on the delivered W6 (`DESKTOP-MO9NGSS`) verified the ZBDongle-E USB bridge (`10c4:ea60`, Silicon Labs
CP2102N on `COM3` with CP210x driver `11.5.0.417`) and live coordinator firmware (`EmberZNet 7.4.4.0` / `EZSP v13` /
`Gecko Bootloader v2.04.02`, latest official ITEAD `v7.4.4`, no flash needed). The Home Assistant OS Linux bench
checks below remain open until proven on the real machine:

- **Verified on Windows (2026-12-18), still to prove under Home Assistant OS Linux:** The delivered Sonoff ZBDongle-E
  enumerates as `10c4:ea60` (CP2102N; other batches use CH9102F `1a86:55d4`) and runs `EmberZNet 7.4.4.0`. Still to
  confirm under Home Assistant OS: cold-boot USB enumeration (`10c4:ea60` / `1a86:55d4`), the exact
  `/dev/serial/by-id/...` path to pin in ZHA and Zigbee2MQTT, and stack-reported firmware readback.
- The W6 BIOS exposes *Restore on AC Power Loss* under that name, and the machine actually boots unattended after a
  wall cut, three times in a row.
- The real door sensor reports `unknown` after reboot and recovers at its first physical opening, and the real plug
  honours its recorded `power_on_behavior` through the cut.
- Behaviour of the Home Assistant recorder database across a real cut, the time the real machine needs for each of
  the three readiness waits, and the full Day 14 and Day 30 bench runs.

## 10. Working with ChinaPC: what each side gains

ChinaPC is a hardware partner of OpenBridge. The agreed kit is one ChinaPC W6 mini PC (Intel Celeron N3450) kept on
the test bench after the evaluation, one Sonoff ZBDongle-E coordinator (EFR32MG21), one Zigbee door sensor and one
Zigbee smart plug with a lamp, following the four-phase plan in [issue #243](https://github.com/toskaman/openbridge/issues/243).
Delivery is still pending; nothing here claims a result on the real machine.

What ChinaPC gains from the bench:

- A validation of Home Assistant OS on the real W6, not on a workstation: the door-to-plug scenario is measured with
  plug read-back and a visual lamp confirmation in phases 1 and 2.
- Power-loss data that no desk check produces: three measured wall cuts with separate API, bridge and entity return
  waits, plus a counted cut target over the Day 30 period (see the [Day 14 / Day 30 protocol](DAY14_DAY30_PROTOCOL.md)).
- A documented BIOS, firmware and USB return: BIOS version and exact *Restore on AC Power Loss* menu path with a
  photo, ZBDongle-E firmware before and after with the tool used, USB enumeration on the W6 and the
  `/dev/serial/by-id/...` path retained for the coordinator.
- Public Day 14 and Day 30 reports with the failures left in, each cell linked to its runner file.
- A partner credit with a link to szboxking.com in the README, the installation guide, the hardware compatibility
  report and the project website, checked in CI so it cannot silently disappear.
- Exactly what ChinaPC receives, with nothing redacted except secrets: the two filled reports, every runner JSON
  and Markdown file behind them, the 30-day soak JSONL, the layered `diagnose` reports, the BIOS photo and menu
  path, the firmware file names flashed, the bench geometry (distances and walls), and the computed channel
  guard in MHz. The coordinator backup file and the network key are never shared; only their existence and
  dates are reported.
- A manufacturer-ready annex in each report: board and BIOS versions, storage and memory fitted, exact versions
  of Home Assistant OS, Zigbee2MQTT and the coordinator firmware, PAN identifiers, and every failure in
  chronological order with the command that produced it. A defect found on the bench is reported upstream
  (Zigbee2MQTT, Sonoff or Home Assistant) with the same evidence pack, credited to the bench, so the fix and the
  retest land where the next customer meets them.
- Optional annex experiments, decided with ChinaPC after Day 14 and never promised in advance: a thermal soak
  under sustained load (CPU temperature against ambient, from the soak `cpu_temp` samples), a Wi-Fi channel
  sweep table (same Zigbee channel against Wi-Fi 1, 6 and 11, guard computed each time), and the 30-day
  recorder database growth. Each would run with the same runner and the same evidence rules.

What OpenBridge gains: a durable physical Home Assistant OS host for end-to-end tests, a ZHA against Zigbee2MQTT
comparison at constant hardware (same W6, same ZBDongle-E, same devices, same firmware; only the stack changes),
measured power-loss recovery on a complete setup, a real phase 4 through the executor (consent gate, independent
read-back, exact Undo, safety refusal), and a bench that stays in place for later releases measured on the same W6.

How the collaboration runs:

- The protocol is fixed before the hardware arrives: phase order, field checklist and the
  [Day 14 / Day 30 data protocol](DAY14_DAY30_PROTOCOL.md) (exact field names, sources and units for every value).
- Emulated proof stays labelled SIMULATED. The runner's loopback and chaos tests (54 emulated tests, plus the
  CLI `ha soak` tests) verify the measurement code before the machine lands; they are never presented as W6 results,
  and the reports keep the `planned` status until a phase runs on the delivered hardware.
- Every bench run produces timestamped evidence: phase JSON and Markdown, power-before snapshots, USB lists,
  layered `diagnose` reports, and the soak JSONL whose samples are flushed as they are taken.
- Acceptance is per phase and already written in the phase sections above. A required check left null gives
  INCOMPLETE, never PASS, and a present check that is false gives FAIL; the optional checks omitted for an unknown
  plug setting or a bridge that was not online before the cut do not by themselves block PASS. A fault is
  diagnosed by layer first (`diagnose`), with OBSERVED evidence separated from INFERRED conclusions, before
  anyone touches the bench.
- The BIOS, firmware and USB findings go back to ChinaPC in the two reports. A correction received from ChinaPC
  (BIOS version, firmware, configuration guidance) is retested with the same protocol and the same runner before
  any phase status changes.
- If the bench proves that a higher-end model is worth benching next, that decision is taken on these measurements,
  recorded in `partners.json`, on the partner page and in `COMMITMENTS.md` in the same change, before any new
  shipment is discussed. No additional hardware is promised at this stage.

OpenBridge commitments, in `COMMITMENTS.md` and checked by `tests/unit/test_partner_commitments.py`: keep every
ChinaPC credit and link, publish Day 14 and Day 30 with failures included, maintain this guide, add hardware-matrix
rows only after a passed run on the real W6, keep the W6 on the bench afterwards, and name ChinaPC explicitly in our
logs, CI output, benchmarks and commit messages.

## What to publish

The JSON and Markdown files the runner writes, the photos of the BIOS and the lamp, the firmware notes, and anything
that went wrong. They go in the [Day 14](DAY_14_REPORT.md) and [Day 30](DAY_30_REPORT.md) reports.
