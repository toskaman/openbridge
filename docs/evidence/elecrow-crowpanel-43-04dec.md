# Elecrow CrowPanel Advance 4.3-inch HMI — 4 December 2026 (REAL_HARDWARE)

Physical **Elecrow CrowPanel Advance 4.3-inch HMI** (`ESP32-S3`, 800x480 IPS RGB, GT911 capacitive touch, STC8H1K28 I2C backlight/power controller at `0x30`), flashed over USB UART (`ESP-IDF 5.5.6`, `ESPHome 2026.11.2`) and paired over owner Wi-Fi LAN with OpenBridge (`CrowPanelBridge` + `esphome_light` discovery/executor). Baseline git commit `b627ba3c6a0d481f600d58d542ea05dbd0d165f1` plus working-tree `CrowPanelBridge` and `esphome_light` updates.

## What was run

- Flashed sanitized 4-tab ESPHome LVGL firmware ([crowpanel-43.yaml](../partners/elecrow/crowpanel-43.yaml); `1453952` bytes uploaded in `22.0s`, hash verified).
- OpenBridge `bounded_discovery` (`esphome_light` provider + live `/light/Backlight` probe) discovered `crowpanel-43` among `22` LAN devices and registered `esphome_light_setting` (`write`) + `read_facts` (`read`) capabilities.
- CrowPanel initiated HTTP `POST /crowpanel/scan` (`2024`-byte compact JSON hub summary received in device serial log) and concurrent non-blocking `GET /crowpanel/hub` returned `200 OK` (`2001` bytes, `< 3584`-byte ESP32 buffer budget) with LAN devices and Skill Packs.
- OpenBridge `POST /crowpanel/execute` set `crowpanel-43` `esphome_light_setting` brightness `45` (`VERIFIED`, REST read-back `115/255`) and restored `100` (`VERIFIED`, REST read-back `255/255`).
- OpenBridge `POST /crowpanel/push_message` updated the CrowPanel `OpenBridge Message` text entity to `"OpenBridge Hub 22 Live"` (`200 OK`, verified by REST read-back).
- Unit & integration checks after final bridge edits: `51/51` OK (`tests.runtime.test_crowpanel_bridge`, `tests.runtime.test_primitives`, `tests.partners.test_esphome_light`, `tests.unit.test_partner_commitments`).

## Verified on hardware

| Check | Result |
|---|---|
| `esphome run` flash + SNTP + LVGL boot (`Dashboard`, `OpenBridge Hub`, `Affichage`, `Settings`) | Verified (`0` errors, SNTP synced) |
| Live CrowPanel -> OpenBridge `/crowpanel/scan` & non-blocking `/crowpanel/hub` | Verified (`2024` / `2001` bytes JSON, `22` devices, `6` packs) |
| OpenBridge -> CrowPanel `esphome_light_setting` (`45%` -> `100%`) | Verified via `CrowPanelBridge` receipt + CrowPanel `/light/Backlight` REST read-back |
| OpenBridge -> CrowPanel message push (`push_message_to_crowpanel`) | Verified (`200 OK` + `/text/OpenBridge%20Message` REST read-back) |

## Limits

- Day 1 verification only (`2026-12-04`, 1 day); the OpenBridge Verified-Device badge requires `>= 3` runs on `>= 2` separate days (`docs/partners/VERIFIED.md`).
- **ESP32-H2** wireless module not yet installed on this unit; Matter over Thread / Zigbee testing remains `Planned` ([ESP32-H2_MATTER_THREAD.md](../partners/elecrow/ESP32-H2_MATTER_THREAD.md)).
- Touch/button triggers exercised via device web_server endpoints, on-device LVGL scripts, and UART serial logs without automated robotic finger actuation.

## Run 2 — Persistence, Web UI `/api/v2/crowpanel/*` & Local Voice STT (`2026-12-04T23:16:38Z`)

- **Firmware stability & persistence (`crowpanel-43.yaml`)**: `pclk_frequency: 16MHz` (eliminating ST7262 BIST/color-flash), `i2c frequency: 100kHz` GT911 init, `lvgl buffer_size: 50%` (`Free Heap: 209424 B`, `Free PSRAM: 7168256 B`), `reboot_timeout: 0s`, and `RESTORE_DEFAULT_ON` persisted backlight brightness `25%` (`64/255`) across flash and power-on reboot without resetting to `100%`.
- **Auto-started bridge & Web UI API (`src.server` -> `/api/v2/crowpanel/{status,ask,execute}`)**: `GET /api/v2/crowpanel/status` returned `enabled=True, port=18799` with zero token exposure; LAN `mdns`+`ssdp` discovery found `3` real devices in `7.91s` (`crowpanel-43`, `Freebox v7`, `UPnP device`).
- **Voice, Oracle & multi-device composer prompts**:
  - `POST /api/v2/crowpanel/ask` text Oracle (`"combien font 12 fois 8 ?"`) returned `= 96` and pushed live to screen.
  - Multi-family UI prompt (`Aspirateur, TV, PC, Telephone, Lumieres`) switched the live `OpenBridge Hub` UI slots cleanly (`3/3` LAN devices).
  - Offline local STT (`facebook/mms-1b-all`, `89920 B` PCM16 spoken French audio, `22.49s`) transcribed `"combien font sept fois six"` verbatim through `/api/v2/crowpanel/ask`.
- **Action round-trip**: `POST /api/v2/crowpanel/execute` set `crowpanel-43` brightness `50%` (`VERIFIED`) -> restored `25%` (`VERIFIED`), confirmed via independent CrowPanel REST `/light/Backlight` (`brightness: 64`) and `/text/OpenBridge%20Message` (`dev-31bfb8813bbf:esphome_light_setting -> VERIFIED`).
- **Badge status**: `2` `VERIFIED` `REAL_HARDWARE` runs recorded on `2026-12-04` UTC (`>= 1` additional run on a 2nd distinct UTC date required before generating the green Verified-Device SVG badge).
