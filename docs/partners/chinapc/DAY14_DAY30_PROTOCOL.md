# ChinaPC W6: Day 14 and Day 30 data protocol

Exact data to capture on the real ChinaPC (SZBOX) W6 with the Sonoff ZBDongle-E, and where each value lands in the
[Day 14](DAY_14_REPORT.md) and [Day 30](DAY_30_REPORT.md) templates. Part of the
[ChinaPC W6 evaluation](README.md) ([issue #243](https://github.com/toskaman/openbridge/issues/243)).

> **Status: protocol ready, no measurement yet.** Nothing below has been run on the W6. Emulated tests of the runner
> (SIMULATED) check the measurement code only. A field that stays empty or `null` in a runner JSON is reported as
> not measured, never as zero and never as success.

## Common rules for both reports

| Captured item | Exact field or measure | Source | Unit | Lands in |
|---|---|---|---|---|
| Evidence file of a run | `artifacts/partners/chinapc/<phase>-<UTC>.json` and `.md` | Runner `write_report` | File name | Evidence column of the matching row |
| Run history | One `history.jsonl` line per run: `file`, `phase`, `status`, `finished`, `summary`; `power-before` is the exception (direct snapshot only, no report and no history line) | `python -m dev.w6_eval history` | One line per run, except `power-before` | Completeness check before filling any table |
| Hardware of the run | `measured_on`, default `ChinaPC W6 (Celeron N3450) + Sonoff ZBDongle-E` | `--measured-on` flag | Free text | Header of the evidence file; any other machine is named as itself |
| Run stamps | `started`, `finished` | Runner | UTC ISO | Evidence of the matching row |
| Home Assistant Core version | `ha_version` from `preflight` | `GET /api/config` | Version text | DAY_14 Setup |
| Active stack | `stack.zha`, `stack.z2m`, `stack.conflict`, `stack.active` | `preflight` and phases 1 and 2 only (absent from phase 3 and phase 4 JSONs) | Booleans and `zha`, `z2m`, `conflict` or absent | DAY_14 Results; DAY_30 stack row |
| Bridge state | `z2m.bridge`, `z2m.bridge_age_s`, `z2m.stale_suspect`, `z2m.error`, `z2m.channel`, `z2m.permit_join` | Topics `zigbee2mqtt/bridge/state` and `bridge/info`; present when collected in `preflight` and in the power snapshots (`before.z2m.*`, `after.z2m.*`), absent from the phase 1 and phase 2 JSONs | Text, seconds, boolean, channel, boolean | Evidence of the matching phase |
| Broker password | Never on the command line; env var via `--mqtt-password-env` | Operator terminal | No unit | Nowhere; security reminder only |

Never recorded in a published report, and kept only in the private bench notes when the bench needs them: the
Zigbee network key and the content of `coordinator_backup.json`, the Home Assistant long-lived token, the MQTT
password, device IEEE addresses (publish a count or a hash, never the raw address), and the LAN addressing beyond
what a command needs to reproduce. A runner JSON never contains the token or the password by construction; check
any file before publishing it anyway.

## Day 14 setup and firmware

| Data | Exact field or measure | Source | Unit | Lands in |
|---|---|---|---|---|
| W6 BIOS version | Version shown on the BIOS screen; no runner field | BIOS screen at boot | Version text | DAY_14 Setup |
| BIOS entry key | Key shown at boot, noted by hand | Boot screen | Key name | DAY_14 Setup, with the BIOS row |
| Exact menu path | Full path to the setting, for example under Chipset or Power, with a photo | BIOS screen | Text | DAY_14 Setup |
| Restore value | *Boot > State After G3* set to `S0 State` (often called *Restore on AC Power Loss*) | BIOS screen | Shown choice | DAY_14 Setup |
| Unattended boot test | OS shutdown, power cable pulled, reconnected, machine starts with no button press | Bench observation | Yes or no | DAY_14 Results phase 3; failure in What went wrong |
| Door sensor model | Model read on the device and in Home Assistant | HA Devices screen | Text | DAY_14 Setup |
| Plug model | Model read on the device and in Home Assistant | HA Devices screen | Text | DAY_14 Setup |
| HA entity ids | `--door` and `--plug` arguments, repeated as `door` and `plug` in the phase 1 and phase 2 JSONs only (`preflight` carries neither; power-before/power-after carry `door_id`/`plug_id` plus `door`/`plug` state objects in the snapshots, and phase 4 carries `plug` only) | Operator terminal | Entity ids | DAY_14 Setup and phase evidence |
| Home Assistant OS version | Version shown outside the runner | HA Settings, System, About | Version text | DAY_14 Setup (Core comes from `ha_version`) |
| Zigbee2MQTT version | `z2m.info.z2m_version` | Topic `zigbee2mqtt/bridge/info`, field `version` | Version text | DAY_14 Setup |
| Mosquitto version | No runner field | HA add-on page | Version text | DAY_14 Setup |
| OpenBridge version | Commit of the run | `git log -1` on the runner machine | Commit hash | DAY_14 Setup |
| ZBDongle-E USB placement | Port used, short extension cable, distance to USB 3 ports and Wi-Fi antenna, with a photo | Bench observation | Free text | DAY_14 Setup complement and For ChinaPC |
| Serial pinning path | Configured `/dev/serial/by-id/...` path in ZHA or Zigbee2MQTT | Stack configuration screen | Device path | DAY_14 Setup complement; rechecked after every cut |
| Zigbee `last_seen` setting | `advanced.last_seen` value in `configuration.yaml`, and `z2m_device_last_seen` in the probe | Z2M configuration screen; `diagnose` probe key | Setting text (`disable`, `ISO_8601`, `ISO_8601_local`, `epoch`) and boolean | DAY_14 Setup; a `last_seen_disabled` WARN in What went wrong when the payload carries none |
| Availability setting | `availability.enabled`, active timeout, passive timeout in minutes; device state as `z2m_device_availability` | Z2M configuration; topic `zigbee2mqtt/<device>/availability` | Booleans, minutes, `online` or `offline` | DAY_14 Setup; defaults (off, 10 min active ping, 1500 min passive) stated when kept |
| Coordinator backup file | `coordinator_backup.json` exists, its modification stamp, kept with the evidence and never published (it contains the network key) | Z2M data folder | Yes or no, UTC stamp | DAY_14 firmware row complement; only ember and zstack adapters write it, `ezsp` cannot |
| Recorder retention | `recorder.purge_keep_days` value set before Day 0 (40 or more for this bench; the default is 10, which would purge the Day 30 history before it is written up) | `configuration.yaml` on the W6 | Days, integer | DAY_14 Setup; the value is rechecked at period end in the manual terminal checks |
| W6 address stability | DHCP reservation for the W6 MAC (recommended) or a static address outside the DHCP pool; the reserved address kept in the private bench notes | Router DHCP table | Yes or no, mechanism named | DAY_14 Setup complement; the runner URL must not move between phases |
| Time sync on both machines | W6 clock synced (Home Assistant OS uses systemd-timesyncd, NTP from DHCP with a public fallback) and runner clock synced; offset at Day 14 measured at one instant on both | HA terminal (`timedatectl`) and runner terminal | Seconds of offset, synced yes or no | DAY_14 Setup complement; a large offset is a What went wrong entry because trial stamps cross machines |
| Zigbee2MQTT log to file | `advanced.log_directory` and rotation on, level recorded; the log file copied to the evidence at every incident before rotation overwrites it | Z2M configuration and data folder | Yes or no, level text | DAY_14 Setup complement; incident copies join the matching phase evidence |
| Transmit power | Effective `advanced.transmit_power` in dBm, default kept unless a measured reason is written down | Z2M configuration | dBm integer | DAY_14 Setup complement; raising it can make end-device answers stop reaching the coordinator |
| Child aging setting | Herdsman stack `END_DEVICE_POLL_TIMEOUT` value from `stack_config.json` when present; symptom to watch: sleepy device dropping 1 to 2 hours after joining with `0xe9` errors in the log | Z2M data folder | Integer or absent | DAY_14 Setup complement; a drop of that shape is a What went wrong entry with the log lines attached |
| Device firmware identifiers | `software_build_id` and `date_code` from the device payload (`z2m_device_software_build_id`, `z2m_device_date_code` probe keys); optional attributes, absence is normal | Topic `zigbee2mqtt/<device>` | Text or absent | DAY_14 Setup complement and battery row context |
| Firmware file and flow variant | Exact `.gbl` file name flashed, including any `hw` or `sw_flow` variant, and the flasher | Operator note at flash time | File name text | DAY_14 Setup firmware row |
| Network identity | `network.pan_id`, `network.extended_pan_id`, `network.channel` from `bridge/info`; never `network_key` | Topic `zigbee2mqtt/bridge/info` | Hex identifiers and channel | DAY_14 Setup; the key itself is recorded nowhere |
| Bench geometry | Dongle to door and dongle to plug distances, walls between, access point model, its 2.4 GHz channel and its distance to the dongle, with one annotated photo | Tape measure and bench observation | Metres, count, free text | For ChinaPC section |
| USB autosuspend state | Dongle `power/control` reads `on` in sysfs for the `10c4` (CP2102N, observed on the received W6) or `1a86` (CH9102F, other batches) device (exact command in the Day 30 manual checks) | HA terminal | `on` or `auto` | DAY_14 Setup complement; `auto` is a What went wrong entry with the remedy applied |
| Recorder after a cut | Database file present, no corruption error at startup, pre-cut backup present; when in doubt on the recovered database: stop Home Assistant, copy `home-assistant_v2.db` with its `-wal` and `-shm` side files together, run `sqlite3 <copy> "PRAGMA integrity_check;"` (must answer `ok`), and only then consider `.recover` into a new file | HA terminal and W6 files | Yes or no per point, command output kept | DAY_14 phase 3 evidence, or What went wrong with the output pasted |
| Firmware before, under ZHA | `--firmware` value, reported as `firmware.coordinator_firmware` | ZHA Configure diagnostics download: radio type and firmware | Version text | DAY_14 Setup firmware row |
| Firmware before, under Zigbee2MQTT | `firmware.firmware` in phase 2, `z2m.info.firmware` in preflight | Topic `coordinator.meta.revision` | Version text | DAY_14 Setup firmware row |
| Coordinator type | `firmware.coordinator_type` | Topic `coordinator.type` | Text, for example EmberZNet | DAY_14 Setup complement |
| Ember driver floor | Revision compared with 7.4.4 by `ember_firmware_ok` and `diagnose` findings `firmware_below_floor`, `firmware_warning` | Runner | NCP firmware version | What went wrong if below the floor |
| Firmware after update | Same field as before, read again after flashing | Same source as before | Version text | DAY_14 Setup firmware row |
| Update tool | Flasher from the Zigbee2MQTT adapter page or Sonoff's official tool, noted by hand | Tool screen, operator note | Free text | DAY_14 Setup firmware row |
| Zigbee network backup | ZHA backup downloaded before the stack switch; Zigbee2MQTT `coordinator_backup.json` refreshed after pairing (flashing a coordinator can erase its stored network) | ZHA Configure, Download backup; Z2M data folder | File kept with the evidence | DAY_14 What went wrong only if a restore is needed |
| Firmware match between phases | `comparison.firmware_match` | `compare` command | Boolean, or `null` when a revision is missing | DAY_14 comparison row |

The same firmware must serve phases 1 and 2. Zigbee2MQTT's `ember` driver needs NCP 7.4.4 or newer on the
ZBDongle-E, the older `ezsp` driver is deprecated, and `rtscts` must stay off: the board does not wire CTS and RTS,
so hardware flow control is not available on this dongle. Back up the Zigbee network before any firmware flash.

## Day 14 phases 1 and 2: ten trials each

Commands: `phase1 --door ... --plug ... --trials 10 --firmware "..." --confirm-lamp` under ZHA, then
`phase2 --door ... --plug ... --z2m-plug ... --mqtt-host ... --trials 10 --confirm-lamp` under Zigbee2MQTT.
Between trials: door closed, plug off. Latency is the plug `last_changed` minus the door `last_changed`, both
stamped by Home Assistant.

| Data | Exact field | Source | Unit | Lands in |
|---|---|---|---|---|
| Channel under Zigbee2MQTT | `z2m.channel` in `preflight` and the power snapshots (no channel field in the phase 1 or phase 2 JSONs); `diagnose` finding `zigbee_channel` | Topic `network.channel` | Channel number | DAY_14 comparison table, channel row to add |
| Channel under ZHA | No runner field; read on screen | ZHA network information or diagnostics | Channel number | Same row, ZHA column, marked manual |
| Local Wi-Fi channels | 2.4 GHz channel in use at the bench (`--wifi-channel` on `diagnose`), access point model, fixed 20 MHz width; the runner computes the guard or overlap in MHz (`channel_wifi_guard` or `channel_wifi_overlap` finding) | Operator radio tool; `diagnose` | Wi-Fi channel number, MHz of guard or overlap | DAY_14 For ChinaPC, channel rationale with the computed MHz values |
| Joining open | `z2m.permit_join` in `preflight` and the power snapshots (absent from the phase 1 and phase 2 JSONs); finding `permit_join_open` when true | Topic `permit_join` | Boolean | What went wrong if true outside a pairing window |
| Trial status | `trials[].status`: `VERIFIED`, `READBACK_MISMATCH`, `READBACK_TIMEOUT`, `NO_DOOR_EVENT`, `SKIPPED`, `CLOCK_SKEW`, `HA_UNREACHABLE` | Runner phase JSON | Enumerated text | DAY_14 Results |
| Trial latency | `trials[].latency_ms` | Difference of HA `last_changed` stamps | Milliseconds, rounded integer | ZHA vs Zigbee2MQTT table |
| Missing or skewed latency | `latency_ms` null with `latency_unavailable: true`, or `CLOCK_SKEW` with `raw_delta_ms` | Runner | Milliseconds, negative on a clock jump | What went wrong, exact reason |
| Trial stamps | `trials[].door_changed`, `trials[].plug_changed` | HA via the runner | UTC ISO | Detail in the phase JSON |
| Trial read-back | `trials[].readback.channel`, `trials[].readback.power`, `trials[].readback.age_s` on the Z2M channel | HA second read in phase 1; Z2M plug topic in phase 2 | Text and state | Definition of a passed trial per phase |
| Lamp seen on | `trials[].lamp_seen_on` | Operator prompt with `--confirm-lamp` | Boolean | Phase evidence |
| Failure reason | `trials[].reason`, plus `plug_state` on `READBACK_TIMEOUT` | Runner | Text | What went wrong, copied as-is |
| Trials and verified | `summary.trials` (target 10), `summary.verified` | Runner | Counts | Verified / trials row |
| Success rate | `summary.success_rate` | Runner | Ratio 0 to 1, 3 decimals | Comparison row |
| Latency summary | `summary.latency_ms.p50`, `.p95`, `.max`, `.min`, `.mean` | Runner, nearest-rank percentiles on verified trials only | Milliseconds | ZHA vs Zigbee2MQTT table |
| Failures by status | `summary.failures` | Runner | Count per status | Failures row |
| Lamp summary | `summary.lamp_seen_on.yes`, `.no` | Runner | Counts | Phase evidence |
| Phase document status | `status`, PASS only when every trial is verified | Runner | PASS or FAIL | Result column |

Comparison (`compare phase1.json phase2.json`): `comparison.zha` and `.z2m` side by side,
`comparison.same_devices`, `comparison.firmware_match`, `comparison.delta_ms.p50/.p95/.max` (Z2M minus ZHA),
`comparison.delta_success_rate`, and `comparison.verdict`. A verdict of `incomparable` (different entities or
different firmware) or `insufficient data` (under 5 verified trials per stack) is copied as-is, with no winner named.

## Day 14 phase 3: three power cuts

Per cut, in order: `power-before` with a distinct `--save` file per cut (the default `power-before.json` is
overwritten each run), cut the W6 power at the wall for 30 seconds touching nothing else, restore power, save the
USB list to a per-cut text file, then
`power-after --before ... --usb-list ... --trial` and open the door once when asked.

| Data | Exact field | Source | Unit | Lands in |
|---|---|---|---|---|
| Before snapshot | `before.taken_at`, `before.door.state`, `before.door.last_triggered`, `before.plug.state`, `before.automation.state`, `before.last_boot` | `power-before`, HA reads and System Monitor Last boot | UTC ISO and states | Attached to the cut's `power-loss` JSON |
| Plug setting before | `before.plug.power_on_behavior` | HA entity attributes or Z2M device page | `off`, `on` or `previous` | Phase 3 row |
| Bridge before | `before.z2m.bridge`, `before.z2m.channel`, `before.z2m.permit_join`, `before.z2m.info` | Topics `zigbee2mqtt/bridge/*` | Text, channel, boolean, object | Attached to the JSON |
| API wait | `readiness.api_wait_s` | `wait_ready`, first successful `GET /api/` | Seconds, poll resolution | Phase 3 row, one value per cut |
| Bridge wait | `readiness.z2m_wait_s` | First fresh, non-stale `online` | Seconds, `null` without a bridge | Phase 3 row under Z2M |
| Entities wait | `readiness.entities_wait_s` | First plug exit from `unavailable` and `unknown` | Seconds | Phase 3 row |
| Door and plug classes | `readiness.door_class` (`available`, `battery_unknown`, `unavailable`), `readiness.plug_class` | Runner classification | Enumerated text | Phase 3 row |
| Plug outcome | `readiness.plug_after_boot` (`expected`, `observed`, `class`) | Classification against the recorded setting | Text | Phase 3 row |
| Reboot check | `checks.rebooted_after_cut`, compared W6 stamp against W6 stamp | `before.last_boot` vs `after.last_boot` | Boolean | Phase 3 row |
| Other checks | `checks.api_back`, `checks.dongle_on_usb`, `checks.zigbee_devices_available`, `checks.automation_enabled`, `checks.automation_fired_after_boot`, `checks.plug_power_on_behavior`, `checks.z2m_bridge_back` | Runner | Booleans | Phase 3 row |
| Cut status | Document `status`: FAIL when any present check is false, INCOMPLETE when a required check is null, PASS otherwise; omitted optional checks (`checks.plug_power_on_behavior` when the after-cut setting is unknown, `checks.z2m_bridge_back` when the bridge was not online before the cut) do not block PASS | Runner | PASS, FAIL or INCOMPLETE | Phase 3 row as cut 1 of 3, 2 of 3, 3 of 3 |
| USB evidence | `usb_serial.dongle_present`, `.serial_paths`, `.by_id`, `.bare_ttyacm`, `.pinned`, `.drift_warning` | `usb.txt` from HA Hardware or `ha hardware info` | Booleans, path lists, warning text | Phase 3 row; drift warning in What went wrong |
| Uptime and clock flag | `uptime_s`, `clock_suspect` | Runner clock against W6 boot stamp | Seconds or `null` | Phase 3 complement |
| Recovery trial | `trial.status`, `trial.latency_ms`, `trial.readback` | One door opening after the return | As in phases 1 and 2 | Phase 3 row |
| Diagnosis on failure | `diagnosis.layers[]` (each layer carries `layer`, `name`, `status`, `findings` only), plus `diagnosis.faulty_layer`, `diagnosis.recovery` and `diagnosis.conflict` at diagnosis level | `diagnose` before touching anything | Layers 1 to 4, OBSERVED or INFERRED | What went wrong, with the `diagnose` file |

## Day 14 phase 4: OpenBridge on top

Command: `phase4 --plug switch.<plug> [--z2m-plug <name> --mqtt-host <w6>] --consent ALLOW`, plug off and door
closed at the start.

| Data | Exact field | Source | Unit | Lands in |
|---|---|---|---|---|
| Starting plug state | `plug_before` | HA read before the phase | `on` or `off` | Phase 4 row |
| Refusal without consent | `steps[consent_required].ok`, `.receipt_state`, `.errors[0]` | Executor | Boolean, `BLOCKED` expected | Phase 4 row |
| Change with consent | `steps[change_with_consent].ok`, `.uncertain`, `.receipt_state`, `.transaction_id`, `.readback` | Executor and independent read-back | Boolean, transaction id, state | Phase 4 row |
| Exact Undo | `steps[exact_undo].ok`, `.receipt_state`, `.restored`, `.expected` | Executor and HA read | Boolean, `REVERTED` expected | Phase 4 row |
| Skipped Undo | `steps[exact_undo].uncertain`, `.reason` | Runner: no blind undo or resend on an uncertain change | Boolean and text | What went wrong if present |
| Safety refusal | `steps[safety_refusal].ok`, `.receipt_state` | Executor, `unlock` request refused | Boolean, `BLOCKED` expected | Phase 4 row |
| Phase status | `status`, PASS only when all four steps are true | Runner | PASS or FAIL | Result column |

## Day 30: thirty days on the bench

### Continuous soak, one sample every 5 minutes

Command:
`python -m dev.w6_eval soak --door ... --plug ... --automation ... --boot-sensor ... [--temp-sensor ...] --mqtt-host ... --duration-h 720 --interval-s 300`.
Set 720 h and 300 s explicitly; the parser defaults are 24 h and 300 s. Each sample is flushed at once to
`artifacts/partners/chinapc/soak-<UTC>.jsonl`. The machine running the soak stays on. Any gap reads directly in the
successive `taken_at` stamps. Alongside it, the OpenBridge CLI soak
(`python -m src.cli ha soak --entity switch.<plug> --consent ALLOW`) exercises controllable devices with read-back
and exact Undo; its JSON summary joins the same evidence folder.

| Data | Exact field | Source | Unit | Lands in |
|---|---|---|---|---|
| Sample stamp | `taken_at` per JSONL line | Runner machine | UTC ISO | Base of every Day 30 count |
| API reachable | `api_ok`, `api_error` truncated to 120 chars | `GET /api/` per sample | Boolean and text | Soak row; `api_down` intervals in the reboots row |
| Door sample | `door.state`, `door.last_changed`, `door.battery`, `door.linkquality` when HA exposes them | HA via the runner | Text, UTC, raw attribute values | Tag counts; battery row below |
| Plug sample | `plug.state`, `plug.last_changed`, `plug.power_on_behavior` | HA via the runner | Text, UTC, setting | Tag counts |
| Automation sample | `automation.state`, `automation.last_changed` | HA via the runner | Text, UTC | Tag counts |
| Last boot known | `last_boot` | System Monitor Last boot sensor | UTC ISO as state text | Reboot detection |
| CPU temperature | `cpu_temp`, only with `--temp-sensor` and a readable value | Designated HA sensor; unit checked on screen | Degrees as exposed by HA, usually Celsius | Temperature row below, or explicit no-sensor mention |
| Bridge sample | `bridge`, `bridge_stale_suspect`; both absent from every sample when the broker is unreachable at soak start | Bridge topic and freshness cross-check | Text and boolean | Tag counts |
| Sample tags | `tags[]`: `api_down`, `door_unknown`, `door_unavailable`, `plug_unavailable`, `automation_off`, `bridge_offline`, `bridge_absent`, `bridge_stale`; the `bridge_*` tags are absent (like `bridge`/`bridge_stale_suspect`) when the broker is unreachable at soak start | Runner, per sample; an `api_down` sample carries no other reads | Enumerated texts | Failure table by tag below |
| Sample counts | `soak.samples`, `soak.api_ok_samples`, `soak.api_availability` | Runner summary | Counts and ratio 0 to 1 (4 decimals, per sample, not per second) | Soak row |
| Soak window | `soak.started`, `soak.finished`, `soak.duration_s`, `soak.interval_s` | Runner | UTC ISO and seconds | Days in service row |
| Reboots seen | `soak.reboots_seen`, `soak.last_boot_values` | Successive distinct `last_boot` values minus one | Count and UTC list | Unplanned reboots row, crossed with the operator log |
| Failures by tag | `soak.tag_counts` | Runner | Samples per tag, neither durations nor distinct episodes | Failure table by tag below |

### Operator log: what a 5-minute sampler cannot count

The sampler does not count door openings or automation misses. Those come from the daily operator log and the HA
History and Logbook views, dated in UTC.

| Data | Measure | Source | Unit | Lands in |
|---|---|---|---|---|
| Reception date | Day 0 noted on arrival | Operator log | UTC date | Days in service, with `soak.started` and `soak.finished` |
| Days in service | Reception to period end, crossed with the soak window | Operator log and soak summary | Days | Days in service row |
| Retained stack and why | Final ZHA or Zigbee2MQTT choice with its Day 14 reason | Operator decision, `comparison` evidence, last `preflight` | Text | Stack in use row |
| Door openings | `off` to `on` transitions of the door entity over the period | HA History on the door entity, operator count | Count | Automation row: openings |
| Plug confirmations | Plug `off` to `on` transitions following an opening inside the automation window | HA History on the plug, Logbook of the automation | Count | Automation row: plug on |
| Automation misses | Openings with no confirmed plug action, each one dated | Operator log and HA History | Count plus detail | Automation row: misses |
| Planned cuts | Each deliberate cut dated, with its `power-loss` evidence when instrumented | Wall cut on the W6, operator log | Count | Power cuts row, planned count |
| Unplanned cuts | Each undesired cut dated, cause known or unknown; bench target: 20 recorded cuts in total | Operator log | Count | Power cuts row, unplanned count |
| Auto-boot, strong proof | `checks.rebooted_after_cut` true in the cut's `power-loss` JSON | Phase 3 replayed on the cut | Count | Auto-boot each time, strong proof |
| Auto-boot, weak proof | New `last_boot` value in the soak after the logged cut instant | Soak JSONL | Count | Auto-boot each time, weak proof, kept separate |
| Dongle lost after reboot | Dated events with `usb_serial.dongle_present` false or `diagnose` layer 4 FAIL on `zbdongle_e_usb` | `power-after` and `diagnose` rerun after each abnormal reboot | Event count | ZBDongle-E lost row |
| Unplanned reboots and freezes | Reboots uncorrelated with a logged cut, `api_down` clusters and `taken_at` gaps; the runner has no freeze counter | Soak summary, JSONL, operator log | Count and UTC intervals | Unplanned reboots row |
| Updates in the period | One line per update: date, component, version before and after | HA About and add-on pages; `ha_version`, `z2m.info.z2m_version` or `z2m.info.firmware` in a `preflight` before and after | Version texts | Updates row |
| Bench environment | Ambient temperature notes if taken, mains adapter model, Ethernet link as negotiated | Bench observation, HA System Monitor where available | Free text | For ChinaPC section |
| Manual terminal checks | After the first cut and at period end: recorder database file present with size, `-wal` and `-shm` side files, `sqlite3 home-assistant_v2.db "PRAGMA integrity_check;"` answer, corruption lines in the HA log; dongle autosuspend via `for d in /sys/bus/usb/devices/*/; do grep -lE '10c4|1a86' $d/idVendor >/dev/null 2>&1 && cat $d/power/control; done` (must read `on`); disk usage and recorder file size growth since Day 14 | HA terminal on the W6 | Sizes, `ok` or error text, `on` or `auto`, short excerpts | Phase 3 evidence or What went wrong |

### Battery, temperature and failures by tag

| Data | Measure | Source | Unit | Lands in |
|---|---|---|---|---|
| Door battery at start | First numeric `door.battery` of the JSONL, or Day 14 screen reading | Soak or HA screen | Raw HA value, usually percent | Battery row to add in DAY_30 |
| Door battery at end | Last numeric `door.battery`, with the start-to-end delta written out | Soak or HA screen | Same unit as start | Same row |
| Battery not exposed | `door.battery` absent from samples | Soak | Explicit mention, never zero | Same row |
| Temperature min and max | Min and max of numeric `cpu_temp` samples, computed by the operator from the JSONL (the soak summary does not compute them), with the sample count | Soak JSONL, only with `--temp-sensor` | Degrees as exposed | Temperature row to add, or explicit no-sensor mention |

Per tag of `soak.tag_counts`, report the sample count, the first and last `taken_at` in the JSONL, and the
approximate duration (count times `interval_s`, stated as approximate to one sample):

| Tag | Meaning at sample time | DAY_30 home |
|---|---|---|
| `api_down` | `GET /api/` failed; other reads absent from the sample | Reboots and cuts rows, with intervals |
| `door_unknown` | Door in `unknown`; compatible with a sleeping battery sensor after a reboot | Automation row context, reboot detail |
| `door_unavailable` | Door unavailable or unreadable | Automation row: misses |
| `plug_unavailable` | Plug unavailable or unknown | Automation row: misses |
| `automation_off` | Automation read in a state other than `on` | Automation row: misses |
| `bridge_offline` | Bridge read `offline` | Dongle lost row context, soak summary |
| `bridge_absent` | No bridge state after subscribing | Same |
| `bridge_stale` | `online` retained but stale-suspect | Same row, never counted as a healthy bridge |

### Recovery metrics computed from the evidence

These numbers are computed by the operator from the JSONL and the power-loss files, never invented; each states
its denominator. A 5-minute sampler bounds every duration to plus or minus one sample interval.

| Metric | Exact computation | Unit | Lands in |
|---|---|---|---|
| Incident episodes per tag | Runs of consecutive samples carrying the tag count as one episode; the count is the number of runs, not samples | Count | Failure table by tag, next to the sample count |
| Observed API availability | `soak.api_ok_samples / soak.samples` (already in the summary; sample-weighted, gaps in `taken_at` widen the uncertainty) | Ratio 0 to 1 | Soak row |
| Recovery time per cut | `readiness.entities_wait_s` of that cut: from power restore until the plug first answers, the moment the bench is functionally back, not only the API | Seconds | Phase 3 rows, then averaged over the Day 30 cuts |
| Mean recovery time | Mean and worst `entities_wait_s` over every instrumented cut of the period | Seconds | Power cuts row: mean and worst recovery |
| Battery drain rate | `(battery at start - battery at end) / days in service`, from the battery row values | Percent per 30 days, with both readings and dates written | Battery row |
| Recorder growth | Database file size at period end minus at Day 14 | Megabytes over 30 days | Manual terminal checks evidence |

### OpenBridge repeated on the final setup

| Data | Exact field | Source | Unit | Lands in |
|---|---|---|---|---|
| Phase 4 at period end | Same `steps[]`, `plug_before`, `status` fields as Day 14, on the retained stack | `phase4` run | PASS or FAIL per run | Phase 4 repeated row |
| Phase 4 runs in the period | Count of `phase4` lines in `history.jsonl`, plus manual runs from the operator log | `history` command and log | Count | Same row, numerator and denominator |
| Exact Undo rate | Runs with `steps[exact_undo].ok` true over runs where the step was not skipped for uncertainty; operator-computed, no runner aggregate exists | Period `phase4` JSON files | Ratio with both numbers written | Exact Undo rate row |
| Safety refusals held | Runs with `steps[safety_refusal].ok` true and `receipt_state` BLOCKED, plus manual attempts from the log | Phase 4 JSON files and log | Held over total | Safety refusals row |
| Continuous soak summary | `soak.samples`, `soak.api_ok_samples`, `soak.api_availability`, `soak.tag_counts`, `soak.reboots_seen` | Runner summary and `soak_file` | Counts and ratio | Home Assistant soak row |
| CLI soak summary | `actions`, `verified`, `verified_pct`, `undo_exact_pct`, `by_action` from the `ha soak` result | `python -m src.cli ha soak --entity ... --consent ALLOW` | Counts and percents | Same row, as a second evidence line |

## Verdict rules and return to ChinaPC

- Day 14 verdict: written only from the filled tables (latencies, three cuts, phase 4), each cell linked to its
  runner file. No cell is filled from an emulator or an estimate.
- Day 30 verdict: written only from the filled tables (soak, cuts, battery, temperatures, tags).
- Return to ChinaPC: observed facts only (default BIOS value met, ZBDongle-E placement, retained channel,
  thermals when `cpu_temp` exists, missing documentation), in the For ChinaPC section of each report.
- Every FAIL, INCOMPLETE, `CLOCK_SKEW`, layered diagnosis and workaround is logged in the order it happened.
- A result counts only on the real ChinaPC W6 with the real Sonoff ZBDongle-E. Anything measured elsewhere is
  declared with `--measured-on` and fills no cell of either report.
