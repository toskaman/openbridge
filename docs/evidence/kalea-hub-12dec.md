# Kalea Informatique USB DATA3.2 GEN2 HUB 7 Data Ports — Hardware Validation Report (Day 1, 2026-12-12)

- **Device Under Test:** Kalea Informatique USB DATA3.2 GEN2 HUB 7 Data Ports (`HUB USB 3.2 10G x7 on-off`, chipset VIA Labs VL822 `VID_2109`, external `12V 2A` power supply, [Kalea Informatique](https://www.kalea-informatique.com/))
- **Validation Run:** Day 1 UTC (`2026-12-12T14:59:34Z`), reproducible scripts at commit `0b49016798fc1c3b007ecd9e30d7880a6b0064e6` (`dev/kalea_hub_bench.py`, `dev/kalea_hub_linux_probe.py`, `tests/unit/test_kalea_hub_bench.py`)
- **Host Environment:** Windows 10 `10.0.19045` (`AMD USB 3.10 eXtensible 1.10`, Python `3.14.4`); Linux WSL2 (`6.18.58.1-microsoft-standard-WSL2 x86_64`) via `usbipd` (`vhci_hcd`)
- **Raw Evidence Artifacts:** `artifacts/bench/kalea_win_real_12dec.json`, `artifacts/bench/kalea_wsl_usbip_12dec.json`

## 1. Executive Summary & Multi-OS Validation Matrix

On a real Windows 10 host connected to a SuperSpeed root port (`Port_#0004.Hub_#0001`), the Kalea Informatique 7-port VL822 hub enumerated all four internal cascade nodes cleanly (`SS 5G` on USB 3.x and `HS 480M` on USB 2.0) with self-powered individual per-port power switching (`PPPS`) and per-port over-current protection descriptors (`wHubCharacteristics` `0x00E9` / `0x0009`). Two active IoT/HMI bench devices — an **AirGradient ONE I-9PSL** (`500 mA` declared) and an **Elecrow CrowPanel Advance 4.3"** (`98 mA` declared) — ran simultaneously on tier-1 through the hub with zero read errors, `100%` COM port retention (`COM15`, `COM18`), zero Windows Event Log errors or unexpected resets, a full encrypted **OpenBridge `v5 sealed`** session (`p50 = 31.28 ms`), and live 6-device inter-device routing (`panel.set_devices` in `93.6 ms`). Both downstream devices also passed cleanly into Linux WSL2 via `usbipd` with zero USB `dmesg` errors.

| Operating System / Environment | Status | Scope Verified or Planned | Exact Verification Command(s) |
|---|---|---|---|
| **Windows 10 (`10.0.19045`, Native Host)** | **Measured (Pass)** | Full 4-node VL822 cascade (`SS 5G` + `HS 480M`), IOCTL `EX_V2` & hub descriptors (`0x00E9`/`0x0009`), simultaneous AirGradient ONE + CrowPanel-43 `v5 sealed`, `panel.set_devices` (`93.6 ms`), COM retention, Event Log (`0` errors) | `python dev/kalea_hub_bench.py --mode all --out artifacts/bench/kalea_win_real_12dec.json` |
| **Linux WSL2 (`6.18.58.1-microsoft-standard-WSL2` via `usbipd`)** | **Measured (Downstream Passthrough Pass)** | Both Kalea downstream devices (`303a:1001` on `5-2`, `1a86:7522` on `5-3`) attached under `vhci_hcd`, visible in `lsusb`, cleanly detached, `0` USB `dmesg` errors (hub controller itself stays on Windows host) | `usbipd attach --wsl --busid 5-2` / `5-3` + `lsusb` + `dmesg` (`artifacts/bench/kalea_wsl_usbip_12dec.json`) |
| **Ubuntu / Linux Bare-Metal (`xHCI`)** | **Not Measured / Planned** | Native VL822 `lsusb -t` / BOS descriptor inspection, real `uhubctl` software PPPS VBUS switching test, `/dev/serial/by-id` vs `/dev/serial/by-path` retention | `lsusb -t && lsusb -d 2109: -v && sudo uhubctl && python3 dev/kalea_hub_linux_probe.py` |
| **macOS (`IOUSBHost`)** | **Not Measured / Planned** | Native USB 3.2 topology, `IOUSBHost` speed negotiation, serial `/dev/cu.*` stability, `uhubctl` PPPS check (no physical macOS machine available locally) | `system_profiler SPUSBDataType && ioreg -p IOUSB -l -w 0 && uhubctl` |

## 2. VL822 Hardware Topology, Cascade & USB Descriptors

### 2.1 Pre-Switch High-Speed Fallback vs. Active SuperSpeed Cascade

Before moving the hub to a SuperSpeed USB 3.x host port, an initial capture documented a USB 2.0 High-Speed-only enumeration state in which both `PID_2822` USB 2.0 hubs were active while the `PID_0822` USB 3.x nodes remained disconnected (`Present=False`). After connecting the hub to SuperSpeed root port `Port_#0004.Hub_#0001` on `USB\ROOT_HUB30\5&201A262C&0&0` (`AMD USB 3.10 eXtensible 1.10`), all 4 nodes of the VIA Labs VL822 `1x4 + 1x4` 7-port cascade enumerated cleanly (`Present=True`, `OK` / `Début`, driver `usbhub3.inf`, `anomalies: []`):

| VL822 Node Instance ID | VID:PID | Bus | Cascade Tier | Parent Node | Location Info | Negotiated Link | Status |
|---|---|---|---|---|---|---|---|
| `USB\VID_2109&PID_0822\6&28CF390B&0&4` | `2109:0822` | USB 3.x | `tier-1` | `USB\ROOT_HUB30\5&201A262C&0&0` | `Port_#0004.Hub_#0001` | `SS 5G` | `OK` (`Present=True`) |
| `USB\VID_2109&PID_0822\7&10EA5CC6&0&4` | `2109:0822` | USB 3.x | `tier-2` | `USB\VID_2109&PID_0822\6&28CF390B&0&4` (Port 4) | `Port_#0004.Hub_#0007` | `SS 5G` (`bcdUSB 3.20`) | `OK` (`Present=True`) |
| `USB\VID_2109&PID_2822\6&28CF390B&0&8` | `2109:2822` | USB 2.0 | `tier-1` | `USB\ROOT_HUB30\5&201A262C&0&0` | `Port_#0008.Hub_#0001` | `HS 480M` | `OK` (`Present=True`) |
| `USB\VID_2109&PID_2822\7&209CB601&0&4` | `2109:2822` | USB 2.0 | `tier-2` | `USB\VID_2109&PID_2822\6&28CF390B&0&8` (Port 4) | `Port_#0004.Hub_#0005` | `HS 480M` (`bcdUSB 2.10`) | `OK` (`Present=True`) |

### 2.2 Root Hub `IOCTL_USB_GET_NODE_CONNECTION_INFORMATION_EX_V2` Telemetry

Probing `USB\ROOT_HUB30\5&201A262C&0&0` confirmed the exact link-speed negotiation flags across root ports on the host controller:

| Root Hub Port | Attached Device | `EX_V2` `flags` | `operating_ss` | `ss_capable` | `operating_ssp` | `ssp_capable` | Measured Upstream Link |
|---|---|---|---|---|---|---|---|
| **Root Port 4** | Kalea VL822 USB 3.x (`2109:0822`) | `0x3` | `True` | `True` | `False` | `False` | **SuperSpeed 5 Gbps (`SS 5G`)** on this host controller / root port |
| **Root Port 8** | Kalea VL822 USB 2.0 companion (`2109:2822`) | `0xa` | `False` | `True` | `False` | `True` | High-Speed `480 Mbps` companion (`ssp_capable=True`) |
| **Root Port 3** | SSK DK204 NVMe Dock (`0BDA:9210`, outside hub) | `0xb` | `True` | `True` | `False` | `True` | SuperSpeed 5 Gbps (`ssp_capable=True`) |

Inside the VL822 cascade, `tier-1` `PID_2822` Port 4 (to `tier-2` `PID_2822`) reported `bcdUSB 2.10`, `HS 480M`, `ss_capable_or_higher=True`, `ssp_capable_or_higher=True`; `tier-1` `PID_0822` Port 4 (to `tier-2` `PID_0822`) reported `bcdUSB 3.20`, `SS 5G`, `operating_ss_or_higher=True`, `ss_capable_or_higher=True`, `operating_ssp_or_higher=False`, `ssp_capable_or_higher=False`.

### 2.3 Measured VL822 Hub Descriptors (`wHubCharacteristics`)

| Hub Descriptor Field | `PID_2822` (USB 2.0, tier-1 & tier-2) | `PID_0822` (USB 3.x, tier-1 & tier-2) |
|---|---|---|
| `bNbrPorts` | `4` | `4` |
| `wHubCharacteristics` (raw) | `0x00E9` | `0x0009` |
| `power_switching_mode` / `ppps_supported` | `individual_ppps` (`True`) | `individual_ppps` (`True`) |
| `overcurrent_protection_mode` | `individual` | `individual` |
| `compound_device` | `False` | `False` |
| `port_indicators_supported` | `True` | `False` |
| `tt_think_time_fs_bit_times` | `32` | `8` |
| `power_on_to_power_good_ms` | `350 ms` | `350 ms` |
| `hub_control_current_ma` | `100 mA` | `0 mA` |
| `hub_is_bus_powered` | `False` (Self-Powered, `12V 2A` adapter) | `False` (Self-Powered, `12V 2A` adapter) |

## 3. Live Downstream Devices, OpenBridge `v5 sealed` & Inter-Device Routing

Both real bench devices were connected simultaneously to `tier-1` of the Kalea VL822 hub (`PID_2822`, `6&28CF390B&0&8`):

| Downstream Device | Port / Tier | VID:PID & Chip Family | COM Port | Speed / `MaxPower` | Serial Identity |
|---|---|---|---|---|---|
| **AirGradient ONE I-9PSL** | Port 2, `tier-1` (`USB2`) | `303A:1001` (Espressif ESP32-C3 USB JTAG/Serial, `bcdUSB 2.00`) | `COM15` | `FS 12M` / `500 mA` | Unique serial (`f8:5b:1b:xx:xx:xx`) |
| **Elecrow CrowPanel Advance 4.3"** (`CROWPANEL-43`) | Port 3, `tier-1` (`USB2`) | `1A86:7522` (WCH CH340K to ESP32-S3, `bcdUSB 1.10`) | `COM18` | `FS 12M` / `98 mA` | No unique USB serial (`LOCATION=1-8.3:x.0`, instance `7&209CB601&0&3`) |

### 3.1 AirGradient ONE I-9PSL (`COM15`) Live Telemetry Through Kalea Hub

| Check | Measured Result |
|---|---|
| Non-destructive serial open (`115200`, no DTR/RTS reset) | `open_ok: True`, `open_latency_ms: 1.38 ms`, `read_errors: 0` |
| 6.0 s telemetry capture | `501 B` read, `15` lines captured, `telemetry_received: True`, `error: null` |
| Real air-quality readings parsed intact | `CO2 = 1937.33 ppm`; Atmospheric `PM 1.0 = 223.50 ug/m3`, `PM 2.5 = 523.50 ug/m3`, `PM 10 = 610.17 ug/m3`; Standard `PM 1.0 = 336.17`, `PM 2.5 = 786.83`, `PM 10 = 916.17 ug/m3`; particle counts `0.3`–`10` um intact |

### 3.2 Elecrow CrowPanel Advance 4.3" (`COM18`) OpenBridge `v5 sealed` Transport

| Check | Measured Result |
|---|---|
| Non-destructive serial open (`115200`, no reset) | `open_ok: True`, `open_latency_ms: 1.56 ms`, `205 B` sync banner (`OB-SER-SYNC` + `agent.hello` `sealed: v5`), `read_errors: 0` |
| Encrypted handshake (`require_sealed=True`) | `ok: True`, `agent_id: CROWPANEL-43`, `version: 4.0.0`, `channel: sealed` (`X25519 + HKDF-SHA256 + XChaCha20-Poly1305`, `psk_source: vault:windows-bridge-psk`) |
| `sys.ping` latency (`n=10`) | `min = 31.01 ms`, `p50 = 31.28 ms`, `p95 = 44.69 ms`, `max = 44.69 ms` |
| `panel.info` | `model: CrowPanel Advance 4.3` (`800x480`, `touch: true`), `fw: ob-crowpanel-0.2`, `transport: usb`, `features: [tiles, status, confirm, devices, audio, wifi]`, `v5_selftest: 0` |
| `sys.diag` | `hostname: CROWPANEL-43`, `architecture: xtensa-esp32`, `cpu_cores: 2`, RAM `327,680 B` total / `200,000 B` free |
| Security policy refusal | `exec.run` and `run_job` both blocked via `BridgeUnavailable` (`method not allowed: exec.run`) |

### 3.3 Live Inter-Device OpenBridge Routing (`panel.set_devices`) & CLI Checks

OpenBridge correlated the active bench hardware (2 devices behind the Kalea hub plus 3 host-connected devices and the Kalea hub node itself) and pushed the live 6-device map over the encrypted `v5 sealed` serial channel through the Kalea hub to `CROWPANEL-43`:

- **Routing RPC:** `panel.set_devices` succeeded in **`93.6 ms`** (`ok: true`, `devices: 6`, `fallback_attempted: false`, `error: null`).

| # | Device ID | Display Name | Category | Location / Detail |
|---|---|---|---|---|
| 1 | `kalea-vl822-hub` | `Kalea VL822 Hub` | `hub` | `SS_5G cascade` (hub under test) |
| 2 | `airgradient-one` | `AirGradient ONE` | `sensor` | `303A:1001 kalea/tier-1` (via Kalea hub) |
| 3 | `crowpanel-43` | `CrowPanel-43` | `panel` | `1A86:7522 COM18 kalea/tier-1` (via Kalea hub, `v5-sealed`) |
| 4 | `ssk-dk204` | `SSK DK204 NVMe` | `storage` | `0BDA:9210` (host root port 3) |
| 5 | `ugreen-cam-4k` | `UGREEN Camera 4K` | `camera` | `EBA4:6579` (host USB) |
| 6 | `corsair-hs80` | `CORSAIR HS80` | `audio` | `1B1C:0A88` (host USB) |

- **OpenBridge CLI live checks:** `python -m src.cli doctor` returned `rc=0` (`2548.26 ms`, `required_global: READY` with `core`, `devices`, `evidence`, `local_fast`, `os`, `storage` all `READY`; local gateway port `9876` active). `python -m src.cli --json devices discover` (`10200.2 ms`) also enumerated LAN/local peers including `Freebox v7 (r1)` (`_fbx-api._tcp`), `Phh-Treble vanilla` (`_openbridge-relay._tcp`), `Freebox Server` (`SSDP`), `Robot vacuum (Tuya)` (`TUYA_LOCAL`), and `Android emulator (offline)` (`emulator-5554`, `BLOCKED`, `adb state offline`).

## 4. COM Retention, Windows Event Log & WSL2 `usbipd` Passthrough

- **COM Port Retention:** `COM15` (`AirGradient ONE`) and `COM18` (`CrowPanel-43`) remained bound and accessible before and after the 3.0 s retention probe (`retention_ok: True`, `missing_after: []`, `read_errors: 0`).
- **Windows Event Log (15-minute audit window):**
  - `error_count: 0`
  - `warning_count: 0`
  - `reset_or_reenum_count: 0`
  - Total events recorded: `5` informational (`Level 4`) `Microsoft-Windows-Kernel-PnP` events (`400`, `410`, `430`) corresponding solely to planned `usbipd` / `VBoxUSB` (`VID_80EE&PID_CAFE`) driver handoffs for `7&209cb601&0&3` (`COM18`) and `f8:5b:1b:xx:xx:xx` (`COM15`).
- **Linux WSL2 (`6.18.58.1-microsoft-standard-WSL2`) via `usbipd` (`artifacts/bench/kalea_wsl_usbip_12dec.json`):**
  - Both Kalea downstream bus IDs (`5-2` and `5-3`) attached cleanly (`rc=0`) into WSL2 under `vhci_hcd`.
  - `lsusb` inside WSL2 verified both physical endpoints:
    - `Bus 001 Device 003: ID 303a:1001 Espressif USB JTAG/serial debug unit` (`usb 1-1`, full-speed)
    - `Bus 001 Device 004: ID 1a86:7522 USB Serial` (`usb 1-2`, full-speed)
  - Both devices detached cleanly back to Windows with zero USB errors in `dmesg`.

## 5. Explicitly Unmeasured Scope & Related Artifacts

To keep hardware reporting 100% factual, the following items are **not measured yet** and are not claimed:

1. **Native Bare-Metal Linux / Ubuntu (`xHCI`):** Direct `lsusb -t` / BOS readout on the VL822 hub controller and real `uhubctl` per-port power-switching checks have not been run yet (WSL2 `usbipd` only passes through downstream leaf devices).
2. **macOS (`IOUSBHost`):** No physical macOS host is available locally; `system_profiler SPUSBDataType`, serial stability, and `uhubctl` on macOS remain planned.
3. **USB 3.2 Gen 2 (`10 Gbps`) Storage Throughput:** No USB storage device was moved onto the Kalea hub during Day 1 (`storage_readonly.skipped: true`, `reason: no_usb_storage_detected_under_kalea_hub`; the SSK DK204 remained on host root port `1-3`).
4. **Day 2 Distinct UTC Day Verification (`Verified by OpenBridge` Badge):** Per [VERIFIED.md](../partners/VERIFIED.md), at least 2 distinct UTC days of real-hardware runs are required before displaying the green `Verified by OpenBridge` badge. Day 1 (`2026-12-12`) is complete; Day 2 UTC is planned.

**Related Files:** [KALEA.md](../partners/KALEA.md) · [KALEA.fr.md](../partners/KALEA.fr.md) · [TECHNICAL_FEEDBACK.md](../partners/kalea/TECHNICAL_FEEDBACK.md) · [dev/kalea_hub_bench.py](../../dev/kalea_hub_bench.py) · [dev/kalea_hub_linux_probe.py](../../dev/kalea_hub_linux_probe.py) · [tests/unit/test_kalea_hub_bench.py](../../tests/unit/test_kalea_hub_bench.py)
