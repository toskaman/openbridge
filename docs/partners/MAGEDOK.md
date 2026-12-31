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
| **16-inch 2K industrial monitor** (permanent donation for the continuous Windows and Linux CI/CD testbed; tracked shipment sent 2026-12-17; on the bench by 2026-12-21, receipt confirmed 2026-12-22) | Reference display on the OpenBridge Windows and Linux CI/CD testbed for multi-OS display automation, local cross-device dashboard and HUD projection, and continuous CI stability and telemetry validation. |

## Summary

16-inch 2K industrial monitor permanently donated for continuous Windows/Linux CI/CD display automation. On the bench by 2026-12-21, receipt confirmed 2026-12-22. It is attached to the ChinaPC W6 and its identity and display modes are recorded ([evidence](../evidence/magedok-w6-21dec.md)). On 2026-12-30, changing the resolution, turning the picture to portrait and showing the OpenBridge dashboard full screen were tested on the real monitor under Windows. The monitor's EDID was checked with Linux tools, and the dashboard ran at 2560×1600 in a Linux virtual machine ([record](../evidence/magedok-linux-vm-30dec.md)). On 2026-12-31, its real touch panel worked in a Linux virtual machine, and portrait, 120 Hz timing, sleep and wake passed on a virtual screen with the monitor's own data ([record](../evidence/magedok-linux-vm-31dec.md)). The picture of the real panel has not been tested under Linux yet.

## Status

| Step | Status |
|---|---|
| Permanent hardware donation agreed with Magedok | Done |
| Tracked shipment | Received: sent 2026-12-17, on the bench by 2026-12-21, receipt confirmed 2026-12-22 |
| Bench intake: identity and display modes | Done 2026-12-21 on the W6 ([evidence](../evidence/magedok-w6-21dec.md)) |
| Linux: EDID check on the monitor's own data, and display stack in a virtual machine | Done 2026-12-30 ([record](../evidence/magedok-linux-vm-30dec.md)); not a test of the physical monitor |
| Linux: real touch panel, and portrait, 60/100/120 Hz timings, suspend and reconnection on a virtual screen | Done 2026-12-31 ([record](../evidence/magedok-linux-vm-31dec.md)); the picture of the real panel was not tested |
| Resolution, portrait rotation and full-screen dashboard on the real monitor, under Windows | Done 2026-12-30 ([record](../evidence/magedok-linux-vm-30dec.md)) |
| Linux setup guide | Draft ([guide](magedok/LINUX_SETUP.md)); steps on the physical monitor still to run |
| Picture of the real panel under Linux, 120 Hz and sleep and wake on the real panel, status views from other devices, and Windows/Linux CI stability & telemetry | Planned, not run yet |
| Technical feedback for the product team | Written 2026-12-30 ([feedback](magedok/TECHNICAL_FEEDBACK.md)) |
| Open-source MIT / Apache-2.0 deliverables, final setup guide, and demo video | Planned after physical verification on the testbed |

## Measured so far, and planned testbed scope

| Checked on the W6, 2026-12-21 | Result |
|---|---|
| Identity reported by the monitor (EDID) | `RTK0081`, name `MageCube-160B`, no serial number |
| Preferred mode | 2560×1600 at 120 Hz |
| Mode in use that day | 2560×1600 at 59.94 Hz (150% Windows scaling); no mode change was applied |

The full record, with what it does not cover, is in the [evidence file](../evidence/magedok-w6-21dec.md). An earlier
version of this page quoted the identity of another monitor, attached to another PC; that was a mistake.

**The list below is the full plan. Only the parts marked as done in the status table have been run.** OpenBridge plans to test and build:

- **Hardware intake & baseline inspection:** Document input interfaces, power behavior and physical mount setup (identity, EDID and display modes are already recorded, see above).
- **Multi-OS display automation:** Validate automated display detection, resolution and DPI scaling configuration, orientation switching, and wake/sleep control across Windows and Linux.
- **Local cross-device dashboard & HUD projection:** Drive local-first OpenBridge control dashboards and cross-device status/HUD views directly on the 16-inch 2K display with zero cloud lock-in.
- **Continuous Windows & Linux CI stability and telemetry:** Integrate the monitor into continuous Windows and Linux CI/CD bench workflows to measure reconnect stability, display state synchronization, and long-running engineering telemetry strictly from physical hardware runs.
- **Open-source MIT / Apache-2.0 deliverables:** Publish permissive MIT / Apache-2.0 display integration and automation tooling alongside a reproducible setup guide and technical feedback report.

## What OpenBridge committed to

- Credit Magedok as an official hardware partner, with links to [magedok.com](https://www.magedok.com/), in the README, the hardware compatibility report, the partner pages, and the project website (enforced in CI, see [COMMITMENTS.md](COMMITMENTS.md)).
- Never publish or claim test results, benchmarks, or telemetry that were not measured on the real 16-inch 2K industrial monitor.
- Share verified engineering feedback, documentation links, and finished demo video links with Magedok for mutual partner visibility.

## YouTube & Demo Film Checklist

Use this checklist when filming the next OpenBridge demo video and updating video links with the Magedok 16-inch 2K industrial monitor:

- [ ] **Partner lineup logo:** Add the **Magedok** logo (`docs/assets/partners/magedok-white.png` on dark backgrounds / `docs/assets/partners/magedok-black.png` on light backgrounds) to the next film partner lineup.
- [ ] **Real-hardware footage:** Film real **16-inch 2K industrial monitor** footage showing multi-OS display automation and local cross-device dashboard/HUD projection on the physical unit.
- [ ] **Update YouTube description line:** Include and update the `Magedok` status line under Official Hardware Partners (currently `• Magedok, 16-inch 2K industrial monitor (received, display tests planned): https://www.magedok.com/` in [CO_MARKETING.md](CO_MARKETING.md); update that note once verified and filmed).
- [ ] **Send finished video link:** Send the finished demo video link to Magedok.
- [ ] **Update repository & site video links:** Whenever publishing the new YouTube video, update the demo video URL in `README.md`, `README.fr.md`, `site/index.html`, `site/brief.html`, `docs/START_HERE.md`, and `docs/START_HERE.fr.md`.

## Media assets (22 December 2026 shoot)

Real-hardware footage of the received 16-inch Magedok monitor now exists and is inventoried in [`docs/media-proofs-2026-12-22.md`](../media-proofs-2026-12-22.md): Holo UI house-plan navigation by touch (`holo-ui-plan_175607.mp4`, `holo-ui-views_175708.mp4`), Bridge Agent dashboard on the monitor (`holo-ui-orb_175736.mp4`, `still-orb-red.jpg`), plus proof stills. A dedicated partner photo/video set from the owner is still pending before any external send.
