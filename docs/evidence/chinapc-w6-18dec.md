# Hardware Evidence Record — ChinaPC / SZBOX W6 (`2026-12-18`)

- **Evidence Classification:** `REAL_HARDWARE`
- **Capture Date:** `2026-12-18`
- **Target Machine:** `DESKTOP-MO9NGSS` (ChinaPC / SZBOX W6; SMBIOS reported `UNIQCELL Q15.6`)
- **Cross-References:**
  - Partner Profile: [CHINAPC.md](../partners/CHINAPC.md)
  - OEM / R&D Technical Feedback: [TECHNICAL_FEEDBACK.md](../partners/chinapc/TECHNICAL_FEEDBACK.md)
  - Permanent Host Operations Guide: [W6_OPENBRIDGE_HOST.md](../partners/chinapc/W6_OPENBRIDGE_HOST.md)
  - Windows 10 Bring-Up Report: [W6_WINDOWS10_REPORT.md](../partners/chinapc/windows10/W6_WINDOWS10_REPORT.md)
  - Architecture Diagram: [chinapc-w6-architecture.svg](../assets/partners/chinapc-w6-architecture.svg)

---

## 1. Platform, Firmware & OS Baseline

| Attribute | Verified Value (2026-12-18) | Notes |
| :--- | :--- | :--- |
| **Hostname** | `DESKTOP-MO9NGSS` | Physical W6 unit under test |
| **BIOS Vendor / Version** | `American Megatrends Inc. HL0201` | Release date `2026-09-14` |
| **SMBIOS System Identity** | `UNIQCELL Q15.6` | OEM string mismatch flagged as `P1` |
| **Shipped OS (Pre-Remediation)** | Windows 10 Pro `21H2` (`19044.1415`) | Contained `C:\Test_Tool` QA residue, `hiberfil.sys`, `18` language packs, `TPM-WMI 1801` |
| **Validated OS (Post-Remediation)** | Windows 10 Pro `22H2` (`19045.6466`) | Upgraded cleanly; 0 PnP errors |
| **Physical Memory (`Win32_PhysicalMemory`)** | `4 × 1.5 GB` (`6.0 GB` physical, `1600 MT/s`) | SMBIOS Type 17 placeholders: `Manufacturer: ABCD`/`0000`, `PartNumber: 123456789012345678` |
| **OS-Visible RAM (`TotalPhysicalMemory`)** | `6284484608` bytes (`5993 MB`) | Discrepancy vs. expected `8 GB` flagged as `P1` |
| **Wired Network** | Realtek PCIe GbE | Negotiated at `100 Mbps` during capture |
| **Wireless Network** | Intel Dual Band Wireless-AC 3165 | Driver `19.51.50.2` (Intel EOL hardware) |
| **Audio Subsystem** | Everest Semiconductor `ES8336` | Requires Intel `Serial IO` I2C controller drivers |

### Factory QA Residue Observed Prior to Cleanup

- Directory `C:\Test_Tool` present on shipping Windows `21H2` image containing: `F152`, `TEST01`, `Todesktop`, `TOOL`, `COPY_FOR_AUDIT_MODE.cmd`, `TestAudio.mp3`, and `TEST_video.mp4`.
- Event Log entry `TPM-WMI 1801` observed (Secure Boot CA/key update required).

---

## 2. Driver Remediation Evidence (`w6_driver_pack/`)

A reproducible offline driver archive (`w6_driver_pack/`) was assembled and verified during bring-up:

- **Archive Composition:** `9` SHA-256 verified packages + `13` exported INF driver bundles (`exported_infs/`).
- **Remediated Devices:**
  - **Intel SM Bus Controller (`5AD4`):** Resolved from Device Manager `Error 28` to healthy operational state.
  - **Intel HD Graphics 500:** Upgraded from legacy `2018` factory driver to **`31.0.101.2145`**.
  - **Silicon Labs CP210x USB-to-UART Bridge (`10C4:EA60`):** Resolved from `CM_PROB_FAILED_INSTALL` to operational driver **`11.5.0.417`** (`oem40.inf`).
  - **Intel `Serial IO` I2C + Everest `ES8336`:** Exported into `exported_infs/` for clean-install preservation.
