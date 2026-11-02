# Bonus-prize opportunity matrix (02 Nov 2026)

Analyst note: nothing in this file is organizer-confirmed. Every bonus name,
rule, and verdict below is either verified against the cited source or marked
UNKNOWN with the exact verification step. No submission, post, vote, or
contact was made; this is research + readiness analysis only.

Context: Meta Global AI Developer Hackathon 2026, Indie Developer track.
Primary theme: Push the Frontier. Secondary: Build for Your World
(`docs/jury/SUBMISSION_FIELDS_DRAFT.md:12-13`).

## 0. What the organizers actually published (verified 2026-11-02)

Read in full on 2026-11-02:

- https://dev.meta.ai/events/global-hackathon (accessed 2026-11-02)
- https://cerebralvalley.ai/e/meta-ai-developer-hackathon (accessed 2026-11-02)
- https://cerebralvalley.ai/e/meta-ai-developer-hackathon/waiver (accessed
  2026-11-02; page renders a JS shell with no retrievable rules text)

CONFIRMED on both public event pages (identical text):

- $1,000,000 total cash prize pool; every project enters exactly one track.
- Indie Developer track: individual builders and students; judged on
  creativity, technical ambition, and whether it works.
- Two project themes: Build for Your World; Push the Frontier ("Give a
  machine a new capability ... unlock a better way to understand and control
  a physical system").
- Key dates: submissions due Nov 4, 9:00 PM ET; judging Nov 4–8; closing
  ceremony / winners announced Nov 9. Dates may change at Meta's sole
  discretion; changes are posted on the event page.
- Permitted tooling direction: Muse Spark series, Muse Image, SAM 3.1 via
  Meta Model API, Meta open-weights models, Muse Code coding agent.
- Eligibility exclusions on the public pages: sanctioned/export-controlled
  persons and listed countries/regions; Meta and Cerebral Valley employees /
  contractors / interns, government-affiliated individuals, immediate
  families and same-household members are not eligible.
- "Official Rules will be published before the Hackathon begins on October
  26, 2026 and must be accepted by the selected participants." The full
  Official Rules therefore live in the participant portal / acceptance flow,
  not on the public pages.

NOT on either public page (verified by full-text search 2026-11-02):

- No bonus / special-prize category names of any kind.
- No scoring rubric or percentage weights.
- No community-vote, gallery, or "most viral" rules; no engagement
  measurement window; no multi-award / stacking rules.

## 1. Scoring rubric — UNCONFIRMED on public pages

The 30/25/25/20 split (Impact 30%, Creative/substantive Meta AI tooling 25%,
Demo 25%, Technical depth 20%) appears NOWHERE on the two public event pages.
Its only repo source is `docs/jury/COMPLIANCE_CHECKLIST.md:18` (item 5, GUIDE
CONFIRMED), which cites "Participant-provided Cerebral Valley Guide, Judging
Rubric, §8". The guide file itself is NOT in the repo (docs-tree filename
search for guide/rules/participant on 2026-11-02 returned only unrelated
benchmark/freeze files), so the rubric is organizer-adjacent but not
independently verifiable from repo evidence.

- Status: UNCONFIRMED until the owner reads it in the accepted Official
  Rules / portal.
- Verification step: owner opens the submission portal, finds the judging
  rubric section, and confirms (a) the four criteria, (b) the exact weights,
  (c) whether Indie and Startup tracks share one rubric.

## 2. Bonus-category names — ALL UNCONFIRMED on public pages

