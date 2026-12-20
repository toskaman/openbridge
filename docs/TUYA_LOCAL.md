# Tuya local vacuum: DP profile and unknown models

> 🇫🇷 [Lire en français](TUYA_LOCAL.fr.md)

OpenBridge reaches one owner-linked Tuya robot vacuum over the local network with
`tinytuya==1.21.2`. The adapter is
[`src/adapters/tuya_local.py`](../src/adapters/tuya_local.py). It is not a
generic Tuya cloud integration and it does not support every Tuya robot.

This page documents the current data-point (DP) profile, a safe way to capture a
`status()` dump, the steps to add a new model, and the compatibility limits. The
source code and tests are the source of truth; this page mirrors the current
profile. For a rejected local key, see [Troubleshooting](TROUBLESHOOTING.md). For
the wider device limits, see [Known limitations](KNOWN_LIMITATIONS.md).

## Beginner quick start: Wi-Fi sockets and smart plugs (100% local)

New to Tuya / Livoo Wi-Fi lamp sockets or smart plugs (for example **Livoo
TEA232**)? You do **not** need a Tuya IoT Cloud developer account, you never
have to copy-paste keys by hand, and the whole flow runs from the browser UI.

1. **Pair on your phone:** install **Smart Life** or **Tuya Smart** (do not use
   brand apps such as *Livoo Connect*), connect your phone to **2.4 GHz Wi-Fi**,
   and add your socket or plug in the app.
2. **Find your User Code:** in Smart Life / Tuya Smart, open **Me → Settings →
   Account and Security → User Code** and note your code (never share it
   publicly).
3. **Launch OpenBridge in 1 click:** double-click `Start OpenBridge.cmd` (or
   open **OpenBridge** from the Start menu; from a Windows source clone, run
   `.\scripts\run\run.ps1`). OpenBridge checks whether `http://127.0.0.1:18765`
   is already running and opens your browser automatically.
4. **Link in the UI (native SVG QR wizard):** click **Connect a device → Smart
   plug / bulb socket (Tuya)**, enter your User Code, and scan the native SVG
   QR code displayed in the browser using **Me → QR scanner** (top-right icon)
   in Smart Life / Tuya Smart. OpenBridge links your devices locally and saves
   the link outside the repository—zero Tuya IoT Cloud developer account, zero
   keys to copy-paste, and no `qrcode[pil]` dependency needed.
5. **Crucial tip if you see error `901` or `10054`:** **fully close
   (force-close) the Smart Life / Tuya Smart app** on your phone. Verified on
   real hardware (2026-12-20, 2 Livoo Wi-Fi sockets, protocol `v3.1`, DP `1`): a
   Tuya `v3.1` module only accepts **one** local TCP connection on port `6668`
   at a time, so leaving the mobile app open blocks OpenBridge.
6. **Control 100% locally (and other UI connectors):** once linked, OpenBridge
   drives your sockets and plugs directly from the UI over your home network
   with `openbridge-intent:latest` and no cloud round-trip. From the same
   **Connect a device** panel, you can also run the built-in **Home Assistant /
   Zigbee2MQTT** probe or flip the **Windows Bridge** toggle with zero CLI
   commands.

> **Privacy note:** never commit, paste, or share your `local_key`,
> `access_token`, real `<USER_CODE>`, client secret, or full MAC address in
> logs, screenshots, or issues.

### Advanced / CLI

Prefer the terminal or running from a source checkout?

1. **Install optional pinned Tuya packages** (off by default—zero automatic
   downloads):

   ~~~sh
   .\scripts\setup\setup.ps1 -WithTuya
   # or via pip:
   pip install -e ".[tuya]"
   ~~~

   This installs pinned `tinytuya==1.21.2` and `tuya-device-sharing-sdk==0.2.15`
   (no `qrcode[pil]` needed).
2. **Run the CLI QR wizard and control from the terminal:**

   ~~~sh
   python -m dev.tuya_link --qr-login <USER_CODE>
   openbridge ask "Turn off Living Room Light"
   openbridge ask "Turn on both lights"
   ~~~

3. **Data directory (`OPENBRIDGE_DATA_DIR` / `systemprofile`):** owner links
   (`tuya.json`) are saved outside the repository in `%LOCALAPPDATA%\OpenBridge`
   by default (override with `OPENBRIDGE_DATA_DIR`). Do not run `dev.tuya_link`
   or the server under the Windows `SYSTEM` account (which resolves to
   `C:\Windows\System32\config\systemprofile`), or set `OPENBRIDGE_DATA_DIR`
   explicitly so the UI and CLI read the same link file.

