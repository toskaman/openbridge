# Hardware Evidence Record — ChinaPC / SZBOX W6 (`2026-12-18`)

- **Evidence Classification:** `REAL_HARDWARE`
- **Capture Date:** `2026-12-18`
- **Target Machine:** `DESKTOP-MO9NGSS` (ChinaPC / SZBOX W6; SMBIOS reported `UNIQCELL Q15.6`)
- **Cross-References:**
  - Partner Profile: [CHINAPC.md](../partners/CHINAPC.md)
  - OEM / R&D Technical Feedback: [TECHNICAL_FEEDBACK.md](../partners/chinapc/TECHNICAL_FEEDBACK.md)
  - Permanent Host Operations Guide: [W6_OPENBRIDGE_HOST.md](../partners/chinapc/W6_OPENBRIDGE_HOST.md)
  - Windows 10 Bring-Up Report: [W6_WINDOWS10_REPORT.md](../partners/chinapc/windows10/W6_WINDOWS10_REPORT.md)
  - R&D Hardware Benchmark JSON: [w6_rd_benchmark_2026-12-18.json](../partners/chinapc/windows10/logs/w6_rd_benchmark_2026-12-18.json) (`chinapc-w6-rd-benchmark-v1`, `measured_at_utc: 2026-12-18T20:03:28Z`)
  - Architecture Diagram: [chinapc-w6-architecture.svg](../assets/partners/chinapc-w6-architecture.svg)

---

## 1. Platform, Firmware & OS Baseline

| Attribute | Verified Value (2026-12-18) | Notes |
| :--- | :--- | :--- |
| **Hostname** | `DESKTOP-MO9NGSS` | Physical W6 unit under test |
| **CPU / Thermal / Power** | `Intel Celeron N3450 @ 1.10GHz` (`4C/4T`, `1101 MHz`) | Idle load `0% / 1.21% / 0.14%`; `ACPI\ThermalZone\TZ01_0 = 47.1 °C`; `Balanced`; `hiberfil_present: false`, `battery_present: false` |
| **BIOS Vendor / Version** | `American Megatrends Inc. HL0201` | Release date `2026-09-14` |
| **SMBIOS System Identity** | `UNIQCELL Q15.6` | Double SMBIOS/Baseboard mismatch flagged as `P1` |
| **Baseboard Identity** | `MEDIACOM GTZS` | `baseboard_manufacturer: MEDIACOM`, `baseboard_product: GTZS` (diverges from `UNIQCELL Q15.6`) |
| **Storage (Corrected)** | **`ShiJi 128GB`** (`SATA SSD`, `Healthy`, `119.24 GB`) | **SATA SSD, not eMMC**; `C:` NTFS `118.35 GB` (`32.89 GB` used, `85.46 GB` free); 16 MB seq bench: **`156.19 MB/s`** `fsync` write / **`740.51 MB/s`** OS-cached read |
| **Shipped OS (Pre-Remediation)** | Windows 10 Pro `21H2` (`19044.1415`) | Contained `C:\Test_Tool` QA residue (`854` files / `596.5 MB`), `hiberfil.sys`, `18` language packs, `TPM-WMI 1801` |
| **Validated OS (Post-Remediation)** | Windows 10 Pro `22H2` (`19045.6466`) | Upgraded cleanly; `0` PnP errors system-wide |
| **Physical Memory (`Win32_PhysicalMemory`)** | `4 × 1.5 GB` (`6.0 GB` physical, `1600 MT/s`, `form_factor: 8`) | SMBIOS Type 17 placeholders: `Manufacturer: ABCD`/`0000`, `PartNumber: 123456789012345678` |
| **OS-Visible RAM (`TotalPhysicalMemory`)** | `6284484608` bytes (`5993.4 MB`) | Discrepancy vs. expected `8 GB` flagged as `P1` |
| **Wired Network (`Ethernet 2`)** | Realtek PCIe GbE (`10.79.50.1003`, `2025-10-03`) | Linked at `100 Mbps` (`Auto Negotiation`, `Energy-Efficient Ethernet=Enabled`, `WOL & Shutdown Link Speed=10 Mbps First`) |
| **Wireless Network (`Wi-Fi 2`)** | Intel Dual Band Wireless-AC 3165 (`19.51.50.2`, `2023-11-07`) | `Disconnected` during capture (Intel EOL hardware) |
| **Audio Subsystem** | Everest Semiconductor `ES8336` | Requires Intel `Serial IO` I2C controller drivers |
| **Security & Platform State** | `Secure Boot: False`, `TPM: present=false` | `Defender=True / RealTime=True`, Firewall `1/1/1`; `4/4` System Log errors in 24h = `Microsoft-Windows-TPM-WMI 1801` |
| **Windows 10 HA Capabilities** | `HYPER_V=Disabled`, `WSL_FEATURE=Disabled`, `docker=MISSING` | Native Mode A host; no local VM/container layer enabled |

