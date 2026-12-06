# Technical feedback for SSK Technology: DK204 Dual-Bay M.2 NVMe / SATA Cloner Docking Station

> Written for the [SSK Technology](https://www.ssk.cn/) engineering team, from the OpenBridge
> integration work in December 2026 (see [SSK.md](../SSK.md) and the full
> [evidence report](../../evidence/ssk-dk204-06dec.md)). Everything below was observed on one
> SSK DK204 Dual-Bay M.2 NVMe / SATA Cloner Docking Station unit across Windows 10 Pro
> (`DESKTOP-38SCKI9`) and Linux (`6.18.58.1-microsoft-standard-WSL2` via `usbipd-win 5.3.0`) on
> 6 Dec 2026; nothing is generalised to other units or revisions unless stated. Offline-clone runs
> and bare-metal Linux xHCI `uas` benchmarks remain unmeasured / pending and are not claimed here.

## The hardware we tested

- **Dock:** SSK DK204 Dual-Bay M.2 NVMe / SATA Cloner Docking Station (received 6 Dec 2026).
- **Hosts:** Windows 10 Pro (`DESKTOP-38SCKI9`) and Linux (`6.18.58.1-microsoft-standard-WSL2` via `usbipd-win 5.3.0`, `eudev 3.2.14`), observed on 6 Dec 2026.
- **USB descriptors & link speed (`lsusb -v`):** `0bda:9210` (`bcdDevice 22.c8`, `iManufacturer=SSK`, `iProduct=SSK Storage`, `iSerial=012345678976`) negotiated `SuperSpeed (5Gbps)` (`5000M`, `bcdUSB 3.20`; altsetting 0 BOT, altsetting 1 UASP `MaxStreams 32`).
- **USB controller / bridge:** `USB\VID_0BDA&PID_9210&REV_22C8` (Realtek bridge, firmware `1.01`, bound to Windows `UASPStor` driver `uaspstor.inf` `10.0.19041.4474`, instance `USB\VID_0BDA&PID_9210\MSFT30012345678976`).
- **Historical PnP entry also seen:** `USBSTOR\DISK&VEN_SSK&PROD_SSK_STORAGE&REV_1.01\012345678976&0`.
- **Both bays populated simultaneously under the same UASP parent** (`Location: Integrated : Bus 0 : Device 0 : Function 3 : Adapter 2 : Port 0`):
  - **Bay / LUN 0** (`SCSI\DISK&VEN_WDC_PC_S&PROD_N530_SDBPNPZ-512\7&ECE3E81&0&000000`) -> Windows `Disk 3`, drive `G:`, `WDC PC S N530 SDBPNPZ-512` (512 GB, GPT).
  - **Bay / LUN 1** (`SCSI\DISK&VEN_PNY_CS10&PROD_30_250GB_SSD\7&ECE3E81&0&000001`) -> Windows `Disk 4`, drive `F:`, `PNY CS10 30 250GB SSD` (250 GB, GPT).

## Observed problem: identical `SerialNumber` and `UniqueId` across both bays

- Windows `Get-Disk` and `Get-PhysicalDisk` report `SerialNumber = 012345678976` and `UniqueId = 32031301C8934F14` identically for both `Disk 3` (`G:`) and `Disk 4` (`F:`).
- Windows System Event Log on `2026-12-06`:
  - `disk` Event ID `158` (Warning) at `15:57:22`, `16:01:27`, and `19:50:09` reporting identical disk identifiers on `Disk 4` versus another disk (Microsoft KB2983588).
  - `Microsoft-Windows-Ntfs` Event ID `140` (Warning, x2) at `16:01:18` on `G:` (`\Device\HarddiskVolume17`) and `\Device\HarddiskVolume18` (`\\?\Volume{1d545bb2-a69c-4e0e-a7d3-f34ef9bc720a}`): transaction log flush failure ("A device which does not exist was specified", referencing `WDC PC S` / `N530 SDBPNPZ-512` / version `1.01` / serial `012345678976` / `USB`).
- Historical PnP records also retain `Unknown` swapped-LUN entries (`7&ECE3E81&0&000001` for WDC and `7&ECE3E81&0&000000` for PNY).
- **Impact:** Storage tooling, audit/inventory scripts, Storage Spaces, and backup/imaging software cannot distinguish the two drives by `SerialNumber` or `UniqueId`, and diagnose the collision as two conflicting USB enclosures requiring one drive to be physically unplugged — breaking simultaneous dual-bay USB usage.

## Linux `/dev/disk/by-id`, `udevadm`, & `scsi_id` findings (`eudev 3.2.14`)

- `/dev/disk/by-id/` avoids filename collision on a single dock only via the `-0:0` / `-0:1` LUN suffix and model prefix:
  - `usb-WDC_PC_S_N530_SDBPNPZ-512_012345678976-0:0`
  - `usb-PNY_CS10_30_250GB_SSD_012345678976-0:1`
- Underneath, `lsblk` `SERIAL` is blank on both drives, `udevadm` `ID_SERIAL_SHORT` is `012345678976` on both, and `scsi_id` exposes **identical** `ID_WWN=0x32031301c8934f14`, `ID_SERIAL=332031301c8934f14`, and `ID_SCSI_SERIAL=012345678976` for both bays.
- Standard SCSI Inquiry splits the NVMe model strings across the 8+16 character Vendor/Product fields (`"WDC PC S"` + `"N530 SDBPNPZ-512"`, `"PNY CS10"` + `"30 250GB SSD"`).

## Controller pass-through proof & Windows telemetry gap

- Both `CrystalDiskInfo 9.9.1` (`NVMeRealtek=1`) on Windows and Linux `smartctl -d sntrealtek` (auto-detected) successfully read each SSD's true NVMe identity and thermal telemetry directly through the Realtek bridge:
  - **Bay / LUN 0 (WDC):** NVMe serial `210535801800`, IEEE EUI-64 `001b44 8b481365a7`.
  - **Bay / LUN 1 (PNY):** NVMe serial `PNF43243035030300088`, IEEE EUI-64 `0c82d5 5030300088`.
  - **NVMe temperatures:** `29–41 °C` on Windows, `31–40 °C` on Linux.
- By contrast, Windows `Get-StorageReliabilityCounter` reports `0 °C` for both bays, and standard SCSI VPD `0x80` / `0x83` continues to expose the dock's static bridge IDs — demonstrating that the bridge already has access to each drive's real NVMe identity and SMART data internally.

## Measured throughput & thermal stability summary

Full run data and commands are recorded in [ssk-dk204-06dec.md](../../evidence/ssk-dk204-06dec.md) (harness: [dev/ssk_bench.py](../../../dev/ssk_bench.py)):

- **Windows 10 Pro (UASP, 5 Gbps):** single-bay sequential read up to `413.87 MiB/s` (`G:`) and `402.02 MiB/s` (`F:`); simultaneous dual-bay peak `433.90 MiB/s` write / `446.79 MiB/s` read; 120s sustained stress completed with `0` I/O errors and `0` Windows Event Log errors (`35 °C` / `41 °C` peak NVMe temperatures).
- **Linux (`6.18.58.1-microsoft-standard-WSL2`, `usbip` BOT fallback at 5 Gbps):** raw sequential read `134.21 MiB/s` (`sde`) and `133.47 MiB/s` (`sdf`), `0` `dmesg` errors (`33 °C` / `40 °C` peak via `smartctl -d sntrealtek`).

## Questions and suggestions for SSK engineering

| # | What we saw | Impact | Question / Suggestion |
|---|---|---|---|
| 1 | Firmware `1.01` on `USB\VID_0BDA&PID_9210&REV_22C8` exposes the same `SerialNumber` (`012345678976`) and `UniqueId` (`32031301C8934F14`) on both LUN 0 (`Disk 3`, `G:`) and LUN 1 (`Disk 4`, `F:`), producing Windows `disk` Event ID `158` (KB2983588) and `Microsoft-Windows-Ntfs` Event ID `140` warnings. | Storage tooling, audit/inventory scripts, Storage Spaces, and backup/imaging software cannot tell the two bays apart and flag a conflicting-enclosure error requiring one drive to be unplugged, breaking simultaneous dual-bay USB usage. | Confirm whether firmware `1.01` (`VID_0BDA&PID_9210&REV_22C8`) exposes the dock's static USB serial / `UniqueId` on both LUNs by design, or whether an updated firmware exists. SSK's answer will be recorded here. |
| 2 | Both populated SSDs (`WDC PC S N530 SDBPNPZ-512` and `PNY CS10 30 250GB SSD`) inherit the dock's shared identifiers rather than distinct per-drive or per-bay identifiers; historical PnP records also retain `Unknown` swapped-LUN entries (`7&ECE3E81&0&000001` for WDC and `7&ECE3E81&0&000000` for PNY). | Host OS enumeration and storage software cannot reliably bind persistent identity to each installed drive or bay. | Pass through each installed SSD's own NVMe/SATA serial number and EUI-64 via SCSI VPD Page `0x80` (Unit Serial Number) and Page `0x83` (Device Identification / `UniqueId`), or synthesize distinct per-LUN / per-bay identifiers (`-0` / `-1` or distinct NAA/EUI values per bay). |
| 3 | Linux `/dev/disk/by-id`, `udevadm`, `scsi_id`, `smartctl -d sntrealtek`, and `usb-storage` BOT checks are now verified via `usbipd-win 5.3.0`: `/dev/disk/by-id` avoids collision only via `-0:0`/`-0:1` + model prefix while `scsi_id` still returns identical `ID_WWN=0x32031301c8934f14` and `ID_SCSI_SERIAL=012345678976` across both bays. | Any Linux tool or multipath/udev rule keying on `ID_WWN` / `ID_SCSI_SERIAL` sees the same collision as Windows; `usbip` also falls back to BOT instead of UASP. | Confirm whether an updated firmware fixes SCSI VPD `0x80`/`0x83` per-bay identity on both Windows and Linux; bare-metal Linux xHCI `uas` and `10 Gbps` USB 3.2 Gen 2 link verification remain next. |

## Pending OpenBridge actions and deliverables

- Send this feedback to SSK Technology and record their engineering response in this document.
- Run bare-metal Linux xHCI `uas` benchmarks, `10 Gbps` USB 3.2 Gen 2 link verification, and M.2 SATA drive checks.
- Run offline-clone tests with clean drives.
- Keep SSK Technology partner credit and links to [ssk.cn](https://www.ssk.cn/) active per [SSK.md](../SSK.md) and [COMMITMENTS.md](../COMMITMENTS.md).
