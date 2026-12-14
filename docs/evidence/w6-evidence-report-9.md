# W6 evidence report 9 — simple wins wave: FR conformance, coverage census, pure suites, audits (SIMULATED)

Date: 2026-12-14 (Paris). Scope: documentation and fast pure-helper tests on the dev machine. No hardware present; no network. Partner credits line: prepared for ChinaPC (SZBOX) W6 + Sonoff ZBDongle-E bench validation.

## Added

| Item | File | Result |
| --- | --- | --- |
| Partner conformance matrix, French pair | `docs/partners/CONFORMANCE.fr.md`, `docs/translations.json` | CREATED; `dev.check_docs` 107 pairs OK; registry check OK |
| Coverage census of 247 source modules | `docs/evidence/UNCOVERED_MODULES.md` | CREATED: 2 modules with no test import (`src/glasses/icons.py`, untracked `src/sdk/adapter_contract.py`); 101 without a dedicated test file, ranked |
| Pure-helper suites (hypotheses 12, fabric diagnosis 12, voice/STT validation 23, model resolution 23) | `tests/unit/test_hypotheses_pure.py`, `tests/unit/test_fabric_diagnosis_pure.py`, `tests/unit/test_voice_stt_pure.py`, `tests/unit/test_glimmer_pure.py` | CREATED, 70 tests OK in milliseconds |
| Relative-link sweep of main docs | `docs/evidence/LINK_SWEEP.md` | CREATED: 469 links checked, 0 broken |
| Device-registry gap audit | `docs/evidence/REGISTRY_GAPS.md` | CREATED: 30 adapter contracts, 16 without a dedicated registry row; CrowPanel split identity to reconcile (`crowpanel` vs `crowpanel_display`) |
| Intent corpus extension draft, 12 FR requests | `docs/evidence/INTENT_CORPUS_DRAFT.md` | CREATED, explicitly unvalidated; needs human labelling before use |
| Day 14 / Day 30 protocol vs real CLI help | `docs/evidence/PROTOCOL_CLI_CHECK.md` | CREATED: 10 subcommands exist, every cited option exists; 5 wording gaps listed for correction |
| WhatsNew entries (wave 9) + trim | `README.md`, `README.fr.md` | Written, `dev.check_whats_new --fix` trimmed, `tests.unit.test_whats_new` 10 tests OK |

## Verification commands (actual runs)

- `python -m unittest tests.unit.test_hypotheses_pure tests.unit.test_fabric_diagnosis_pure tests.unit.test_voice_stt_pure tests.unit.test_glimmer_pure -v` → 70 tests OK.
- `python -m dev.check_docs` → 107 pairs OK. `python -m dev.device_registry --check` → OK (59 rows).
- Scoped `audit_test_diff.py` (wave-9 file set): PASS, high=0 medium=0 low=0.
- Suite then re-run in the combined close-out validation.

## Commands run

```
python -m unittest tests.unit.test_hypotheses_pure tests.unit.test_fabric_diagnosis_pure tests.unit.test_voice_stt_pure tests.unit.test_glimmer_pure -v
python -m dev.check_docs
python -m dev.device_registry --check
audit_test_diff.py --diff-file wave9.diff (scoped, raw bytes)
python -m unittest tests.unit.test_whats_new
```

## Exit codes

Exit code 0 for each command above: 70 pure tests OK, 107 doc pairs OK, registry check OK, audit PASS, whats_new 10 tests OK.

## Rouge / Vert (avant / après correctif)

- Rouge (avant correctif): the four helper areas had no dedicated test file (census in `UNCOVERED_MODULES.md` marks them untested).
- Vert (après correctif): the new suites pass against the current code and pin observable contracts (TypeError on None, exact confidence values, degraded-path behaviour). Any behaviour change will now turn these red, which is the intended regression net.

## Mutation testing status

Not executed for this documentation-and-pinning wave: no production code changed, so there is no behaviour diff to mutate. Stated explicitly instead of a vacuous claim. Mutation proof for production changes lives in reports 7 and 8.

## Static checks

`audit_test_diff.py` scoped PASS (high=0 medium=0 low=0). `dev.check_docs` 107 pairs OK. Type/lint tooling: not configured in this repo; not executed, stated here.

## Changed files

Created: `docs/partners/CONFORMANCE.fr.md`, `docs/evidence/UNCOVERED_MODULES.md`, `docs/evidence/LINK_SWEEP.md`, `docs/evidence/REGISTRY_GAPS.md`, `docs/evidence/INTENT_CORPUS_DRAFT.md`, `docs/evidence/PROTOCOL_CLI_CHECK.md`, `tests/unit/test_hypotheses_pure.py`, `tests/unit/test_fabric_diagnosis_pure.py`, `tests/unit/test_voice_stt_pure.py`, `tests/unit/test_glimmer_pure.py`, `docs/evidence/w6-evidence-report-9.md`. Modified: `docs/translations.json`, `README.md`, `README.fr.md`, `CHANGELOG.md`.

## Non testé / limites / risques résiduels

Not tested: mutation of the pinned helpers (no prod change this wave, see above); runtime behaviour on hardware (none present); the intent corpus draft labelling (human step pending). Residual risk: the glimmer suite pins uncommitted owner constants and will need an update if that WIP is reverted.

## Honest limits

- Census and audits are static analysis of this checkout, not runtime proof. The glimmer pure suite pins the current uncommitted constants of `src/ai/glimmer.py`; if the owner reverts that WIP, the suite must be updated. The intent corpus draft is unvalidated by design. CrowPanel registry identity and registry gaps are reported, not fixed, because both touch owner WIP. Door/plug behaviour on the real W6 remains entirely pending hardware delivery.
