# AirGradient ONE (`I-9PSL-DE_kit`) — Real Hardware Verification (2026-12-10)

- **Public Device ID:** `airgradient-one-01`
- **Model / SKU:** AirGradient ONE Indoor Monitor (`I-9PSL-DE`, SKU `#I-9PSL-DE_kit`, PCB v9, ESP32-C3-MINI)
- **Firmware:** `3.3.9` (`model` field reports `I-9PSL`)
- **Timestamp (UTC):** `2026-12-10T11:39:21Z`
- **Commit SHA:** `471d40bad90c765ab857f0e5efc77212a460a0fd`

## Observed Results

1. **Local mDNS & Privacy-Preserving Ingest (`_airgradient._tcp`)**
   - `src.fabric.mdns.discover()` detected the monitor on the LAN over `_airgradient._tcp` (port `80`, `fw_ver=3.3.9`, `model=I-9PSL`, `disableCloudConnection=true`).
   - `ingest_mdns()` + `ingest_airgradient_one(..., emulated=False)` registered `airgradient_status` and hashed the serial into `airgradient_serial` (`opaque`). Raw `serialno` never appeared in `facts()` or `DeviceObservation`.
2. **HTTP REST Soak (`scripts/verify/airgradient_bench.py`)**
   - `129` iterations over `12.019 s` (`387` HTTP requests total): **`0` errors** (`0.0%` error rate).
   - Latency: `min 14.838 ms`, **`p50 23.723 ms`**, **`p95 76.315 ms`**, `max 412.433 ms`.
   - `serialno_exposed: false`, `negative_fact_leaks: 0`.
3. **Runtime Primitives & Opt-In Reversible Writes**
   - `Executor.execute('airgradient_one_read')` -> `VERIFIED` (`9` facts: `pm01`, `pm02`, `pm10`, `rco2`, `wifi`, `boot`, `ledMode`, `firmware`, `model`).
   - `AirgradientOne.command('led_bar_test')` -> `PUT /config` (`ledBarTestRequested: true`), owner-confirmed RGB LED bar sweep on physical unit.
   - `Executor.execute('airgradient_one_setting')` + `airgradient_one_undo`: `ledBarBrightness` `100 -> 60 -> 100` (`VERIFIED` / `REVERTED`, `exact=True`), plus adapter `set_reversible` / `undo` on `ledBarMode` `co2 -> pm -> co2` (`exact=True`).
4. **Passive USB-CDC / UART Capture (`115200` baud, `dtr=False`, `rts=False`)**
   - `20` lines / `634` bytes captured over `12.066 s` (`0` errors, `0` decode warnings), observing `[StateMachine] Info: LED test after 2 min finish`, `External watchdog feed!`, `CO2 = 1925.67 ppm`, and `Atmospheric PM 2.5 = 384.17 ug/m3`.
5. **Offline MQTT Payload Parser**
   - `parse_mqtt_payload()` validated the 156-byte device payload shape in `0.022 ms` with `serialno` stripped from parsed metrics (`errors: 0`).

## Limitations Observed on This Unit

- The `SHT40` (temperature/humidity) and `SGP41` (VOC/NOx) daughter modules were not shipped in the `#AG-ENRWY` kit (`atmp`, `rhum`, `tvocIndex`, `noxIndex`, and `pm02Compensated` are omitted from `/measures/current` and gracefully skipped by OpenBridge).
- Live MQTT broker publish/subscribe was not exercised in this run (only offline payload schema verification via `parse_mqtt_payload`).
- Multi-hour reliability soak remains ongoing (`12 s` / `387`-request soak verified here).
