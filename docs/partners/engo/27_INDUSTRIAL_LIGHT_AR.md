# 27. Industrial Light AR: ENGO glasses as a site screen

*ENGO × ActiveLook by Microoled × OpenBridge. Status: software complete and tested in the HUD Studio emulator and on
loopback; **not yet filmed on the real ENGO 3 pair** (same frames and link as the screens validated on 26-27 Nov 2026).*

## The idea

ActiveLook's own positioning is "mission-critical information on the move, hands-free". On an industrial site that
information already exists, in PLCs, SCADA, CMMS and location systems. What is missing between those systems and the
glasses is a connector: the ActiveLook SDK talks to the glasses, nothing talks to the site. Without it, every
industrial customer would have to write and maintain its own app.

OpenBridge is that connector. A site system sends a short JSON message (MQTT, HTTP webhook, or Modbus TCP registers
read by OpenBridge); OpenBridge decides what the wearer must see, draws it for the ENGO 3 optics, and sends the
wearer's answer back, time-stamped.

## Four demonstrations

| Demo | On the glasses | Site side |
|---|---|---|
| Machine alarm | Critical / warning card, value and limit, double tap to acknowledge, clears itself with hysteresis | PLC over Modbus TCP, SCADA over MQTT; the ack is published back |
| Vehicle proximity | Distance, side, speed, radar with caution (8 m) and danger (3 m) rings; NO SIGNAL when a tag goes silent close by | RTLS / UWB gateway posting positions to the webhook |
| Hands-free procedure | One lockout step at a time with its check, double tap to confirm, timed report at the end | CMMS posts the procedure, receives the report |
| One connector | Work order and shift messages, a tank-level alarm | curl, Node-RED, a Python script |

Videos, simulators and the step-by-step demo runner:
[toskaman/openbridge-industrial-hud](https://github.com/toskaman/openbridge-industrial-hud). Reference and options:
[docs/INDUSTRIAL_HUD.md](../../INDUSTRIAL_HUD.md).

![Industrial screens, HUD Studio render (SIMULATED)](../../img/industrial_screens.png)

## Designed for the ENGO 3 as measured

- Visible window x 12-284, y 4-234 (measured 26 Nov 2026), fonts 24 / 38 / 64 px, red-green palette: critical in red,
  warning in orange, confirmations in green, nothing in blue or white.
- One input: the double tap (`next`). Every industrial screen acts on it: acknowledge, seen, step done. Phone, watch
  and voice send the same events.
- Black is transparent and free: outlines and large type, small filled accents only.

## Evidence and status

| Item | Status | Where |
|---|---|---|
| Message validation, engine, screens, Site menu | Unit-tested | `tests/unit/test_glasses_industrial.py` |
| MQTT in/out, webhook, Modbus thresholds | Tested on loopback (fake broker client, real HTTP socket, fake PLC) | same file; kit `tests/` for the full chain with a real MQTT broker |
| Rendering | HUD Studio emulator (SIMULATED) | `python -m src.glasses.industrial --preview` |
| On the real ENGO 3 | **Planned**: film each demo through the lens with `--link ble --mirror` | kit `docs/REAL_GLASSES.md` |
| On a real site | **Planned**: a pilot with an ENGO customer | to be agreed with ENGO |

## What would make it better on the glasses

Tap events without the ~2 s debounce (I9), the tap count and a long press (I1, I3) so "acknowledge" and "previous
step" are both on the temple, and accented fonts (T1) for site messages written in French, German or Spanish. Tracked
in [ENGO_FEATURE_REQUESTS.md](ENGO_FEATURE_REQUESTS.md).
