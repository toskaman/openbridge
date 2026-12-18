# Emulator validation and new-client journeys — 2026-12-18

SIMULATED / EMULATED throughout: every result below ran against loopback
sockets, in-repo emulators or fake installations. Nothing here is a physical
hardware proof, and nothing below fills a cell of the device evidence
registry or the hardware test matrix.

## Scope

Hardware whose physical proof is still pending, exercised as far as
emulation allows:

- Home Assistant devices (physical host still pending; simulated HA only);
- MQTT gateway and AirGradient MQTT ingest (no live broker run yet);
- Cast/DLNA receivers (wire emulators only);
- Elecrow CrowPanel LAN bridge (ESPHome path and sealed path);
- ESPHome lights, OpenWrt and FRITZ!Box routers (adapters written,
  emulator-validated, hardware runs pending);
- BridgeWindows agents (loopback; no XP/Win7 re-proof, no 24 h soak);
- Shelly H&T Gen3 cadence paths.

Plus the full new-client journey twice (POSIX installer, Windows bundle
installer) with the first backup/restore and uninstall on the installed copy.

## Emulator and interop batch

One run of 30 test modules (376 tests):

`tests.fabric.test_home_assistant`, `tests.fabric.test_mqtt`,
`tests.fabric.test_mqtt_airgradient`, `tests.fabric.test_mqtt_z2m_sensors`,
`tests.partners.test_airgradient_one`, `tests.partners.test_crowpanel`,
`tests.partners.test_crowpanel_audio`, `tests.partners.test_crowpanel_confirm`,
`tests.partners.test_esphome_light`, `tests.partners.test_fritzbox_router`,
`tests.partners.test_openwrt_router`, `tests.partners.test_shelly_ht_g3`,
`tests.partners.test_shelly_ht_g3_commission`,
`tests.runtime.test_crowpanel_bridge`,
`tests.runtime.test_media_routing_cast_dlna`,
`tests.runtime.test_windows_bridge`,
`tests.runtime.test_windows_bridge_sealed`, `tests.unit.test_cast_adapter`,
`tests.unit.test_crowpanel_media`, `tests.unit.test_dlna_adapter`,
`tests.unit.test_esphome_light_interop`,
`tests.unit.test_fritzbox_interop`, `tests.unit.test_ha_ingest_interop`,
`tests.unit.test_ha_say`, `tests.unit.test_ha_soak`,
`tests.unit.test_mqtt_cli`, `tests.unit.test_openwrt_interop`,
`tests.unit.test_shelly_cadence`,
`tests.unit.test_shelly_cadence_simulated`,
`tests.unit.test_windows_bridge_security`.

Result: 373 passed, 3 errors — all three in
`tests/runtime/test_crowpanel_bridge.py`, the owner's in-progress hardening
tests expecting `auth_token=`, Bearer auth, an HTTPS listener and https
client calls that the committed bridge did not implement yet.

### CrowPanel bridge Bearer/TLS implemented to that spec

`src/runtime/crowpanel_bridge.py` now provides:

- `Authorization: Bearer <token>` accepted next to `X-OpenBridge-Token`;
  failures answer 401 with `WWW-Authenticate: Bearer`;
- `OB_CROWPANEL_TOKEN` environment alias next to
  `OPENBRIDGE_CROWPANEL_TOKEN`;
- opt-in TLS listener: explicit `ssl_context`, or `tls_cert`/`tls_key`, or
  `OB_CROWPANEL_TLS` with `OB_CROWPANEL_TLS_CERT`/`_KEY` (TLS >= 1.2);
  requesting TLS without a context or certificate raises `ValueError`
  (fail-closed, never a silent plain-HTTP fallback);
- https client calls in `push_message_to_crowpanel`,
  `trigger_crowpanel_sync` and `read_crowpanel_h2` (scheme in the target or
  `https=True` or the TLS env flag), with an explicit or default client
  context, Bearer + `X-OpenBridge-Token` headers when a token is given, and
  the hardened no-proxy/no-redirect opener preserved (the existing redirect
  refusal test still passes).

Re-run: `tests.runtime.test_crowpanel_bridge` — 32/32 OK.

Independent loopback TLS probe (real sockets, self-signed certificate):
a push with a trusting context succeeded and the server saw both auth
headers; the same push with a default (non-trusting) context was refused
with `CERTIFICATE_VERIFY_FAILED`. The ESPHome panel firmware path itself
remains plain HTTP on the LAN; TLS protects bridge-to-client links that
support it.

## New-client journeys

### POSIX installer (Git Bash, virgin folders)

`scripts/install/install.sh` with `OB_SOURCE_DIR` pointing at this checkout,
an empty `OB_HOME`/`OB_BIN` and a throwaway `LOCALAPPDATA`:

- installer completed, including its offline demo check (`DEMO_COMPLETE`);
- installed copy reports `edition: demo`, version `0.7.0`;
- server started from the installed launchers answered
  `GET /api/v2/whats_new?n=1` with the 2026-12-18 entry;
- on the installed copy: `backup` produced a zip without the seeded
  `.vault.key`; `restore` without consent exited 5; with the preview-bound
  consent it restored the seeded state and left one
  `backups/pre-restore-*` snapshot;
- `uninstall.sh --purge-data` then removed the application, launchers and
  data.

### Windows bundle installer (PowerShell, virgin LOCALAPPDATA)

Bundle built with `scripts/release/build_windows_bundle.py --smoke` from a
clean worktree at the committed HEAD (`7d4807bee`): 19,563,685 bytes,
SHA-256 sidecar written, embedded-Python smoke demo passed. Building the
bundle from the dirty working tree fails its smoke test because the
owner's uncommitted `src/runtime/edition.py` changes import an untracked
`src.runtime.license` module that `git ls-files` correctly excludes —
recorded here so nobody debug-hunts it later: build release bundles from a
clean committed tree.

Installed with `OB_SOURCE_ZIP` into a throwaway `%LOCALAPPDATA%`:

- installer checks passed including `DEMO_COMPLETE`; `EDITION` = demo;
- bundled Python reports version `0.7.0`; bundled `backup` exited 0;
- server from the installed copy answered HTTP 200 and wrote its banner
  into the rotating log under the throwaway data root;
- `uninstall.ps1` removed the application folder, the Start menu shortcut
  and the user PATH entry, kept the data; a second purge-only run removed
  the data (the shortcut used for the check was the real one: the probe
  backed it up first and restored it afterwards).

### Browser simulation

`site/try.html` served over local HTTP: 200 with the simulation title.
JavaScript interaction was not driven by a browser in this run; the
simulation logic itself is covered by the repository test suites.

## Bugs found by the journey and fixed in the same wave

- `restore` consent errors buried the hash mid-sentence, where terminal
  wrapping split it; the message now prints the full re-run command on its
  own line.
- Both uninstallers refused a data purge once the application was already
  removed; a purge-only run is now accepted.
- `CrowPanelBridge` lacked the Bearer/TLS surface its hardening tests
  specify (above).

## Full suite run (same day, started before the CrowPanel fix)

`python -m unittest discover -s tests`: **4448 tests in 3821.75 s —
FAILED (failures=8, errors=10, skipped=2)**, exit code 1.

Breakdown against the previously recorded residual set (6 failures /
8 errors in the 2026-12-14 wave):

- 3 CrowPanel bridge errors: the suite process had already imported the
  pre-fix bridge when the Bearer/TLS implementation landed; targeted
  re-run after the fix is 32/32 green (above).
- 2 failures from this wave, both fixed and re-verified targeted after
  the suite finished: `test_disabled_by_env` (the log installer checked
  idempotency before the disable env var; now env first, plus test
  isolation against a tee installed by an earlier test in the same
  process — verified by a pollution simulation: `owner_server` first,
  then the whole rotating-log suite, green) and
  `test_check_passes_on_repository` (README hardware rows changed
  without updating `docs/DEVICE_ROWS.json`; rows now match the JSON,
  with a new `received_setup_pending` state for ChinaPC and AirGradient
  moved to the canonical `real device` wording its verified evidence
  supports).
- The rest is the recorded owner work-in-progress residual set
  (intent-model evaluation intentionally red, Glimmer/Meta model
  selection mismatches, committed OpenAPI spec drift) plus 2 live-probe
  errors: `test_ollama_live_probe` timed out waiting for the local model
  endpoint (`TimeoutError` in `getresponse`), the same saturation that
  made every intent-eval warm-up time out at 180 s during this run; the
  isolated re-run timed out identically. Untouched code path,
  environmental.
- The full suite was **not** re-run after the wave-3 fixes (64 minutes);
  the fixed areas were re-run targeted and green, as listed above.

## Still pending (not claimed)

- Physical Home Assistant host run (ChinaPC W6 being finished; devices on
  hand): phases 1–4, power-loss reboot, exact Undo on physical Zigbee.
- Live MQTT broker run for AirGradient ingest and the MQTT gateway;
  real Cast/DLNA receiver and renderer run.
- CrowPanel second-day badge run and ESP32-H2 physical run; Arduino ESP32
  BridgeWindows agents still on the v4 transport; XP/Win7 re-proof on the
  current builds; 24 h BridgeWindows soak; nightly hardware bench schedule.
- Real Linux/macOS host execution of `install.sh`/`uninstall.sh` (proven
  under Git Bash on Windows and by POSIX syntax check only).
- Signed native installers and a flashable mini-PC image (product work,
  not validation).