- **Post-Remediation PnP Status:** **`0` Device Manager / PnP errors**.

---

## 3. Zigbee 3.0 Coordinator Verification (Sonoff ZBDongle-E)

| Property | Verified Value |
| :--- | :--- |
| **Hardware Model** | Sonoff ZBDongle-E (Silicon Labs CP2102N USB-UART) |
| **USB VID:PID** | `10C4:EA60` |
| **Assigned Port** | `COM3` |
| **Windows Driver** | Silicon Labs CP210x `11.5.0.417` (`oem40.inf`) |
| **Coordinator Stack** | `EmberZNet 7.4.4.0` |
| **EZSP Protocol Version** | `EZSP v13` |
| **Bootloader** | `Gecko Bootloader v2.04.02` |
| **Zigbee2MQTT Serial Config** | `adapter: ember`, `baudrate: 115200`, `rtscts: false` |
| **Zigbee Network Parameters** | `channel: 25`, `panId: 55072`, `permit_join: false` |
| **IEEE EUI-64 / USB Serial** | `[REDACTED — excluded per repository security policy]` |

### Real App-Less End-Device Pairing (`SONOFF SNZB-03P`) & CLI `z2m_sensor` Verification (`2026-12-18 20:52`)

A real **SONOFF `SNZB-03P`** motion sensor was paired directly to the W6 `ZBDongle-E` (`COM3`, `Zigbee2MQTT 2.14.4`, channel `25`) with **no Android app**:

| Attribute | Verified Value (`2026-12-18 20:52`) | Notes |
| :--- | :--- | :--- |
| **Pairing Sequence** | `permit_join` opened `20:49:32` (`254s`) -> joined `20:49:35` -> interviewed & configured `20:49:40` to `20:49:43` -> renamed `snzb03p_motion` (`retain: true`) -> `permit_join` closed `20:50:21` | Coordinator confirmed `[STACK STATUS] Network closed.` |
| **Restart Persistence** | `20:51:00` Z2M restart -> `Currently 1 devices are joined.`, `availability: online` | Device persisted cleanly across restart |
| **Detected Metadata** | `vendor: SONOFF`, `model: SNZB-03P`, `manufacturer: eWeLink`, `date_code: 20231018`, `software_build_id: 2.2.1`, `type: EndDevice`, `supported: true` | IEEE EUI-64 `[REDACTED]` |
| **Live MQTT Telemetry** | `occupancy: true`, `motion_timeout: 60`, `battery: 100` (%), `voltage: 2900` (mV), `linkquality: 204` to `220` (LQI) | Observed live on loopback broker (`127.0.0.1:1883`) |
| **OpenBridge CLI Fix (`src/cli.py`)** | Added missing `'z2m_sensor'` (`Zigbee2MqttSensor`, already supported in `src/adapters/mqtt.py`) to `choices` / `cmd_mqtt_read` / `cmd_mqtt_do`; deployed on W6 | Read helper added: `C:\ProgramData\OpenBridge\read_snzb03p.cmd` |
| **OpenBridge CLI Read Check** | `openbridge mqtt read --host 127.0.0.1 --port 1883 --family z2m_sensor --id snzb03p_motion` -> `read_only: True`, `READ_RC=0` | PASS |
| **OpenBridge CLI Write Guard** | `openbridge mqtt do` (`--family z2m_sensor`, `--consent ALLOW`) -> refused `MQTT_REFUSED` (`DO_RC=2`) | PASS (read-only safety enforced) |

> **Retained-state note:** `retain: true` was enabled right after the last `occupancy: true` message; the next motion event (or timeout expiration) will publish the retained state for `openbridge mqtt discover` / `read`.

---

## 4. Runtime Software Stack & Live Service Verification

### Installed Runtimes & Services

