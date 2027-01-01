# Kalea Informatique × OpenBridge

> 🇫🇷 [Lire en français](KALEA.fr.md)

<p align="center">
  <a href="https://www.kalea-informatique.com/"><img src="../assets/readme/partner-kalea.svg" width="100%" alt="Official hardware partner: Kalea Informatique, 7-port USB hub with an on/off button per port for the OpenBridge test bench"></a>
</p>

**[Kalea Informatique](https://www.kalea-informatique.com/)** is a French brand that has designed, selected and
distributed computer and electronic components since 2006: network cards, storage controllers and enclosures, USB and
serial interfaces, KVM switches and cables. Kalea Informatique provided OpenBridge with a
**USB DATA3.2 GEN2 HUB 7 Data Ports** (`HUB USB 3.2 10G x7 on-off`, chipset VIA Labs VL822) for the hardware test bench.

| Hardware | Role in OpenBridge |
|---|---|
| **USB DATA3.2 GEN2 HUB 7 Data Ports** (`HUB USB 3.2 10G x7 on-off`, VIA Labs VL822 chipset, external `12V 2A` supply) | Keeps the bench's USB devices (ESP32 boards, sensors, HMI panels, Zigbee dongles, Android phones over ADB) plugged in at once, and lets each port be powered off and restarted on its own without unplugging the others. |

## Summary

French 7-port USB 3.2 Gen2 hub (VIA Labs VL822, per-port on/off switches) kept on the OpenBridge test bench. Received and tested 2026-12-12, second day of tests 2026-12-21, `Verified by OpenBridge` badge earned. Bare-metal Linux, macOS and `10 Gbps` storage runs remain planned.

## Status

| Step | Status |
|---|---|
| Partnership confirmed by Kalea Informatique | Done, 4 Dec 2026 |
| Hub received & Day 1 bench test | Done, 12 Dec 2026 (Windows 10 real host + WSL2 `usbipd` downstream passthrough) |
| Day 1 report sent to Kalea Informatique | Done, 12 Dec 2026 ([technical feedback](kalea/TECHNICAL_FEEDBACK.md)) |
| `Verified by OpenBridge` badge (Day 2 UTC run) | **Earned 2026-12-21** (Day-2 run [evidence](../evidence/kalea-hub-21dec.md), valid until 2027-06-19); bare-metal Linux, macOS and `10 Gbps` storage tests still planned |

**Follow-up, 2027-01-01.** Bench re-run: `SS_5G`, `4` VL822 nodes, `0` anomalies, `0` USB errors/resets in `30 min`, `COM13`/`COM15` retained with `767 B` read on `COM15`; `storage_readonly` skipped, write/`10G`/offline-clone not run ([evidence](../evidence/kalea-vl822-2027-01-01.md)).

## Day 1 bench results (12 Dec 2026)

In plain terms, the hub worked reliably right out of the box on our real Windows 10 test bench (`AMD USB 3.10 eXtensible 1.10`) and passed downstream devices cleanly into Linux WSL2:

- **Full 7-port VL822 cascade active:** All 4 internal VIA Labs VL822 hub nodes (`PID_0822` USB 3.x at `SS 5G` and `PID_2822` USB 2.0 at `HS 480M`) enumerated with self-powered individual per-port power switching (`PPPS`) and per-port over-current protection (`wHubCharacteristics` `0x00E9` / `0x0009`).
- **Two live devices running at once:** An **AirGradient ONE I-9PSL** air-quality sensor (`COM15`, `500 mA` declared) streamed `501 B` / `15` lines of live telemetry (`CO2`, `PM 1.0`/`2.5`/`10`) alongside an **Elecrow CrowPanel Advance 4.3"** (`COM18`, `98 mA`) running encrypted **OpenBridge `v5 sealed`** RPCs (`sys.ping` `p50 = 31.28 ms`, `exec.run` blocked) and 6-device inter-device routing (`panel.set_devices` in `93.6 ms`).
- **Zero host errors & clean WSL2 passthrough:** `100%` COM port retention (`COM15`, `COM18`), `0` Windows Event Log errors, warnings, or unexpected resets, and clean WSL2 `usbipd` attachment/detachment of both downstream devices (`0` USB `dmesg` errors).
- **Still planned (not claimed yet):** Bare-metal Linux/Ubuntu (`lsusb -t` & `uhubctl`), physical macOS testing, and `10 Gbps` USB 3.2 Gen 2 storage throughput. (The Day 2 distinct-UTC-day run required for the badge was executed 2026-12-21 — badge earned, see above.)

**Technical reports & reproducible scripts:**

- [Engineering & product feedback for Kalea Informatique](kalea/TECHNICAL_FEEDBACK.md) (verified strengths + 6 prioritized optimization axes)
- [Day 1 real-hardware evidence report](../../docs/evidence/kalea-hub-12dec.md)
- [Reproducible Windows hub benchmark script](../../dev/kalea_hub_bench.py)

## What OpenBridge committed to

- Credit Kalea Informatique as a hardware partner, with a link to
  [kalea-informatique.com](https://www.kalea-informatique.com/), in the README, the hardware compatibility report and
  the project website (checked in CI, see [COMMITMENTS.md](COMMITMENTS.md)).
- Never publish results that were not measured on the real hardware.
