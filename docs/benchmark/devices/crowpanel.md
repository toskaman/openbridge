# Elecrow CrowPanel Advance 4.3 (`crowpanel`)

**Emulator results: they measure OpenBridge's own code path, not the real device.**

| Operation | Attempted | OK / Verified | p50 (ms) | p95 (ms) | max (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| set_state round trip | 50 | 50/50 | 0.224 | 0.291 | 0.343 |
| poll round trip | 50 | 50/50 | 0.232 | 0.318 | 0.728 |
| tap delivery (exact once) | 50 | 50/50 | 0.251 | 0.327 | 0.709 |

| Summary | Value |
| --- | --- |
| Label | `EMULATOR` |
| Success rate | 1.0000 |
| Refusals | 5/5 correct |
| Honesty | `n/a` (CrowPanel uses RPC round trips without drop_writes simulation) |

Provenance: local run | commit `c17b7a3` | 2026-12-05T22:51:29Z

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
- **not_covered**: speaker sound (no speaker connected), v5 sealed channel on the ESP32, ESP32-H2 module
