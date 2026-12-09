# Heltec WiFi LoRa 32 V4R8 — Engineering Bring-Up & R&D Technical Feedback

**Prepared for:** Heltec Automation R&D, Hardware & Firmware Engineering Teams  
**Prepared by:** OpenBridge Engineering (`info@lepcpro.fr`)  
**Date:** `2026-12-09` (Day 1 Real-Hardware Bring-Up & Silicon Verification)  
**Partner Page:** [`../HELTEC.md`](../HELTEC.md) · **Setup Guide:** [`../../tutorials/07-heltec-wifi-lora-v4.md`](../../tutorials/07-heltec-wifi-lora-v4.md) · **Host Adapter:** [`src/adapters/heltec_lora.py`](../../../src/adapters/heltec_lora.py)

---

## 1. Executive Hardware Identity & Scope

We completed a clean-room ESP-IDF (`v5.5.6`) firmware bring-up (`ob-heltec-0.1`, firmware tree `BridgeWindows-v4/agents/esp32-ob/heltec_v4/`) and Python host adapter integration (`src/adapters/heltec_lora.py`) for the **Heltec WiFi LoRa 32 V4R8**, exercising both **USB-Serial-JTAG** and **Wi-Fi STA TCP** encrypted transports on real silicon.

| Attribute | Verified Value on Test Unit |
|---|---|
| **Board Model** | Heltec WiFi LoRa 32 V4R8 |
| **SoC** | `ESP32-S3R8` (silicon revision `v0.2`) |
| **Flash** | `16MB` QIO Flash |
| **PSRAM** | `8MB` Octal OPI PSRAM (`GPIO33–37` reserved) |
| **RF Front-End** | Semtech `SX1262` + `KCT8103L` High-Power FEM (868 MHz filter) |
| **Unit MAC Address** | `1c:29:04:xx:xx:xx` (redacted) |
| **Agent Firmware** | `ob-heltec-0.1` (`ESP-IDF 5.5.6`, `OpenBridge v5 sealed`) |
| **Verification Status** | Dual-Node Over-the-Air LoRa RX/TX & Meshtastic EU868 LongFast Header/RF Verified (`2026-12-09`, 2 V4R8 boards, RSSI `-73..-75 dBm`, SNR `+5.5..+12.25 dB`, `0` CRC errors); Day 2 distinct-UTC-day run pending for `Verified by OpenBridge` badge per [`VERIFIED.md`](../VERIFIED.md) |

Overall silicon bring-up was clean once the V4R8 OPI-PSRAM pin relocation and `KCT8103L` FEM power-sequencing requirements were accounted for: the `SX1262` + `KCT8103L` RF chain completed both single-board and live 2-node bidirectional over-the-air EU868 default and Meshtastic EU868 LongFast RX/TX with `crc_err_count=0` and `device_errors=0`, while the `OpenBridge v5 sealed` cryptographic transport ran smoothly over both USB and Wi-Fi STA TCP.

---

## 2. Critical Hardware Pinout & Architecture Findings

The findings below were verified directly against the V4R8 board during bring-up of `BridgeWindows-v4/agents/esp32-ob/heltec_v4/`.

### 2.1 OPI PSRAM (`GPIO33–37`) Pin Shift & Power Rails

Because the V4R8 mounts `8MB` Octal (OPI) PSRAM occupying `GPIO33–37`, several board-control signals sit on relocated GPIOs compared to non-OPI V3 designs:

| Function | V4R8 GPIO | Polarity / Electrical Notes |
|---|---|---|
| **OPI PSRAM Bus** | `GPIO33–37` | Reserved exclusively for `8MB` Octal PSRAM; must not be repurposed |
| **`Vext_Ctrl`** | `GPIO40` | **Active LOW** — must be driven LOW to power external rails (including SSD1306 OLED) |
| **`VGNSS_Ctrl`** | `GPIO42` | GNSS power rail control |
| **White LED** | `GPIO46` | Onboard user/status LED on V4R8 (note conflict with V4.2 `GC1109` below) |
| **`VBAT ADC`** | `GPIO1` | Battery voltage sense input (`vbat_mv` read as `3699 mV` on USB / `3689 mV` on Wi-Fi STA) |
| **USB-Serial-JTAG** | `GPIO19 / GPIO20` | Native ESP32-S3 USB D-/D+ used for flashing, console, and `OB-SER-SYNC` |

