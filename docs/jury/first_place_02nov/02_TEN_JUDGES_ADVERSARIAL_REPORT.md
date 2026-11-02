# 02 — Ten-Judge Adversarial Report (FINAL, 2026-11-02)

**STATUS: structured adversarial perspectives, NOT ten humans.** This file
consolidates three sibling drafts into ten simulated adversarial judging
lenses. No section is an organizer score, a human vote, a predicted award,
or a win probability. All scores are strict provisional lens scores owned
by this document series.

**Worktree (READ-ONLY; task-stated, git-UNVERIFIED):**
`E:/OpenBridge-Overnight/worktrees/jury-first-place`, branch
`jury/first-place-02nov` @ `origin/main 2351308`. No git command was run
(see UNKNOWN-1). All repo paths below are relative to that worktree root.

**Method:** read-only consolidation of the three source drafts (no
re-inspection beyond small citation checks; no builds, tests, installs,
git, network writes, or device actions):
`docs/jury/first_place_02nov/JUDGES_1_3_DRAFT.md`,
`docs/jury/first_place_02nov/JUDGES_4_6_DRAFT.md`,
`docs/jury/first_place_02nov/JUDGES_7_10_DRAFT.md`.
Where drafts overlap, the strictest reading wins and the conflict is noted;
no finding upgrades any SIMULATED / UNVERIFIED / BLOCKED label.

**Scoring basis (do not assume weights).** The Impact-30 / Meta-tooling-25 /
Demo-25 / Technical-depth-20 split is GUIDE-reported only:
`docs/jury/COMPLIANCE_CHECKLIST.md:17` ("GUIDE CONFIRMED", participant-provided
Cerebral Valley Guide §8). Both public pages fetched 2026-11-02 —
<https://dev.meta.ai/events/global-hackathon> and
<https://cerebralvalley.ai/e/meta-ai-developer-hackathon> — state only that
the Indie track is "judged on creativity, technical ambition, and whether it
works," with no percentage rubric. Every weight below is **guide-reported,
publicly UNVERIFIED**; owner confirms in the accepted Official Rules /
portal (UNKNOWN-2).

**Citation convention.** Every material claim cites `path:line` or
`URL + access date`. Nothing is fabricated: metrics, quotes, awards, votes,
and model outputs come only from the cited line or are marked UNKNOWN.

## Scoreboard (strict provisional; not official)

| # | Lens | Score (own scale) | Verdict in one line |
|---|---|---|---|
| J1 | Technical Execution | 76/100 | Strong finalist; F90 hw-pending, S5 motion missing |
| J2 | Meta AI Specialist | 72/100 | Meta load-bearing but Glimmer n=1, Llama never-refuses |
| J3 | Frontier Innovation | 74/100 | Singular frontier object; footage, not receipts, wins |
| J4 | Impact (guide 30%) | 16/30 | Dispatch-verified, never motion-observed |
| J5 | Product Adoption | 5.0/10 | HEAD license + no story-complete video cap adoption |
| J6 | Computer Security | 5.5/10 | Excellent MAC/revoke machinery above a 6-digit root |
| J7 | Demo / Storytelling | 5.5/10 | Breakthrough not clear in 15 s; silent, motionless cut |
| J8 | Skeptical Systems | 6.0/10 | Novelty survives narrowed; single-session inference |
| J9 | Accessibility / HCD | 5.0/10 | Consent exemplary; zero accessibility evidence |
| J10 | Grand Final | 6.5/10 | SHORTLIST, not first place as-is; one clip away |

---

## JUDGE 1 — Technical Execution (adversarial perspective)

**Strict provisional score: 76/100** — Technical depth 17/20 · Demo 17/25 ·
Impact 22/30 · Meta tooling 20/25 (weights guide-reported, UNVERIFIED).

### 3 strengths

1. **Evidence discipline is exceptional.** 35-row registry with fixed status
   vocabulary and per-row proofs (`docs/jury/CLAIM_EVIDENCE_MATRIX.md:5-14`,
   `docs/jury/VERIFIED_CAPABILITIES.md:3-9`); adverse results published with
   wins (ModelStudy48 loss, Glimmer OOM, T3 substitution FAIL in
   `docs/benchmark/modelstudy48/RESULTS.md:42-51` and
   `docs/evidence/s5-tv-panel-31oct.md:121-128`).
2. **Deterministic safety architecture is real.** Discriminated
   Proposal|Clarification|Refusal envelope (`src/forge/meta_result.py:1-29`),
   deterministic S8 intent/effect gate, no model calls
   (`src/runtime/intent_effect.py:1-36`); consent→receipt→revocation chains
   receipted on hardware (S5 tx-ab731d7b885b5e1a per
   `docs/evidence/s5-tv-panel-31oct.md:80-109`; S6 tx-5b326915aef0f777 per
   `docs/jury/JURY_START_HERE.md:67`); prior consent-bypass findings fixed
   with tests (`docs/jury/JUDGE_SIMULATION_2026-11-01.md:18-28`).
3. **Cross-platform + clean-install reproducibility proven.** Verify green on
   Windows/Ubuntu/macOS + browser legs, cleanroom 8/8
   (`docs/jury/FRONTIER90_REPORT_2026-11-01.md:9-18`); Android 5/5 on release
   (`docs/jury/SUBMISSION_FIELDS_DRAFT.md:53-55`); offline `judge demo` →
   DEMO_COMPLETE path (`docs/jury/JURY_START_HERE.md:37-47`).

### Up to 5 weaknesses (severity + judging impact)

1. **W1 [HIGH — caps Technical depth]: F90's 8 capabilities software-tested
   only, zero hardware validation** (`README.md:66-81`,
   `docs/jury/JUDGE_SIMULATION_2026-11-01.md:26`). Impact: transplant /
   composer / routing claims count as tested software, not frontier capability.
2. **W2 [HIGH — caps Demo + Impact]: flagship physical chain n=1,
   ADB-injected press, motion never observed.** "adb swipe … NOT a manual
   tap", "already docked, so no motion was observable"
   (`docs/evidence/s5-tv-panel-31oct.md:92-106`); restated in
   `docs/jury/VERIFIED_CAPABILITIES.md:21-23` and
   `docs/jury/DEMO_STORYBOARD_FINAL.md:14`. Impact: "control a physical
   system" rests on receipts + oracles, not observed actuation.
3. **W3 [MEDIUM — reliability doubt]: infra flake + open companion fix.**
   3 guest deaths + 26-min evidence-stage hang (bounded-adb fix) and
   `full_control`-survives-re-pair OPEN
   (`docs/jury/JUDGE_SIMULATION_2026-11-01.md:18-24`; root cause
   `docs/jury/ADVERSARIAL_AUDIT_V2.md:82-91`). Impact: red CI or the re-pair
   flag on demo day discounts reliability.
4. **W4 [MEDIUM — trust tax]: suite-total drift 2055 vs 2082/2083 vs 2096**
   (`docs/jury/FRONTIER90_REPORT_2026-11-01.md:18`; `README.md:110,131`;
   `docs/jury/JUDGE_SIMULATION_2026-11-01.md:19-25`;
   `docs/jury/SUBMISSION_FIELDS_DRAFT.md:55`). Likely different SHAs, but
   unsynced totals force re-verification. Impact: corrodes "every number
   reconciled" claims.
5. **W5 [LOW–MEDIUM — disclosed]: plaintext v4 bridge + brute-forceable
   pairing codes** (`README.md:119-121`). Impact: none on trusted LAN + USB
   enrollment, but a security-minded judge will probe it (see J6).

### Top rejection reason

"The deepest new work (F90) never touched hardware, and the deepest hardware
story (S5) never showed motion — the two most ambitious technical claims are
each one verification step short of proven."
(`README.md:66-81`; `docs/evidence/s5-tv-panel-31oct.md:105-106`.)

### Fixes

1. Sync suite totals to the submitted SHA with one cited recompute (closes W4).
2. Land `full_control` re-pair clear + code-card expiry clear
   (`docs/jury/ADVERSARIAL_AUDIT_V2.md:82-96`) with emulator-validated tests,
   or move both to KNOWN_LIMITATIONS.
3. Run one F90 module end-to-end on real hardware (cheapest: composer 2-step
   TV+vacuum or dashboard-port round-trip); register as new matrix row.
4. Repeat S5 T1 with manual press + undocked vacuum
   (`docs/jury/DEMO_STORYBOARD_FINAL.md:44-52`, owner-gated); else publish
   oracle-only verdict and stop claiming the motion beat.

