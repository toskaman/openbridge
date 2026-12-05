# Elecrow CrowPanel Advance 4.3: first runs on the real board (2026-12-05)

Board: CrowPanel Advance 4.3-inch HMI, ESP32-S3 (QFN56) rev v0.2, 16 MB flash, 8 MB PSRAM, on COM8 through its
CH340 USB-serial chip (esptool probe). Firmware: `ob-crowpanel-0.1` from BridgeWindows-v4
`agents/esp32-ob/crowpanel` (ESP-IDF 5.4.1, LVGL 9.1), built with a throwaway test PSK that is not used anywhere else.
Master: OpenBridge `WindowsBridge` (smoke run) and the new `CrowPanel` adapter with `PanelLoop` (panel run), on the
same Windows PC, loopback TCP.

## Verdict

| Check | Result |
|---|---|
| Boot, `OB-SER-SYNC` marker and v4 `agent.hello` on UART0 | Pass (raw serial capture) |
| v4 mutual-HMAC handshake with the OpenBridge master | Pass, link up 0.2 s after the board reset |
| `sys.ping`, `panel.info`, `panel.set_tiles` (6 tiles), `panel.status` | Pass |
| `panel.set_tiles` with 9 tiles | Refused by the panel ("invalid params"), as designed |
| `exec.run rm -rf /` | Refused by the ESP32 allowlist (exit code 1) |
| `panel.set_state` | Failed in the smoke run: the tile `id` overwrote the JSON-RPC request id (master-side bug). Fixed in the `CrowPanel` adapter, which keeps params nested; covered by `tests/partners/test_crowpanel.py`. |
| Round trip `sys.ping`, 20 calls over USB-serial at 115200 baud | p50 93.0 ms, p95 98.2 ms, max 105.6 ms |
| `PanelLoop` for 4 min (4 tiles, poll every 0.25 s, state refresh every 5 s) | Pass: no error, link stayed up |
| Touch (GT911) | Pass: at 18:14 two real taps on the "PC" tile reached OpenBridge through the gateway (`panel.poll` events, then the loop updated the tile). |
| Screen content | The taps landed on the tile that was drawn there, so the screen showed the tiles; no photo or video recorded yet. |
| Link through `serial_gateway.py` | First failed (board sent its sync marker only at boot; the gateway waited for 4096 bytes or 30 s per read and held DTR/RTS). After the fixes (marker before every attempt, gateway returns bytes as they arrive, releases DTR/RTS, connects to the master after the marker): gateway opened on a running board, link up in 11.6 s, 3-minute tile loop without error. |

## Not covered

- v5 sealed channel: not implemented on ESP32. The panel link is v4 (authenticated, not encrypted).
- ESP32-H2 module, Thread, Zigbee and Matter: not tested (see `docs/partners/elecrow/ESP32-H2_MATTER_THREAD.md`).
- Wi-Fi: not used. The panel runs over USB only.

## Note

Flashing replaced Elecrow's factory demo. A full flash backup was attempted first and failed (serial read error at
921600 baud); Elecrow publishes the factory image in its CrowPanel Advance 4.3 repository (`factory_firmware/`).

Raw logs, kept on the test PC: `smoke_20261205-133506.json` (first gateway attempt), the smoke run output,
`panel_run_20261205-140130.json` (test relay) and `panel_run_20261205-181640.json` (gateway, with the two taps).
