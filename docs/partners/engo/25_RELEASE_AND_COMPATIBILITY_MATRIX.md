# ENGO release and compatibility matrix

> State on 8 December 2026. "Tested" means tested in the category written next to it; **two VERIFIED
> phone-path runs on a physical ENGO 3 exist (26–27 Nov 2026); the PC-Bluetooth path is untested.** Firmware
> support is never claimed without ENGO confirmation.

## Glasses

| Model | Rendering target | Emulator (HUD Studio) | Real hardware |
|---|---|---|---|
| ENGO 3 / ENGO 3 Photochromic | 304 × 256, colour | Tested (`--model "ENGO 3"`) | **Phone path: 2 VERIFIED runs** (26–27 Nov 2026); PC-Bluetooth not tested |
| ENGO 3 Titanium | 304 × 256, colour | Tested as ENGO 3 | Not tested |
| ENGO 2 | 304 × 256, monochrome | Tested (`--model "ENGO 2"`) | Not tested |
| ENGO 1 | 304 × 256, monochrome | Not tested separately | Not tested |

| Firmware | Status |
|---|---|
| Any ENGO / ActiveLook firmware | Unknown until read from the pair (Device Information service). Command set assumed from the public ActiveLook API documentation; to confirm with ENGO / Microoled. |

## OpenBridge parts

| Part | Version | Runs on | Status |
|---|---|---|---|
| Glasses hub (`openbridge glasses run`) | Unreleased (branch after v0.5.0) | Windows 10/11 with Python, `bleak` for Bluetooth | Emulator end to end; phone-held BLE path ran on a real ENGO 3 (26–27 Nov); PC-Bluetooth unit-tested only |
| Transport core | Unreleased | any | Unit tests |
| Sport, workout, Ghost, GPX navigation | Unreleased | any | Unit tests on simulated data |
| BLE sensor decoders | Unreleased | any | Unit tests on specification byte layouts |
| Companion (Android) | built from this branch | Android 8+ | Builds; used as the phone-held link in two VERIFIED ENGO 3 runs; notification access, voice and language switch still to verify |
| Language (Français / English) | Unreleased | hub, HUD, Companion | Tests; PC web interface still English-only |
| Command model `openbridge-intent` v3 | GGUF q8_0 | Ollama on the PC | Voice → command verified on the emulator |

## Phones

| Phone | Status |
|---|---|
| Android with the OpenBridge Companion | Messages relay and voice built; phone-held BLE link to the glasses used in two VERIFIED ENGO 3 runs (26–27 Nov 2026); PC Bluetooth path not tested |
| iPhone | Not supported |

## Evidence categories

Results are filed under exactly one of `EMULATOR`, `VIRTUAL_BLE`, `OFFICIAL_APP_BRIDGE`, `SIMULATED`,
`REAL_HARDWARE`, and never merged. Per-feature detail: [21_FEATURE_TRACEABILITY_MATRIX.md](21_FEATURE_TRACEABILITY_MATRIX.md).
The two phone-path `REAL_HARDWARE` results are filed in [engo3-phone-link-26nov.md](../../evidence/engo3-phone-link-26nov.md) and [engo3-oracle-push-27nov.md](../../evidence/engo3-oracle-push-27nov.md); the PC-Bluetooth procedure remains [22_REAL_HARDWARE_VALIDATION_REPORT.md](22_REAL_HARDWARE_VALIDATION_REPORT.md).
