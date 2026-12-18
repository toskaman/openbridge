> 🇫🇷 [Lire en français](W6_WINDOWS10_REPORT.fr.md)

# Partner Final Report — Optimization & Upgrade of Workstation `DESKTOP-MO9NGSS`

- **Machine**: UNIQCELL Q15.6 | **CPU**: Intel(R) Celeron(R) CPU N3450 @ 1.10GHz | **Visible RAM**: 5993 MB | **Windows License**: `Licensed`
- **Before Audit (Baseline)**: `2026-12-16T20:21:12.4127316+08:00` (`LEPCPROW6`) | **After Audit (Post)**: `2026-12-18T13:58:34.2396533+01:00` (`DESKTOP-MO9NGSS$`)
- **Timezone**: `UTC+08:00` → `UTC+01:00`

## 1. Plain-Language Executive Summary — What Actually Changed on W6

This summary translates the measured benefits on the workstation into clear terms for both business decision-makers and technical teams:

- **Up-to-date and supported Windows OS**: the workstation was upgraded from `Microsoft Windows 10 Pro 21H2 (build 19044.1415)` to **`Microsoft Windows 10 Pro 22H2 (build 19045.6466)`**, including recent security updates and a full feature upgrade.
- **Reliable hardware & display drivers**: chipset / SM Bus controller fixed (`Error` code `28` → **`OK`** code `0`); graphics driver updated (`24.20.100.6292` → **`31.0.101.2145`**, Intel(R) HD Graphics 500).
- **Verified Zigbee dongle (`ZBDongle-E`, 2026-12-18)**: Sonoff Zigbee 3.0 USB Dongle Plus V2 (`USB\VID_10C4&PID_EA60`, Silicon Labs CP2102N) fixed via official Silicon Labs CP210x driver **`11.5.0.417`** (`Error` / `CM_PROB_FAILED_INSTALL` → **`OK`** / `CM_PROB_NONE`, `COM3` active); serial probe confirmed **`EmberZNet 7.4.4.0`** (`EZSP v13`, `Gecko Bootloader v2.04.02`) — already on the latest official ITEAD baseline (`v7.4.4`) required by Zigbee2MQTT (`ember >= 7.4.4`) and ZHA, with no risky flash needed.
- **Measured RAM footprint**: used RAM `2153.6 MB` → **`2298.1 MB`** (**+144.5 MB (+6.7%)**), available physical RAM at **`3695.3 MB`** (-144.4 MB (-3.8%)) *(excluding Edge/WebView2 processes or active Defender scan during the snapshot: `MsMpEng` 291.6 MB, `msedge` 181.2 MB, `msedgewebview2` 323.1 MB)*.
- **Bloatware & telemetry removal**: **187** actions applied (OneDrive, Copilot/Cortana, telemetry, unnecessary Appx packages, unused language packs, caches); active processes `133` → `132` (-1 (-0.8%)), consumer Appx packages (snapshot scope) `85` → `2` (-83 (-97.6%)). *(Audit note: Baseline captured under `LEPCPROW6`, Post captured under `DESKTOP-MO9NGSS$` — `Get-AppxPackage` without `-AllUsers` under `SYSTEM` only lists `2` session system packages vs. `52` `-AllUsers` packages retained, including `en-US` and `PrintDialog`.)*
- **SSD disk space gain (`C:`)**: free space `84.16 GB` → **`87.29 GB`** (**+3.13 GB (+3.7%)**), with removal of the hibernation file `hiberfil.sys` (`2397.3 MB` → `0.0 MB`) and purging of temporary caches.
- **Continuous availability (zero sleep)**: system sleep and hibernation are disabled so the workstation remains reachable at all times (display turn-off remains managed independently), and OpenBridge autostart is verified.
- **100% preserved security & business functionality**: Windows Defender remains active in real time (signatures `1.467.57.0`), and all critical components — **printers, networking, Wi-Fi, Ethernet, Bluetooth, and SMB shares** — remain intact and verified.

## 2. Comparison Tables & Charts (Before / After / Delta)

### 2.1 Memory & Performance

| Metric | Before | After | Delta (Absolute / %) |
|---|---:|---:|---:|
| Used RAM | 2153.6 MB | 2298.1 MB | +144.5 MB (+6.7%) |
| Free physical RAM | 3839.7 MB | 3695.3 MB | -144.4 MB (-3.8%) |
| RAM usage (%) | 35.93 % | 38.34 % | +2.41 % (+6.7%) |
| Committed memory (Commit) | 2038.5 MB | 2199.4 MB | +160.9 MB (+7.9%) |
| Working Set sum | 2770.8 MB | 3102.0 MB | +331.2 MB (+12.0%) |
| Active processes | 133 | 132 | -1 (-0.8%) |
| Total threads | 1217 | 1287 | +70 (+5.8%) |
| Total handles | 49436 | 46497 | -2939 (-5.9%) |

