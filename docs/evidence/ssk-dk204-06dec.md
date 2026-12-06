# SSK DK204 Dual-Bay M.2 NVMe / SATA Docking Station: Windows UASP & Linux benchmarks, thermal telemetry, and USB identity check (2026-12-06)

Dock: **SSK DK204 Dual-Bay M.2 NVMe / SATA Cloner Docking Station** (received 6 Dec 2026, [SSK Technology](https://www.ssk.cn/)).
USB bridge: `USB\VID_0BDA&PID_9210` (`bcdDevice 22.c8` / `REV_22C8`, `iManufacturer: SSK`, `iProduct: SSK Storage`, `iSerial: 012345678976`, firmware `1.01`). Negotiated link speed via `lsusb -v`: `SuperSpeed (5Gbps)` (`5000M`, `bcdUSB 3.20`; descriptor offers BOT `bInterfaceProtocol 80` on altsetting 0 and UASP `bInterfaceProtocol 98` `MaxStreams 32` on altsetting 1).
Populated drives (both bays populated with NVMe SSDs):
- Bay / LUN 0 (`7&ECE3E81&0&000000`, Windows `Disk 3` / `G:`, Linux `/dev/sde`): `WDC PC SN530 SDBPNPZ-512G-1114` (fw `21113000`, true NVMe serial `210535801800`, IEEE EUI-64 `001b44 8b481365a7`, 512.1 GB, NTFS `G:`).
- Bay / LUN 1 (`7&ECE3E81&0&000001`, Windows `Disk 4` / `F:`, Linux `/dev/sdf`): `PNY CS1030 250GB SSD` (fw `H240226a`, true NVMe serial `PNF43243035030300088`, IEEE EUI-64 `0c82d5 5030300088`, 250.0 GB, NTFS `F:`).

Host: Windows 10 Pro `10.0.19045` (`DESKTOP-38SCKI9`), Linux kernel `6.18.58.1-microsoft-standard-WSL2` attached via `usbipd-win 5.3.0` (`vhci_hcd`) with Alpine `eudev 3.2.14`, `smartmontools 7.5`, `fio 3.41`, `ntfs-3g 2026.2.25`.

## 1. Windows 10 UASP Benchmarks & Thermal Telemetry

Command: `python -m dev.ssk_bench --drives G,F --seq-mib 1024 --rand-mib 512 --rand-ops 2000 --stress-s 120 --cooldown-s 30` ([dev/ssk_bench.py](../../dev/ssk_bench.py)).
Method: non-destructive Win32 unbuffered I/O (`FILE_FLAG_NO_BUFFERING | FILE_FLAG_WRITE_THROUGH` via `VirtualAlloc` 4K-aligned incompressible buffers inside temporary `<DRIVE>:\_ob_ssk_bench`, removed on completion).

| Workload | Bay / Drive | Result |
|---|---|---|
| Single-bay seq write (`1024 MiB`) | `G:` (`WDC PC SN530`, `F:` idle) | `391.04 MiB/s` (`2.6187 s`) |
| Single-bay seq read (`1024 MiB`) | `G:` (`WDC PC SN530`, `F:` idle) | `413.87 MiB/s` (`2.4742 s`) |
| Single-bay 4K rand read (`2000` ops, Q1T1 over `512 MiB`) | `G:` (`WDC PC SN530`, `F:` idle) | `7,005.52 IOPS` (`27.37 MiB/s`, `p50 0.1350 ms`, `p95 0.1786 ms`, `max 2.3474 ms`) |
| Single-bay 4K rand write (`2000` ops, Q1T1 over `512 MiB`) | `G:` (`WDC PC SN530`, `F:` idle) | `8,951.79 IOPS` (`34.97 MiB/s`, `p50 0.1066 ms`, `p95 0.1332 ms`, `max 1.0987 ms`) |
| Single-bay seq write (`1024 MiB`) | `F:` (`PNY CS1030`, `G:` idle) | `390.31 MiB/s` (`2.6236 s`) |
| Single-bay seq read (`1024 MiB`) | `F:` (`PNY CS1030`, `G:` idle) | `402.02 MiB/s` (`2.5471 s`) |
| Single-bay 4K rand read (`2000` ops, Q1T1 over `512 MiB`) | `F:` (`PNY CS1030`, `G:` idle) | `8,369.23 IOPS` (`32.69 MiB/s`, `p50 0.1092 ms`, `p95 0.1633 ms`, `max 0.3174 ms`) |
| Single-bay 4K rand write (`2000` ops, Q1T1 over `512 MiB`) | `F:` (`PNY CS1030`, `G:` idle) | `9,623.91 IOPS` (`37.59 MiB/s`, `p50 0.1004 ms`, `p95 0.1172 ms`, `max 0.2683 ms`) |
| Dual-bay concurrent seq write (`multiprocessing.Barrier(2)`, `1024 MiB`/bay) | `G:` + `F:` | `216.96 MiB/s` + `216.94 MiB/s` = `433.90 MiB/s` aggregate (`5.0141 s` wall, `408.45 MiB/s` wall aggregate, `0` errors) |
| Dual-bay concurrent seq read (`multiprocessing.Barrier(2)`, `1024 MiB`/bay) | `G:` + `F:` | `223.97 MiB/s` + `222.82 MiB/s` = `446.79 MiB/s` aggregate (`4.7707 s` wall, `429.29 MiB/s` wall aggregate, `0` errors) — saturates `SuperSpeed 5Gbps` link cleanly |
| Sustained 120s dual-bay concurrent stress (`512 MiB` alternating W/R loops + 30s cooldown) | `G:` (`WDC PC SN530`) | `30` completed passes (`15.0 GiB` W + `15.0 GiB` R), avg write `245.92 MiB/s`, avg read `281.07 MiB/s`, `0` errors |
| Sustained 120s dual-bay concurrent stress (`512 MiB` alternating W/R loops + 30s cooldown) | `F:` (`PNY CS1030`) | `29` completed passes (`14.5 GiB` W + `14.5 GiB` R), avg write `227.15 MiB/s`, avg read `269.58 MiB/s`, `0` errors |
| Windows System Event Log (`disk`, `Microsoft-Windows-Ntfs`, `UASPStor`) | Full run | `0` errors, `0` warnings |

Thermal telemetry (`CrystalDiskInfo 9.9.1` Realtek NVMe pass-through `NVMeRealtek=1` vs Windows `Get-StorageReliabilityCounter`):

| Telemetry Source / Drive | Result |
|---|---|
| Windows `Get-StorageReliabilityCounter` (both bays) | Returned `Temperature=0, TemperatureMax=0` for both bays |
| CrystalDiskInfo `G:` (`WDC PC SN530`, serial `210535801800`) | `29 °C` idle -> `33 °C` post-single -> `34 °C` (`32.5–92.5s`) -> `35 °C` peak (`124s` stress end) -> `33 °C` post-30s cooldown (`156.9s`) |
| CrystalDiskInfo `F:` (`PNY CS1030`, serial `PNF43243035030300088`) | `32 °C` idle (`Sensor 2: 25 °C`) -> `38 °C` post-single -> `40 °C` (`32.5–124s`, `Sensor 2: 27 -> 31 °C`) -> `41 °C` peak (`156.9s` post-cooldown, `Sensor 1: 41 °C`, `Sensor 2: 33 °C`) |

## 2. Linux Enumeration (`/dev/disk/by-id`, `udev`, `smartctl`) & USB-BOT Benchmarks

Condition disclosure: the dock was attached to Linux `6.18.58.1-microsoft-standard-WSL2` via `usbipd-win 5.3.0` (`vhci_hcd.0`). Because `vhci_hcd.0` does not support USB 3.0 streams (`usb 2-1: USB controller vhci_hcd.0 does not support streams, which are required by the UAS driver`), Linux bound `usb-storage` (BOT, altsetting 0, `5000M`) instead of `uas` (altsetting 1).

### USB identity, `udev`, and `smartctl` enumeration

| Check | Result |
|---|---|
| `/dev/disk/by-id/` symlinks | Distinct symlinks created on a single dock because `usb_id` appends `-0:0` / `-0:1` and prefixes the SCSI model: `usb-WDC_PC_S_N530_SDBPNPZ-512_012345678976-0:0 -> ../../sde` and `usb-PNY_CS10_30_250GB_SSD_012345678976-0:1 -> ../../sdf` |
| `udevadm`, `lsblk`, `/usr/lib/udev/scsi_id` | Report **identical** `ID_WWN=0x32031301c8934f14`, `ID_SERIAL=332031301c8934f14`, and `ID_SCSI_SERIAL=012345678976` across BOTH `/dev/sde` and `/dev/sdf` (`udevadm` `ID_SERIAL_SHORT=012345678976`; `lsblk` `SERIAL` blank) |
| SCSI Inquiry 8+16 char split (`lsblk`/`udev`) | `WDC PC S` + `N530 SDBPNPZ-512`; `PNY CS10` + `30 250GB SSD` |
| `smartctl -i` / `smartctl -a -d sntrealtek` (auto-detected) | Successfully read each SSD's true NVMe serial (`210535801800` / `PNF43243035030300088`), IEEE EUI-64 (`001b44 8b481365a7` / `0c82d5 5030300088`), health `PASSED`, and live NVMe temperatures |

### Linux `fio` benchmarks & thermal telemetry (over `usbip` + `usb-storage` BOT)

| Check | Result |
|---|---|
| Raw block RO `fio` (`--readonly --direct=1 --ioengine=libaio`) `/dev/sde` single-bay | `134.21 MiB/s` seq read (`512 MiB`, `iodepth=4`, `p95 26.35 ms`); `1,369.86 IOPS` 4K randread (`5.35 MiB/s`, `iodepth=1`, `p95 0.9298 ms`) |
| Raw block RO `fio` (`--readonly --direct=1 --ioengine=libaio`) `/dev/sdf` single-bay | `133.47 MiB/s` seq read (`512 MiB`, `iodepth=4`, `p95 27.92 ms`); `1,495.89 IOPS` 4K randread (`5.84 MiB/s`, `iodepth=1`, `p95 0.8069 ms`) |
| Raw block RO `fio` simultaneous dual-bay read | `60.26 + 60.25 = 120.51 MiB/s` aggregate |
| Mounted `ntfs-3g` (`direct=1`) dual-bay concurrent `512 MiB` seq write | `77.31 + 98.77 = 176.08 MiB/s` (`0` errors) |
| Mounted `ntfs-3g` (`direct=1`) single-bay seq write | `524.05 MiB/s` (`sde`) and `295.61 MiB/s` (`sdf`) — FUSE write-buffering inflates short burst writes on `ntfs-3g` vs uncached raw USB-BOT |
| Mounted `ntfs-3g` (`direct=1`) 60s dual-bay concurrent `rwmixread=50` stress | `sde`: `59.68 MiB/s` R / `61.35 MiB/s` W; `sdf`: `58.73 MiB/s` R / `61.22 MiB/s` W (`~241 MiB/s` combined, `0` errors) |
| Mounted `ntfs-3g` read caching caveat | `ntfs-3g` single/dual read results (`930.91–1832.13 MiB/s`) reflect Linux/FUSE read-ahead page caching because `ntfs-3g` was mounted without `-o direct_io`, and are **not** counted as raw USB throughput (use the uncached `raw_block` `134 MiB/s` figures above) |
| Linux thermal telemetry (`smartctl -a -d sntrealtek`) `/dev/sde` (WDC SN530) | `31 °C` baseline -> `33 °C` stress/cooldown |
| Linux thermal telemetry (`smartctl -a -d sntrealtek`) `/dev/sdf` (PNY CS1030) | `33 °C` baseline (`Sensor 2: 27 °C`) -> `40 °C` peak (`Sensor 1: 40 °C`, `Sensor 2: 28 °C`) -> `39 °C` (`Sensor 2: 29 °C`) post-20s cooldown |
| `dmesg` | Zero SCSI/USB I/O errors or resets during the run |

## 3. Scope and unmeasured items

- Bare-metal Linux xHCI `uas` throughput (without `usbip` `vhci_hcd` BOT fallback): not yet run.
- USB 3.2 Gen 2 (`10 Gbps`) negotiation check (unit negotiated `SuperSpeed 5Gbps` on this host port/cable): not yet isolated (cable vs host port vs dock).
- Offline hardware clone runs and SATA M.2 drives: planned / not executed yet.
- Related artifacts: [dev/ssk_bench.py](../../dev/ssk_bench.py), [SSK.md](../partners/SSK.md), [TECHNICAL_FEEDBACK.md](../partners/ssk/TECHNICAL_FEEDBACK.md).
