# OpenBridge troubleshooting

> 🇫🇷 [Lire en français](TROUBLESHOOTING.fr.md)

Start every diagnosis with the read-only checks; they never touch a device:

```sh
python -m src.cli doctor                       # environment + model diagnostics
python -m src.cli models test --provider local # local Meta model reachability
python -m src.cli test smoke                   # fast offline smoke
python -m src.runtime.preflight                # pinned packages, adb, models, storage
```

Use `python3` instead of `python` on Linux/macOS where needed.

## Server won't start: port in use

The server binds loopback-only on port 18765 by default. If the port is taken:

```sh
python -m src.server --port 18799
```

Then open `http://127.0.0.1:18799`. Stop the server with Ctrl+C; it releases
its port and leaves no orphan process.

## Wrong Python version

OpenBridge needs Python 3.14 (CI-pinned 3.14.4; older versions untested
and unsupported) with the standard library only. If `doctor` reports a
mismatch, install a supported Python and re-run. The clean-room check
(`scripts/verify/clean_install_check.py`)
runs in an isolated venv with no third-party packages; any third-party import
at runtime is a bug — report which module failed.

## Offline demo blocked

```sh
python -m src.cli judge demo
```

`DEMO_COMPLETE` means all required checks passed. `DEMO_BLOCKED` names the
failing checks in its readiness counts (`n/m required checks passed`); fix
those checks and re-run. The demo needs no hardware, no models, and no
network. See [OFFLINE_DEMO.md](OFFLINE_DEMO.md).

## Local models unreachable

- Llama 3.2 3B must serve on `http://127.0.0.1:11437`, Glimmer 30B on
  `http://127.0.0.1:11438`. Start them with `python -m dev.start_local_meta`
  and `python -m dev.start_glimmer` (add `--pull-model` on first run).
- A digest mismatch means the installed model is not the pinned one; the
  broker refuses to treat it as the pinned model. Re-pull the exact pinned
  tag from `config/runtime_models.json`.
- Glimmer 30B needs about 14 GB of VRAM and host-specific tuning: full GPU
  offload can fail on pinned-CUDA-host allocation (pin fewer layers, e.g.
  `num_gpu=28`) and reasoning traces can exhaust the token budget (disable
  thinking for terse prompts). See [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md).
- Missing models are always reported as explicit diagnostics, never as
  silent failures.

## Connected AI not used

No paid model is built in. Pro / `CUSTOM` needs an AI you connected by hand
(`openbridge ai add …` or Settings → Connected AI). Check it with
`openbridge ai list` and `openbridge ai test NAME` (add
`--consent ALLOW-REMOTE` when it is not on this PC). `http://` is refused for
public hosts (use https), the key must be in the OS secret store or the
variable named by `--api-key-env`, and redirects are refused by design. See
[AI_PROVIDERS.md](AI_PROVIDERS.md).

## Android / adb issues

- `adb` must be on PATH (Android platform-tools). Without it, Android/TV
  features are disabled with an explicit diagnostic.
- Pairing codes are single-use and expire; `relay-pair-confirm` allows 5
  guesses per pending pairing, then invalidates it — start a fresh pairing
  and read the new on-screen code. The Companion app must be open on screen.
- A Galaxy Watch that dozes drops wireless adb; dispatch then raises
  `Relay unreachable` with the relay marked offline (never a phantom success
  receipt). Wake the watch and re-issue the command once it is awake.
- Pair requests are rate-limited to 1 per 5 s — wait and retry.

## What the Companion screen says after a press

The result line is written in the screen's language (French or English, as set on the Companion).

| Message | What happened | What to do |
|---|---|---|
| device not reachable; is it on and connected? | no link to the device (adb, Wi-Fi, relay) | turn it on, plug it in or run Discover on the Devices page |
| device did not answer just now; press again | the device was idle past its 60 s lease and `adb devices` did not list it | check the cable or Wi-Fi debugging, then press again |
| OpenBridge has not measured this setting yet | a read-only probe (volume range) failed or is not available on this route | run Discover on the Devices page, then press again |
| not allowed on this device yet (Devices page) | the link does not grant control | allow control for that device on the Devices page |
| turned off by your settings on the PC | a policy on the PC blocks it | change the setting on the PC |
| last try unclear; check the device, then press again | the previous run ended without a read-back | look at the device, then press again |

A device idle for more than a minute is re-checked with one `adb devices` before a press is refused, and a volume
slider measures the volume range once (read-only probe) the first time it is used.

## Companion app build

```sh
python -m dev.build_companion
```

Needs Android SDK build-tools 34 (`javac` → `d8` → `aapt2` → `zipalign` →
`apksigner`). The APK is a local build artifact (`artifacts/`, gitignored)
and is never bundled in the release zips; see the release's
`COMPANION_STATUS.md`. No third-party libraries are used.

## Bluetooth / Tuya optionals missing

- PC Bluetooth needs `bleak==3.0.2` (`pip install -r requirements-optional.txt`),
  or use an Android Companion relay instead — no PC adapter required.
- Tuya devices need `tinytuya==1.20.0` plus owner linking first
  (`python -m dev.tuya_link`). Unlinked devices are refused.

## Tuya local key rejected (InvalidKey, Err 904/914)

The robot answered but rejected the owner-linked local key. The update command
below makes no Tuya Cloud request; the 16-character key still comes from your
own Tuya IoT project. For the full DP map and the procedure for an unknown
model, see [TUYA_LOCAL.md](TUYA_LOCAL.md).

1. Find the device's 16-character local key in your own Tuya IoT project.
   Keep the config file private and out of Git: it will contain the local key.
2. Update the link without the cloud:
   - preferred: put `local_key` and a supported `profile` id (for example
     `tuya-vacuum-v1`) in the config, then run
     `python -m dev.tuya_link --config "<config>.json" --no-cloud`;
   - or pass it directly:
     `python -m dev.tuya_link --config "<config>.json" --local-key "<16-character key>"`
     (the key stays in shell history and the process list).
   Add `--no-verify` only when you cannot run the local handshake now; it writes
   the file without contacting the robot. If the key is known-good, check
   `protocol_version` in the config (usually 3.3, 3.4 or 3.5).

   Confirm the command prints `local handshake: OK` before restarting. If you
   used `--no-verify`, the first discovery performs that handshake. If code 2
   says `tinytuya` is missing, install `tinytuya==1.20.0`. For any other code 2,
   check `ip_address` and the local network first. If the robot is reachable, or
   discovery still reports InvalidKey, the key or protocol version is wrong.
3. Stop the running OpenBridge server or desktop app (Ctrl+C, or quit it), start
   it again (`python -m src.server` or `openbridge serve`), then rerun
   discovery so the adapter rereads the link. The file is
   `%LOCALAPPDATA%\OpenBridge\tuya.json` on Windows, or
   `~/.local/share/OpenBridge/tuya.json` elsewhere.
4. If it still fails, run `python -m src.cli doctor`. Never paste the local key
   or the full `tuya.json` into logs or issues.

## Where state lives

Per-user state (journals, reservations) lives under `%LOCALAPPDATA%\OpenBridge`
on Windows or `~/.local/share/OpenBridge` elsewhere. Temporary journals live
outside working state. Nothing is written outside these directories without
an explicit owner action.

## Still stuck

Re-run `python -m src.cli doctor`, copy its output, and note the exact
command, OS, Python version (`python --version`), and which step of
[QUICKSTART.md](QUICKSTART.md) failed. Honest failure output (refusals,
`UNCERTAIN`, `DEMO_BLOCKED`) is evidence, not a crash — include it verbatim.
