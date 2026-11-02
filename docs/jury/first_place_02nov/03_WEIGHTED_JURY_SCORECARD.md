# 03 — Weighted Jury Scorecard (FINAL, 2026-11-02)

**INTERNAL DIAGNOSTIC ESTIMATE — NOT an official score, NOT a win
probability, NOT a prediction of any award.** This scorecard consolidates
the ten adversarial lenses in
`docs/jury/first_place_02nov/02_TEN_JUDGES_ADVERSARIAL_REPORT.md` (sources:
`JUDGES_1_3_DRAFT.md`, `JUDGES_4_6_DRAFT.md`, `JUDGES_7_10_DRAFT.md`, all in
the same directory) into one strict internal number for prioritizing fixes.
It must never be quoted as an organizer score.

**Worktree (READ-ONLY; task-stated, git-UNVERIFIED):**
`E:/OpenBridge-Overnight/worktrees/jury-first-place`, branch
`jury/first-place-02nov` @ `origin/main 2351308`. All repo paths relative to
that root. No git, build, test, install, network-write, or device action
taken.

**Weights warning.** Impact 30 / Meta-tooling 25 / Demo 25 / Technical-depth
20 is GUIDE-reported only (`docs/jury/COMPLIANCE_CHECKLIST.md:17`,
participant-provided guide §8). Both public pages fetched 2026-11-02 —
<https://dev.meta.ai/events/global-hackathon> and
<https://cerebralvalley.ai/e/meta-ai-developer-hackathon> — give only Indie
"creativity, technical ambition, and whether it works," no percentages.
If the portal shows different weights, every weighted figure below shifts
(see UNKNOWN U2). Owner confirms in the accepted Official Rules / portal
before any external use.

**Method.** Each slice scored 0–100 (strict, adversarial: dedicated-lens
anchors win over generalist generosity; conflicts resolve strictest-wins).
Justification cites file+line; uncertainty (±) names what single proof would
move the slice most. Weighted total = 0.30·Impact + 0.25·Meta +
0.25·Demo + 0.20·Tech. Deliberately NOT inflated: where lenses disagree,
this card sits at or below the mean.

## Slice scores (each 0–100)

### 1. Impact — 55/100 (weight 30 → contributes 16.5)

**Anchors:** J4 16/30 (=53) dedicated Impact lens; J1 22/30 (=73), J2 23/30
(=77), J3 21/30 (=70); J9 5.0/10 touches Impact; J10 shortlist verdict.

