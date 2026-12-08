# PICO OS 6 Companion deep test — 2026-12-08

**OFFICIAL_PLATFORM_EMULATOR, NOT PHYSICAL HARDWARE.** This run verifies the
Companion wire flow on the official PICO Emulator 6.2.1 (x86_64). It does not
claim a positive Bluetooth scan, a physical accessory, or a real device effect.

## Environment

- PICO Emulator 6.2.1, managed AVD `OpenBridge_PICO`, `emulator-5556` online.
- Companion APK built from source with `--software-rendering`:
  `openbridge-companion-software-rendering.apk`, SHA-256
  `019407df0ffb2c815f440f380be52288d3931015f40dac98a2808de3ef68e3ce`.
- OpenBridge server started by `scripts/verify/cloud_e2e.py` on port 18795 with
  an isolated temporary store.

## Result

`PASS` — verdict in [pico-emulator-deep-08dec.json](pico-emulator-deep-08dec.json).

The verifier passed every step: server startup, emulator discovery, APK install,
`CODE_SHOWN_ON_DEVICE`, on-screen code read, `PAIRED`, signed relay round-trip,
independent ADB oracle (`RelayService` + `tcp:47800` forward), and signed
refusal after `pm clear` revoked the pairing.

The signed round-trip returned a **signed refusal** (`Bluetooth is off on this
device`) rather than a successful BLE scan; this is the expected honest result
on the emulator. No physical BLE effect was observed or claimed.

## Reproduction

```bash
OB_BUILD_DIR=C:/Users/TheBox/ob-companion-build \
  python -m dev.build_companion --software-rendering
ANDROID_SERIAL=emulator-5556 python scripts/verify/cloud_e2e.py \
  --apk C:/Users/TheBox/ob-companion-build/openbridge-companion-software-rendering.apk \
  --out C:/Users/TheBox/ob-e2e-pico --port 18795
```

The raw UI dump, screenshot, server log and verdict are local; only the verdict
is committed here (the screenshot contains the emulator screen, not a secret).
