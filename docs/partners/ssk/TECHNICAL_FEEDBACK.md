# Technical feedback for SSK Technology: DK204 Dual-Bay M.2 NVMe / SATA Cloner Docking Station

> **Sent to SSK on 2026-12-07.** Written for the [SSK Technology](https://www.ssk.cn/) engineering team from OpenBridge hardware
> integration work on 6–7 Dec 2026 (see [SSK.md](../SSK.md) and full evidence in
> [ssk-dk204-06dec.md](../../evidence/ssk-dk204-06dec.md)). All metrics below were measured on one
> SSK DK204 unit (`USB\VID_0BDA&PID_9210&REV_22C8`, Realtek RTL9210 bridge, fw `1.01`) across
> Windows 10 Pro (`DESKTOP-38SCKI9`, native `UASPStor` at `5 Gbps`) and Linux
> (`6.18.58.1-microsoft-standard-WSL2` via `usbipd-win 5.3.0`, `usb-storage` BOT fallback at
> `5 Gbps`). Bare-metal Linux xHCI `uas`, verified `10 Gbps` Gen 2 port/cable runs, M.2 SATA, and
> offline clone remain unmeasured and are not claimed here.

## 1. Executive engineering summary

Hardware stability, UASP throughput, random IOPS scaling, thermal control, and `10 Gbps` USB BOS
signaling are strong; three firmware/stack gaps remain open (`P0`–`P2`).

| Category | Verified Result / Finding | Scope & Reference |
|---|---|---|
| **Strength — Sequential UASP** | `446.42 MiB/s` single-bay Q8 read (`G:`; `446.37 MiB/s` `F:`), `444.62 MiB/s` simultaneous dual-bay read (`413.75 MiB/s` dual write) | Saturates `5 Gbps` USB link on Windows UASP |
| **Strength — Random 4K IOPS** | `27,091.3` single (`F:`; `25,136.2` `G:`) and `53,085.6` dual-bay 4K QD32 read IOPS (`45,032.4` dual write; p50 `1.08–1.10 ms`) | `16.5x–17.9x` single-bay (`32.7x` dual-bay) over Linux BOT (`1,513.6–1,636.7` IOPS) |
| **Strength — Data Integrity** | `45.25 GiB` cryptographic SHA-256 + 4K sector-tag verified (`2.00 GiB` standalone + `43.25 GiB` / `173` passes in `300s` dual stress) | `0` mismatches, `0` stress errors, `0` Windows Event Log entries, `0` SMART media errors |
| **Strength — Thermals & BOS** | Controlled `39–41 °C` peak NVMe temperatures (`39 °C` Bay 0, `41 °C` Bay 1) cooling to `33 / 40 °C`; valid `SuperSpeedPlus 10Gbps` BOS | `CrystalDiskInfo NVMeRealtek=1`, `smartctl -d sntrealtek`, `lsusb -v`, Windows `EX_V2` |
| **Open Gap (`P0`) — VPD Collision** | Identical SCSI VPD `0x80` (`012345678976`) and `0x83` (`SSK SSK Storage 1.01012345678976` + NAA `0x32031301c8934f14`) on both LUNs | Triggers Windows `disk` Event ID `158`, `Ntfs` `140`, and Linux `scsi_id` WWN collision |
| **Open Gap (`P1`) — Win Thermal API** | Windows inbox `Get-StorageReliabilityCounter` reports `0 °C` for both bays | True NVMe temps (`29–41 °C`) are readable only via vendor Realtek pass-through |
| **Open Gap (`P2`) — Linux Discard** | Linux `usb-storage` BOT `lsblk -D` reports `disc-gran=0B` / `disc-max=0B` despite `VPD 0xB2 LBPU=1` | Windows reports `TrimEnabled=1`; Linux BOT leaves UNMAP disabled without quirk/UASP |

| Workload (7 Dec 2026 Pro Suite) | Windows UASP (`G:` / `F:`) | Windows UASP Dual-Bay | Linux `usb-storage` BOT (`sde` / `sdf`) |
|---|---|---|---|
| Seq 1M Q8 Read (`MiB/s`) | `446.42` / `446.37` | `444.62` (`222.31` + `222.31`) | `130.68` / `129.56` (`126.82` dual) |
| Seq 1M Q8 Write (`MiB/s`) | `371.73` / `364.65` | `413.75` (`206.88` + `207.92`) | `53.04` / `54.92` (`ntfs-3g` SHA-256 write) |
| Seq 128K Q32 Read / Write (`MiB/s`) | `432.69–435.27` R / `200.61–212.30` W | — | `121.91` / `126.89` (Seq 1M Q32 Read) |
| Rand 4K Q32 Read (`IOPS`) | `25,136.2` / `27,091.3` | `53,085.6` (`207.37 MiB/s`) | `1,636.66` / `1,513.62` (`1,622.28` dual) |
| Rand 4K Q1 / Mixed 70R-30W Q8 (`IOPS`) | `6,089–7,081` R / `21,718–23,364` Mix | `45,032.4` (4K Q32 Write) | `1,497.01` / `1,417.77` (4K Q1 Read) |

## 2. Primary finding (`P0`): byte-level SCSI VPD `0x80` / `0x83` identity collision

Standard SCSI INQUIRY correctly differentiates the two populated NVMe SSDs across Vendor/Product
fields, whereas SCSI VPD `0x80` and `0x83` emit byte-identical dock bridge identifiers on both
LUNs inside Windows `StorageDeviceUniqueIdProperty` (offset `0x14`) and Linux `scsi_id` / `udev`.

| SCSI / OS Field | Bay 0 / LUN 0 (`G:`, `Disk 3`, `/dev/sde`) | Bay 1 / LUN 1 (`F:`, `Disk 4`, `/dev/sdf`) | Result |
|---|---|---|---|
| Standard INQUIRY Vendor / Product / Rev | `WDC PC S` / `N530 SDBPNPZ-512` / `1.01` | `PNY CS10` / `30 250GB SSD` / `1.01` | Distinct |
| SCSI VPD `0x80` (raw hex, `sg_vpd`) | `00 80 00 0c 30 31 32 33 34 35 36 37 38 39 37 36` | `00 80 00 0c 30 31 32 33 34 35 36 37 38 39 37 36` | **Identical** (`012345678976`) |
| SCSI VPD `0x83` Desig. 1 (`codeset=2, type=1, assoc=0`) | `00 83 00 38 02 01 00 28` + `"SSK     SSK Storage     1.01012345678976"` | `00 83 00 38 02 01 00 28` + `"SSK     SSK Storage     1.01012345678976"` | **Identical** (`"SSK SSK Storage 1.01012345678976"`) |
| SCSI VPD `0x83` Desig. 2 (`codeset=1, type=3, assoc=0`) | `01 03 00 08 32 03 13 01 c8 93 4f 14` | `01 03 00 08 32 03 13 01 c8 93 4f 14` | **Identical** (NAA `0x32031301c8934f14`) |
| Windows `Get-Disk` & `StorageDeviceUniqueIdProperty` | `SerialNumber=012345678976`, `UniqueId=32031301C8934F14` | `SerialNumber=012345678976`, `UniqueId=32031301C8934F14` | **Collision** (`collision_detected=true`) |
| Linux `scsi_id` / `udevadm` (`eudev 3.2.14`) | `ID_WWN=0x32031301c8934f14`, `ID_SCSI_SERIAL=012345678976` | `ID_WWN=0x32031301c8934f14`, `ID_SCSI_SERIAL=012345678976` | **Collision** (`lsblk SERIAL` blank) |

- **Windows Event Log impact (6 Dec 2026):** `disk` Event ID `158` (KB2983588, Warning) logged at
  `15:57:22`, `16:01:27`, and `19:50:09` flagging duplicate disk identifiers on `Disk 4`;
  `Microsoft-Windows-Ntfs` Event ID `140` (x2) logged at `16:01:18` on `G:`
  (`\Device\HarddiskVolume17`) and `\Device\HarddiskVolume18`
  (`\\?\Volume{1d545bb2-a69c-4e0e-a7d3-f34ef9bc720a}`).
- **Historical PnP state:** Windows also retains `Unknown` swapped-LUN records
  (`7&ECE3E81&0&000001` for WDC, `7&ECE3E81&0&000000` for PNY) alongside legacy
  `USBSTOR\DISK&VEN_SSK&PROD_SSK_STORAGE&REV_1.01\012345678976&0`.
- **Linux `/dev/disk/by-id` single-dock workaround:** Symlinks avoid collision on one dock only via
  model prefix + LUN suffix (`usb-WDC_PC_S_N530_SDBPNPZ-512_012345678976-0:0` and
  `usb-PNY_CS10_30_250GB_SSD_012345678976-0:1`); any Storage Spaces, multipath, imaging, or `udev`
  rule keying on `UniqueId`, `ID_WWN`, or `ID_SCSI_SERIAL` breaks under simultaneous dual-bay use.

## 3. Pass-through capability, TRIM/UNMAP & USB 3.2 Gen 2 telemetry

### NVMe pass-through proof & Windows thermal telemetry gap (`P1`)

The RTL9210 bridge (`VID_0BDA&PID_9210&REV_22C8`, fw `1.01`) **already reads each SSD's true NVMe
serial, IEEE EUI-64, temperatures, and hardware SMART counters** via `CrystalDiskInfo 9.9.1`
(`NVMeRealtek=1`) and Linux `smartctl -d sntrealtek`, while Windows inbox
`Get-StorageReliabilityCounter` reports `0 °C` for both bays.

| Bay / LUN | True NVMe Model & FW | True NVMe Serial | IEEE EUI-64 | Pass-Through Temp (Win / Lin) | Win Inbox API | SMART Audit Delta (Win / Lin) |
|---|---|---|---|---|---|---|
| Bay 0 (`G:` / `sde`) | `WDC PC SN530 SDBPNPZ-512G-1114` (`21113000`) | `210535801800` | `001b44 8b481365a7` | `36–39 °C` (`33 °C` cool) / `30–35 °C` | `0 °C` | `+124,734 R / +55,550 W` / `+5,345 R / +9,322 W` (`0` errors) |
| Bay 1 (`F:` / `sdf`) | `PNY CS1030 250GB SSD` (`H240226a`) | `PNF43243035030300088` | `0c82d5 5030300088` | `40–41 °C` (`s2: 29–35 °C`) / `39–40 °C` | `0 °C` | `+54,720 R / +57,130 W` / `+5,326 R / +9,405 W` (`0` errors) |

> Because the bridge already inspects each SSD's NVMe Identify and SMART Health log internally,
> populating distinct per-LUN VPD `0x80`/`0x83` descriptors and standard SCSI temperature log pages
> is a firmware-only change requiring no hardware revision.

### TRIM / UNMAP capability (`P2`) & USB 3.2 Gen 2 (`10 Gbps`) link telemetry

- **SCSI UNMAP descriptors (`sg_vpd`):** `VPD 0xB2` advertises `LBPU=1` (`LBPWS=0`, `LBPWS10=0`,
  `LBPRZ=0x0`, `ANC_SUP=0`); `VPD 0xB0` advertises `Maximum unmap LBA count = 0x1400000`,
  `Maximum unmap block descriptor count = 0x1`, `Optimal unmap granularity = 0x1`, and
  `Maximum transfer length = 0xffff`.
- **OS TRIM behavior:** Windows reports `TrimEnabled=1` on both bays (`fsutil` `NTFS` and `ReFS`
  `DisableDeleteNotify = 0`), whereas Linux under `usb-storage` BOT reports `lsblk -D`
  `disc-gran=0B`, `disc-max=0B`, `disc-aln=0`, `disc-zero=false` (`P2`).
- **USB `10 Gbps` BOS & host port:** `lsusb -v` confirms `bcdUSB 3.20`, `bcdDevice 22.c8`,
  `MaxPower 896mA`, `SuperSpeedPlus 10Gbps` (`bmSublinkSpeedAttr[0]=0x000a4030` 10Gb/s RX,
  `bmSublinkSpeedAttr[1]=0x000a40b0` 10Gb/s TX), altsetting `0` BOT (`protocol=80`), and
  altsetting `1` UAS (`protocol=98`, `MaxStreams 32`). Windows `EX_V2` (`flags=0xb`,
  `superspeedplus_capable=true`, `superspeedplus_operating=false`) ran at `SuperSpeed (5 Gbps)` on
  AMD xHCI `PCI\VEN_1022&DEV_43EE&SUBSYS_11421B21&REV_00` (`USB\ROOT_HUB30\5&201a262c&0&0`,
  `Port_#0003.Hub_#0001`).

## 4. Actionable engineering questions & pending OpenBridge deliverables

| # | Priority | Observation | Question / Recommendation for SSK Engineering |
|---|---|---|---|
| 1 | `P0` | Firmware `1.01` (`VID_0BDA&PID_9210&REV_22C8`) returns identical VPD `0x80` (`012345678976`) and VPD `0x83` (`SSK SSK Storage 1.01012345678976`, NAA `0x32031301c8934f14`) on both LUNs. | Is this static bridge-ID behavior intentional in fw `1.01`, or is an updated RTL9210 firmware available that fixes dual-LUN identity collision? |
| 2 | `P0` | RTL9210 already reads per-drive NVMe serials and IEEE EUI-64s via pass-through while Standard INQUIRY differentiates Bay 0 and Bay 1 models. | Forward each SSD's native serial & EUI-64 into SCSI VPD `0x80`/`0x83`, or derive unique per-LUN VPD `0x80` (`-0`/`-1`) and distinct NAA values per bay. |
| 3 | `P1` | `Get-StorageReliabilityCounter` returns `0 °C` on Windows while `CrystalDiskInfo` (`NVMeRealtek=1`) and `smartctl -d sntrealtek` read `29–41 °C`. | Can firmware expose standard SCSI Informational Exceptions / Temperature log pages (`0x0D`) so Windows inbox telemetry reads real SSD temperatures? |
| 4 | `P2` | `VPD 0xB2` sets `LBPU=1` (`0xB0` max unmap `0x1400000`) and BOS advertises `SuperSpeedPlus 10Gbps`, while Linux BOT reports `disc-gran=0B`. | Confirm recommended Linux UASP/UNMAP configuration and any firmware notes for `10 Gbps` Gen 2 dual-bay operation. |

**Pending OpenBridge deliverables & references:**
- Send this feedback to SSK Technology and log SSK engineering's official response here.
- Execute planned real-hardware tests: bare-metal Linux xHCI `uas` (`unmap` + IOPS), verified
  `10 Gbps` USB 3.2 Gen 2 host port/cable run, M.2 SATA checks, and offline-clone verification.
- Evidence report: [ssk-dk204-06dec.md](../../evidence/ssk-dk204-06dec.md) | Benchmark suites:
  [dev/ssk_bench.py](../../../dev/ssk_bench.py), [dev/ssk_bench_pro.py](../../../dev/ssk_bench_pro.py),
  [dev/ssk_bench_runner.py](../../../dev/ssk_bench_runner.py), [dev/ssk_linux_pro.py](../../../dev/ssk_linux_pro.py) |
  Partner commitments: [SSK.md](../SSK.md) & [COMMITMENTS.md](../COMMITMENTS.md).
