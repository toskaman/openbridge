# AirGradient ONE — Phase 4 bench on W6, 21 Dec 2026 (two full runs)

Executed on PC2/W6 through the real Executor against a real server context
(`create_server` + fabric discovery, BLE provider excluded). Device:
AirGradient ONE at 192.168.1.30, registry key `dev-6018866eb455`.
Discovery found 11 devices (providers mdns, ssdp, android, freebox, tuya,
airgradient_one, shelly_ht_g3) in both runs.

Independent oracle for every mutation: raw `GET http://192.168.1.30/config`
read back from the device itself, never through OpenBridge.

## Run 1 — 2026-12-21T20:12:17Z

- `airgradient_one_read` **VERIFIED** (tx-79ee5b6e4a3e9051): pm01 262.17,
  pm02 708.33, pm10 805 µg/m³, rco2 1361.33 ppm, wifi — live facts over
  local HTTP. (High PM values are as reported by the sensor as-is.)
- Consent refusal **BLOCKED** (tx-66edfd39920be684, CONSENT_REQUIRED);
  raw config after refusal: ledBarBrightness 100 (unchanged).
- `airgradient_one_setting` ledBarBrightness 100 → 60 **VERIFIED**
  (tx-86d1463c248951ba); raw readback after set: 60.
- `airgradient_one_undo` **REVERTED exact** (tx-9f1ba0ebad4ff40c);
  raw readback after undo: 100.
- Safety refusals BLOCKED: unknown primitive (tx-3e8fc0880475497f),
  invalid params (tx-98acffbcd2601732).
- `PHASE4_DONE {"ok": true}`

## Run 2 — 2026-12-21T20:16:43Z

Same protocol, same result: consent refusal BLOCKED (tx-0d91ec1a50ca74d3,
raw stays 100), setting 100 → 60 VERIFIED (tx-3c1a26835a5bc4eb, raw 60),
undo REVERTED exact (tx-513196d8459cfe2f, raw 100), unknown primitive
BLOCKED (tx-473aa3375c40ea64), invalid params BLOCKED (tx-dc67cc4f809ce7f7),
`PHASE4_DONE {"ok": true}`.

Note: the bench runner reports exit 137 after `PHASE4_DONE` in both runs —
the in-process server threads keep the interpreter alive until the runner's
kill. The printed PHASE4_DONE ok:true and every transaction above completed
before that; it does not affect the results.

## MQTT live status (separate finding, same evening)

Local MQTT publish could **not** be verified: with `mqttBrokerUrl` pointed
at the W6 broker (192.168.1.28:1883, confirmed listening), the device made
no MQTT connection and published nothing in 180 s. `offlineMode` reads
`false` and the `/config` PUT silently ignores `offlineMode:true` while
answering "Success" for `mqttBrokerUrl`. Config was restored to the
original empty broker URL afterwards. Local readings over HTTP (this
document) are unaffected. Enabling local MQTT needs the device's own
Settings UI (offline mode) — owner action, then re-test.