## What a DP is

A DP is one numbered data point in a device status. The DP number and value type
come from the device firmware. They are not a global Tuya standard: DP 14 can
mean suction on one robot and something else on another model. Never map a DP
by number alone.

The adapter uses `device_id`, `ip`, `local_key` and `version` from the owner
link. A schema-2 link also records a required `profile` id, and the adapter
selects that profile. It does not discover a model or product ID. The link file
can also record a `source` string, but the adapter ignores it.

Legacy links with no `schema` use `tuya-vacuum-v1`. A schema-2 link with a
missing, unknown or incomplete profile is refused before any device call. A
setting or command absent from the selected profile is also refused.

## Current DP profile

The shipped profile is `tuya-vacuum-v1`; a schema-2 link can select it by id.

`facts()` returns only the DPs that the robot reports. A missing DP is omitted
from the result; it is not an error for a read. The units below are the ones
OpenBridge attaches.

### Data points reported by `facts()`

| DP | Field | Unit | Notes |
|---:|---|---|---|
| 5 | `vacuum_status` | — | Robot state string, for example `charging`, `charge_done` or `cleaning` |
| 6 | `battery_level` | `%` | Battery level |
| 7 | `main_brush_life` | `%` | Main brush life |
| 8 | `side_brush_life` | `%` | Side brush life |
| 9 | `filter_life` | `%` | Filter life |
| 14 | `suction` | — | Suction level; also a reversible setting |
| 16 | `clean_time_min` | `min` | Cleaning time |
| 17 | `clean_area_m2` | `m²` | Cleaned area |
| 18 | `fault_code` | — | Numeric fault code; OpenBridge does not map the meaning |
| 20 | `water_level` | — | Water level; also a typed command |
| 24 | `work_mode` | — | Work mode; also a typed command |
| 104 | `volume` | — | Volume level; also a reversible setting |

The profile does not assume that every listed DP exists on every model. For
example, a robot without a water tank may omit DP 20.

### Reversible settings

Only two settings have an exact Undo path:

| Setting | DP | Allowed values | Behaviour |
|---|---:|---|---|
| `suction` | 14 | `gentle`, `normal`, `strong` | Read the old value, write, wait 1 s, read back, report `verified` |
| `volume` | 104 | `vol_mute`, `vol_normal`, `vol_max` | Read the old value, write, wait 1 s, read back, report `verified` |

A setting is refused before a write when it is not in the allowlist, its value
is invalid, a restore is already pending, the robot is busy, or the old DP is
missing. The busy states are `smart_clean`, `cleaning`, `mop_clean`,
`wall_clean`, `spot_clean` and `goto_charge`.

Only one restore can be pending per setting. A second change is refused until
the first is undone. Undo reads the current value before sending a write. If the
read-back does not match, the restore stays pending and the runtime reports
`RESTORE_NOT_EXACT`. Exact Undo is not a physical undo: it restores the previous
DP value, and the pending value does not survive a process restart.

### Typed commands

Clients never send raw DP numbers. These typed commands are the only command
surface:

| Command | DP | Allowed value | Read-back and effect |
|---|---:|---|---|
| `start` | 2 | `true` | Verified when DP 2 is `true` or status is busy |
| `pause` | 2 | `false` | Verified when status is `paused` or `standby` |
| `mode` | 3 | `smart`, `wall_follow`, `spiral`, `bow`, `partial_bow`, `mop`, `random`, `chargego` | Verified only if the device reports the same DP value |
| `dock` | 3 | `chargego` | Verified when status is `goto_charge`, `charging` or `charge_done` |
| `move` | 4 | `forward`, `backward`, `turn_left`, `turn_right`, `stop` | Momentary; a direction sends an automatic `stop` after at most 3 s |
| `seek` | 101 | `true` | Momentary; unverified |
| `empty_dust` | 102 | `true` | Momentary; unverified |
| `reset_side_brush` | 11 | `true` | Momentary; unverified |
| `reset_main_brush` | 12 | `true` | Momentary; unverified |
| `reset_filter` | 13 | `true` | Momentary; unverified |
| `water_level` | 20 | `closed`, `low`, `middle`, `high` | Verified only if the device reports the same DP value |
| `work_mode` | 24 | `both_work`, `only_sweep`, `only_mop` | Verified only if the device reports the same DP value |

