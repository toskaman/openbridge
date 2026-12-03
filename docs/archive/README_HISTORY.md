# OpenBridge — README history (superseded by the jury README, kept for provenance)

> **Historical record (Meta AI hackathon, October–November 2026).** Kept unchanged for provenance. Licence
> statements below describe that time: since 30 November 2026, OpenBridge is open source under the GNU AGPL-3.0
> ([licensing](../LICENSING.md)). `CONTRIBUTIONS.md` and the hackathon licence files mentioned here were removed that day.

A local device workspace for inspecting facts, understanding permissions and making evidence-backed decisions.

## Current release: read-only device workshop

Working English browser workspace with an explicitly **SIMULATED** fixture and separate, opt-in **Android USB** and **Freebox gateway** sources. One authorized physical Android phone has been inspected using fixed read-only ADB commands. No physical device changes or physical Undo are available. A separate **SIMULATED change & Undo** sandbox demonstrates durable snapshots and exact restoration without accessing hardware. Meta Muse Spark 1.3 contributed the visual design; this development use is recorded separately from an actual supervised runtime-core inference on synthetic facts. Default startup keeps cloud requests disabled. Physical actions and Undo remain unavailable.

## Run on Windows

Install Python 3.14.4 from python.org and Git. No third-party runtime packages are required.

```powershell
git clone https://github.com/toskaman/openbridge.git
cd openbridge
powershell -ExecutionPolicy Bypass -File scripts/setup/setup.ps1
powershell -ExecutionPolicy Bypass -File scripts/verify/verify.ps1
powershell -ExecutionPolicy Bypass -File scripts/run/run.ps1
```

Open **http://127.0.0.1:18765**. Select **Refresh demo**, then **Inspect evidence**. For a real phone, select **Android USB**, authorize USB debugging on the phone, then select **List USB devices**. Install Android Platform Tools from the official Android developer site if ADB is missing. **Freebox gateway** reads public identity only; it does not pair or access router settings. **View recorded Meta proof** displays the previous verified runtime-core call without making another request. Ctrl+C stops the server. Use the numeric loopback address; alternate Host values are deliberately rejected.

Cross-platform commands: `python -m unittest discover -s tests -v`, then `python -m src.server`. Optional port: `python -m src.server --port 8766`.

## Boundaries

The server binds exclusively to loopback. Exact Host/Origin validation, a per-process CSRF token, bounded JSON input, fixed static routes and a restrictive browser content policy protect the inspection endpoint. This development server is intended for one trusted local user; it is not an Internet deployment. All device write routes are absent. Android discovery is opt-in; serial numbers stay inside the adapter. Offline and unauthorized devices cannot be inspected.

## Project records

Visual design attribution: **Meta Muse Spark 1.3**, actual request on 26 October 2026. See [design receipt](../evidence/receipts/meta-design-receipt.json) and [English design proposal](visual-meta-proposal.md). Estimated token cost: **$0.01219975**, using promotional credits verified in the Meta dashboard before the supervised call. This is an estimate, not a provider invoice. A separate [runtime receipt](../docs/runtime-meta-receipt.json) records a real Muse Spark 1.3 advisory call through the application broker, estimated at **$0.00335475**. The interface can display this explicitly recorded proof without spending credits. Live requests require a fresh supervised free-credit observation and conservative durable reservations; see [free-credit operation](../safety/FREE_CREDITS.md). A live browser-to-provider session is not claimed.

The simulated recovery sandbox records its snapshot before mutation, verifies read-back, and restores the exact original value. It survives page reloads and refuses external conflicts. See [simulation receipt](../evidence/receipts/simulated-transaction-receipt.json). This is not physical-device rollback evidence. Reproduce the core simulation with `python -m dev.transaction_smoke`; the private journal stays outside Git.

See CONTRIBUTIONS.md for origin, docs/DEVICE_SCOPE.md for supported capabilities, docs/evidence/EVIDENCE_LEDGER.md for checks, docs/RISK_REGISTER.md for limitations, and docs/safety/BOUNDARIES.md for the runtime model policy. Preparation documents and utilities are maintained separately and are not included as event-built product work.

Licensed under [PolyForm Strict 1.0.0](../../LICENSE) (see [licensing](../LICENSING.md)). Python's standard library and browser-native APIs are the only runtime dependencies.

## Controlled physical-write status

An isolated, explicitly opted-in verifier exists for one authorized USB phone's screen timeout. The tested phone **rejected the write**. The exact original value was independently read back and preserved; no successful physical change or physical Undo is claimed. See [recorded blocked attempt](../evidence/receipts/physical-transaction-attempt.json).

The web interface remains physically read-only, even if a physical engine is accidentally supplied to its simulated sandbox route. Do not retry the physical verifier without reviewing the existing evidence and the device's normal authorization. It never roots a phone or bypasses protected consent. Recovery-only mode can inspect/restore an interrupted journal without initiating a new change: `python -m dev.physical_transaction_smoke --confirm-owned-device --recover-only`.

## Live Android connection updates