The five provisional names below come ONLY from
`docs/jury/COMPLIANCE_CHECKLIST.md:25` (item 13, GUIDE CONFIRMED:
"Participant-provided Cerebral Valley Guide §9: Most Viral, Open Weights,
Community Vote, Agentic, Creative Build") and the provisional headers in
`docs/jury/BONUS_STRATEGY.md:10,29,44,53,64`, which explicitly labels them
"T-P labels (unconfirmed on official pages)" (`docs/jury/BONUS_STRATEGY.md:3-8`).
No bonus names, prize amounts, eligibility conditions, extra-submission or
tag requirements, or multi-award rules are documented on either public event
page (verified 2026-11-02).

Global UNKNOWNs applying to every category (verify in portal before acting):

- Exact bonus names, prize amounts, and number of winners.
- Eligibility conditions per bonus (model-use thresholds, named-model
  requirements, track restrictions).
- Whether a separate opt-in, tag, checkbox, or additional submission field
  is required per bonus.
- Whether one project can win multiple bonuses (stacking) or is capped.
- For any engagement-based bonus: the measured platform(s), metric(s), and
  measurement window.

## 3. Per-category matrix

Verdict scale used here: STRONG (real cited evidence, gaps named) / PARTIAL
/ BLOCKED (owner-gated) / NOT PURSUED (honest skip). Verdicts are the
analyst's readiness judgment, not organizer eligibility findings.

### 3.1 Best Agentic Use-Case (provisional name) — STRONG, pending owner-gated runs

Why prioritized: the repo's deepest verified thread is Meta models composing
new device controls and plans that deterministic gates then validate —
exactly the agentic shape (model proposes, gates dispose).

Evidence PRESENT (all opened and cited):

- G3 sealed held-out skill synthesis: Muse Spark 1.3 composed a TV skill the
  system never had — compile → grant → act → verify → restore → revoke,
  oracle `300000 → 60000 → 300000`, $0.0203 total, 2 KILLs retained
  (`docs/evidence/v4/g3-sealed/attempt3_SUCCESS/REVEAL.md:12-31`).
- S5: Glimmer 30B (local, temp 0, JSON-schema constrained) proposal → strict
  validator → install on physical TV → hold-press → Tuya dispatch → receipt
  → re-read → revoke → deny
  (`docs/evidence/s5-tv-panel-31oct.md:7-12`; frozen T1 oracle
  `docs/evidence/s5-tv-panel-31oct.md:33-36`).
- S4: Llama 3.2 3B planned a 2-step quiet-mode workflow (TV vol + vacuum
  dock) through validator → consent → DAG executor
  (`docs/evidence/s4-quiet-mode-31oct.md:8-12,32-40`).
- S5b safe-seek chain + revoke/deny; DAG orchestration + live USB
  capture/send/montage; honest baselines (rules 1.4% on the 1,000-turn kit;
  ablation rules/Llama 0.833 vs Glimmer 0.722, "no model beat the rules")
  (`docs/jury/CLAIM_EVIDENCE_MATRIX.md:45-46`;
  `docs/MODEL_USAGE_AND_EVALUATION.md:18-20`).

Evidence MISSING:

- Manual (human) press + observed vacuum motion: the S5/S5b presses were
  ADB-injected and motion was never observed
  (`docs/jury/VERIFIED_CAPABILITIES.md:21-23`; `README.md:16`).
  Owner-gated runbook closes exactly these gaps
  (`docs/jury/DEMO_PHYSICAL_RUNBOOK.md:7-10`).
- Runs beyond n=1 for the headline chains.

Owner-action dependencies: run the S5/S6 physical takes with the owner
present; keep receipts (`docs/jury/BONUS_STRATEGY.md:25-27`).
Eligibility: UNKNOWN — verify the agentic-bonus definition in the portal
(does a model-proposes/gates-dispose loop qualify, or is an autonomous
multi-step agent required?).
Extra submissions/tags: UNKNOWN — verify in portal.

### 3.2 Best Build on Meta Open Weight Models (provisional name) — STRONG

Why prioritized: user-facing inference really is local open-weights models
with recorded provenance — no cloud fallback on those paths.

Evidence PRESENT (all opened and cited):

- Local Muse Glimmer 30B-Q4, digest-pinned to the official registry
  manifest, no cloud fallback
  (`src/ai/glimmer.py:1-6`; `config/runtime_models.json:20-35`).
- Llama 3.2 3B local tier likewise pinned
  (`config/runtime_models.json:13-19`).
- User-facing features whose inference IS the open model: S5 Glimmer TV
  panel synthesis (`docs/evidence/s5-tv-panel-31oct.md:7-12`); S4 Llama
  quiet-mode plan (`docs/evidence/s4-quiet-mode-31oct.md:8-12`); agent
  planning ablation — Glimmer 86.7% correct, Llama 53.3%
  (`docs/benchmark/STATUS.md:7-11`); coverage advisor — Glimmer 56/60 usable
  explanations (`docs/MODEL_USAGE_AND_EVALUATION.md:7`).
- Runtime Meta-models-only enforcement (`README.md:46`,
  `docs/jury/CLAIM_EVIDENCE_MATRIX.md:41`).

Caveats to disclose, not hide:

- The Glimmer 50-turn arm was transport-BLOCKED (host OOM, not scored), and
  no hosted-Spark arm ran
  (`docs/benchmark/STATUS.md:50-58`; `docs/MODEL_USAGE_AND_EVALUATION.md:18-24`).
- "Glimmer 30B never completed one NL inference (OOM, 2/2 studies)" remains
  an open gap on one eval family
  (`docs/jury/FRONTIER90_REPORT_2026-11-01.md:111`). The S5/S4/ablation
  Glimmer runs above are separate, successful, receipted runs — cite each
  run on its own evidence, never blend them.

Owner-action dependencies: confirm in the portal whether self-hosted
Glimmer-30B-quant on owner hardware satisfies bonus proof without partner
attestation, and whether Llama-only usage counts
(`docs/jury/BONUS_STRATEGY.md:39-42`).
Eligibility: UNKNOWN — verify named-model / hosting conditions in portal.
Extra submissions/tags: UNKNOWN — verify in portal.

### 3.3 Best Creative Build (provisional name) — NOT PURSUED (honest skip)

- No Muse Image or Muse Wonder runtime integration exists. The Wonder
  contribution is build-time theme CSS with a retained receipt — disclosed
  as such, never presented as a working integration
  (`docs/jury/BONUS_STRATEGY.md:44-51`).
- Recommendation: do not add decorative model calls for eligibility. The
  creative story (Meta-composed control interfaces for arbitrary devices)
  stands on the Agentic case instead.
- Eligibility: UNKNOWN and moot unless the owner directs a real integration.

### 3.4 Most Viral Project (provisional name) — BLOCKED (owner-gated)

Evidence PRESENT (shareable assets, all real-capture and labeled):

- One-story final storyboard arc (`docs/jury/DEMO_STORYBOARD_FINAL.md:10-18`);
  reproducible jury cut v2: 159.33 s, 720p30, silent, real captures + IRL
  rushes with honesty deltas documented
  (`docs/jury/VIDEO_BUILD_V2.md:1-10,69-78`).
- Redacted stills + labeled REAL/EMULATOR media manifest
  (`docs/jury/MEDIA_MANIFEST_V2.json:1`); S5/S5b receipts; showcase page
  (`README.md:12`).

Evidence MISSING:

- Any published post and any engagement: none exists to measure
  (`docs/jury/BONUS_STRATEGY.md:53-62`). No engagement figures may be
  cited anywhere.
- Engagement measurement window, measured platforms/metrics: UNKNOWN —
  verify in portal. Never assume X-only, likes-only, or any window.
- Anti-gaming rules: UNKNOWN — verify in portal. Default posture: no
  fabricated engagement, no automated votes, no misleading footage, no
  incentive-for-vote wording.

Owner-action dependencies: authorize + record the final video, publish an
authentic post from the participant's own accounts, follow the official
measured window (`docs/jury/BONUS_STRATEGY.md:60-62`). Posting is
owner-owned; the analyst prepared drafts only — see
`12_COMMUNITY_AND_LAUNCH_DRAFTS.md` (DRAFT, owner review required).
Extra submissions/tags: UNKNOWN — verify in portal.

### 3.5 Community Vote (provisional name) — PARTIAL

Evidence PRESENT (a stranger can evaluate without the author's hardware):

- Focused README with judge entry links (`README.md:10-12`); jury fast-track
  (`docs/jury/JURY_START_HERE.md:35-48`: clone → 2055 tests → offline
  `judge demo` → server); reproducible safe subset (fixtures, browser
  smokes); offline-capable showcase page (`README.md:12`).

Evidence MISSING:

- Gallery entry submission (owner-owned); the final video strengthens the
  entry (`docs/jury/BONUS_STRATEGY.md:64-70`).
- Voting rules (verified-account requirements, vote limits, anti-fraud
  provisions), gallery format/deadline: UNKNOWN — verify in portal.

Owner-action dependencies: submit the gallery entry from the owner's
account; confirm voting rules and deadline in the portal before any
community outreach.

## 4. Bottom line and prioritization

1. Chase Agentic + Open Weight on the proven runs in §§3.1–3.2; both rest
   on opened, receipted evidence with named gaps.
2. Community follows the same materials (§3.5) once the owner submits the
   gallery entry.
3. Viral is blocked on the owner-gated video + authentic posting (§3.4).
4. Creative is honestly skipped (§3.3).
5. Nothing here is organizer-confirmed: every UNKNOWN above needs one portal
   read by the owner before the Nov 4, 9:00 PM ET deadline (deadline from
   both event pages, accessed 2026-11-02).

## 5. Owner verification checklist (portal / accepted Official Rules)

- [ ] Confirm exact bonus names, prize amounts, winner counts.
- [ ] Confirm per-bonus eligibility (model-use thresholds, named-model or
      hosting conditions, track restrictions).
- [ ] Confirm any per-bonus opt-in: tag, checkbox, or extra field.
- [ ] Confirm multi-award rules (can one project win several bonuses?).
- [ ] Confirm engagement rules if any: platforms, metrics, measurement
      window, anti-gaming provisions.
- [ ] Confirm community-vote rules: voter eligibility, vote limits,
      gallery format and deadline.
- [ ] Confirm scoring rubric weights (Impact / Meta tooling / Demo /
      Technical depth) and track applicability.
- [ ] Confirm video requirement + max duration
      (`docs/jury/SUBMISSION_FIELDS_DRAFT.md:59`).
