# ChinaPC × OpenBridge

> 🇫🇷 [Lire en français](CHINAPC.fr.md)

<p align="center">
  <a href="https://szboxking.com"><img src="../assets/readme/partner-chinapc.svg" width="100%" alt="Official hardware partner: ChinaPC, W6 mini PC (Celeron N3450) with a Sonoff ZBDongle-E, a Zigbee door sensor and a smart plug"></a>
</p>

**[ChinaPC](https://szboxking.com)** is an OpenBridge hardware partner. ChinaPC sells mini PCs and Home Assistant
hardware. ChinaPC sent OpenBridge a W6 mini PC, to be kept on the test bench after the evaluation, with a Zigbee
kit to test it as a Home Assistant host. The whole kit was received, smart plug included. **Today the W6 runs
Windows 10 with OpenBridge, Mosquitto and Zigbee2MQTT. Home Assistant OS has run on it
in a virtual machine since 2026-12-30:** phases 1, 2 and 4 below passed there. Phase 3, three
real power cuts, passed on 2026-12-31 with Home Assistant OS started directly from a USB drive.

| Hardware | Role in OpenBridge |
|---|---|
| **ChinaPC W6 mini PC (Intel Celeron N3450)** | Today: the OpenBridge and Zigbee2MQTT server of the test bench (Windows 10), and since 2026-12-30 Home Assistant OS in a virtual machine, which OpenBridge drives. On 2026-12-31, Home Assistant OS also ran directly on it, from a USB drive, for the power cut test. |
| **Sonoff ZBDongle-E** (EFR32MG21) | Zigbee coordinator, used by ZHA or by Zigbee2MQTT, never by both at the same time. |
| **A Zigbee door sensor and a Zigbee smart plug** (with a lamp on it) | The test scenario: the door opens, the lamp plug turns on, and its new state is read back. |

## Summary

ChinaPC W6 mini PC (Celeron N3450) with Sonoff ZBDongle-E Zigbee coordinator, door sensor, and smart plug. Kit shipped 2026-12-11 and received in full. The W6 has been in service on the bench since its first audit (2026-12-16), on Windows 10; phases 1, 2 and 4 passed on 2026-12-30 with Home Assistant OS in a virtual machine, and phase 3 (three real power cuts) passed on 2026-12-31 with Home Assistant OS on a USB drive.

## Evaluation plan

Agreed with ChinaPC and tracked in [issue #243](https://github.com/toskaman/openbridge/issues/243). Each phase runs on
its own, on the real W6, in this order:

1. **Home Assistant OS + ZHA.** Automation `door sensor → smart plug`; the lamp is seen on, and the plug's new state is
   read back.
2. **Home Assistant OS + Zigbee2MQTT + Mosquitto**, on the same ZBDongle-E and the same devices, after ZHA is stopped.
   Same scenario, then ZHA and Zigbee2MQTT compared: latency, stability, coordinator firmware (EmberZNet / `ember`, Zigbee2MQTT 2.x adapter).
3. **Power loss and auto-boot.** Cut the power, restore it: the W6 must boot on its own (BIOS *State After G3*,
   often called *Restore on AC Power Loss*), the ZBDongle-E must come back, and the automation must work again with nobody touching anything.
4. **OpenBridge on top**, once Home Assistant works on its own: explicit consent, independent state read-back, exact
   Undo, and a safety refusal.

Then two reports: **[Day 14](chinapc/DAY_14_REPORT.md)** and **[Day 30](chinapc/DAY_30_REPORT.md)**. How to reproduce
every step: [W6 reproducibility guide](chinapc/W6_REPRODUCIBILITY.md). The runner that measures and logs each phase:
`python -m dev.w6_eval` ([what it does](chinapc/README.md#the-runner)).

## Status

| Step | Status |
|---|---|
| Partnership confirmed by ChinaPC | Done, evaluation plan opened 30 Nov 2026 ([#243](https://github.com/toskaman/openbridge/issues/243)) |
| W6, ZBDongle-E, door sensor and smart plug received | Done. Shipped 2026-12-11; the complete kit is on hand, smart plug included (owner-confirmed 2026-12-28). The exact arrival day was not recorded; the first W6 audit is dated 2026-12-16 ([Windows 10 report](chinapc/windows10/W6_WINDOWS10_REPORT.md)) |
| W6 in service on the bench | Done, on Windows 10 (`DESKTOP-MO9NGSS`): OpenBridge, Mosquitto and Zigbee2MQTT ([evidence, 18 Dec](../evidence/chinapc-w6-18dec.md)). Since 2026-12-30, Home Assistant OS 18.4 also runs there in a virtual machine ([record](../evidence/chinapc-haos-vm-30dec.md)) and is linked to Zigbee2MQTT |
| BIOS and power | BIOS `American Megatrends Inc. HL0201` (`2026-09-14`) recorded. Automatic start after a power cut: *Boot > State After G3 > S0 State*, set on 2026-12-31 ([photo](../evidence/chinapc-phase3-31dec.md#bios-setting)) |
| Network | Static DHCP reservation active. OpenBridge listens on loopback only. The MQTT port `1883` has had an authenticated LAN listener (per-user login and access list) since 2026-12-22 |
| Zigbee | ZBDongle-E on `COM3`, driven by Zigbee2MQTT 2.x (`ember` adapter); `SNZB-04P` (door contact) and `SNZB-03P` (motion) joined ([evidence, 21 Dec](../evidence/sonoff-w6-21dec.md)). The smart plug, a SONOFF `S60ZBTPF`, joined on 2026-12-30 |
| Phase 1: Home Assistant OS + ZHA | **Passed on 2026-12-30:** 10 door openings out of 10 verified, 112 to 405 ms, in a virtual machine, a setup accepted by ChinaPC for the first functional tests. The automation also worked again after an abrupt stop of the virtual machine, a simulated power loss ([evidence](../evidence/chinapc-phase1-30dec.md)) |
| Phase 2: Zigbee2MQTT + Mosquitto, compared with ZHA | **Zigbee2MQTT run passed on 2026-12-30:** 10 door openings out of 10 verified, 48 to 59 ms. Two earlier runs that day failed (5 and 9 of 10) because of OpenBridge's own test tool, since fixed ([evidence](../evidence/chinapc-phase2-30dec.md)). Median delay 52 ms, against 152 ms with ZHA the same day, under conditions that were not identical ([comparison](../evidence/chinapc-phase1-30dec.md)) |
| Phase 3: power loss and auto-boot | **Passed on 2026-12-31, 3 real cuts of 3,** with Home Assistant OS started from a USB drive: the W6 started without its button and the door switched the plug on again (58, 74 and 76 ms). Everything was available 11 to 13 minutes after the cut. After the second cut, the W6 started only when it was plugged in a second time, cause unknown ([evidence](../evidence/chinapc-phase3-31dec.md)) |
| Phase 4: OpenBridge end to end | **Passed on 2026-12-30, 2 runs of 2,** on the real plug through Home Assistant and Zigbee2MQTT: consent refusal, change with independent read-back, exact Undo, safety refusal ([evidence](../evidence/chinapc-phase4-30dec.md)). The same checks had passed on 2026-12-21 against the AirGradient ONE ([evidence](../evidence/airgradient-phase4-21dec.md)). Not run under ZHA |
| Day 14 report | [Written](chinapc/DAY_14_REPORT.md): the four phases passed, phase 3 one day after day 14 |
| Day 30 report | In progress, not closed ([draft](chinapc/DAY_30_REPORT.md)) |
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
