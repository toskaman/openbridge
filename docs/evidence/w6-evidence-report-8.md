# W6 evidence report 8 — discovery fuzz, capability hardening, intent evaluation (SIMULATED)

Date: 2026-12-14 (Paris). Scope: local dev machine, loopback/hostile fake transports only. No ChinaPC/Sonoff hardware was present. Partner credits line: prepared for ChinaPC (SZBOX) W6 + Sonoff ZBDongle-E bench validation.

## Added

| Item | File | Result |
| --- | --- | --- |
| Discovery hostile fuzz: seeded bytes, truncated JSON/XML, wrong types, nulls, giant fields, encoding lies, budget exhaustion (4711+ cases) | `tests/unit/test_discovery_fuzz.py` | CREATED, 27 tests OK |
| Capability hostile inputs: version/type coercion, hostile manifest/registry, mutation isolation, caps-only contract (19 tests) | `tests/unit/test_capability_hostile.py` | CREATED, 19 tests OK |
| Real bugs found by fuzz and fixed in src | `src/fabric/discovery.py`, `src/fabric/ssdp.py`, `src/ai/discovery.py` | FIXED (field validation; `LookupError` caught on unknown encoding) |
| Intent model evaluation: 12 labelled FR requests over the offline rule engine, 10 synthesized prompts x3, Ollama path skipped when loopback down | `tests/unit/test_intent_eval.py` | CREATED, valid-label rate 11/12 = 0.9167 ≥ 0.5 gate; accuracy 8/12 = 0.6667 RED-MODEL against 0.75 gate; median 0.293 s, P95 170.668 s (Ollama live) |
| Partner-kit conformance: 25 tests (health, contracts, capabilities, one-time token, idempotent create, undo) | `tests/integration/test_partner_kit_conformance.py` | CREATED, 25 tests OK |
| CORPUS.md: dataset inventory, WER/SNR pipeline, intent accuracy report, 6 missing-test gaps with commands | `docs/evidence/CORPUS.md` | CREATED |
| Planner fault catalog: 6 tests (timeout, crash, malformed usage, busy lock) | `tests/forge/test_planner_fault_catalog.py` | CREATED, 6 tests OK after fixes |
| Wave-demo smoke: 8 tests (capabilities/conflict/whoami) | `tests/unit/test_wave_demo_smoke.py` | CREATED, 8 tests OK |
| CPace constants/leb128 edges | `src/fabric/cpace.py`, `tests/unit/test_cpace_math.py`, `tests/unit/test_cpace_edges.py` | 29 edge tests OK; Java-parity analysis: no bug found (API-only asymmetries, used domain complete) |
| WER parquet path (datasets offline config fails on this machine) + SNR levels | `tests/unit/test_wer_fleurs.py` | 8 FLEURS samples, mean WER 0.3479887741930076 (threshold 0.45); SNR clean 0.3158 / 20 dB 0.2105 / 10 dB 0.5263 / 0 dB 1.0, identical on rerun |

## Fixes driven by real failures (oracle = repo's own committed tests)

- Planner deadline: `_call_with_deadline` abandoned-thread handling previously raised `KeyError 'result'` and broke concurrent-busy semantics; lock now retained until the abandoned thread ends. Catalog test04 declares an explicit 5.0 s timeout.
- Partner-kit undo: test aligned to the committed deliberate contract (a second set is blocked while an Undo is pending, since `89cb6a589c`; `docs/TRANSACTION_AND_UNDO.md`). No production code changed for this.
- SSDP parse: `LookupError` (unknown encoding) now caught alongside `UnicodeDecodeError`.

## Mutation checks (wave 8)

| Mutation | Result |
| --- | --- |
| capability version check removed | KILLED (after `.pyc` purge; first "survived" reading was a stale-cache artifact, namespace identical output) |
| discovery `isinstance` guards removed | KILLED (tests FAIL) |
| parse_description `LookupError` catch removed | KILLED |
| planner `_checked_usage` neutralized | KILLED |

## Verification commands (actual runs)

