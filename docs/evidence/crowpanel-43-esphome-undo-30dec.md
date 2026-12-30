# ESPHome light Undo on a real CrowPanel backlight, 30 Dec 2026

## In short

- **Setting and Undo work on a real panel.** OpenBridge changed the brightness and the power of the backlight, then put
  back the previous value each time.
- **The same works through the Spatial Gateway** with the `DEMO_OPERATOR` role and consent for each change.
- **No headset was used.** A script on the same PC played its part.

## Results

Each value was read back from the panel itself (`GET /light/Backlight`, brightness 0 to 255).

| Path | Step | Answer | Panel |
|---|---|---|---|
| OpenBridge | Brightness 60 without consent | `CONSENT_REQUIRED` | unchanged |
| OpenBridge | Brightness 60, then 20 | `VERIFIED` twice | 153, then 51 |
| OpenBridge | Undo brightness (`tx-ad51f2aa5eea72e3`) | `REVERTED` | 153 |
| OpenBridge | Undo brightness again | `NOTHING_TO_UNDO` | 153 |
| OpenBridge | Power off | `VERIFIED` | OFF |
| OpenBridge | Undo power (`tx-f01f6a8be761069c`) | `REVERTED` | ON |
| Gateway, `DEMO_OPERATOR` | Brightness 40 without consent | HTTP 403 | unchanged |
| Gateway, `DEMO_OPERATOR` | Brightness 40, then 70 | `VERIFIED` twice | 102, then 178 |
| Gateway, `DEMO_OPERATOR` | Undo brightness (`tx-d9bf252f9569bb2d`) | `REVERTED` | 102 |
| Gateway, `DEMO_OPERATOR` | `pc_job` | HTTP 403, `primitive_blocked_for_demo_operator` | unchanged |

## For R&D: setup and method

| Item | Value |
|---|---|
| Panel | Elecrow CrowPanel Advance 4.3-inch (ESP32-S3), ESPHome 2026.11.2, [crowpanel-43.yaml](../partners/elecrow/crowpanel-43.yaml) |
| OpenBridge | ChinaPC W6 (Windows), ESPHome code of commit `23585bd46` |
| Route | Light known from mDNS only (`ESPHOME_HTTP`), no configured adapter |
| Independent check | The panel's own web page, read after each step |

## Limits

- One panel, one light (`Backlight`), one short series on one day.
- The gateway ran in a temporary process on the PC's loopback address. The headset and its Wi-Fi link are not covered.
- The Undo of a light with a configured adapter (`ESPHOME_LIGHT`) has emulator tests only.
- The light had to be found with `esphome_light` listed in `providers`. The default list was corrected after this series
  and is covered by automated tests only.
- The panel was put back on its original firmware afterwards.