**Why 55, not higher.** The Meta-composed TV→vacuum control is real and
receipted end to end (Glimmer 4-button panel, 4/4 bound, OCR-verified,
tx-ab731d7b885b5e1a, revoke→deny on real TV 11 + vacuum —
`docs/evidence/s5-tv-panel-31oct.md:66-78,88-109`), and breadth is real (26
REAL_HARDWARE rows of 35, `docs/jury/VERIFIED_CAPABILITIES.md:4-5`). But the
dedicated Impact lens binds: physical effect is dispatch-verified, never
motion-observed ("no motion was observable", :105-106; "vacuum motion not
visible on camera", `docs/jury/VIDEO_BUILD_V2.md:39-41,71-73`); flagship
Oct-31 presses were adb-injected (:92-96); S5b beep EXECUTED_UNVERIFIED
(`docs/jury/CLAIM_EVIDENCE_MATRIX.md:61`); n=1 everywhere, one TV model,
foreground-only (`docs/jury/VERIFIED_CAPABILITIES.md:21-23,32`); F90 breadth
software-tested only (`README.md:66-81`); no second home / second user /
retention by design (`docs/jury/ADVERSARIAL_AUDIT_18.md:104-110`). The 01-Nov
manual START/DOCK presses (`docs/jury/SUBMISSION_FIELDS_DRAFT.md:41-43`)
narrow the press gap but leave storyboard beat 3 (manual S5-panel press +
observed motion, `docs/jury/DEMO_STORYBOARD_FINAL.md:14`) PENDING. 55 splits
J4's 53 and the generalists' ~73: credit for receipted novelty, capped by
unobserved physics.

**Uncertainty: ±10.** One motion-observed S5 run + manual press moves this
slice to ~75 (J4's own +6/30 ≈ +20/100 on the slice); second-site
replication adds more. Without it, 55 stands; a motion-demanding final jury
could read it as low as 45.

### 2. Meta-tooling (creative + substantive) — 66/100 (weight 25 → 16.5)

**Anchors:** J2 17/25 (=68) dedicated Meta lens; J1 20/25 (=80), J3 19/25
(=76); J8 6.0/10 touches Meta+Tech.

**Why 66.** Without-Meta verdict is NO with an honest split (J2):
deterministic substrate survives (probing deterministic,
`docs/jury/VERIFIED_CAPABILITIES.md:82-90`; S8 "no model calls",
`src/runtime/intent_effect.py:10-12`; orchestration/rephrase/dashboards
explicitly non-Meta, :71-73), but every theme-rewarded capability is
Meta-only: Glimmer panel synthesis on real hardware
(`docs/evidence/s5-tv-panel-31oct.md:45-78,80-109`), Llama NL→plan routing
with read-back (`docs/jury/CLAIM_EVIDENCE_MATRIX.md:57`), Glimmer 56/60 vs
Llama 0/60 advisor eval (`README.md:40`), enforced Meta-only registry +
auditable tier routing (`src/ai/registry.py:1-31`,
`src/ai/router.py:31-61`). Caps are load-bearing: Llama never refuses
(0/24) / never clarifies (0/20) across ModelStudy48 + both S8 sets
(`docs/benchmark/modelstudy48/RESULTS.md:44-51`,
`docs/benchmark/intenteffect/RESULTS.md:27-31`,
`docs/benchmark/intenteffect/RESULTS3.md:48-52`) — all visible safety is
deterministic; Glimmer is one verified session + 7 OOMs
(`docs/jury/ADVERSARIAL_AUDIT_V2.md:16-23`;
`docs/benchmark/modelstudy48/RESULTS.md:82-89`); Spark runtime = one
synthetic receipt, paid cloud BLOCKED $0 (:32,:59); calibration sets small
same-team 36+24+24 (`docs/benchmark/intenteffect/RESULTS3.md:69-80`).
66 sits just under J2's 68 (strictest-wins vs J1/J3 generosity): genuine and
load-bearing, but "creative exactly once, unreliable everywhere measured."

**Uncertainty: ±8.** Replicated off-host Glimmer run with receipts → ~80 on
the slice (J2 +5 ≈ +20/100 slice); Llama refusal recall >0 with unsafe_exec
at 0 → further +; live Spark receipt → small +. No replication keeps 66.

### 3. Demo — 55/100 (weight 25 → contributes 13.75)

**Anchors:** J7 5.5/10 (=55), J5 5.0/10 (=50, maps ~12–13/25); J1/J2/J3 all
17/25 (=68); J10 demo-ceiling finding.

**Why 55.** Cut discipline is real (one arc, beats without proof DROPPED,
`docs/jury/DEMO_STORYBOARD_FINAL.md:3-6`; silent 159.33 s jury cut,
`docs/jury/VIDEO_BUILD_V2.md:4-6`; sparse narration, `docs/jury/DEMO_NARRATION.md:6-7`).
But both dedicated Demo lenses bind at ~50–55: breakthrough structurally
delayed past 15 s (beats at 0:32–1:25, :14); no visible motion anywhere
("No sampled IRL frame shows the vacuum moving",
`docs/jury/VIDEO_BUILD_V2.md:71-73`; displacement off-camera,
`docs/jury/VIDEO_IRL_PLAN.md:20-26`) while narration closes "moves real
hardware, provably" (`docs/jury/DEMO_NARRATION.md:28`); silent-only single
video stream, no audio (`docs/jury/VIDEO_BUILD_V2.md:56-57`); watch beat =
stills + receipt, "no camera footage" (:74-75); recording BLOCKED without
new owner authorization (`docs/jury/DEMO_STORYBOARD_FINAL.md:5-6`); no
story-complete 180 s video, Viral BLOCKED
(`docs/jury/BONUS_STRATEGY.md:53-62`). 55 adopts J7 exactly and overrules
the generalists' 68: a tired judge SEES setup first and receipts without
motion.

**Uncertainty: ±10.** The J7 proof clip (continuous timestamped manual
press → visible/audible effect → receipt,
`docs/jury/DEMO_PHYSICAL_RUNBOOK.md:45-48,:93-100`) moves this slice to ~80
even before a recut; cold-open recut alone → ~60. Without footage, 55 is the
ceiling.

### 4. Technical depth — 68/100 (weight 20 → contributes 13.6)

**Anchors:** J1 17/20 (=85), J3 17/20 (=85), J2 15/20 (=75); J6 5.5/10 (=55)
security lens; J8 6.0/10 (=60) systems lens.

**Why 68.** Mechanism design is genuinely deep: closed/signed/replay-
protected relay (`src/fabric/relay.py:16-18,:51-53,:98-129`), vault-only
keys with fail-closed storage (`src/fabric/relay_store.py:1-7,63-80`;
`src/fabric/credential_vault.py:53-54`), dispatch-time grant/fingerprint/
lease/rate checks (`docs/RELAY_SECURITY.md:20-27`), local-exile revocation
(`src/fabric/relay.py:318-325`), deterministic S8 gate
(`src/runtime/intent_effect.py:1-36`), discriminated envelope
(`src/forge/meta_result.py:1-29`), cross-platform green + cleanroom 8/8
(`docs/jury/FRONTIER90_REPORT_2026-11-01.md:9-18`). Caps: F90's 8 modules
software-tested only, hardware pending each (`README.md:66-81`); 6-digit
pairing code falls to offline GPU brute force in minutes yielding the
long-lived key (`docs/KNOWN_LIMITATIONS.md:23`); BridgeWindows v4 plaintext
on LAN carrying arbitrary `pc_job` (:14,:28; `README.md:121`);
`full_control` survives re-pairing
(`docs/jury/ADVERSARIAL_AUDIT_V2.md:82-91`, A1 OPEN); 2→16 amplification
root cause still open (:24); suite-total drift 2055/2082/2083/2096 (J1 W4
citations); much "agentic" surface deterministic
(`docs/jury/VERIFIED_CAPABILITIES.md:71-73`;
`docs/jury/ADVERSARIAL_AUDIT_18.md:52-54`). 68 weights the code-verified
strengths (J1) against the security/systems floors (J6/J8): deep, honest,
and one hardware-validation + one ceremony-hardening pass short of elite.

**Uncertainty: ±7.** One F90 hardware receipt + suite sync → ~75;
`full_control` fix + v5 sealed bridge (or `pc_job` restriction) → ~80
combined (J6's own ladder); PAKE/key-lifetime hardening → ~85+. None landed
keeps 68.

## Weighted total: INTERNAL DIAGNOSTIC ESTIMATE

| Slice | 0–100 | Weight | Contribution |
|---|---|---|---|
| Impact | 55 | × 0.30 | 16.50 |
| Meta-tooling | 66 | × 0.25 | 16.50 |
| Demo | 55 | × 0.25 | 13.75 |
| Technical depth | 68 | × 0.20 | 13.60 |
| **Total** | | | **≈ 60 / 100** |

**INTERNAL DIAGNOSTIC ESTIMATE: ≈ 60/100 (band ~52–70 given slice
uncertainties; weights guide-reported, UNVERIFIED).** NOT an official score.
NOT a win probability. NOT a placement prediction. A strict internal
readout: strong-finalist engineering and honesty with an unclosed physical-
proof gap, a single-session flagship model run, a silent motionless cut, and
open portal/license items.

**What moves the total most (owner-gated, deadline-ordered):**

1. J7 proof clip (manual S5-panel press → visible/audible effect → receipt)
   + cold-open recut: Demo 55→~80, Impact 55→~70; total ≈ 60 → ~70.
2. Hosted-GPU Glimmer replication with receipts (or second composed pair):
   Meta 66→~80; total +3.5 (≈ 60 → ~64 standalone, stacks with #1).
3. Portal checklist closed (OPEN-16..19, revision + license declared, video
   max confirmed) before Nov 4 9 PM ET (`docs/jury/COMPLIANCE_CHECKLIST.md:13`):
   removes disqualification-shaped risk the number cannot price; no slice
   points claimed, but required for any total to matter.
4. `full_control` re-pair fix + one F90 hardware receipt + suite-total sync:
   Tech 68→~78; total +2.

## UNKNOWNs affecting this card (owner verification steps)

| # | UNKNOWN | Step |
|---|---|---|
| U1 | Branch/commit task-stated, git-UNVERIFIED | `git -C E:/OpenBridge-Overnight/worktrees/jury-first-place rev-parse --abbrev-ref HEAD`, `git rev-parse HEAD`, `git status --short` |
| U2 | Weights 30/25/25/20 guide-only | Confirm in portal / accepted Official Rules (`docs/jury/COMPLIANCE_CHECKLIST.md:17,35`) |
| U3 | Video max + bonus names/eligibility | Confirm in portal before final edit (`docs/jury/COMPLIANCE_CHECKLIST.md:36`; `docs/jury/BONUS_STRATEGY.md:5-8`) |
| U4 | Suite total 2055/2082/2083/2096 | Rerun `python -m unittest discover -s tests` at submitted SHA |
| U5 | CI state at submitted SHA | Re-check Actions on submitted SHA |
| U6 | OPEN-16/18/19 (exclusions, disputes, editability) | Accepted rules + portal (`docs/jury/COMPLIANCE_CHECKLIST.md:28-31`) |
| U7 | Submitted-revision license (OPEN-17) | Portal license clause; declare revision license (`docs/jury/SUBMISSION_FIELDS_DRAFT.md:16-19`) |

No finding in this card upgrades any SIMULATED / UNVERIFIED / BLOCKED label
(cloud escalation SIMULATED, paid Meta cloud BLOCKED $0, F90 software-tested,
Glimmer OOM-blocked on author host — per J4–J6 cross-cut, unchanged).
