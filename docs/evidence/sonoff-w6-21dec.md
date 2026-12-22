# SONOFF Zigbee on the W6 — adapter + live stack (2026-12-21)

- **Scope:** SNZB-04P door sensor, SNZB-03P motion sensor (joined on the bench
  Zigbee2MQTT), S60ZB plug + SNZB-02LD/SNZB-06P (emulator-covered).
- **Stack probed live on the W6 (2026-12-21):** Zigbee2MQTT `2.14.4`, bridge
  state `online`, coordinator SONOFF ZBDongle-E (EmberZNet `7.4.4 [GA]`, EZSP 13,
  COM3 CP210x `VID_10C4&PID_EA60` OK), devices joined: SNZB-04P and SNZB-03P
  (raw IEEE addresses deliberately not republished here — they stay in the
  local Zigbee2MQTT instance). Battery end devices
  were silent at probe time (`last_seen` empty) — they report on event.
- **Pairing/exercise:** the SNZB-04P was paired and exercised on this Zigbee2MQTT
  instance during the 2026-12-20/21 bench sessions (device joined and answering
  through the W6 stack).

## OpenBridge side (shipped 2026-12-21)

- `src/adapters/sonoff_zigbee.py` — typed parser for Zigbee2MQTT state payloads
  (identity keys stripped), emulator + MQTT transports, read-only sensors,
  opt-in reversible plug power with exact Undo.
- `src/fabric/sonoff_zigbee_ingest.py` — graph ingest with salted IEEE pseudonym.
- Discovery provider `sonoff_zigbee` (on by default, no-op until the server
  supplies devices from its MQTT client — server-side supply is the remaining
  wiring step, tracked in the partners audit report).
- Tests: `tests/partners/test_sonoff_zigbee.py` (32 tests: per-model parse from
  emulator-byte-faithful payloads, malformed-payload refusal, private-key
  stripping, plug reversible + exact Undo, sensor write refusal, ingest without
  raw IEEE, discovery branch) — **SIMULATED_VERIFIED** scope.

## Limitations / next live step

- Adapter-level reads against the physical SNZB-04P/03P through the W6 broker
  are pending a PC2 bridge-agent restart (the agent wedged on a foreground BLE
  scan during the 2026-12-21 audit; see `docs/partners/chinapc/DAY_14_REPORT.md`).
  The ready-to-run probe is in the owner handover pack.
- No SONOFF smart plug is on the bench, so plug power control is proven against
  the emulator only (S60ZB), not on a physical relay yet.
- Battery sensors report on change only; retained-state reads can be hours old —
  freshness is surfaced by the fabric observation timestamps, never fabricated.
