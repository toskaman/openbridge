# RetroGear × OpenBridge

> 🇫🇷 [Lire en français](RETROGEAR.fr.md)

<p align="center">
  <a href="https://retrogear.gg/?ref=openbridge-github"><img src="../assets/readme/partner-retrogear.svg" width="100%" alt="Official hardware partner: RetroGear, Europe's handheld specialist sending returned Anbernic emulation handheld devices to the OpenBridge test bench"></a>
</p>

Good hardware deserves more than one life. Not every piece of technology needs to be replaced when something newer comes along. Sometimes, it just needs a little attention, an upgrade or someone willing to give it another go. That's the idea behind [RetroGear](https://retrogear.gg/?ref=openbridge-github). Based in the Netherlands, RetroGear specialises in retro gaming handhelds, from modern emulation devices by brands like Anbernic, Miyoo and TrimUI to refurbished and custom-modded Game Boys. What makes them particularly interesting is their focus on Circular Tech: they refurbish, repair, upgrade and modify devices, and even offer a trade-in programme so older handhelds can find a new owner instead of sitting forgotten in a drawer. Waste less. Play more.

[Explore their handheld collection](https://retrogear.gg/en/collections/emulation-handhelds?ref=openbridge-github).

| Hardware | Role in OpenBridge |
|---|---|
| **Returned Anbernic emulation handheld devices** (unchecked customer returns, pending arrival) | Reference retro gaming handheld targets on the French OpenBridge test bench for OS configuration inspection, USB HID / Bluetooth / Wi-Fi interoperability, cross-device controller and display routing, and open-source connector validation. |

## Summary

Netherlands Circular Tech retro gaming specialist sending returned Anbernic handhelds (PostNL `LA081128279NL` created 2026-12-21). Pending arrival; no real-hardware results claimed beforehand.

## Status

| Step | Status |
|---|---|
| Partnership confirmed by RetroGear (Netherlands, CTO Jorne) | Done |
| Initial batch of returned Anbernic handheld devices (unchecked customer returns) | Shipment created 2026-12-21 (PostNL `LA081128279NL`, pending arrival; support contact `support@retrogear.gg`; no real-hardware test results claimed before arrival) |
| Bench evaluation & integration guides (Linux/Android OS, HID/BLE/Wi-Fi, MIT/Apache-2.0 connectors) | Planned (starts once the Anbernic units arrive on the French test bench) |
| Future collaboration expansion (Miyoo, TrimUI, and Android-based handhelds) | Planned if the initial Anbernic batch works well for both sides |

## Planned test bench scope (pending hardware arrival)

The returned Anbernic handheld devices are currently on their way to our French OpenBridge test bench. **No test results are claimed before the hardware arrives.** Once the units arrive, our evaluation will focus on:

- **Hardware intake & OS configuration inspection:** Triage and boot each returned Anbernic unit, documenting stock and community Linux or Android OS configurations, USB gadget modes, ADB/SSH developer interfaces, and board revisions.
- **Linux, Android, HID, BLE and Wi-Fi interoperability:** Verify USB HID gamepad and input enumeration, Bluetooth Low Energy (BLE) pairing and telemetry, and local Wi-Fi connectivity across desktop and embedded hosts.
- **Cross-device controls & OpenBridge routing:** Connect handheld controls and state telemetry into OpenBridge so Anbernic inputs can drive or coordinate other devices on the bench.
- **Integration guides & open-source connectors:** Publish reproducible setup guides and permissive MIT / Apache-2.0 connectors backed by public CI telemetry checks.
- **Optional 2D/3D product demo video:** Produce an optional 2D/3D integration demonstration video once real-hardware runs are completed and verified.
- **Future collaboration path:** Expand bench coverage to Miyoo, TrimUI, and Android-based handhelds if this initial Anbernic batch works well for both sides.

## What OpenBridge committed to

- Credit RetroGear as a hardware partner, with links to [retrogear.gg](https://retrogear.gg/?ref=openbridge-github) and [RetroGear's emulation handhelds collection](https://retrogear.gg/en/collections/emulation-handhelds?ref=openbridge-github), in the README, the hardware compatibility report, the partner page and the project website (checked in CI, see [COMMITMENTS.md](COMMITMENTS.md)).
- Never publish or claim test results that were not measured on the real hardware after arrival on the test bench.

## YouTube & Demo Film Checklist (Upon Anbernic Arrival)

Use this checklist before uploading or publishing the updated OpenBridge demo film once the returned Anbernic handheld units arrive on the French test bench:

- [ ] **Video description tracking link:** Include `https://retrogear.gg/?ref=openbridge-youtube` (and optionally `https://retrogear.gg/en/collections/emulation-handhelds?ref=openbridge-youtube`) in the YouTube description of the OpenBridge demo videos.
- [ ] **Re-shoot / finalize demo film:** The current YouTube film (`https://youtu.be/EU9ymzJjFwE`) predates the physical Anbernic hardware. Once the returned Anbernic units arrive and are integrated on the bench, add the **RetroGear** logo to the film partner lineup and record and publish the updated OpenBridge demo film showing real handheld hardware in action.
- [ ] **2D/3D clips & media sharing:** Send the final video and 2D/3D clip links to RetroGear (`Jorne`) so they can reuse them on their website and social channels.

**Ready-to-paste YouTube description snippet:**

> Hardware partner: RetroGear (Europe's retro gaming & Circular Tech handheld specialist)
> Store: https://retrogear.gg/?ref=openbridge-youtube
> Emulation handhelds collection: https://retrogear.gg/en/collections/emulation-handhelds?ref=openbridge-youtube
