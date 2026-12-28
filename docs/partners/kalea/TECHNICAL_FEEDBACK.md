# Technical Feedback for Kalea Informatique: USB DATA3.2 GEN2 HUB 7 Data Ports (`HUB USB 3.2 10G x7 on-off`)

> **Sent to Kalea Informatique on 2026-12-12.** A second day of tests followed on 2026-12-21
> ([evidence](../../evidence/kalea-hub-21dec.md)). Prepared for the [Kalea Informatique](https://www.kalea-informatique.com/) product and engineering team
> from OpenBridge Day 1 real-hardware testing on `2026-12-12` (see [KALEA.md](../KALEA.md) and full
> measured evidence in [kalea-hub-12dec.md](../../evidence/kalea-hub-12dec.md), benchmark commit
> `0b49016798fc1c3b007ecd9e30d7880a6b0064e6`). Every figure below was measured on the real
> **Kalea Informatique USB DATA3.2 GEN2 HUB 7 Data Ports** (VIA Labs VL822 chipset, `VID_2109`,
> external `12V 2A` power supply) on Windows 10 (`10.0.19045`, `AMD USB 3.10 eXtensible 1.10`) and
> Linux WSL2 (`6.18.58.1-microsoft-standard-WSL2`) via `usbipd`. Native bare-metal Linux/Ubuntu,
> macOS, `10 Gbps` USB storage throughput and upstream VBUS multimeter probing
> remain planned and are explicitly separated from measured results.

## 1. Executive Summary (Plain-Language & Engineering View)

**For any reader:** The Kalea Informatique 7-port hub is a rock-solid everyday and lab hub. Its individual physical on/off buttons make it easy to reboot a single microcontroller or dongle without unplugging the rest of the desk, its external `12V 2A` power supply kept two active sensors/displays running simultaneously with zero disconnects or Windows errors, and encrypted OpenBridge traffic flowed smoothly through it.

**For engineering:** The VIA Labs VL822 hardware descriptors are cleanly configured (self-powered, individual per-port power switching `PPPS`, and individual over-current protection on all four internal hub nodes). At the same time, Day 1 testing highlighted **six concrete, prioritized product and documentation improvements (`P0`–`P2`)** that would make the hub even clearer and more resilient for power users, embedded developers, and multi-OS workstations.

| Category | Finding / Priority | Measured Basis |
|---|---|---|
| **Strength — USB Descriptors** | Individual `PPPS` + individual over-current protection + Self-Powered | `wHubCharacteristics` `0x00E9` (`PID_2822` USB2) and `0x0009` (`PID_0822` USB3), `power_on_to_power_good_ms=350` |
| **Strength — Power & Stability** | Zero drops, zero kernel errors under simultaneous active load | AirGradient ONE (`500 mA`) + CrowPanel-43 (`98 mA`) active on tier-1; `0` Event Log errors/warnings/resets; `100%` COM retention |
| **Strength — Live OpenBridge** | Clean encrypted `v5 sealed` RPC & cross-device routing | `sys.ping` `p50=31.28 ms` (`n=10`), `501 B` sensor stream, `panel.set_devices` (`6` devices) in `93.6 ms`; WSL2 `usbipd` pass (`0` USB `dmesg` errors) |
| **Axis 1 (`P0`)** | Silent High-Speed vs. SuperSpeed upstream link fallback | Initial capture enumerated USB 2.0 only (`PID_0822` absent); active root port 4 negotiated `SS 5G` (`EX_V2` `flags=0x3`) |
| **Axis 2 (`P1`)** | VL822 `1x4 + 1x4` cascade (3 direct tier-1 vs. 4 shared tier-2 ports) | Verified 4-node cascade (`6&28CF390B&0&4/8` -> `7&10EA5CC6&0&4` / `7&209CB601&0&4`); no enclosure marking distinguishing tiers |
| **Axis 3 (`P1`)** | `12V 2A` (`24 W` raw) power ceiling vs. 7 ports at `900 mA` (`31.5 W` max) | Stable at `598 mA` combined today; full 7-port USB 3.x bench load exceeds `24 W` theoretical ceiling |
| **Axis 4 (`P1`)** | Hardware switches vs. software `PPPS` (`uhubctl`) verification & remote R&D | Descriptors declare `individual_ppps=True` (`0x00E9`/`0x0009`); bare-metal `uhubctl` VBUS behavior not yet verified |
| **Axis 5 (`P2`)** | Upstream VBUS back-powering protection check | Not yet probed with a multimeter on a powered-off host; key reliability check for PCs and SBCs |
| **Axis 6 (`P2`)** | Multi-OS serial port stability across cascade tiers | `CH340K` (`1A86:7522`, no unique serial) tracks USB topology path (`1-8.3:x.0`), unlike `ESP32-C3` (`303A:1001`, unique serial `f8:5b:1b:xx:xx:xx`) |

## 2. Verified Hardware Strengths (Day 1 Real-Hardware Evidence)

1. **Proper USB Hub Power & Protection Descriptors:**
   - Windows USB IOCTL inspection of all four VL822 nodes (`PID_2822` tier-1/tier-2 and `PID_0822` tier-1/tier-2) confirms `hub_is_bus_powered=False` (Self-Powered), `individual_ppps=True`, `overcurrent_protection_mode=individual`, and `power_on_to_power_good_ms=350 ms` (`wHubCharacteristics=0x00E9` on USB 2.0 with `port_indicators_supported=True` and `hub_control_current_ma=100 mA`; `0x0009` on USB 3.x with `port_indicators_supported=False`).
   - Unlike budget hubs that wire all ports to a single ganged power rail, the VL822 descriptor layout reflects proper per-port isolation design.
2. **Stable External `12V 2A` Supply Under Simultaneous Active Load:**
   - Running the **AirGradient ONE I-9PSL** (`COM15`, `500 mA` declared) and **Elecrow CrowPanel Advance 4.3"** (`COM18`, `98 mA` declared) simultaneously on `tier-1` produced zero brownouts, zero resets, and `0` serial read errors.
3. **Zero Host Errors & Reliable Windows / WSL2 Integration:**
   - A 15-minute Windows Event Log audit recorded **`0` errors, `0` warnings, and `0` unexpected resets or re-enumerations** (the only 5 logged events were informational Level 4 `Kernel-PnP` `400`/`410`/`430` records from planned `usbipd`/`VBoxUSB` passthrough handoffs).
   - Both COM ports (`COM15`, `COM18`) passed non-destructive open checks (`1.38 ms` and `1.56 ms`) with `100%` port retention.
   - Passing both downstream devices (`303a:1001` and `1a86:7522`) into Linux WSL2 (`6.18.58.1-microsoft-standard-WSL2`) via `usbipd` succeeded cleanly (`rc=0`, `vhci_hcd`, `0` USB `dmesg` errors) and returned them to Windows without requiring a hub replug.
4. **Zero-Drop Encrypted OpenBridge `v5 sealed` & Inter-Device Routing:**
   - The CrowPanel-43 completed the full `OpenBridge v5 sealed` handshake (`X25519 + HKDF-SHA256 + XChaCha20-Poly1305`, `v5_selftest=0`), sustained `sys.ping` (`n=10`) at `min=31.01 ms`, `p50=31.28 ms`, `p95=44.69 ms`, enforced security refusals (`exec.run` / `run_job` blocked via `BridgeUnavailable`), and applied a 6-device correlated bench map via `panel.set_devices` in **`93.6 ms`** (`ok: true, devices: 6`).
   - Concurrently, AirGradient ONE streamed `501 B` / `15` lines of live air-quality measurements (`CO2 = 1937.33 ppm`, `PM 1.0 = 223.50 ug/m3`, `PM 2.5 = 523.50 ug/m3`, `PM 10 = 610.17 ug/m3`) cleanly through the adjacent hub port.

## 3. Six Prioritized Improvement & Optimization Opportunities (`P0`–`P2`)

### Axis 1 (`P0`) — Eliminate Silent High-Speed (USB 2.0) vs. SuperSpeed (5G/10G) Upstream Link Fallback

- **What we observed:** During an initial capture before moving the hub to a SuperSpeed port, the hub silently fell back to USB 2.0 High-Speed only (`PID_2822` x2 active, `PID_0822` `Present=False`) with no external indication on the enclosure. After connecting to root port `Port_#0004.Hub_#0001` (`AMD USB 3.10 eXtensible 1.10`), all 4 VL822 nodes came online, negotiating **SuperSpeed 5 Gbps (`SS 5G`)** (`IOCTL_USB_GET_NODE_CONNECTION_INFORMATION_EX_V2` `flags=0x3`: `operating_ss=True`, `ss_capable=True`, `operating_ssp=False`, `ssp_capable=False`), while root port 3 (`SSK DK204`, `0BDA:9210`) reported `flags=0xb` (`ssp_capable=True`) and root port 8 (Kalea USB 2.0 companion) reported `flags=0xa` (`ssp_capable=True`).
- **Why it matters:** A non-technical buyer plugging a `10G` hub into a USB 2.0 port, a worn cable, or a `5 Gbps` port has no visual way to tell whether the link is running at `480 Mbps`, `5 Gbps`, or `10 Gbps`.
- **Concrete recommendations:**
  1. Add a **bi-color upstream link-speed LED** on the next hardware revision (for example, amber/white for USB 2.0 `480M` fallback vs. blue/green for SuperSpeed `5G`/`10G`).
  2. Add a concise **Gen 2 `10 Gbps` host port & cable checklist** to the box insert and product page so users know how to verify SuperSpeedPlus negotiation on their PC.

### Axis 2 (`P1`) — Document and Silkscreen the VL822 Cascade (`1x4 + 1x4` -> 7 Ports: Tier-1 vs. Tier-2)

- **What we observed:** Like standard 7-port VL822 hubs, this product cascades two 4-port VL822 controllers internally: `tier-1` (`6&28CF390B&0&4` / `6&28CF390B&0&8`) exposes **3 direct downstream ports** while its 4th port uplinks to `tier-2` (`7&10EA5CC6&0&4` / `7&209CB601&0&4`), which exposes the remaining **4 downstream ports**.
- **Why it matters:** The 3 `tier-1` ports talk directly to the host with one fewer hub hop and no shared inter-chip bottleneck, making them ideal for high-bandwidth SSDs, 4K cameras, or latency-sensitive hardware. The 4 `tier-2` ports share a single upstream link into `tier-1` Port 4 and are best suited for keyboards, sensors, and serial boards.
- **Concrete recommendations:**
  1. Clearly **silkscreen or number the 3 direct `tier-1` ports** (for example `1–3 Direct` vs. `4–7`) on the aluminum/plastic shell.
  2. Include a simple 2-tier block diagram in the user manual and online datasheet so technical buyers immediately know where to plug NVMe enclosures or capture devices.

### Axis 3 (`P1`) — Address the `12V 2A` (`24 W` Raw) Power Budget Ceiling Under Full 7-Port USB 3.x Load

- **What we observed:** The bundled `12V 2A` (`24 W` raw) power adapter was completely stable with `500 mA` (AirGradient ONE) + `98 mA` (CrowPanel-43) active simultaneously (`~3 W` load). However, 7 USB 3.x ports drawing their full standard `900 mA` at `5 V` represent **`31.5 W`** theoretical load at the ports alone (before DC-DC buck conversion efficiency losses and internal VL822 controller overhead).
- **Why it matters:** On fully populated developer or creator benches combining bus-powered NVMe SSDs (such as `896 mA` bridges), ESP32 boards during Wi-Fi/LoRa TX current spikes, and audio/camera dongles, a `24 W` adapter leaves little headroom and can trigger voltage droop or over-current resets when all 7 ports are loaded at once.
- **Concrete recommendations:**
  1. Offer a **`12V 3A` (`36 W`) power supply option** (or bundle it with a "Pro / Test Bench" variant).
  2. Publish the exact **per-port current limit** and **total combined `5 V` current ceiling** on the specification sheet.

### Axis 4 (`P1`) — Clarify Hardware PPPS Switches vs. Software `uhubctl` Control & Future Remote Power-Cycling R&D

- **What we observed:** The physical per-port on/off switches work smoothly for local bench control, and the VL822 descriptors explicitly advertise `individual_ppps=True` on both USB 2.0 (`0x00E9`, with `port_indicators_supported=True`) and USB 3.x (`0x0009`).
- **Why it matters:** Because the hub advertises `PPPS` in its USB descriptors, Linux and macOS automation engineers will try `uhubctl` to power-cycle frozen USB boards remotely from CI scripts. Whether `uhubctl` actually cuts VBUS depends on whether the PCB routes the VL822 `PWREN` control lines through electronic load switches in series/logic with the physical buttons, or whether the mechanical buttons alone gate VBUS.
- **Concrete recommendations:**
  1. Verify and document **real `uhubctl` VBUS behavior** on bare-metal Linux and macOS (OpenBridge will also measure this on a bare-metal Linux bench in a follow-up run).
  2. For a future R&D hardware revision targeting labs and CI farms, consider full **software-controllable per-port VBUS switching** (`uhubctl`-compatible) paired with physical buttons — a high-value differentiator in the industrial and embedded market.

### Axis 5 (`P2`) — Validate Upstream VBUS Anti-Back-Powering Protection

- **What we observed:** Upstream VBUS isolation with the host PC powered off has **not yet been measured** electrically with a multimeter on our unit.
- **Why it matters:** Self-powered `12V` USB hubs that leak `5 V` back onto the upstream VBUS line can keep motherboard fans/LEDs partially energized, prevent clean cold boots, or cause boot loops on single-board computers (Raspberry Pi, industrial mini-PCs).
- **Concrete recommendations:**
  1. Confirm via bench multimeter testing (hub powered by `12V 2A`, host PC off) that `0 V` leaks upstream on the host connector.
  2. If any reverse voltage is present, ensure an **ideal-diode MOSFET / reverse-current blocking switch** is populated on the upstream VBUS path and highlight "anti-back-powering protected" as a verified selling point.

### Axis 6 (`P2`) — Multi-OS Serial Port Retention Guidance Across the VL822 Cascade (Windows / Linux / Ubuntu / macOS)

- **What we observed:** On Windows, **AirGradient ONE** (`ESP32-C3`, `VID_303A&PID_1001`, unique serial `f8:5b:1b:xx:xx:xx`) keeps a stable identity independent of physical hub port, whereas **CrowPanel-43** (`WCH CH340K`, `VID_1A86&PID_7522`, `has_unique_serial=False`) is tracked purely by its USB topology path (`LOCATION=1-8.3:x.0`, instance `7&209CB601&0&3`). Moving a serial-less USB-UART adapter between a `tier-1` port and a `tier-2` port changes its topology path and reassigns its `COM` number on Windows and `/dev/ttyUSB*` / `/dev/cu.usbserial-*` path on Linux and macOS.
- **Why it matters:** Makers, home-automation users (Zigbee/Matter coordinators), and engineers often plug several `CH340`/`CP2102` devices into a 7-port hub and assume port numbers stay constant if cables are swapped.
- **Concrete recommendations:**
  1. Add a short **multi-OS serial stability note** to Kalea's technical documentation:
     - **Windows:** Keep serial-less adapters (`CH340K`, generic `CP2102`) on the same numbered port to preserve `COM` assignments.
     - **Linux / Ubuntu:** Reference unique-serial chips (`ESP32-C3`/`S3`, `FTDI`) via `/dev/serial/by-id/`, and bind serial-less chips via `/dev/serial/by-path/` or `udev` rules matching `KERNELS` (USB hub port path).
     - **macOS:** Note that `/dev/cu.usbserial-*` suffixes derived from location IDs also track the physical hub port (`tier-1` vs. `tier-2`).

## 4. Transparent Validation Scope (Measured vs. Planned)

| Validation Item | Status | Notes |
|---|---|---|
| Windows 10 native host (`VL822` topology, `EX_V2`, descriptors, live AirGradient ONE + CrowPanel `v5 sealed`, `panel.set_devices`, Event Log) | **Measured (`2026-12-12`)** | Full data in [kalea-hub-12dec.md](../../evidence/kalea-hub-12dec.md) and `artifacts/bench/kalea_win_real_12dec.json` |
| Linux WSL2 `usbipd` downstream passthrough (`303a:1001` & `1a86:7522`) | **Measured (`2026-12-12`)** | Full data in `artifacts/bench/kalea_wsl_usbip_12dec.json` |
| Native bare-metal Linux / Ubuntu (`lsusb -t`, BOS, real `uhubctl` PPPS VBUS test) | **Planned (Not Measured)** | Script ready in `dev/kalea_hub_linux_probe.py` |
| Physical macOS host (`system_profiler SPUSBDataType`, `ioreg`, `uhubctl`) | **Planned (Not Measured)** | Pending access to a physical macOS machine |
| USB 3.2 Gen 2 (`10 Gbps`) storage throughput through the Kalea hub | **Planned (Not Measured)** | SSK DK204 NVMe remained on host root port `1-3` during Day 1 |
| Upstream VBUS anti-back-powering multimeter check | **Planned (Not Measured)** | Scheduled for electrical bench pass |
| Day 2 distinct UTC day verification (`Verified by OpenBridge` badge) | **Planned** | Required per [VERIFIED.md](../VERIFIED.md) (`>= 2` distinct UTC days) |

**References:** [KALEA.md](../KALEA.md) · [KALEA.fr.md](../KALEA.fr.md) · [COMMITMENTS.md](../COMMITMENTS.md) · [kalea-hub-12dec.md](../../evidence/kalea-hub-12dec.md) · [dev/kalea_hub_bench.py](../../../dev/kalea_hub_bench.py) · [dev/kalea_hub_linux_probe.py](../../../dev/kalea_hub_linux_probe.py)