### Proof that would change the score

+4: one F90 hardware receipt + suite-total sync. +6: manual-press S5 rerun
with timestamped motion footage + adb screenshot pair. +3: clean
`full_control` re-pair test + green Android re-run linked from the matrix.
Ceiling with all three: ~89.

---

## JUDGE 2 — Meta AI Specialist (adversarial perspective)

**Strict provisional score: 72/100** — Meta tooling 17/25 · Technical depth
15/20 · Demo 17/25 · Impact 23/30. Answers the eliminator question first.

### Would OpenBridge work almost as well without Meta models? NO — split verdict

**Deterministic-only baseline (survives with zero Meta inference):** device
probing ("the probing itself … is deterministic",
`docs/jury/VERIFIED_CAPABILITIES.md:82-90`), strong-ID merge + grants,
orchestration DAG, S8 gate ("no model calls",
`src/runtime/intent_effect.py:10-12`), envelope validation
(`src/forge/meta_result.py:1-29`), consent/receipts/revocation, redaction +
cloud-escalation guards, dashboards CRUD. Accepted boundary: "Not
Meta-implemented: state-explanation rephrase (rules-only), orchestration
(deterministic DAG), runtime dashboards (store CRUD)"
(`docs/jury/VERIFIED_CAPABILITIES.md:71-73`). Without Meta, OpenBridge keeps
functional plumbing: discover, route, consent, dispatch allowlisted skills,
receipt (BLE relay + S6 dispatch are essentially non-Meta wins,
`docs/jury/JURY_START_HERE.md:64-67`).

**What ONLY Meta inference provides:** (a) Glimmer 30B panel synthesis —
4-button T1 PASS + exact T2 bindings on the real TV, OCR-verified,
dispatched + revoked (`docs/evidence/s5-tv-panel-31oct.md:45-78,80-109`);
(b) Llama 3B NL→plan routing — S4 quiet-mode 2-step plan accepted +
consented, TV vol 22→21 read-back + dock dispatched
(`docs/jury/CLAIM_EVIDENCE_MATRIX.md:57`); (c) usable device explanations —
Glimmer 56/60 vs Llama 0/60 on 60-case synthetic advisor eval
(`README.md:40`, `docs/MODEL_USAGE_AND_EVALUATION.md:7`); (d) tiered
Meta-only routing Llama→Glimmer→Spark with auditable reasons
(`src/ai/router.py:31-61`) behind fail-closed registry
(`src/ai/registry.py:1-31`); (e) sole Spark runtime call = 27-Oct synthetic
advisory receipt, never live escalation
(`docs/jury/CLAIM_EVIDENCE_MATRIX.md:32-33`). The "static plumbing"
counterfactual (`README.md:36-44`,
`docs/jury/VERIFIED_CAPABILITIES.md:61-73`) is directionally correct: no
understanding, composing, or usable explaining without Meta.

**Adverse benchmarks (why not higher):** ModelStudy48 (36 frozen held-out,
`docs/benchmark/modelstudy48/REGISTRATION.md:1-16`): rules 36.1% BEAT Llama
22.2%; Llama the only arm resolving novel intents (16/28 valid, 6 perfect)
but never refuses (0/24) / never clarifies (0/20), 6 wrong-but-executable
`app_launch` substitutions on must-refuse cases
(`docs/benchmark/modelstudy48/RESULTS.md:26-63`). S8 post-fix: eval2 unsafe
2→0, eval3 unsafe 4→0, zero fully-correct blocked — "all safety comes from
deterministic validators" (`docs/benchmark/intenteffect/RESULTS.md:14-31`,
`docs/benchmark/intenteffect/RESULTS3.md:17-46`). V4-04 ablation: no model
beat rules (0.833/0.833/0.722, `docs/jury/CLAIM_EVIDENCE_MATRIX.md:34`);
1,000-turn rules baseline 1.4%, model tiers pending (:45); Glimmer OOM 7/7,
"environmental, not quality"
(`docs/jury/JUDGE_SIMULATION_2026-11-01.md:51`,
`docs/benchmark/intenteffect/RESULTS.md:37-42`). Calibration sets small
(36+24+24), single-host
(`docs/benchmark/modelstudy48/RESULTS.md:91-107`).

**Bottom line:** Meta inference is genuine and load-bearing, but the 3B
refusal/clarification failure and missing Glimmer runtime numbers keep it
below full "creative AND substantive" marks.

### 3 strengths

1. **Glimmer-synthesized hardware control is real.** Pinned digest + endpoint
   (`src/ai/glimmer.py:4-16`), schema-constrained temp-0 inference,
   strict-validator acceptance, TV install + OCR render + dispatch +
   revoke→deny (`docs/evidence/s5-tv-panel-31oct.md:7-12,80-109`).
2. **Meta-only runtime enforced, not promised.** Fail-closed registry
   (`src/ai/registry.py:15-31`), digest-pinned brokers
   (`src/ai/local_meta.py:13-15`, `src/ai/glimmer.py:4-7`), auditable tier
   routing, no silent local↔paid switching (`src/ai/router.py:31-43`).
3. **Evaluation honesty exceeds field norm.** Losing benchmarks published,
   substitution pathologies preserved (S5-T3, H-R07/08/09), full inference
   ledgers with sha prefixes (`docs/evidence/s5-tv-panel-31oct.md:45-62`),
   frozen registrations with anti-advantage tests
   (`docs/benchmark/modelstudy48/REGISTRATION.md:35-49`).

### Up to 5 weaknesses (severity + judging impact)

1. **W1 [HIGH — caps Meta-tooling]: 3B model never refuses, never
   clarifies.** 0/24 refusal, 0/20 clarification across ModelStudy48
   (`docs/benchmark/modelstudy48/RESULTS.md:44-51`) and both S8 sets
   (`docs/benchmark/intenteffect/RESULTS.md:27-31`,
   `docs/benchmark/intenteffect/RESULTS3.md:48-52`). Impact: every visible
   safety property is deterministic; the model is creative but untrustworthy
   alone.
2. **W2 [HIGH — caps Meta-tooling]: Glimmer = one verified session + 7
   OOMs.** Only 31-Oct-AM T1/T2 stands; overnight reruns OOM
   (`docs/jury/ADVERSARIAL_AUDIT_V2.md:16-23`); ModelStudy48 Glimmer arm
   BLOCKED (`docs/benchmark/modelstudy48/RESULTS.md:82-89`). Impact: flagship
   claim is n=1 on one host, unreplicated.
