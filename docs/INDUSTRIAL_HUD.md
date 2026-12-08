# Industrial screens on ENGO glasses: alarms, vehicles, procedures

> 🇫🇷 [Lire en français](INDUSTRIAL_HUD.fr.md)

OpenBridge shows a site's live information on ENGO / ActiveLook by Microoled glasses and sends the wearer's answers
back: a machine alarm acknowledged with a double tap, a forklift approaching, a lockout procedure followed step by
step. Any system sends small JSON messages over MQTT, an HTTP webhook, or Modbus TCP registers; nothing is installed
on the site's machines.

![The industrial screens on a real ENGO 3 Photochromic, filmed through the lens](img/industrial_screens.jpg)

*A real ENGO 3 Photochromic, filmed through the lens on 3 Dec 2026 (phone link, taps sent by the control port):
critical and warning alarms, forklift in caution and danger, a procedure step and the end of the procedure.
[Evidence](evidence/engo3-industrial-03dec.md) · [videos](https://github.com/toskaman/openbridge-industrial-hud/tree/main/docs/media).*

Demo kit (simulators, four scripted demos, videos, examples, integration guide):
[toskaman/openbridge-industrial-hud](https://github.com/toskaman/openbridge-industrial-hud).

## Run

```
openbridge glasses run --link studio --site                         # screens on, messages from the control port
openbridge glasses run --link ble --site --operator "j.martin" \
  --mqtt 10.0.0.20:1883 \
  --webhook 8795 --webhook-host 10.0.0.31 --webhook-token "$OB_HUD_TOKEN" \
  --modbus 10.0.0.50:502 --modbus-rules site/modbus_rules.json
openbridge glasses hud --message '{"type":"alarm","id":"p7","severity":"critical","title":"Press 7 overheating"}'
openbridge glasses hud --file procedure.json
openbridge glasses hud                                              # what the wearer sees + the last answers
python -m src.glasses.industrial --preview captures/industrial --lang fr    # PNG of every screen
```

| Option | Effect |
|---|---|
| `--site` | industrial screens on; a **Site** entry comes first on the glasses' home (alarms, procedure, vehicles) |
| `--mqtt HOST[:PORT]` | subscribe to `openbridge/hud/in/#` (`--mqtt-topic`); answers published to `openbridge/hud/out/<event>/<id>`. LAN brokers only; password from `OB_MQTT_PASSWORD` |
| `--webhook PORT` | `POST /hud`, `GET /hud/state`, `GET /hud/events?after=N`. Bound to 127.0.0.1 unless `--webhook-host`; any other address requires a Bearer token |
| `--webhook-callback URL` | every answer is POSTed there as JSON |
| `--modbus HOST[:PORT]` + `--modbus-rules FILE` | polls holding registers (function 3, read only) and raises / clears alarms from thresholds, with hysteresis. LAN devices only |
| `--operator NAME` | written as `by` in every answer |

## Messages (`openbridge.hud/1`)

```json
{"type": "alarm", "id": "press-7/oil-temp", "severity": "critical", "title": "Press 7 overheating",
 "value": 86.4, "unit": "°C", "limit": 85, "location": "Line B - Station 3", "source": "plc-line-b"}
{"type": "clear", "id": "press-7/oil-temp"}
{"type": "proximity", "id": "forklift-12", "label": "Forklift 12", "distance_m": 4.2, "bearing_deg": -60, "speed_kmh": 8}
{"type": "procedure", "id": "loto-press-7", "title": "Lockout press 7",
 "steps": [{"text": "Stop the press at the console", "check": "RUN light off"}, "Open main isolator Q1"]}
{"type": "info", "id": "wo-4521", "title": "Work order #4521", "text": "Press 7 filter, before 2 pm", "ttl_s": 30}
```

One object or a list of up to 50, UTF-8, at most 16 KiB; malformed messages are refused with a reason, never
half-applied. Full field reference: [SCHEMA.md in the demo kit](https://github.com/toskaman/openbridge-industrial-hud/blob/main/docs/SCHEMA.md).

## What the wearer sees and does

| Screen | Shows | Input |
|---|---|---|
| Alarm | severity badge (critical pulses), title, value in the large font with its limit, location | double tap (ENGO 3) or OK: acknowledge; the next pending alarm follows |
| Vehicle | name, distance in the large font, side and speed, a radar from above with caution and danger rings | double tap: seen (muted 10 s unless it comes closer) |
| Procedure | step n / total, progress bar, the step in the largest font that fits, its check in green, a warning in orange | double tap: step done; phone / voice "previous": step back; summary at the end |
| Site message | a card over the top of the current screen | double tap: dismiss; it also expires |

Priorities: vehicle in danger (or silent while close) > unacknowledged alarm > vehicle in caution > procedure > the
wearer's own menus. A site screen pushed by the engine is taken away when no longer needed, and the wearer is back
where they were.

## Answers

Every answer is a JSON record with `event`, `id`, `at`, `by`, `via` and `source`: `raised`, `severity`, `cleared`,
`acked` (with `reaction_s`, measured from the current severity), `zone`, `seen`, `track_cleared`,
`procedure_started`, `step_done`, `step_undone`, `procedure_finished` (with the full timed `report`), `info_seen`.

## Safety position

An information layer, never a safety function: it does not replace guards, emergency stops, certified anti-collision
or person-detection systems. A vehicle that stops reporting while in the caution or danger zone shows **NO SIGNAL**,
never "clear". The Modbus poller only reads. Public brokers and hosts are refused. A higher severity of an
acknowledged alarm needs a new acknowledgement.

## Code and tests

- `src/glasses/industrial.py`: message validation, the engine (alarms, vehicles, procedure, audit trail), the four
  screens, the Site menu, previews.
- `src/glasses/industrial_feed.py`: `MqttFeed`, `WebhookFeed`, `ModbusPoller` (standard library only).
- `tests/unit/test_glasses_industrial.py`: messages, ack by tap through the hub, escalation, proximity priorities and
  NO SIGNAL, procedure report, info cards, rendering through the emulator, webhook over a real socket, MQTT in/out,
  Modbus thresholds and hysteresis against a fake PLC. All SIMULATED or loopback.

## What the glasses firmware would improve

The ENGO 3 reports a double tap about 2 s after the gesture, and its fonts have no accents (`°C` shows as `C`,
`été` as `ete`). Both matter here: an acknowledgement should register at once, and site messages are written in the
site's language. See [I9, I1 and T1 in the ENGO requests](partners/engo/ENGO_FEATURE_REQUESTS.md).
