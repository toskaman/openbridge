# LattePanda by DFRobot × OpenBridge

> 🇫🇷 [Lire en français](LATTEPANDA.fr.md)

<p align="center">
  <a href="https://www.lattepanda.com/"><img src="../assets/readme/partner-lattepanda.svg" width="100%" alt="Official hardware partner: LattePanda by DFRobot, LattePanda 3 Delta x86 single-board computer for the OpenBridge test bench"></a>
</p>

**[LattePanda](https://www.lattepanda.com/)** makes x86 single-board computers that run full Windows or Linux, with an
Arduino co-processor on the board. LattePanda is a brand of **[DFRobot](https://www.dfrobot.com/)** (Shanghai), which
has built open-source hardware for makers, education and industry since 2008. The LattePanda team is sponsoring
OpenBridge a **[LattePanda 3 Delta](https://www.lattepanda.com/lattepanda-3-delta)**, to keep on the test bench.

| Hardware | Main specs |
|---|---|
| **[LattePanda 3 Delta](https://www.lattepanda.com/lattepanda-3-delta)** | Intel Celeron N5105 (4 cores, up to 2.9 GHz), 8 GB LPDDR4, 64 GB eMMC, M.2 slots, Intel Wi-Fi 6 + Bluetooth 5.2, Gigabit Ethernet, HDMI 2.0b and DisplayPort over USB-C, ATmega32U4 co-processor (Arduino Leonardo compatible), 125 × 78 × 16 mm, Windows 10/11 or Ubuntu |

Specs from the [official LattePanda documentation](https://docs.lattepanda.com/content/3rd_delta_edition/specification/).

## What it will do in OpenBridge

Planned, nothing below has been measured yet:

- **The ENGO glasses over the board's own Bluetooth.** The bench PC has no Bluetooth, so the ENGO 3 link goes through the
  Android Companion today. The 3 Delta's Bluetooth 5.2 lets OpenBridge hold the link directly
  (`openbridge glasses run`), and the two paths can then be compared (latency, tap delay, reconnection).
- **A small site gateway for the [industrial HUD](../INDUSTRIAL_HUD.md).** OpenBridge, its MQTT broker, the HTTP
  webhook and the Modbus TCP poller on one x86 board, the way a factory would run it: a box on the line, not a laptop.
- **Real inputs on the Arduino pins.** The ATmega32U4 can read a physical acknowledge button, a door contact or a
  sensor, and hand them to OpenBridge as site events.
- **A reproducible setup guide** for the board (OS, OpenBridge install, Bluetooth, start on boot) and a benchmark run
  next to the other bench machines.

## Status

| Step | Status |
|---|---|
| Sponsorship offered by the LattePanda team (DFRobot) | Done, 3 Dec 2026 |
| LattePanda 3 Delta received | Planned / pending hardware delivery |
| ENGO link over the board's Bluetooth | Planned |
| Industrial HUD gateway on the board | Planned |
| Setup guide and benchmark | Planned, published once measured |

## What OpenBridge committed to

- Credit LattePanda by DFRobot as a hardware partner, with links to [lattepanda.com](https://www.lattepanda.com/) and the
  [LattePanda 3 Delta](https://www.lattepanda.com/lattepanda-3-delta) page, in the README, the hardware compatibility report and the project website (checked
  in CI, see [COMMITMENTS.md](COMMITMENTS.md)).
- Help in return with practical applications, testing, documentation and reproducible experiments on the board.
- Never publish results that were not measured on the real board. "Planned" stays "planned".

## Contact

Hardware partnership: [info@lepcpro.fr](mailto:info@lepcpro.fr).