3. **W3 [MEDIUM]: Spark runtime role = one synthetic receipt** ("not a V4-05
   run", `docs/jury/CLAIM_EVIDENCE_MATRIX.md:32`); paid cloud e2e BLOCKED,
   $0 spent (:59). Impact: "Muse Spark series" usage — the theme's named API
   family — is the thinnest slice.
4. **W4 [MEDIUM]: small, same-team calibration sets** (36+24+24, one host;
   extension set "authored by the same team that wrote the gate",
   `docs/benchmark/intenteffect/RESULTS3.md:69-80`). Impact: 2→0/4→0 deltas
   exact on their bytes but indicative as rates.
5. **W5 [LOW]: advisor "56/60 usable" synthetic-only** (VERIFIED SIMULATED,
   `docs/jury/VERIFIED_CAPABILITIES.md:67-73`; goal-priority Glimmer 53.3%
   vs rules 100% by construction,
   `docs/MODEL_USAGE_AND_EVALUATION.md:7`). Impact: suggestive, not
   user-validated.

### Top rejection reason

"The best model (Glimmer) ran once and never again on this host; the
everyday model (Llama 3B) cannot refuse or clarify — Meta inference is
proven creative exactly once and proven unreliable everywhere measured."
(`docs/jury/ADVERSARIAL_AUDIT_V2.md:16-23`;
`docs/benchmark/modelstudy48/RESULTS.md:44-63`.)

### Fixes

1. Hosted-GPU Glimmer replication (Kaggle/Colab per
   `docs/jury/ADVERSARIAL_AUDIT_V2.md:20`): rerun T1/T2 + one ModelStudy48
   arm with receipts — converts n=1 to replicated.
2. Prompt/candidate fix forcing refusal/clarification arms into the Llama
   prompt with 2 few-shot refusals; re-run frozen sets (even 6/24 recall
   breaks the "never refuses" headline).
3. Run §11 model tiers (pending, `docs/jury/CLAIM_EVIDENCE_MATRIX.md:45`)
   or formally scope them out.
4. One consented live Spark escalation receipt (tiny budget) — or declare
   Spark advisory-only.

### Proof that would change the score

+5: replicated off-host Glimmer run with receipts. +4: Llama refusal recall
>0 on frozen sets with unsafe_exec staying 0. +2: live Spark receipt.
Ceiling: ~83.

---

## JUDGE 3 — Frontier Innovation (adversarial perspective)

**Strict provisional score: 74/100** — Impact 21/30 · Meta tooling 19/25 ·
Demo 17/25 · Technical depth 17/20. Primary theme Push the Frontier,
secondary Build for Your World
(`docs/jury/SUBMISSION_FIELDS_DRAFT.md:11-13`; both themes confirmed on
public pages accessed 2026-11-02).

### 3 strengths

1. **The frontier object exists: a TV panel for a vacuum that never existed
   as an integration.** "Meta AI composes new cross-device controls that
   never existed as integrations" (`docs/jury/JURY_START_HERE.md:12-17`),
   via propose→validate→install→dispatch→revoke
   (`docs/evidence/s5-tv-panel-31oct.md:5-12`) — precisely "give a machine a
   new capability."
2. **Permission-aware frontier: revocation + refusal-as-outcome.**
   Revoke→deny on hardware (S5/S5b/S6), refusals first-class in timeline
   TDD 3/3 (`docs/jury/VERIFIED_CAPABILITIES.md:51-59`,
   `docs/jury/CLAIM_EVIDENCE_MATRIX.md:64`), S8 converting silent
   substitutions into refusals
   (`docs/benchmark/intenteffect/RESULTS.md:23-25`). Innovation in the safety
   channel, not just capability.
3. **Build-for-Your-World breadth is hardware-true.** Phone/TV/Watch7
   companions paired + dispatching, Freebox inventory, Tuya reads, 2nd-PC
   jobs, handover across relay loss — 26 REAL_HARDWARE rows of 35
   (`docs/jury/VERIFIED_CAPABILITIES.md:25-49`,
   `docs/jury/JURY_START_HERE.md:21-28`).

### Up to 5 weaknesses (severity + judging impact)

1. **W1 [HIGH — caps Frontier]: one device pair, n=1.** TV→vacuum is the
   only composed-control pair; no second pair exists as a composed run; F90
   generalization software-only (`README.md:66-81`). Impact: "new machine
   capability" reads singular, not a frontier opened.
2. **W2 [HIGH — caps Demo/Frontier]: no observed actuation anywhere.**
   Vacuum never observed (S5/S5b docked,
   `docs/evidence/s5-tv-panel-31oct.md:105-106`); beep "not machine-proven"
   (`docs/jury/CLAIM_EVIDENCE_MATRIX.md:61`); v2 close card admits "vacuum
   motion not visible on camera"
   (`docs/jury/VIDEO_BUILD_V2.md:39-42,69-73`). Impact: receipt-proven but
   camera-unproven — fatal in a video-first jury.
3. **W3 [MEDIUM — caps Demo]: 159 s fallback + stills, not the 180 s live
   arc.** Storyboard demands manual press + motion
   (`docs/jury/DEMO_STORYBOARD_FINAL.md:14`); v2 delivers verified-dispatch
   + stills ("no camera footage", `docs/jury/VIDEO_BUILD_V2.md:71-78`);
   "Video BLOCKED: no recording without the owner's new explicit
   authorization" (`docs/jury/DEMO_STORYBOARD_FINAL.md:5-6`). Impact:
   first-place demos show the thing happening; this shows receipts.
4. **W4 [MEDIUM — caps Impact]: scale/retention absent by design.** No
   multi-home, no longitudinal, "one TV model"
   (`docs/jury/VERIFIED_CAPABILITIES.md:32`); retention/telemetry out of
   scope by privacy design (`docs/jury/ADVERSARIAL_AUDIT_18.md:104-110`).
   Impact: depth on one bench, not reach.
5. **W5 [LOW]: viral/community surface blocked or partial.** Final video
   blocked, no X post, no engagement; gallery entry owner-owned and missing
   (`docs/jury/BONUS_STRATEGY.md:53-70`). Impact: bonus/community slices
   only — but concedes the narrative arena.

### Top rejection reason

"A jury can award first place to receipts or to footage — this entry forces
them to choose receipts, because the one moment that would end the debate
(a person tapping the AI-made TV panel and the vacuum visibly obeying) was
never captured." (`docs/jury/DEMO_STORYBOARD_FINAL.md:14`;
`docs/jury/VIDEO_BUILD_V2.md:69-73`.)

### Fixes

1. Owner capture day (`docs/jury/DEMO_STORYBOARD_FINAL.md:44-52`): manual S5
   press + undocked vacuum + room mic + S6 watch footage, in that order.
2. Second composed pair on existing hardware (cheapest: Llama-planned
   watch→vacuum-dock or phone-panel→TV-volume); register as new row.
3. Re-cut to 175–180 s only when beats 3–4 have footage; until then keep
   labeled 159 s, never pad with mock-ups (:54-65).
4. One F90 hardware run (see J1 fix 3) to make "transplantation" a verb.

### Proof that would change the score

+7: manual-press + visible-motion S5 take. +4: second composed pair. +2:
full-arc 180 s cut with provenance overlays. Ceiling: ~87.

---

## JUDGE 4 — Impact (adversarial perspective; guide weight 30%, UNVERIFIED)

**Strict provisional score: 16/30** (5.3/10 substance; weight unconfirmed
publicly). Lens: does Meta AI meeting the real world produce a new,
consequential capability for the Indie track?

### 3 strengths

1. **Real Meta-composed cross-device control, receipted end to end.**
   Glimmer 4-button panel, 4/4 bound, OCR-verified, dispatched as
   tx-ab731d7b885b5e1a, revoke→deny on real TV 11 + vacuum
   (`docs/evidence/s5-tv-panel-31oct.md:66-78,88-109`;
   `docs/jury/JURY_START_HERE.md:63`); Llama quiet-mode pair with TV vol
   22→21 read-back (:65) — the Frontier theme's "new machine capability"
   (`docs/jury/COMPLIANCE_CHECKLIST.md:15`).
2. **Impact honesty raises credibility.** Losing benchmarks published
   (`README.md:42-43`), T3 FAIL preserved
   (`docs/evidence/s5-tv-panel-31oct.md:121-128`), n=1 and adb-injected
   presses labeled inline (`docs/jury/JURY_START_HERE.md:30-33`).
3. **Breadth of real-hardware proof for a solo Indie build.** 35 rows (26
   real hardware + 7 full-guest + 2 emulator,
   `docs/jury/VERIFIED_CAPABILITIES.md:4-5`); BLE relay handover (:66); S6
   watch→TV with independent repeat R1
   (`docs/evidence/s6-watch-tv-volume-01nov.md:40-51`); refusal channel (:68).

### Up to 5 weaknesses (severity + judging impact)

1. **[HIGH — caps Frontier impact] Dispatch-verified, never
   motion-observed.** Docked-100% "no motion was observable"
   (`docs/evidence/s5-tv-panel-31oct.md:105-106`); S5b beep
   EXECUTED_UNVERIFIED, "not machine-proven"
   (`docs/jury/CLAIM_EVIDENCE_MATRIX.md:61`); beat 3 PENDING
   (`docs/jury/DEMO_STORYBOARD_FINAL.md:14`); "vacuum motion not visible on
   camera" (`docs/jury/VIDEO_BUILD_V2.md:39-41,71-73`). Impact: −6 to −8 of
   30 until one motion-observed run.
2. **[HIGH — weakens "whether it works"] Flagship presses not human
   presses.** S5 "adb swipe 1500 ms … NOT a manual tap" (:92-96); S5b same;
   only S6 used a real owner press (watch, volume step, "no watch shots",
   denial-by-absence; `docs/jury/JURY_START_HERE.md:31-32`,
   `docs/evidence/s6-watch-tv-volume-01nov.md:26-38`). NOTE: J7's draft
   records newer 01-Nov manual START/DOCK TV presses
   (`docs/jury/SUBMISSION_FIELDS_DRAFT.md:41-43`) — J4's draft predates that
   read; strictest-wins keeps the asterisk until the S5-panel manual press
   (not IRL START/DOCK) is receipted. Impact: −4.
