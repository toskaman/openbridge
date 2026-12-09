# Device Benchmark Reports

Rows labelled EMULATOR measure OpenBridge's own code path against an emulator, not the real device. Rows labelled REAL_HARDWARE come from recorded runs on real devices (see each report).

| Device | Label(s) | Success rate | Main op p95 | Refusals | Honesty | Report |
| --- | --- | ---: | ---: | ---: | --- | --- |
| `esphome-light` | EMULATOR | 1.0000 | 0.004 ms (read) | 9/9 | pass | [esphome-light.md](esphome-light.md) / [esphome-light.json](esphome-light.json) |
| `fritzbox-router` | EMULATOR | 1.0000 | 0.006 ms (read) | 4/4 | n/a | [fritzbox-router.md](fritzbox-router.md) / [fritzbox-router.json](fritzbox-router.json) |
| `openwrt-router` | EMULATOR | 1.0000 | 0.003 ms (read) | 4/4 | n/a | [openwrt-router.md](openwrt-router.md) / [openwrt-router.json](openwrt-router.json) |
| `crowpanel` | EMULATOR, REAL_HARDWARE | 1.0000 | 0.188 ms (set_state) | 5/5 | n/a | [crowpanel.md](crowpanel.md) / [crowpanel.json](crowpanel.json) |
| `heltec-lora` | EMULATOR | 1.0000 | 0.006 ms (read) | 10/10 | pass | [heltec-lora.md](heltec-lora.md) / [heltec-lora.json](heltec-lora.json) |
| `windows-agent-v5` | REAL_HARDWARE | n/a | n/a | n/a | n/a | [windows-agent-v5.md](windows-agent-v5.md) |
| `companion-phone` | REAL_HARDWARE | n/a | n/a | n/a | n/a | [companion-phone.md](companion-phone.md) |

Provenance: local run | commit `471d40b` | 2026-12-09T12:33:27Z

## Regenerate

```bash
python -m dev.device_bench --out docs/benchmark/devices --n 50
python -m dev.device_bench --check
```

## CI

The `bench` job in `.github/workflows/verify.yml` runs `python -m dev.device_bench --check` and uploads the generated reports as the `device-bench` artifact. Each report records the CI run URL and commit SHA. Real-hardware runs are curated separately in `hardware_runs.json`.
