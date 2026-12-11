# Heltec WiFi LoRa 32 V4R8: Day 1 USB, Wi-Fi STA TCP v5 sealed transport, Dual-Node OTA LoRa & Official Stock Meshtastic v2.7.26 Bidirectional Interop Proof (2026-12-09)

Boards: 2x Heltec WiFi LoRa 32 V4R8 (`heltec_wifi_lora_32_v4_r8`, `ESP32-S3R8` rev v0.2, `16MB` QIO Flash, `8MB` OPI PSRAM, `SX1262` + `KCT8103L` FEM, 868 MHz).
Firmware: `ob-heltec-0.1` (`BridgeWindows-v4/agents/esp32-ob/heltec_v4/`, ESP-IDF 5.5.6) on Node A (and Node B for Runs A–C); official `meshtastic/firmware` `v2.7.26.54e0d8d` (`firmware-heltec-v4-r8-oled`, `HELTEC_V4_R8`, `EU_868`, `LNA_MODE=1`) on Node B for Run D.
Transport security: OpenBridge `v5 sealed` (`require_sealed=True`, `v5_selftest=0`).
Test harnesses: `dev/heltec_live_smoke.py` (Runs A–B), `dev/heltec_dual_ota_smoke.py` (Run C), live stock Meshtastic `v2.7.26.54e0d8d` wire-interop harness (Run D).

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

## 4. Run D — Live Bidirectional Wire Interoperability with Official Stock Meshtastic Firmware (`v2.7.26.54e0d8d`, `HELTEC_V4_R8`, `EU_868`)

Two physical Heltec WiFi LoRa 32 V4R8 boards communicated directly over the air using the official Meshtastic EU868 LongFast wire format:
- **Node A (OpenBridge):** `Heltec WiFi LoRa 32 V4R8` running `ob-heltec-0.1` over Wi-Fi STA TCP `v5 sealed`, configured with `meshtastic_eu868_longfast` (`869.525 MHz`, `SF11`, `BW250`, `CR5`, `preamble_len=16`, `sync_word=0x24b4`, `sx_power_dbm=2`).
- **Node B (Official Stock Meshtastic):** `Heltec WiFi LoRa 32 V4R8` on `COM14` flashed with official `meshtastic/firmware` `v2.7.26.54e0d8d` (`firmware-heltec-v4-r8-oled`, target `HELTEC_V4_R8`, `region=EU_868`, `LNA_MODE=1`).

| Direction / Check | Measured Real-Silicon Result |
|---|---|
| **Direction 1 — Stock Meshtastic `2.7.26` (`COM14`) -> OpenBridge (`Node A`)** | Stock Meshtastic sent broadcast `TEXT_MESSAGE_APP` `"Mesh->OB Check!"` (`id=0x86642dea`, encrypted len `37 bytes`, TX `518 ms`). OpenBridge (`Node A`) received via `lora.poll()`, decrypted AES-128-CTR (`AQ==` default key `d4f1bb3a20290759f0bcffabcf4e6901`), decoded Protobuf `Data(portnum=1)`, and returned exact text `"Mesh->OB Check!"` (`rssi_dbm=-3`, `snr_x4=23` / `+5.75 dB`, `channel_hash=8`, `crc_err_count=0`, `device_errors=0`, `chip_status=82`). |
| **Direction 2 — OpenBridge (`Node A`) -> Stock Meshtastic `2.7.26` (`COM14`)** | OpenBridge (`Node A`) transmitted `build_meshtastic_text_frame` `"OpenBridge->Meshtastic 2.7.26 Live!"` (`55 bytes`, TX `659 ms`, `pkt_id=0xe9acb9c9`, `sender=0x4f424801`, `dest=0xffffffff`, `hop_limit=3`, `channel_hash=8`). Official Meshtastic `2.7.26` firmware RX log confirmed `[RadioIf] Lora RX (id=0xe9acb9c9 ... len=55 rxSNR=5.25 rxRSSI=-45 hopStart=3)`, `[Router] Use channel 0 (hash 0x8)`, `[Router] decoded message (Portnum=1)`, and `[Router] Received text msg from=0x4f424801, id=0xe9acb9c9, msg=OpenBridge->Meshtastic 2.7.26 Live!`, triggering `STOCK_RX` (`TEXT_MESSAGE_APP`, `rxRSSI=-45`, `rxSNR=5.25`) cleanly. |
| **Key R&D Wire-Protocol Findings** | Confirmed `preamble_len = 16` symbols (sub-GHz Meshtastic SX1262 config) + explicit header + CRC ON is required alongside `0x24B4` (`0x2B`), AES-128-CTR (`<QII` nonce), `channel_hash=0x08`, and broadcast `0xFFFFFFFF` (modern Meshtastic rejects channel-encrypted unicast `TEXT_MESSAGE_APP`, expecting X25519 PKC for unicast DM). Also observed official Meshtastic `2.8.3.65961e2 Alpha` `ROUTING_APP NO_RESPONSE` / ephemeral node-ID quirk on `COM14`, whereas `2.7.26.54e0d8d Beta` (`HELTEC_V4_R8`) persisted `region=EU_868` cleanly and completed full bidirectional OTA interop. |

## Pending & Notes

- **Second UTC-day session:** A sealed Wi-Fi control-plane session was recorded on `2026-12-11` in
  [heltec-v4r8-wifi-11dec.md](heltec-v4r8-wifi-11dec.md). It is a second UTC date, but it is **not badge-qualifying**:
  its oracle is the same OpenBridge Wi-Fi read-back, with no independent observation. The registry keeps it
  `UNVERIFIED`; `verified_label.py` still sees 4 qualifying runs on 1 UTC day. No LoRa TX was made; that is not the
  blocker. See [HELTEC.md](../partners/HELTEC.md).