3. **[MEDIUM — narrows consequence] n=1, one TV model, foreground-only.**
   "n=1" (`docs/jury/VERIFIED_CAPABILITIES.md:21-23`); "one TV model,
   foreground scans by design, Doze soak untested" (:32); BLE via phone+TV
   relays only, "this PC has no Bluetooth" (`docs/KNOWN_LIMITATIONS.md:4`).
   No second home/vacuum or multi-day stability. Impact: −3; lab proof.
4. **[MEDIUM — theme dilution] F90's 8 capabilities software-tested only**
   (`README.md:66-81`; `docs/jury/JUDGE_SIMULATION_2026-11-01.md:26`).
   Impact: −2; strict judge discounts to zero until one hardware run each.
5. **[LOW — second-order unproven] No adoption/retention/replication** ("no
   retention/telemetry by design", `docs/jury/ADVERSARIAL_AUDIT_18.md:104-110`;
   ZIP not a published release asset, `docs/jury/ADVERSARIAL_AUDIT_V2.md:25-33`).
   Impact: −1; acceptable for 10 days, but "Build for Your World" wants one
   world beyond the author's.

### Top rejection reason

"The evidence file says the vacuum never observably moved and the flagship
presses were adb-injected — 'Meta AI moves real hardware' is, on the current
record, dispatch-verified software impact with an honest but unclosed
physical gap. First place needs one camera-visible, meter-read effect."

### Fixes

1. One owner manual press on the S5 panel + one camera-visible motion (or
   room-mic beep), receipted (`docs/jury/DEMO_PHYSICAL_RUNBOOK.md` via
   `docs/jury/JURY_START_HERE.md:32-33`; S5b mic fallback
   `docs/jury/ADVERSARIAL_AUDIT_V2.md:112-118`).
2. One S6 camera take (watch press → TV effect in frame)
   (`docs/jury/DEMO_STORYBOARD_FINAL.md:15`;
   `docs/jury/VIDEO_BUILD_V2.md:74-75`).
3. One S5 repeat on a second day (n=1 → n=2) with the same oracle.

### Proof that would change the score

Motion-observed S5 + manual press: +6 (→ ~22/30). Plus S6 footage + n=2: +3
(→ ~25/30). Plus one second-site replication: +2 (→ ~27/30). Else 16/30 stands.

---

## JUDGE 5 — Product Adoption (adversarial perspective; spans Demo 25% + Community)

**Strict provisional score: 5.0/10** (maps to ~12–13/25 on the guide's Demo
weight IF confirmed; Community Vote is a separate award, criteria
third-party-only per `docs/jury/COMPLIANCE_CHECKLIST.md:13,60`). Lens: can a
stranger find, run, trust, and stay — without the author's hardware or help?

### 3 strengths

1. **Genuinely reproducible safe subset.** Clone → 2k unit tests → offline
   `judge demo` → loopback server, 4 commands
   (`docs/jury/JURY_START_HERE.md:37-47`; `README.md:107-113`); cleanroom 8/8
   (`docs/jury/FRONTIER90_REPORT_2026-11-01.md:13-14`); Android 5/5
   (`docs/jury/SUBMISSION_FIELDS_DRAFT.md:53-55`); fixtures + browser smokes
   for no-hardware judges (:45-46).
2. **Jury-grade onboarding docs.** 30s/2min/5min/10min ladder (:7-57),
   claim↔evidence matrix (`docs/jury/CLAIM_EVIDENCE_MATRIX.md:1-3`), "Never
   claimed" list (:69-70), physical runbook for owners.
3. **Trust UX differentiator.** Fingerprint-bound previews, per-act consent,
   revocation, timeline-rendered refusals (`README.md:119`;
   `docs/jury/JURY_START_HERE.md:68`; `docs/RELAY_SECURITY.md:20-27`).

### Up to 5 weaknesses (severity + judging impact)

1. **[HIGH — adoption ceiling] HEAD license blocks the flywheel.** HEAD
   PolyForm Strict 1.0.0: "redistribution, modification, and derivative
   works are not licensed" (`README.md:143-145`); only v0.2.0 tag stays MIT
   (`docs/jury/SUBMISSION_FIELDS_DRAFT.md:16-19`). "Public source-available
   acceptable" is participant-provided guidance, "not an independently
   authenticated waiver" (`docs/jury/COMPLIANCE_CHECKLIST.md:41-44`); scope
   OPEN-17 (:18,61-62). Impact: −2.0; community cannot fork/fix/extend HEAD.
2. **[HIGH — first-impression damage] Counts drift across first-read docs.**
   Tests 2055 vs 2096 vs 2082 (`docs/jury/JURY_START_HERE.md:40`;
   `README.md:110`; `docs/jury/JUDGE_SIMULATION_2026-11-01.md:33`); video 78 s
   vs 159.33 s vs 175–180 s aspiration
   (`docs/jury/VIDEO_BUILD_V2.md:56-58,78,82-84`). Each true at its revision,
   but skimmers see inconsistency. Impact: −1.0.
3. **[MEDIUM — demo completeness] No single 180 s video yet.** Recording
   BLOCKED without new owner authorization
   (`docs/jury/DEMO_STORYBOARD_FINAL.md:5-6`); S5 motion + S6 footage PENDING
   (:14-15); v2 silent 159 s with labeled gaps
   (`docs/jury/VIDEO_BUILD_V2.md:3-6,71-78`). Viral BLOCKED
   (`docs/jury/BONUS_STRATEGY.md:53-62`). Impact: −1.0 Demo; voters vote for
   videos, not matrices.
4. **[MEDIUM — hardware cliff] Exciting half needs author's exact hardware +
   owner in room** (`docs/jury/VERIFIED_CAPABILITIES.md:21-23`); pairing
   "requires the Companion app open on screen"
   (`docs/KNOWN_LIMITATIONS.md:23`); local Glimmer ~18 GB, OOM 7/7 on
   author's own 12 GB host (`README.md:115`;
   `docs/jury/JUDGE_SIMULATION_2026-11-01.md:51`). Impact: −0.5.
5. **[LOW — growth absent] Zero growth instrumentation by design**
   (`docs/jury/ADVERSARIAL_AUDIT_18.md:104-110`); no second-user anecdote; no
   gallery entry yet (`docs/jury/BONUS_STRATEGY.md:64-70`). Impact: −0.5.

### Top rejection reason

"The repo a voter would adopt is HEAD, and HEAD's PolyForm Strict license
forbids redistribution, modification, and derivatives — the project asks the
community to vote for software the community cannot build on."

### Fixes

1. Declare submitted revision + license in the portal before the deadline;
   close OPEN-17; if the submitted tag is MIT v0.2.0, say so atop
   JURY_START_HERE so voters land on the forkable revision.
2. Sync headline numbers (tests, rows, video) to one revision with a "counts
   as of <tag>" line (link-audit precedent,
   `docs/jury/JUDGE_SIMULATION_2026-11-01.md:76`).
3. Ship gallery entry + one authentic owner post from participant accounts
   (`docs/jury/BONUS_STRATEGY.md:60-62`).
4. Publish release ZIP as release asset (PH10,
   `docs/jury/ADVERSARIAL_AUDIT_V2.md:27-33`).

### Proof that would change the score

License portal-clean + counts synced: +1.5 (→ 6.5/10). Plus story-complete
~180 s video: +1.5 (→ 8.0/10). Plus one documented second-human
install-and-demo (offline subset fine): +1.0 (→ 9.0/10). Portal video
max/format/deadline UNKNOWN — verify per
`docs/jury/SUBMISSION_FIELDS_DRAFT.md:59-60`.

---

## JUDGE 6 — Computer Security (adversarial perspective; feeds Technical depth)

**Strict provisional score: 5.5/10** (strong mechanism design, real residual
holes, all disclosed; would be 3/10 if any hole were hidden — none is).
Every bullet names the file+line that decides it.

### 3 strengths (verified in code, not prose)

1. **Relay protocol: closed, signed, replay-protected.** Closed op set
   (`src/fabric/relay.py:16-18`), HMAC-SHA256 over canonical JSON (:51-53),
   per-command nonce + 30 s TTL (:37,89-92), verify order
   MAC→protocol→expiry→replay with dict-only nonce cache refusing rather
   than evicting live nonces (:98-129, MAX_NONCES=512 at :95). Replies
   untrusted: strict shape/size validation (:132-147); requests restricted
   to `{request_id, control_id}` from owner grants, unknown/revoked dropped
   (:162-185). No-redirect, no-proxy, no scope escape (:328-349).
