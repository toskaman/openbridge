# AirGradient ONE × OpenBridge — Test Campaign and Integration Audit

> **Audience:** AirGradient R&D (Altair, ticket `#1404`) and the OpenBridge maintainers.
> **Status of every result below:** `SIMULATED` unless it is explicitly attributed to
> `docs/evidence/airgradient-one-10dec.md`, which is the only physical-hardware record in this tree.

| | |
| :--- | :--- |
| Date | 2026-12-10 |
| Repository | `openbridge` (`origin` https://github.com/toskaman/openbridge) |
| Commit tested | `9d779c937da6c27d8e4363f2b15436d096e5b354` |
| Working tree | dirty (85 paths); the AirGradient modules are unmodified relative to `HEAD` |
| Modules audited (SHA-1 blob) | `airgradient_one.py` `0eb4b82b`, `airgradient_one_emulator.py` `e3dcfd78`, `airgradient_one_ingest.py` `e2388949`, `airquality.py` `166ee0da`, `airquality.js` `9387`, `mqtt.py` `3c260214`, `home_assistant.py` `42660f85`, `netguard.py` `477580df` |
| Platform measured on | Windows 10 x86_64, Python 3.14.4, pytest 9.2.0, coverage.py 7.18.0 |
| Physical device used | none. No AirGradient ONE was attached during this campaign. |

---

## 1. Executive summary

The AirGradient ONE integration is **functional and unusually well defended for a hackathon-grade
integration**: the adapter is read-only by default, every write is allowlisted and typed, redirects are
refused, the serial is pseudonymised before it reaches the graph, and 148 tests pin that behaviour today.

It is **not ready to be presented to AirGradient as a verified integration**. Three things stand between
the current state and that claim:

1. **The exact-undo promise is not kept in one reachable case.** If the device applies a setting and the
   read-back then fails, the previous value is never recorded and the owner cannot revert. Reproduced
   (OB-01). This is the strongest claim the product makes, so it is the most expensive one to break.
2. **The MQTT half of the integration does not exist at runtime.** A payload parser is implemented and
   tested; nothing in `src/` calls it, and the MQTT discovery patterns do not include the AirGradient
   topic. The partner page describes it as delivered in one line and as planned in another (OB-03).
3. **The emulator does not match the reference hardware.** It reports 16 facts including temperature,
   humidity and gas indices; the reference kit shipped without the SHT40 and SGP41 modules and reports 9.
   Every test of the temperature/humidity/VOC path therefore proves something about a device AirGradient
   did not ship (AG-01, B-01).

Eleven headline findings were re-run against the current commit by the lead agent and all eleven
reproduce: `logs/00-lead/reproduction_probe.txt`.

**Severity ledger for the whole campaign**

| Severity | OpenBridge | AirGradient | Total |
| :--- | ---: | ---: | ---: |
| Critical | 1 | 0 | 1 |
| High | 6 | 1 | 7 |
| Medium | 9 | 1 | 10 |
| Low / Info | 5 | 1 | 6 |
| **Total** | **21** | **3** | **24** |

---

## 2. What exists today

### 2.1 Production surface

| File | Lines | Role |
| :--- | ---: | :--- |
| `src/adapters/airgradient_one.py` | 398 | Local REST client (`GET /measures/current`, `GET /config`, `PUT /config`), typed allowlisted writes with read-back and undo, redirect refusal, host guard, serial pseudonymisation input, **pure** MQTT payload parser |
| `src/adapters/airgradient_one_emulator.py` | 201 | LAN emulator used as the CI double |
| `src/fabric/airgradient_one_ingest.py` | 29 | Puts the device in the fabric graph under a salted serial pseudonym |
| `src/fabric/mdns.py` | 201 | `_airgradient._tcp` discovery |
| `src/fabric/discovery.py` | 271 | Generic discovery ingest, AirGradient branch at line 49-51 |
| `src/airquality.py` | 436 | Polling monitor, threshold evaluation with hysteresis, spoken alerts |
| `src/airquality_qa.py` | 510 | Natural-language questions about the reading (FR/EN) |
| `src/adapters/mqtt.py` | 638 | MQTT 3.1.1 client (framing, QoS 0/1, discovery) |
| `src/adapters/home_assistant.py` | 627 | Home Assistant REST client, entity mapping, exact undo |
| `src/ui/airquality.js` | 470 | The air quality page |
| `scripts/verify/airgradient_bench.py` | — | Bench/stress CLI (REST, MQTT payload, soak) |

### 2.2 Test surface before this campaign

Seven test files touch the AirGradient path. Counts are `test_` methods, not assertions.

| File | Tests | What it pins |
| :--- | ---: | :--- |
| `tests/partners/test_airgradient_one.py` | 21 | Emulator, parser, write policy, redirect refusal, `MAX_BODY`, ingest pseudonymisation |
| `tests/unit/test_airquality.py` | 25 | Thresholds, hysteresis, speech repeats, config validation |
| `tests/unit/test_airquality_qa.py` | 27 | Question classification and answers |
| `tests/fabric/test_home_assistant.py` | — | HA transport and entity actions |
| `tests/fabric/test_mdns.py` | — | mDNS record decoding and ingest |
| `tests/unit/test_discovery.py` | — | Generic discovery |
| `tests/runtime/test_primitives.py` | — | Runtime primitive descriptors and consent |

Baseline measured at the commit above:

```
$ python -m pytest tests/partners/test_airgradient_one.py tests/unit/test_airquality.py \
    tests/unit/test_airquality_qa.py tests/fabric/test_home_assistant.py \
    tests/fabric/test_mdns.py tests/unit/test_discovery.py tests/runtime/test_primitives.py -q
148 passed, 1026 subtests passed in 29.35s
```

### 2.3 What the campaign added

| Area | New tests | Result | Location |
| :--- | ---: | :--- | :--- |
| Adapter conformance and adversarial | 92 | **92 passed**, 116 subtests | `tests/adapter/` |
| MQTT conformance | 80 | **72 passed, 8 xfailed**, 135 subtests | `tests/mqtt/` |
| Home Assistant interoperability | 91 | **91 passed**, 127 subtests | `tests/homeassistant/` |
| End-to-end pipelines | 36 | **36 passed**, 14 subtests | `tests/e2e/` |
| Coverage gap closure | 79 | **79 passed**, 35 subtests | `tests/coverage/` |
| Improvements and measurements | 27 | **27 passed**, 3 subtests | `tests/improvements/` |
| Frontend (`node --test`, no dependency) | 89 | 75 passed, 13 `todo`, 1 skipped, 0 failed | `tests/frontend/` |
| Emulator fidelity, bench and soak | probe scripts | results in `logs/06-bench/` | `logs/06-bench/` |
| **Total Python** | **405** | **397 passed, 8 xfailed, 0 failed** | |

The 8 `xfail` MQTT tests are `expectedFailure` markers, one per defect, so that a fix surfaces as an
unexpected success rather than passing silently.

Numbers above are the last full run at `9d779c93`, each area executed on its own so that a slow loopback
test cannot starve the rest. The end-to-end area runs 36 tests in ~30 s; the Home Assistant area takes
~61 s because two of its cases start a real loopback HTTP server.

---

## 3. Findings

Severity is from the perspective of shipping this integration to AirGradient. `Verified` = the lead agent
re-ran it against `9d779c93` and captured the output; `agent` = measured once by an audit agent and
recorded in its own log, not independently re-run.

### 3.1 Critical

| ID | Finding | Evidence |
| :--- | :--- | :--- |
| **OB-01** | **Irreversible write window.** `set_reversible` reads the current config, writes, then reads back. If the read-back raises, the write has already landed but `_before` was never set, so the value is unrecoverable. Measured: device `ledBarBrightness` 50 → 42, undo record `{}`, `undo()` → `AirgradientOneBlocked: nothing to undo`. | `src/adapters/airgradient_one.py:359-369`; `logs/00-lead/reproduction_probe.txt` |

**Why this is Critical and not High:** `docs/AIRGRADIENT.md` sells "exact undo" as the product's
differentiator over every other integrator. A reachable path that produces an un-undoable device change
does not degrade that claim, it falsifies it.

**Fix:** record the intent before the write, or capture `before` inside the same transaction and mark the
device `dirty` on read-back failure so `undo()` can still be offered. A one-line change to the ordering
closes it; the test already exists (`tests/adapter/test_writes_privacy_fuzz.py`).

### 3.2 High

| ID | Area | Finding | Evidence |
| :--- | :--- | :--- | :--- |
| **OB-02** | Adapter | Settle loop issues ~22 requests/second against a single-core ESP32-C3: 18 `GET /config` in 0.801 s because `poll_interval` defaults to 0.05 s inside a 0.8 s settle window. | `airgradient_one.py:73-74, 324-334`; probe log |
| **OB-03** | MQTT | No runtime consumer for `parse_mqtt_payload`; `PATTERNS` has no `airgradient/readings/#`. `docs/partners/AIRGRADIENT.md:20` calls it delivered, `:43` calls it planned. | grep over `src/`; `mqtt.py:596`; probe log |
| **OB-04** | Security | `netguard.local_host` returns `True` for `0.0.0.0`, `255.255.255.255` and `169.254.169.254` (link-local cloud metadata). The guard does not bound a host to the LAN. | `src/fabric/netguard.py:31-40`; probe log |
| **OB-05** | Robustness | `OverflowError` escapes `parse_mqtt_payload` on a large JSON integer (`1` × 400 digits) instead of `AirgradientOneError`. | `airgradient_one.py:116`; probe log |
| **OB-06** | Robustness | `RecursionError` escapes on deeply nested JSON: depth 20 000, payload 40 007 bytes, under the 65 536-byte `MAX_BODY`. | `airgradient_one.py:205`; probe log |
| **OB-07** | Frontend | A failed first load leaves the banner stuck on "Waiting for the first reading" forever: `update()` reads `snap.config.poll_s` outside the `!snap` guard, while `/api/airquality` answers 503 with no `config` field. | `src/ui/airquality.js:126, 373`; `src/server.py:381-382` |
| **AG-01** | Docs | The soak acceptance criterion recorded in the evidence file is wrong. It requires the `boot` counter to stay constant; AirGradient documents `boot` as *"Counts every measurement cycle"*. A healthy device can never satisfy this, and the real restart signal would be ignored. | `docs/evidence/airgradient-one-10dec.md` vs vendor `docs/local-server.md` |

### 3.3 Medium

| ID | Area | Finding | Evidence |
| :--- | :--- | :--- | :--- |
| OB-08 | Adapter | `reversible: True` is returned for a write that was not verified, contradicting the (absent) undo record. | `airgradient_one.py:369` |
| OB-09 | Identity | Discovery lowercases the serial for the pseudonym, ingest does not: one monitor can become two graph devices. | `discovery.py:50` vs `airgradient_one_ingest.py:20` |
| OB-10 | API contract | `snapshot()` keeps the old metrics and the old `state` after a failed read (`state` stayed `danger` with `online: False`). | `src/airquality.py:397-422` |
| OB-11 | MQTT | `Client.close()` never resets `_buf`; a reconnect can parse a stale frame as its CONNACK. | `mqtt.py:210-220` |
| OB-12 | Adapter | `parse_config` accepts any string as `configurationControl`; only `cloud` blocks writes, so a typo silently permits local writes. | `airgradient_one.py:166-167` |
| OB-13 | Data | 12 documented device fields never leave the adapter (`pm003Count`, `pm005Count`, `pm01Count`, `pm02Count`, `pm50Count`, `pm10Count`, `pm01Standard`, `pm02Standard`, `pm10Standard`, `tvocRaw`, `noxRaw`, `bootCount`). | `READ` at `:26-43` vs vendor schema |
| OB-14 | Product | No reading history; one monitor per instance; first-match discovery only. | `docs/AIR_QUALITY.md` Limits |
| OB-15 | Performance | A new `AirgradientOneTransport` is constructed on every poll, and each construction builds a Windows CA bundle for a plain-HTTP LAN path: **123 ms p50 per poll vs 0.8 ms when the transport is reused** (150×). | `src/airquality.py:302-304`; measured by lead |
| OB-16 | UI | A failed interface-language POST discards a valid `/api/voice` answer, so a speaking PC shows "Voice off". | `airquality.js:71-80` |
| OB-17 | A11y | CO2 danger is announced with `role="status"`/polite, and the live region's children are replaced every poll without `aria-atomic`, so an unchanged alert is re-announced every 10 s. | `airquality.js:142, 402` |
| OB-18 | Config | `config.enabled=false` is never read by the page; paused polling is displayed as "Monitor unreachable". | `airquality.js` |
| OB-19 | Docs/UI | The docs promise the monitor address is shown; `snapshot.host` is never rendered. | `airquality.py:407` |
| OB-20 | HA | No OpenBridge path turns an AirGradient reading into a Home Assistant entity or action; `Client.publish` cannot set RETAIN, so HA MQTT discovery cannot be published from OpenBridge. | `mqtt.py:276-287`; `tests/homeassistant/interop_matrix.csv` |
| OB-21 | Reliability | `AirQualityMonitor._run` and the mDNS retry/backoff path have no test at all; `fabric/discovery.py` sits at 20 % coverage under the AirGradient suite. | `logs/01-coverage/` |

### 3.4 Low and informational

| ID | Finding |
| :--- | :--- |
| OB-22 | Emulator defaults drift from the reference unit: `firmware` "3.1.4" vs "3.3.9", `model` "I-9PSL-DE" vs "I-9PSL". Partly explained: the vendor's own examples show `I-9PSL-DE` in `/config` and `I-9PSL` in `/measures/current`. |
| OB-23 | `airgradient_one.py:252-253` (`if status >= 300`) is unreachable dead code: `urllib` raises `HTTPError` first. |
| OB-24 | Branch `154->135` in `parse_measures` is structurally unreachable; a new unclassified metric would be dropped silently. |
| OB-25 | `evaluate()`'s docstring contradicts its hysteresis code; three different staleness rules exist across the page, the API and the QA module. |
| AG-02 | The MQTT payload carries no timestamp or sequence, so a consumer cannot detect a stalled publisher without stamping arrival time itself. |
| AG-03 | The serial is broadcast in clear in the mDNS instance name (`airgradient_<serial>.local`) and in every payload, which is exactly the identifier OpenBridge works to pseudonymise. Design note, not a defect. |

---

## 4. Cross-check against AirGradient's own documentation

Captured first-hand on 2026-12-10 from
`github.com/airgradienthq/arduino/blob/master/docs/local-server.md` and the AirGradient knowledge base.
This section exists because several OpenBridge assumptions could only be judged against the vendor's
words.

| Vendor fact | Consequence for OpenBridge |
| :--- | :--- |
| `/measures/current` documents 27 properties | `READ` exposes 16. Twelve documented fields are dropped (OB-13). |
| `boot` "Counts every measurement cycle" | The recorded soak criterion (boot must stay constant) is invalid (AG-01). |
| `bootCount` is "Required for Home Assistant compatibility" | The field HA keys on is not exposed (OB-13, OB-20). |
| `configurationControl` ∈ `both`, `local`, `cloud` | Only `cloud` is refused; an unknown value silently permits writes (OB-12). |
| Topic is `airgradient/readings/<serialno>`, published every 60 s, same generator as `/measures/current` | OpenBridge's topic assumption is correct; the parser cannot drift from the REST parser on the device side. |
| "Missing or invalid sensor readings are omitted completely. There are no null placeholders." | `parse_measures` correctly skips absent keys; its null branch is defensive only. |
| "There is no timestamp or unit field" | An MQTT-fed reading cannot be aged without a local arrival stamp (AG-02). |
| Reference kit ships without SHT40/SGP41 | `atmp`, `rhum`, `tvocIndex`, `noxIndex`, `pm02Compensated` are absent on the reference unit, yet the emulator always emits them (B-01). |
| Vendor examples show firmware 3.7.0; the reference unit is 3.3.9 | Any report to R&D must state which firmware it describes. |

---

## 5. Coverage

Branch coverage, measured with `coverage run --branch`. Baseline is the AirGradient test set; "after" adds
the new tests from this campaign.

| Module | Baseline | After | Missing at baseline |
| :--- | ---: | ---: | :--- |
| `src/adapters/airgradient_one.py` | 84 % | 99 % | 29 statements, 28 partial branches |
| `src/adapters/airgradient_one_emulator.py` | 86 % | 98 % | 13 statements |
| `src/fabric/airgradient_one_ingest.py` | 85 % | 100 % | 2 statements |
| `src/airquality.py` | 82 % | 99 % | 48 statements |
| `src/airquality_qa.py` | 97 % | 100 % | 6 statements |
| `src/fabric/mdns.py` | 72 % | 100 % | 53 statements |
| `src/fabric/discovery.py` | 20 % | 38 % | 211 statements |
| `src/adapters/home_assistant.py` | 82 % | 100 % | 74 statements |
| `src/ui/airquality.js` | 0 % | 96 % of lines | the file had no test runner at all |

Two facts from the gap analysis matter more than the percentages:

- **292 of the 578 identified gaps are covered by the rest of the repository's suite.** But for the
  adapter, the emulator and the ingest module the figure is **0**: no other test file in the repository
  reaches a single adapter guard. Those guards are only as good as this campaign's tests.
- **The `/api/airquality/*` HTTP surface is untested end to end.** `src/server.py:267-328` is missing
  from whole-suite coverage; no test names the route.

The full 578-row gap matrix, each row carrying file, line, guarded behaviour, risk and the test that
should close it, is in `gaps.json` (generated by the coverage agent, every row stamped with the commit).

---

## 6. What was deliberately not done

Stated plainly so the R&D team does not over-read this document.

- **No physical hardware was touched.** Every network interaction in this campaign is the in-repo
  emulator or a loopback socket. The only hardware numbers are quoted from
  `docs/evidence/airgradient-one-10dec.md` and attributed there.
- **No window-shade/benchtop bench was run.** `BENCH_PROTOCOL.md` is a protocol to execute, not
  a result.
- **No real Home Assistant, no real MQTT broker.** All HA and broker interactions are fakes. The HA YAML
  in `tests/homeassistant/` was checked by a purpose-built parser, not by Home Assistant.
- **The farm of 578 gaps is a static analysis**, not a proof that each gap matters. The risk column is an
  engineering judgement.
- **The whole-repository suite has 3 pre-existing failures at this commit**
  (`unit.test_consent_inventory`, `verify.test_emu_harness_timeout`, plus one more), all in
  consent-inventory and Android-emulator harness tests. None touches an AirGradient module, and none was
  introduced by this campaign: the campaign added documentation and test files only, no production code.

---

## 7. Recommended next actions

Ordered by what unblocks the most. Owner in brackets.

| # | Action | Why now | Effort |
| :--- | :--- | :--- | :--- |
| 1 | Close OB-01 (record `before` before the write) | It is the only Critical and it is a few lines | 0.5 d |
| 2 | Fix AG-01 in the evidence file and the bench protocol | The R&D team would otherwise chase a phantom defect on the bench | 0.5 d |
| 3 | Align the emulator with the reference kit (sensor-absent profile) | Every sensor test currently proves the wrong payload shape | 1 d |
| 4 | Decide the MQTT position: wire it, or correct both doc lines | The partner page contradicts itself today | 0.5 d (docs) or 3 d (wiring) |
| 5 | Harden `netguard` (reject `0.0.0.0`, broadcast, link-local) | One-line guard, real SSRF value | 0.5 d |
| 6 | Bound the settle loop and reuse the transport | 22 req/s and 123 ms/poll are both self-inflicted | 1 d |
| 7 | Convert the parser contract to "only `AirgradientOneError` escapes" | Makes OB-05/OB-06 structural rather than two special cases | 1 d |
| 8 | Add a CI coverage gate on the AirGradient modules | Nothing in CI would catch a regression today | 0.5 d |
| 9 | Execute `BENCH_PROTOCOL.md` on real hardware | It is the only path to `HARDWARE_VERIFIED` | 2 d bench time |

---

## 8. Reproduction

Everything in this document can be re-derived. From the repository root:

```bash
# 1. The 11 headline findings, one command, exits 0 only if all reproduce
python docs/partners/airgradient_one/tests/run_probe.py

# 2. The baseline AirGradient suite
python -m pytest tests/partners/test_airgradient_one.py tests/unit/test_airquality.py \
    tests/unit/test_airquality_qa.py tests/fabric/test_home_assistant.py \
    tests/fabric/test_mdns.py tests/unit/test_discovery.py tests/runtime/test_primitives.py -q

# 3. The new campaign tests, per area
for area in adapter coverage e2e homeassistant improvements mqtt; do
  python -m pytest "docs/partners/airgradient_one/tests/$area" -q
done

# 4. The frontend tests (no dependency, Node >= 22)
node --test docs/partners/airgradient_one/tests/frontend/

# 5. Coverage
python -m coverage run --branch -m pytest docs/partners/airgradient_one/tests -q
python -m coverage report -m
```

Raw captured output for every command cited in this document is under `logs/`, one directory per area,
with the lead agent's own runs in `logs/00-lead/`.

---

<sub>Prepared by an eight-agent audit campaign. Every number in this document is either reproduced in
`logs/00-lead/reproduction_probe.txt` or quoted from a named file in `logs/`. OpenBridge is licensed
AGPL-3.0; the AirGradient adapter carries the Apache-2.0 integration-kit notice.</sub>
