# Orange Pi × OpenBridge

> 🇫🇷 [Lire en français](ORANGEPI.fr.md)

<p align="center">
  <a href="http://www.orangepi.org/"><img src="../assets/readme/partner-orangepi.svg" width="100%" alt="Official hardware partner: Orange Pi (Shenzhen Xunlong Software CO., Limited, Shenzhen, China), providing an Orange Pi 6 Plus single-board computer supporting Linux and Windows to the OpenBridge test bench"></a>
</p>

Local-first cross-device automation and continuous multi-OS testbeds rely on open, capable single-board computers rather than closed cloud hubs. Based in Shenzhen, China, [Orange Pi](http://www.orangepi.org/) (`Shenzhen Xunlong Software CO., Limited`) designs open-source single-board computers and development boards, including the [Orange Pi 6 Plus](http://www.orangepi.org/html/hardWare/computerAndMicrocontrollers/details/Orange-Pi-6-Plus.html) supporting both Linux and Windows. To support open-source hardware interoperability and multi-OS testbed validation, Orange Pi agreed on 2026-12-24 to provide an **Orange Pi 6 Plus** sample for the OpenBridge test bench; the sample was shipped on 2026-12-31 via tracked China Post shipment (not received yet; no real-hardware test results claimed before arrival).

[Explore Orange Pi](http://www.orangepi.org/) · [Orange Pi 6 Plus product page](http://www.orangepi.org/html/hardWare/computerAndMicrocontrollers/details/Orange-Pi-6-Plus.html).

| Hardware | Role in OpenBridge |
|---|---|
| **Orange Pi 6 Plus** (single-board computer / development board supporting Linux and Windows; agreed 2026-12-24, shipped 2026-12-31 via tracked China Post, pending arrival) | Single-board computer host on the OpenBridge test bench for hardware intake and interface inspection, Linux and Windows OS bring-up, OpenBridge runtime and cross-device automation validation, continuous CI/CD testbed runs, MIT/Apache-2.0 connector and integration guide authoring, and structured engineering feedback. |

## Summary

Hardware partner (`Shenzhen Xunlong Software CO., Limited`, Shenzhen, China) providing an Orange Pi 6 Plus single-board computer supporting Linux and Windows for the OpenBridge test bench. Agreed 2026-12-24; sample shipped 2026-12-31 via tracked China Post; not received yet, no real-hardware test results claimed before arrival.

## Status

| Step | Status |
|---|---|
| Partnership agreed with Shenzhen Xunlong Software CO., Limited (Shenzhen, China) | Done, 24 Dec 2026 |
| Tracked China Post shipment of the Orange Pi 6 Plus sample | Shipped, 31 Dec 2026 — not received yet; no real-hardware test results claimed before arrival |
| Hardware intake & interface inspection, Linux and Windows OS bring-up, and OpenBridge runtime / continuous CI/CD testbed validation | Planned (starts once the Orange Pi 6 Plus arrives on the test bench) |
| MIT/Apache-2.0 connector/integration guide, engineering feedback, and demo video / hackathon visibility | Planned after physical verification on the test bench |

## Planned test bench scope (pending hardware arrival)

The **Orange Pi 6 Plus** sample was shipped on 2026-12-31 via tracked China Post and has not arrived yet. **No test results are claimed before the hardware arrives.** Once the board arrives on the OpenBridge test bench, our evaluation will focus on:

- **Hardware intake & interface inspection:** Document the delivered board revision, power delivery, onboard I/O interfaces, and system identification upon physical arrival on the bench.
- **Linux and Windows OS bring-up:** Validate clean OS installation, boot reliability, networking, peripheral support, and local administration under both Linux and Windows.
- **OpenBridge runtime & continuous CI/CD testbed validation:** Deploy OpenBridge locally on the Orange Pi 6 Plus for cross-device automation workloads and integrate the board into continuous multi-OS CI/CD testbed runs.
- **MIT/Apache-2.0 connector & integration guide:** Publish a permissive MIT / Apache-2.0 connector and reproducible setup guide covering Linux and Windows configuration on the Orange Pi 6 Plus.
- **Engineering feedback:** Share structured, reproducible engineering feedback and verified real-hardware bench observations with Shenzhen Xunlong Software CO., Limited.
- **Demo video & hackathon visibility:** Showcase the real Orange Pi 6 Plus running OpenBridge in demonstration videos and physical hackathons once hardware validation is complete.

## What OpenBridge committed to

- Credit Orange Pi as an official hardware partner, with links to [orangepi.org](http://www.orangepi.org/) and the [Orange Pi 6 Plus](http://www.orangepi.org/html/hardWare/computerAndMicrocontrollers/details/Orange-Pi-6-Plus.html) product page, in the README, the hardware compatibility report, the partner page, and the project website (checked in CI, see [COMMITMENTS.md](COMMITMENTS.md)).
- Never publish or claim test results, benchmarks, or hardware variants that were not physically verified on the real Orange Pi 6 Plus after arrival on the test bench.
- Share verified engineering feedback, reproducible integration documentation, and demonstration media with Shenzhen Xunlong Software CO., Limited once testing is complete.

## Media & Visibility Checklist (Upon Hardware Arrival)

Use this checklist before publishing bench demonstrations, photos, or videos once the Orange Pi 6 Plus arrives on the test bench:

- [ ] **Partner links in descriptions:** Include `http://www.orangepi.org/` and `http://www.orangepi.org/html/hardWare/computerAndMicrocontrollers/details/Orange-Pi-6-Plus.html` in the description of OpenBridge demo videos featuring the Orange Pi 6 Plus.
- [ ] **Real-hardware demo recording:** Capture real-hardware footage of Linux and Windows OS bring-up, OpenBridge cross-device automation, and CI/CD testbed execution on the Orange Pi 6 Plus, and include the **Orange Pi** brand credit in the partner lineup.
- [ ] **Partner sharing:** Share final demo clips, photos, and engineering feedback links with Shenzhen Xunlong Software CO., Limited once real-hardware verification is complete.

**Ready-to-paste YouTube description snippet:**

> Hardware partner: Orange Pi (Orange Pi 6 Plus single-board computer)
> Website: http://www.orangepi.org/ | Product: http://www.orangepi.org/html/hardWare/computerAndMicrocontrollers/details/Orange-Pi-6-Plus.html

## YouTube & Demo Film Checklist (Upon Hardware Arrival)

Use this checklist when filming the next OpenBridge demo video and updating video links after the Orange Pi 6 Plus arrives:

- [ ] **YouTube description line:** Include `• Orange Pi, Orange Pi 6 Plus single-board computer supporting Linux and Windows (shipped 2026-12-31, not received yet): http://www.orangepi.org/ | http://www.orangepi.org/html/hardWare/computerAndMicrocontrollers/details/Orange-Pi-6-Plus.html` in the YouTube description under Official Hardware Partners (see the full master template in [CO_MARKETING.md](CO_MARKETING.md)).
- [ ] **Film & hardware shots:** Add the **Orange Pi** logo to the partner lineup and record real hardware footage of the Orange Pi 6 Plus running OpenBridge on Linux and Windows once the board arrives and is tested, then share the updated video clips with Orange Pi.
- [ ] **Update GitHub video links:** Whenever publishing the new YouTube video, update the demo video URL in `README.md`, `README.fr.md`, `site/index.html`, `site/brief.html`, `docs/START_HERE.md`, and `docs/START_HERE.fr.md`.

## Contact

For partnership coordination, media assets, or technical follow-up regarding this evaluation, contact [info@lepcpro.fr](mailto:info@lepcpro.fr).
