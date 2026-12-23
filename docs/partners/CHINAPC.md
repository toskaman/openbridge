# ChinaPC × OpenBridge

> 🇫🇷 [Lire en français](CHINAPC.fr.md)

<p align="center">
  <a href="https://szboxking.com"><img src="../assets/readme/partner-chinapc.svg" width="100%" alt="Official hardware partner: ChinaPC, W6 mini PC (Celeron N3450) with a Sonoff ZBDongle-E for Home Assistant and Zigbee"></a>
</p>

**[ChinaPC](https://szboxking.com)** is an OpenBridge hardware partner. ChinaPC sells mini PCs and Home Assistant
hardware. ChinaPC sent OpenBridge a W6 mini PC, to be kept on the test bench after the evaluation, with a Zigbee
kit to test it as a Home Assistant host. The kit is on hand; the W6 PC is being finished before the physical
Home Assistant runs below.

| Hardware | Role in OpenBridge |
|---|---|
| **ChinaPC W6 mini PC (Intel Celeron N3450)** | Home Assistant OS host on the test bench, then the Home Assistant node OpenBridge drives. |
| **Sonoff ZBDongle-E** (EFR32MG21) | Zigbee coordinator, used by ZHA or by Zigbee2MQTT, never by both at the same time. |
| **A Zigbee door sensor and a Zigbee smart plug** (with a lamp on it) | The test scenario: the door opens, the lamp plug turns on, and its new state is read back. |

## Summary

ChinaPC W6 mini PC (Celeron N3450) with Sonoff ZBDongle-E Zigbee coordinator, door sensor, and smart plug. Hardware received and deployed on the OpenBridge bench; see status table below for live vs planned validation.

## Evaluation plan

Agreed with ChinaPC and tracked in [issue #243](https://github.com/toskaman/openbridge/issues/243). Each phase runs on
its own, on the real W6, in this order:

1. **Home Assistant OS + ZHA.** Automation `door sensor → smart plug`; the lamp is seen on, and the plug's new state is
   read back.
2. **Home Assistant OS + Zigbee2MQTT + Mosquitto**, on the same ZBDongle-E and the same devices, after ZHA is stopped.
   Same scenario, then ZHA and Zigbee2MQTT compared: latency, stability, coordinator firmware (EmberZNet / `ember`, Zigbee2MQTT 2.x adapter).
3. **Power loss and auto-boot.** Cut the power, restore it: the W6 must boot on its own (BIOS *Restore on AC Power
   Loss*), the ZBDongle-E must come back, and the automation must work again with nobody touching anything.
4. **OpenBridge on top**, once Home Assistant works on its own: explicit consent, independent state read-back, exact
   Undo, and a safety refusal.

Then two reports: **[Day 14](chinapc/DAY_14_REPORT.md)** and **[Day 30](chinapc/DAY_30_REPORT.md)**. How to reproduce
every step: [W6 reproducibility guide](chinapc/W6_REPRODUCIBILITY.md). The runner that measures and logs each phase:
`python -m dev.w6_eval` ([what it does](chinapc/README.md#the-runner)).

## Status

| Step | Status |
|---|---|
| Partnership confirmed by ChinaPC | Done, evaluation plan opened 30 Nov 2026 ([#243](https://github.com/toskaman/openbridge/issues/243)) |
| W6, ZBDongle-E, door sensor and smart plug received | Done, kit on hand; the Windows-host route on W6 (`DESKTOP-MO9NGSS`, Windows 10) is running today instead of Home Assistant OS so far (LAN ports `8123` and `1883` stay closed) |
| Bench prerequisites (2026-12-20) — BIOS & power | BIOS `American Megatrends Inc. HL0201` (`2026-09-14`) verified (*Restore on AC Power Loss → Power On* and screen photo still pending) |
| Bench prerequisites — Network | Static DHCP reservation active (Freebox OS, `ChinaPC-W6` / `DESKTOP-MO9NGSS`, stable LAN IP reserved); LAN ports `8123` and `1883` stay closed |
| Bench prerequisites — Zigbee coordinator | ZBDongle-E detected on Windows (`COM3`, `VID_10C4&PID_EA60`, `Status: OK`, plugged directly — documented deviation vs. USB 2.0 extension cable), driven via Zigbee2MQTT 2.x `ember` adapter |
| Bench prerequisites — Windows-host Zigbee stack (active today) | Mosquitto and Zigbee2MQTT run loopback-only on the Windows host (`127.0.0.1:1883` / `127.0.0.1:8080`) while LAN ports stay closed; paired sensors: `SNZB-03P` (motion) and `SNZB-04P` (contact) |
| Bench prerequisites — OpenBridge host | OpenBridge bench host hardened (auto-start/recovery without 72h limit, auto fabric discovery -> `graph_ready: true`, 24 LAN devices) |
| Phase 1: Home Assistant OS + ZHA | Planned / pending Home Assistant OS install (Windows-host route running today instead so far) |
| Phase 2: Zigbee2MQTT + Mosquitto, compared with ZHA | Planned on HAOS / Windows-host loopback Mosquitto (`127.0.0.1:1883`) + Zigbee2MQTT (`127.0.0.1:8080`, `ember` adapter) active today |
| Phase 3: power loss and auto-boot | Planned / pending Home Assistant OS install |
| Phase 4: OpenBridge end to end | Planned / pending Home Assistant OS install |
| Day 14 report | Planned (bench setup partially logged; Phases 1–4 not run) |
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
