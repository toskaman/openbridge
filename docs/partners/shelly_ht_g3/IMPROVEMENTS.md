# Shelly H&T Gen3 — Improvement and Optimization Backlog

> 🇫🇷 [Lire en français](IMPROVEMENTS.fr.md)

<p align="center">
  <a href="https://sawatell.shop/"><img src="../../assets/readme/partner-sawatell.svg" width="100%" alt="Official hardware partner: Sawatell, Shelly H&amp;T Gen3 temperature and humidity sensor"></a>
</p>

This backlog lists the work that would make the Shelly H&T Gen3 integration faster, more reliable and easier to
run on the Sawatell test bench. It is written for the maintainer and for Sawatell: each item says why it matters,
how to accept it, and what is deliberately out of scope.

Nothing here is a promise of a delivery date. Items move to `Done` only after the acceptance check has run.

## How to use this backlog

- **One item, one change.** Keep the adapter read-only by default.
- **Evidence first.** A bench item is done when a reproducible command, a log and a date exist.
- **Never hide a limitation.** If an optimization makes a value less certain, it is rejected.
- **Update this file and the guide together.** New behaviour without documentation is not done.

## Priority and status

| Priority | Meaning |
|---|---|
| **P0** | Needed for the Sawatell bench goal: 5-minute cadence and local collection |
| **P1** | Strong reliability or evidence gain, small risk |
| **P2** | Useful optimization, no current blocker |
| **P3** | Nice to have, revisit after the bench campaign |

| Status | Meaning |
|---|---|
| `proposed` | Described, not started |
| `in progress` | Being implemented or measured |
| `done` | Acceptance check passed, with a link to the record |
| `rejected` | Will not be done; the reason is written here |

## Bench validation

| ID | Priority | Improvement | Why it matters | Acceptance check |
|---|---|---|---|---|
| SHELLY-01 | **P0** | 60-minute cadence capture on USB-C power | Proves the agreed 5-minute report interval instead of assuming it | ≥10 reports, median 300 s ± 10 %, largest gap ≤ 600 s, no fabricated value; evidence file + registry entry |
| SHELLY-02 | **P0** | Real Mosquitto broker run for Gen3 MQTT | MQTT is the reliable collector for a sleeping sensor; it is currently emulator-validated only | Broker 2.x, sensor publishing, retained + live topics parsed, one-hour capture, no secrets in logs |
| SHELLY-03 | **P1** | Real BTHome v2 capture | Passive BLE is the only path with no network and no Wi-Fi setup | Capture with a BLE sniffer or phone relay; fields match HTTP within the sensor tolerance; encrypted case flagged, not guessed |
| SHELLY-04 | **P1** | 24-hour sleep/wake soak | Catches cache growth, timestamp drift and reconnect failures that one hour hides | 24 h run, bounded memory, every read either fresh or honestly aged, zero exceptions |
| SHELLY-05 | **P2** | Battery-mode threshold report check | Threshold reports and the 2-hour periodic report belong to battery mode, not to the USB cadence | With USB unplugged, a threshold crossing produces a report and the periodic report still arrives |

## Collector and adapter

| ID | Priority | Improvement | Why it matters | Acceptance check |
|---|---|---|---|---|
| SHELLY-06 | **P1** | Single-flight HTTP read | Two pollers must not open two connections to a sensor that is awake for a short window | Concurrent `facts()` calls share one request; only one socket opens; tests cover both callers |
| SHELLY-07 | **P1** | Prove the reversible display-unit path on hardware | The guide names `temperature_unit` (C/F), but the call and its real-device behaviour still need a test | One real-hardware run with read-back and exact Undo; screenshots and firmware recorded |
| SHELLY-08 | **P2** | Adaptive poll aligned to wake windows | Polling every 30 s burns requests while the sensor sleeps | After a timeout, back off and add jitter; measured request count falls, cadence capture still passes |
| SHELLY-09 | **P2** | HTTP connection reuse | Keep-alive may cut latency inside a short wake window | Measure p50/p95 with and without reuse; keep only a measured win, with a test |
| SHELLY-10 | **P2** | Cross-transport deduplication | HTTP and MQTT can report the same observation twice in a graph snapshot | Same value and timestamp produce one observation; tests cover both source orders |
| SHELLY-11 | **P2** | Battery "not reported" state | `0 %` and `0.01 V` on USB power can look like an empty battery | When external power is present and the pack is not measurable, expose a clear state; raw values stay available |
| SHELLY-12 | **P2** | TTL from measured cadence | A fixed 15-minute window may be too short or too long on another unit | TTL derives from the observed median, bounded and documented; no change without a cadence run |
| SHELLY-13 | **P3** | IPv6-only discovery and link-local read | mDNS discovery filters IPv6-only instances; direct IPv6 link-local HTTP is untested | An IPv6-only instance is surfaced or explicitly reported as unsupported; a link-local read keeps the same host guard |

