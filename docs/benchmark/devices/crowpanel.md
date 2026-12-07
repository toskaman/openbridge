# Elecrow CrowPanel Advance 4.3 (`crowpanel`)

**Emulator results: they measure OpenBridge's own code path, not the real device.**

| Operation | Attempted | OK / Verified | p50 (ms) | p95 (ms) | max (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| set_state round trip | 50 | 50/50 | 0.173 | 0.247 | 0.281 |
| poll round trip | 50 | 50/50 | 0.170 | 0.229 | 0.333 |
| tap delivery (exact once) | 50 | 50/50 | 0.163 | 0.275 | 0.519 |

| Summary | Value |
| --- | --- |
| Label | `EMULATOR` |
| Success rate | 1.0000 |
| Refusals | 5/5 correct |
| Honesty | `n/a` (CrowPanel uses RPC round trips without drop_writes simulation) |

Provenance: local run | commit `52120dd` | 2026-12-06T14:26:43Z

## Real hardware

### 2026-12-05 (REAL_HARDWARE)

- **ping_round_trip_ms.n**: 20
- **ping_round_trip_ms.p50**: 93.0
- **ping_round_trip_ms.p95**: 98.2
- **ping_round_trip_ms.max**: 105.6
- **refusals.total**: 2
- **refusals.correct**: 2
- **refusals.cases**: 9 tiles, exec.run rm -rf /
- **tile_loop.minutes**: 7
- **tile_loop.errors**: 0
- **taps_delivered**: 2
- **evidence**: [docs/evidence/crowpanel-43-05dec.md](../../evidence/crowpanel-43-05dec.md)
- **not_covered**: v5 sealed channel (panel is v4), Wi-Fi, ESP32-H2 module

### 2026-12-05 (REAL_HARDWARE)

- **approval_dialog.total**: 4
- **approval_dialog.correct**: 4
- **approval_dialog.cases**: approve, reject, on-screen timeout 8 s, touch orientation
- **reconnect_s.n_per_case**: 5
- **reconnect_s.board_reset_median**: 0.94
- **reconnect_s.gateway_restart_median**: 2.25
- **reconnect_s.master_restart_median**: 3.65
- **reconnect_s.recovered**: 15/15
- **tile_taps_no_crash**: 34
- **mic_record_3s_transfer_s**: 20.2
- **evidence**: [docs/evidence/crowpanel-43-features-05dec.md](../../evidence/crowpanel-43-features-05dec.md)
- **not_covered**: speaker sound (no speaker connected), ESP32-H2 module

### 2026-12-06 (REAL_HARDWARE)

- **channel**: sealed (also with a master that requires it)
- **ping_ms.n**: 20
- **ping_ms.p50**: 19.5
- **ping_ms.p95**: 20.0
- **ping_ms.max**: 20.6
- **reconnect_s.n_per_case**: 5
- **reconnect_s.board_reset_median**: 1.13
- **reconnect_s.gateway_restart_median**: 2.33
- **reconnect_s.master_restart_median**: 3.74
- **reconnect_s.recovered**: 15/15
- **forbidden_method_refused**: True
- **evidence**: [docs/evidence/crowpanel-43-features-05dec.md](../../evidence/crowpanel-43-features-05dec.md)
- **not_covered**: 24 h soak, rotation after 24 h or 1 GiB

### 2026-12-06 (REAL_HARDWARE)

- **channel**: sealed (require_sealed=True over Wi-Fi TCP and USB)
- **wifi_ping_ms.n**: 20
- **wifi_ping_ms.p50**: 4.46
- **wifi_ping_ms.p95**: 6.32
- **wifi_ping_ms.max**: 26.76
- **usb_ping_ms.n**: 5
- **usb_ping_ms.p50**: 19.5
- **usb_ping_ms.max**: 20.0
- **wifi_reconnect_s**: 1.41
- **wifi_record_500ms_bytes**: 16000
- **refusals.total**: 3
- **refusals.correct**: 3
- **refusals.cases**: exec.run, proc.list, reg.read
- **evidence**: [docs/evidence/crowpanel-43-wifi-06dec.md](../../evidence/crowpanel-43-wifi-06dec.md)
- **not_covered**: speaker sound (no speaker connected), 24 h soak
