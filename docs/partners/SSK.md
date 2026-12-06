# SSK Technology × OpenBridge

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

## Status

| Step | Status |
|---|---|
| Partnership confirmed by SSK | Done, 2 Dec 2026 (shipped from France) |
| Docking station received | Done, 6 Dec 2026 (SSK DK204) |
| Dual-bay USB identity check (Windows & Linux) | Done, 6 Dec 2026 (Windows `SerialNumber=012345678976` / `UniqueId=32031301C8934F14` collision + `disk 158`; Linux `/dev/disk/by-id` `-0:0`/`-0:1` vs identical `scsi_id` `ID_WWN=0x32031301c8934f14` & `ID_SCSI_SERIAL=012345678976` — see [technical feedback](ssk/TECHNICAL_FEEDBACK.md)) |
| Windows UASP benchmarks & thermal telemetry | Done, 6 Dec 2026 (`413.87 / 402.02 MiB/s` single read, `446.79 MiB/s` dual-bay read, `35 °C / 41 °C` peak, `0` errors in 120s stress — [evidence](../evidence/ssk-dk204-06dec.md)) |
| Linux identity & USB-BOT benchmarks | Done, 6 Dec 2026 (via `usbipd` / `vhci_hcd` BOT fallback at `5 Gbps`: `134.21 / 133.47 MiB/s` raw read, `smartctl -d sntrealtek` `33 °C / 40 °C` peak, `0` errors — [evidence](../evidence/ssk-dk204-06dec.md); bare-metal Linux xHCI `uas` pending) |
| Offline-clone, 10 Gbps Gen 2 & SATA runs | Planned / next step (not executed yet) |

Windows UASP and Linux (`usbip` BOT) transfer speeds, thermal telemetry, and dual-bay USB identity checks have been measured on the real DK204 (see [evidence](../evidence/ssk-dk204-06dec.md)). Offline-clone runs, bare-metal Linux xHCI `uas`, `10 Gbps` Gen 2, and M.2 SATA checks have not been executed yet and are not claimed.

## Pending actions for SSK

- **Message to send to SSK Technology:** send the Windows & Linux dual-bay USB `SerialNumber` / `UniqueId` / `scsi_id` collision feedback and controller pass-through findings in [ssk/TECHNICAL_FEEDBACK.md](ssk/TECHNICAL_FEEDBACK.md) (`VID_0BDA&PID_9210`, firmware `1.01`) and record SSK engineering's answer.
- **Planned real-hardware deliverables (not executed yet):** offline-clone runs with clean drives, bare-metal Linux xHCI `uas` benchmarks, `10 Gbps` USB 3.2 Gen 2 link verification, and M.2 SATA checks, while keeping SSK credits and [ssk.cn](https://www.ssk.cn/) links active.

## What OpenBridge committed to

- Credit SSK Technology as a hardware partner, with a link to [ssk.cn](https://www.ssk.cn/), in the README, the hardware
  compatibility report and the project website (checked in CI, see [COMMITMENTS.md](COMMITMENTS.md)).
- Never publish results that were not measured on the real dock.

## Contact

Hardware partnership: [info@lepcpro.fr](mailto:info@lepcpro.fr).
