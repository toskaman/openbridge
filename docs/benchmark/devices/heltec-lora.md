# Heltec WiFi LoRa 32 V4R8 (`heltec-lora`)

**Emulator results: they measure OpenBridge's own code path, not the real device.**

| Operation | Attempted | OK / Verified | p50 (ms) | p95 (ms) | max (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| reads (`facts`) | 50 | 50/50 | 0.005 | 0.006 | 0.012 |
| writes (`set_reversible`) | 50 | 50/50 verified | 0.009 | 0.044 | - |
| undo (`undo`) | 50 | 50/50 exact | 0.004 | 0.007 | - |
| commands (executed, not verified) | 4 | 4/4 | - | - | - |

| Summary | Value |
| --- | --- |
| Label | `EMULATOR` |
| Success rate | 1.0000 |
| Refusals | 10/10 correct |
| Honesty | `pass` (a device that ignores a write is never reported done) |

Provenance: local run | commit `471d40b` | 2026-12-09T12:33:27Z

## Real hardware

No real-hardware run recorded yet.