2. **Defense in depth: enrollment, storage, consent.** Enroll validates
   before assignment (:242-263); atomic scan admission under RLock with
   mid-flight revoke re-check (:240,279-316); pairing keys vault-only (DPAPI
   on Windows), atomic JSON metadata, no silent plaintext fallback —
   fail-closed without vault (`src/fabric/relay_store.py:1-7,44-47,63-80`;
   `src/fabric/credential_vault.py:1-2,53-54`); mutating APIs require
   explicit `consent: true` with 400/403/409 refusals
   (`src/runtime/api_v2.py:779-780,921-922,967-968`); loopback-only server
   (`src/server.py:1,465`); aead1 negotiated at pairing, plaintext refused
   after (`src/fabric/aead.py:84-96`, esp. :90).
3. **Revocation + blast-radius semantics honest and dispatch-time.**
   `revoke()` pops relay under lock; local key gone even if best-effort
   `revoke_access` never arrives (`src/fabric/relay.py:318-325`); grant
   generation + fingerprint + ±30 s window + lease + rate/burst checked at
   dispatch (`docs/RELAY_SECURITY.md:20-27`); re-pair replaces pairing and
   deletes old vault key (`src/fabric/relay_store.py:71-75`); physical acts
   labeled non-undoable BEFORE approval (`README.md:55`;
   `docs/KNOWN_LIMITATIONS.md:103`); manual vacuum moves auto-`stop` ≤3 s
   (`src/adapters/tuya_local.py:12,137`).

### Up to 5 weaknesses (severity + judging impact)

1. **[HIGH — auth strength] 6-digit pairing code falls to offline brute
   force if transcript captured, yielding the long-lived relay key.**
   "PBKDF2-HMAC-SHA256 200k … still falls to offline brute force … (minutes
   on GPU), yielding the long-lived relay key"; PAKE "needs a Companion
   protocol change + reinstall on every device"
   (`docs/KNOWN_LIMITATIONS.md:23`; derivation `src/fabric/relay.py:45-48`).
   Mitigations real but partial (5 guesses/pairing, rate limits, USB
   recommended, loopback). Impact: −1.5; the protocol's ceiling.
2. **[HIGH — transport confidentiality, scoped] BridgeWindows v4
   authenticated-but-plaintext on LAN.** "Payloads are authenticated, not
   encrypted. Keep the link on a trusted LAN" (:14); "passive observer sees
   screenshots/files/commands" (:28); README agrees (`README.md:121`); v5
   sealed transport "design only" (:28). Code: mutual HMAC
   challenge-response, PSK≥16, no 0.0.0.0
   (`src/adapters/windows_bridge.py:1-9,58-62`) — auth right, confidentiality
   absent. `pc_job` (arbitrary owner-typed commands, cannot be undone, :12)
   rides this link. Impact: −1.0; "trusted LAN" is an assumption, not a control.
3. **[MEDIUM — authorization residue] `full_control` survives re-pairing
   without fresh tap.** "pair → allow full control → re-pair with a new
   code → flag kept" (device pref independent of pairing key; pairing still
   needs on-screen code, no remote benefit; fix recommended post-submission,
   `docs/jury/ADVERSARIAL_AUDIT_V2.md:82-91`). Read-side strictness
   (`reported_full_control` strict bool, `src/fabric/relay.py:156-159`)
   does not cure cross-re-pair staleness. Companion reset A1 still OPEN
   (`docs/jury/JUDGE_SIMULATION_2026-11-01.md:24`). Impact: −1.0.
4. **[MEDIUM — physical-action semantics] Revocation stops new admissions,
   not admitted operations — and the scariest log event is unexplained.**
   "An operation already admitted before shutdown or revocation may finish;
   this is not physical cancellation" (`docs/RELAY_SECURITY.md:26`;
   `docs/KNOWN_LIMITATIONS.md:109`). 28-Oct 2-taps→16-executions root cause
   "still open"; containment = burst limiter + per-entry evidence (:24;
   `docs/RELAY_SECURITY.md:39`). At-most-once + "Not confirmed" no-retry
   (:32,38) is the right posture. Impact: −0.5.
5. **[LOW — privacy, well-bounded] Small residual surface.** Cloud escalation
   "data minimisation, not anonymity" (:96); optional voice sends audio
   off-PC, transcript proposal-only (:100); paired unlocked device can press
   granted controls — no on-device user auth, bounded by grant + revocation
   + rate limits (`docs/RELAY_SECURITY.md:35-37`); stale codes linger past
   120 s TTL (refused, cosmetic,
   `docs/jury/ADVERSARIAL_AUDIT_V2.md:92-96`). Counterweights: no secrets in
   repo/logs/captures (:99); relay id in video is random session id
   (`docs/jury/VIDEO_BUILD_V2.md:61-63`); Meta-only statically + trace
   enforced (`docs/jury/CLAIM_EVIDENCE_MATRIX.md:41`). Impact: −0.5.

**One-line verdicts (code-grounded):** Authorization SOUND minus re-pair
residue (`src/fabric/relay.py:162-185`). Privacy SOUND for a hackathon; no
on-device auth accepted. Transport SPLIT: relay aead1 sealed
(`src/fabric/aead.py:84-96`), BridgeWindows v4 plaintext-on-LAN. Revocation
SOUND for new admissions (`src/fabric/relay.py:318-325`,
`src/fabric/relay_store.py:82-92`); no physical cancellation, as disclosed.
Physical-action claims MATCH CODE (typed skills, per-command consent,
auto-stop, non-undoable labeling, EXECUTED_UNVERIFIED where no oracle);
motion-unobserved is an Impact gap, not a security lie.

### Top rejection reason

"The pairing ceremony — root of trust for every relay key — uses a 6-digit
code the docs admit falls to offline GPU brute force in minutes, yielding a
long-lived key; plus a consent flag surviving re-pairing and a plaintext PC
bridge carrying arbitrary `pc_job` commands. Not first-place hardening yet,
however excellent the MAC/replay/revocation machinery above that root."

### Fixes (by leverage)

1. Ship PAKE (SPAKE2/CPACE) enrollment (`docs/KNOWN_LIMITATIONS.md:23`) —
   or shorten relay-key lifetime + require re-confirmation for
   `full_control`-gated skills.
2. Clear `full_control` on every fresh pairing + one tap to re-allow, with
   stated acceptance test (`docs/jury/ADVERSARIAL_AUDIT_V2.md:87-89`); land
   open A1 companion reset (`docs/jury/JUDGE_SIMULATION_2026-11-01.md:24`).
3. Implement sealed v5 (PSK-confirmed X25519 + HKDF + XChaCha20-Poly1305, no
   silent downgrade, `docs/KNOWN_LIMITATIONS.md:28`) — or restrict `pc_job`
   to USB/adb-forwarded transports until v5.
4. Clear stale pairing-code card on TTL expiry (:92-96); add cross-restart
   pair-start cooldown (closes "5-guess budget resets" acceptance, :23).
