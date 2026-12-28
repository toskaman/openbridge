# Partner adapter conformance battery and traceability matrix

> 🇫🇷 [Lire en français](CONFORMANCE.fr.md)

Reusable conformance battery for partner adapters, plus the
requirement-to-test-to-result traceability matrix for manufacturers
(constructeurs). Column names: Requirement (Exigence), Method (Méthode),
Acceptance criteria (Critère d'acceptation), Result (Résultat).

The battery itself is
[tests/partners/test_partner_conformance.py](../../tests/partners/test_partner_conformance.py)
(stdlib only, loopback `127.0.0.1` only, no external network). Specification
(the what, Req IDs PC-00 to PC-07) is separated from procedure (the how:
fault injection and hang detection helpers in the same file, based on the
existing fake in
[tests/partners/httpfake.py](../../tests/partners/httpfake.py)).

Run it from the repository root:

```
python -m unittest tests.partners.test_partner_conformance -v
```

## Covered adapters

Only adapters with a client instantiable in loopback with the existing fakes
are covered. The uniform probe is the client entry point `<Transport>.read()`.

| Adapter | Source module | Probe (client entry point) | Business error | MAX_BODY |
| --- | --- | --- | --- | --- |
| AirGradient ONE (I-9PSL-DE) | `src/adapters/airgradient_one.py` | `AirgradientOneTransport.read()` | `AirgradientOneError` | 65536 |
| ESPHome Light | `src/adapters/esphome_light.py` | `EsphomeLightTransport.read()` | `EsphomeLightError` | 65536 |
| Shelly H&T Gen3 (S3SN-0U12A) | `src/adapters/shelly_ht_g3.py` | `ShellyHtG3HttpTransport.read()` | `ShellyHtG3Error` | 65536 |

Shelly note: device-level `ShellyHtG3.facts()` deliberately converts
"unreachable, empty cache" into `sleeping_no_data` with no fabricated
measurements (deep-sleep serving; covered by
`tests/partners/test_shelly_ht_g3.py`). This battery therefore probes the
Shelly HTTP client, whose contract is a typed `ShellyHtG3Error`
(`ShellyHtG3Sleeping` is a subclass, observed on the closed-port probe).
Names are preserved as in the existing code and docs: ChinaPC and Sonoff
appear in the out-of-scope list below.

## Method (procedure summary)

- Same fault cases for every adapter, parametrized by an `AdapterSpec`
  (transport factory, business error type, `MAX_BODY`, valid payload).
- Loopback fakes only: `httpfake.serve()` on an ephemeral `127.0.0.1` port,
  or a freshly closed loopback port for connection-refused. Proxy
  environment variables are removed for the test module so no traffic can be
  rerouted off loopback.
- Hang proof: each `read()` runs in a daemon thread joined with a 10 s
  watchdog (transport timeout 1.5 s); a hang fails the case instead of
  blocking the suite. The test process itself never crashes.
- Refusal proof: the case passes only if `read()` raises an instance of the
  adapter business error. Returning any value (false success) or raising a
  non-business exception fails the case (honest RED, recorded here; adapter
  sources are never fixed from this battery).
- PC-00 is a positive control (valid payload must parse) so that an adapter
  which refused everything could not pass vacuously.
- Disconnect mid-read uses the `httpfake` fault modes: `truncate_body`
  (full `Content-Length` headers, half the body, clean FIN) and
  `reset_connection` (SO_LINGER 0 abort, no response).

## Traceability matrix

Result column records the last battery run: `Ran 25 tests in 11.297s - OK`
(24 conformance cases + 1 battery-inventory test). Per adapter: 8/8 PASS,
0 RED. Re-run the command above after any adapter change and update this
table; a RED row means the adapter leaked a non-business exception, hung,
or reported a false success on that fault.

| Req ID | Adapter | Requirement | Method (test) | Acceptance criteria | Result |
| --- | --- | --- | --- | --- | --- |
| PC-00 | airgradient_one | Valid payload is parsed (positive control) | `AirgradientOneConformanceTests.test_pc00_positive_control_valid_payload` | `read()` returns a dict containing `pm02` | PASS |
| PC-01 | airgradient_one | Connection refused (closed port) fails cleanly | `AirgradientOneConformanceTests.test_pc01_connection_refused_closed_port` | `AirgradientOneError` raised within 10 s watchdog; no value returned | PASS |
| PC-02 | airgradient_one | Truncated JSON is refused | `AirgradientOneConformanceTests.test_pc02_truncated_json` | `AirgradientOneError` raised; no value returned | PASS |
| PC-03 | airgradient_one | Wrong types (non-object envelope) are refused | `AirgradientOneConformanceTests.test_pc03_wrong_types_envelope_not_object` | `AirgradientOneError` for list, string and number envelopes (3 subtests) | PASS |
| PC-04 | airgradient_one | Non-UTF8 bytes are refused | `AirgradientOneConformanceTests.test_pc04_non_utf8_bytes` | `AirgradientOneError` raised; no value returned | PASS |
| PC-05 | airgradient_one | Disconnect mid-read (headers sent, body truncated) errors cleanly | `AirgradientOneConformanceTests.test_pc05_disconnect_mid_read_truncated_body` | `AirgradientOneError` raised; partial body never delivered as success | PASS |
| PC-06 | airgradient_one | Connection reset with no response errors cleanly | `AirgradientOneConformanceTests.test_pc06_connection_reset_no_response` | `AirgradientOneError` raised; no value returned | PASS |
| PC-07 | airgradient_one | Oversized payload is refused explicitly | `AirgradientOneConformanceTests.test_pc07_oversized_payload` | `AirgradientOneError` for a body over `MAX_BODY` (65536) | PASS |
| PC-00 | esphome_light | Valid payload is parsed (positive control) | `EsphomeLightConformanceTests.test_pc00_positive_control_valid_payload` | `read()` returns a dict containing `power` | PASS |
| PC-01 | esphome_light | Connection refused (closed port) fails cleanly | `EsphomeLightConformanceTests.test_pc01_connection_refused_closed_port` | `EsphomeLightError` raised within 10 s watchdog; no value returned | PASS |
| PC-02 | esphome_light | Truncated JSON is refused | `EsphomeLightConformanceTests.test_pc02_truncated_json` | `EsphomeLightError` raised; no value returned | PASS |
| PC-03 | esphome_light | Wrong types (non-object envelope) are refused | `EsphomeLightConformanceTests.test_pc03_wrong_types_envelope_not_object` | `EsphomeLightError` for list, string and number envelopes (3 subtests) | PASS |
| PC-04 | esphome_light | Non-UTF8 bytes are refused | `EsphomeLightConformanceTests.test_pc04_non_utf8_bytes` | `EsphomeLightError` raised; no value returned | PASS |
| PC-05 | esphome_light | Disconnect mid-read (headers sent, body truncated) errors cleanly | `EsphomeLightConformanceTests.test_pc05_disconnect_mid_read_truncated_body` | `EsphomeLightError` raised; partial body never delivered as success | PASS |
| PC-06 | esphome_light | Connection reset with no response errors cleanly | `EsphomeLightConformanceTests.test_pc06_connection_reset_no_response` | `EsphomeLightError` raised; no value returned | PASS |
| PC-07 | esphome_light | Oversized payload is refused explicitly | `EsphomeLightConformanceTests.test_pc07_oversized_payload` | `EsphomeLightError` for a body over `MAX_BODY` (65536) | PASS |
| PC-00 | shelly_ht_g3 | Valid payload is parsed (positive control) | `ShellyHtG3ConformanceTests.test_pc00_positive_control_valid_payload` | `read()` returns a dict containing `temperature_c` | PASS |
| PC-01 | shelly_ht_g3 | Connection refused (closed port) fails cleanly | `ShellyHtG3ConformanceTests.test_pc01_connection_refused_closed_port` | `ShellyHtG3Error` raised within 10 s watchdog; no value returned | PASS |
| PC-02 | shelly_ht_g3 | Truncated JSON is refused | `ShellyHtG3ConformanceTests.test_pc02_truncated_json` | `ShellyHtG3Error` raised; no value returned | PASS |
| PC-03 | shelly_ht_g3 | Wrong types (non-object envelope) are refused | `ShellyHtG3ConformanceTests.test_pc03_wrong_types_envelope_not_object` | `ShellyHtG3Error` for list, string and number envelopes (3 subtests) | PASS |
| PC-04 | shelly_ht_g3 | Non-UTF8 bytes are refused | `ShellyHtG3ConformanceTests.test_pc04_non_utf8_bytes` | `ShellyHtG3Error` raised; no value returned | PASS |
| PC-05 | shelly_ht_g3 | Disconnect mid-read (headers sent, body truncated) errors cleanly | `ShellyHtG3ConformanceTests.test_pc05_disconnect_mid_read_truncated_body` | `ShellyHtG3Error` raised; partial body never delivered as success | PASS |
| PC-06 | shelly_ht_g3 | Connection reset with no response errors cleanly | `ShellyHtG3ConformanceTests.test_pc06_connection_reset_no_response` | `ShellyHtG3Error` raised; no value returned | PASS |
| PC-07 | shelly_ht_g3 | Oversized payload is refused explicitly | `ShellyHtG3ConformanceTests.test_pc07_oversized_payload` | `ShellyHtG3Error` for a body over `MAX_BODY` (65536) | PASS |

Suite total: 25 tests run (24 conformance cases above plus
`BatteryInventoryTests.test_battery_covers_at_least_two_distinct_adapters`),
result OK, 0 failures, 0 errors. No RED row was observed in this run; that
is a statement about this run only, not a proof for other revisions.

## Out of scope (hors périmètre)

This battery does **not** prove:

- Real hardware behaviour: no physical device, firmware build, Wi-Fi/RF
  link, power or deep-sleep wake-up was exercised. Loopback fakes only.
- Non-HTTP transports: Shelly BLE RPC, Heltec LoRa (serial/RF), ENGO /
  ActiveLook BLE, CrowPanel/Elecrow ESP32 firmware.
- MQTT/Zigbee paths: SONOFF Zigbee devices ship an adapter +
  fabric ingest since 2026-12-21 (`src/adapters/sonoff_zigbee.py`,
  `src/fabric/sonoff_zigbee_ingest.py`), unit/emulator-verified. No adapter run
  against the live Zigbee2MQTT on the W6 is recorded yet. They are
  covered by the dedicated suite
  `tests/partners/test_sonoff_zigbee.py` (emulator-byte-faithful Zigbee2MQTT
  payloads). They are not in this HTTP battery because their transport is
  MQTT state topics, not an HTTP `read()` client; the Sawatell end-to-end
  MQTT coverage lives under `docs/partners/sawatell/tests/`.
- Non-battery adapters and where they are covered instead (2026-12-21):
  Heltec LoRa — `tests/partners/test_heltec_lora.py` + runner
  `tests/partners/test_heltec_bridge_runner.py` (sealed-link transport, not
  HTTP); CrowPanel — `tests/partners/test_crowpanel*.py` (polling bridge, no
  HTTP `read()`); ENGO/ActiveLook — `tests/unit/test_engo_*.py` +
  `test_activelook.py` (BLE/glasses protocols); FritzBox/OpenWrt —
  per-adapter suites, emulator-only validation (no hardware on bench yet).
- Authenticated or non-JSON protocols: OpenWrt Router (LuCI login flow;
  a positive control needs an auth fake, deferred) and Fritzbox Router
  (SOAP/XML family, so uniform JSON-envelope cases would be vacuous) are
  instantiable clients but are excluded from this uniform battery.
- ChinaPC: `docs/partners/chinapc/` holds protocol and campaign documents
  only; there is no `src/adapters/` client to instantiate. Kalea and SSK
  are likewise feedback documents only.
- Write paths (`set_reversible`, `command`, `undo`), ingest and registry
  pseudonymization, redirect handling, and latency/trickle faults: covered
  by the per-adapter suites in `tests/partners/`, not by this battery.
- Field-level wrong-type policy inside an otherwise valid object: the
  parsers intentionally omit invalid fields instead of failing whole
  payloads (for example AirGradient `parse_measures` and Shelly
  `parse_rpc_status`); PC-03 therefore targets the envelope type, which is
  the uniform contract. Field-level cases live in the per-adapter suites.
- Shelly device-level sleep-cache semantics (`sleeping_no_data` on an empty
  cache): deliberate design, covered outside this battery (see above).

## French pair (open item)

No `CONFORMANCE.fr.md` was created with this page. Before this matrix can
be a declared English/French pair, a French translation must be added and
registered in `docs/translations.json`; registering a pair whose French
file does not exist would fail `python -m dev.check_docs`. Until then the
page is English-only and the documentation gate passes because its pair
checks are manifest-driven.

## Verification recorded

- `python -m unittest tests.partners.test_partner_conformance -v`:
  `Ran 25 tests in 11.297s - OK` (airgradient_one 8/8 PASS,
  esphome_light 8/8 PASS, shelly_ht_g3 8/8 PASS, inventory 1/1 PASS).
- `python -m dev.check_docs`: `Documentation OK: 106 English/French
  pairs, links, images and defaults checked.` (pair count unchanged because
  this page is not yet a registered pair).
