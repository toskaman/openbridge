# Industrial screens on a real ENGO 3 — 3 December 2026 (REAL_HARDWARE, display path)

The four industrial demos (`docs/INDUSTRIAL_HUD.md`) shown on the owner's real **ENGO 3 Photochromic**, filmed with
a phone through the lens. ENGO and ActiveLook by Microoled hardware.

## Setup

- PC without Bluetooth (Windows, Python 3.14.4), OpenBridge `main` at `5870d77` (PR #264).
- Phone **Blackview BV9300 Pro** with the OpenBridge Companion on USB (adb-forwarded signed relay). The owner turned
  on **Bluetooth scans** in the Companion (owner consent for `glasses_connect`); the glasses were first held by
  another session, so the hub was started with `--takeover`.
- Site simulators from the demo kit ([openbridge-industrial-hud](https://github.com/toskaman/openbridge-industrial-hud)):
  Modbus TCP PLC simulator, small MQTT broker, webhook posts.

```
python demo.py serve --link phone --takeover --luma 2      # glasses connected, brightness 2/15 (ALS off)
python demo.py play alarm|proximity|procedure|connector --home --auto-tap
```

## What was seen on the glasses (filmed)

| Demo | On the real display |
|---|---|
| Machine alarm | ALERTE 80+ °C, then CRITIQUE (pulsing frame) with `Tap : acquitter`; ack banner; compressor low-pressure alarm; back to the menu when both cleared |
| Forklift | Forklift 12: ATTENTION 7.6 m, DANGER 2.8 m with the flashing side bars, back to ATTENTION, clear at 8.1 m; forklift 7: ATTENTION, then **SANS SIGNAL** while its tag was silent |
| Procedure | Lockout press 7, steps 1/6 to 6/6 with their checks, then `Procédure terminée` |
| Connector | Work order card over the menu, tank 3 low-level alarm, shift-change card |

Transport counters during the alarm run: 150 frames, 370 chunks of 244 bytes, 0 dropped, 0 flow errors.

Videos (cropped on the display, rotated upright, idle moments cut, 720 × 720, no sound):
[full film](https://github.com/toskaman/openbridge-industrial-hud/blob/main/docs/media/real/00_film_4_demos_engo3_reel.mp4) ·
[alarm](https://github.com/toskaman/openbridge-industrial-hud/blob/main/docs/media/real/01_alarme_engo3_reel.mp4) ·
[forklift](https://github.com/toskaman/openbridge-industrial-hud/blob/main/docs/media/real/02_chariot_engo3_reel.mp4) ·
[procedure](https://github.com/toskaman/openbridge-industrial-hud/blob/main/docs/media/real/03_procedure_engo3_reel.mp4) ·
[connector](https://github.com/toskaman/openbridge-industrial-hud/blob/main/docs/media/real/04_connecteur_engo3_reel.mp4).

## Limits (not proven by this session)

- **The double taps were sent by OpenBridge's control port**, not by the temple: the wearer was holding the camera.
  In a first take the hub waited 60 s twice for a temple tap and none was reported; whether a tap was made is not
  known, so the temple-tap path for these screens stays **unverified** (it was measured for the menus on 26 Nov).
- One pair, one phone, one session; no site systems (all simulated).