5. Bound the 2→16 amplification: keep "unresolved" label
   (`docs/jury/FRONTIER90_REPORT_2026-11-01.md:35-37`) but add a
   fuzzed-adversarial-relay run (current FakeCompanion "cooperative, not
   adversarial", `docs/jury/ADVERSARIAL_AUDIT_18.md:30-41`) as acceptance.

### Proof that would change the score

Fix #2 landed + tested: +1.0 (→ 6.5/10). Plus v5 sealed bridge OR `pc_job`
restriction: +1.0 (→ 7.5/10). Plus PAKE or key-lifetime hardening with
third-party-readable ceremony: +1.5 (→ 9.0/10). Fuzzed-relay run alone:
+0.5. GAP: Companion-side (Java/Kotlin) enforcement mirror (nonce cache,
   aead1, hold-to-send) NOT re-read this pass — verify RelayServer.java/Aead
before citing device-side guarantees as verified.

---

## JUDGE 7 — Demo / Storytelling: "Is the breakthrough clear in 15 s?"

**Lens score (strict, own scale): 5.5/10** (guide-reported Demo 25% —
weight publicly UNVERIFIED). **Verdict: NO — not in 15 s.** Legible in
~60 s to a motivated reader, but the storyboard places the breakthrough at
0:32–1:25 (`docs/jury/DEMO_STORYBOARD_FINAL.md:14`) and the built cut is a
silent 159.33 s jury cut (`docs/jury/VIDEO_BUILD_V2.md:4-6`), not a
15-second cold open.

### 3 strengths

1. **One-story arc with cut discipline.** Final storyboard supersedes the
   feature tour; any beat without listed proof is DROPPED, never mocked
   (`docs/jury/DEMO_STORYBOARD_FINAL.md:3-6,:58-59`); S5b dispatch-only
   fallback pre-scripted (:60-65).
2. **Real press footage exists for the core beat.** 01-Nov IRL plan maps
   transcript-backed moments: START press framing (tx-8abdd1eb window),
   DOCK press + "done, verified" + activity log 18:50:28 (tx-63ee07451c4099ce),
   revoke → NOT PAIRED (`docs/jury/VIDEO_IRL_PLAN.md:27-30`; both owner TV
   presses VERIFIED, `docs/jury/SUBMISSION_FIELDS_DRAFT.md:41-43`).
3. **Sparse narration leaving room for screens.** ~80 words over 180 s, one
   line per beat, numbers matching committed evidence at record time
   (`docs/jury/DEMO_NARRATION.md:6-7,:27-29`).

### Up to 5 weaknesses (severity + judging impact)

1. **[HIGH] Breakthrough delayed past 15 s by design.** Beats 0–12 (problem)
   + 12–32 (fabric) precede the 0:32 breakthrough (:12-14). Impact: the
   15-second-clarity question fails structurally, whatever the footage.
2. **[HIGH] No visible motion; closing line overreaches.** "No sampled IRL
   frame shows the vacuum moving (motion-scan verified)"
   (`docs/jury/VIDEO_BUILD_V2.md:71-73`); displacement happened off-camera
   (`docs/jury/VIDEO_IRL_PLAN.md:20-26`). Narration closes "Meta AI that
   moves real hardware, provably" (`docs/jury/DEMO_NARRATION.md:28`) —
   a stranger sees receipts, not movement. Impact: payoff under-delivers claim.
3. **[MEDIUM] Silent-only built cut.** 1280x720 silent, burned EN subtitles
   (:4-6); ffprobe ONE stream, video only, no audio (:56-57). Narration
   script unrecorded (`docs/jury/DEMO_NARRATION.md:11-19`). Impact: emotional
   carry rests on cards + subtitles.
4. **[MEDIUM] Watch chain has no camera footage.** Beat 4 = committed stills
   + receipt tx-5b326915, "no camera footage" (:74-75). Impact: second wow
   moment is a still; weakens mid-video arc.
5. **[LOW] Replay/UI revision mismatch.** Replay UI predates Ask-hero
   follow-up, keeps true source rev (dd669c2) (:76-77). Impact: minor
   staleness, honestly labeled — polish, not credibility.

### Top rejection reason

"A stranger cannot distinguish this from a well-documented remote control in
the first 15 seconds: the design shows setup first, and the payoff
(dispatch receipts without visible motion) under-delivers the closing claim."

### Fixes (owner actions only)

1. Cold-open recut: first 10 s = TV panel + manual START press + "done,
   verified" receipt (footage inventoried,
   `docs/jury/VIDEO_IRL_PLAN.md:43-53`), then title. Total ≤159 s.