Selecting **Android USB** starts a local ADB event stream. Plugging in, unplugging or authorizing a device refreshes the redacted inventory without periodic device polling. Switching sources closes the stream; manual listing remains available if tracking fails. Connection changes invalidate pending inspection results so stale device evidence is not displayed as current.

Tracking uses an owned `adb track-devices` subprocess, starts only with an opted-in subscriber, and shuts down when subscriptions end. It sends no device data to a model and triggers no writes. An offline emulator may appear separately from USB phones; its transport label identifies it explicitly.

## Optional browser verification

Runtime needs no third-party Python packages. For the pinned browser-test environment, run `python -m pip install -r requirements-dev.txt`, then `python -m playwright install chromium` and `python -m tests.e2e.offline_smoke`.

This isolated check starts its own temporary server and synthetic journal. It verifies the English interface, recorded model proof, simulated change/reload/Undo and missing-device guidance at four widths. Hardware responses are controlled and no provider calls are made. The same check runs in the Linux CI browser job; unit/integration tests run on Windows and Linux.

## Evidence walkthrough preview

A captioned English preview was published with the alpha.2 release (retired by the owner on 09-Nov-2026). It is 177 seconds, 1080p/30fps, intentionally silent, and records actual application interactions. Its [public manifest](../jury/DEMO_PREVIEW.json) pins the captured source revision and states which evidence is recorded or simulated. This is a preview, not a final contest submission.

## Optional local Meta reasoning — Built with Llama

`python -m dev.start_local_meta --pull-model` starts a separate CPU-only Ollama service on 127.0.0.1:11437 with a private model directory and pulls Meta **Llama 3.2 3B Instruct** (`llama3.2:3b-instruct-q4_K_M`, manifest digest `a80c4f17…b8b72`, ~2 GB). Then run `python -m src.server --local-meta` (or `run.ps1 -LocalMeta`). Your existing Ollama service is left untouched.

The digest is verified before every call; unknown or retagged models fail closed, and there is no cloud fallback. After inspecting an authorized Android phone, **Request Meta advice** sends only allowlisted numeric facts (battery, free storage, screen timeout), re-read by the server, to the local model. Output is schema-checked English advice with `inspect_only` action; it cannot change the device. A recorded CPU call on synthetic facts is in [docs/evidence/receipts/local-meta-smoke-receipt.json](../evidence/receipts/local-meta-smoke-receipt.json) (8.4 s, 211 tokens, $0). A local call on real ADB facts is **NOT TESTED** yet.

Llama 3.2 is licensed under the Llama 3.2 Community License, Copyright © Meta Platforms, Inc. Model weights are not included in this repository.

## README as of 31 Oct 2026 (pre-redesign snapshot)

The full 35 KB README (detailed capability table, What's-new changelog 27–31 Oct,
V4 status table, bonus-award table) is preserved byte-identical in
[archive/README_2026-10-31.md](README_2026-10-31.md) — note its inner
links are root-relative and resolve at repo root, not in-place. It was superseded
by the focused jury presentation rewrite on branch
`feat/jury-presentation-redesign`. Counts and statuses in the snapshot are
historical; current truth lives in [RELEASE_STATUS.md](RELEASE_STATUS.md) and
[DEVICE_EVIDENCE.json](../DEVICE_EVIDENCE.json).

## Physical change and Undo — verified

The isolated verifier `python -m dev.physical_package_smoke --confirm-owned-device --package org.nixgame.ruler` disables one allowlisted optional app for Android user 0, verifies it, then restores the exact original enabled-state code. One real run on an owned phone passed: default -> disabled-user -> default, independently confirmed with dumpsys. See [receipt](../evidence/receipts/physical-package-receipt.json). The browser remains physically read-only for now.

## Verifiable device agent (local Meta)

Start with `python -m src.server --local-meta --agent`. Inspect an authorized Android phone, choose an owner goal (Review only / Declutter optional apps) and select **Ask Meta for a plan**. The pinned local Llama 3.2 3B proposes at most one reversible step; a deterministic gate decides; nothing runs without explicit consent; the change is read back independently and **Undo** restores the exact original Android state. A real run is recorded in [docs/evidence/receipts/agent-loop-receipt.json](../evidence/receipts/agent-loop-receipt.json) (raw dumpsys `enabled=0 -> 3 -> 0`). The real-hardware browser check is `tests/e2e/agent_physical_smoke.py` (not part of CI).

## Meta Muse Glimmer (open weights, local)

`python -m dev.start_glimmer --pull-model` starts a private Ollama service on 127.0.0.1:11438 and pulls `muse-glimmer:30b-q4_K_M` (18 GB). Its digest `de878ce3…64c1` equals the SHA-256 of the official registry manifest and is pinned; any other digest fails closed. Then run `python -m src.server --local-meta --glimmer --agent`. Measured on an RTX 4060 Ti 16 GB (78% of weights in VRAM): about 17 s per agent plan, $0. Receipt: [docs/evidence/receipts/glimmer-smoke-receipt.json](../evidence/receipts/glimmer-smoke-receipt.json). Ablation against Llama 3.2 3B and a rules-only baseline: [docs/benchmark/STATUS.md](../benchmark/STATUS.md).