### Factory QA Residue Observed Prior to Cleanup

- Directory `C:\Test_Tool` present on the unit measured at **`854` files / `596.5 MB`**, containing: `F152`, `TEST01`, `Todesktop`, `TOOL`, `COPY_FOR_AUDIT_MODE.cmd`, `TestAudio.mp3`, and `TEST_video.mp4`.
- `4/4` System Event Log errors over 24h were `Microsoft-Windows-TPM-WMI 1801` (`Secure Boot: False`, `TPM: present=false`).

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
| **Assigned Port & USB Topology** | `COM3` (`Port_#0002.Hub_#0001` on `USB\ROOT_HUB30`, `ProblemCode=0`; USB 2.0 extension cable recommended) |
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

- Windows Service: `mosquitto` (`Running` / `Automatic`)
- `SYSTEM` Scheduled Tasks (`AtStartup`, all verified `Running` at `2026-12-18 21:05`):
  - `OpenBridgeServer_Boot`
  - `OpenBridge_Zigbee2MQTT_Boot`
  - `BridgeClientLAN_Boot`

---

## 5. Automated Diagnostics, R&D Benchmark & Test Campaign (`2026-12-18 21:05`)

### 5.1 Live Hardware Footprint & Latency (`REAL_HARDWARE`, `w6_rd_benchmark_2026-12-18.json`)

Captured directly on `DESKTOP-MO9NGSS` (`chinapc-w6-rd-benchmark-v1`, `measured_at_utc: 2026-12-18T20:03:28Z`) with **Windows 10 Pro `22H2`**, **Eclipse Mosquitto `2.1.4`**, **Zigbee2MQTT `2.14.4`**, and **OpenBridge `0.7.0`** running concurrently:

| Check / Metric | Observed Result (`REAL_HARDWARE`) | Status |
| :--- | :--- | :--- |
| **CPU / Idle Load / Thermal** | `Intel Celeron N3450 @ 1.10GHz` (`4C/4T`), idle `0% / 1.21% / 0.14%`, `ACPI\ThermalZone\TZ01_0 = 47.1 °C` | PASS |
| **RAM Used / Free (of `5993.4 MB` OS-visible)** | **`2662.3 MB` used (`44.4%`) / `3331 MB` free** (`pagefile: 960 MB` alloc / `363 MB` used; initial `20:25` check: `2884 MB` used / `3110 MB` free) | PASS |
| **Storage (`ShiJi 128GB SATA SSD`, `C:` NTFS `118.35 GB`)** | **`32.89 GB` used / `85.46 GB` free**; 16 MB seq bench: **`156.19 MB/s`** `fsync` write / **`740.51 MB/s`** OS-cached read | PASS |
| **Device Manager PnP Health** | `0` errors across system (`ZBDongle-E` `ProblemCode=0`) | PASS |
| **`openbridge doctor` / `test smoke`** | `RC=0` (`required_global: READY`) / `RC=0` | PASS |
| **`openbridge ha status`** | `RC=0` (`connected: False`, no bare-metal HA OS host connected yet) | PASS |
| **`openbridge mqtt discover`** | `RC=0` (`count: 0`, awaiting next retained payload on `snzb03p_motion`) | PASS |
| **`openbridge mqtt read` / `do` (`z2m_sensor`)** | `read --family z2m_sensor --id snzb03p_motion` -> `RC=0` (`read_only: True`); `do ... --consent ALLOW` -> `RC=2` (`MQTT_REFUSED`) | PASS |

| Service / Probe (`n=20` each, `20/20 OK`) | Live Memory Footprint | Latency (`min` / **`p50`** / `p95` / `max`) | Payload / Notes |
| :--- | :--- | :--- | :--- |
| **`openbridge-server`** (`python.exe`, HTTP `127.0.0.1:18765`) | `5.99 MB` WS / `27.79 MB` private | `75.79 ms` / **`76.72 ms`** / `118.59 ms` / `152.28 ms` | `HTTP 200`, `46697 B` |
| **`zigbee2mqtt`** (`node.exe`, HTTP `127.0.0.1:8080`) | `14.3 MB` RSS (`0.2385%`, `uptime=605s`) | `31.34 ms` / **`32.05 ms`** / `35.2 ms` / `38.01 ms` | `HTTP 200`, `886 B`; MQTT `connected=true`, `queued=0` |
| **`mosquitto.exe`** (TCP `127.0.0.1:1883`) | `9.37 MB` WS / `2.97 MB` private | `1.39 ms` / **`1.43 ms`** / `1.55 ms` / `16.37 ms` | Loopback MQTT broker |
| **MQTT pub/sub RTT** (OpenBridge `mqtt.Client`) | Loopback client probe | `50.08 ms` / **`62.5 ms`** / `62.71 ms` / `64.59 ms` | Includes `poll(timeout=0.05)` |

