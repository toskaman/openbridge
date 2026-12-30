# Elecrow × OpenBridge

> 🇫🇷 [Lire en français](ELECROW.fr.md)

![Verified by OpenBridge — elecrow-crowpanel43-01](../assets/badges/verified-elecrow-crowpanel43-01.svg)

**[Elecrow](https://www.elecrow.com)** is an OpenBridge hardware partner. Elecrow designs and manufactures
open hardware for makers and product teams, including the CrowPanel range of ESP32 touch displays.

| Hardware | Role in OpenBridge |
|---|---|
| **[CrowPanel Advance 4.3-inch HMI (ESP32-S3)](https://www.elecrow.com/crowpanel-advance-4-3-hmi-esp32-800x480-ai-display-ips-touch-artificial-intelligent-screen.html)** | 800×480 IPS touch screen with an ESP32-S3, Wi-Fi and Bluetooth LE. Target: a wall-mounted or desk OpenBridge control panel that shows the controls OpenBridge creates, and runs the native ESP32 agent. |
| **ESP32-H2 wireless module** | Thread and Zigbee radio (IEEE 802.15.4) for the CrowPanel. Target: Matter over Thread and Zigbee testing, without going through a third-party hub. |

## Summary

CrowPanel Advance 4.3-inch HMI (ESP32-S3) verified on real hardware (`Verified by OpenBridge`, 5-6 Dec 2026). ESP32-H2 Matter/Thread tests are blocked by a function-switch fault on the first board; a replacement was shipped (tracked shipment, tracking received 2026-12-15) and its receipt is not confirmed.

## Status

| Step | Status |
|---|---|
| Partnership agreed | Done, 24 Nov 2026 |
| Reports sent to Elecrow | First progress report sent 2026-12-05; video of the function-switch fault sent 2026-12-09 |
| CrowPanel Advance 4.3 integration | Native IDF v5 sealed firmware + OpenBridge adapter (`ob-crowpanel-0.2`) verified on real board across USB (`COM7`) and Wi-Fi STA TCP (`p50 4.46 ms`) on 5–6 Dec (`Verified by OpenBridge`, 3 real-hardware runs / 2 distinct UTC days): tiles, taps, status, devices list, Approve/Reject confirm dialog, mic audio, NVS Wi-Fi `panel.set_wifi`, fast reconnects ([Day-1 USB](../evidence/crowpanel-43-05dec.md), [features](../evidence/crowpanel-43-features-05dec.md), [Wi-Fi dual transport](../evidence/crowpanel-43-wifi-06dec.md), [setup guide](../tutorials/06-crowpanel-control-panel.md)); earlier 4 Dec Hub/Bridge ESPHome template + `CrowPanelBridge` Web UI panel + offline French STT also verified ([Hub evidence](../evidence/elecrow-crowpanel-43-04dec.md), [template](elecrow/crowpanel-43.yaml), [secrets example](elecrow/secrets.yaml.example)). |
| ESP32-H2 Matter / Thread testing | Blocked. The module runs Espressif's ot_rcp; tests are blocked because on our CrowPanel the function switch needed for the module turns the board off. [ESP32-H2 notes](elecrow/ESP32-H2_MATTER_THREAD.md), [technical feedback](elecrow/TECHNICAL_FEEDBACK.md). Elecrow shipped a replacement CrowPanel Advance 4.3-inch HMI (without acrylic case; tracked shipment, tracking received 2026-12-15). Its receipt is not confirmed, so these tests stay blocked and nothing is claimed for the replacement unit. |
| Entry in the [hardware compatibility report](../HARDWARE_TEST_MATRIX.md) | Listed as partner with elecrow-crowpanel43-01 (5 Dec native runs) and crowpanel-advance-43-01 (4 Dec Hub/Bridge runs) |

As for every device, nothing is claimed before it is verified on the real hardware. Emulator results, if
any, are labelled as emulator results.

## Bench note: 11 December 2026 (no new panel verification)

The CrowPanel was part of a multi-vendor Wi-Fi bench on 11 December 2026, but no panel session was established.
This is a bench and environment note; it neither confirms nor invalidates the 5–6 December results.

| Check | Observed |
|---|---|
| COM7 (CH340) | Present on the PC |
| CrowPanelBridge token | Configured; LAN listener on 18799 |
| `crowpanel_ip` | `null` |
| Hub from the 18765 status API | 2 devices (Companion + offline emulator); no panel session |
| `/crowpanel/hub` on 18799 | 0 devices |
| `/crowpanel/scan` | Timed out after 30 s |
| `/crowpanel/push_message` | `400`; no panel IP was known |
| Panel IP | Not confirmed. An ARP host that did not answer ping or HTTP was not identified as the panel |

The complete receipt is in [the cross-device evidence](../evidence/wifi-cross-device-11dec.md). The last real panel
evidence remains [USB day 1](../evidence/crowpanel-43-05dec.md),
[features](../evidence/crowpanel-43-features-05dec.md) and
[Wi-Fi dual transport](../evidence/crowpanel-43-wifi-06dec.md).

### What would make the next bench easier

1. **One health object.** This is now implemented and unit-tested: `/api/v2/crowpanel/status` and `/crowpanel/hub`
   expose the same `health` object with `crowpanel_ip`, `last_scan`, `last_scan_at`, `state` and `reason`
   (`NO_PANEL` when no panel address is known). The hub's top-level `ok` mirrors `health.ok`: false for `NO_PANEL`
   or `NO_LISTENER`, true for `READY`. A no-panel push returns `409 NO_PANEL` instead of a generic `400`.
   The listener also refuses a second bind on its port. It was not re-run on the physical panel.
2. **A supported serial gateway.** The native USB path uses `serial_gateway.py` from the BridgeWindows-v4
   repository; package a supported command in OpenBridge, or pin the exact external version and path.
3. **Discovery.** Advertise the native panel over mDNS, or document the static IP / DHCP reservation expected by
   `OPENBRIDGE_CROWPANEL_IP`, so an operator does not have to infer the address.
4. **One listener per port.** Two server processes were listening on 18799 during the bench and exposed different
   hub counts (2 vs 0). Fail fast on a second bind, or expose which process owns the port.
5. **Keep the token path.** The token gate worked as intended; keep it mandatory and show the token source in the
   console without printing the value.

## How the panel works

The CrowPanel runs the OpenBridge ESP32 agent with a touch screen of up to 8 tiles, a list of up to 12 devices and
an Approve / Reject dialog, over an encrypted link to the PC ([firmware](https://github.com/toskaman/BridgeWindows-v4/tree/main/agents/esp32-ob/crowpanel),
[setup guide](../tutorials/06-crowpanel-control-panel.md)). It supports dual transport: plug via USB (`serial_gateway.py`) or provision NVS Wi-Fi once via `panel.set_wifi` so the panel connects directly to OpenBridge over LAN TCP when unplugged on a USB charger. In OpenBridge, `src/adapters/crowpanel.py` sends the tiles
and reads the taps, and `PanelLoop` binds each tile to a Python callable, so a tap on the panel can drive any device
OpenBridge controls. The panel can only show tiles and report taps: commands, files and the other agent methods are
refused by both the adapter and the firmware. `src/adapters/crowpanel_emulator.py` speaks the same protocol for tests
without the board.

The ESPHome version of the panel (the [template](elecrow/crowpanel-43.yaml)) reaches OpenBridge through the
`CrowPanelBridge` on port 18799 instead. ESPHome cannot use the encrypted link, so that bridge speaks plain HTTP with a
shared token: since 6 Dec 2026 its network port opens only when the PC knows the same token as the panel
(`OPENBRIDGE_CROWPANEL_TOKEN`, or the vault entry `crowpanel-bridge-token`, equal to `ob_hub_token` in the panel's
`secrets.yaml`), the token is read from the `X-OpenBridge-Token` header only, and `OPENBRIDGE_CROWPANEL_IP` refuses
every other address. Prefer the native firmware above when the panel's network is shared.

On 30 Dec 2026, setting and Undo of the ESPHome panel's backlight (brightness and power) were verified on the real panel
([record](../evidence/crowpanel-43-esphome-undo-30dec.md)). No headset was used.

### ESPHome panel: set the token on the PC (required since 6 Dec 2026)

If you use the ESPHome version of the panel, give OpenBridge the same value as `ob_hub_token` in the panel's
`secrets.yaml`. Otherwise OpenBridge opens no port 18799 and the panel can no longer connect.

```powershell
# Windows, recommended, from the OpenBridge folder: kept encrypted in the vault (asks for the value, nothing in the shell history)
python -c "import getpass; from src.fabric.credential_vault import Vault; Vault().put('crowpanel-bridge-token', getpass.getpass('ob_hub_token: '))"
# or, any system: an environment variable (PowerShell shown; Linux and macOS: export OPENBRIDGE_CROWPANEL_TOKEN=...)
setx OPENBRIDGE_CROWPANEL_TOKEN "<same value as ob_hub_token>"
```

Then restart OpenBridge. Its console says `[CrowPanelBridge] Listening on 0.0.0.0:18799 (token from vault, ...)`
(or `from environment`) when it worked, and `[CrowPanelBridge] No LAN listener: no token configured` when it did not.
Optional: `OPENBRIDGE_CROWPANEL_IP=<panel address>` refuses every other machine.

## What OpenBridge committed to

These commitments are tracked in [partners.json](partners.json) and checked in CI
([COMMITMENTS.md](COMMITMENTS.md)), so they cannot silently disappear.

1. **Partner credit.** Elecrow is listed as a hardware partner in the README partner section, with a direct
   link to the CrowPanel Advance 4.3-inch product page.
2. **Credit in the repository and reports.** Elecrow is credited, with a link to elecrow.com, in the
   [README](../../README.md), the [installation guide](../QUICKSTART.md) and the
   [hardware compatibility report](../HARDWARE_TEST_MATRIX.md), and on the project website.
3. **ESP32-H2 report.** A short technical report on the ESP32-H2 Matter and Thread testing, published in
   [elecrow/ESP32-H2_MATTER_THREAD.md](elecrow/ESP32-H2_MATTER_THREAD.md) once the tests are run.
4. **Media authorization.** See below.

## Media authorization

Granted on 24 November 2026 by the OpenBridge author: **Elecrow may reuse screenshots and videos from
OpenBridge integration demos on its official channels.**

A mention of "OpenBridge" with a link to https://github.com/toskaman/openbridge is appreciated. Demo footage
may show other brands' devices (TVs, watches, phones) in the background; those remain their owners'
trademarks.

## Contact

info@lepcpro.fr (English or French).
