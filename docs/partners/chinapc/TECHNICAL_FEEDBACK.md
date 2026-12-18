# ChinaPC / SZBOX W6 — OEM & R&D Technical Feedback

- **Target Audience:** ChinaPC / SZBOX Hardware, BIOS/UEFI, and Factory Image Engineering Teams ([szboxking.com](https://szboxking.com))
- **Evaluation Date:** 2026-12-18
- **Test Unit Identity:** Hostname `DESKTOP-MO9NGSS` | BIOS `American Megatrends Inc. HL0201` (`2026-09-14`) | SMBIOS System String `UNIQCELL Q15.6`
- **Related Documentation:**
  - Partner Overview: [CHINAPC.md](../CHINAPC.md)
  - Production Host Guide: [W6_OPENBRIDGE_HOST.md](W6_OPENBRIDGE_HOST.md)
  - Windows 10 Bring-Up Report: [windows10/W6_WINDOWS10_REPORT.md](windows10/W6_WINDOWS10_REPORT.md)
  - Verified Hardware Evidence Record: [chinapc-w6-18dec.md](../../evidence/chinapc-w6-18dec.md)

![ChinaPC W6 Dual-Mode Architecture](../../assets/partners/chinapc-w6-architecture.svg)

---

## Executive Summary

### Plain-Language Summary (Decision Makers & Product Management)

The ChinaPC / SZBOX W6 mini-PC works reliably as an always-on local smart-home gateway once its operating system and drivers are updated. After upgrading Windows 10 and adding missing drivers, the full OpenBridge automation stack—including an MQTT broker and a Zigbee 3.0 coordinator—runs smoothly using under half of available memory and leaving more than 85 GB of free storage.

However, four out-of-the-box issues prevent the shipped unit from being "plug-and-play" for end users and integrators: the system reports **6 GB of physical RAM (`5993 MB` usable) instead of the expected 8 GB**, the factory Windows image ships with an outdated build (`21H2`) and leftover factory test files (`C:\Test_Tool`), essential USB/chipset drivers are missing (blocking the bundled Sonoff ZBDongle-E Zigbee stick), and the BIOS lacks documented 24/7 power-loss recovery instructions and accurate product naming.

### Engineering Summary (Hardware, BIOS & Image R&D)

On 2026-12-18, the received W6 sample (`DESKTOP-MO9NGSS`, AMI BIOS `HL0201` dated `2026-09-14`) was audited from bare factory state through full Windows 10 Pro `22H2` (`19045.6466`) remediation and live OpenBridge `0.7.0` + Eclipse Mosquitto `2.1.4` + Zigbee2MQTT `2.14.4` validation. All findings below are strictly bounded to verified hardware telemetry captured on that unit:

- **Memory / SMBIOS Anomaly (`P1`):** `Win32_PhysicalMemory` enumerates `4 × 1.5 GB` (`6.0 GB` physical; `TotalPhysicalMemory = 6284484608` bytes = `5993 MB` OS-visible at `1600 MT/s`) alongside placeholder Type 17 descriptors (`Manufacturer: ABCD`/`0000`, `PartNumber: 123456789012345678`). Engineering confirmation is required to distinguish a 6 GB LPDDR4 BOM SKU from a firmware memory-map/SMBIOS defect.
- **Factory Image & Security Hygiene (`P1`):** Shipped image `19044.1415` (`21H2`) retained factory QA artifacts under `C:\Test_Tool`, carried `hiberfil.sys` and `18` preinstalled language packs on the 128 GB eMMC, and logged `TPM-WMI 1801` (Secure Boot CA/key update required).
- **Driver Gaps (`P1`):** Out-of-the-box Device Manager showed Intel SM Bus (`5AD4`) in `Error 28`, a 2018 Intel HD Graphics 500 driver, and `CM_PROB_FAILED_INSTALL` for the bundled Sonoff ZBDongle-E (`10C4:EA60`, Silicon Labs CP2102N). All were resolved with zero remaining PnP errors via `w6_driver_pack/`.
- **Appliance Readiness (`P1`/`P2`/`P3`):** SMBIOS product string reports `UNIQCELL Q15.6` rather than `SZBOX W6`; BIOS hotkey and *Restore on AC Power Loss* (`Power On`) require documentation; Realtek PCIe GbE negotiated at `100 Mbps`; Intel AC 3165 (`19.51.50.2`) is EOL; Everest `ES8336` audio depends on Intel `Serial IO` I2C drivers; and OS-level ACPI thermal zone exposure is needed for 30-day unattended soak monitoring.

---

## Prioritized Engineering Findings (2026-12-18 Measurements)

| Priority | Domain | Observed Behavior (Verified 2026-12-18) | Operational Impact | Recommended OEM / R&D Action |
| :--- | :--- | :--- | :--- | :--- |
| **P1** | **Physical RAM & SMBIOS Type 17** | `Win32_PhysicalMemory` reports `4 × 1.5 GB` (`6.0 GB` physical, `TotalPhysicalMemory=6284484608` bytes = `5993 MB` usable, `1600 MT/s`); `Manufacturer: ABCD`/`0000`, `PartNumber: 123456789012345678`. | 2 GB shortfall vs. expected 8 GB SKU; invalid SMBIOS fields break automated inventory and asset validation. | Confirm whether BOM is a 6 GB LPDDR4 SKU or a BIOS/MRC mapping bug; populate valid JEDEC SMBIOS Type 17 fields in `HL0201` successor. |
| **P1** | **Factory Windows 10 Image & Secure Boot** | Shipped Windows 10 `21H2 (19044.1415)`; leftover `C:\Test_Tool` QA folder; `hiberfil.sys` + `18` language packs on 128 GB eMMC; `TPM-WMI 1801` logged. | End-of-service OS at unboxing; wasted eMMC capacity; factory scripts exposed to end users; Secure Boot trust chain out of date. | Re-master golden image on supported Windows 10 `22H2` (or Windows 11 IoT/Pro if licensed), purge `C:\Test_Tool` pre-Sysprep, trim language packs, disable hibernation for always-on SKUs, and update Secure Boot CA/DBX keys. |
| **P1** | **Out-of-the-Box Driver Coverage** | SM Bus `5AD4` at `Error 28`; Intel HD Graphics 500 on 2018 driver (remediated to `31.0.101.2145`); Silicon Labs CP210x missing (`CM_PROB_FAILED_INSTALL`) for bundled ZBDongle-E (`10C4:EA60`). | Bundled Zigbee coordinator fails immediately on plug-in; unresolved PCI chipset device degrades platform telemetry and power states. | Slipstream Intel Chipset/SM Bus, Intel HD 500 `31.0.101.2145`, and Silicon Labs CP210x `11.5.0.417` (`oem40.inf`) into factory WIM and publish an official signed driver pack. |
| **P1** | **BIOS 24/7 Appliance Readiness (`HL0201`)** | BIOS hotkey and *Restore on AC Power Loss* (`Power On`) undocumented; SMBIOS Type 1/2 reports `UNIQCELL Q15.6`. | Unattended home gateways cannot reliably auto-recover after mains outages without manual trial-and-error; fleet tooling misidentifies model. | Document BIOS entry key and AC Power Loss menu path; default or clearly expose `Power On` for gateway SKUs; update SMBIOS product strings from `UNIQCELL Q15.6` to `SZBOX W6`. |
| **P2** | **Audio, Network & USB RF Coexistence** | Everest `ES8336` requires Intel `Serial IO` I2C drivers; Intel AC 3165 (`19.51.50.2`) is EOL; Realtek PCIe GbE negotiated at `100 Mbps`; ZBDongle-E exposed to USB 3.0 xHCI / 2.4 GHz EMI. | Clean OS reinstalls lose audio without `Serial IO` INFs; `100 Mbps` link caps LAN throughput; direct dongle insertion risks Zigbee packet loss. | Publish `Serial IO` + `ES8336` INF set; investigate GbE PHY auto-negotiation / cabling; evaluate post-AC 3165 Wi-Fi module on next rev; document USB 2.0 extension + `rtscts: false` guidance. |
| **P3** | **Thermal Telemetry & Kit Accessories** | Standard OS/ACPI thermal telemetry requires validation for automated logging; kit lacks BIOS quick-card and USB extension lead. | Slows automated 14-day and 30-day thermal soak verification; increases first-time setup friction for smart-home buyers. | Expose clean ACPI thermal zone readouts to Windows/Linux OS layers; include a 1-page BIOS/power-recovery card and short shielded USB 2.0 extension cable in Zigbee bundle kits. |

---

## Detailed Engineering Analysis

### 1. P1 — Physical Memory Discrepancy (`5993 MB` vs. `8 GB`) & SMBIOS Type 17 Integrity

Querying WMI (`Win32_PhysicalMemory` and `Win32_ComputerSystem`) on `DESKTOP-MO9NGSS` returned the following exact baseline:

- **Channel / Slot Enumeration:** `4` devices × `1.5 GB` (`6.0 GB` total physical)
- **OS-Visible Total Physical Memory:** `6284484608` bytes (`5993 MB`)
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
   - Leftover burn-in and audit-mode payloads remained on the OS volume: `F152`, `TEST01`, `Todesktop`, `TOOL`, `COPY_FOR_AUDIT_MODE.cmd`, `TestAudio.mp3`, and `TEST_video.mp4`.
   - Recommendation: Add a mandatory pre-Sysprep cleanup verification step to the factory imaging pipeline so zero QA harnesses ship to customers.
2. **Avoidable 128 GB eMMC Consumption:**
   - Hibernation (`hiberfil.sys`) was active by default alongside **`18` preinstalled Windows language packs**, consuming multi-gigabyte storage headroom on a 128 GB eMMC intended for long-term logs and container/service data.
   - Recommendation: Ship localized single-language (or regional minimal) images and consider disabling hibernation on appliance-targeted SKUs.
3. **Secure Boot Trust Chain Warning (`TPM-WMI 1801`):**
   - Windows Event Viewer logged `TPM-WMI` Event ID `1801`, indicating Secure Boot CA / DBX certificate updates are required to align with current Microsoft Secure Boot revocation and 2023 CA baselines.
   - Recommendation: Refresh Secure Boot keys (`KEK` / `DB` / `DBX`) in the BIOS release image and Windows golden WIM.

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

- **BIOS Access & Power-Loss Policy:** Please publish the exact firmware setup hotkey for `HL0201` and document the exact menu hierarchy for **Restore on AC Power Loss** (setting `Power On` / `Always On`) so integrators can script or standardize deployment SOPs without trial-and-error.
- **SMBIOS Product Identity:** Currently, BIOS `HL0201` (`2026-09-14`) exposes System Product/Manufacturer strings as **`UNIQCELL Q15.6`**. Updating Type 1 (System Information) and Type 2 (Baseboard Information) to reflect **`SZBOX W6`** (and the exact board revision) will prevent confusion across Windows System Information, Linux `dmidecode`, and partner telemetry dashboards.

---

### 5. P2 — Audio Dependency, Networking & USB RF Coexistence

- **Everest Semiconductor `ES8336` Audio Stack:** The onboard `ES8336` codec relies strictly on the **Intel `Serial IO` I2C host controller** drivers. On clean Windows reinstalls without `Serial IO` pre-staged, audio silently disappears. We preserved the working driver set in `exported_infs/` and recommend keeping `Serial IO` + `ES8336` bundled together in any official OEM download pack.
- **Intel Dual Band Wireless-AC 3165 (`19.51.50.2`):** This Wi-Fi module has reached Intel End-of-Life (EOL). While functional with driver `19.51.50.2`, future W6 hardware revisions should evaluate a currently supported Wi-Fi/BT module for multi-year OS driver longevity.
- **Realtek PCIe GbE Negotiated at `100 Mbps`:** During the 2026-12-18 evaluation, the wired Ethernet interface negotiated **`100 Mbps`** rather than `1000 Mbps`. While this may stem from a specific test-bench cable or switch port, R&D should verify GbE PHY auto-negotiation, RJ45 magnetics, and driver energy-efficient Ethernet (EEE) defaults on the `W6` reference board.
- **USB 3.0 xHCI & 2.4 GHz RF Coexistence (ZBDongle-E):** Plugging a 2.4 GHz Zigbee dongle directly into a chassis port adjacent to active USB 3.0 xHCI signals and the internal Wi-Fi 2.4 GHz antenna degrades LQI. Our validated host configuration places the **Sonoff ZBDongle-E** on a **USB 2.0 extension cable**, operates on Zigbee **channel `25`**, and configures serial transport with **`rtscts: false`** (`115200` baud, `adapter: ember`).

---

### 6. P3 — Thermal Telemetry & Smart-Home Kit Bundle Polish

- **ACPI / OS Thermal Exposure:** Long-term 14-day and 30-day unattended soak tests require automated reading of SoC and chassis temperatures from standard Windows/Linux thermal interfaces. Confirming clean ACPI thermal zone reporting in BIOS `HL0201+` will allow unattended thermal profiling without proprietary utilities.
- **Bundle Usability:** For units sold or sampled as home-automation hosts, including a compact **BIOS & Power-Recovery quick-reference card** and a **short shielded USB 2.0 extension cable** (0.5 m – 1.0 m) significantly reduces field support tickets.

---

## Verified Hardware Strengths

Despite the factory image and SMBIOS issues documented above, the underlying W6 hardware performed reliably once properly configured:

- **Rock-Solid Windows 10 `22H2` Stability:** After upgrading to `19045.6466` and applying `w6_driver_pack/` (`9` SHA-256 verified packages + `13` INF exports), Device Manager reached **zero PnP errors**.
- **Verified Zigbee 3.0 Coordinator Stack:** The bundled Sonoff ZBDongle-E (`10C4:EA60`) enumerated reliably on `COM3` running **`EmberZNet 7.4.4.0` / `EZSP v13`** (`Gecko Bootloader v2.04.02`) under Zigbee2MQTT `2.14.4`.
- **Lean Production Footprint:** With the complete gateway stack active simultaneously—**OpenBridge `0.7.0`** (`4b634e2`, `[all]` extras), **Eclipse Mosquitto `2.1.4`**, and **Zigbee2MQTT `2.14.4`**—live system telemetry on 2026-12-18 measured:
  - **RAM Usage:** **`2884 / 5993 MB`** (`3110 MB` free — 51.9% memory headroom remaining)
  - **Disk Usage:** **`32.89 GB` used** (**`85.47 GB` free** on the 128 GB eMMC)
  - **Diagnostics:** `openbridge doctor` passed (`required_global: READY`), `openbridge test smoke` passed (`SMOKE_RC=0`), and both local HTTP endpoints returned `HTTP 200`.

---

## Still Planned / Not Claimed

To maintain strict engineering traceability, the following items are **not yet executed** and are explicitly excluded from current claims:

- **Mode B — Home Assistant OS Bare-Metal Validation (`issue #243`):** Bare-metal HA OS x86-64 installation and boot verification on the W6 have not yet been run.
- **End-Device Pairing & Sensor Endurance:** The `SNZB-03P` Zigbee 3.0 motion sensor was not yet paired at the time of the 2026-12-18 evidence capture, and physical testing with a Zigbee door/contact sensor and smart plug remains pending.
- **Multi-Week Endurance Soak Reports:** Unattended thermal, memory-leak, and Zigbee mesh stability milestones (`DAY_14_REPORT.md` and `DAY_30_REPORT.md`) have not yet been generated.
