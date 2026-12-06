# Elecrow CrowPanel Advance 4.3: dual USB + Wi-Fi STA TCP v5 sealed transport (2026-12-06)

Board: Elecrow CrowPanel Advance 4.3-inch HMI (`ESP32-S3`, revision v0.2), function switch on `0 0`.
Firmware: `ob-crowpanel-0.2` from BridgeWindows-v4 (`cf743ac`, `agents/esp32-ob/crowpanel`, ESP-IDF 5.4, LVGL 9.1).
Memory layout: `CONFIG_LV_USE_CLIB_MALLOC=y` + PSRAM Wi-Fi/lwIP allocations (`163,681` bytes free internal DIRAM before task creation).

## 1. USB Serial (`COM7` + `serial_gateway.py`, `require_sealed=True`)

| Check | Result |
|---|---|
| Handshake / channel | `CROWPANEL-43`, `channel: sealed`, `v5_selftest: 0` |
| `panel.info` | `fw: ob-crowpanel-0.2`, `transport: usb`, `features: [tiles, status, confirm, devices, audio, wifi]` |
| `sys.ping` (n=5) | `p50: 19.5 ms`, `max: 20.0 ms` |
| `panel.set_wifi` NVS provisioning | Pass; `ok: True`, password omitted from reply and `panel.info`, AP association + DHCP verified while USB link stayed up |
| Panel controls & audio | `set_tiles` (6 tiles), `set_devices` (4 devices), `set_view`, `mic_level` (`-33.9 dBFS`), `tone` pass |
| Disallowed RPC refusal | `exec.run` refused client-side (`BridgeUnavailable`) before sending over wire |

## 2. Wi-Fi STA TCP (`require_sealed=True`, no `serial_gateway.py`)

After stopping `serial_gateway.py` and hard-resetting the panel with no serial gateway attached, UART0 timed out cleanly at 900 ms and the panel connected directly over Wi-Fi to the OpenBridge master TCP listener on the PC LAN address (`port 9876`):

| Check | Result |
|---|---|
| Cold-boot handshake | Connected over LAN Wi-Fi (`channel: sealed`, `transport: wifi`, `uptime_ms: 4339`) |
| Subsequent reconnect | `1.41 s` (`1406.8 ms`) |
| `sys.ping` (n=20) | `p50: 4.46 ms`, `p95: 6.32 ms`, `max: 26.76 ms` |
| `audio.record` (500 ms) | `16,000 / 16,000` PCM bytes returned intact over Wi-Fi; `audio.level` `-32.8 dBFS` |
| `panel.set_tiles` / `set_devices` / `confirm_cancel` | 6 tiles, 2 LAN devices, `confirm` + `confirm_cancel` (`cancelled: True`) pass |
| Disallowed RPC refusals | `exec.run`, `proc.list`, `reg.read` all refused before wire transmission |

## Notes

- Speaker hardware remains unverified (no physical speaker attached to speaker header).
- ESP32-H2 Matter/Thread testing remains blocked by the hardware switch power behavior on this unit ([ESP32-H2 notes](../partners/elecrow/ESP32-H2_MATTER_THREAD.md)).
