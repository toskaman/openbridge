# MQTT gateway

> 🇫🇷 [Lire en français](MQTT.fr.md)

Connect OpenBridge to a local MQTT broker (Mosquitto and friends), and Tasmota plugs and dimmers,
Shelly Gen1 relays, Shelly Gen2+/Gen3 sensors (read-only) and Zigbee2MQTT lights and plugs join at
once — with OpenBridge's own layer on top: allowlisted actions, read-back before saying "done", exact
Undo, receipts, and refusals.

> **Validation status:** emulator-validated against a loopback fake broker
> (`tests/fabric/test_mqtt.py`: codec vectors, connect/subscribe/publish, Tasmota, Shelly Gen1,
> Shelly Gen2+/Gen3 sensors, Zigbee2MQTT, discovery, ingest). No real Mosquitto broker run yet.

## Connect

Point OpenBridge at the broker (LAN only, optional username/password):

```python
from src.adapters import mqtt as M
from src.fabric import mqtt_ingest as MI
from src.fabric.registry import Registry

client = M.Client('192.168.1.10', username='openbridge', password='...')
client.connect()
reg = Registry()
MI.ingest_mqtt(reg, client, salt, seconds=5.0)
```

The same through the command line (passwords only via environment, never on the command line):

```sh
openbridge mqtt discover --host 192.168.1.10 --user openbridge --password-env MQTT_PASSWORD
openbridge mqtt read --host 192.168.1.10 --family shelly_gen3_sensor --id shellyhtg3-demo
openbridge mqtt do --host 192.168.1.10 --family tasmota --id tasmota_plug --action power --value on --consent ALLOW
openbridge mqtt do --host 192.168.1.10 --family z2m --id bulb --action brightness --value 50 --consent ALLOW
```

## What OpenBridge can do

| Device | Reads | Actions | Undo |
|---|---|---|---|
| Tasmota plug/dimmer | power, brightness | on, off, brightness, toggle | exact (power, brightness) |
| Shelly Gen1 relay | power, watts | on, off, toggle | exact (power) |
| Shelly Gen2+/Gen3 sensor | temperature_c, humidity_pct, battery_pct, battery_v, external_power, wifi_rssi_dbm | read-only | n/a |
| Zigbee2MQTT light/plug | power, brightness | on, off, brightness, toggle | exact (power, brightness) |

Every write is published QoS 1 and read back from the state topics (6 s window by default); an
action still unconfirmed is reported as *unverified*, never as done. A silent device is never
reported done either (`test_silent_device_never_reported_done`).

## Refused by policy

No firmware, OTA, reset or configuration path exists in the transport (`Update`, `Reset` and
friends have no sender); `POLICY` refuses them before anything is sent, like everywhere else.

## Topics (fixed conventions)

- Tasmota: reads `tele/<t>/STATE`, `stat/<t>/POWER`, `stat/<t>/RESULT`; writes `cmnd/<t>/Power|Dimmer`.
- Shelly Gen1: reads `shellies/<id>/relay/<n>` (+ `/power` watts); writes `.../command`.
- Shelly Gen2+/Gen3 sensors (e.g. Shelly H&T Gen3): reads `<prefix>/status/temperature:0`,
  `<prefix>/status/humidity:0`, `<prefix>/status/devicepower:0`, `<prefix>/status/wifi`, and
  `<prefix>/events/rpc` (`NotifyFullStatus` / `NotifyStatus`); read-only, retains cached values across
  deep sleep (`max_age=None`).
- Zigbee2MQTT: reads `zigbee2mqtt/<name>`; writes `zigbee2mqtt/<name>/set` (brightness 0–254).

Discovery subscribes to `tele/+/STATE`, `shellies/+/relay/+`, `zigbee2mqtt/+`,
`+/status/temperature:0`, `+/status/humidity:0`, and `+/events/rpc` for a bounded time; bridge,
availability and `/set` topics are ignored. Raw topics stay off the graph snapshot (only opaque
identifiers and labels); see the ingest test.

## Planned: a real broker (ChinaPC W6)

Zigbee2MQTT and Mosquitto run on the ChinaPC W6, on real hardware, with a motion sensor and a door sensor joined
([evidence](evidence/sonoff-w6-21dec.md)). Reading the smart plug back on its `zigbee2mqtt/<name>` topic, independently
of Home Assistant, is part of the ChinaPC evaluation and is not run yet ([plan](partners/CHINAPC.md)).

## Limits

- MQTT 3.1.1 subset: QoS 0–1, no TLS (LAN-only, documented), no retained-store serving, no MQTT 5.
- Shelly Gen2+/Gen3 support currently covers read-only sensors (`status/*` and `events/rpc`, emulator-validated only; no real Mosquitto broker run yet); Shelly Gen2+/Gen3 RPC-over-MQTT control/writes and Tasmota covers/blinds are not implemented yet.
- The client is poll-based with no background threads: callers poll regularly.
