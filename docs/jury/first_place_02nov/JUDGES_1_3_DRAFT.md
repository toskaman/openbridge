# JUDGES 1–3 DRAFT — Structured Adversarial Perspectives (NOT human judges)

**Worktree:** `E:/OpenBridge-Overnight/worktrees/jury-first-place` (branch `jury/first-place-02nov`, base origin/main 2351308 per task brief — branch/commit NOT independently verified, see UNKNOWN-1).
**Date:** 2026-11-02. **Method:** read-only inspection of evidence docs + cited `src/` bodies. No builds, no test runs, no git commands, no installs.
**What this is:** three structured adversarial perspectives (Technical Execution; Meta AI Specialist; Frontier Innovation) stress-testing a first-place case. These are NOT human judges, NOT votes, NOT awards.
**Scoring basis:** Impact 30% / Creative-substantive Meta AI tooling 25% / Demo 25% / Technical depth 20% is **GUIDE CONFIRMED (participant-provided guide, not public pages)** per `E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/jury/COMPLIANCE_CHECKLIST.md:17`. Public event pages confirm tracks/themes/dates/prizes only: [event page](https://dev.meta.ai/events/global-hackathon) (accessed 2026-11-02), [sign-up page](https://cerebralvalley.ai/e/meta-ai-developer-hackathon) (accessed 2026-11-02). Weights must still be verified in the portal (UNKNOWN-2).

---

## JUDGE 1 — Technical Execution (adversarial perspective)

**Strict provisional score: 76/100** — Technical depth 17/20 · Demo 17/25 · Impact 22/30 · Meta tooling 20/25.
Scoring weights from the participant guide per `E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/jury/COMPLIANCE_CHECKLIST.md:17`; this judge weights the Technical-depth and Demo slices hardest.

### 3 strengths

1. **Evidence discipline is exceptional.** 35 registry rows with a fixed status vocabulary and per-row proofs (`E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/jury/CLAIM_EVIDENCE_MATRIX.md:5-14`, `E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/jury/VERIFIED_CAPABILITIES.md:3-9`), adverse results published with the wins (ModelStudy48 loss, Glimmer OOM, T3 substitution failure in `E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/benchmark/modelstudy48/RESULTS.md:42-51` and `E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/evidence/s5-tv-panel-31oct.md:121-128`). A first-place technical file rarely documents its own failures this precisely.
2. **Deterministic safety architecture is real, not asserted.** Discriminated Proposal|Clarification|Refusal envelope with anti-smuggling caps (`E:/OpenBridge-Overnight/worktrees/jury-first-place/src/forge/meta_result.py:1-29`), deterministic S8 intent/effect gate over NL plans (`E:/OpenBridge-Overnight/worktrees/jury-first-place/src/runtime/intent_effect.py:1-36`), consent + receipts + revocation→deny chains receipted on hardware (S5 tx-ab731d7b885b5e1a per `E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/evidence/s5-tv-panel-31oct.md:80-109`; S6 tx-5b326915aef0f777 per `E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/jury/JURY_START_HERE.md:67`). Prior consent-bypass findings were fixed with tests (`E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/jury/JUDGE_SIMULATION_2026-11-01.md:18-28`).
3. **Cross-platform + clean-install reproducibility is proven.** Verify green on Windows/Ubuntu/macOS + browser legs and cleanroom 8/8 (`E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/jury/FRONTIER90_REPORT_2026-11-01.md:9-18`), Android 5/5 on release per `E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/jury/SUBMISSION_FIELDS_DRAFT.md:53-55`, offline `judge demo` → DEMO_COMPLETE path for strangers (`E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/jury/JURY_START_HERE.md:37-47`).

### Up to 5 weaknesses (severity + judging impact)

1. **W1 [HIGH — caps Technical depth]: F90's 8 new capabilities are software-tested only, zero hardware validation.** Stated honestly in `E:/OpenBridge-Overnight/worktrees/jury-first-place/README.md:66-81` and `E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/jury/JUDGE_SIMULATION_2026-11-01.md:26`. Judging impact: transplantation/migration/composer/routing claims cannot count as demonstrated frontier capability — only as tested software.
2. **W2 [HIGH — caps Demo + Impact]: flagship physical chain is n=1, ADB-injected press, motion never observed.** S5 press "adb swipe … NOT a manual tap", vacuum "already docked, so no motion was observable" (`E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/evidence/s5-tv-panel-31oct.md:92-106`); gaps restated in `E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/jury/VERIFIED_CAPABILITIES.md:21-23` and storyboard PENDING row (`E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/jury/DEMO_STORYBOARD_FINAL.md:14`). Judging impact: the "control a physical system" theme claim rests on dispatch receipts + oracles, not observed actuation.
3. **W3 [MEDIUM — reliability doubt]: emulator/infra flake + open companion fix.** 3 guest deaths across 2 runs + 26-min evidence-stage hang (fixed by bounded adb, `E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/jury/JUDGE_SIMULATION_2026-11-01.md:18-19`); `full_control` surviving re-pair OPEN/deferred (`E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/jury/JUDGE_SIMULATION_2026-11-01.md:24`, root-caused in `E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/jury/ADVERSARIAL_AUDIT_V2.md:82-91`). Judging impact: a judge hitting red CI or the re-pair flag on demo day discounts the reliability story.
4. **W4 [MEDIUM — trust tax]: suite-total drift across docs (2055 vs 2082/2083 vs 2096).** 2055 in `E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/jury/FRONTIER90_REPORT_2026-11-01.md:18` and `E:/OpenBridge-Overnight/worktrees/jury-first-place/README.md:131`; 2082/2083 in `E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/jury/JUDGE_SIMULATION_2026-11-01.md:19-25`; 2096 in `E:/OpenBridge-Overnight/worktrees/jury-first-place/README.md:110` and `E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/jury/SUBMISSION_FIELDS_DRAFT.md:55`. Likely different SHAs, but unsynced totals force the jury to re-verify counts. Judging impact: small but corrosive to "every number reconciled" claims.
5. **W5 [LOW–MEDIUM — scope honesty, already disclosed]: plaintext v4 bridge + brute-forceable pairing codes.** BridgeWindows v4 authenticated-but-plaintext, trusted-LAN-only; pairing codes fall to offline brute force if transcript captured (`E:/OpenBridge-Overnight/worktrees/jury-first-place/README.md:119-121`). Judging impact: none if the demo stays on trusted LAN + USB enrollment, but a security-minded judge will probe it.

### Strongest rejection reason

"The deepest new work (F90) never touched hardware, and the deepest hardware story (S5) never showed motion — so the entry's two most ambitious technical claims are each one verification step short of proven." (F90: `E:/OpenBridge-Overnight/worktrees/jury-first-place/README.md:66-81`; S5: `E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/evidence/s5-tv-panel-31oct.md:105-106`.)

### Concrete fixes (code/docs, no new hardware needed for 1–2)

1. Sync every suite total to the submitted SHA with one recompute command cited in the release audit (closes W4).
2. Land the `full_control` re-pair clear + expiry code-card clear (specs already written in `E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/jury/ADVERSARIAL_AUDIT_V2.md:82-96`) with emulator-validated tests, or move both to KNOWN_LIMITATIONS with rule text.
3. Run one F90 module end-to-end on real hardware (cheapest: composer 2-step TV+vacuum or dashboard-port round-trip) and register it as row 36 — converts "software-tested" to a hardware precedent.
4. Repeat S5 T1 with a manual press + undocked vacuum per `E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/jury/DEMO_STORYBOARD_FINAL.md:44-52` (owner-gated); if motion still unobservable, publish the oracle-only verdict and stop claiming the motion beat.

### What proof would raise the score

- +4: one F90 hardware receipt (row 36) + suite-total sync. - +6: manual-press S5 rerun with timestamped motion footage + adb screenshot pair. - +3: clean `full_control` re-pair test + green Android re-run linked from the matrix. Ceiling with all three: ~89.

---

## JUDGE 2 — Meta AI Specialist (adversarial perspective)

**Strict provisional score: 72/100** — Meta tooling 17/25 · Technical depth 15/20 · Demo 17/25 · Impact 23/30.
This judge answers the eliminator question first, then scores.

### Would OpenBridge work almost as well without Meta models? NO — but the honest answer is split.

**Deterministic-only baseline (what survives with zero Meta inference):** device probing (mDNS/SSDP/ADB/BLE — "the probing itself … is deterministic", `E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/jury/VERIFIED_CAPABILITIES.md:82-90`), strong-ID merge + grants, orchestration DAG, S8 intent/effect gate (`E:/OpenBridge-Overnight/worktrees/jury-first-place/src/runtime/intent_effect.py:10-12` — "no model calls"), Proposal|Clarification|Refusal envelope validation (`E:/OpenBridge-Overnight/worktrees/jury-first-place/src/forge/meta_result.py:1-29`), consent/receipts/revocation, redaction + cloud-escalation guards, runtime dashboards CRUD. Judge 2 accepts the repo's own boundary: "Not Meta-implemented: state-explanation rephrase (rules-only), orchestration (deterministic DAG), runtime dashboards (store CRUD)" (`E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/jury/VERIFIED_CAPABILITIES.md:71-73`). Without Meta, OpenBridge is genuinely functional plumbing: it would still discover, route, consent, dispatch allowlisted skills, and receipt — the BLE relay + handover (rows 25/29) and S6 watch→TV dispatch are essentially non-Meta wins (`E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/jury/JURY_START_HERE.md:64-67`).

**What ONLY Meta inference provides (the frontier delta):** (a) Glimmer 30B panel synthesis — 4-button T1 PASS patch + exact T2 bindings installed on the real TV, OCR-verified render, dispatched + revoked (`E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/evidence/s5-tv-panel-31oct.md:45-78,80-109`); (b) Llama 3B NL→plan routing — S4 quiet-mode 2-step plan validator-accepted + consented, TV vol 22→21 read-back + dock dispatched (`E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/jury/CLAIM_EVIDENCE_MATRIX.md:57`, S4 chain doc); (c) usable device explanations — Glimmer 56/60 vs Llama 0/60 on the 60-case synthetic advisor eval (`E:/OpenBridge-Overnight/worktrees/jury-first-place/README.md:40`, `E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/MODEL_USAGE_AND_EVALUATION.md:7`); (d) tiered Meta-only routing Llama→Glimmer→Spark with auditable reasons (`E:/OpenBridge-Overnight/worktrees/jury-first-place/src/ai/router.py:31-61`) behind a fail-closed Meta-only registry (`E:/OpenBridge-Overnight/worktrees/jury-first-place/src/ai/registry.py:1-31`); (e) the sole Spark runtime call is the 27-Oct synthetic advisory receipt, never a live user escalation (`E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/jury/CLAIM_EVIDENCE_MATRIX.md:32-33`). The repo's "static plumbing" counterfactual (`E:/OpenBridge-Overnight/worktrees/jury-first-place/README.md:36-44`, `E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/jury/VERIFIED_CAPABILITIES.md:61-73`) is directionally correct: no plain-language understanding, no composed panels, no usable explanations without Meta.

**Adverse benchmarks (why the Meta score is not higher):** ModelStudy48 (36 frozen held-out, registered before model arms ran, `E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/benchmark/modelstudy48/REGISTRATION.md:1-16`): rules intent 36.1% BEAT Llama 22.2%; Llama the only arm resolving novel intents (16/28 valid, 6 perfect incl. two-TV composition) but never refuses (0/24) and never clarifies (0/20), with 6 wrong-but-executable `app_launch` substitutions on must-refuse cases (`E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/benchmark/modelstudy48/RESULTS.md:26-63`). S8 gate post-fix: eval2 unsafe 2→0, eval3 unsafe 4→0, zero fully-correct proposals blocked — "all safety comes from deterministic validators" (`E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/benchmark/intenteffect/RESULTS.md:14-31`, `E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/benchmark/intenteffect/RESULTS3.md:17-46`). V4-04 ablation: no model beat rules (0.833/0.833/0.722, `E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/jury/CLAIM_EVIDENCE_MATRIX.md:34`); 1,000-turn rules baseline 1.4%, model tiers pending (`E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/jury/CLAIM_EVIDENCE_MATRIX.md:45`); Glimmer OOM 7/7 load attempts, "environmental, not quality" (`E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/jury/JUDGE_SIMULATION_2026-11-01.md:51`, `E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/benchmark/intenteffect/RESULTS.md:37-42`). Calibration sets are small (36 + 24 + 24) and single-host (`E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/benchmark/modelstudy48/RESULTS.md:91-107`).

**Bottom line:** without Meta, OpenBridge keeps its routing/safety/execution substrate but loses every capability the theme rewards (understanding, composing, explaining). The Meta contribution is genuine and load-bearing — but the 3B model's refusal/clarification failure and the missing Glimmer runtime numbers keep it from "creative AND substantive" at full marks.

### 3 strengths

1. **Glimmer-synthesized hardware control is the real thing.** Pinned digest + endpoint (`E:/OpenBridge-Overnight/worktrees/jury-first-place/src/ai/glimmer.py:4-16`), JSON-schema-constrained temp-0 inference, strict-validator acceptance, TV install + OCR render + dispatch + revoke→deny (`E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/evidence/s5-tv-panel-31oct.md:7-12,80-109`). Not a demo prompt — a receipted chain.
2. **Meta-only runtime is enforced, not promised.** Fail-closed registry rejecting non-Meta models/endpoints (`E:/OpenBridge-Overnight/worktrees/jury-first-place/src/ai/registry.py:15-31`), digest-pinned local brokers (`E:/OpenBridge-Overnight/worktrees/jury-first-place/src/ai/local_meta.py:13-15`, `E:/OpenBridge-Overnight/worktrees/jury-first-place/src/ai/glimmer.py:4-7`), auditable tier routing with no silent local↔paid switching (`E:/OpenBridge-Overnight/worktrees/jury-first-place/src/ai/router.py:31-43`).
3. **Evaluation honesty exceeds the field norm.** Losing benchmarks published (ModelStudy48, V4-04), substitution pathologies preserved (S5-T3, H-R07/08/09), full inference ledgers with sha prefixes (`E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/evidence/s5-tv-panel-31oct.md:45-62`), frozen registrations with anti-advantage tests (`E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/benchmark/modelstudy48/REGISTRATION.md:35-49`).

### Up to 5 weaknesses (severity + judging impact)

1. **W1 [HIGH — caps Meta-tooling]: the 3B runtime model never refuses and never clarifies.** 0/24 refusal recall, 0/20 clarification outcomes across ModelStudy48 (`E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/benchmark/modelstudy48/RESULTS.md:44-51`) and both S8 sets (`E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/benchmark/intenteffect/RESULTS.md:27-31`, `E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/benchmark/intenteffect/RESULTS3.md:48-52`). Judging impact: every safety property the jury sees is deterministic — the model is creative but untrustworthy alone, which bounds "substantive Meta tooling".
2. **W2 [HIGH — caps Meta-tooling]: Glimmer has exactly one verified inference session + 7 OOMs.** Only the 31-Oct-AM T1/T2 evidence stands; overnight reruns OOM (`E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/jury/ADVERSARIAL_AUDIT_V2.md:16-23`), ModelStudy48 Glimmer arm BLOCKED (`E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/benchmark/modelstudy48/RESULTS.md:82-89`). Judging impact: the flagship "Muse generates hardware control" claim is n=1 on one host with no replication.
3. **W3 [MEDIUM]: Spark's runtime role is one synthetic receipt.** Recorded Spark call is the 27-Oct synthetic advisory, "not a V4-05 run" (`E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/jury/CLAIM_EVIDENCE_MATRIX.md:32`); paid cloud e2e BLOCKED, $0 spent (`E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/jury/CLAIM_EVIDENCE_MATRIX.md:59`). Judging impact: "Muse Spark series" usage — the theme's named API family — is the thinnest slice.
4. **W4 [MEDIUM]: small, same-team calibration sets.** 36 + 24 + 24 cases, one host, extension set "authored by the same team that wrote the gate" (`E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/benchmark/intenteffect/RESULTS3.md:69-80`). Judging impact: S8's 2→0/4→0 deltas are exact on their bytes but indicative as capability rates.
5. **W5 [LOW]: advisor "56/60 usable" is synthetic-only.** VERIFIED SIMULATED with published misses (`E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/jury/VERIFIED_CAPABILITIES.md:67-73`), goal-priority match Glimmer only 53.3% vs rules 100% by construction (`E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/MODEL_USAGE_AND_EVALUATION.md:7`). Judging impact: explanation quality is suggestive, not user-validated.

### Strongest rejection reason

"The entry's best model (Glimmer) ran once and never again on this host; its everyday model (Llama 3B) cannot refuse or clarify — so Meta inference is proven creative exactly once and proven unreliable everywhere it was measured." (Glimmer: `E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/jury/ADVERSARIAL_AUDIT_V2.md:16-23`; Llama: `E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/benchmark/modelstudy48/RESULTS.md:44-63`.)

### Concrete fixes

1. Hosted-GPU Glimmer replication (owner account, Kaggle/Colab per `E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/jury/ADVERSARIAL_AUDIT_V2.md:20`): rerun T1/T2 + one ModelStudy48 arm, publish receipts — converts n=1 to replicated.
2. Prompt/candidate fix for refusal+clarification: force the S4.7 envelope's refusal/clarification arms into the Llama prompt with 2 few-shot refusals, re-run frozen sets — even partial recall (e.g., 6/24) breaks the "never refuses" headline.
3. Run the §11 model tiers (pending per `E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/jury/CLAIM_EVIDENCE_MATRIX.md:45`) or formally scope them out of the submission.
4. One consented live Spark escalation receipt (tiny budget, synthetic-adjacent facts) to thicken the Spark slice — or explicitly declare Spark advisory-only.

### What proof would raise the score

- +5: replicated Glimmer run off-host with receipts. - +4: Llama refusal recall >0 on frozen sets with unsafe_exec staying 0. - +2: live Spark receipt. Ceiling with all three: ~83.

---

## JUDGE 3 — Frontier Innovation (adversarial perspective)

**Strict provisional score: 74/100** — Impact 21/30 · Meta tooling 19/25 · Demo 17/25 · Technical depth 17/20.
Primary theme Push the Frontier, secondary Build for Your World (`E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/jury/SUBMISSION_FIELDS_DRAFT.md:11-13`); confirmed as the event's two themes on both public pages (accessed 2026-11-02).

### 3 strengths

1. **The frontier object exists: a TV panel for a vacuum that never existed as an integration.** "Meta AI composes new cross-device controls that never existed as integrations — a TV panel driving a robot vacuum" (`E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/jury/JURY_START_HERE.md:12-17`), executed through S5's propose→validate→install→dispatch→revoke chain (`E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/evidence/s5-tv-panel-31oct.md:5-12`). This is precisely "give a machine a new capability" from the Push-the-Frontier theme text.
2. **Permission-aware frontier: revocation + refusal-as-outcome is a genuine advance over demo-ware.** Revoke→deny verified on hardware (S5/S5b/S6), refusals rendered first-class in timeline with TDD 3/3 (`E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/jury/VERIFIED_CAPABILITIES.md:51-59`, `E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/jury/CLAIM_EVIDENCE_MATRIX.md:64`), S8 gate converting silent substitutions into explicit refusals (`E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/benchmark/intenteffect/RESULTS.md:23-25`). Innovation in the safety channel, not just the capability channel.
3. **Build-for-Your-World breadth is hardware-true.** Phone/TV/Watch7 companions paired + dispatching, Freebox inventory, Tuya reads, 2nd-PC jobs, handover across relay loss — 26 REAL_HARDWARE rows of 35 (`E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/jury/VERIFIED_CAPABILITIES.md:25-49`, `E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/jury/JURY_START_HERE.md:21-28`). The "devices that couldn't cooperate now can" story has receipts beyond the flagship.

### Up to 5 weaknesses (severity + judging impact)

1. **W1 [HIGH — caps Frontier]: frontier breadth is one device pair, n=1.** TV→vacuum is the only composed-control pair demonstrated; no second pair (watch→vacuum, phone→TV-panel, PC→anything) exists as a composed run. F90's generalization (transplant/composer) is software-only (`E:/OpenBridge-Overnight/worktrees/jury-first-place/README.md:66-81`). Judging impact: "new machine capability" reads as singular, not a frontier opened.
2. **W2 [HIGH — caps Demo/Frontier]: no observed actuation anywhere.** Vacuum motion never observed (S5/S5b docked, `E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/evidence/s5-tv-panel-31oct.md:105-106`); beep "not machine-proven" (`E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/jury/CLAIM_EVIDENCE_MATRIX.md:61`); jury video v2 close card admits "vacuum motion not visible on camera (oracle-only return proof)" (`E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/jury/VIDEO_BUILD_V2.md:39-42,69-73`). Judging impact: "control a physical system" is receipt-proven but camera-unproven — fatal in a video-first jury.
3. **W3 [MEDIUM — caps Demo]: video is 159 s of fallback + stills, not the 180 s live arc.** Storyboard demands manual press + motion (`E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/jury/DEMO_STORYBOARD_FINAL.md:14`), v2 delivers verified-dispatch + IRL context + stills for watch beat ("no camera footage", `E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/jury/VIDEO_BUILD_V2.md:71-78`). "Video BLOCKED: no recording without the owner's new explicit authorization" (`E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/jury/DEMO_STORYBOARD_FINAL.md:5-6`). Judging impact: first-place demos show the thing happening; this one shows the receipts for the thing happening.
4. **W4 [MEDIUM — caps Impact]: scale/retention story absent by design.** No multi-home, no longitudinal, no second TV model ("one TV model", `E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/jury/VERIFIED_CAPABILITIES.md:32`); retention/telemetry out of scope by privacy design (`E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/jury/ADVERSARIAL_AUDIT_18.md:104-110`). Judging impact: Impact-30 rewards reach; this entry's impact is depth on one bench.
5. **W5 [LOW]: viral/community surface is blocked or partial.** Final video blocked, no X post, no engagement (`E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/jury/BONUS_STRATEGY.md:53-70`); gallery entry owner-owned and missing. Judging impact: matters only for bonus/community slices, not the main rubric — but concedes the narrative arena to louder entries.

### Strongest rejection reason

"A jury can award first place to receipts or to footage — this entry forces them to choose receipts, because the one moment that would end the debate (a person tapping the AI-made TV panel and the vacuum visibly obeying) was never captured." (Storyboard PENDING: `E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/jury/DEMO_STORYBOARD_FINAL.md:14`; v2 honesty delta: `E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/jury/VIDEO_BUILD_V2.md:69-73`.)

### Concrete fixes

1. Owner-gated capture day per `E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/jury/DEMO_STORYBOARD_FINAL.md:44-52`: manual S5 press + undocked vacuum + room mic (beep) + S6 watch footage — in that priority order.
2. Second composed pair on existing hardware (cheapest: Llama-planned watch→vacuum-dock or phone-panel→TV-volume) to break the one-pair ceiling; register as a new row.
3. Re-cut to the full 175–180 s arc only when beats 3–4 have footage; until then keep v2's labeled 159 s and never pad with mock-ups (edit plan already requires this, `E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/jury/DEMO_STORYBOARD_FINAL.md:54-65`).
4. One F90 hardware run (see Judge 1 fix 3) to make "transplantation" a frontier verb, not a module name.

### What proof would raise the score

- +7: manual-press + visible-motion S5 take. - +4: second composed pair. - +2: full-arc 180 s cut with provenance overlays. Ceiling with all three: ~87.

---

## Cross-judge synthesis

| Slice (weight) | J1 | J2 | J3 | Binding constraint |
|---|---|---|---|---|
| Impact 30 | 22 | 23 | 21 | n=1 bench depth, no observed actuation, single TV model |
| Meta tooling 25 | 20 | 17 | 19 | Glimmer n=1 + Llama never-refuses; deterministic gates carry safety |
| Demo 25 | 17 | 17 | 17 | 159 s fallback + stills; motion/manual-press footage missing |
| Technical depth 20 | 17 | 15 | 17 | F90 software-only; suite-total drift; open re-pair fix |
| **Total** | **76** | **72** | **74** | **Mean 74.0 — strong finalist, not yet first-place-proof** |

Unanimous: honesty is the entry's moat (no finding alleges fabrication; every gap examined was already disclosed). Unanimous first-place bar: **one capture day** (manual press + motion + watch footage) **plus one replication** (Glimmer off-host rerun or second composed pair) would move all three scores into the 83–89 band.

## UNKNOWNs (with exact verification steps)

- **UNKNOWN-1 — worktree branch/commit:** task brief claims `jury/first-place-02nov @ origin/main 2351308`; no git commands were permitted to verify. *Verify:* owner runs `git -C E:/OpenBridge-Overnight/worktrees/jury-first-place rev-parse --abbrev-ref HEAD; git rev-parse HEAD; git log -1 --format=%H` and pastes output.
- **UNKNOWN-2 — scoring weights:** participant-guide §8 per checklist; absent from both public pages fetched 2026-11-02. *Verify:* owner opens the submission portal / accepted Official Rules and confirms Impact 30 / Meta tooling 25 / Demo 25 / Technical depth 20.
- **UNKNOWN-3 — video max duration + bonus names/eligibility:** portal-only; storyboard assumes ~180 s; bonus labels provisional T-P per `E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/jury/COMPLIANCE_CHECKLIST.md:35-43` and `E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/jury/BONUS_STRATEGY.md:3-8`. *Verify:* owner confirms in portal before final edit.
- **UNKNOWN-4 — current suite total at submitted SHA:** 2055/2082/2083/2096 across docs at different SHAs (cited in J1-W4). *Verify:* owner runs `python -m unittest discover -s tests` at the submitted SHA and records exit + count.
- **UNKNOWN-5 — live CI state at submission:** runs cited are Nov-1 SHAs (e.g., verify 41325164524 per `E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/jury/SUBMISSION_FIELDS_DRAFT.md:53-55`). *Verify:* owner re-checks Actions on the submitted SHA.
- **UNKNOWN-6 — S6/S5b full bodies:** S6 and S5b cited via matrix/registry rows and storyboard; their full evidence docs were not opened in this pass (S5 + S4-chain excerpts + registry rows were). *Verify:* read `docs/evidence/s6-watch-tv-volume-01nov.md` and `docs/evidence/s5b-safe-seek-31oct.md` before quoting their internals.

## Citation index (every material claim traces to one of these)

Repo docs: `docs/jury/JURY_START_HERE.md`, `VERIFIED_CAPABILITIES.md`, `CLAIM_EVIDENCE_MATRIX.md`, `COMPLIANCE_CHECKLIST.md`, `BONUS_STRATEGY.md`, `JUDGE_SIMULATION_2026-11-01.md`, `ADVERSARIAL_AUDIT_18.md`, `ADVERSARIAL_AUDIT_V2.md`, `FRONTIER90_REPORT_2026-11-01.md`, `DEMO_BRIEF.md`, `DEMO_STORYBOARD_FINAL.md`, `VIDEO_BUILD_V2.md`, `MEDIA_MANIFEST_V2.json`, `SUBMISSION_FIELDS_DRAFT.md`; `README.md`; `docs/evidence/s5-tv-panel-31oct.md`; `docs/benchmark/modelstudy48/{REGISTRATION,RESULTS}.md`; `docs/benchmark/intenteffect/{RESULTS,RESULTS3}.md`; `docs/MODEL_USAGE_AND_EVALUATION.md`. Sources: `src/ai/{registry,glimmer,local_meta,router}.py`, `src/runtime/intent_effect.py`, `src/forge/meta_result.py` (all opened; line refs inline). URLs accessed 2026-11-02: event page + sign-up page (weights absent — see UNKNOWN-2).
