# SSK DK204 Dual-Bay M.2 NVMe / SATA Docking Station — Hardware Validation Report

- **Device Under Test:** SSK DK204 Dual-Bay M.2 NVMe / SATA Cloner Docking Station (received `2026-12-06`, [SSK Technology](https://www.ssk.cn/))
- **Validation Runs:** Baseline Q1 (`2026-12-06`); Extended Pro Queue-Depth, Forensic & 300s Endurance Suite (`2026-12-07`, `00:04:10`–`00:11:19 UTC` Windows; `00:22 UTC` Linux)
- **Host Environment:** Windows 10 Pro `10.0.19045` (`DESKTOP-38SCKI9`), `CrystalDiskInfo 9.9.1` (`NVMeRealtek=1`); Linux `6.18.58.1-microsoft-standard-WSL2` (`x86_64`, Alpine `musl`) via `usbipd-win 5.3.0` (`vhci_hcd.0`), `eudev 3.2.14 / 3.2.15`, `smartmontools 7.5`, `fio 3.41`, `ntfs-3g 2026.2.25`

## 1. Executive Summary & Headline KPIs

Over a negotiated `SuperSpeed (5 Gbps)` link, the SSK DK204 saturates USB 3.x bandwidth cleanly under Windows 10 Pro (`UASPStor`, 32 streams) with zero cryptographic mismatches, zero OS Event Log errors, and zero NVMe SMART media errors across `45.25 GiB` of SHA-256 verified I/O. Under Linux WSL2 + `usbip` (`vhci_hcd.0` forces `usb-storage` BOT fallback), random 4K QD32 throughput drops ~16.6x single-bay and ~32.7x dual-bay due to BOT command serialization. Bridge firmware `1.01` (`bcdDevice 22.c8`) exposes identical SCSI `VPD 0x80` serial and `VPD 0x83` NAA/T10 identifiers on both bays, triggering cross-OS disk-identity collisions.

| Metric | Windows 10 Pro (`UASPStor` 5 Gbps) | Linux `6.18.58.1` (`usbip` `usb-storage` BOT 5 Gbps) |
|---|---|---|
| Single-Bay `SEQ1M Q8` Read | `446.42 MiB/s` (`G:`) / `446.37 MiB/s` (`F:`) | `130.68 MiB/s` (`sde`) / `129.56 MiB/s` (`sdf`) |
| Single-Bay `SEQ1M Q8` Write | `371.73 MiB/s` (`G:`) / `364.65 MiB/s` (`F:`) | Raw `--readonly`; `53.04`–`54.92 MiB/s` (`ntfs-3g`) |
| Dual-Bay Peak `SEQ1M Q8` Read | `444.62 MiB/s` (`222.31` + `222.31 MiB/s`) | `126.82 MiB/s` (`63.45` + `63.37 MiB/s`) |
| Dual-Bay Peak `SEQ1M Q8` Write | `413.75 MiB/s` (`206.88` + `207.92 MiB/s`) | `233.61 MiB/s` (`ntfs-3g` stress: `111.83` + `121.78`) |
| Random 4K `QD32` Read (Single / Dual) | `27,091.3` (`F:`) / `25,136.2` (`G:`) / `53,085.6 IOPS` dual | `1,636.66` (`sde`) / `1,513.62` (`sdf`) / `1,622.28 IOPS` dual |
| Random 4K `QD32` Write (Single / Dual) | `24,980.5` (`G:`) / `23,846.9` (`F:`) / `45,032.4 IOPS` dual | Raw `--readonly` enforced |
| Mixed `70R/30W` 4K `Q8` (Single) | `23,363.7 IOPS` (`F:`, `91.26 MiB/s`) / `21,718.2` (`G:`) | N/A |
| SHA-256 Verified & Error Count | `45.25 GiB` (`0` mismatches, `0` Event Log / SMART errors) | `512 MiB` written (`0` mismatches, `0` `dmesg` / SMART errors) |
| Thermal Plateau (Stress Peak) | `39 °C` (`G:` WDC) / `41 °C` (`F:` PNY, S2 `35 °C`) | `34 °C` (`35 °C` peak `sde`) / `40 °C` (`sdf`, S2 `29 °C`) |

## 2. Test Topology & USB 3.2 Gen 2 Hardware Capability Proof

Both Windows xHCI IOCTL probes and Linux `lsusb -v` BOS descriptors prove the RTL9210-class bridge advertises full `USB 3.2 Gen 2 (10 Gbps)` SuperSpeedPlus and `UAS (MaxStreams 32)` capability, while this host port/cable negotiated `SuperSpeed (5 Gbps)`.

- **Host xHCI Controller:** `AMD USB 3.10 eXtensible - 1.10 (Microsoft)` (`PCI\VEN_1022&DEV_43EE&SUBSYS_11421B21&REV_00\4&5f22ecf&0&000A`), Root Hub `USB\ROOT_HUB30\5&201a262c&0&0`, `Port_#0003.Hub_#0001` (Port `3`).
- **USB Bridge Identity:** `0BDA:9210` (`USB\VID_0BDA&PID_9210\MSFT30012345678976`), `bcdUSB 3.20`, `bcdDevice 22.c8` (`0x22C8`), fw `1.01`, `iManufacturer: SSK`, `iProduct: SSK Storage`, `iSerial: 012345678976`, `MaxPower 896mA`.
- **Windows `IOCTL_USB_GET_NODE_CONNECTION_INFORMATION_EX_V2`:** `supported_protocols_mask=4`, `flags=0xb`, `superspeed_operating=True`, `superspeed_capable=True`, `superspeedplus_capable=True`, `superspeedplus_operating=False` (`SuperSpeed (5 Gbps)`).
- **Linux `lsusb -v` BOS & AltSettings:** Advertises `USB 2.0 Extension`, `SuperSpeed`, and `SuperSpeedPlus 10Gbps` (`Sublink Speed Attribute count 2`, `bmSublinkSpeedAttr[0]=0x000a4030` `10Gb/s Symmetric RX`, `bmSublinkSpeedAttr[1]=0x000a40b0` `10Gb/s Symmetric TX`); `AltSetting 0` (`BOT`, protocol `80`, `MaxStreams 0`) vs `AltSetting 1` (`UAS`, protocol `98`, `MaxStreams 32`).

> **IOCTL Note:** Legacy `IOCTL_USB_GET_NODE_CONNECTION_INFORMATION_EX.Speed` reports `HighSpeed (480M)` on this hub; `EX_V2` flags (`0xb`) govern and confirm active `SuperSpeed (5 Gbps)` negotiation.

| Bay / LUN | OS Mapping | Populated NVMe SSD | Firmware | True NVMe Serial | IEEE EUI-64 | Capacity / FS |
|---|---|---|---|---|---|---|
| Bay 0 / LUN 0 (`7&ECE3E81&0&000000`) | Win `Disk 3` (`G:`) / Linux `/dev/sde` (`/dev/sde3`) | `WDC PC SN530 SDBPNPZ-512G-1114` | `21113000` | `210535801800` | `001b44 8b481365a7` | `512.1 GB` / NTFS |
| Bay 1 / LUN 1 (`7&ECE3E81&0&000001`) | Win `Disk 4` (`F:`) / Linux `/dev/sdf` (`/dev/sdf3`) | `PNY CS1030 250GB SSD` | `H240226a` | `PNF43243035030300088` | `0c82d5 5030300088` | `250.0 GB` / NTFS |

## 3. Byte-Level SCSI VPD (`0x80`/`0x83`/`0xB0`/`0xB2`), Windows IOCTL & TRIM/UNMAP Forensics

Standard INQUIRY separates the two drives via an 8+16 vendor/product split, but bridge firmware `1.01` injects identical `VPD 0x80` and `VPD 0x83` pages across both LUNs (`vpd83_collision.collision_detected=true`). Supported VPD pages (`0x00`): `0x00`, `0x80`, `0x83`, `0xB0`, `0xB1`, `0xB2`.

| Descriptor / Probe | Bay 0 (`G:` / `/dev/sde`) | Bay 1 (`F:` / `/dev/sdf`) | Collision / Status |
|---|---|---|---|
| Standard INQUIRY (8+16 split) | `WDC PC S` + `N530 SDBPNPZ-512`, rev `1.01` | `PNY CS10` + `30 250GB SSD`, rev `1.01` | Distinct per bay (`BusType=USB (7)`, `CommandQueueing=True`) |
| `VPD 0x80` Unit Serial | `00 80 00 0c 30 31 32 33 34 35 36 37 38 39 37 36` (`012345678976`) | Identical (`012345678976`) | **Collision** — shared bridge serial on both LUNs |
| `VPD 0x83` T10 (`cs=2, t=1`) | `00 83 00 38 02 01 00 28 ...` -> `"SSK     SSK Storage     1.01012345678976"` | Identical (`"SSK     SSK Storage     1.01012345678976"`) | **Collision** — ignores per-bay NVMe identity |
| `VPD 0x83` NAA (`cs=1, t=3`) | `01 03 00 08 32 03 13 01 c8 93 4f 14` (`0x32031301c8934f14`) | Identical (`0x32031301c8934f14`) | **Collision** — Win `UniqueId=32031301C8934F14` on Disk 3 & 4 |
| Linux `udev` / `scsi_id` | `ID_WWN=0x32031301c8934f14`, `ID_SCSI_SERIAL=012345678976`, `ID_SERIAL_SHORT=012345678976` | Identical (`ID_SERIAL=332031301c8934f14`, `lsblk SERIAL` blank) | **Collision** across `scsi_id` / WWN-keyed tools |
| Linux `/dev/disk/by-id/` | `usb-WDC_PC_S_N530_SDBPNPZ-512_012345678976-0:0 -> ../../sde` | `usb-PNY_CS10_30_250GB_SSD_012345678976-0:1 -> ../../sdf` | Distinct only via `usb_id` model prefix + `-0:0`/`-0:1` LUN suffix |
| `smartctl -a -d sntrealtek` | True serial `210535801800`, EUI-64 `001b44 8b481365a7` | True serial `PNF43243035030300088`, EUI-64 `0c82d5 5030300088` | **No collision** — Realtek NVMe pass-through reads true SSD |

- **Cross-OS Collision Impact:** Duplicate `VPD 0x83` NAA (`0x32031301c8934f14`) and `VPD 0x80` serial (`012345678976`) across LUN 0/1 directly cause Windows `disk 158` (duplicate disk identifier) and `Ntfs 140` hazards, plus Linux `scsi_id` (`ID_WWN`, `ID_SCSI_SERIAL`, `ID_SERIAL_SHORT`) collisions.
- **TRIM / UNMAP (`VPD 0xB0` & `0xB2`):** Bridge exposes `VPD 0xB2` `LBPU=1` (`LBPWS=0`, `LBPWS10=0`, `LBPRZ=0x0`, `ANC_SUP=0`) and `VPD 0xB0` `Max unmap LBA = 0x1400000`, `Max unmap block descriptor count = 0x1`, `Optimal unmap granularity = 0x1`, `Max/Optimal transfer length = 0xffff`.
- **OS Discard Behavior:** Windows `UASPStor` reports `TrimEnabled=1` (`True`) on both bays with `fsutil` `NTFS DisableDeleteNotify = 0` and `ReFS DisableDeleteNotify = 0`. Linux `usb-storage` BOT `lsblk -D` reports `disc-aln=0`, `disc-gran=0B`, `disc-max=0B`, `disc-zero=false`.

## 4. Windows 10 Pro (`UASPStor`) Queue-Depth Matrix

Executed via [dev/ssk_bench.py](../../dev/ssk_bench.py) (`2026-12-06` Q1 baseline), [dev/ssk_bench_pro.py](../../dev/ssk_bench_pro.py), and [dev/ssk_bench_runner.py](../../dev/ssk_bench_runner.py) (`2026-12-07` async overlapped matrix) using Win32 unbuffered I/O (`FILE_FLAG_NO_BUFFERING | FILE_FLAG_WRITE_THROUGH`, 4K-aligned `VirtualAlloc` incompressible buffers; `seq_mib=1024`, `rand_mib=512`, `rand_q1_ops=4000`, `rand_q32_ops=8000`, `mixed_ops=6000`).

### Single-Bay Matrix (`G:` WDC SN530 & `F:` PNY CS1030)

| Workload | Drive | MiB/s | IOPS | `p50` (ms) | `p95` (ms) | `p99` (ms) | `max` (ms) |
|---|---|---|---|---|---|---|---|
| `SEQ1M Q1` Read / Write (Baseline `2026-12-06`) | `G:` | `413.87` / `391.04` | — | — | — | — | — |
| `SEQ1M Q1` Read / Write (Baseline `2026-12-06`) | `F:` | `402.02` / `390.31` | — | — | — | — | — |
| `RND4K Q1` Read / Write (Baseline `2k` ops) | `G:` | `27.37` / `34.97` | `7,005.52` / `8,951.79` | `0.135` / `0.107` | `0.179` / `0.133` | — | `2.347` / `1.099` |
| `RND4K Q1` Read / Write (Baseline `2k` ops) | `F:` | `32.69` / `37.59` | `8,369.23` / `9,623.91` | `0.109` / `0.100` | `0.163` / `0.117` | — | `0.317` / `0.268` |
| `SEQ1M Q8` Read / Write (Overlapped) | `G:` | `446.42` / `371.73` | `446.4` / `371.7` | `17.899` / `20.684` | `19.032` / `25.006` | `20.070` / `31.439` | `24.868` / `36.144` |
| `SEQ128K Q32` Read / Write (Overlapped) | `G:` | `432.69` / `212.30` | `3,461.5` / `1,698.4` | `9.184` / `18.197` | `9.467` / `22.007` | `13.195` / `25.498` | `26.356` / `38.584` |
| `RND4K Q1` Read / Write (`4k` ops) | `G:` | `23.79` / `30.32` | `6,089.4` / `7,760.7` | `0.144` / `0.109` | `0.197` / `0.156` | `0.470` / `0.501` | `2.721` / `2.758` |
| `RND4K Q32` Read / Write (`8k` ops) | `G:` | `98.19` / `97.58` | `25,136.2` / `24,980.5` | `1.128` / `1.085` | `2.183` / `2.041` | `3.510` / `3.799` | `4.215` / `5.491` |
| `MIXED 70R/30W 4K Q8` (`6k` ops) | `G:` | `84.84` | `21,718.2` (`15,083.3` R / `6,634.9` W) | `0.364` | `0.562` | `0.690` | `2.625` |
| `SEQ1M Q8` Read / Write (Overlapped) | `F:` | `446.37` / `364.65` | `446.4` / `364.6` | `17.899` / `21.119` | `17.975` / `25.625` | `18.107` / `30.845` | `19.941` / `42.861` |
| `SEQ128K Q32` Read / Write (Overlapped) | `F:` | `435.27` / `200.61` | `3,482.2` / `1,604.9` | `9.184` / `19.098` | `9.455` / `23.708` | `9.489` / `30.793` | `11.357` / `33.028` |
| `RND4K Q1` Read / Write (`4k` ops) | `F:` | `27.66` / `31.40` | `7,080.5` / `8,038.4` | `0.130` / `0.110` | `0.177` / `0.143` | `0.216` / `0.205` | `1.839` / `8.370` |
| `RND4K Q32` Read / Write (`8k` ops) | `F:` | `105.83` / `93.15` | `27,091.3` / `23,846.9` | `1.035` / `1.072` | `1.811` / `2.212` | `2.543` / `10.501` | `4.500` / `11.666` |
| `MIXED 70R/30W 4K Q8` (`6k` ops) | `F:` | `91.26` | `23,363.7` (`16,226.1` R / `7,137.6` W) | `0.295` | `0.547` | `0.826` | `10.724` |

### Simultaneous Dual-Bay Scaling (`multiprocessing.Barrier(2)`)

| Workload | `G:` Per-Bay | `F:` Per-Bay | Wall Aggregate | Wall (s) | `G:` `p50`/`p95`/`p99`/`max` (ms) | `F:` `p50`/`p95`/`p99`/`max` (ms) |
|---|---|---|---|---|---|---|
| `SEQ1M Q8` Read | `222.31 MiB/s` | `222.31 MiB/s` | `444.62 MiB/s` (`444.6 IOPS`) | `4.6062` | `35.806` / `36.019` / `37.092` / `55.055` | `35.808` / `35.900` / `37.065` / `54.940` |
| `SEQ1M Q8` Write | `206.88 MiB/s` | `207.92 MiB/s` | `413.75 MiB/s` (`413.8 IOPS`) | `4.9498` | `37.704` / `40.321` / `82.906` / `189.394` | `37.715` / `40.682` / `57.597` / `132.102` |
| `RND4K Q32` Read | `26,540.3 IOPS` (`103.67 MiB/s`) | `26,678.2 IOPS` (`104.21 MiB/s`) | `53,085.6 IOPS` (`207.37 MiB/s`) | `0.3014` | `1.098` / `1.808` / `2.175` / `2.750` | `1.079` / `1.820` / `2.212` / `2.912` |
| `RND4K Q32` Write | `22,872.2 IOPS` (`89.34 MiB/s`) | `22,516.1 IOPS` (`87.95 MiB/s`) | `45,032.4 IOPS` (`175.91 MiB/s`) | `0.3553` | `1.082` / `1.919` / `10.377` / `14.423` | `1.075` / `1.987` / `11.159` / `15.110` |

Baseline `2026-12-06` dual-bay Q1 (`Barrier(2)`) also saturated the 5 Gbps link: `446.79 MiB/s` sum (`429.29 MiB/s` wall) read and `433.90 MiB/s` sum (`408.45 MiB/s` wall) write, `0` errors. Dual-bay `RND4K Q32` read scales ~2.0x (`53,085.6 IOPS`), proving concurrent per-LUN UASP queueing across both channels.

## 5. Cryptographic Cross-LUN Integrity (`2 GiB`) & 300s + 60s Sustained Endurance (`43.25 GiB`)

- **Cross-LUN Integrity (`2 GiB` = `1 GiB`/bay, `0` mismatches):**
  - `G:` (`1,073,741,824 B`): write `157.31 MiB/s`, verify `218.17 MiB/s`, SHA-256 `de4e388898cbcb4c816386c08652ecfc04238445dcc4f17628bb8a9022d64d06` (exact match).
  - `F:` (`1,073,741,824 B`): write `158.04 MiB/s`, verify `217.50 MiB/s`, SHA-256 `f769a1381f3ac03d86ff08436f7acde5726f73e567ec86e47ec1e4c46259005d` (exact match).
- **300s Stress + 60s Cooldown (`43.25 GiB` SHA-256 verified, `0` errors):** `G:` `85` passes (`21.25 GiB`, `22,817,013,760 B`; write `p50 142.56`, `min 88.46`, `max 180.66`; verify `p50 213.37`, `min 82.68`, `max 289.55 MiB/s`). `F:` `88` passes (`22.00 GiB`, `23,622,320,128 B`; write `p50 145.54`, `min 54.80`, `max 176.97`; verify `p50 203.79`, `min 141.38`, `max 275.86 MiB/s`). Windows Event Log (`disk`, `Ntfs`, `UASPStor`): `0` errors, `0` warnings. (Baseline `2026-12-06` 120s stress: `30`/`29` passes, `29.5 GiB` W+R, `0` errors; `Get-StorageReliabilityCounter` returned `Temperature=0` on both bays, requiring Realtek NVMe pass-through.)

| Elapsed (s) | Phase | `G:` W / V (MiB/s) | `G:` °C | `F:` W / V (MiB/s) | `F:` S1/S2 °C | Agg W / V (MiB/s) | Milestone |
|---|---|---|---|---|---|---|---|
| `0.0` | `stress` | — / — | `36` | — / — | `40` / `29` | — / — | Start of 300s dual-bay endurance |
| `45.0` | `stress` | `167.57` / `202.96` | `36` | `168.62` / `264.94` | `40` / `31` | `336.19` / `467.90` | Peak aggregate write (`336.19 MiB/s`) |
| `75.0` | `stress` | `106.92` / `265.96` | `39` | `138.45` / `215.06` | `41` / `31` | `245.37` / `481.02` | Thermal plateau reached (`39 °C` / `41 °C`) |
| `150.0` | `stress` | `147.47` / `217.46` | `38` | `148.45` / `214.89` | `41` / `31` | `295.92` / `432.35` | Mid-run balanced throughput |
| `210.0` | `stress` | `107.17` / `214.14` | `38` | `63.15` / `214.78` | `41` / `34` | `170.32` / `428.92` | `F:` write dip onset (`63.15 MiB/s`) |
| `225.0` | `stress` | `97.33` / `93.94` | `39` | `60.44` / `172.37` | `41` / `34` | `157.77` / `266.31` | `F:` write trough (`60.44 MiB/s`) |
| `240.0` | `stress` | `104.34` / `95.51` | `39` | `69.58` / `182.05` | `41` / `34` | `173.92` / `277.56` | `F:` sustained dip (`60.44`–`69.58 MiB/s`) |
| `270.0` | `stress` | `170.21` / `245.86` | `38` | `87.59` / `254.61` | `41` / `34` | `257.80` / `500.47` | Peak agg verify (`500.47`); `G:` peak W |
| `285.0` | `stress` | `158.18` / `253.16` | `37` | `122.62` / `246.18` | `41` / `34` | `280.80` / `499.34` | `F:` write recovery (`122.62 MiB/s`) |
| `300.0` | `cooldown` | `0.0` / `0.0` | `38` | `0.0` / `0.0` | `41` / `35` | `0.0` / `0.0` | Stress complete (`F:` S2 peak `35 °C`) |
| `360.0` | `cooldown` | `0.0` / `0.0` | `33` | `0.0` / `0.0` | `40` / `31` | `0.0` / `0.0` | 60s cooldown: `G:` `-5 °C` (`38->33 °C`); `F:` S2 `-4 °C` |

| Pre/Post NVMe SMART Delta (Windows Pro Suite) | `G:` (`WDC PC SN530`) | `F:` (`PNY CS1030`) |
|---|---|---|
| `Data Units Read` / `Written` (`1000 x 512 B` units; CDI GB delta) | `+124,734` (`+59 GB` host) / `+55,550` (`+26 GB` host) | `+54,720` (`+26 GB` host) / `+57,130` (`+27 GB` host) |
| `Host Read Cmds` / `Host Write Cmds` | `+1,043,607` / `+663,237` (`Busy +3 min`) | `+454,074` / `+504,779` (`Busy +2 min`) |
| `Temp` / `Health` / `Pct Used` / `Crit Warn` | `+1 °C` / `0%` / `0%` / `0` | `+1 °C` (`S2 +3 °C`) / `0%` / `0%` / `0` |
| `Media Errors` / `Error Log` / `Unsafe Shutdowns` | `0` / `0` / `0` | `0` / `0` / `0` |

## 6. Linux (`6.18.58.1 WSL2` + `usbip` BOT) Verification & Hardware-Counter Audit (`dev/ssk_linux_pro.py`)

Because `usbipd-win 5.3.0` (`vhci_hcd.0`) does not support USB 3.0 streams, Linux bound `usb-storage` (BOT, altsetting 0, `5000M`) rather than `uas`. Raw block benchmarks enforced `--readonly` via `fio 3.41` (`libaio`, `direct=1`).

| Raw RO `fio` Workload (`dev/ssk_linux_pro.py`) | `/dev/sde` (`WDC PC SN530`) | `/dev/sdf` (`PNY CS1030`) | Dual-Bay Aggregate |
|---|---|---|---|
| `SEQ1M Q1` / `Q4` | `118.52` (`p99 5.73 ms`) / `117.16 MiB/s` (`p99 39.58 ms`) | `119.91` (`p99 6.59 ms`) / `113.32 MiB/s` (`p99 58.98 ms`) | — |
| `SEQ1M Q8` / `Q32` | `130.68` (`p99 68.68 ms`) / `121.91 MiB/s` (`p99 291.50 ms`) | `129.56` (`p99 73.92 ms`) / `126.89 MiB/s` (`p99 299.89 ms`) | `126.82 MiB/s` (`63.45` + `63.37`, `p99 156.24 ms`) |
| `RND4K Q1` | `1,497.01 IOPS` (`5.85 MiB/s`, `p95 0.84` / `p99 1.00 ms`) | `1,417.77 IOPS` (`5.54 MiB/s`, `p95 1.01` / `p99 1.27 ms`) | — |
| `RND4K Q32` | `1,636.66 IOPS` (`6.39 MiB/s`, `p95 21.89` / `p99 23.72 ms`) | `1,513.62 IOPS` (`5.91 MiB/s`, `p95 23.46` / `p99 25.56 ms`) | `1,622.28 IOPS` (`6.34 MiB/s`, `810.37` + `811.91`) |

- **BOT Serialization Proof:** Scaling from `Q1` to `Q32` yields only `1,497 -> 1,637 IOPS` single-bay and `1,622.28 IOPS` dual-bay (half per LUN), confirming single-queue BOT serialization vs `27,091` single / `53,085.6` dual IOPS under Windows `UASPStor`.
- **Mounted `ntfs-3g` Physical Writes & SMART Counter Audit:** `integrity_write` (`256 MiB`/bay) achieved `53.04 MiB/s` (`/dev/sde3`) and `54.92 MiB/s` (`/dev/sdf3`) with `0` mismatches. Dual-bay `stress_fio` physical writes sustained `111.83` (`bay0`, `894.62 IOPS`, `p99 20.84 ms`) + `121.78` (`bay1`, `974.27 IOPS`, `p99 20.58 ms`) = `233.61 MiB/s` combined. Pre/post `smartctl -a -d sntrealtek` deltas confirm physical media writes (`+9,322` Data Units Written on `sde`, `+9,405` on `sdf`; `Media Errors=0`, `Error Log=0`, `Unsafe Shutdowns=0`).
- **Thermal & Kernel Telemetry:** `/dev/sde` moved `30 °C` pre -> `34 °C` (`46.8s`; `35 °C` peak at `62.8s`) -> `33 °C` (`90.2s` cooldown); `/dev/sdf` held `40 °C` pre (`S2 27 °C`) -> `40 °C` stress (`S2 29 °C`) -> `39 °C` (`S2 30 °C` cooldown). `dmesg` logged `0` USB/SCSI errors or resets.
- **Baseline `2026-12-06` BOT Comparison:** Prior run measured raw RO `134.21 MiB/s` (`sde`) / `133.47 MiB/s` (`sdf`) at `Q4`, `1,369.86` / `1,495.89 IOPS` at `4K Q1`, dual raw `120.51 MiB/s`, `ntfs-3g` dual write `176.08 MiB/s`, and 60s `rwmixread=50` `~241 MiB/s` (`sde` `31->33 °C`, `sdf` `33->40->39 °C`, `0` `dmesg` errors).

> **Methodological Exclusion (`ntfs-3g` Reads):** All `ntfs-3g` read figures (including `-o direct_io` verification reads) are excluded from USB throughput KPIs. During the entire `0.0s`–`90.2s` `ntfs-3g` stress window, `/dev/sde` NVMe `Data Units Read` remained frozen at `365,847,533` (`+0`), proving FUSE/kernel page caching served those reads while `raw_fio` accounted for the `+5,345` (`sde`) and `+5,326` (`sdf`) physical units read.

## 7. Unmeasured Scope & Related Links

- **Bare-Metal Linux xHCI `uas`:** Native Linux `uas` (32-stream) throughput without `usbip` `vhci_hcd` BOT fallback remains unmeasured.
- **USB 3.2 Gen 2 (`10 Gbps`) Negotiation:** Bridge BOS/IOCTL proofs confirm `10 Gbps` hardware capability; host port vs cable isolation to achieve `SuperSpeedPlus` negotiation is pending.
- **M.2 SATA & Offline Clone:** M.2 SATA drive compatibility/throughput and standalone hardware offline clone runs have not yet been executed.
- **Related Artifacts:** [SSK.md](../partners/SSK.md), [TECHNICAL_FEEDBACK.md](../partners/ssk/TECHNICAL_FEEDBACK.md), [dev/ssk_bench.py](../../dev/ssk_bench.py), [dev/ssk_bench_pro.py](../../dev/ssk_bench_pro.py), [dev/ssk_bench_runner.py](../../dev/ssk_bench_runner.py), [dev/ssk_linux_pro.py](../../dev/ssk_linux_pro.py).

## 8. Addendum 2026-12-21 (partners audit)

- The DK204 was **not present** on either bench host at the 2026-12-21 audit
  (no ASMedia/JMicron USB bridge enumerated on PC1 or PC2/W6), so no new
  clone or `uas` run could be executed. The two items above remain open and
  are now registered as a tracked deliverable in `docs/partners/partners.json`
  (`ssk-offline-clone-and-linux-uas`, CI-enforced file presence).
- Nothing in §7 changes: bare-metal Linux `uas` and offline-clone runs are
  still unmeasured. Next attempt needs the unit back on a bench (with drives)
  for the clone timing, and a bare-metal Linux boot (or USB passthrough into
  a Linux guest) for a native `uas` measurement.