## CI/CD and evidence

| ID | Priority | Improvement | Why it matters | Acceptance check |
|---|---|---|---|---|
| SHELLY-14 | **P1** | Nightly bench job that skips cleanly | CI must run when the sensor is present and pass honestly when it is not | Job detects the sensor, runs read + cadence smoke, writes a receipt; absence gives `SKIPPED`, not a false pass |
| SHELLY-15 | **P1** | Cadence receipt generator | A table in prose cannot be audited | One command writes JSON + Markdown with timestamps, gaps, firmware, commit and result; linked from evidence |
| SHELLY-16 | **P2** | Freshness check for emulator rows | Old "SIMULATED_VERIFIED" rows can look stale after a firmware change | A check lists emulator-validated rows older than 90 days; no automatic status change |
| SHELLY-17 | **P2** | One-command bench report | The partner report is currently assembled by hand | Command produces a dated Markdown summary from the registry and receipts, with no private data |

## Observability

| ID | Priority | Improvement | Why it matters | Acceptance check |
|---|---|---|---|---|
| SHELLY-18 | **P2** | Structured read log | Debugging sleep and parse failures needs the source, age and status | One JSON line per read: transport, status, age, duration; no address, id or secret |
| SHELLY-19 | **P2** | Counters for reads, sleeps and parse errors | A silent increase in timeouts is invisible today | Counters exposed in the existing status surface; tests cover increments and reset |

## Security

| ID | Priority | Improvement | Why it matters | Acceptance check |
|---|---|---|---|---|
| SHELLY-20 | **P1** | Threat-model entry for BLE commissioning | The only network-changing path deserves its own review | Entry covers who can trigger it, what is written, replay, and what is logged; review recorded |
| SHELLY-21 | **P2** | Password lifetime review | The password crosses a BLE link once, but the buffer lifetime is not specified | Review confirms no copy outlives the call; note added to the security section |
| SHELLY-22 | **P2** | Commissioning audit line | The owner should see that commissioning ran, without the secret | Local audit record: date, result, SSID omitted or hashed; no password field |

## Documentation and partner experience

| ID | Priority | Improvement | Why it matters | Acceptance check |
|---|---|---|---|---|
| SHELLY-23 | **P2** | One-page quick card | A bench operator needs the five commands without reading the full guide | A4 PDF, English and French, generated from the guide, checked in CI |
| SHELLY-24 | **P2** | Bench photos with Sawatell credit | A partner page with a real bench is more convincing | Photos taken with written approval, credited, no LAN address or password visible |
| SHELLY-25 | **P3** | Short setup video | Shows the `SEt` wake and the first read in under two minutes | Video with subtitles, linked from the guide, no secret on screen |

## Not planned

| Item | Reason |
|---|---|
| Firmware update or OTA through OpenBridge | Out of the safety policy; the owner updates the sensor with Shelly tools |
| Writing Wi-Fi, MQTT or cloud settings from the adapter | The adapter stays read-only; Wi-Fi setup is the separate opt-in command |
| Shelly Cloud integration | OpenBridge is local-first; a cloud account is not required |
| Battery-life tuning | The bench uses USB-C power; battery behaviour is observed, not optimized |
| Polling faster than the reporting interval | It returns timeouts, not fresher data, and wastes the sensor's wake windows |

## Definition of done

An item is `done` when all of these are true:

1. The change is merged with tests that fail without it.
2. The acceptance check has run and its output is linked here.
3. Real-hardware claims have an evidence file and a `DEVICE_EVIDENCE.json` entry.
4. The English and French guides are updated in the same change.
5. No secret, raw device id or private LAN address appears in a log, a document or a receipt.

## Related documents

- [Complete integration guide](README.md)
- [Sawatell test bench plan](../sawatell/BENCH_PLAN.md)
- [Sawatell × OpenBridge](../SAWATELL.md)
- [Evidence registry](../../DEVICE_EVIDENCE.json)