The adapter reads status before every command. All typed commands are
irreversible and return `reversible: false`. The OpenBridge executor requires
owner consent for `tuya_command`; the low-level `command()` helper does not
check consent, so use it only through the runtime for an owner action.

`move` is time-capped at `MAX_MOVE_S` (3 s), even when a caller asks for a
longer move. A failed or unavailable read-back is reported as unverified, never
as a successful physical action.

### What the profile does not cover

- It does not discover a model or product ID. The link must name a profile.
- It ships one profile, `tuya-vacuum-v1`; it does not ship a separate map for
  another model.
- It does not support generic Tuya devices, cloud control, raw DP writes or
  unknown DPs.
- `facts()` hides DPs outside the selected profile's `read`; an unknown DP is
  visible only in a raw `status()` dump.
- It covers the `vacuum` category only.

## Compatibility and evidence

The optional dependency is pinned to `tinytuya==1.21.2`. `dev.tuya_link` writes
a protocol `version`, defaulting to `3.4`. The troubleshooting page also mentions
`3.3` and `3.5`, but those versions are not proven by the current profile tests.

| Operation | Status and evidence |
|---|---|
| Read the listed facts | Real hardware: status, battery, brush/filter life, suction, time, area, fault, water level, work mode and volume. See the [hardware receipt](evidence/receipts/tuya-hardware-receipt.json) and the [evidence registry](DEVICE_EVIDENCE.json). |
| Change suction and restore it exactly | Real hardware: a suction change and an exact Undo on the same robot, in the receipt. |
| Send `seek` | A real-hardware command was sent; it is recorded as `EXECUTED_UNVERIFIED`, not as a proven beep. |
| Start, pause and dock | README claim; the [video forensics record](evidence/02nov-vacuum-forensics.md) proves UI dispatch and device presence for start and dock, but not locomotion or docking travel, and it does not cover pause. |
| Mode, water level, work mode and resets | Unit-tested only; not sent to hardware. The [evidence registry](DEVICE_EVIDENCE.json) records this limitation. |
| Any other model | Not proven. |

The evidence record does not include a brand or model name, and the owner link
does not store one. The tests in
[`tests/fabric/test_tuya_local.py`](../tests/fabric/test_tuya_local.py) are
labelled `SIMULATED_VERIFIED`: they use fake devices, and no real robot runs in
CI. Do not treat those tests as hardware proof.

The main compatibility limits are:

- DP numbers, value types and enum values can differ by model and firmware.
- A model with a different DP map is not automatically supported.
- A protocol version or local-key mismatch fails before a useful read; see
  [Troubleshooting](TROUBLESHOOTING.md).
- The adapter needs a reachable local network device and an owner-linked key.
  It never extracts a key from the app, a cache or network traffic.
- Missing DPs are skipped for reads, but they block reversible settings. A typed
  command does not check that its DP exists before it sends the command.
- Exact Undo exists for two settings only, is single-session and single-slot,
  and is not a physical undo.
- A command can be sent but not confirmed. The result is then unverified.

## Capture a safe `status()` dump

Prerequisites:

1. Install the optional dependency: `pip install -e ".[tuya]"`
   (or install `tinytuya==1.21.2`).
2. Link the robot with `python -m dev.tuya_link --config "<config>.json" --no-cloud`
   first. The config must contain a supported `profile` id, for example
   `"profile": "tuya-vacuum-v1"`. The link file is outside the repository and
   contains the local key. If you use the Tuya cloud, omit `--no-cloud`. For a
   key or protocol error, see [Troubleshooting](TROUBLESHOOTING.md).

Run this from the repository root. It reads status only; it never calls
`set_value()`:

```python
from src.adapters.tuya_local import owner_link
import json
import tinytuya

link = owner_link()
if not link:
    raise SystemExit("No linked Tuya device; run python -m dev.tuya_link --config <config>.json --no-cloud first")

dev = tinytuya.Device(
    link["device_id"],
    link["ip"],
    link["local_key"],
    version=float(link["version"]),
)
dev.set_socketTimeout(4)
try:
    status = dev.status()
except Exception as exc:
    raise SystemExit(f"status() failed: {type(exc).__name__}") from None
if not isinstance(status, dict):
    raise SystemExit("status() did not return a dict")

print(json.dumps({
    "dps": status.get("dps", {}),
    "Err": status.get("Err"),
    "Error": status.get("Error"),
}, indent=2, sort_keys=True, default=str))
```