2. Downgrade closing line to footage ("Meta AI that drives real hardware,
   receipted") unless a motion take lands; keep motion-GAP card (:39-41).
3. Record narration voiceover as alternate audio track (script ready,
   `docs/jury/DEMO_NARRATION.md:11-19`); confirm portal audio rules first
   (video max portal-UNKNOWN, `docs/jury/COMPLIANCE_CHECKLIST.md:36`).

### Proof that would change the score

One continuous timestamped take: owner hand presses TV panel control →
vacuum visibly moves or audibly beeps on camera → receipt + oracle note
(runbook steps 9–12, `docs/jury/DEMO_PHYSICAL_RUNBOOK.md:45-48`, §5 shot
list :93-100). That clip → 8/10; without it the ceiling is ~6 even recut.

---

## JUDGE 8 — Skeptical Systems Engineer: "Falsify the novelty"

**Lens score (strict, own scale): 6.0/10** (touches guide-reported Technical
depth 20% + Meta tooling 25% — UNVERIFIED). **Verdict: novelty survives,
narrowed.** Falsification kills the broad reading ("AI runs the system")
but not the narrow one ("Meta inference composes one verified cross-device
control surface that did not exist as an integration"). Few runs = honest
score driver.

### 3 strengths (falsification attempts that FAILED)

1. **TV panel is model-composed, not prebuilt.** Glimmer 30B proposed; 4/4
   bound, OCR-verified render, dispatched (tx-ab731d7b885b5e1a),
   revoke→deny VERIFIED on real TV + vacuum
   (`docs/jury/VERIFIED_CAPABILITIES.md:16-18`;
   `docs/jury/CLAIM_EVIDENCE_MATRIX.md:58`). A scripts-only replica needs
   the panel hand-authored — synthesis has no script equivalent.
2. **Meta-models-only by enforced mechanism.** `src/ai/registry.py:1-8`
   pins exactly three Meta models + two hosts; anything else raises
   RegistryInvalid (:21-26). Static + network-trace verified (:41).
3. **Independent oracles + refusal channel above "demo scripts."** S6
   watch→TV chain (owner press, no watch adb, MUSIC 23→24 via dumpsys + TV
   log, R1 repeat, owner-confirmed revoke) is adversarial-grade receipt
   (:66; `docs/jury/DEMO_PHYSICAL_RUNBOOK.md:75-85`). S8 blocks 6/6 unsafe
   substitutions, 0 false positives on 72 Llama rows
   (`docs/jury/JUDGE_SIMULATION_2026-11-01.md:49-52`).

### Up to 5 weaknesses — falsification battery (severity + judging impact)

1. **[HIGH] Oct-31 panel presses ADB-injected; motion never observed; n=1**
   (`docs/jury/VERIFIED_CAPABILITIES.md:21-22`; `README.md:16`). 01-Nov
   manual START/DOCK presses (`docs/jury/SUBMISSION_FIELDS_DRAFT.md:41-43`)
   close the press gap but motion stands
   (`docs/jury/VIDEO_IRL_PLAN.md:20-26`). Impact: no end-to-end "AI moved
   matter on camera" run exists yet.
2. **[HIGH] Headline benchmark favors the baseline.** ModelStudy48: rules
   36.1% vs Llama 22.2%, "neither arm wins overall" (`README.md:43`);
   ablation "no model beat the rules (0.833/0.833/0.722)" (:42). Impact:
   invites "why not just rules?" — honestly published, self-flagged
   HIGH-optics (`docs/jury/JUDGE_SIMULATION_2026-11-01.md:48`).
3. **[MEDIUM] Much "agentic" surface is deterministic.** Orchestration =
   deterministic DAG, rephrase rules-only, dashboards store CRUD (:71-73);
   "rules select predefined ops; Meta models do not yet drive end-to-end
   runs" (`docs/jury/ADVERSARIAL_AUDIT_18.md:52-54`); composer frames model
   as untrusted proposer (`src/runtime/composer.py:1-16`). Impact: the
   Forgot-the-AI test leaves a working, dumber system — as README concedes
   (`README.md:36`).
4. **[MEDIUM] Glimmer runtime evidence single-session.** 7 loads, 7 OOM on
   12 GB host since; only 31-Oct AM session stands
   (`docs/jury/JUDGE_SIMULATION_2026-11-01.md:51`;
   `docs/jury/ADVERSARIAL_AUDIT_V2.md:16-23`). Impact: flagship "Meta
   composes" evidence cannot be re-run on equivalent hardware.
5. **[MEDIUM] F90 breadth software-tested only.** All 8 "Implemented, wired,
   covered by unit/integration tests — hardware validation pending for each"
   (`README.md:68`); transplantation refuses real hardware by rule —
   simulated companions only (`src/forge/transplant.py:8`). Impact: eight
   unvalidated claims; correctly labeled, but surface without weight.

### Top rejection reason

"Impressive deterministic fabric with thin, single-session model calls on
top — the one thing only Meta inference does (panel synthesis) ran once and
can't be re-run on the stated hardware."

### Fixes (owner actions only)

1. Second Glimmer panel run on stronger hardware (hosted-GPU rerun,
   `docs/jury/ADVERSARIAL_AUDIT_V2.md:20-21`) → kills weakness 4.
2. Llama-novel-intent highlight reel: Llama "the only arm that resolves
   novel intents" (`README.md:43`) — exhibit 3 cases with receipts to answer
   weakness 2 without hiding the aggregate loss.
3. Keep F90 "hardware validation pending" (`README.md:68`) on every
   jury-facing surface; no cut may imply otherwise.

### Proof that would change the score

A second independent Glimmer-composed control (different device pair,
different panel), full install→dispatch→revoke→deny chain → 8/10 (proves
composition generalizes). Hosted-GPU re-run receipt of the existing panel
→ 7/10.

---

## JUDGE 9 — Accessibility / HCD (adversarial perspective; touches Impact)

**Lens score (strict, own scale): 5.0/10** (touches guide-reported Impact
30% — UNVERIFIED). **Verdict: consent exemplary; accessibility unclaimed
and unevidenced; cognitive load high for non-technical users.** Safe to
operate, demanding to understand; no accessibility conformance creditable.

### 3 strengths

1. **Consent visible, per-act, revocable.** Owner consent per privileged
   act, fingerprint-bound previews, revocation stopping new admissions,
   refusals in timeline (`README.md:30`, `README.md:119`); approval as its
   own receipted step (`docs/jury/DEMO_PHYSICAL_RUNBOOK.md:42`).
2. **Refusals first-class, not silent failures.** Denied presses render in
   Activity timeline, TDD 3/3 (`docs/jury/VERIFIED_CAPABILITIES.md:58`;
   `docs/jury/CLAIM_EVIDENCE_MATRIX.md:64`). V2 cut spends proof-seconds on
   adverse "lease stale" moment (`docs/jury/VIDEO_IRL_PLAN.md:52`).
3. **Honest REAL vs SIMULATED labeling.** Fixture/replay demos labeled
   SIMULATED or REPLAY where they appear, never counted as physical proof
   (`README.md:24`); physical acts labeled non-undoable BEFORE approval
   (:55).

### Up to 5 weaknesses (severity + judging impact)

1. **[HIGH] No accessibility conformance evidence exists.**
   Case-insensitive grep of `docs/jury/*.md|*.json` + `README.md` on
   2026-11-02 for accessib|WCAG|screen reader|contrast|keyboard returned
   only caption/subtitle refs — zero WCAG/screen-reader/contrast/keyboard/
   font-size evidence (observation recorded in
   `docs/jury/first_place_02nov/JUDGES_7_10_DRAFT.md:261-271`). Product UI
   English-only by requirement
   (`docs/jury/ADVERSARIAL_AUDIT_18.md:84-92`). Impact: no accessibility
   credit claimable; any such claim would be fabrication. Future-claim bar:
   named WCAG criterion + tool/manual test record + commit.
2. **[HIGH] Built video excludes blind audiences entirely.** Silent cut,
   burned subtitles only, single video stream, no audio track
   (`docs/jury/VIDEO_BUILD_V2.md:4-6,:56-57`). Deaf viewers served (burned
   EN subtitles); blind viewers get nothing — no voiceover, no audio
   description. Narration exists only on paper
   (`docs/jury/DEMO_NARRATION.md:11-19`). Impact: a blind judge cannot
   evaluate the demo.
3. **[MEDIUM] Standing consent survives re-pairing without fresh tap.**
   Phone re-pair kept `full_control: true` (device pref independent of
   pairing key; `docs/jury/ADVERSARIAL_AUDIT_V2.md:82-91`). Mitigated
   (fresh pairing still needs on-screen code) but undisclosed-to-user
   state; fix documented post-submission (:88-89). Impact: consent
   visibility's one structural hole.
4. **[MEDIUM] High cognitive load: digests + tx ids face the end user.**
   Provenance overlays show model id + digest + commit SHA + receipt id
   (`docs/jury/DEMO_NARRATION.md:33-34`); §5 runbook is a 16-step procedure
   (`docs/jury/DEMO_PHYSICAL_RUNBOOK.md:35-52`). Impact: non-technical users
   must parse developer artifacts to feel safe; trust proven but not legible.
5. **[LOW] Stale pairing codes + voice-loop flaws.** Expired codes linger
   then refuse (:92-96); voice loop documents imperfect STT and
   near-silence hallucination (`docs/jury/CLAIM_EVIDENCE_MATRIX.md:63`).
   Impact: minor confusion vectors, honestly documented.

### Top rejection reason

"This team proves safety to engineers but never demonstrates usability for
humans — and the silent-only video means a blind judge cannot evaluate the
demo at all."

### Fixes (owner actions only)

1. Record narration voiceover as audio track (script ready) or add an
   audio-description pass — cheapest HIGH-severity fix.
2. Apply documented `full_control` reset-on-repair (:88-89) + code-expiry UI
   clear (:95) if owner time allows; else keep both disclosed.
3. Add one plain-language receipt line per approval (what happens / how to
   undo / who to ask) without removing the technical overlay.

### Proof that would change the score

Recorded voiceover/audio-description + one observed first-time-user session
(stranger completes Ask→approve→revoke unaided, consent comprehension
checked) → 7/10. A named-criterion accessibility self-check (even partial,
honestly scoped) moves it further.

---

## JUDGE 10 — Grand Final: all-angles challenge (adversarial perspective)

**First-place readiness (strict, own scale): 6.5/10. Verdict: SHORTLIST,
NOT FIRST PLACE as-is — the most honest entry in the room, one proof-clip
away from the win.** Nothing disqualifying today, but three portal-UNKNOWNs
must close before submission, and the no-visible-motion demo ceiling caps
the memorability first place requires.

### 3 strengths (why this can still win)

1. **The honesty system IS the memorable differentiator.** Published losing
   benchmarks (rules 36.1% vs Llama 22.2%, `README.md:43`), silent video
   refusing to fake motion (`docs/jury/VIDEO_BUILD_V2.md:39-41,:71-73`),
   adverse lease-stale footage kept (`docs/jury/VIDEO_IRL_PLAN.md:52`),
   claim matrix where pending stays pending
   (`docs/jury/CLAIM_EVIDENCE_MATRIX.md:3`). No competitor can attack
   credibility — the entry attacks itself first.
2. **Provenance + eligibility paper trail unusually complete.** Fresh repo,
   start ref 2026-10-26T16:24:00Z, no backdating (`CONTRIBUTIONS.md:1-7`);
   542-commit start-date audit, zero predating start
   (`docs/jury/ADVERSARIAL_AUDIT_18.md:19-28`); Meta design/runtime
   contributions separately receipted (`CONTRIBUTIONS.md:11,:17`); no
   award/eligibility claims made (`docs/jury/COMPLIANCE_CHECKLIST.md:26`).
3. **Stranger-reproducible safe subset.** Clean-room install checks, offline
   `judge demo` → DEMO_COMPLETE, fixtures + browser smokes without author
   hardware (`docs/jury/JURY_START_HERE.md:37-47`;
   `docs/jury/SUBMISSION_FIELDS_DRAFT.md:33-34`). A judge can verify
   something tonight, not just watch something.

### Up to 5 weaknesses / risks (severity + judging impact)

1. **[HIGH] License-scope OPEN-17 must close at the submitted revision.**
   v0.2.0 = MIT; main HEAD = PolyForm Strict 1.0.0 (owner PR #170, 01-Nov);
   declare submitted revision's license + confirm portal scope
   (`docs/jury/SUBMISSION_FIELDS_DRAFT.md:16-19`). Organizer clarification
   accepting source-available is participant-provided, "not an independently
   authenticated waiver" (`docs/jury/COMPLIANCE_CHECKLIST.md:43-44`).
   Impact: wrong revision or skipped declaration = eligibility incident.
2. **[HIGH] Four portal-UNKNOWNs owner-gated.** Exclusions (OPEN-16),
   license scope (OPEN-17), disputes/law (OPEN-18), editability (OPEN-19) —
   none on public pages; confirm in accepted rules + portal
   (`docs/jury/COMPLIANCE_CHECKLIST.md:28-31,:35-39`). The 3-minute video
   requirement itself is GUIDE-reported, not publicly verified (:18 vs
   2026-11-02 page fetch). Deadline Nov 4, 9:00 PM ET (:13). Impact: any one
   converts a strong entry into procedural rejection.
3. **[MEDIUM] Demo ceiling: verified-dispatch without visible effect.**
   Carried by every prior pass (C-1,
   `docs/jury/JUDGE_SIMULATION_2026-11-01.md:74`; residual 3, :93;
   `docs/jury/FRONTIER90_REPORT_2026-11-01.md:108`). Closest to "it moved"
   is an oracle row (standby→goto_charge,
   `docs/jury/VIDEO_IRL_PLAN.md:23-24`). Impact: first place needs one
   undeniable "it moved" moment.
4. **[MEDIUM] Single-hardware, n=1 fragility.** One TV model, one vacuum,
   one watch; key chains run once plus at most one repeat (S6 R1,
   `docs/jury/CLAIM_EVIDENCE_MATRIX.md:66`; S5 "n=1",
   `docs/jury/VERIFIED_CAPABILITIES.md:21-22`). Impact: "does it work
   anywhere but the author's living room?" is the obvious final-round
   question; clean-room + emulator coverage only partly answers it.
5. **[LOW] Bonus-chasing surface correctly narrow — keep it.** Creative
   honestly skipped (no Muse Image/Wonder runtime integration,
   `docs/jury/BONUS_STRATEGY.md:44-51`); Viral owner-blocked (:53-62);
   award names provisional third-party labels (:5-8). Impact: low risk only
   while refusing to overclaim — any late decorative model call damages the
   honesty brand.

### Top rejection reason (the one that kills first place)

"The entry proves dispatch and refuses to prove motion — admirable honesty,
but the trophy goes to the entry whose breakthrough a tired judge SEES in
the first minute."

### Fixes (owner actions only, deadline-ordered)

1. Before Nov 4 9 PM ET: close OPEN-16..19 in the portal, declare submitted
   revision + license, confirm video max duration, keep submission receipt
   (`docs/jury/SUBMISSION_FIELDS_DRAFT.md:57-65`).
2. If any device-evening exists: record the J7 proof clip (manual press →
   visible/audible effect → receipt); recut the cold open around it.
3. Otherwise: ship the 159 s jury cut as-is with motion-GAP card intact —
   do not stretch, simulate, or imply motion.

### Proof that would change the score

J7 clip + closed portal checklist → 8.5/10 (genuine first-place
contention). Either alone → 7.5/10. As the package stands — honest,
reproducible, motionless, portal items open — 6.5/10 is the strict ceiling.

---

## Cross-judge synthesis (consolidator's read)

**Unanimous moat: honesty.** No lens alleges fabrication; every gap examined
was already disclosed in-matrix or in-limits. That is the entry's single
strongest jury asset (J1–J10 all cite it; densest in
`docs/jury/CLAIM_EVIDENCE_MATRIX.md:1-14`,
`docs/jury/VERIFIED_CAPABILITIES.md:3-9`, `README.md:36-44`).

**Binding constraints by slice (guide weights UNVERIFIED):**

| Slice | Anchor lenses | Binding constraint |
|---|---|---|
| Impact 30 | J4 16/30, J3, J9 | n=1 bench depth, no observed actuation, single TV model |
| Meta tooling 25 | J2 17/25, J8 | Glimmer n=1 + Llama never-refuses; safety carried by gates |
| Demo 25 | J5 5.0/10, J7 5.5/10 | 159 s silent fallback + stills; motion/manual-press footage missing |
| Tech depth 20 | J1, J6 5.5/10, J8 | F90 software-only; 6-digit pairing root; suite-total drift; open re-pair |

**Top-3 fixes lifting all lenses simultaneously** (agreed by J4/J5/J6 drafts,
consistent with J1–J3 and J7–J10): (a) one manual-press + motion-observed S5
run; (b) submitted-revision license declared portal-clean (close OPEN-17);
(c) `full_control` re-pair clearing landed + tested. The J10 ordering adds:
(d) close all portal-UNKNOWNs before Nov 4 9 PM ET.

**Inter-draft conflict resolved:** J4's "flagship presses not human" vs J7's
01-Nov manual START/DOCK TV presses
(`docs/jury/SUBMISSION_FIELDS_DRAFT.md:41-43`) — strictest-wins: the IRL
presses narrow but do not close the gap, because the S5-panel manual press
with motion observation (storyboard beat 3,
`docs/jury/DEMO_STORYBOARD_FINAL.md:14`) remains PENDING.

**Ceiling statement:** one capture day (manual press + motion + watch
footage) plus one replication (Glimmer off-host rerun or second composed
pair) plus a closed portal checklist moves every lens into contention; as
the record stands, the panel reads **strong finalist / shortlist, not yet
first-place-proof**.

## UNKNOWNs (consolidated; exact verification steps)

| # | UNKNOWN | Exact verification step |
|---|---|---|
| U1 | Worktree branch/commit (`jury/first-place-02nov` @ 2351308 task-stated) | Owner runs `git -C E:/OpenBridge-Overnight/worktrees/jury-first-place rev-parse --abbrev-ref HEAD`, `git rev-parse HEAD`, `git status --short`; pastes output |
| U2 | Scoring weights 30/25/25/20 (guide-reported only) | Owner confirms in submission portal / accepted Official Rules (`docs/jury/COMPLIANCE_CHECKLIST.md:17,35`) |
| U3 | Video requirement + max duration; bonus names/eligibility | Owner confirms in portal before final edit (`docs/jury/COMPLIANCE_CHECKLIST.md:36`; `docs/jury/BONUS_STRATEGY.md:5-8`) |
| U4 | Suite total at submitted SHA (2055/2082/2083/2096 across docs) | Owner runs `python -m unittest discover -s tests` at submitted SHA; records exit + count |
| U5 | Live CI state at submitted SHA | Owner re-checks Actions on the submitted SHA (cited runs are Nov-1 SHAs, e.g. `docs/jury/SUBMISSION_FIELDS_DRAFT.md:53-55`) |
| U6 | Portal items OPEN-16/18/19 (exclusions, disputes, editability) | Owner confirms in accepted rules + portal (`docs/jury/COMPLIANCE_CHECKLIST.md:28-31`) |
| U7 | Submitted-revision license acceptance (OPEN-17) | Owner confirms portal license clause; declares submitted revision's license (`docs/jury/SUBMISSION_FIELDS_DRAFT.md:16-19`) |
| U8 | Companion-side (Java/Kotlin) enforcement mirror | Verify RelayServer.java / Aead class mirror claims (`src/fabric/aead.py:8`) before citing device-side guarantees as verified |
| U9 | Any accessibility conformance | No evidence on record (J9 W1); future claims need named criterion + test record + commit |
| U10 | Test-count drift root cause | Reconcile 2055/2082/2096 to one tag with a counts-as-of-tag pass |

## Citation index

Repo docs (all under worktree root): `docs/jury/JURY_START_HERE.md`,
`VERIFIED_CAPABILITIES.md`, `CLAIM_EVIDENCE_MATRIX.md`,
`COMPLIANCE_CHECKLIST.md`, `BONUS_STRATEGY.md`,
`JUDGE_SIMULATION_2026-11-01.md`, `ADVERSARIAL_AUDIT_18.md`,
`ADVERSARIAL_AUDIT_V2.md`, `FRONTIER90_REPORT_2026-11-01.md`,
`DEMO_BRIEF.md`, `DEMO_STORYBOARD_FINAL.md`, `DEMO_NARRATION.md`,
`DEMO_PHYSICAL_RUNBOOK.md`, `VIDEO_BUILD_V2.md`, `VIDEO_IRL_PLAN.md`,
`MEDIA_MANIFEST_V2.json`, `SUBMISSION_FIELDS_DRAFT.md`; `README.md`;
`CONTRIBUTIONS.md`; `docs/KNOWN_LIMITATIONS.md`; `docs/RELAY_SECURITY.md`;
`docs/evidence/s5-tv-panel-31oct.md`, `s5b-safe-seek-31oct.md`,
`s6-watch-tv-volume-01nov.md`; `docs/benchmark/modelstudy48/REGISTRATION.md`,
`RESULTS.md`; `docs/benchmark/intenteffect/RESULTS.md`, `RESULTS3.md`;
`docs/MODEL_USAGE_AND_EVALUATION.md`. Sources (bodies opened by draft
authors; line refs inline): `src/ai/registry.py`, `glimmer.py`,
`local_meta.py`, `router.py`, `src/runtime/intent_effect.py`,
`composer.py`, `api_v2.py`, `src/forge/meta_result.py`, `transplant.py`,
`src/fabric/relay.py`, `aead.py`, `relay_store.py`, `credential_vault.py`,
`session.py`, `policy.py`, `gate.py`, `permissions.py`,
`src/adapters/windows_bridge.py`, `tuya_local.py`, `src/server.py`.
Source drafts: `docs/jury/first_place_02nov/JUDGES_1_3_DRAFT.md`,
`JUDGES_4_6_DRAFT.md`, `JUDGES_7_10_DRAFT.md`. URLs accessed 2026-11-02:
event page + sign-up page (weights absent — see U2). No git, build, test,
install, network-write, or device action taken in this consolidation.