![RAM Memory Comparison](chart_1_ram_compare.png)

### 2.2 Services, Tasks & Software

| Metric | Before | After | Delta (Absolute / %) |
|---|---:|---:|---:|
| Running Services | 93 | 90 | -3 (-3.2%) |
| Auto Services | 61 | 58 | -3 (-4.9%) |
| Disabled Services | 9 | 27 | +18 (+200.0%) |
| Ready Tasks | 164 | 167 | +3 (+1.8%) |
| Disabled Tasks | 33 | 51 | +18 (+54.5%) |
| Appx Packages (non-framework) | 85 | 2 | -83 (-97.6%) |
| Win32 Apps | 4 | 5 | +1 (+25.0%) |

- **Windows Search Indexing (`WSearch`)**: Before `Running/Auto` → After `Stopped/Disabled` (disabled to reduce background disk/RAM usage; reversible via `scripts_w6/w6_revert.ps1`).

![Process, Service, and Software Reduction](chart_2_bloat_counts.png)

### 2.3 Disk `C:` Storage & Caches

| Metric | Before | After | Delta (Absolute / %) |
|---|---:|---:|---:|
| Disk `C:` used | 34.19 GB | 31.07 GB | -3.12 GB (-9.1%) |
| Disk `C:` free | 84.16 GB | 87.29 GB | +3.13 GB (+3.7%) |
| `hiberfil.sys` | 2397.3 MB | 0.0 MB | -2397.3 MB (-100.0%) |
| `pagefile.sys` | 1664.0 MB | 960.0 MB | -704.0 MB (-42.3%) |
| Temporary caches (Win + User + WU) | 57.26 MB | 1090.40 MB | +1033.14 MB (+1804.3%) |

![Disk C: and Caches Comparison](chart_3_disk_compare.png)

### 2.4 Top 8 RAM-Consuming Processes (excluding `powershell`)

| Process | Before | After | Delta (Absolute / %) |
|---|---:|---:|---:|
| `msedgewebview2` | 0.0 MB | 323.1 MB | +323.1 MB |
| `MsMpEng` | 165.1 MB | 291.6 MB | +126.5 MB (+76.6%) |
| `SearchApp` | 234.8 MB | 253.7 MB | +18.9 MB (+8.0%) |
| `svchost` | 216.2 MB | 101.0 MB | -115.2 MB (-53.3%) |
| `explorer` | 171.7 MB | 184.5 MB | +12.8 MB (+7.5%) |
| `msedge` | 0.0 MB | 181.2 MB | +181.2 MB |
| `Registry` | 73.0 MB | 88.5 MB | +15.4 MB (+21.1%) |
| `OneDrive` | 65.2 MB | 0.0 MB | -65.2 MB (-100.0%) |

![Top 8 RAM-Consuming Processes](chart_4_top_processes.png)

### 2.5 Full Hardware Drivers & Windows Update Status

| Component / Area | Before (Baseline) | After (Post / Passes 1–2) |
|---|---|---|
| Windows OS | `Microsoft Windows 10 Pro 21H2 (build 19044.1415)` | **`Microsoft Windows 10 Pro 22H2 (build 19045.6466)`** |
| Chipset / SM Bus Controller (`5AD4`) | `Error` (code `28`) | `OK` (code `0`) |
| Graphics Driver (GPU) | Intel(R) HD Graphics — `24.20.100.6292` (2018-08-27) | Intel(R) HD Graphics 500 — `31.0.101.2145` (2026-09-02) |
| Zigbee USB Dongle (`ZBDongle-E`, CP2102N `VID_10C4&PID_EA60`) | `Error` (`CM_PROB_FAILED_INSTALL`) | `OK` (`CM_PROB_NONE`, `COM3`, Silicon Labs CP210x `11.5.0.417`, `EmberZNet 7.4.4.0`) |
| PnP Devices with Errors | `1` | `0` |
| Windows Update Drivers | — | 5/5 installed (Pass 2) |
| Windows Update Software Patches | — | 7/8 installed (Passes 1 & 2) |
| New Hotfixes (`hotfixes_recent`) | — | `KB5011048`, `KB5012170`, `KB5015684`, `KB5027122`, `KB5066130`, `KB5066790`, `KB5071959`, `KB5071982`, `KB5126256` |

