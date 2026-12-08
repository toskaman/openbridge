# Kalea Informatique × OpenBridge

> 🇫🇷 [Lire en français](KALEA.fr.md)

<p align="center">
  <a href="https://www.kalea-informatique.com/"><img src="../assets/readme/partner-kalea.svg" width="100%" alt="Official hardware partner: Kalea Informatique, 7-port USB hub with an on/off button per port for the OpenBridge test bench"></a>
</p>

**[Kalea Informatique](https://www.kalea-informatique.com/)** is a French brand that has designed, selected and
distributed computer and electronic components since 2006: network cards, storage controllers and enclosures, USB and
serial interfaces, KVM switches and cables. Kalea Informatique is sending OpenBridge a USB hub for the test bench.

| Hardware | Role in OpenBridge |
|---|---|
| **7-port USB hub with an on/off button per port** (model to be confirmed) | Keeps the bench's USB devices (ESP32 boards, the Zigbee dongle, Android phones over ADB) plugged in at once, and lets each one be powered off and restarted on its own, without unplugging the others. |

## Status

| Step | Status |
|---|---|
| Partnership confirmed by Kalea Informatique | Done, 4 Dec 2026 |
| Hub received | Planned / pending hardware delivery |
| Used on the test bench | Planned, after delivery |

## What OpenBridge committed to

- Credit Kalea Informatique as a hardware partner, with a link to
  [kalea-informatique.com](https://www.kalea-informatique.com/), in the README, the hardware compatibility report and
  the project website (checked in CI, see [COMMITMENTS.md](COMMITMENTS.md)).
- Never publish results that were not measured on the real hardware.
