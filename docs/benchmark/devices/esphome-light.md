# ESPHome Light (`esphome-light`)

**Emulator results: they measure OpenBridge's own code path, not the real device.**

| Operation | Attempted | OK / Verified | p50 (ms) | p95 (ms) | max (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| reads (`facts`) | 50 | 50/50 | 0.002 | 0.004 | 0.020 |
| writes (`set_reversible`) | 50 | 50/50 verified | 0.004 | 0.006 | - |
| undo (`undo`) | 50 | 50/50 exact | 0.002 | 0.003 | - |
| commands (executed, not verified) | 5 | 5/5 | - | - | - |

| Summary | Value |
| --- | --- |
| Label | `EMULATOR` |
| Success rate | 1.0000 |
| Refusals | 9/9 correct |
| Honesty | `pass` (a device that ignores a write is never reported done) |

Provenance: local run | commit `04c4f28` | 2026-12-05T19:11:55Z

## Real hardware

No real-hardware run recorded yet.
