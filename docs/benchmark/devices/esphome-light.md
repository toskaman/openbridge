# ESPHome Light (`esphome-light`)

**Emulator results: they measure OpenBridge's own code path, not the real device.**

| Operation | Attempted | OK / Verified | p50 (ms) | p95 (ms) | max (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| reads (`facts`) | 50 | 50/50 | 0.003 | 0.004 | 0.015 |
| writes (`set_reversible`) | 50 | 50/50 verified | 0.004 | 0.009 | - |
| undo (`undo`) | 50 | 50/50 exact | 0.002 | 0.003 | - |
| commands (executed, not verified) | 5 | 5/5 | - | - | - |

| Summary | Value |
| --- | --- |
| Label | `EMULATOR` |
| Success rate | 1.0000 |
| Refusals | 9/9 correct |
| Honesty | `pass` (a device that ignores a write is never reported done) |

Provenance: local run | commit `623e0fa` | 2026-12-06T11:20:28Z

## Real hardware

No real-hardware run recorded yet.