### 5.2 Automated OpenBridge + HA + MQTT + Zigbee Test Campaign (`LOOPBACK / EMULATED`)

All automated test suites below use local loopback/emulated Home Assistant and MQTT test doubles (strictly separated from bare-metal HA OS validation):

| Execution Host | Suite Scope | Result | Runtime |
| :--- | :--- | :--- | :--- |
| **ChinaPC W6 (`DESKTOP-MO9NGSS`)** | 10 core suites (`test_mqtt`, `test_mqtt_z2m_sensors`, `test_sonoff_door_plug`, `test_mqtt_cli`, `test_home_assistant`, `test_ha_ingest_interop`, `test_ha_say`, `test_ha_soak`, `test_w6_eval`, `test_w6_eval_emulated`) | **`150/150 PASS`** | `61.988s` |
| **ChinaPC W6 (`DESKTOP-MO9NGSS`)** | Sawatell E2E | **`10/10 PASS`** | `16.033s` |
| **ChinaPC W6 (`DESKTOP-MO9NGSS`)** | AirGradient HA | **`91/91 PASS`** | `40.713s` |
| **ChinaPC W6 (`DESKTOP-MO9NGSS`)** | `test_flagship_chain` + `test_chaos_network` + `test_no_local_leaks` | **`12/12 PASS`** | `45.857s` |
| **ChinaPC W6 Total** | **All 4 batches directly on W6 (`0` fail, `0` error)** | **`263/263 PASS`** | `164.591s` |
| **Dev Workstation** | Core 10 (`150/150`, `56.391s`) + Sawatell E2E (`10/10`, `15.292s`) + AirGradient HA (`91/91`, `35.215s`) + extended (`40/40`, `8.703s`: `test_flagship_chain`, `test_chaos_network`, `test_watch_vacuum_chain`, `test_hardware_api`, `test_f90_http_harden`, `test_refusal_channel`) | **`291/291 PASS`** | `115.601s` |

---

## 6. Explicit Scope Boundaries & Non-Executed Items

The following items were **not** completed during the `2026-12-18` hardware session and remain strictly **`not run`**:

| Item | Status on `2026-12-18` | Tracking / Next Step |
| :--- | :--- | :--- |
| **New Retained Message on `zigbee2mqtt/snzb03p_motion`** | **Pending (`not run`)** | `retain: true` was enabled after the last payload; awaiting next motion/timeout event for `mqtt discover` / `read` |
| **Additional Zigbee End Devices (Door Sensor & Smart Plug)** | **`not run`** | Next in queue (`SNZB-03P` paired & verified at `20:52`) |
| **Mode B — Home Assistant OS Bare-Metal (`issue #243`)** | **`not run`** | Real bare-metal HA OS x86-64 validation (no Hyper-V/VM), door sensor + smart plug, and mains power-loss tests deferred to `issue #243` |
| **Long-Term Soak Milestones (`DAY_14_REPORT.md` / `DAY_30_REPORT.md`)** | **`not run`** | Requires 14-day and 30-day continuous runtime logging |

---

## 7. Security & Redaction Compliance

In accordance with OpenBridge evidence publication rules, this record contains:
- **Zero** raw IEEE EUI-64 coordinator or end-device addresses.
- **Zero** full hardware or USB serial numbers.
- **Zero** local user-profile filesystem paths (system paths only: `C:\OpenBridge\`, `C:\ProgramData\OpenBridge\`, `C:\Zigbee2MQTT\`, and the factory QA path `C:\Test_Tool`).
- **Zero** passwords, API tokens, or Zigbee network-key backup payloads.

### Post-Remediation Verified on W6 (`2026-12-18 21:40`)

- **`C:\Test_Tool` removed:** `854` factory QA files deleted (`exists=False`), **`598.28 MB` freed** (`C:` free space `85.459 GB -> 86.043 GB`, used `32.311 GB`).
- **`Ethernet 2` (`Realtek PCIe GbE`, `10.79.50.1003`) unlocked to `1 Gbps Full Duplex`:** disabling `*EEE`, `EnableGreenEthernet`, and `PowerSavingMode` (while keeping `Auto Negotiation` enabled and `0` packet errors) shifted the link from `100 Mbps` to **`1 Gbps Full Duplex`** (`DIAGNOSIS: UNLOCKED_1GBPS`).
