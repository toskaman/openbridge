# ChinaPC × OpenBridge

> 🇫🇷 [Lire en français](CHINAPC.fr.md)

<p align="center">
  <a href="https://szboxking.com"><img src="../assets/readme/partner-chinapc.svg" width="100%" alt="Official hardware partner: ChinaPC, W6 mini PC (Celeron N3450) with a Sonoff ZBDongle-E for Home Assistant and Zigbee"></a>
</p>

**[ChinaPC](https://szboxking.com)** is an OpenBridge hardware partner. ChinaPC sells mini PCs and Home Assistant
hardware. ChinaPC provided OpenBridge with a W6 mini PC, to be kept on the test bench after the evaluation, with a
Zigbee kit to test it as a Home Assistant host.

| Hardware | Role in OpenBridge |
|---|---|
| **ChinaPC W6 mini PC (Intel Celeron N3450)** | Home Assistant OS host on the test bench, then the Home Assistant node OpenBridge drives. |
| **Sonoff ZBDongle-E** (EFR32MG21) | Zigbee coordinator, used by ZHA or by Zigbee2MQTT, never by both at the same time. |
| **A Zigbee door sensor and a Zigbee smart plug** (with a lamp on it) | The test scenario: the door opens, the lamp plug turns on, and its new state is read back. |

## Evaluation plan

Agreed with ChinaPC and tracked in [issue #243](https://github.com/toskaman/openbridge/issues/243). Each phase runs on
its own, on the real W6, in this order:

1. **Home Assistant OS + ZHA.** Automation `door sensor → smart plug`; the lamp is seen on, and the plug's new state is
   read back.
2. **Home Assistant OS + Zigbee2MQTT + Mosquitto**, on the same ZBDongle-E and the same devices, after ZHA is stopped.
   Same scenario, then ZHA and Zigbee2MQTT compared: latency, stability, coordinator firmware (EmberZNet / EZSP).
3. **Power loss and auto-boot.** Cut the power, restore it: the W6 must boot on its own (BIOS *Restore on AC Power
   Loss*), the ZBDongle-E must come back, and the automation must work again with nobody touching anything.
4. **OpenBridge on top**, once Home Assistant works on its own: explicit consent, independent state read-back, exact
   Undo, and a safety refusal.

Then two reports: **[Day 14](chinapc/DAY_14_REPORT.md)** and **[Day 30](chinapc/DAY_30_REPORT.md)**. How to reproduce
every step: [W6 reproducibility guide](chinapc/W6_REPRODUCIBILITY.md). The runner that measures and logs each phase:
`python -m dev.w6_eval` ([what it does](chinapc/README.md#the-runner)).

![ChinaPC W6 dual-mode architecture](../assets/partners/chinapc-w6-architecture.svg)

## Status

| Step | Status |
|---|---|
| Partnership confirmed by ChinaPC | Done, evaluation plan opened 30 Nov 2026 ([#243](https://github.com/toskaman/openbridge/issues/243)) |
| Hardware reception (W6, ZBDongle-E, door sensor & smart plug) | W6 (`DESKTOP-MO9NGSS`) and Sonoff ZBDongle-E received and verified on 18 Dec 2026; door sensor & smart plug Home Assistant OS bench planned |
| Windows 10 Pro pre-bench audit, drivers & debloat | Done on real W6 (`DESKTOP-MO9NGSS`) — OS `21H2 -> 22H2 (19045.6466)`, SM Bus `5AD4` Error 28 -> OK, GPU Intel HD 500 `31.0.101.2145`, Realtek GbE `10.79.50.1003`, DPTF `8.7.10802.26924`, Everest `1.2.9.2`, TXEI `1725.4.0.1191`, OneDrive/Copilot/telemetry/WSearch + 17 LXP & 59 language FoDs purged (`en-US` retained), `hiberfil.sys` 2397.3 MB -> 0, never-sleep + printers/LAN/Wi-Fi/BT/SMB/Defender preserved. See [Windows 10 report](chinapc/windows10/W6_WINDOWS10_REPORT.md), [reproducible scripts](../../scripts_w6/README.md), and [W10 driver pack](../../w6_driver_pack/README.md) |
| Sonoff ZBDongle-E pre-bench check (Windows 10 22H2) | Done on real W6 (`DESKTOP-MO9NGSS`, 18 Dec 2026) — Silicon Labs CP2102N `10C4:EA60` (`USB\VID_10C4&PID_EA60`, `COM3`), initial `CM_PROB_FAILED_INSTALL` resolved via Windows Update Silicon Labs CP210x driver `11.5.0.417` (`2025-12-10`, `silabser.inf` / `oem40.inf` -> `CM_PROB_NONE`, included in `w6_driver_pack/`); direct serial probe on `COM3`: `Gecko Bootloader v2.04.02`, `EmberZNet 7.4.4.0` (`EZSP v13`, `stackType = 0x02`, `build = 0`, `type = 0xAA`) — already on the latest official ITEAD `v7.4.4` (`ncp-uart-sw_EZNet7.4.4_V1.0.0.gbl`), compliant with Zigbee2MQTT `ember >= 7.4.4` |
| Permanent Windows 10 Pro OpenBridge host (Mode A) | Delivered and LIVE on real W6 (`2026-12-18`): OpenBridge `0.7.0 [all]` + Mosquitto `2.1.4` + Zigbee2MQTT `2.14.4` installed and verified, with app-less `SNZB-03P` pairing (`snzb03p_motion`, `263/263` loopback/emulated tests PASS on W6) and reproducible `-DryRun` installer. See [W6 OpenBridge host guide](chinapc/W6_OPENBRIDGE_HOST.md), [host installer](../../scripts_w6/w6_install_openbridge_host.ps1), and [REAL_HARDWARE evidence](../evidence/chinapc-w6-18dec.md) |
| OEM / R&D technical feedback (`P1`/`P2`/`P3`) | Delivered (`2026-12-18`): `ShiJi 128GB SATA SSD` (`156.19 MB/s` `fsync` write), RAM `4×1.5 GB / 5993.4 MB` vs `8 GB`, BIOS `AMI HL0201`, `MEDIACOM GTZS` vs `UNIQCELL Q15.6`, `C:\Test_Tool` (`854` files / `596.5 MB`), `Secure Boot=False / TPM=False` (`TPM-WMI 1801`), `GbE 100 Mbps`, `TZ01_0 = 47.1 °C`, `0` PnP errors, CP210x `11.5.0.417` (`10C4:EA60`), ES8336 I2C, AC 3165 EOL, and USB RF hygiene. See [TECHNICAL_FEEDBACK.md](chinapc/TECHNICAL_FEEDBACK.md) and [benchmark JSON](chinapc/windows10/logs/w6_rd_benchmark_2026-12-18.json) |
| Phase 1: Home Assistant OS + ZHA | Planned (Home Assistant OS bench: door sensor & smart plug) |
| Phase 2: Zigbee2MQTT + Mosquitto, compared with ZHA | Planned (Home Assistant OS bench: door sensor & smart plug) |
| Phase 3: power loss and auto-boot | Planned (Home Assistant OS bench) |
| Phase 4: OpenBridge end to end | Planned (Home Assistant OS bench) |
| Day 14 report | Planned (template ready) |
| Bench prerequisites (2026-12-20) | In progress: BIOS `American Megatrends Inc. HL0201` (`2026-09-14`) verified (*Restore on AC Power Loss → Power On* and screen photo still pending); static DHCP reservation active (Freebox OS, `ChinaPC-W6` / `DESKTOP-MO9NGSS`, stable LAN IP reserved); ZBDongle-E detected on Windows (`COM3`, `VID_10C4&PID_EA60`, `Status: OK`, plugged directly — documented deviation vs. USB 2.0 extension cable); OpenBridge bench host hardened (auto-start/recovery without 72h limit, auto fabric discovery -> `graph_ready: true`, 24 LAN devices) |
| Day 30 report | Planned (template ready) |
| Entry in the [hardware compatibility report](../HARDWARE_TEST_MATRIX.md) | Listed as a partner; test rows are added only once a run on the real W6 passes |

As for every device, nothing is claimed before it is verified on the real hardware. The runner's automated tests use a
simulated Home Assistant and a simulated broker; they test the runner, not the W6, and are never counted as results.
Latest emulated check (`SIMULATED`, 2026-12-20): `pytest tests/unit/test_w6_eval_emulated.py tests/unit/test_partner_commitments.py -q` (`61 passed, 95 subtests passed`).

## What OpenBridge committed to

These commitments are tracked in [partners.json](partners.json) and checked in CI ([COMMITMENTS.md](COMMITMENTS.md)),
so they cannot silently disappear.

1. **Partner credit.** ChinaPC is listed as a hardware partner, with a link to szboxking.com, in the
   [README](../../README.md), the [installation guide](../QUICKSTART.md), the
   [hardware compatibility report](../HARDWARE_TEST_MATRIX.md) and on the project website.
2. **The evaluation in the open.** The four phases above, run on the real W6, published in the
   [Day 14](chinapc/DAY_14_REPORT.md) and [Day 30](chinapc/DAY_30_REPORT.md) reports, failures included.
3. **The W6 stays on the bench.** Once evaluated, it keeps running OpenBridge's Home Assistant tests on later releases.

## Contact

info@lepcpro.fr (English or French).
