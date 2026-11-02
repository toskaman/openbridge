# Engineering requests (DRAFT, 02 Nov 2026) — none executed

Status: DRAFT ONLY. Prepared by the final jury synthesizer from workstream
evidence. No code changed, no build/test run, no device action taken.
Owner triages; engineering executes. Worktree:
`E:/OpenBridge-Overnight/worktrees/jury-first-place` (git-UNVERIFIED).

## ER-1 — Video P0 patch + duration fit (from §14)

- **Severity:** P0 (Demo 25% guide weight).
- **Evidence:** v2 is a verified-dispatch film, not a motion film, 159.33s
  silent — `14_VIDEO_CRITICAL_REVIEW.md:17-26`; build doc
  `docs/jury/VIDEO_BUILD_V2.md:3-7,39-41,71-73` (per `14:3-15`).
- **Judging impact:** J7 Demo 5.5/10 stands; breakthrough unclear in 15s.
- **Suggested fix:** apply §14 P0 list (EDL-9 no-tx-caption, STATIC +
  no-footage labels, GAP row, suite card rev, provenance bar); rebuild only
  with `scripts/video/build_jury_video.py`; fit portal max (action 18-2 first).
- **Acceptance:** new cut + SHA256SUMS + scene map; PROVES/CLAIMS per §14;
  duration within portal spec; zero mock-up beats.
- **Regression risk:** LOW (new cut alongside v2; v2 bytes retained).

## ER-2 — Suite-count + CI reconciliation at submitted SHA

- **Severity:** P0 (credibility; Tech depth 20%).
- **Evidence:** 2096/2096 on v0.2.0 vs 2055/2055 F90 tree —
  `13_JURY_PITCH_PACKAGE.md:20-23`; revision-bound rule ibid.
- **Judging impact:** stranger-jury N1 contradiction; Tech-depth cap.
- **Suggested fix:** one unittest rerun at submitted SHA + Actions re-check;
  sync citing docs to `count@rev` form.
- **Acceptance:** `count/count @ <sha>, exit 0, seconds` + CI link; no bare
  counts in jury scope docs.
- **Regression risk:** NONE (read-only rerun + doc sync).

## ER-3 — full_control re-pair + stale-code clearing

- **Severity:** P1 (security + HCD consent story).
- **Evidence:** re-pair gap + stale codes — `docs/jury/ADVERSARIAL_AUDIT_V2.md`
  (per `02` J6/J9 synthesis and prior result 4).
- **Judging impact:** J6 5.5/10 and J9 consent-gap notes stand.
- **Suggested fix:** minimal fix clearing stale pairing codes on re-pair with
  a receipted denial proof; no protocol redesign pre-deadline.
- **Acceptance:** re-pair run shows stale code denied + fresh grant receipted;
  audit note updated with tx ids.
- **Regression risk:** MEDIUM (auth path) — gate behind existing relay tests;
  keep old behavior under flag if unsure, otherwise defer post-deadline.

## ER-4 — Fresh Glimmer inference check on demo host (optional)

- **Severity:** P2 (Meta-tooling 25% depth, not breadth).
- **Evidence:** recorded 31-Oct session is the cited inference; OOM arm BLOCKED
  (`05/06` U1; `docs/jury/MODEL_USAGE_AND_EVALUATION.md` per prior result 12).
- **Judging impact:** none if skipped — winners need no live Glimmer (U4 in 09);
  small upside if a same-host rerun passes.
- **Suggested fix:** only if host has >=24GB free RAM/VRAM: run the registered
  offline harness for one panel case; record digest + pass/fail.
- **Acceptance:** receipted pass/fail with model id + digest; OOM labeled, never
  hidden.
- **Regression risk:** NONE (read-only eval; no product change).

## ER-5 — Companion-side (Java/Kotlin) enforcement mirror verification

- **Severity:** P1 (do not over-claim device-side guarantees).
- **Evidence:** server-side MAC/revoke verified in `src/fabric/relay.py` (per
  prior result 8); Companion RelayServer/Aead mirror NOT re-read (U8 in 02/03).
- **Judging impact:** J6 device-side claims stay server-side-only until checked.
- **Suggested fix:** docs-only read of RelayServer.java/Aead (nonce cache,
  hold-to-send) + one-line confirmation note; no code change implied.
- **Acceptance:** named file+line confirmation or explicit UNKNOWN retained.
- **Regression risk:** NONE (read-only).

## ER-6 — License-declaration docs sync (after owner portal check)

- **Severity:** P0 (eligibility; J5 adoption).
- **Evidence:** MIT at v0.2.0 vs PolyForm Strict 1.0.0 at HEAD —
  `docs/jury/SUBMISSION_FIELDS_DRAFT.md:16-19`; OPEN-17 —
  `docs/jury/COMPLIANCE_CHECKLIST.md:29`.
- **Judging impact:** adoption capped until the submitted rev's license is
  declared and the judge path is executable.
- **Suggested fix:** after owner confirms portal scope, sync submission fields
  + README judge path to declare `<license> @ <submitted rev>`.
- **Acceptance:** one declaration line, portal-consistent, judge path runnable.
- **Regression risk:** NONE (docs only).

## ER-7 — Gallery/shipping hygiene (counts-as-of-tag)

- **Severity:** P2.
- **Evidence:** test-count drift + gallery entry missing (prior results 8, 3).
- **Judging impact:** minor credibility; bonus Community stays PARTIAL.
- **Suggested fix:** counts-as-of-tag sync pass; owner submits gallery entry
  (OWNER-ONLY step, not engineering).
- **Acceptance:** tag-anchored counts; gallery URL recorded.
- **Regression risk:** NONE.