- `python -m unittest tests.unit.test_discovery_fuzz tests.unit.test_capability_hostile tests.integration.test_partner_kit_conformance tests.forge.test_planner_fault_catalog tests.unit.test_wave_demo_smoke tests.unit.test_cpace_edges tests.unit.test_wer_fleurs -v` → fuzz 27 OK, capability 19 OK, partner conformance 25 OK, planner catalog 6 OK, wave demo 8 OK; WER measured (values above).
- `python -m unittest tests.unit.test_intent_eval -v` → valid-label gate PASS; accuracy RED-MODEL (0.6667 < 0.75), expected and reported, no threshold lowering.
- Scoped `audit_test_diff.py` (wave-8 file set, raw-byteแพร diff): PASS, high=0 medium=0 low=2 (fault-injection sleeps in the planner catalog).
- Protected files diff: only additive template rows `not run`/`empty`; no fabricated result. Partner credits preserved.

## Commands run

```
python -m unittest tests.unit.test_discovery_fuzz tests.unit.test_capability_hostile tests.integration.test_partner_kit_conformance tests.forge.test_planner_fault_catalog tests.unit.test_wave_demo_smoke tests.unit.test_cpace_edges tests.unit.test_wer_fleurs -v
python -m unittest tests.unit.test_intent_eval -v
audit_test_diff.py --diff-file wave8.diff (scoped, raw bytes)
```

## Exit codes

Exit code of the combined module run: 0 (27+19+25+6+8 tests OK plus WER measurement). Exit code of `test_intent_eval`: 0 with the accuracy gate reported RED-MODEL in output (valid-label gate PASS). Audit exit code: 0. The combined full-suite discover exit code was non-zero only because of pre-existing owner-WIP failures isolated in report 7, not this wave.

## Rouge / Vert (avant / après correctif)

- Rouge (avant correctif): fuzz inputs crashed discovery parsers (`LookupError` on unknown encoding, unvalidated field types); planner deadline raised `KeyError 'result'`.
- Vert (après correctif): dedicated src fixes; the new test modules fail on the pre-fix code paths and pass after (27, 19, 6 tests OK). Partner-kit undo test aligned to the committed contract: rouge against the wrong expectation, vert against the documented rule.

## Mutation testing status

Performed: 4 manual mutations (capability version check removed, discovery guards removed, LookupError catch removed, planner usage neutralized). Result: 4/4 KILLED by the new tests (after `.pyc` purge for the capability case).

## Static checks

`audit_test_diff.py` scoped PASS (high=0 medium=0 low=2 fault-injection sleeps). `dev.check_docs` and `dev.device_registry --check` OK in the close-out run. Type/lint tooling: not configured in this repo; not executed, stated here.

## Changed files

Created: `tests/unit/test_discovery_fuzz.py`, `tests/unit/test_capability_hostile.py`, `tests/integration/test_partner_kit_conformance.py`, `tests/forge/test_planner_fault_catalog.py`, `tests/unit/test_wave_demo_smoke.py`, `tests/unit/test_cpace_edges.py`, `tests/unit/test_wer_fleurs.py`, `tests/unit/test_intent_eval.py`, `docs/evidence/CORPUS.md`, `docs/evidence/w6-evidence-report-8.md`. Modified: `src/fabric/discovery.py`, `src/fabric/ssdp.py`, `src/ai/discovery.py`, `src/fabric/cpace.py`, `src/forge/planner_v2.py`, `src/forge/meta_planner.py`, `README.md`, `README.fr.md`, `CHANGELOG.md`.

## Non testé / limites / risques résiduels

Not tested on real hardware: everything (no W6 or dongle present). Streaming whisper decode not tested (torchcodec DLL broken on this machine). Intent model accuracy below the 0.75 gate (0.6667) is an open owner-retraining item, reported RED-MODEL by design. Residual risk: fuzz corpus is seeded and finite; new hostile shapes may still find paths.

## Honest limits

- Ollama latency numbers are this machine only; the intent model below threshold needs owner retraining (corpus draft in report 9). WER used a locally cached FLEURS subset through a pyarrow route because the datasets library path fails offline here; streaming decode is broken on this machine (torchcodec DLL), so no streaming claim is made. All values labelled SIMULATED/LOCAL measurement, never hardware proof.