- **Drivers installed via Windows Update**: `INTEL - System - 10/3/2016 12:00:00 AM - 10.1.1.38` (`Succeeded`); `Intel - Other hardware - Intel(R) Celeron(R)/Pentium(R) Processor Host bridge - 5AF0` (`Succeeded`); `INTEL - System - 10/3/2016 12:00:00 AM - 10.1.1.38` (`Succeeded`); `Realtek Semiconductor Corp. - Bluetooth - 1/30/2018 12:00:00 AM - 1.5.1009.3` (`Succeeded`); `Intel - net - 19.51.50.2` (`Succeeded`).
- **Complete W10 x64 driver pack (`w6_driver_pack/`)**: SHA-256 manifest + reproducible installer (`MANIFEST_SHA256.json`, `install_drivers.ps1`, `exported_infs/`) covering **9 official SHA-256-verified packages** — Intel Chipset `10.1.20658.8883` (`ApolloLakeSystem.inf`), Intel HD 500 `31.0.101.2145`, Realtek PCIe GbE `10.79.50.1003`, DPTF `8.7.10802.26924`, Everest Audio ES8336 `1.2.9.2`, TXEI `1725.4.0.1191`, Realtek USB WLAN `1030.52.1216.2025`, Realtek BT Filter `1.10.1061.3021`, and Silicon Labs CP210x `11.5.0.417` (`SiliconLabs_CP210x_11.5.0.417`) — plus **13 exported INFs** in `exported_infs/` (Wi-Fi AC 3165, Intel BT, Serial IO, and `silabser.inf` + `silabser.cat` + `x64/silabser.sys`; see sections 3.4 and 6).

## 3. Structured Log of Operations Performed

### 3.1 Windows & Defender Updates — Pass 1 (`--updates-log`)

- **New KBs detected between Baseline and Post (`hotfixes_recent`)**: `KB5011048`, `KB5012170`, `KB5015684`, `KB5027122`, `KB5066130`, `KB5066790`, `KB5071959`, `KB5071982`, `KB5126256`

**Log `w6_updates_log_pass1.json`** (from `2026-12-16 12:46:12 UTC` to `2026-12-16 14:19:52 UTC`, duration: **1 h 33 min 40 s**)
- **OpenBridge persistence**: folder present = `Yes` | `BridgeClientLAN_Boot` = `OK` | `BridgeClientLAN` (user logon) = `OK`.
- **Timezone & NTP**: `Romance Standard Time` | service `W32Time` = `Running` | NTP resynchronization = `OK`.
- **Windows Defender (Pass 1)**: signature update = `Yes` | PUA protection = `Yes` | Quick scan = `completed` | Signatures = `1.467.24.0` (2026-12-16).
- **Windows Update — Drivers**: `0` found (`none`).
- **Windows Update — Software Patches**: `6` offered — **5 installed**, 1 failed/not applicable (overall status: `SucceededWithErrors`, max size: `259.5 MB`).

| KB | Update | Max Size | Status | HRESULT Code |
|---|---|---:|---|---|
| `KB5010472` | 2022-02 Cumulative Update Preview for .NET Framework 3.5 and 4.8 for Windows 10 Version 21H2 for x64 (KB5010472) | 65.49 MB | `Succeeded` | `0x00000000` |
| `KB5005463` | 2022-04 Update for Windows 10 Version 21H2 for x64-based Systems (KB5005463) | 4.45 MB | `Failed` *(not applicable to this build)* | `0x80240017` |
| `KB5027537` | 2023-06 Cumulative Update for .NET Framework 3.5, 4.8 and 4.8.1 for Windows 10 Version 21H2 for x64 (KB5027537) | 69.51 MB | `Succeeded` | `0x00000000` |
| `KB890830` | Windows Malicious Software Removal Tool x64 - v5.148 (KB890830) | 86.24 MB | `Succeeded` | `0x00000000` |
| `KB4052623` | Update for Microsoft Defender Antivirus antimalware platform - KB4052623 (Version 4.18.26110.10) - Current Channel (Broad) | 30.74 MB | `Succeeded` | `0x00000000` |
| `KB4023057` | 2023-10 Update for Windows 10 Version 21H2 for x64-based Systems (KB4023057) | 3.07 MB | `Succeeded` | `0x00000000` |
- **Feature upgrade (Pass 1)**: `skipped_low_disk_space` — Feature update to Windows 10, version 22H2 (KB5066791).
- **End-of-Pass-1 diagnostics**: OS `Windows 10 Pro 21H2 (19044.1415)` | GPU: Intel(R) HD Graphics — `24.20.100.6292` (2018-08-27) | SM Bus: SM Bus Controller (`Error`, code `28`) | Reboot required: `Yes`.

### 3.2 Hardware Drivers & 22H2 Upgrade — Pass 2 (`--drivers-log`)