The output prints only the DP map and the error fields. It does not print the
local key, the device ID or an encrypted payload. The link object still holds
the key in memory; never print the whole object or the full `tuya.json`.

If `Err` is `904` or `914`, stop and follow the re-link procedure in
[Troubleshooting](TROUBLESHOOTING.md). Do not share a raw dump before you remove
identifiers or payloads that are not needed for the DP review. Never paste the
local key into a log or an issue.

Use the raw dump, not `facts()`, when you inspect an unknown model: `facts()`
hides every DP outside the current map.

## Add an unknown model

A successful dump is evidence for one device. It is not proof that a model is
supported. The adapter selects a profile from the link, and only
`tuya-vacuum-v1` is shipped. A second DP map must be added as a new profile, not
merged into the existing tables.

### Decide whether the current profile can work

| Result from the dump | Action |
|---|---|
| Every DP used by OpenBridge has the same number, type, enum spelling and meaning, and the read-only facts work | Test read-only first. The selected profile may work for this model. |
| A DP differs, or the model needs a DP outside the map | Stop. Do not add it to the global map. Add a new profile. |
| Two models use the same DP number for different functions | Stop. A global edit would corrupt one model. Add a new profile. |
| The owner replaces the only supported model | Treat it as a profile change, with tests and evidence. Do not overwrite `tuya-vacuum-v1`. |

### Profile selection

The selector is implemented:

- New links write `schema: 2` and a required `profile` id. `dev.tuya_link`
  refuses to write a link with a missing or unknown profile. Old links have no
  `schema`; `owner_link()` maps them to `tuya-vacuum-v1` as an explicit legacy
  path.
- `PROFILES` maps each profile id to `read`, `units`, `writable`, `commands`,
  `expect_status` and `busy`. The current constants are under
  `tuya-vacuum-v1` unchanged.
- `TuyaVacuum.__init__` selects `PROFILES[link["profile"]]` and raises
  `TuyaBlocked` when a schema-2 profile is missing, unknown or incomplete.
  `facts`, `set_reversible`, `undo` and `command` use `self.profile`;
  `command(vac, ...)` does not read the module globals.
- A setting or command that is absent from the selected profile is refused with
  `TuyaBlocked` before any write.
- The tests cover a legacy link, a known profile, a missing profile, an unknown
  profile, an incomplete profile and a setting or command absent from the
  selected profile. A legacy link keeps the current behavior.

A schema-2 link is fail-closed: the adapter never falls back to
`tuya-vacuum-v1` when its profile is missing or unknown. The link stores only
the profile id, so the adapter cannot prove that a known profile matches the
physical model; the owner must choose the profile measured for that model. A
profile whose map lacks a required setting, command or status DP is refused
before a write. To add another model, add a new profile; do not merge its map
into v1.

### Extend one profile

After the selector exists, extend the new profile:

1. add read-only DPs to its `read` and units to its `units`;
2. add a reversible setting only when read-back is exact and allowed values are
   known; add it to its `writable`;
3. add a typed command only after its meaning is known; add it to its `commands`
   and add an expectation to its `expect_status` when the device reports a
   lasting state;
4. add no raw DP write path.

Add fake-status tests for a present and a missing reversible DP, a busy refusal,
an exact and inexact Undo, invalid values, and command read-back. Use
[`tests/fabric/test_tuya_local.py`](../tests/fabric/test_tuya_local.py) as the
starting point.

If the current model works and the dump matches its map exactly, no code change
may be needed; verify it read-only and record the result. Otherwise adding the
model is a code and profile change, not a configuration change.

Record real evidence separately. Update the README claim and the
[evidence registry](DEVICE_EVIDENCE.json) only after a measured run on the real
model, with operations, an independent check and limitations. Follow the
[integration guide](INTEGRATE_YOUR_DEVICE.md); fake tests are not hardware
proof. Document the new profile in this page and keep the limits visible.

## Verify

Run the focused tests and the documentation checks:

```sh
python -m unittest tests.fabric.test_tuya_local -v
python -m unittest tests.unit.test_tuya_link -v
python -m unittest tests.unit.test_tuya_local_docs -v
python -m dev.check_docs
python -m unittest tests.unit.test_docs_bilingual -v
```

For a real-hardware run, keep the receipt and the measured limits. Do not edit
the generated hardware matrix by hand.
