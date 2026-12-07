# Interoperability scenario matrix

`scenario_matrix.py` builds **2,733 deterministic scenarios** (2,425 distinct
request texts; one row per behaviour, so action and policy rows are not
duplicated per language) and `test_scenario_matrix.py` executes them against
the real adapter code. In addition, all **221 unique Home Assistant action
pairs** run through OpenBridge's real `Executor` (consent, receipt, read-back
and exact Undo), and a name order reaches an MQTT-only light through the same
executor.

| Suite | Scenarios | What it exercises |
|---|---:|---|
| Home Assistant | 1,762 | 221 actions, 1,440 value boundaries, 79 reads, 22 policy refusals |
| Quick intent FR/EN | 920 | 732 named-device rows and 188 room + category rows |
| MQTT | 26 | 20 Tasmota/Shelly/Zigbee2MQTT reads and 6 reversible writes with exact Undo |
| Tuya-local | 14 | 2 reversible settings and 12 typed robot commands |
| Transport faults | 11 | HA outage/stale read-back, MQTT offline read/act/undo, Tuya offline/stale settings and commands |

The Home Assistant rows cover all 11 mapped domains and every action returned by
`actions_for()`: 221 action rows, plus lights (brightness, colour temperature,
hue), plugs, fans, thermostats (temperature and mode), media players (play,
pause, next, previous, volume, mute), covers, locks, robot vacuums, sensors,
binary sensors and alarms. The 11 fault rows must all end in an exception or a
non-verified result, never `VERIFIED`.
Value rows cover brightness `1–100 %`, colour temperature `2000–6500 K`, hue
`0–345°`, volume `0–100`, temperature `7–30 °C` and fan speed `0–100 %`.

Safety rows are first-class scenarios: garage doors, gates, lock unlock/open and
alarms must be refused without changing any entity. The intent rows also assert
that a name order never resolves to a different device or skill; a room/category
order may resolve, clarify or abstain, but never misroute.

## Run

```bash
python -m pytest tests/interop/test_scenario_matrix.py -q
python -m tests.interop.scenario_matrix
```

The second command prints the deterministic suite/kind inventory.

## Honest limits

All transports are **SIMULATED**: `FakeHA` (79 Home Assistant entities), a
loopback MQTT broker and an in-memory Tuya device. These tests prove adapter,
read-back, Undo and routing behaviour. They are not physical-device evidence,
not a Home Assistant production instance, and not a substitute for the real
hardware runs tracked in `docs/HARDWARE_TEST_MATRIX.md`.
