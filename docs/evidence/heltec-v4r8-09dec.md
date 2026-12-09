# Heltec WiFi LoRa 32 V4R8: Day 1 USB, Wi-Fi STA TCP v5 sealed transport & Dual-Node OTA LoRa / Meshtastic EU868 LongFast RF Proof (2026-12-09)

Boards: 2x Heltec WiFi LoRa 32 V4R8 (`heltec_wifi_lora_32_v4_r8`, `ESP32-S3R8` rev v0.2, `16MB` QIO Flash, `8MB` OPI PSRAM, `SX1262` + `KCT8103L` FEM, 868 MHz).
Firmware: `ob-heltec-0.1` (`BridgeWindows-v4/agents/esp32-ob/heltec_v4/`, ESP-IDF 5.5.6).
Transport security: OpenBridge `v5 sealed` (`require_sealed=True`, `v5_selftest=0`).
Test harnesses: `dev/heltec_live_smoke.py` (Runs A–B), `dev/heltec_dual_ota_smoke.py` (Run C).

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

## 3. Run C — Dual-Node Bidirectional OTA LoRa RX/TX & Meshtastic EU868 LongFast RF Proof (`dev/heltec_dual_ota_smoke.py`)

Two physical Heltec WiFi LoRa 32 V4R8 boards running `ob-heltec-0.1` (`ESP32-S3R8` + `SX1262` + `KCT8103L` FEM) operated simultaneously under `dev/heltec_dual_ota_smoke.py`:
- **Node A:** Wi-Fi STA TCP `v5 sealed` over LAN port `9876` (`vbat_mv=3689`).
- **Node B:** USB-Serial-JTAG `COM14` `v5 sealed` via `serial_gateway.py` on port `9877` (`vbat_mv=3694`).

| Phase / Check | Result |
|---|---|
| **Phase 1 — EU868 Default Config** | `868.0 MHz`, `SF7`, `BW125`, `CR5`, `sync_mode="private"` (`0x1424`), `sx_power_dbm=2` |
| **Phase 1 — Node A -> Node B OTA** | Payload `OpenBridge-OTA-A2B` (`18 bytes`, TX `69 ms`); received OTA via `lora.poll` with `rssi_dbm=-75`, `snr_x4=47` (`+11.75 dB`), exact payload match, `crc_err_count=0` |
| **Phase 1 — Node B -> Node A OTA** | Payload `OpenBridge-OTA-B2A` (`18 bytes`, TX `69 ms`); received OTA via `lora.poll` with `rssi_dbm=-75`, `snr_x4=49` (`+12.25 dB`), exact payload match, `crc_err_count=0` |
| **Phase 2 — Meshtastic EU868 LongFast Config** | `869.525 MHz`, `SF11`, `BW250`, `CR5`, `sync_mode="meshtastic"` (`0x24B4`), `sx_power_dbm=2` |
| **Phase 2 — Node A -> Node B Meshtastic OTA** | `build_meshtastic_header` (16B) + `OB-MESH-OTA-A2B` (`31 bytes`, TX `429 ms`); received OTA via `lora.poll` with `rssi_dbm=-75`, `snr_x4=22` (`+5.5 dB`), parsed cleanly via `parse_meshtastic_header` (`dest=0xFFFFFFFF`, `packet_id=0xCAFE0001`, `hop_limit=3`, `want_ack=True`, `channel_hash=8`) |
| **Phase 2 — Node B -> Node A Meshtastic OTA** | `build_meshtastic_header` (16B) + `OB-MESH-OTA-B2A` (`31 bytes`, TX `429 ms`); received OTA via `lora.poll` with `rssi_dbm=-73`, `snr_x4=24` (`+6.0 dB`), parsed cleanly via `parse_meshtastic_header` (`packet_id=0xCAFE0002`, `want_ack=False`, `channel_hash=8`) |
| **Final RF Diagnostics (`lora.diag`) — Node A** | `tx_count=4`, `rx_count=2`, `crc_err_count=0`, `device_errors=0`, `chip_status=84`; clean restore to `eu868_default` |
| **Final RF Diagnostics (`lora.diag`) — Node B** | `tx_count=2`, `rx_count=2`, `crc_err_count=0`, `device_errors=0`, `chip_status=82`; clean restore to `eu868_default` |

## Pending & Notes

- **Day 2 UTC real-hardware run (pending):** Per [VERIFIED.md](../partners/VERIFIED.md), the `Verified by OpenBridge` badge requires at least 3 `VERIFIED` real-hardware runs across at least 2 distinct UTC days. Runs A, B, and C are all recorded on Day 1 (`2026-12-09`, 1 UTC day); a Day 2 distinct-UTC-day run remains pending before displaying the green badge.
- **Third-party stock Meshtastic Protobuf/AES-CTR firmware interop (pending):** Dual-node over-the-air LoRa RX/TX and Meshtastic EU868 LongFast RF preset + 16-byte OTA header framing are now verified between two Heltec V4R8 boards running `ob-heltec-0.1`; full Protobuf + AES-CTR mesh payload interoperability with a third-party node running stock Meshtastic firmware remains next.