### 2.2 OLED SSD1306 & SX1262 SPI Mapping

| Subsystem | Signal | V4R8 GPIO | Notes |
|---|---|---|---|
| **OLED (`SSD1306`)** | `SDA` | `GPIO17` | Requires `Vext_Ctrl=GPIO40` driven LOW first |
| **OLED (`SSD1306`)** | `SCL` | `GPIO18` | Standard I2C clock |
| **OLED (`SSD1306`)** | `RST` | `GPIO21` | Hardware reset before I2C init |
| **LoRa (`SX1262`)** | `NSS` | `GPIO8` | SPI chip select |
| **LoRa (`SX1262`)** | `SCK` | `GPIO9` | SPI clock |
| **LoRa (`SX1262`)** | `MOSI` | `GPIO10` | SPI master-out |
| **LoRa (`SX1262`)** | `MISO` | `GPIO11` | SPI master-in |
| **LoRa (`SX1262`)** | `RST` | `GPIO12` | Transceiver hardware reset |
| **LoRa (`SX1262`)** | `BUSY` | `GPIO13` | Must be polled LOW before SPI commands |
| **LoRa (`SX1262`)** | `DIO1` | `GPIO14` | Primary IRQ line (TX/RX done, timeout) |

### 2.3 FEM Power-Up Sequence (`KCT8103L` vs V4.2 `GC1109`)

A critical bring-up requirement on the V4R8 (`KCT8103L` high-power FEM) is **strict initialization ordering**:

1. Assert **`VFEM_Ctrl = GPIO7` HIGH** to power the FEM rail.
2. Assert **`FEM_CSD = GPIO2` HIGH** to enable the `KCT8103L` chip-shutdown/enable control.
3. **Only then** reset and initialize the `SX1262` over SPI, using **`PA_CTX = GPIO5`** to switch the FEM between TX and RX states.

Initializing the `SX1262` before `VFEM_Ctrl` and `FEM_CSD` are driven HIGH risks unpowered/unbiased front-end loading during RF calibration.

**V4.2 (`GC1109`) Variant Note:** Our firmware supports the V4.2 `GC1109` FEM build variant via compile-time flag `OB_HELTEC_GC1109=1`, which maps FEM control onto `GPIO46`. Because **`GPIO46` is the White LED on V4R8**, flashing a V4R8 firmware build onto a V4.2 `GC1109` board (or vice versa) causes silent LED/FEM pin contention. Clear compile-time gating and board-revision silkscreen/documentation differentiation are essential.

### 2.4 Physical RF Connector Ergonomics

On the V4R8 PCB:
- The **868 MHz LoRa IPEX connector** is located **next to the OLED display**.
- The **2.4 GHz (Wi-Fi / BLE) IPEX connector** is located on the **underside** of the PCB.

Because both ports use the same IPEX footprint and sit on opposite sides of a compact board, an operator can easily attach the sub-GHz antenna to the underside 2.4 GHz connector by mistake, leaving the `KCT8103L` high-power PA transmitting into an open circuit.

---

## 3. Security & Dual-Transport Architecture (`OpenBridge v5 sealed`)

The `ob-heltec-0.1` firmware implements the same hardened reverse-TCP agent architecture used across OpenBridge's ESP32-S3 targets:

- **Authenticated Encryption (`OpenBridge v5 sealed`):**
  - Ephemeral `X25519` ECDH handshake + `HKDF-SHA256` session key derivation + `XChaCha20-Poly1305` AEAD framing.
  - Implemented on the ESP32-S3 in `monocypher.c` and `sealed_v5.c`, with boot-time cryptographic self-test verified passing (`v5_selftest=0`).
  - Host adapter (`HeltecLoraBridge`) enforces `require_sealed=True` by default, rejecting unencrypted fallback.
