# ChinaPC / SZBOX W6 — OEM & R&D Technical Feedback

- **Target Audience:** ChinaPC / SZBOX Hardware, BIOS/UEFI, and Factory Image Engineering Teams ([szboxking.com](https://szboxking.com))
- **Evaluation Date:** 2026-12-18 (updated `21:05` with R&D benchmark & test campaign)
- **Test Unit Identity:** Hostname `DESKTOP-MO9NGSS` | CPU `Intel Celeron N3450 @ 1.10GHz` (`4C/4T`) | BIOS `American Megatrends Inc. HL0201` (`2026-09-14`) | SMBIOS System `UNIQCELL Q15.6` / Baseboard `MEDIACOM GTZS` | Storage `ShiJi 128GB SATA SSD` (`119.24 GB`)
- **Related Documentation:**
  - Partner Overview: [CHINAPC.md](../CHINAPC.md)
  - Production Host Guide: [W6_OPENBRIDGE_HOST.md](W6_OPENBRIDGE_HOST.md)
  - Windows 10 Bring-Up Report: [windows10/W6_WINDOWS10_REPORT.md](windows10/W6_WINDOWS10_REPORT.md)
  - R&D Hardware Benchmark JSON: [w6_rd_benchmark_2026-12-18.json](windows10/logs/w6_rd_benchmark_2026-12-18.json) (`chinapc-w6-rd-benchmark-v1`, `measured_at_utc: 2026-12-18T20:03:28Z`)
  - Verified Hardware Evidence Record: [chinapc-w6-18dec.md](../../evidence/chinapc-w6-18dec.md)

![ChinaPC W6 Dual-Mode Architecture](../../assets/partners/chinapc-w6-architecture.svg)

---

## Executive Summary

### Plain-Language Summary (Decision Makers & Product Management)

The ChinaPC / SZBOX W6 mini-PC works reliably as an always-on local smart-home gateway once its operating system and drivers are updated. After upgrading Windows 10 and adding missing drivers, the full OpenBridge automation stack—including an MQTT broker and a Zigbee 3.0 coordinator—runs smoothly using under half of available memory and leaving more than 85 GB of free storage.

However, four out-of-the-box issues prevent the shipped unit from being "plug-and-play" for end users and integrators: the system reports **6 GB of physical RAM (`5993 MB` usable) instead of the expected 8 GB**, the factory Windows image ships with an outdated build (`21H2`) and leftover factory test files (`C:\Test_Tool`), essential USB/chipset drivers are missing (blocking the bundled Sonoff ZBDongle-E Zigbee stick), and the BIOS lacks documented 24/7 power-loss recovery instructions and accurate product naming.

### Engineering Summary (Hardware, BIOS & Image R&D)

On 2026-12-18, the received W6 sample (`DESKTOP-MO9NGSS`, AMI BIOS `HL0201` dated `2026-09-14`) was audited from bare factory state through full Windows 10 Pro `22H2` (`19045.6466`) remediation and live OpenBridge `0.7.0` + Eclipse Mosquitto `2.1.4` + Zigbee2MQTT `2.14.4` validation. All findings below are strictly bounded to verified hardware telemetry captured on that unit:

- **Memory / SMBIOS Anomaly (`P1`):** `Win32_PhysicalMemory` enumerates `4 × 1.5 GB` (`6.0 GB` physical; `TotalPhysicalMemory = 6284484608` bytes = `5993.4 MB` OS-visible at `1600 MT/s`, `form_factor: 8`) alongside placeholder Type 17 descriptors (`Manufacturer: ABCD`/`0000`, `PartNumber: 123456789012345678`). Engineering confirmation is required to distinguish a 6 GB LPDDR4 BOM SKU from a firmware memory-map/SMBIOS defect.
- **Factory Image & Security Hygiene (`P1`):** Shipped image `19044.1415` (`21H2`) retained factory QA artifacts under `C:\Test_Tool` (**`854` files / `596.5 MB`**), carried `hiberfil.sys` and `18` preinstalled language packs on the **`ShiJi 128GB SATA SSD`** (corrected from initial eMMC assumption; `156.19 MB/s` `fsync` write / `740.51 MB/s` OS-cached read), and showed `Secure Boot: False`, `TPM: present=false`, and `4/4` System Event Log errors in 24h = `Microsoft-Windows-TPM-WMI 1801`.
- **Driver Gaps (`P1`):** Out-of-the-box Device Manager showed Intel SM Bus (`5AD4`) in `Error 28`, a 2018 Intel HD Graphics 500 driver, and `CM_PROB_FAILED_INSTALL` for the bundled Sonoff ZBDongle-E (`10C4:EA60`, Silicon Labs CP2102N). All were resolved with `0` remaining PnP errors via `w6_driver_pack/`.
- **Appliance Readiness (`P1`/`P2`/`P3`):** Double SMBIOS/Baseboard mismatch (`smbios_manufacturer: UNIQCELL`, `smbios_model: Q15.6` vs `baseboard_manufacturer: MEDIACOM`, `baseboard_product: GTZS`) rather than `SZBOX W6`; BIOS hotkey and *Restore on AC Power Loss* (`Power On`) require documentation; Realtek PCIe GbE (`10.79.50.1003`) negotiated at `100 Mbps` with `Energy-Efficient Ethernet=Enabled` and `WOL & Shutdown Link Speed=10 Mbps First`; Intel AC 3165 (`19.51.50.2`) is EOL; Everest `ES8336` audio depends on Intel `Serial IO` I2C drivers; `ZBDongle-E` attaches on `USB\ROOT_HUB30` `Port_#0002.Hub_#0001` (recommend USB 2.0 extension); and `ACPI\ThermalZone\TZ01_0 = 47.1 °C` is exposed at idle (needs sustained-load validation for 30-day soak).

---

## Prioritized Engineering Findings (2026-12-18 Measurements)

| Priority | Domain | Observed Behavior (Verified 2026-12-18) | Operational Impact | Recommended OEM / R&D Action |
| :--- | :--- | :--- | :--- | :--- |
| **P1** | **Physical RAM & SMBIOS Type 17** | `Win32_PhysicalMemory` reports `4 × 1.5 GB` (`6.0 GB` physical, `TotalPhysicalMemory=6284484608` bytes = `5993.4 MB` usable, `1600 MT/s`, `form_factor: 8`); `Manufacturer: ABCD`/`0000`, `PartNumber: 123456789012345678`. | 2 GB shortfall vs. expected 8 GB SKU; invalid SMBIOS fields break automated inventory and asset validation. | Confirm whether BOM is a 6 GB LPDDR4 SKU or a BIOS/MRC mapping bug; populate valid JEDEC SMBIOS Type 17 fields in `HL0201` successor. |
| **P1** | **Factory Windows 10 Image, Secure Boot & TPM** | Shipped Windows 10 `21H2 (19044.1415)`; leftover `C:\Test_Tool` QA folder (**`854` files / `596.5 MB`**); `hiberfil.sys` + `18` language packs on `ShiJi 128GB SATA SSD`; `Secure Boot: False`, `TPM: present=false`, `4/4` 24h System errors = `Microsoft-Windows-TPM-WMI 1801`. | End-of-service OS at unboxing; wasted SSD capacity; factory scripts exposed to end users; Secure Boot disabled / TPM absent blocks modern trust chain. | Re-master golden image on supported Windows 10 `22H2` (or Windows 11 IoT/Pro if licensed), purge `C:\Test_Tool` pre-Sysprep, trim language packs, disable hibernation for always-on SKUs, enable Secure Boot with updated CA/DBX keys, and confirm TPM/fTPM capability. |
| **P1** | **Out-of-the-Box Driver Coverage** | SM Bus `5AD4` at `Error 28`; Intel HD Graphics 500 on 2018 driver (remediated to `31.0.101.2145`); Silicon Labs CP210x missing (`CM_PROB_FAILED_INSTALL`) for bundled ZBDongle-E (`10C4:EA60`). | Bundled Zigbee coordinator fails immediately on plug-in; unresolved PCI chipset device degrades platform telemetry and power states. | Slipstream Intel Chipset/SM Bus, Intel HD 500 `31.0.101.2145`, and Silicon Labs CP210x `11.5.0.417` (`oem40.inf`) into factory WIM and publish an official signed driver pack. |
| **P1** | **BIOS 24/7 Appliance Readiness (`HL0201`)** | BIOS hotkey and *Restore on AC Power Loss* (`Power On`) undocumented; double SMBIOS/Baseboard mismatch: System `UNIQCELL Q15.6` vs Baseboard `MEDIACOM GTZS`. | Unattended home gateways cannot reliably auto-recover after mains outages without manual trial-and-error; fleet tooling misidentifies both model and board. | Document BIOS entry key and AC Power Loss menu path; default or clearly expose `Power On` for gateway SKUs; align SMBIOS Type 1 (`UNIQCELL Q15.6`) and Type 2 (`MEDIACOM GTZS`) strings to `SZBOX W6`. |
| **P2** | **Audio, Network & USB RF Coexistence** | Everest `ES8336` requires Intel `Serial IO` I2C drivers; Intel AC 3165 (`19.51.50.2`, `2023-11-07`) is EOL; Realtek PCIe GbE (`10.79.50.1003`, `2025-10-03`) negotiated at `100 Mbps` with `EEE=Enabled` and `WOL & Shutdown Link Speed=10 Mbps First`; `ZBDongle-E` sits on `USB\ROOT_HUB30` `Port_#0002.Hub_#0001`. | Clean OS reinstalls lose audio without `Serial IO` INFs; `100 Mbps` link + EEE may cap throughput or add wake jitter; direct USB 3.0 port insertion risks 2.4 GHz Zigbee EMI. | Publish `Serial IO` + `ES8336` INF set; verify GbE PHY auto-negotiation and EEE defaults; evaluate post-AC 3165 Wi-Fi module on next rev; document USB 2.0 extension + `rtscts: false` guidance. |
| **P3** | **Thermal Telemetry & Kit Accessories** | `ACPI\ThermalZone\TZ01_0 = 47.1 °C` is exposed at idle, but multi-zone / load thermal telemetry still needs soak confirmation; kit lacks BIOS quick-card and USB extension lead. | Partial sensor visibility slows 14-day/30-day thermal soak profiling; missing accessories increase first-time setup friction. | Confirm full ACPI thermal zone coverage under sustained load in BIOS `HL0201+`; include a 1-page BIOS/power-recovery card and short shielded USB 2.0 extension cable in Zigbee bundle kits. |

---

## Detailed Engineering Analysis

### 1. P1 — Physical Memory Discrepancy (`5993 MB` vs. `8 GB`) & SMBIOS Type 17 Integrity

Querying WMI (`Win32_PhysicalMemory` and `Win32_ComputerSystem`) on `DESKTOP-MO9NGSS` returned the following exact baseline:

- **Channel / Slot Enumeration:** `4` devices × `1.5 GB` (`6.0 GB` total physical, `form_factor: 8`)
- **OS-Visible Total Physical Memory:** `6284484608` bytes (`5993.4 MB`)
- **Configured Clock Speed:** `1600 MT/s`
- **SMBIOS Type 17 Metadata:** `Manufacturer` populated with placeholder values (`ABCD` / `0000`); `PartNumber` populated with dummy string `123456789012345678`.

**Questions for ChinaPC / SZBOX R&D:**
1. Was this engineering unit physically built with a **6 GB LPDDR4** memory configuration (four 1.5 GB / 12 Gb dies), or is an **8 GB** configuration populated with 2 GB either reserved by firmware/iGPU or misreported by an incorrect MRC/SMBIOS Type 17 table?
2. Can the next BIOS revision after `HL0201` populate valid JEDEC manufacturer IDs and actual LPDDR4 part numbers in SMBIOS Type 17 so OEM qualification scripts do not flag the hardware as malformed?

---

### 2. P1 — Factory Windows 10 Image Hygiene, Storage Overhead & `TPM-WMI 1801`

The unit arrived preloaded with **Windows 10 Pro `21H2` (Build `19044.1415`)**, which is well past its servicing lifecycle and required an in-place upgrade to **`22H2` (`19045.6466`)** before production hardening.

During initial filesystem and event-log auditing, three factory image defects were observed:

1. **Unremoved Factory QA Directory (`C:\Test_Tool`):**
   - Leftover burn-in and audit-mode payloads remained on the OS volume totaling **`854` files / `596.5 MB`**: `F152`, `TEST01`, `Todesktop`, `TOOL`, `COPY_FOR_AUDIT_MODE.cmd`, `TestAudio.mp3`, and `TEST_video.mp4`.
   - Recommendation: Add a mandatory pre-Sysprep cleanup verification step to the factory imaging pipeline so zero QA harnesses ship to customers.
2. **Avoidable `ShiJi 128GB SATA SSD` Consumption (Corrected Storage Media):**
   - Hardware audit (`w6_rd_benchmark_2026-12-18.json`) confirmed the internal drive is a **`ShiJi 128GB SATA SSD`** (`Healthy`, `119.24 GB` raw / `118.35 GB` NTFS `C:`, benchmarked at **`156.19 MB/s`** 16 MB `fsync` sequential write and **`740.51 MB/s`** OS-cached sequential read), **not eMMC**.
   - Hibernation (`hiberfil.sys`, now disabled: `hiberfil_present: false`) was active by default alongside **`18` preinstalled Windows language packs**, consuming multi-gigabyte headroom intended for long-term logs and service data.
   - Recommendation: Ship localized single-language (or regional minimal) images and keep hibernation disabled on appliance-targeted SKUs.
3. **Secure Boot Disabled, Absent TPM & `TPM-WMI 1801`:**
   - Platform audit measured **`Secure Boot: False`** and **`TPM: present=false`** (`Defender=True / RealTime=True`, Firewall `1/1/1`), with **`4/4` System Event Log errors in 24h** being `Microsoft-Windows-TPM-WMI 1801`.
   - Recommendation: Enable Secure Boot with refreshed `KEK` / `DB` / `DBX` certificates in the BIOS release image and confirm whether Intel PTT / fTPM can be exposed in `HL0201+`.

---

### 3. P1 — Out-of-the-Box Driver Gaps (Chipset, GPU & Bundled Zigbee Dongle)

Immediately after initial Windows setup, three critical devices lacked functional or current drivers:

- **Intel SM Bus Controller (`PCI\VEN_8086&DEV_5AD4`):** Reported `Error 28` (no driver installed). Resolved by supplying the Intel chipset INF package.
- **Intel HD Graphics 500:** Shipped with a legacy **2018** display driver. Updated to version **`31.0.101.2145`**, restoring current WDDM stability and display compatibility.
- **Sonoff ZBDongle-E (`USB\VID_10C4&PID_EA60`, Silicon Labs CP2102N):** Failed automatic enumeration with `CM_PROB_FAILED_INSTALL` because no Silicon Labs CP210x VCP driver was staged in the Windows driver store. Remediated by installing **Silicon Labs CP210x `11.5.0.417`** (`oem40.inf`), which brought the coordinator online cleanly on `COM3`.

To preserve reproducibility across factory resets, we archived **`w6_driver_pack/`** containing **9 SHA-256 verified packages** plus **13 exported INF bundles** (`exported_infs/`). Integrating these signed drivers directly into the factory Windows image would eliminate every Device Manager error at first boot.

---

### 4. P1 — 24/7 Appliance BIOS Readiness (`HL0201`) & SMBIOS Identification

For home-automation gateways and edge-server deployments, unattended recovery after mains power loss is a mandatory hardware requirement:

- **BIOS Access & Power-Loss Policy:** Please publish the exact firmware setup hotkey for `HL0201` and document the exact menu hierarchy for **Restore on AC Power Loss** (setting `Power On` / `Always On`) so integrators can script or standardize deployment SOPs without trial-and-error. **Update 2026-12-31:** on this unit the setting is **Boot > State After G3** (`S0 State` = start when power returns, `S5 State` = stay off). With `S0 State`, the W6 started without its button after three real power cuts, once only at the second plug-in ([evidence, photo](../../evidence/chinapc-phase3-31dec.md)). The name and the setup hotkey still deserve a line in the documentation.
- **Double SMBIOS / Baseboard Identity Mismatch:** BIOS `HL0201` (`2026-09-14`) currently exposes System Information (Type 1) as **`UNIQCELL Q15.6`** (`smbios_manufacturer: UNIQCELL`, `smbios_model: Q15.6`) while Baseboard Information (Type 2) reports **`MEDIACOM GTZS`** (`baseboard_manufacturer: MEDIACOM`, `baseboard_product: GTZS`). Aligning both Type 1 and Type 2 to **`SZBOX W6`** (and the exact board revision) will prevent misidentification across Windows System Information, Linux `dmidecode`, and partner telemetry dashboards.

---

### 5. P2 — Audio Dependency, Networking & USB RF Coexistence

- **Everest Semiconductor `ES8336` Audio Stack:** The onboard `ES8336` codec relies strictly on the **Intel `Serial IO` I2C host controller** drivers. On clean Windows reinstalls without `Serial IO` pre-staged, audio silently disappears. We preserved the working driver set in `exported_infs/` and recommend keeping `Serial IO` + `ES8336` bundled together in any official OEM download pack.
- **Intel Dual Band Wireless-AC 3165 (`19.51.50.2`, `2023-11-07`, `Disconnected`):** This Wi-Fi module has reached Intel End-of-Life (EOL). While functional with driver `19.51.50.2`, future W6 hardware revisions should evaluate a currently supported Wi-Fi/BT module for multi-year OS driver longevity.
- **Realtek PCIe GbE (`10.79.50.1003`, `2025-10-03`) Negotiated at `100 Mbps`:** During the 2026-12-18 evaluation, `Ethernet 2` negotiated **`100 Mbps`** (`Auto Negotiation`) with **`Energy-Efficient Ethernet=Enabled`** and **`WOL & Shutdown Link Speed=10 Mbps First`**. While `100 Mbps` may stem from a specific test-bench cable or switch port, R&D should verify GbE PHY auto-negotiation, RJ45 magnetics, and EEE defaults on the `W6` reference board.
- **USB 3.0 xHCI & 2.4 GHz RF Coexistence (ZBDongle-E):** On `DESKTOP-MO9NGSS`, the `ZBDongle-E` (`COM3`, `11.5.0.417`, `oem40.inf`, `ProblemCode=0`) currently attaches on **`Port_#0002.Hub_#0001` (`USB\ROOT_HUB30`)**. Plugging a 2.4 GHz Zigbee dongle directly into a USB 3.0 root-hub port adjacent to active xHCI lines and the internal Wi-Fi antenna risks EMI and LQI degradation. We recommend placing the **Sonoff ZBDongle-E** on a **USB 2.0 extension cable**, operating on Zigbee **channel `25`**, and configuring serial transport with **`rtscts: false`** (`115200` baud, `adapter: ember`).

---

### 6. P3 — Thermal Telemetry & Smart-Home Kit Bundle Polish

- **ACPI / OS Thermal Exposure (`TZ01_0 = 47.1 °C`):** The `2026-12-18` benchmark confirmed one exposed thermal sensor reading **`ACPI\ThermalZone\TZ01_0 = 47.1 °C`** at idle (`Intel Celeron N3450 @ 1.10GHz`, idle `0% / 1.21% / 0.14%`). Confirming responsive ACPI thermal zone updates under sustained load in BIOS `HL0201+` will support unattended 14-day and 30-day thermal soak profiling without proprietary utilities.
- **Bundle Usability:** For units sold or sampled as home-automation hosts, including a compact **BIOS & Power-Recovery quick-reference card** and a **short shielded USB 2.0 extension cable** (0.5 m to 1.0 m) significantly reduces field support tickets.

---

## Verified Hardware Strengths

Despite the factory image and SMBIOS issues documented above, the underlying W6 hardware performed reliably once properly configured:

- **Rock-Solid Windows 10 `22H2` Stability:** After upgrading to `19045.6466` and applying `w6_driver_pack/` (`9` SHA-256 verified packages + `13` INF exports), Device Manager reached **`0` PnP errors** across the entire system.
- **Real SATA SSD Storage Performance (`ShiJi 128GB SATA SSD`):** Benchmarked at **`156.19 MB/s`** 16 MB sequential `fsync` write and **`740.51 MB/s`** OS-cached read (`Healthy`, `119.24 GB` raw / `118.35 GB` NTFS `C:` with **`32.89 GB` used / `85.46 GB` free**), outperforming typical low-cost eMMC storage.
- **Verified Zigbee 3.0 Coordinator & Real End-Device Pairing:** The bundled Sonoff ZBDongle-E (`10C4:EA60`) enumerated reliably on `COM3` running **`EmberZNet 7.4.4.0` / `EZSP v13`** (`Gecko Bootloader v2.04.02`) under Zigbee2MQTT `2.14.4`, and paired a real **SONOFF `SNZB-03P`** motion sensor without any Android app (`2026-12-18 20:52`, persistent across Z2M restart).
- **Lean Production Footprint & Measured Latencies (`w6_rd_benchmark_2026-12-18.json`, `n=20` each, `20/20 OK`):** With **OpenBridge `0.7.0`** (`4b634e2`, `[all]` extras), **Eclipse Mosquitto `2.1.4`**, and **Zigbee2MQTT `2.14.4`** running concurrently via persistent boot tasks (`BridgeClientLAN_Boot`, `OpenBridgeServer_Boot`, `OpenBridge_Zigbee2MQTT_Boot` `Running` + `mosquitto` `Running/Automatic`):
  - **RAM & CPU/Thermal:** **`2662.3 / 5993.4 MB`** used (`44.4%`, **`3331 MB` free**; `pagefile: 960 MB` alloc / `363 MB` used), idle CPU `0% / 1.21% / 0.14%`, `ACPI\ThermalZone\TZ01_0 = 47.1 °C`.
  - **`openbridge-server` (`python.exe`):** `5.99 MB` WS / `27.79 MB` private | HTTP `127.0.0.1:18765` (`200`, `46697 B`): `min=75.79 ms`, **`p50=76.72 ms`**, `p95=118.59 ms`, `max=152.28 ms`.
  - **`zigbee2mqtt` (`node.exe`):** `14.3 MB` RSS (`0.2385%`, `uptime=605s`, MQTT `connected=true`, `queued=0`) | HTTP `127.0.0.1:8080` (`200`, `886 B`): `min=31.34 ms`, **`p50=32.05 ms`**, `p95=35.2 ms`, `max=38.01 ms`.
  - **`mosquitto.exe` & MQTT pub/sub:** `9.37 MB` WS / `2.97 MB` private | TCP `127.0.0.1:1883`: `min=1.39 ms`, **`p50=1.43 ms`**, `p95=1.55 ms`, `max=16.37 ms`; OpenBridge `mqtt.Client` pub/sub RTT (incl. `poll(timeout=0.05)`): `min=50.08 ms`, **`p50=62.5 ms`**, `p95=62.71 ms`, `max=64.59 ms`.
  - **Live CLI & Automated Test Campaign (`2026-12-18 21:05`):** Live CLI passed on W6 (`doctor` `RC=0` `required_global: READY`, `test smoke` `RC=0`, `ha status` `RC=0` `connected: False`, `mqtt discover` `RC=0` `count: 0`, `mqtt read z2m_sensor` `RC=0` `read_only: True`, `mqtt do z2m_sensor --consent ALLOW` `RC=2` `MQTT_REFUSED`). Directly on W6, **`263/263` automated tests passed** (`0` fail, `0` error; loopback/emulated HA & MQTT: 10 core suites `150/150` in `61.988s`, Sawatell E2E `10/10` in `16.033s`, AirGradient HA `91/91` in `40.713s`, `test_flagship_chain` + `test_chaos_network` + `test_no_local_leaks` `12/12` in `45.857s`; dev workstation parity: `291/291` PASS).

---

## Still Planned / Not Claimed

To maintain strict engineering traceability, the following items are **not yet executed (`not run`)** and are explicitly excluded from current claims:

- **Mode B — Home Assistant OS Bare-Metal Validation (`issue #243`):** Bare-metal HA OS x86-64 installation (note Windows 10 host has `HYPER_V=Disabled`, `WSL_FEATURE=Disabled`, `docker=MISSING`), physical Zigbee door sensor + smart plug testing, and mains power-loss recovery tests have not yet been run. **Update 2026-12-31:** the power cuts were run with Home Assistant OS started from a USB drive, with the door sensor and plug ([evidence](../../evidence/chinapc-phase3-31dec.md)); an installation on the internal disk is still not run.
- **Retained-State Re-Capture & Additional Zigbee End Devices:** While the real `SNZB-03P` motion sensor was paired and verified at `20:52`, capture of a new retained MQTT payload on `zigbee2mqtt/snzb03p_motion` and physical testing with a Zigbee door/contact sensor and smart plug remain pending.
- **Multi-Week Endurance Soak Reports:** Unattended thermal, memory-leak, and Zigbee mesh stability milestones (`DAY_14_REPORT.md` and `DAY_30_REPORT.md`) have not yet been generated.

### Follow-Up Remediation Verified on W6 (`2026-12-18 21:40`)

- **Factory QA residue removed:** `C:\Test_Tool` (`854` files) deleted cleanly from the test unit, freeing **`598.28 MB`** (`86.043 GB` free on `C:`).
- **Ethernet `100 Mbps -> 1 Gbps Full Duplex` root cause proven:** disabling Realtek PHY power-saving flags (`*EEE`, `EnableGreenEthernet`, `PowerSavingMode`) with `Auto Negotiation` kept enabled immediately restored **`1 Gbps Full Duplex`** (`UNLOCKED_1GBPS`, `0` packet/discard errors) — no cable or switch swap needed. OEMs shipping 24/7 appliance images should disable these defaults.

### Follow-Up Local AI, Ethernet & Live Zigbee Automation Verification (`2026-12-20 19:21`)

- **Ethernet `WolShutdownLinkSpeed` drop (`10 Mbps` -> `100 Mbps Full Duplex`):** after a host restart on `2026-12-20`, `Ethernet 2` (`Realtek PCIe GbE 10.79.50.1003`) came back at **`10 Mbps`** with `WolShutdownLinkSpeed = 10 Mbps First` (despite `*EEE`, `EnableGreenEthernet`, and `PowerSavingMode` remaining disabled). Setting `WolShutdownLinkSpeed = Not Speed Down` and restarting the adapter immediately restored **`100 Mbps Full Duplex`** (`11.04 MB/s` sustained LAN transfer, `11.2 MB/s` peak TX). Restoring `1 Gbps Full Duplex` remains pending a physical cable/switch-port check.
- **CPU instruction set finding (`SSE3=1, AVX=0, AVX2=0`):** the Intel Celeron `N3450` (Apollo Lake / Goldmont) lacks `AVX` and `AVX2`. Standard pre-built Windows **Ollama** (`OllamaSetup.exe`, `ggml-cpu-haswell.dll`) cannot run natively on `N3450` (`Illegal Instruction` risk), and the default `qwen2.5:7b-instruct` (`4.36 GB`) exceeds available RAM (`~3.0 GB` free idle on `5993.4 MB` total).
- **Working 100% local SSE4.2 inference (`llama.cpp b13548` + `ggml-cpu-sse42.dll`):**
  - Baseline comparison (subsequently deleted from W6 after test): `qwen2.5-0.5b-instruct-q4_k_m.gguf` (`491,400,032 B`, `-c 1024 -t 4 -ngl 0`) loaded in **`5.65 s`**, **`+475.0 MB` RAM** (`2977.9 -> 2502.9 MB` free), `8.71 s` cold (`16` tok, `2.94 tok/s`), `11.36–15.83 s` warm (`21` tok, `2.91–3.24 tok/s`), generic JSON output.
  - Fine-tuned OpenBridge model deployed (`C:\ProgramData\OpenBridge\models\openbridge-intent-q4_k_m.gguf`, requantized `Q8_0 -> Q4_K_M` via `llama-quantize --allow-requantize`, `2,019,381,856 B`, SHA-256 `eb8a1a5f...`, `-c 1024 -t 4 -ngl 0 -np 1`): loaded in **`6.6 s`** with zero `Illegal Instruction` crash, **`+2138.6 MB` RAM** (`3091.8 -> 953.2 MB` free, returning to `3376.0 MB` after stop), and **3/3 exact `skill_id` matches**:
    - `fr_tuya_on`: **`106.07 s`** (`prompt=1.23 t/s`, `eval=0.84 t/s`) → `skill_id: "tuya.turn_on"`
    - `fr_motion_quiet`: **`56.61 s`** (LCP cache `f_keep=0.632`, `eval=1.12 t/s`) → `skill_id: "motion_schedule"`, `22:00:00–07:00:00`
    - `en_tuya_off`: **`35.77 s`** (LCP cache `f_keep=0.532`, `eval=1.13 t/s`) → `skill_id: "tuya.turn_off"`
  - Deployed as persistent boot task **`OpenBridge_LlamaServer_Boot`** on **`127.0.0.1:8081`** (deliberately off `:8080`, which Zigbee2MQTT frontend uses), `SYSTEM`, `AtStartup`, `PT0S`, `Restart: 5` — live check `HEALTHY=True`, **`FREE_MB=1300.7 / 5993.4 MB`** with all 5 `OpenBridge*` tasks and `mosquitto` running concurrently. Rule/fast-path routing stays primary (`<50 ms`); the local `3.2B` SSE4.2 model serves as autonomous offline fallback.
- **Live physical `SNZB-03P` → `Lumière Couloir` 10 s cycle verified:** after recovering a temporary `COM3` USB disconnect (`15:38:10`) and re-pairing `snzb03p_motion` (`battery: 100%`, `voltage: 3000 mV`, `LQI 192–200`, `permit_join` closed), tuned `motion_timeout: 10` (down from factory `60 s` latch) and hardened `motion_light.py` (`_turning_on` burst dedup + unconditional `_is_on = False` on verified `turn_off`). Confirmed live hardware cycle (`19:17:04 -> 19:17:16`): single `turn_on` across 3 rapid motion packets (`gen=44..46`) → `19:17:05 verified=True` → `10 s` → `19:17:16 turn_off verified=True`.

### Freebox Static DHCP & Physical Ethernet Isolation (`2026-12-20 19:35`)

- **Freebox OS static DHCP leases saved & verified (`192.168.1.1–192.168.1.50`):** zero conflicts, `Appliquer` disabled after save.
  - Preserved: `192.168.1.28` (`DESKTOP-MO9NGSS` / `ChinaPC-W6`), `192.168.1.7` (existing LAN host).
  - Added & verified: `192.168.1.50` (`ESP_008103`), `192.168.1.20` (`ESP_1FB00F`), `192.168.1.26` (`Tuya Smart Inc.` vacuum, moved from `.25`).
- **Ethernet `100 Mbps -> 1 Gbps` root cause isolated to physical layer (cable / RJ45 / switch port):**
  - **W6 host (`Ethernet 2`, `Realtek PCIe GbE 10.79.50.1003`):** disabled `GigaLite` (`1 -> 0`) so `*EEE`, `AdvancedEEE`, `EnableGreenEthernet`, `PowerSavingMode`, `AutoDisableGigabit`, and `GigaLite` are all `0` (`WolShutdownLinkSpeed = 2` / `Not Speed Down`; only `PowerDownPll: 1` left untouched). Forcing `*SpeedDuplex = 1.0 Gbps Full Duplex` still negotiated **`100 Mbps Full Duplex`** (`PingGW=True`) and auto-rolled back to `Auto Negotiation` (`*SpeedDuplex: 0`). Adapter reports `OutboundPacketErrors: 8` (`ReceivedDiscardedPackets: 0`, `ReceivedPacketErrors: 0`).
  - **Freebox OS (`Switch -> Ethernet 3`, auto/auto, linked to `DESKTOP-MO9NGSS`):** negotiated **`100BaseTX-FD`** and is the **only active port showing Rx errors** (`2` Rx CRC packets, `168` error bytes vs. `0` errors on `Ethernet 1` `1000BaseT-FD`, `Ethernet 2` `100BaseTX-FD`, `Freeplug` `1000BaseT-FD`, and `Sfp lan` `10000-FD`).
  - **Transient `Inactif` observation:** brief `Inactif` state seen during switch inspection matched the remote `Restart-NetAdapter` window (`19:27:24–19:28:18`).
  - **Next physical check:** move the W6 patch cable from Freebox `Ethernet 3` to free port `Ethernet 4`, or swap in a known-good Cat5e/Cat6 cable.
