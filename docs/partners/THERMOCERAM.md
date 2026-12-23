# ThermoCeram × OpenBridge

> 🇫🇷 [Lire en français](THERMOCERAM.fr.md)

<p align="center">
  <a href="https://thermoceram.fr/?ref=openbridge-github"><img src="../assets/readme/partner-thermoceram.svg" width="100%" alt="Official hardware partner: ThermoCeram, French connected dry-inertia electric radiator specialist providing an R&D long-term evaluation unit to the OpenBridge test bench"></a>
</p>

Electric heating does not need to depend on closed cloud ecosystems to be smart, efficient, and responsive. Based in France, [ThermoCeram](https://thermoceram.fr/?ref=openbridge-github) specializes in connected dry-inertia electric radiators (*radiateurs électriques connectés à inertie sèche*) designed for steady, comfortable thermal inertia. Rather than letting a 100% functional unit with a minor cosmetic transport impact go unused, ThermoCeram is placing a radiator on a permanent R&D long-term evaluation loan on the French OpenBridge test bench.

[Explore ThermoCeram connected dry-inertia electric radiators](https://thermoceram.fr/?ref=openbridge-github).

| Hardware | Role in OpenBridge |
|---|---|
| **Connected dry-inertia electric radiator** (`Radiateur électrique connecté à inertie sèche`, permanent R&D long-term evaluation loan, minor cosmetic transport impact, 100% functional, received 2026-12-22, intake planned) | Reference local thermal actuator on the French OpenBridge test bench for cloud-free LAN / MQTT / Matter regulation driven by environmental sensors and PCs, Windows and Linux CI test coverage, open-source connector validation, and reproducible engineering telemetry. |

## Summary

French connected dry-inertia electric radiator (`Alice white 2,000 W / TC-AL2000H-W`, permanent R&D long-term loan, GLS `00LJOUBN`). Received 2026-12-22; bench intake and LAN/MQTT/Matter testing planned, no results claimed beforehand.

## Status

| Step | Status |
|---|---|
| Permanent R&D long-term evaluation loan agreed with ThermoCeram (France) | Done |
| Model confirmation and shipment of the 100% functional unit (minor cosmetic transport impact) | Received (owner-confirmed 2026-12-22; confirmed model Alice white 2,000 W `TC-AL2000H-W`, GLS `00LJOUBN`; bench intake inspection next; no real-hardware test results claimed before measurement) |
| Bench intake, local LAN / MQTT / Matter thermal regulation, Windows/Linux CI tests, and MIT/Apache-2.0 connector | Planned (unit received 2026-12-22; not yet network-inspected or tested) |
| Reproducible setup guide, engineering telemetry publication, and authorized partner media clips | Planned after physical verification on the test bench |

## Planned test bench scope (received, intake pending)

> **2026-12-22 update:** radiator receipt confirmed by the owner on the French OpenBridge test bench.
> Model identification and network/interface intake have not started yet; everything below remains planned
> and no real-hardware test result is claimed before measurement.

The radiator has been **received** on a permanent R&D long-term evaluation loan (owner-confirmed **2026-12-22**). The unit has a minor cosmetic transport impact and is 100% functional. **No test results are claimed before measurement on the physical hardware.** Now that the radiator is on our French OpenBridge test bench, our planned evaluation will focus on:

- **Hardware intake & interface inspection:** Document the confirmed radiator model, firmware capabilities, local network protocols, and baseline electrical and functional behavior upon delivery.
- **Cloud-free local thermal regulation (LAN / MQTT / Matter):** Build and verify local control loops over LAN, MQTT, and Matter so room temperature regulation can be driven directly by local sensors and PCs without relying on external cloud services.
- **Windows & Linux CI tests:** Add reproducible automated test suites covering connector discovery, state polling, setpoint commands, and fault handling across Windows and Linux CI environments.
- **Open-source connector & reproducible setup guide:** Release a permissive MIT / Apache-2.0 connector paired with a step-by-step reproducible setup guide so developers and home-lab operators can replicate the local integration.
- **Engineering telemetry:** Collect and publish verified engineering telemetry (command latency, state synchronization, thermal setpoint tracking, and local uptime) strictly from measurements taken on the physical unit after arrival.
- **Partner visibility & media authorization:** Coordinate authorized product photos, bench demonstrations, and partner visibility assets showcasing ThermoCeram hardware running locally with OpenBridge.

## What OpenBridge committed to

- Credit ThermoCeram as a hardware partner, with links to [thermoceram.fr](https://thermoceram.fr/?ref=openbridge-github), in the README, the hardware compatibility report, the partner page, and the project website (checked in CI, see [COMMITMENTS.md](COMMITMENTS.md)).
- Never publish or claim test results, benchmarks, or telemetry that were not measured on the real radiator after arrival on the test bench.
- Respect partner media authorization guidelines and share verified engineering feedback, documentation links, and demonstration media with ThermoCeram for mutual visibility.

## Media & Visibility Checklist (Upon Radiator Arrival)

Use this checklist before publishing bench demonstrations, photos, or videos once the ThermoCeram radiator arrives on the French test bench:

- [ ] **Tracking link in descriptions:** Include `https://thermoceram.fr/?ref=openbridge-youtube` in the description of OpenBridge demo videos featuring the radiator.
- [ ] **Real-hardware demo recording:** Capture real-hardware footage of local LAN / MQTT / Matter thermal regulation driven by sensors and PCs without cloud, and include the **ThermoCeram** brand credit in the partner lineup.
- [ ] **Partner media authorization & sharing:** Confirm media authorization with ThermoCeram and send final demo clips, photos, and telemetry links so ThermoCeram can reuse them on their website and communication channels.

**Ready-to-paste YouTube description snippet:**

> Hardware partner: ThermoCeram (French connected dry-inertia electric radiators)
> Website: https://thermoceram.fr/?ref=openbridge-youtube

## YouTube & Demo Film Checklist (Upon Radiator Arrival)

Use this checklist when filming the next OpenBridge demo video and updating video links after the ThermoCeram radiator arrives:

- [ ] **YouTube description line:** Include `• ThermoCeram, Alice white 2,000 W (`TC-AL2000H-W`) connected dry-inertia electric radiator (R&D long-term loan received 2026-12-22, GLS `00LJOUBN`, bench intake planned): https://thermoceram.fr/` in the YouTube description under Official Hardware Partners (see the full master template in [CO_MARKETING.md](CO_MARKETING.md)).
- [ ] **Film & hardware shots:** Add the **ThermoCeram** logo to the partner lineup and record real hardware thermal-control footage once the radiator arrives, then share the updated video clips with Pierre Leblanc / ThermoCeram.
- [ ] **Update GitHub video links:** Whenever publishing the new YouTube video, update the demo video URL in `README.md`, `README.fr.md`, `site/index.html`, `site/brief.html`, `docs/START_HERE.md`, and `docs/START_HERE.fr.md`.