- **Dual Transport:**
  - **USB-Serial-JTAG (`GPIO19/20`):** Framed with `OB-SER-SYNC` and bridged to a local host socket by `serial_gateway.py`.
  - **Wi-Fi STA TCP:** Reuses `wifi_link.c` (shared with OpenBridge's Elecrow CrowPanel ESP32-S3 agent). Credentials and target host/port are provisioned into NVS over the encrypted link via `heltec.set_wifi`, allowing untethered LAN operation from any USB power adapter.
- **Strict Method Allowlist & Refusal Surface:**
  - Exactly 12 RPC methods are permitted (`HELTEC_METHODS`): `sys.ping`, `sys.diag`, `heltec.info`, `heltec.wifi_status`, `heltec.led`, `heltec.oled`, `heltec.set_wifi`, `lora.status`, `lora.diag`, `lora.config`, `lora.send`, `lora.poll`.
  - Arbitrary command execution (`exec.run` / `HeltecLoraBridge.run_job`) is refused on both the Python adapter and the ESP32-S3 firmware.
  - Remote firmware changes are blocked by policy (`('firmware', '*')`).
  - Input validation runs before transmission (`freq_hz` in `863,000,000..870,000,000 Hz`, `sx_power_dbm` in `-9..18 dBm`, payload `1..200` bytes, OLED lines `0..21` chars), and `HeltecLora.set_reversible()` / `undo()` enforces read-back verification and exact single-step rollback.

---

## 4. Measured Silicon Benchmarks (`2026-12-09`)

All measurements below were captured on `2026-12-09` on the single Heltec WiFi LoRa 32 V4R8 unit (`1c:29:04:xx:xx:xx`, firmware `ob-heltec-0.1`, `v5_selftest=0`).

| Metric / Operation | USB (`COM13`, `OB-SER-SYNC`) | Wi-Fi STA TCP (`LAN port 9876`) |
|---|---|---|
| **`sys.ping` latency (`n=10`)** | `p50 = 2.0 ms`, `max = 20.95 ms` | `p50 = 4.98 ms`, `max = 24.72 ms` |
| **Battery ADC (`vbat_mv`)** | `3699 mV` | `3689 mV` |
| **868 MHz LoRa TX (`20 bytes`)** | `SF9`, `20 bytes` in `200 ms` | `868 MHz`, `20 bytes` in `200 ms` |
| **Meshtastic EU868 LongFast TX** | *(validated over Wi-Fi STA)* | `869525000 Hz`, `SF11`, `BW250`, `CR5`, `sx_power_dbm=10`, `sync_mode="meshtastic"` (`sync_word=0x24B4` for 8-bit `0x2B`): `30 bytes` in `429 ms` |
| **Reversible Config + Undo** | `SF9 → SF10 → SF9` Undo `exact=True` | Supported via same `lora.config` / read-back path |
| **SX1262 Health (`lora.diag`)** | `device_errors = 0`, `chip_status = 82` | `device_errors = 0`, `chip_status = 82` |

### 4.1 Dual-Node Over-the-Air LoRa RX/TX & Meshtastic EU868 LongFast Proof (`2026-12-09`)

A live 2-board over-the-air verification (`dev/heltec_dual_ota_smoke.py`) was completed on `2026-12-09` between two physical Heltec WiFi LoRa 32 V4R8 units running `ob-heltec-0.1`:
- **Node A:** Wi-Fi STA TCP `v5 sealed` over LAN port `9876` (`vbat_mv = 3689 mV`).
- **Node B:** USB-Serial-JTAG `COM14` `v5 sealed` via `serial_gateway.py` on port `9877` (`vbat_mv = 3694 mV`).

| Phase / Direction | RF Parameters & Payload | Measured OTA Result |
|---|---|---|
| **Phase 1 — A → B (EU868 Default)** | `868.0 MHz`, `SF7`, `BW125`, `CR5`, `sync_mode="private"` (`0x1424`), `sx_power_dbm=2`; `OpenBridge-OTA-A2B` (`18 bytes`, TX `69 ms`) | Received via `lora.poll`: `rssi_dbm = -75`, `snr_x4 = 47` (`+11.75 dB`), exact payload match, `crc_err_count = 0` |
| **Phase 1 — B → A (EU868 Default)** | Same RF config; `OpenBridge-OTA-B2A` (`18 bytes`, TX `69 ms`) | Received via `lora.poll`: `rssi_dbm = -75`, `snr_x4 = 49` (`+12.25 dB`), exact payload match, `crc_err_count = 0` |
| **Phase 2 — A → B (Meshtastic EU868 LongFast)** | `869.525 MHz`, `SF11`, `BW250`, `CR5`, `sync_mode="meshtastic"` (`0x24B4`), `sx_power_dbm=2`; 16B `build_meshtastic_header` + `OB-MESH-OTA-A2B` (`31 bytes`, TX `429 ms`) | Received via `lora.poll`: `rssi_dbm = -75`, `snr_x4 = 22` (`+5.5 dB`), parsed cleanly via `parse_meshtastic_header` (`dest=0xFFFFFFFF`, `packet_id=0xCAFE0001`, `hop_limit=3`, `want_ack=True`, `channel_hash=8`) |
| **Phase 2 — B → A (Meshtastic EU868 LongFast)** | Same RF config; 16B `build_meshtastic_header` + `OB-MESH-OTA-B2A` (`31 bytes`, TX `429 ms`) | Received via `lora.poll`: `rssi_dbm = -73`, `snr_x4 = 24` (`+6.0 dB`), parsed cleanly (`packet_id=0xCAFE0002`, `want_ack=False`, `channel_hash=8`) |
| **Final `lora.diag` & Restore** | Clean restore to `eu868_default` on both units | Node A: `tx_count=4`, `rx_count=2`, `crc_err_count=0`, `device_errors=0`, `chip_status=84`; Node B: `tx_count=2`, `rx_count=2`, `crc_err_count=0`, `device_errors=0`, `chip_status=82` |

**Engineering Observations:**
- End-to-end sealed RPC overhead on the ESP32-S3R8 is low on both transports (`p50 = 2.0 ms` over USB-Serial-JTAG and `4.98 ms` over Wi-Fi STA TCP), making interactive OLED updates and LoRa telemetry polling responsive.
- `lora.diag` consistently reported `device_errors=0` and `crc_err_count=0` across single-node and dual-node bidirectional OTA runs (`chip_status=82` / `84`), confirming clean PA/SX1262 RX/TX transitions on both `private` (`0x1424`) and `meshtastic` (`0x24B4`) sync words.
- Battery sense readings remained consistent across units and transports (`3699 mV` / `3689 mV` on Node A, `3694 mV` on Node B).

---

## 5. RF Compliance & Firmware Ergonomics Recommendations for Heltec R&D

### 5.1 EU868 Sub-Band ERP, Duty Cycle & Per-FEM Power Lookup Tables

In Europe (ETSI EN 300 220), permitted radiated power and duty cycle vary sharply across sub-bands within 868 MHz:

| EU868 Sub-Band | Typical Legal Limit (ERP / Duty Cycle) | Relevance to V4R8 + `KCT8103L` |
|---|---|---|
| **`868.0 – 868.6 MHz`** | `14 dBm` ERP / `1%` duty cycle | High-gain FEMs can easily overshoot `14 dBm` ERP if the SX1262 is driven at nominal `14 dBm` |
| **`869.4 – 869.65 MHz`** | `27 dBm` ERP / `10%` duty cycle | Meshtastic EU868 LongFast operates at `869.525 MHz`; higher ERP headroom, but PA input drive still requires characterized saturation bounds |

Because the `KCT8103L` sits between the `SX1262` and the antenna port, setting `SX1262` `SetTxParams` to a target EIRP/ERP directly—without subtracting measured FEM gain—can violate regional ERP limits or overdrive the PA. As a conservative safeguard, OpenBridge currently clamps `sx_power_dbm` to **`-9..18 dBm`** ahead of the `KCT8103L` (and used `sx_power_dbm=10` for the Meshtastic EU868 LongFast `869.525 MHz` run).

**Recommendation 1 — Publish Characterized FEM Gain LUTs:** Provide an official table mapping `SX1262 SetTxParams (dBm)` to measured antenna-port conducted output power (dBm) and current draw (mA) at `868 MHz` and `915 MHz` for both the **`KCT8103L`** (V4R8) and **`GC1109`** (V4.2) front-ends, together with recommended maximum `SX1262` drive values for `14 dBm`, `22 dBm`, and `27 dBm` regulatory tiers.

### 5.2 ESP-IDF 5.5.6 Build Ergonomics, OPI PSRAM `sdkconfig` & Pinout Documentation

**Recommendation 2 — Canonical Multi-Revision Pinout Diff Table (`V3` vs `V4.2 GC1109` vs `V4R8 KCT8103L`):** Publish a single side-by-side table and C header (`#ifdef` matrix) highlighting the OPI PSRAM (`GPIO33–37`) pin shifts (`Vext_Ctrl=GPIO40` active LOW, `VGNSS_Ctrl=GPIO42`, `White LED=GPIO46`, `VBAT=GPIO1`) and explicitly flagging that `GPIO46` is shared between V4R8 White LED and V4.2 `GC1109` FEM control.

**Recommendation 3 — Official ESP-IDF 5.5.x `sdkconfig.defaults` Template:** Ship a minimal, tested `sdkconfig.defaults` for V4R8 in Heltec's ESP-IDF repository covering `16MB` QIO Flash, `8MB` Octal OPI PSRAM (`CONFIG_SPIRAM_MODE_OCT=y`), and USB-Serial-JTAG console (`GPIO19/20`), so developers moving beyond Arduino/PlatformIO can achieve a working ESP-IDF 5.5.6 build on the first attempt.

**Recommendation 4 — Windows Build Path Note:** When compiling ESP-IDF 5.5.6 projects on Windows from network shares / UNC paths (`\\server\share\...`), CMake/Ninja and `cmd.exe` wrappers commonly fail or drop relative paths. Adding a one-line recommendation in Heltec's Windows ESP-IDF guide to build from a local drive path saves significant developer troubleshooting time.

### 5.3 Physical Silkscreen & Antenna Port Clarity

**Recommendation 5 — High-Contrast RF Port Marking:** Add clear PCB silkscreen markings distinguishing the **868/915 MHz LoRa IPEX port** (next to the OLED) from the **2.4 GHz Wi-Fi/BLE IPEX port** (underside), and include a prominent "attach LoRa antenna before TX" callout in the box insert to protect the `KCT8103L` PA from accidental unloaded transmission.

---

## 6. Transparent Next-Step Validation Scope

To keep partner reporting strictly grounded in verified evidence:

1. **Day 2 UTC Real-Hardware Run (`Verified by OpenBridge` Badge):** Per [`VERIFIED.md`](../VERIFIED.md), the green `Verified by OpenBridge` SVG badge requires at least **3 `VERIFIED` real-hardware runs across at least 2 distinct UTC days** (covering >= 5 distinct operations with independent oracles and published evidence files). Three `VERIFIED` runs (USB, Wi-Fi STA TCP, and dual-node OTA RX/TX) are now complete on Day 1 (`2026-12-09`, 1 UTC day); a **Day 2 distinct-UTC-day run** remains next before displaying the green badge.
2. **Third-Party Stock Meshtastic Firmware Interoperability (Protobuf + AES-CTR):**
   - **Dual-Node Over-the-Air LoRa RX/TX & Meshtastic EU868 LongFast Header/RF Verified (`2026-12-09`, 2 V4R8 boards, RSSI `-73..-75 dBm`, SNR `+5.5..+12.25 dB`, `0` CRC errors):** Live bidirectional over-the-air RX/TX and the 16-byte little-endian Meshtastic OTA header (`<III4B`, `build_meshtastic_header` / `parse_meshtastic_header`) over `meshtastic_eu868_longfast` (`869.525 MHz`, `SF11`, `BW250`, `0x24B4`) are now proven between two real V4R8 boards running `ob-heltec-0.1`.
   - Full **third-party stock Meshtastic firmware interoperability** (Protobuf `Data` payload + AES-CTR default-channel `AQ==` encryption/decryption against a node running official Meshtastic firmware) remains the next validation milestone.
