# OpenBridge roadmap

> 🇫🇷 [Lire en français](ROADMAP.fr.md)

Where OpenBridge is going next, and where partners can steer it. Priorities move with the hardware that
partners provide: **a device on the bench moves to the top of the list.**

Status legend: 🟢 shipped · 🟡 in progress · 🔵 next · ⚪ later / concept

## Now

| | Item | Status |
|---|---|---|
| 🕶️ | **ENGO smart glasses (ActiveLook):** the real ENGO 3 Photochromic is on the bench: Bluetooth link, menus, notifications and the VoiceAI Oracle tested on 26-27 Nov 2026, the industrial screens filmed on 3 Dec 2026 ([evidence](evidence/engo3-industrial-03dec.md)). Next: the wearer's own taps on camera, latency and battery benchmarks on the physical pair. | 🟡 on the bench |
| 🖥️ | **Elecrow CrowPanel Advance 4.3 (ESP32-S3) + ESP32-H2:** OpenBridge control panel on the touch screen, then Matter / Thread tests, published as [notes for Elecrow](partners/elecrow/ESP32-H2_MATTER_THREAD.md). [Partner page](partners/ELECROW.md) | 🟡 in progress |
| 📊 | **Public benchmark reports per device:** latency, success rate, refusal correctness, linked to CI runs. [Reports](benchmark/devices/README.md): emulator runs in CI (`python -m dev.device_bench --check`, artifact `device-bench`) plus recorded real-hardware runs. Next: more devices, and timed runs on real hardware for each. | 🟡 first reports |
| 🏠 | **Home Assistant bridge:** lights, plugs, thermostats, media players, blinds, locks and robots known to Home Assistant (Matter, Zigbee and Thread included), with consent, read-back and exact Undo. [Guide](HOME_ASSISTANT.md) | 🟢 shipped, verified on a real Home Assistant (demo devices) |
| 🧰 | **Partner integration kit:** `openbridge partner new` scaffolds an adapter, an emulator and passing tests. [Guide](INTEGRATE_YOUR_DEVICE.md) | 🟢 shipped |
| 🤝 | **Partner program:** one adapter, one emulator and one test suite per partner device, with a verified compatibility report. | 🟡 open |
| 📥 | **Install in one command** (Windows, Linux, macOS, Docker), tested on fresh machines in CI; public downloads run the demo edition (public models only). [Contributing](../.github/CONTRIBUTING.md) | 🟢 shipped in 0.6.0 |

## Everyday use: install, first steps, clear feedback

What makes OpenBridge easy to start and pleasant to live with. Tracked as GitHub issues with the `ux` label.

| | Item | Status |
|---|---|---|
| 📱 | **Custom screens on the Companion** (tabs, sections, switches, sliders, theme) and **editing them on the phone** | 🟢 shipped, real phone run ([evidence](evidence/companion-layout-v3-28nov.md)) |
| 💬 | **Plain messages in the screen's language** (FR/EN) instead of route codes; idle devices re-checked instead of refused | 🟢 shipped |
| ⬆️ | **Companion updates from the PC** (version reported, automatic `adb install -r` when attached) | 🟢 shipped |
| 🔎 | **Automatic read-only probe after discovery** (volume range, apps, screen): features are ready without a manual step | 🟢 shipped |
| 📚 | **Task tutorials** with real screenshots ([docs/tutorials](tutorials/README.md)) | 🟢 first four |
| 🧪 | **Nightly hardware bench**: install the APK, apply a screen, press, screenshot, compare, on a real phone through the Windows bridge | 🟡 script shipped, schedule next |
| 🔗 | **QR-code pairing**: the PC shows a QR, the Companion scans it (no code typing) | 🟢 shipped (Companion 0.17) |
| 📦 | **Signed Companion releases** on GitHub Releases, then F-Droid | 🟡 release workflow shipped, F-Droid next |
| 📺 | **Layout v3 on Android TV and Wear OS hardware** (rendered, D-pad and round-screen runs) | 🔵 next, hardware on hand |
| 🗂️ | **Device profiles as JSON** (recipes per model without Python), contributed by the community | 🟢 shipped ([guide](DEVICE_PROFILES.md)) |
| 📡 | **Google Cast and DLNA media** for the TVs and speakers discovery already sees (SSDP / mDNS): play/pause/stop/next/previous, load one media URL, volume/mute with exact Undo. Verified against wire-level emulators (TLS CASTV2 with an independent codec, HTTP SOAP with description through the real SSDP parser), through the primitives stack and via Home Assistant `media_player` entities ([evidence](evidence/cast-dlna-wire-emulation-12dec.md)); next: one real receiver and one real renderer on the bench LAN | 🟢 shipped, hardware run pending |
| 🆕 | **"What's new" inside the app** (PC and Companion) | 🟢 shipped |

## Next

| | Device family | Planned integrations | Status |
|---|---|---|---|
| 🏠 | Smart home standards | Native Matter controller (ESPHome lights: adapter written, emulator-validated, hardware pending; Matter, Thread and Zigbee devices already work through the Home Assistant bridge) | 🔵 |
| 🌐 | Networking | More ISP boxes (OpenWrt and FRITZ!Box: read-only adapters written, emulator-validated, hardware pending) | 🔵 |
| 📺 | Screens | Tizen + webOS TV companions (one web kit), more Android TV / Google TV models, set-top boxes, projectors, soundbars. [Platform plan](COMPANION_PLATFORMS.md) | 🔵 |
| ⌚ | Wearables | More smart glasses and HUDs, rings, fitness sensors, more Wear OS watches | 🔵 |
| 📱 | Companion OSes | Linux tray client first, then the Swift core (iOS + macOS), AAOS variant, Playdate prototype. [Platform plan](COMPANION_PLATFORMS.md) | 🔵 |
| 🤖 | Robots | More robot vacuum and mop brands, lawn mowers, pool robots | 🔵 |

Already built and tested, waiting for more real hardware: capability transplant, control migration, workflow
composer, adaptive routing, device diagnostics, portable dashboards (see the [README](../README.md)).

## Later

| | Item | Status |
|---|---|---|
| 📡 | **OpenBridge without a PC:** devices use each other directly through a made-to-measure, self-updating client and an OpenBridge server over the internet. [Concept](concepts/PC_LESS_OPENBRIDGE.md) | ⚪ concept |
| 🚗 | Mobility: EV chargers, automotive and e-bike interfaces | ⚪ |
| 🏭 | Industry: gateways and test benches. First step shipped: [industrial HUD](INDUSTRIAL_HUD.md) on ENGO glasses (MQTT, HTTP webhook, Modbus TCP read-only) | 🟡 |

## What partners can influence

- **Priority:** your device category moves up as soon as hardware is on the bench.
- **Feature focus:** which cross-device features are built first for your product.
- **Test and benchmark scenarios:** the cases that matter to your QA and your customers.
- **Publication:** what is published, and when. Material shared under NDA stays private.
- **Emulator depth:** how faithfully your device is modelled for your developers, QA and sales demos.

Have a device that should be on this list? → [Partner program](partners/README.md) ·
**[info@lepcpro.fr](mailto:info@lepcpro.fr?subject=OpenBridge%3A%20Roadmap)** ·
[Partner requests on Discussions](https://github.com/toskaman/openbridge/discussions)

<sub>This roadmap states intentions, not commitments or dates. See the [changelog](../CHANGELOG.md) for what has shipped.</sub>
