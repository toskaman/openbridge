# SSK Technology × OpenBridge

> 🇫🇷 [Lire en français](SSK.fr.md)

<p align="center">
  <a href="https://www.ssk.cn/"><img src="../assets/readme/partner-ssk.svg" width="100%" alt="Official hardware partner: SSK Technology, SSK DK204 Dual-Bay M.2 NVMe / SATA Cloner Docking Station for the OpenBridge test bench"></a>
</p>

**[SSK Technology](https://www.ssk.cn/)** (SSK Corporation, Shenzhen) has specialised in storage for over 24 years. SSK
provided OpenBridge with an **SSK DK204 Dual-Bay M.2 NVMe / SATA Cloner Docking Station** (docking station only, no
SSDs included), received on 6 Dec 2026 and kept on the test bench.

| Hardware | Role in OpenBridge |
|---|---|
| **SSK DK204 Dual-Bay M.2 NVMe / SATA Cloner Docking Station** | Test-bench storage: swapping M.2 NVMe and SATA drives (and offline cloning) for the local AI models, datasets and test images used by CI and the benchmarks. |

It is not a connected device, so it does not appear in the device demos; it supports the machines that run them.

## Summary

SSK DK204 dual-bay NVMe/SATA docking station on the OpenBridge bench. Windows UASP and WSL2 `usbip` BOT benchmarks delivered Dec 2026; offline-clone and bare-metal Linux `uas` runs remain planned (see bench status below).

## Status

| Step | Status |
|---|---|
| Partnership confirmed by SSK | Done, 2 Dec 2026 (shipped from France) |
| Docking station received | Done, 6 Dec 2026 (SSK DK204) |
| Dual-bay SCSI VPD & USB identity forensics (Windows & Linux) | Done, 6–7 Dec 2026 (Windows `StorageDeviceUniqueIdProperty` & Linux `sg_vpd` VPD `0x80`/`0x83` collision on `012345678976` / NAA `0x32031301c8934f14`, `disk 158`, `Ntfs 140`, `VPD 0xB2 LBPU=1`, BOS `SuperSpeedPlus 10Gbps` — see [technical feedback](ssk/TECHNICAL_FEEDBACK.md)) |
| Windows UASP Pro benchmarks, SHA-256 endurance & thermal telemetry | Done, 6–7 Dec 2026 (`446.42 / 446.37 MiB/s` single Q8 read, `444.62 MiB/s` dual read, `27,091.3` single / `53,085.6` dual 4K QD32 IOPS, `45.25 GiB` SHA-256 + 4K sector-tag verified across `300s` stress, `39–41 °C` peak, `0` errors & `0` SMART media errors — [evidence](../evidence/ssk-dk204-06dec.md)) |
| Linux `sg_vpd`, BOS, `raw_fio` BOT & hardware SMART audit | Done, 6–7 Dec 2026 (via `usbipd` / `usb-storage` BOT at `5 Gbps`: `130.68 / 129.56 MiB/s` raw Q8 read, `1,636.66 / 1,513.62` 4K Q32 IOPS, `lsblk -D` `disc-gran=0B` vs `VPD 0xB2 LBPU=1`, `smartctl -d sntrealtek` `30–40 °C` & `Data Units` hardware audit, `0` `dmesg`/SMART errors — [evidence](../evidence/ssk-dk204-06dec.md)) |
| Bare-metal Linux xHCI `uas`, verified `10 Gbps` Gen 2, M.2 SATA & offline clone | Planned / next step (not executed yet) |

Windows UASP Pro and Linux (`usbip` BOT) transfer speeds, `45.25 GiB` cryptographic SHA-256 endurance, hardware SMART
`Data Units` audits, thermal telemetry, BOS descriptors, and byte-level dual-bay SCSI VPD `0x80`/`0x83`/`0xB2` identity
forensics have been measured on the real DK204 (see [evidence](../evidence/ssk-dk204-06dec.md)). Bare-metal Linux xHCI
`uas`, verified `10 Gbps` USB 3.2 Gen 2 port/cable runs, M.2 SATA checks, and offline-clone runs have not been executed
yet and are not claimed.

> **22 Dec 2026 bench-state note (`DESKTOP-38SCKI9`):** both installed dock drives currently hold bench data
> (`Disk3` WDC PC SN530 512 GB NVMe, `G:` "M2-500Go", `203.5 GB` free; `Disk4` PNY CS1030 250 GB NVMe, `F:`
> "232Go", `101.8 GB` free), so no clean clone target exists (an offline-clone run would destroy bench data).
> A raw sequential read probe on `PhysicalDrive3` (256 MiB) measured `37 MB/s` today vs `446 MiB/s` UASP on
> 6–7 Dec — suspected USB fallback since dock seating; re-seat on a rear USB 3.x port and remeasure pending.
> An M.2 SATA drive (both bench drives are NVMe) and a bare-metal Linux host remain missing from the rig.

## Pending actions for SSK

- **Message to send to SSK Technology:** send the byte-level Windows & Linux SCSI VPD `0x80`/`0x83` dual-bay identity
  collision (`P0`), Windows `Get-StorageReliabilityCounter = 0 °C` thermal gap (`P1`), Linux BOT `disc-gran=0B` vs
  `VPD 0xB2 LBPU=1` finding (`P2`), and RTL9210 (`VID_0BDA&PID_9210&REV_22C8`, firmware `1.01`) pass-through proof in
  [ssk/TECHNICAL_FEEDBACK.md](ssk/TECHNICAL_FEEDBACK.md), and record SSK engineering's answer.
- **Planned real-hardware deliverables (not executed yet):** bare-metal Linux xHCI `uas` benchmarks, verified `10 Gbps`
  USB 3.2 Gen 2 port/cable run, M.2 SATA drive checks, and offline-clone runs with clean drives, while keeping SSK
  credits and [ssk.cn](https://www.ssk.cn/) links active.

## What OpenBridge committed to

- Credit SSK Technology as a hardware partner, with a link to [ssk.cn](https://www.ssk.cn/), in the README, the hardware
  compatibility report and the project website (checked in CI, see [COMMITMENTS.md](COMMITMENTS.md)).
- Never publish results that were not measured on the real dock.

## Contact

Hardware partnership: [info@lepcpro.fr](mailto:info@lepcpro.fr).
