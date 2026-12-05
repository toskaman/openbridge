# Elecrow CrowPanel Advance 4.3 (`crowpanel`)

**Emulator results: they measure OpenBridge's own code path, not the real device.**

| Operation | Attempted | OK / Verified | p50 (ms) | p95 (ms) | max (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| set_state round trip | 50 | 50/50 | 0.191 | 0.239 | 0.258 |
| poll round trip | 50 | 50/50 | 0.169 | 0.214 | 0.236 |
| tap delivery (exact once) | 50 | 50/50 | 0.172 | 0.195 | 0.213 |

| Summary | Value |
| --- | --- |
| Label | `EMULATOR` |
| Success rate | 1.0000 |
| Refusals | 5/5 correct |
| Honesty | `n/a` (CrowPanel uses RPC round trips without drop_writes simulation) |

Provenance: local run | commit `04c4f28` | 2026-12-05T19:11:55Z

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
