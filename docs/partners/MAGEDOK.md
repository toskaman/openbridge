# Magedok × OpenBridge

> 🇫🇷 [Lire en français](MAGEDOK.fr.md)

<p align="center">
  <a href="https://www.magedok.com/">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="../assets/partners/magedok-white.png">
      <source media="(prefers-color-scheme: light)" srcset="../assets/partners/magedok-black.png">
      <img alt="Magedok logo" src="../assets/partners/magedok-black.png" height="48">
    </picture>
  </a>
</p>

<p align="center">
  <a href="https://www.magedok.com/"><img src="../assets/readme/partner-magedok.svg" width="100%" alt="Official hardware partner: Magedok, 16-inch 2K industrial monitor donated permanently for the continuous Windows and Linux CI/CD testbed"></a>
</p>

Local-first device orchestration benefits from dedicated, durable displays that stay online continuously across operating systems without relying on cloud dashboards. [Magedok](https://www.magedok.com/) designs portable and industrial monitors engineered for sustained workstation, embedded, and field workloads. Magedok has permanently donated a **16-inch 2K industrial monitor** to remain on the OpenBridge continuous Windows and Linux CI/CD testbed.

[Explore Magedok displays](https://www.magedok.com/).

| Hardware | Role in OpenBridge |
|---|---|
| **16-inch 2K industrial monitor** (permanent donation for the continuous Windows and Linux CI/CD testbed; dispatched 2026-12-17 via Amazon Logistics, tracking `FR3310287056`, estimated ~3 days; in transit / pending arrival) | Reference display on the OpenBridge Windows and Linux CI/CD testbed for multi-OS display automation, local cross-device dashboard and HUD projection, and continuous CI stability and telemetry validation. |

## Status

| Step | Status |
|---|---|
| Permanent hardware donation agreed with Magedok (Benny Xu, Senior Sales Manager) | Done |
| Shipment via Amazon Logistics (tracking `FR3310287056`, estimated ~3 days) | Dispatched on 2026-12-17 (in transit / pending arrival; no real-hardware test results claimed before delivery) |
| Bench intake, multi-OS display automation, local dashboard/HUD projection, and Windows/Linux CI stability & telemetry | Planned (starts once the 16-inch 2K industrial monitor arrives on the testbed) |
| Open-source MIT / Apache-2.0 deliverables, reproducible setup guide, engineering feedback, and demo video | Planned after physical verification on the testbed |

## Planned testbed scope (in transit / pending arrival)

> **2026-12-21 update:** the estimated delivery window (~3 days from the 2026-12-17 dispatch, Amazon Logistics
> `FR3310287056`) has passed with no arrival recorded on the bench. An owner follow-up (tracking check) is
> prepared; until the monitor arrives and is received, everything below stays planned and no real-hardware
> result is claimed.

The **16-inch 2K industrial monitor** was dispatched on **2026-12-17** via **Amazon Logistics** (tracking **`FR3310287056`**, estimated ~3 days) as a permanent donation for the continuous Windows and Linux CI/CD testbed. **No real-hardware test results, benchmarks, or measurements are claimed prior to delivery.** Once the monitor arrives on the bench, OpenBridge plans to test and build:

- **Hardware intake & baseline inspection:** Document exact panel identification, EDID capabilities, native 2K resolution and refresh modes, input interfaces, power behavior, and physical mount setup upon arrival.
- **Multi-OS display automation:** Validate automated display detection, resolution and DPI scaling configuration, orientation switching, and wake/sleep control across Windows and Linux.
- **Local cross-device dashboard & HUD projection:** Drive local-first OpenBridge control dashboards and cross-device status/HUD views directly on the 16-inch 2K display with zero cloud lock-in.
- **Continuous Windows & Linux CI stability and telemetry:** Integrate the monitor into continuous Windows and Linux CI/CD bench workflows to measure reconnect stability, display state synchronization, and long-running engineering telemetry strictly from physical hardware runs after delivery.
- **Open-source MIT / Apache-2.0 deliverables:** Publish permissive MIT / Apache-2.0 display integration and automation tooling alongside a reproducible setup guide and technical feedback report.

## What OpenBridge committed to

- Credit Magedok as an official hardware partner, with links to [magedok.com](https://www.magedok.com/), in the README, the hardware compatibility report, the partner pages, and the project website (enforced in CI, see [COMMITMENTS.md](COMMITMENTS.md)).
- Never publish or claim test results, benchmarks, or telemetry that were not measured on the real 16-inch 2K industrial monitor after delivery.
- Share verified engineering feedback, documentation links, and finished demo video links with Benny Xu (`sales@magedok.com`) for mutual partner visibility.

## YouTube & Demo Film Checklist (Upon Monitor Arrival)

Use this checklist when filming the next OpenBridge demo video and updating video links once the Magedok 16-inch 2K industrial monitor arrives:

- [ ] **Partner lineup logo:** Add the **Magedok** logo (`docs/assets/partners/magedok-white.png` on dark backgrounds / `docs/assets/partners/magedok-black.png` on light backgrounds) to the next film partner lineup.
- [ ] **Real-hardware footage:** Film real **16-inch 2K industrial monitor** footage once delivered, showing multi-OS display automation and local cross-device dashboard/HUD projection on the physical unit.
- [ ] **Update YouTube description line:** Include and update the `Magedok` status line under Official Hardware Partners (currently `• Magedok, 16-inch 2K industrial monitor (in transit via Amazon Logistics FR3310287056, pending arrival): https://www.magedok.com/` in [CO_MARKETING.md](CO_MARKETING.md); replace the in-transit note only after physical delivery and filming).
- [ ] **Send finished video link:** Send the finished demo video link to **Benny Xu** (`sales@magedok.com`).
- [ ] **Update repository & site video links:** Whenever publishing the new YouTube video, update the demo video URL in `README.md`, `README.fr.md`, `site/index.html`, `site/brief.html`, `docs/START_HERE.md`, and `docs/START_HERE.fr.md`.
