# Heltec WiFi LoRa 32 V4R8: Day 1 dual USB + Wi-Fi STA TCP v5 sealed transport & Meshtastic EU868 LongFast TX (2026-12-09)

Board: Heltec WiFi LoRa 32 V4R8 (`heltec_wifi_lora_32_v4_r8`, `ESP32-S3R8` rev v0.2, `16MB` QIO Flash, `8MB` OPI PSRAM, `SX1262` + `KCT8103L` FEM, 868 MHz).
Firmware: `ob-heltec-0.1` (`BridgeWindows-v4/agents/esp32-ob/heltec_v4/`, ESP-IDF 5.5.6).
Transport security: OpenBridge `v5 sealed` (`require_sealed=True`, `v5_selftest=0`).
Test harness: `dev/heltec_live_smoke.py`.

## 1. Run A — USB-Serial-JTAG (`COM13` via `serial_gateway.py`, `require_sealed=True`)

| Check | Result |
|---|---|
| Handshake / channel | `heltec_wifi_lora_32_v4_r8`, `fw: ob-heltec-0.1`, `channel: sealed`, `v5_selftest=0` |
| `sys.ping` (n=10) | `p50=2.0 ms`, `max=20.95 ms` |
| Radio & hardware telemetry | `sx1262_ok=True`, `fem_chip="KCT8103L"`, `vbat_mv=3699` |
| Reversible controls & Undo | Onboard LED (`GPIO46`) toggle + Undo and LoRa `SF9 -> SF10 -> SF9` Undo pass (`verified=True`, `exact=True`) |
| OLED display | `heltec.oled` OK |
| LoRa 868 MHz TX | `20 bytes / 200 ms` |
| Disallowed RPC refusal | `exec.run` refused client-side (`BridgeUnavailable`) before sending over wire |

## 2. Run B — Wi-Fi STA TCP (LAN port `9876`, `require_sealed=True`, no `serial_gateway.py`)

With `serial_gateway.py` stopped, the board connected directly over LAN Wi-Fi STA TCP (port `9876`) using NVS-provisioned credentials and ran `python -m dev.heltec_live_smoke --bind-ip <LAN_HOST> --port 9876 --meshtastic-test`:

| Check | Result |
|---|---|
| Handshake / channel | `heltec_wifi_lora_32_v4_r8`, `fw: ob-heltec-0.1`, `channel: sealed`, `v5_selftest=0` |
| `sys.ping` (n=10) | `p50=4.91 ms`, `max=48.07 ms` (earlier same-day Wi-Fi run: `p50=4.98 ms`, `max=24.72 ms`) |
| Radio & hardware telemetry | `sx1262_ok=True`, `fem_chip="KCT8103L"`, `vbat_mv=3689`, `device_errors=0`, `chip_status=82` |
| Reversible controls & Undo | Onboard LED (`GPIO46`) toggle + Undo and LoRa `SF9 -> SF10 -> SF9` Undo pass (`verified=True`, `exact=True`) |
| OLED display | `heltec.oled` OK |
| LoRa 868 MHz default TX | `20 bytes / 200 ms` (`tx_count=1`) |
| Meshtastic EU868 LongFast RF preset (`--meshtastic-test`) | Applied and read back `freq_hz=869525000`, `sf=11`, `bw_khz=250`, `cr=5`, `sx_power_dbm=10`, `sync_mode="meshtastic"`, `sync_word_hex="0x24b4"`; TX `30 bytes / 429 ms` (`tx_count=2`) |
| Clean RF restore (`eu868_default`) | Restored `freq_hz=868000000`, `sf=7`, `bw_khz=125`, `cr=5`, `sync_mode="private"`, `sync_word_hex="0x1424"`; `device_errors=0`, `chip_status=82` |
| Disallowed RPC refusal | `exec.run` refused client-side (`BridgeUnavailable`) before sending over wire |

## Pending & Notes

- **Day 2 UTC real-hardware run (pending):** Per [VERIFIED.md](../partners/VERIFIED.md), the `Verified by OpenBridge` badge requires real-hardware runs across at least 2 distinct UTC days. Day 1 (`2026-12-09`) is recorded above; Day 2 is pending.
- **Over-the-air LoRa RX & multi-node Meshtastic mesh (pending 2nd 868 MHz node):** Single-board TX, RF preset verification, and `lora.poll` RPC handling are verified on real silicon; live over-the-air RX and multi-node Meshtastic mesh tests await a second 868 MHz node.