| Component | Verified Version | Configuration / Binding | Verification Result |
| :--- | :--- | :--- | :--- |
| **Git** | `2.56.1.2` | System `PATH` | Installed & verified |
| **Python (x64)** | `3.14.11` | System `PATH` | Installed & verified |
| **Node.js** | `v24.24.0` | System `PATH` | Installed & verified |
| **pnpm** | `11.26.0` | System `PATH` | Installed & verified |
| **Eclipse Mosquitto** | `2.1.4` | Service `mosquitto` (`Automatic`), strict loopback `127.0.0.1:1883`, loopback-only `allow_anonymous true` | Running & accepting loopback MQTT clients |
| **Zigbee2MQTT** | `2.14.4` (`zigbee-herdsman 11.3.0`, `zigbee-herdsman-converters 26.139.0`) | `C:\Zigbee2MQTT\`, `COM3`, frontend `http://127.0.0.1:8080`, `permit_join: false` | Live — **`HTTP 200`** |
| **OpenBridge** | `0.7.0` (`main` commit `4b634e2`) | `C:\OpenBridge\`, `pip install -e ".[all]"` (`bleak`, `tinytuya`, `pillow`, `cryptography`, `piper-tts`, `onnxruntime`), `http://127.0.0.1:18765` | Live — **`HTTP 200`** |

### Persistent Boot Automation (`AtStartup`)

- Windows Service: `mosquitto` (`Automatic`)
- `SYSTEM` Scheduled Tasks (`AtStartup`):
  - `OpenBridgeServer_Boot`
  - `OpenBridge_Zigbee2MQTT_Boot`
  - `BridgeClientLAN_Boot`

---

## 5. Automated Diagnostics & Live Resource Footprint

All measurements below were captured on `2026-12-18` with **Windows 10 Pro `22H2`**, **Eclipse Mosquitto `2.1.4`**, **Zigbee2MQTT `2.14.4`**, and **OpenBridge `0.7.0`** running concurrently:

| Check / Metric | Observed Result | Status |
| :--- | :--- | :--- |
| **`openbridge doctor`** | `required_global: READY` | PASS |
| **`openbridge test smoke`** | `SMOKE_RC=0` | PASS |
| **OpenBridge HTTP Endpoint (`127.0.0.1:18765`)** | `HTTP 200` | PASS |
| **Zigbee2MQTT Frontend (`127.0.0.1:8080`)** | `HTTP 200` | PASS |
| **Device Manager PnP Health** | `0` errors | PASS |
| **RAM Used / Free (of `5993 MB` OS-visible)** | **`2884 MB` used / `3110 MB` free** | PASS (51.9% free) |
| **Disk Used / Free (128 GB eMMC)** | **`32.89 GB` used / `85.47 GB` free** | PASS (72.2% free) |

---

## 6. Explicit Scope Boundaries & Non-Executed Items

The following items were **not** completed during the `2026-12-18` hardware session and are explicitly recorded as pending:

| Item | Status on `2026-12-18` | Tracking / Next Step |
| :--- | :--- | :--- |
| **Additional Zigbee End Devices (Door Sensor & Smart Plug)** | **Not yet tested** | Next in queue (`SNZB-03P` paired & verified at `20:52`) |
| **Mode B — Home Assistant OS Bare-Metal (`issue #243`)** | **`not run`** | Bare-metal x86-64 validation (no Hyper-V/VM) deferred to `issue #243` |
| **Long-Term Soak Milestones (`DAY_14_REPORT.md` / `DAY_30_REPORT.md`)** | **Not yet produced** | Requires 14-day and 30-day continuous runtime logging |

---

## 7. Security & Redaction Compliance

In accordance with OpenBridge evidence publication rules, this record contains:
- **Zero** raw IEEE EUI-64 coordinator or end-device addresses.
- **Zero** full hardware or USB serial numbers.
- **Zero** local user-profile filesystem paths (system paths only: `C:\OpenBridge\`, `C:\ProgramData\OpenBridge\`, `C:\Zigbee2MQTT\`, and the factory QA path `C:\Test_Tool`).
- **Zero** passwords, API tokens, or Zigbee network-key backup payloads.
