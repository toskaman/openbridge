# ELMICRO Computer × OpenBridge

> 🇫🇷 [Lire en français](ELMICRO.fr.md)

<p align="center">
  <a href="https://elmicro.com/"><img src="../assets/readme/partner-elmicro.svg" width="100%" alt="Official hardware partner: ELMICRO Computer (Leipzig, Germany), providing a LAWICEL CANUSB USB-to-CAN interface adapter set with OBD-II cable from its Open-Source support pool to the OpenBridge test bench"></a>
</p>

Industrial and automotive CAN bus diagnostics and telemetry should be accessible through open, deterministic local interfaces rather than closed cloud ecosystems. Based in Leipzig, Germany, [ELMICRO Computer](https://elmicro.com/) (`ELMICRO Computer GmbH & Co. KG`) specializes in embedded development tools and industrial bus interfaces, including the [LAWICEL CANUSB](https://www.canusb.com/) USB-to-CAN adapter. To support open-source hardware interoperability, ELMICRO Computer has agreed to provide a **LAWICEL CANUSB** USB-to-CAN interface adapter set with OBD-II cable from ELMICRO's Open-Source support pool via DHL, with no return or payment obligation (accepted 2026-12-15; not received yet).

[Explore ELMICRO Computer](https://elmicro.com/) · [LAWICEL CANUSB product documentation](https://www.canusb.com/).

| Hardware | Role in OpenBridge |
|---|---|
| **LAWICEL CANUSB USB-to-CAN interface adapter set with OBD-II cable** (to be provided from ELMICRO Computer's Open-Source support pool via DHL, no return or payment obligation, pending arrival) | Reference USB-to-CAN hardware bridge on the OpenBridge test bench for Linux SocketCAN (`slcan` via `slcand` and `can-utils`), Windows VCP COM-port ASCII driver integration (`S0..S8`, `O`, `L`, `t`/`T`), strict Listen-Only (`L`) safety default on vehicle OBD-II buses (passive telemetry to ENGO HUD and Home Assistant), hardware-to-hardware loopback soak tests, and open-source connector validation. |

## Summary

German electronics partner providing a LAWICEL CANUSB USB-to-CAN adapter and OBD-II cable from its Open-Source support pool (no return obligation). Accepted 2026-12-15; no tracking received yet, hardware not arrived, no real-hardware test results claimed.

## Status

| Step | Status |
|---|---|
| Open-Source support pool allocation agreed with ELMICRO Computer GmbH & Co. KG (Leipzig, Germany) | Done, 15 Dec 2026 |
| DHL shipment of the LAWICEL CANUSB USB-to-CAN interface adapter set with OBD-II cable (no return or payment obligation) | Not received. No tracking information has reached us yet; no real-hardware test results claimed before arrival |
| Bench intake, Linux `slcan` / SocketCAN and Windows VCP ASCII driver integration, Listen-Only OBD-II telemetry, and loopback soak tests | Planned (starts once the LAWICEL CANUSB set arrives on the test bench) |
| MIT/Apache-2.0 connector, reproducible setup guide, engineering feedback, and authorized partner media clips | Planned after physical verification on the test bench |

## Planned test bench scope (pending hardware arrival)

The **LAWICEL CANUSB** USB-to-CAN interface adapter set with OBD-II cable is to be shipped via DHL from ELMICRO Computer's Open-Source support pool with no return or payment obligation. **No test results are claimed before the hardware arrives.** Once the adapter set arrives on the OpenBridge test bench, our evaluation will focus on:

- **Hardware intake & interface inspection:** Document the delivered LAWICEL CANUSB hardware revision, FTDI USB-to-serial enumeration, DB9 pinout, and OBD-II adapter cable wiring upon delivery.
- **Linux SocketCAN (`slcan` via `slcand` & `can-utils`):** Validate kernel `slcan` attachment with `slcand`, bitrate initialization, `can0` network interface bring-up, and frame capture/inspection using `can-utils` (`candump`, `cansniffer`, and `cansend` on isolated bench loops).
- **Windows VCP COM-port ASCII driver (`S0..S8`, `O`, `L`, `t`/`T`):** Build and verify deterministic serial framing over the Windows Virtual COM Port (VCP) driver using the LAWICEL ASCII command set (`S0..S8` bitrate selection, `O` normal open, `L` listen-only open, and `t`/`T` standard 11-bit and extended 29-bit frame parsing).
- **Strict Listen-Only (`L`) safety default on vehicle OBD-II buses:** Enforce Listen-Only mode (`L`) as the mandatory default whenever attached to live vehicle OBD-II buses so the adapter remains strictly passive (zero bus arbitration or ACK transmission), forwarding decoded passive telemetry locally to **ENGO HUD** and **Home Assistant**.
- **Hardware-to-hardware loopback soak tests:** Run continuous multi-hour hardware-to-hardware CAN loopback soak tests on an isolated bench bus to measure frame throughput, timestamp stability, buffer resilience, and zero-drop reliability across bitrate tiers (`S0..S8`).
- **Open-source connector & reproducible setup guide:** Release a permissive MIT / Apache-2.0 connector paired with a step-by-step reproducible setup guide covering Linux (`slcand` / `can-utils`), Windows VCP COM-port configuration, and safe passive OBD-II wiring.
- **Engineering feedback & media authorization:** Share structured engineering feedback and verified bench telemetry with ELMICRO Computer, and coordinate authorized product photos, bench demonstrations, and partner visibility assets showcasing LAWICEL CANUSB running with OpenBridge.

## What OpenBridge committed to

- Credit ELMICRO Computer as an official hardware partner, with links to [elmicro.com](https://elmicro.com/) and [canusb.com](https://www.canusb.com/), in the README, the hardware compatibility report, the partner page, and the project website (checked in CI, see [COMMITMENTS.md](COMMITMENTS.md)).
- Never publish or claim test results, benchmarks, or telemetry that were not measured on the real LAWICEL CANUSB hardware after arrival on the test bench.
- Respect partner media authorization guidelines and share verified engineering feedback, documentation links, and demonstration media with ELMICRO Computer for mutual visibility.

## Media & Visibility Checklist (Upon Hardware Arrival)

Use this checklist before publishing bench demonstrations, photos, or videos once the LAWICEL CANUSB set arrives on the test bench:

- [ ] **Partner links in descriptions:** Include `https://elmicro.com/` and `https://www.canusb.com/` in the description of OpenBridge demo videos featuring the LAWICEL CANUSB adapter.
- [ ] **Real-hardware demo recording:** Capture real-hardware footage of Linux `slcan` (`slcand` / `can-utils`) and Windows VCP ASCII (`S0..S8`, `O`, `L`, `t`/`T`) operation, loopback soak tests, and passive Listen-Only (`L`) telemetry to ENGO HUD / Home Assistant, and include the **ELMICRO Computer / LAWICEL CANUSB** brand credit in the partner lineup.
- [ ] **Partner media authorization & sharing:** Confirm media authorization with ELMICRO Computer and send final demo clips, photos, and engineering feedback links so ELMICRO Computer can reuse them on their website and communication channels.

**Ready-to-paste YouTube description snippet:**

> Hardware partner: ELMICRO Computer (LAWICEL CANUSB USB-to-CAN interface)
> Websites: https://elmicro.com/ | https://www.canusb.com/

## YouTube & Demo Film Checklist (Upon Hardware Arrival)

Use this checklist when filming the next OpenBridge demo video and updating video links after the LAWICEL CANUSB set arrives:

- [ ] **YouTube description line:** Include `• ELMICRO Computer, LAWICEL CANUSB USB-to-CAN interface adapter set with OBD-II cable (Open-Source support pool, not received yet): https://elmicro.com/ | https://www.canusb.com/` in the YouTube description under Official Hardware Partners (see the full master template in [CO_MARKETING.md](CO_MARKETING.md)).
- [ ] **Film & hardware shots:** Add the **ELMICRO Computer / LAWICEL CANUSB** logo to the partner lineup and record real hardware CAN telemetry and loopback soak-test footage once the adapter set arrives, then share the updated video clips with ELMICRO Computer.
- [ ] **Update GitHub video links:** Whenever publishing the new YouTube video, update the demo video URL in `README.md`, `README.fr.md`, `site/index.html`, `site/brief.html`, `docs/START_HERE.md`, and `docs/START_HERE.fr.md`.
