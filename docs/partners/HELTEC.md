# Heltec Automation × OpenBridge

**Verified by OpenBridge: earned 2026-12-21** (valid until 2027-06-19). The badge-qualifying Day 2 run is the 2026-12-21 Wi-Fi session ([evidence](../evidence/heltec-v4r8-21dec.md)): sealed handshake, ping p50=6.74 ms, LED/SF exact Undo, OLED timestamp token, and a device-side `tx_count` advancing 1→2 after one 868 MHz TX. **Limit of that evidence:** the checks were read on the PC and from the board's own counters; no photo of the OLED was kept and its clock is written as `HH:MM` in the record, so an outside reader cannot re-check the screen. A photographed session would make it stronger. The 11 December session remains a real but non-qualifying run (no independent oracle) and is not counted; see the status table.

> 🇫🇷 [Lire en français](HELTEC.fr.md)

**[Heltec Automation](https://heltec.org)** designs and manufactures LoRa, ESP32, and IoT development hardware for makers and engineering teams, including the WiFi LoRa 32 series combining ESP32-S3 microcontrollers, OLED displays, and Semtech SX1262 sub-GHz transceivers.

| Hardware | Role in OpenBridge |
|---|---|
| **Heltec WiFi LoRa 32 V4R8 (ESP32-S3R8 + SX1262 + KCT8103L FEM, 868 MHz)** | Sub-GHz LoRa radio node and live OLED telemetry endpoint running OpenBridge's native ESP-IDF v5 sealed agent (`ob-heltec-0.1`) over USB or Wi-Fi STA TCP. |

## Plain-Language Summary

With OpenBridge, the **Heltec WiFi LoRa 32 V4R8** becomes a safe, encrypted 868 MHz LoRa radio bridge and live desktop status display that you can control from Python or OpenBridge workflows—without exposing your network or risking unsafe radio settings.

What makes this integration distinct:

- **End-to-end encrypted dual transport (`OpenBridge v5 sealed`):** Connect over USB (`serial_gateway.py`) or provision Wi-Fi once into NVS (`heltec.set_wifi`) so the board talks to OpenBridge directly over LAN TCP, using `X25519` key exchange and `XChaCha20-Poly1305` authenticated encryption on both transports.
- **Live OLED telemetry & hardware status:** Push custom two-line status text to the onboard SSD1306 OLED (`heltec.oled`), toggle the onboard White LED (`heltec.led`), and read live battery voltage (`vbat_mv`) and radio counters (`tx_count`, `rx_count`, `sx1262_ok`).
- **868 MHz LoRa + Meshtastic EU868 LongFast wire interoperability:** Transmit raw bytes or UTF-8 text on EU868 (`863–870 MHz`) with configurable spreading factor, bandwidth, coding rate, preamble length, and sync word—including a built-in `meshtastic_eu868_longfast` preset (`869.525 MHz`, `SF11`, `BW250`, `CR 4/5`, `preamble_len=16`, sync word `0x24B4` for 8-bit `0x2B`) with verified bidirectional AES-128-CTR (`AQ==`) + Protobuf `TEXT_MESSAGE_APP` wire interoperability against official stock Meshtastic `v2.7.26`.
- **Safe read-back verification and one-click Undo:** Every writable radio or LED setting is read back from the board after writing to confirm it actually took effect, and `undo()` restores the exact previous value. EU868 frequency (`863–870 MHz`) and SX1262 drive power (`-9..18 dBm`, protecting the `KCT8103L` power amplifier) are enforced *before* anything is sent.
- **Least-privilege refusal of arbitrary execution:** Both the host adapter ([`src/adapters/heltec_lora.py`](../../src/adapters/heltec_lora.py)) and the ESP32-S3 firmware enforce a strict 12-method allowlist (`HELTEC_METHODS`). Arbitrary shell/code execution (`exec.run` / `run_job`) and remote firmware modification are refused immediately.

## Capabilities

All methods, bounds, and policies below reflect [`src/adapters/heltec_lora.py`](../../src/adapters/heltec_lora.py) and firmware `ob-heltec-0.1`:

| Area | Supported Operations & Bounds | Notes |
|---|---|---|
| **Encrypted Transport** | `OpenBridge v5 sealed` (`X25519` + `HKDF-SHA256` + `XChaCha20-Poly1305`) over USB-Serial-JTAG (`OB-SER-SYNC`) and Wi-Fi STA TCP (`wifi_link.c`) | `require_sealed=True` by default; NVS Wi-Fi provisioning via `heltec.set_wifi` |
| **Allowlisted RPC Methods (`HELTEC_METHODS`)** | `sys.ping`, `sys.diag`, `heltec.info`, `heltec.wifi_status`, `heltec.led`, `heltec.oled`, `heltec.set_wifi`, `lora.status`, `lora.diag`, `lora.config`, `lora.send`, `lora.poll` | Any unlisted method (including `exec.run`) is refused before send |
| **Readable Telemetry (`READ`)** | `freq_hz`, `sf`, `bw_khz`, `cr`, `sx_power_dbm`, `sync_mode`, `sync_word`, `preset`, `led`, `sx1262_ok`, `fem_chip`, `vbat_mv` (mV), `tx_count`, `rx_count`, `firmware` | Returned via `HeltecLora.facts()` from live `heltec.info` + `lora.status` |
| **Reversible Settings (`WRITABLE`)** | `freq_hz` (`863,000,000..870,000,000 Hz`), `sf` (`7..12`), `bw_khz` (`125, 250, 500`), `cr` (`5..8` for `4/5..4/8`), `sx_power_dbm` (`-9..18 dBm`), `sync_mode` (`private` `0x1424`, `public` `0x3444`, `meshtastic` `0x24B4`), `led` (`on`/`off`) | `set_reversible()` reads back state and stores exact prior value for `undo()` |
| **LoRa RF Presets (`LORA_PRESETS`)** | `eu868_default` (`868.0 MHz`, `SF7`, `BW125`, `CR 4/5`, `private`), `meshtastic_eu868_longfast` (`869.525 MHz`, `SF11`, `BW250`, `CR 4/5`, `preamble_len=16`, `meshtastic`) | Applies validated preset parameters through `lora.config`; `build_meshtastic_text_frame` provides AES-128-CTR + Protobuf wire framing |
| **Commands (`COMMANDS`)** | `identify` (OLED `OPENBRIDGE` / `IDENTIFY` + LED on), `send_text` (`1..200` UTF-8 bytes), `oled_text` (`line2`, up to `21` chars), `poll_rx` (drain RX queue) | `lora.send` also supports `payload_b64` (`1..200` raw bytes) via `HeltecLoraBridge` |
| **Safety & Refusal Policy (`POLICY`)** | Refuses `exec.run` / `run_job`, refuses firmware changes (`('firmware', '*')`), blocks out-of-band frequencies and excessive PA drive (`HeltecLoraBlocked` / `BridgeUnavailable`) | Checked before any frame leaves the host; also enforced in firmware |

## Real-Hardware Status

As for every device in OpenBridge, nothing is claimed before it is verified on the real hardware, and badge rules in [VERIFIED.md](VERIFIED.md) are applied strictly without exception.

| Milestone | Status | Details |
|---|---|---|
| **Day 1 Real-Hardware Verification (`2026-12-09`)** | **`REAL_HARDWARE` verified (Day 1, 4 runs)** | Tested on two real Heltec WiFi LoRa 32 V4R8 boards (`ESP32-S3R8` rev v0.2, `16MB` QIO Flash, `8MB` OPI PSRAM, `SX1262` + `KCT8103L`) across USB (`COM13`/`COM14`), Wi-Fi STA TCP (LAN port `9876`), dual-node `ob-heltec-0.1` OTA LoRa RX/TX, and live bidirectional wire interoperability against official stock `meshtastic/firmware` `v2.7.26.54e0d8d` (`HELTEC_V4_R8`, `EU_868`). |
| **USB Transport (`COM13`)** | **Verified (`2026-12-09`)** | `sys.ping` (n=10): `p50=2.0 ms`, `max=20.95 ms`; `vbat_mv=3699`; 868 MHz SF9 TX `20 bytes / 200 ms`; reversible `SF9 → SF10 → SF9` Undo (`exact=True`); `device_errors=0`, `chip_status=82`. |
| **Wi-Fi STA TCP (LAN port `9876`)** | **Verified (`2026-12-09`)** | `sys.ping` (n=10): `p50=4.98 ms`, `max=24.72 ms`; `vbat_mv=3689`; 868 MHz TX `20 bytes / 200 ms`; Meshtastic EU868 LongFast RF preset (`869525000 Hz`, `SF11`, `BW250`, `CR5`, `sx_power_dbm=10`, `sync_mode="meshtastic"`, `sync_word=0x24B4`) TX `30 bytes / 429 ms`; `device_errors=0`, `chip_status=82`. |
| **Dual-Node OTA LoRa & Official Stock Meshtastic `v2.7.26.54e0d8d` Wire Interop** | **Verified Bidirectional Wire Interoperability against Official Meshtastic `v2.7.26.54e0d8d` (`HELTEC_V4_R8`, `EU_868`, `preamble_len=16`, AES-128-CTR + Protobuf) (`2026-12-09`)** | **Run C (`ob-heltec-0.1` ↔ `ob-heltec-0.1`):** Dual-node EU868 default (`868.0 MHz`, `SF7`, `BW125`, `0x1424`, `18B` / `69 ms`, RSSI `-75 dBm`, SNR `+11.75/+12.25 dB`) and Meshtastic EU868 LongFast (`869.525 MHz`, `SF11`, `BW250`, `0x24B4`, `31B` / `429 ms`, RSSI `-75/-73 dBm`, SNR `+5.5/+6.0 dB`, `crc_err_count=0`). **Run D (`ob-heltec-0.1` Node A ↔ Official `meshtastic/firmware` `v2.7.26.54e0d8d` `firmware-heltec-v4-r8-oled` on `COM14`, `region=EU_868`, `LNA_MODE=1`):** (1) Stock Meshtastic sent broadcast `TEXT_MESSAGE_APP` `"Mesh->OB Check!"` (`id=0x86642dea`, `37B`, TX `518 ms`); OpenBridge received via `lora.poll()`, decrypted AES-128-CTR (`AQ==` key `d4f1bb3a20290759f0bcffabcf4e6901`), decoded Protobuf `Data(portnum=1)`, and returned `"Mesh->OB Check!"` (`rssi_dbm=-3`, `snr_x4=23` / `+5.75 dB`, `channel_hash=8`, `crc_err_count=0`, `device_errors=0`, `chip_status=82`). (2) OpenBridge transmitted `build_meshtastic_text_frame` `"OpenBridge->Meshtastic 2.7.26 Live!"` (`55B`, TX `659 ms`, `pkt_id=0xe9acb9c9`, `sender=0x4f424801`, `dest=0xffffffff`, `hop_limit=3`, `channel_hash=8`); official Meshtastic `2.7.26` logged `[RadioIf] Lora RX (id=0xe9acb9c9 ... len=55 rxSNR=5.25 rxRSSI=-45 hopStart=3)`, `[Router] Use channel 0 (hash 0x8)`, `[Router] decoded message (Portnum=1)`, and `STOCK_RX` cleanly. |
| **Second UTC-day Wi-Fi STA TCP session (`2026-12-11`)** | **Real session, not badge-qualifying** | Sealed `v5` Wi-Fi session on LAN port `9876`, no serial gateway: `sys.ping` n=10 `p50=5.54 ms`, `max=22.19 ms`; ESP32-S3 diagnostics; `vbat_mv=3660`; LED off→on and SF9→SF10 with exact Undo; OLED `ok=true`; `exec.run` refused; no LoRa TX. Oracle: same OpenBridge Wi-Fi read-back only; no independent observation. [Evidence](../evidence/heltec-v4r8-wifi-11dec.md) |
| **Second UTC-day Wi-Fi STA TCP session (`2026-12-21`)** | **Verified — badge-qualifying Day 2** | Sealed `v5` Wi-Fi session on LAN port `9876`: `sys.ping` n=10 p50=6.74 ms; LED and SF9→SF10 with exact Undo (`exact=True`); OLED timestamp token; one 868 MHz TX with device `tx_count` 1→2; radio counters clean (`crc_err_count=0`). Oracle: PC-side sealed listener session + device counters + OLED text (no photo kept, time recorded as `HH:MM`). [Evidence](../evidence/heltec-v4r8-21dec.md) |
| **`Verified by OpenBridge` badge** | **Earned 2026-12-21** | `verified_label.py`: **5 qualifying runs, 2 UTC days, 23 operations**, latest 2026-12-21, valid until 2027-06-19. The 11 Dec session stays uncounted (no independent oracle). [Rules](VERIFIED.md) · [Badge](../assets/badges/verified-heltec-v4r8-01.svg) |
| **Technical feedback for Heltec** | **Sent 2026-12-09** | Acknowledged by Heltec on 2026-12-10 and forwarded to its R&D team. [Report](heltec/TECHNICAL_FEEDBACK.md) |

**Follow-up, 2027-01-01.** Live `v5 sealed` check via W6: `ob-heltec-0.1`, `v5_selftest=0`, `sx1262_ok=true`, `KCT8103L`, `vbat_mv=3660`, OLED `2027-01-01T15:07:38Z` / `OB-H4-678BF0` (post-reconnect OLED photo shows `WIFI v5 SEALED`, `SX1262:OK FEM:ON`, `TX:1 RX:0`, not the temporary timestamp/token), 1x LoRa TX (`tx_count` `0`→`1`, `224 ms`, `device_errors=0`), `exec.run` refused ([evidence](../evidence/heltec-v4r8-2027-01-01.md) · [photo](../evidence/heltec-v4r8-2027-01-01/oled-tx1-v5-sealed.webp)).

## Quick Setup Overview

1. **Attach the 868 MHz antenna first:** Connect the 868 MHz antenna to the **IPEX connector next to the OLED display** (not the 2.4 GHz port on the underside of the board) before enabling LoRa transmission, so the `KCT8103L` power amplifier is properly loaded.
2. **Flash the native agent (`ob-heltec-0.1`):** Build and flash [`BridgeWindows-v4/agents/esp32-ob/heltec_v4/`](https://github.com/toskaman/BridgeWindows-v4/tree/main/agents/esp32-ob/heltec_v4) with ESP-IDF 5.5.6 (`16MB` QIO Flash + `8MB` OPI PSRAM configuration; set `OB_HELTEC_GC1109=1` only on V4.2 `GC1109` boards).
3. **Connect over USB or Wi-Fi STA:**
   - **USB:** Run `serial_gateway.py` against the board's USB-Serial-JTAG port (`COM13` on our Windows test host) to expose the sealed reverse-TCP session to `HeltecLoraBridge`.
   - **Wi-Fi STA:** Provision SSID, password, host IP, and port once into NVS via `bridge.set_wifi(...)`, then power the board from any USB power source for direct LAN TCP operation.
4. **Drive safely through `HeltecLora`:** Use `facts()` to inspect telemetry, `set_reversible()` / `undo()` for verified radio changes, and `command('send_text', ...)` or `command('oled_text', ...)` for messaging and display updates.

For step-by-step flashing instructions, wiring checks, and code examples, see the full setup tutorial: **[Tutorial 07 — Heltec WiFi LoRa 32 V4](../tutorials/07-heltec-wifi-lora-v4.md)**.

## Engineering & R&D Deep-Dive

During bring-up of the Heltec WiFi LoRa 32 V4R8 on ESP-IDF 5.5.6 and live wire-interoperability testing with official Meshtastic firmware, we documented hardware, RF, and firmware findings directly relevant to Heltec Automation's R&D and developer-experience teams:

- **OPI PSRAM (`GPIO33–37`) pin shifts & V4.2 variance:** Confirmed V4R8 pin assignments (`Vext_Ctrl=GPIO40` active LOW, `VGNSS_Ctrl=GPIO42`, `White LED=GPIO46`, `VBAT ADC=GPIO1`, SSD1306 `17/18/21`, SX1262 `8–14`) and highlighted the `GPIO46` overlap between V4R8 White LED and V4.2 `GC1109` FEM control.
- **FEM bring-up ordering:** Verified that `KCT8103L` requires `VFEM_Ctrl=GPIO7` HIGH and `FEM_CSD=GPIO2` HIGH *before* `SX1262` initialization (`PA_CTX=GPIO5`), yielding `device_errors=0` and `chip_status=82`.
- **EU868 ERP & PA headroom recommendations:** Explained our `-9..18 dBm` SX1262 drive clamp ahead of the `KCT8103L` PA across ETSI sub-bands (`868.0–868.6 MHz` 14 dBm / 1% vs `869.4–869.65 MHz` 27 dBm / 10%) and recommended published per-FEM gain lookup tables plus official ESP-IDF 5.5.x `sdkconfig` defaults.
- **Official Meshtastic `v2.7.26.54e0d8d` wire interoperability (`HELTEC_V4_R8`, `EU_868`):** Confirmed `preamble_len=16` symbols + explicit header + CRC ON alongside `0x24B4` (`0x2B`), AES-128-CTR (`<QII` nonce), `channel_hash=0x08`, and broadcast `0xFFFFFFFF`, while documenting `2.8.3.65961e2 Alpha` `ROUTING_APP NO_RESPONSE` / ephemeral node-ID behavior vs `2.7.26.54e0d8d Beta`.

Read the complete engineering report with silicon benchmarks and actionable R&D recommendations in **[Engineering & R&D Technical Feedback](./heltec/TECHNICAL_FEEDBACK.md)**.

## Contact

info@lepcpro.fr (English or French).