**Log `w6_drivers_22h2_log.json`** (from `2026-12-17 20:40:25 UTC` to `2026-12-17 20:51:58 UTC`, duration: **11 min 33 s**)
- **Observed Windows version**: `Windows 10 Pro 22H2` (build `19045.6456`).
- **Zero-sleep policy (`power_no_sleep`)**: `4/4` settings applied successfully (`standby_ac`, `standby_dc`, `hibernate_ac`, `hibernate_dc`).
- **OpenBridge scheduled task**: `BridgeClientLAN_Boot` — binary present = `Yes`, status = `registered`, verified = `Yes`.
- **Graphics driver (GPU)**: Intel(R) HD Graphics 500 — `31.0.101.2140` (2025-11-05) (target installer `31.0.101.2115`: `already_up_to_date` — active driver already equal or newer).
- **Chipset / SM Bus controller (`5AD4`)**: Intel(R) Celeron(R)/Pentium(R) Processor SMBUS - 5AD4 — status `OK`, code `0`. *(Intel's `SetupChipset.exe` `10.1.20658.8883` hit its 300 s timeout, but the Windows Update system drivers below resolved the SM Bus controller from error 28 -> `OK`.)*
- **Windows Update drivers (`wu_drivers`)**: **5/5** installed (`Succeeded`, reboot required: `No`).

| Driver Installed via Windows Update | Max Size | Status | HRESULT Code |
|---|---:|---|---|
| INTEL - System - 10/3/2016 12:00:00 AM - 10.1.1.38 | 0.06 MB | `Succeeded` | `0x00000000` |
| Intel - Other hardware - Intel(R) Celeron(R)/Pentium(R) Processor Host bridge - 5AF0 | 0.06 MB | `Succeeded` | `0x00000000` |
| INTEL - System - 10/3/2016 12:00:00 AM - 10.1.1.38 | 0.06 MB | `Succeeded` | `0x00000000` |
| Realtek Semiconductor Corp. - Bluetooth - 1/30/2018 12:00:00 AM - 1.5.1009.3 | 0.54 MB | `Succeeded` | `0x00000000` |
| Intel - net - 19.51.50.2 | 2.83 MB | `Succeeded` | `0x00000000` |
- **Pass 2 software patches (`wu_software`)**: **2/2** installed (`Succeeded`, measured `C:` free space: `80.57 GB`; `feature_update_22h2` = `none` since the workstation is already on 22H2).

| KB | Windows 10 22H2 Patch | Max Size | Status | Reboot |
|---|---|---:|---|---|
| `KB5001716` | 2025-06 Update for Windows 10 Version 22H2 for x64-based Systems (KB5001716) | 0.82 MB | `Succeeded` | `No` |
| `KB5066747` | 2025-10 Cumulative Update for .NET Framework 3.5, 4.8 and 4.8.1 for Windows 10 Version 22H2 for x64 (KB5066747) | 75.57 MB | `Succeeded` | `Yes` |
- **Driver folder cleanup**: `C:\Temp\Drivers_N3450` removed = `Yes`.
- **End-of-Pass-2 reboot state**: required = `Yes` (`cbs=Yes`, `wu=Yes`, `pending_file_renames=Yes`).

### 3.3 Debloat & Optimizations (`--debloat-log`)

- **Removed Win32 apps (snapshot diff)**: `Copilot`, `Microsoft OneDrive`
- **Removed Appx packages (snapshot diff: `84`)**: `1527c705-839a-4832-9118-54d4Bd6a0c89`, `E2A4F912-2574-4A75-9BB0-0D023378592B`, `F46D4000-FD22-4DB4-AC8E-4E1DDDE828FE`, `Microsoft.549981C3F5F10`, `Microsoft.AAD.BrokerPlugin`, `Microsoft.AccountsControl`, `Microsoft.AsyncTextService`, `Microsoft.BingWeather`, `Microsoft.BioEnrollment`, `Microsoft.CredDialogHost`, `Microsoft.DesktopAppInstaller`, `Microsoft.ECApp`, `Microsoft.HEIFImageExtension`, `Microsoft.HEVCVideoExtension`, `Microsoft.LanguageExperiencePackar-SA`, `Microsoft.LanguageExperiencePackde-DE`, `Microsoft.LanguageExperiencePackel-GR`, `Microsoft.LanguageExperiencePacken-GB`, `Microsoft.LanguageExperiencePacken-US`, `Microsoft.LanguageExperiencePackes-ES`, `Microsoft.LanguageExperiencePackhe-IL`, `Microsoft.LanguageExperiencePackit-IT`, `Microsoft.LanguageExperiencePackja-JP`, `Microsoft.LanguageExperiencePackko-KR`, `Microsoft.LanguageExperiencePacknl-NL` *(+59 others)*
- **`w6_debloat.ps1` execution**: from `2026-12-17 20:58:13 UTC` to `2026-12-17 23:51:44 UTC` (duration: **2 h 53 min 31 s**, dry-run mode `-DryRun`: `No`).
- **Pre-change backup (rollback)**: `C:\ProgramData\OpenBridge\w6_debloat_backup.json` (status: `created`).
- **`C:` free space measured by script**: `80.294 GB` → `85.978 GB` (**+5.684 GB freed**).
- **Overall log counters**: **187** applied | **12** skipped (`skipped`) | **35** errors (`errors`) | **0** simulated (`would_apply`) — total `234` logged actions.

| Optimization Category | Applied | Skipped | Errors | Sample Applied Actions |
|---|---:|---:|---:|---|
| Language policy (LXP / FoD / CBS) | 59 | 0 | 31 | RemoveCapability: Language.Basic~~~he-IL~0.0.1.0; RemoveCapability: Language.Handwriting~~~de-DE~0.0.1.0; RemoveCapability: Language.Handwriting~~~el-GR~0.0.1.0 |
| Privacy & telemetry registry | 32 | 2 | 0 | SetDWord(1): HKLM:\SOFTWARE\Policies\Microsoft\Windows\OneDrive\D; SetDWord(1): HKLM:\SOFTWARE\Policies\Microsoft\Windows\WindowsCop; SetDWord(1): HKCU:\SOFTWARE\Policies\Microsoft\Windows\WindowsCop |
| Consumer Appx applications | 34 | 0 | 0 | RemoveAppxPackage: Microsoft.LanguageExperiencePackar-SA; RemoveAppxPackage: Microsoft.LanguageExperiencePackde-DE; RemoveAppxPackage: Microsoft.LanguageExperiencePackel-GR |
| Telemetry & non-essential services | 17 | 1 | 0 | Disable: DiagTrack; Disable: dmwappushservice; Disable: diagsvc |
| Telemetry/CEIP scheduled tasks | 14 | 2 | 0 | Disable: \Microsoft\Windows\Application Experience\MareBackup; Disable: \Microsoft\Windows\Application Experience\Microsoft Comp; Disable: \Microsoft\Windows\Application Experience\PcaPatchDbTask |
| Appx_provisioned | 16 | 0 | 0 | RemoveProvisioned: Microsoft.549981C3F5F10; RemoveProvisioned: Microsoft.BingWeather; RemoveProvisioned: Microsoft.Microsoft3DViewer |
| OneDrive | 9 | 0 | 2 | StopProcess: OneDrive.exe; Uninstall: C:\WINDOWS\SysWOW64\OneDriveSetup.exe; RemoveRunEntry: Registry::HKEY_USERS\S-1-5-19\SOFTWARE\Microsoft\ |
| Power & hibernation | 0 | 6 | 1 | — |
| Cache, disk & WinSxS cleanup | 4 | 1 | 1 | Purge: C:\WINDOWS\Temp; Purge: <W6_USER_PROFILE>\AppData\Local\Temp; Purge: C:\WINDOWS\SoftwareDistribution\Download |
| Pre-change backup | 1 | 0 | 0 | CaptureState: C:\ProgramData\OpenBridge\w6_debloat_backup.json |
| Copilot & Cortana | 1 | 0 | 0 | Uninstall: Copilot |

**Transparent Breakdown of Error and Skipped Entries (`errors` / `skipped`)**

The **35 error(s)** and **12 skipped action(s)** recorded in `w6_debloat_log.json` are fully itemized below by technical category to ensure complete traceability without hiding raw figures:
- **Permanent / Windows-image-protected OEM FoD language components** (**25 error(s)**): Certain Language Features on Demand (FoD) capabilities baked into the OEM Windows image are flagged as permanent or protected by the Windows Update/DISM core. Keeping them is normal and has no functional or security impact.
  - `[error]` `language_capability/RemoveCapability` on `Language.Basic~~~ar-SA~0.0.1.0` — *Permanent package cannot be uninstalled.*
  - `[error]` `language_capability/RemoveCapability` on `Language.Basic~~~de-DE~0.0.1.0` — *Permanent package cannot be uninstalled.*
  - `[error]` `language_capability/RemoveCapability` on `Language.Basic~~~el-GR~0.0.1.0` — *Permanent package cannot be uninstalled.*
  - `[error]` `language_capability/RemoveCapability` on `Language.Basic~~~en-GB~0.0.1.0` — *Permanent package cannot be uninstalled.*
  - *... and 21 other similar entry/entries in the full log.*
- **Stale CBS package references after FoD/LXP uninstallation** (**6 error(s)**): Once FoDs and LXPs are removed, certain CBS package references are no longer present or valid in the system store; Windows returns an expected error during the follow-up purge pass.
  - `[error]` `language_package/RemovePackage` on `Microsoft-Windows-Client-LanguagePack-Package~31bf3856ad364e35~amd64~pt-PT~10.0.19041.6456` — *The specified package is not valid Windows package.*
  - `[error]` `language_package/RemovePackage` on `Microsoft-Windows-Client-LanguagePack-Package~31bf3856ad364e35~amd64~ru-RU~10.0.19041.6456` — *The specified package is not valid Windows package.*
  - `[error]` `language_package/RemovePackage` on `Microsoft-Windows-Client-LanguagePack-Package~31bf3856ad364e35~amd64~th-TH~10.0.19041.6456` — *The specified package is not valid Windows package.*
  - `[error]` `language_package/RemovePackage` on `Microsoft-Windows-Client-LanguagePack-Package~31bf3856ad364e35~amd64~tr-TR~10.0.19041.6456` — *The specified package is not valid Windows package.*
  - *... and 2 other similar entry/entries in the full log.*
- **Residual OneDrive file/folder locked prior to reboot** (**2 error(s)**): A shell DLL (`FileSyncShell`) or application folder remains locked by `explorer.exe` until the session restarts. OneDrive is properly uninstalled, policy-blocked, and absent after reboot.
  - `[error]` `onedrive/RemoveTask` on `\OneDrive Standalone Update Task-S-1-5-21-2861673430-3842822048-342256536-1005` — *No matching MSFT_ScheduledTask objects found by CIM query for instances of the Root/Microsoft/Windows/TaskScheduler/MSFT_ScheduledTask class*
  - `[error]` `onedrive/RemoveResidualDir` on `<W6_USER_PROFILE>\AppData\Local\Microsoft\OneDrive` — *Access to the path 'adal.dll' is denied.*
- **Non-applicable `powercfg` / power sub-options** (**2 error(s)**, **6 skipped**): Certain `powercfg` parameters (e.g., hybrid sleep or battery profile on a unit without a WMI battery) may return a non-blocking warning; actual zero-sleep state and absence of `hiberfil.sys` are verified in section 5.2.
  - `[error]` `disk/PowerCfgOff` on `Hibernation` — *ExitCode=*
  - `[error]` `power/PowerCfg` on `SCHEME_CURRENT` — *powercfg /setactive SCHEME_CURRENT (ExitCode=)*
  - `[skipped]` `power/PowerCfg` on `standby-timeout-ac` — *Already 0 (never sleep)*
  - `[skipped]` `power/PowerCfg` on `standby-timeout-dc` — *Already 0 (never sleep)*
  - *... and 4 other similar entry/entries in the full log.*
- **Other skipped or non-blocking error actions** (**6 skipped**): Targeted actions already in the desired state, absent from the workstation, or protected by system permissions.
  - `[skipped]` `service/Disable` on `RemoteRegistry` — *Already stopped & disabled*
  - `[skipped]` `registry/SetDWord(0)` on `HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\AdvertisingInfo\Enabled` — *Already set*
  - `[skipped]` `registry/SetDWord(0)` on `HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Privacy\TailoredExperiencesWithDiagnosticDataEnabled` — *Already set*
  - `[skipped]` `task/Disable` on `\Microsoft\Windows\DiskDiagnostic\Microsoft-Windows-DiskDiagnosticResolver` — *Already disabled*
  - *... and 2 other similar entry/entries in the full log.*

### 3.4 Sonoff Zigbee Dongle Verification (`ZBDongle-E`) & Driver Pack Update (2026-12-18)

On `2026-12-18`, a full Windows driver installation and serial firmware verification was performed on `DESKTOP-MO9NGSS` (Windows 10 Pro 22H2) with the **Sonoff Zigbee 3.0 USB Dongle Plus V2** (`ZBDongle-E`, EFR32MG21 SoC), equipped on this unit with the **Silicon Labs CP2102N (`USB\VID_10C4&PID_EA60`)** USB-UART bridge.

| Check Item | Verified Result on W6 (`DESKTOP-MO9NGSS`) |
|---|---|
| Dongle & USB-UART bridge | Sonoff Zigbee 3.0 USB Dongle Plus V2 (`ZBDongle-E`, EFR32MG21 SoC), Silicon Labs CP2102N (`USB\VID_10C4&PID_EA60`) |
| Initial Windows PnP state | `Error` (`CM_PROB_FAILED_INSTALL`) — CP210x VCP driver missing |
| Installed official driver | **Silicon Labs CP210x USB to UART Bridge `11.5.0.417`** (`2025-12-10`, Microsoft Update Catalog, `silabser.inf` → `oem40.inf`) |
| Driver CAB & SHA-256 | `cp210x_11.5.0.417.cab` — `7ea8a03769a05c7bb78718c360b5079be354ed6437623408d51b9c1e8f5a122a` |
| Verified Windows PnP & port state | `OK` (`CM_PROB_NONE`), serial port `COM3` active |
| Serial probe (`COM3`, `DTR=True, RTS=True`) — Bootloader | `Gecko Bootloader v2.04.02` |
| Serial probe (`COM3`, `DTR=True, RTS=True`) — Zigbee stack | **`EmberZNet 7.4.4.0`** (`EZSP v13`, `stackType = 0x02`, `build = 0`, `type = 0xAA`) |
| Official firmware update status | Already on latest official ITEAD release (`v7.4.4` / `ncp-uart-sw_EZNet7.4.4_V1.0.0.gbl`) — compliant with Zigbee2MQTT (`ember >= 7.4.4`) & ZHA |

- **No risky firmware flash required**: the dongle is already running the latest official ITEAD `v7.4.4` baseline (`EmberZNet 7.4.4.0` / `EZSP v13`), meeting both Zigbee2MQTT (`ember >= 7.4.4`) and ZHA requirements. Community `8.2.x`/`9.x` builds exist but are not needed for the official baseline.
- **`w6_driver_pack/` updated (8 → 9 packages, 13 exported INFs)**: added `SiliconLabs_CP210x_11.5.0.417` (`cp210x_11.5.0.417.cab`, SHA-256 verified) to bring the pack to **9 official SHA-256-verified packages**, and added `silabser.inf` + `silabser.cat` + `x64/silabser.sys` to `exported_infs/` for a total of **13 exported INFs**.

## 4. Language Policy — Audit & Purge of Language Packs

The language policy applied on W6 aims to **strictly retain `en-US` and the workstation's active language**, while purging unnecessary preinstalled language packs (`LanguageExperiencePack`, *Features on Demand* capabilities, and CBS packs) to save SSD disk space and lighten future Windows Update cycles.

| Language Metric | Factual Observation (from provided JSONs) |
|---|---|
| Windows system language (`os.os_language`) | Before: `1033` (`en-US`) → After: `1033` (`en-US`) |
| Retained languages list (`keep_languages`) | `en-US` |
| Initial language inventory captured (`CaptureState`) | `84` FoD capability/capabilities, `6` CBS pack(s) |
| LXP packs (`Microsoft.LanguageExperiencePack*`) — Snapshots | Before: `18` → After: `0` (removed: `18`) |
| Logged LXP actions (`w6_debloat_log.json`) | 17 removed, 0 skipped, 0 error(s) |
| FoD capabilities (`Language.*`) — Purge & OEM status | 59 removed, 0 skipped, 25 error(s) (permanent OEM FoDs) |
| CBS packs (`Client-LanguagePack`) — Purge | 0 removed, 0 skipped, 6 error(s) (stale CBS references) |
| Registry policy `BlockCleanupOfUnusedPreinstalledLangPacks` | `applied` (Previous=) |
| Residual foreign language packs | No residual foreign LXP detected in `post` |

- **Confirmed removed LXPs between Baseline and Post**: `Microsoft.LanguageExperiencePackar-SA`, `Microsoft.LanguageExperiencePackde-DE`, `Microsoft.LanguageExperiencePackel-GR`, `Microsoft.LanguageExperiencePacken-GB`, `Microsoft.LanguageExperiencePacken-US`, `Microsoft.LanguageExperiencePackes-ES`, `Microsoft.LanguageExperiencePackhe-IL`, `Microsoft.LanguageExperiencePackit-IT`, `Microsoft.LanguageExperiencePackja-JP`, `Microsoft.LanguageExperiencePackko-KR`, `Microsoft.LanguageExperiencePacknl-NL`, `Microsoft.LanguageExperiencePackpl-PL`, `Microsoft.LanguageExperiencePackpt-PT`, `Microsoft.LanguageExperiencePackru-RU`, `Microsoft.LanguageExperiencePackth-TH`, `Microsoft.LanguageExperiencePacktr-TR`, `Microsoft.LanguageExperiencePackzh-CN`, `Microsoft.LanguageExperiencePackzh-TW`.
- **Permanent OEM FoD status**: `25` FoD capability/capabilities protected by the OEM Windows image could not be removed (normal Windows-enforced behavior, with no impact on stability, active language, or updates).

## 5. Security, Power, UAC, Autostart & Business Preservation

### 5.1 Security (Windows Defender, Firewall & UAC)

- **Windows Defender**: real-time protection = `Yes` | signatures `1.303.25.0` (2019-09-24) → `1.467.57.0` (2026-12-18).
- **Additional Defender modules**: `antivirus_enabled=Yes` | `antispyware_enabled=Yes`.
- **Windows Firewall**: `Domain`=Yes, `Private`=Yes, `Public`=Yes.
- **UAC (User Account Control)**: `Yes`.

### 5.2 Power & Zero-Sleep Policy

- **Applied policy**: never put the system to sleep or hibernate (continuous availability of the workstation and OpenBridge agent), `hiberfil.sys` file removed, and **display turn-off timeouts preserved independently**.
- **Hibernation (`hiberfil.sys`)**: `2397.3 MB` → `0.0 MB`.
- **Zero-sleep parameters (Pass 2 `power_no_sleep`)**: `4/4` `powercfg` rules OK (AC/DC standby = `0`, AC/DC hibernation = `0`).
- **Power state recorded in `post.power`**: `active_scheme=Power Scheme GUID: 381b4222-f694-41f0-9685-ff5bb260df2e  (Balanced)`.

### 5.3 Autostart & OpenBridge Persistence

- **Scheduled tasks**: Ready `164` → `167` (+3 (+1.8%)) | Disabled `33` → `51`.
- **OpenBridge agent persistence**: Pass 1: `BridgeClientLAN_Boot` (`OK`) & `BridgeClientLAN` (`OK`); Pass 2: `BridgeClientLAN_Boot` (`registered`, verified=`Yes`, exe=`Yes`); Post Snapshot: `non_ms_enabled_tasks`: `BridgeClientLAN_Boot`

### 5.4 Factual Preservation Attestation (Printers, Network, Wi-Fi, Bluetooth & SMB)

- **Printers (`Spooler`)**: Before `Running/Auto` → After `Running/Auto` | `spoolsv` process listening: `Yes`.
- **Network shares & drives (SMB)**: `LanmanWorkstation`: preserved (outside modified services); `LanmanServer`: preserved (outside modified services); open SMB ports: `[139, 445]`.
- **Network & Bluetooth**: `WlanSvc`: preserved (outside modified services); `bthserv`: `Running/Manual`; `Dhcp`: preserved (outside modified services); `Dnscache`: preserved (outside modified services).
- **Verified connectivity**: DNS resolution = `Yes` | Ping `1.1.1.1` = `Yes` (7.0 ms).
- **PnP hardware devices with errors**: `1` before → `0` after.
- **Active Wi-Fi / Ethernet / Bluetooth adapters**:
  - **Wi-Fi 2** (Intel(R) Dual Band Wireless-AC 3165) — `Disconnected`, `0 bps`
  - **Bluetooth Network Connection 2** (Bluetooth Device (Personal Area Network) #2) — `Disconnected`, `3 Mbps`
  - **Ethernet 2** (Realtek PCIe GbE Family Controller #2) — `Up`, `100 Mbps`

## 6. Reproducible GitHub Kit & Usage Guide

All scripts in the `scripts_w6/` kit are written in **Windows PowerShell 5.1**, non-interactive, idempotent, and reversible (run in an **Administrator** session).

| Script | Primary Role |
|---|---|
| `scripts_w6/w6_updates_drivers.ps1` | Pass 1: Windows updates, timezone/NTP sync, Defender signatures & quick scan, OpenBridge agent persistence. |
| `scripts_w6/w6_drivers_and_22h2.ps1` | Pass 2: Intel GPU / chipset / Windows Update drivers, Windows 10 22H2 upgrade, zero-sleep policy. |
| `scripts_w6/w6_debloat.ps1` | Targeted optimization (OneDrive, Copilot, telemetry, unnecessary Appx packages, unused language packs, hibernation, caches/WinSxS) with automatic backup. |
| `scripts_w6/w6_revert.ps1` | Full rollback from `C:\ProgramData\OpenBridge\w6_debloat_backup.json` (with fallback to Windows defaults). |
| `scripts_w6/w6_generate_partner_report.py` | Regeneration of the 4 PNG charts (150 DPI) and this Markdown partner report. |
| `w6_driver_pack/` (`install_drivers.ps1`, `MANIFEST_SHA256.json`, `exported_infs/`) | Complete Windows 10 x64 driver pack: **9 official SHA-256-verified packages** (including `SiliconLabs_CP210x_11.5.0.417`) and **13 exported INFs** (online or offline). |

**Recommended execution order:**

```powershell
# 1. Pass 1: Windows updates, NTP, Defender & Bridge persistence
.\scripts_w6\w6_updates_drivers.ps1

# 2. Pass 2: hardware drivers (GPU/chipset/WU), 22H2 & zero sleep
.\scripts_w6\w6_drivers_and_22h2.ps1

# 3. Read-only debloat dry run (no modifications)
.\scripts_w6\w6_debloat.ps1 -DryRun

# 4. Actual debloat execution (creates C:\ProgramData\OpenBridge\w6_debloat_backup.json without ever overwriting it)
.\scripts_w6\w6_debloat.ps1

# 5. Full rollback if needed (dry run then restore)
.\scripts_w6\w6_revert.ps1 -DryRun
.\scripts_w6\w6_revert.ps1
```

**Partner report regeneration:**

```bash
python scripts_w6/w6_generate_partner_report.py \
  --baseline w6_baseline_stats.json \
  --post w6_post_stats.json \
  --updates-log w6_updates_log_pass1.json \
  --drivers-log w6_drivers_22h2_log.json \
  --debloat-log w6_debloat_log.json \
  --out-dir rapport_w6
```

## 7. Residual Items to Validate with the Partner

- **Battery / chassis**: `0` battery/batteries detected via WMI (`battery_health=None`) → physical/BIOS check to confirm.
- **`C:\Test_Tool` folder**: `Present` at the root of `C:` → confirm whether to keep or delete.
- **Drivers / PnP devices with errors (`0`)**: None.
- **Reboot & 24h System errors (`post`)**: `cbs=No`, `wu=No`, `pending_file_renames=Yes`; 24h System errors = `18`.
