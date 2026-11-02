# 17 — Stranger-jury reproducibility audit (first-place track, 02 Nov 2026)

Worktree inspected (read-only): `E:/OpenBridge-Overnight/worktrees/jury-first-place`
(alleged branch `jury/first-place-02nov @ origin/main 2351308` — branch/commit
NOT verified: git commands were forbidden for this audit; see U1).
Auditor role: first-time skeptical judge, limited time, possibly macOS, no project
hardware, no paid Meta key, deep distrust of AI demos. Method: read-only
inspection of the public repo surface only (README, docs, scripts as documented).
No code executed beyond read-only directory listings; no clone, install, build,
test run, model load, or device action performed (all forbidden for this audit).
One read-only web fetch of the public event page was used for scoring verification.

Auditor environment (honesty statement): Windows host that also stores the
worktree (PowerShell; worktree pre-checked-out, NOT a fresh clone). Timings below
are the auditor's own document-navigation times on this worktree, not fresh-clone
reproduction times. Execution-time figures are quoted from repo records with
citations, never measured by the auditor.

Context: Meta Global AI Developer Hackathon 2026, Indie Developer track.
Public sources: https://dev.meta.ai/events/global-hackathon and
https://cerebralvalley.ai/e/meta-ai-developer-hackathon (accessed 2026-11-02
for the event page; sign-up page NOT fetched — see U2).

## 1. Scoring verification (VERIFY, do not assume)

- Claimed participant-guide scoring (Impact 30%, Meta tooling 25%, Demo 25%,
  Technical depth 20%): NOT present on the public event page. Verified by
  read-only fetch of https://dev.meta.ai/events/global-hackathon on 2026-11-02:
  the page states only that the Indie track is "Judged on creativity, technical
  ambition, and whether it works" and lists the two themes (Build for Your World,
  Push the Frontier). Full-page search for `30%|25%|20%|Impact|rubric` returned
  no scoring breakdown. The repo's labeling is CORRECT: COMPLIANCE_CHECKLIST.md
  line 17 marks scoring "GUIDE CONFIRMED" (participant-provided Cerebral Valley
  Guide §8), not publicly confirmed. A stranger judge likewise cannot confirm
  percentages without the portal/guide. No repo dishonesty found here.
- Deadline "Nov 4, 9:00 PM ET": CONFIRMED on the public event page (Key Dates:
  "Nov 4 — Project submissions due by 9:00 PM ET"; "Nov 4 - Nov 8 — Judging").
  Matches `docs/jury/COMPLIANCE_CHECKLIST.md:13`.
- Three-minute video requirement: NOT found on the public event page (no
  duration/requirement text in fetched page). Repo correctly marks it
  "GUIDE CONFIRMED" (`docs/jury/COMPLIANCE_CHECKLIST.md:18`). The storyboard's
  ~180 s assumption (`docs/jury/DEMO_STORYBOARD_FINAL.md:1`) is therefore
  portal-unverified from a stranger's position — owner must confirm (P0-2).

## 2. Timed dry-run (the 8 judge questions)

| # | Question | Time to answer | Verdict | Path taken |
|---|---|---|---|---|
| 1 | Grasp value prop | ~60 s | PASS | `README.md:1-24` (title + "What it is") or `docs/jury/JURY_START_HERE.md:7-17` ("In 30 seconds") |
| 2 | Find most impressive proof | ~3 min | PASS w/ caveats | `README.md:83-101` → `docs/evidence/s5-tv-panel-31oct.md`, `docs/evidence/s5b-safe-seek-31oct.md`, stills in `docs/jury/screens/s5b_*.png` |
| 3 | Understand Meta models' role | ~5 min basic, ~15 min full | PASS w/ caveats | `README.md:34-46`, `docs/jury/VERIFIED_CAPABILITIES.md:61-73`, `src/ai/registry.py:1-31` |
| 4 | Run an offline demo | ~2 min to find; exec NOT attempted | PASS (documented) | `README.md:103-115`, `docs/QUICKSTART.md:1-38`, `src/cli.py:1789-1826` (`judge demo` → `DEMO_COMPLETE`) |
| 5 | Identify real-hardware evidence | ~5 min | PASS | `docs/DEVICE_EVIDENCE.json` (35 rows), `docs/HARDWARE_TEST_MATRIX.md`, `docs/evidence/s4*`, `s5*`, `s6*` |
| 6 | Separate simulated vs real | ~5 min | STRONG PASS | Status vocabulary (`docs/jury/CLAIM_EVIDENCE_MATRIX.md:5-14`, `:69-70` "Never claimed"), SIMULATED/REPLAY labels in README |
| 7 | Failure/safety behavior | ~8 min | PASS | S8 gate + consent + receipts (`README.md:117-127`), `docs/KNOWN_LIMITATIONS.md`, `docs/jury/ADVERSARIAL_AUDIT_V2.md`, refusal timeline |
| 8 | Scope: is vs is-not implemented | ~8 min | PASS | `docs/jury/VERIFIED_CAPABILITIES.md:1-10` status words, `docs/KNOWN_LIMITATIONS.md:31-58` planned catalog, Frontier 90 "software-tested, hw pending" (`README.md:66-81`) |

Total to a defensible first impression: under 10 minutes. Total to a
distrust-calibrated verdict: ~45–60 minutes of doc reading. Both fit a judging
window, provided the judge starts at `docs/jury/JURY_START_HERE.md` (linked from
`README.md:12`).

## 3. Per-question notes (what the stranger actually experiences)

Q1 — Value prop. One sentence lands immediately: disconnected hardware becomes
one permission-aware system; Meta AI composes new cross-device controls
(`README.md:20`, `docs/jury/JURY_START_HERE.md:12-14`). No jargon barrier.

Q2 — Most impressive proof. The TV-vacuum panel chain (Glimmer-generated panel →
install on real TV → hold-press dispatch → receipt → revoke → verified deny) is
front-loaded with its limits in the same breath (`README.md:16`, `:99-101`).
Deeper proof (`docs/evidence/s5-tv-panel-31oct.md:1-50`) shows frozen tasks,
per-attempt ledger with preserved FAILs, and oracle definitions — exactly what a
distrustful judge wants. Caveats: presses ADB-injected, vacuum motion never
observed, n=1 (`docs/jury/VERIFIED_CAPABILITIES.md:21-23`). New 01-Nov manual
stills (`docs/jury/screens/s5c_01nov_manual_*.png`, present on disk) and manual
press receipts (tx-8abdd1eb, tx-63ee07451c4099ce per
`docs/jury/SUBMISSION_FIELDS_DRAFT.md:41-43`) narrow but do not yet close the
motion gap; the jury video itself admits "no sampled IRL frame shows the vacuum
moving" (`docs/jury/VIDEO_BUILD_V2.md:71-73`).

Q3 — Meta models' role. Basic story is crisp: without Meta inference there is no
NL control, no generated panels, no usable explanations (`README.md:36`,
`docs/jury/VERIFIED_CAPABILITIES.md:63-64`). Enforcement is mechanical, not
promised: `src/ai/registry.py:6-8,21-26` fail-closed allowlists three Meta model
ids and two hosts. The hard part for a skimmer: headline benchmarks favor rules
(ModelStudy48 rules 36.1% vs Llama 22.2%, `README.md:43`; ablation
0.833/0.833/0.722, `README.md:42`). The repo publishes the losses and explains
the residual model value (novel-intent coverage, panel synthesis, 56/60 usable
explanations), but a 2-minute judge could misread "models don't help." The S8
gate story (unsafe 6→0 / 2→0, `README.md:43`) rescues the narrative for anyone
who reads one more paragraph.

Q4 — Offline demo without hardware or paid key. Documented path is three commands
(`README.md:107-113`) with stdlib-only runtime (`docs/QUICKSTART.md:3-6`). Paid
cloud is explicitly BLOCKED with $0 spent (`docs/jury/CLAIM_EVIDENCE_MATRIX.md:59`);
local models are free and optional (`docs/QUICKSTART.md:43-52`); Spark answers
only synthetic facts with consent inside a hard budget (`README.md:46`). The
`judge demo` implementation (`src/cli.py:1789-1826`) runs doctor → read-only
discover → capabilities → evidence export/verify, verdict `DEMO_COMPLETE` only
when required checks pass. Repo-recorded cost: 2096-test suite 297.8 s
(`docs/jury/VIDEO_BUILD_V2.md:14-18`); clean-room 8/8 incl. macOS legs (F90
report `docs/jury/FRONTIER90_REPORT_2026-11-01.md:11-18`). Auditor did NOT execute
any of this (forbidden). Friction points: Python 3.14.4 pinned (`.python-version`;
 QUICKSTART covers `python3` naming, `docs/QUICKSTART.md:5-7`), and "offline"
 demo still performs a read-only LAN/bus scan (`src/cli.py:1811-1815`) — harmless
but the word "offline" slightly oversells it (N7).

Q5 — Real-hardware evidence. 35-row registry (`docs/DEVICE_EVIDENCE.json`,
composition 26 REAL + 7 FULL_GUEST_OS + 2 emulator per `README.md:24`), per-row
proof docs (S4/S5/S5b/S6), 37 committed stills in `docs/jury/screens/`
(directory listing observed this session), and a classification manifest
(`docs/jury/MEDIA_MANIFEST_V2.json`) labeling each asset REAL vs EMULATOR.
Second-observer/read-back oracles are named per claim. This is above the bar for
hackathon hardware evidence.

Q6 — Simulated vs real. Strongest area. Consistent vocabulary (REAL_HARDWARE /
SIMULATED / REPLAY / IMPLEMENTED_UNVERIFIED,
`docs/jury/CLAIM_EVIDENCE_MATRIX.md:5-14`), an explicit "Never claimed" list
(`:69-70`), staged-shot disclosures in captions (`README.md:89`, `:125`), and a
policy downgrade rule favoring the conservative status (`:17-20`). A judge can
trust the labels.

Q7 — Failure/safety behavior. Consent-per-privileged-act, typed skills (never
free-form shell), strict pre-dispatch validation, idempotency + crash-safe
journal with honest UNCERTAIN, read-back oracles, signed expiring relay commands,
and revocation semantics are stated up front (`README.md:119`) with refusals
rendered in the timeline rather than hidden (`README.md:123-125`,
`docs/jury/OVERNIGHT_REPORT_31OCT.md` §B per `docs/jury/JURY_START_HERE.md:27`).
Residual risks are disclosed, not footnoted: plaintext-but-authenticated v4
frames (trusted LAN only, v5 design-only), pairing-code offline-brute-force
residual, foreground-only BLE, emulator flake with run links (`README.md:121`,
`docs/KNOWN_LIMITATIONS.md:22-29`). Adversarial coverage is evidenced
(`docs/jury/ADVERSARIAL_AUDIT_V2.md`, `docs/jury/JUDGE_SIMULATION_2026-11-01.md`
with per-finding dispositions). A safety-skeptical judge finds answers fast.

Q8 — Is vs is-not. `docs/jury/VERIFIED_CAPABILITIES.md:7-10` status words +
per-scenario verdicts, the planned-target catalog with a 5-step promotion gate
(`docs/KNOWN_LIMITATIONS.md:35-43`), and Frontier 90 capabilities labeled
"software-tested, hardware validation pending" (`README.md:68`,
`docs/jury/FRONTIER90_REPORT_2026-11-01.md:46-77`) draw the boundary cleanly.
Retro/ports section names PLANNED targets explicitly
(`docs/jury/VERIFIED_CAPABILITIES.md:47-49`). Low overclaim risk.

## 4. Negative findings (ALL preserved, none softened)

N1 (HIGH, credibility): test-count contradiction inside the repo surface.
`README.md:110` says "2096 controlled tests" while `README.md:131` says "2055
tests green locally"; `docs/jury/JURY_START_HERE.md:40` says 2055;
`docs/jury/SUBMISSION_FIELDS_DRAFT.md:55` says 2096/2096. A skeptical judge will
catch this in minutes and it taints every other number. Likely cause is count
growth across commits without a sync pass (F90 report cites 2055 at
`docs/jury/FRONTIER90_REPORT_2026-11-01.md:18`; video build cites 2096 at
`docs/jury/VIDEO_BUILD_V2.md:15`). Fix: single source of truth + sync pass.

N2 (MEDIUM, demo): no physical vacuum-motion footage; S5/S5b presses ADB-injected;
n=1 runs. Fully disclosed (`README.md:99-101`,
`docs/jury/VERIFIED_CAPABILITIES.md:21-23`, `docs/jury/VIDEO_BUILD_V2.md:71-73`),
and the physical runbook to close the gap is owner-gated
(`docs/jury/DEMO_PHYSICAL_RUNBOOK.md:3-10`). Disclosure does not equal proof: a
distrustful judge may still discount the headline demo to "verified dispatch."
The 01-Nov manual-press stills/receipts (`docs/jury/screens/s5c_01nov_manual_*`,
`docs/jury/SUBMISSION_FIELDS_DRAFT.md:41-43`) are progress, not closure.

N3 (MEDIUM, optics): headline model benchmarks lose to rules (ModelStudy48 rules
36.1% vs Llama 22.2%; ablation tie 0.833; Glimmer OOM-blocked, `README.md:42-43`).
Honestly published with the warts, but the "Push the Frontier via Meta models"
story now rests on panel synthesis + novel-intent coverage + explanations rather
than on beating baselines. A skim-reader risk, not a dishonesty finding.

N4 (MEDIUM, licensing friction): HEAD is PolyForm Strict 1.0.0 (source-available,
non-OSI; `README.md:145`), while the v0.2.0 tag is MIT
(`docs/jury/SUBMISSION_FIELDS_DRAFT.md:16-19`). Mitigations exist (scoped jury
evaluation permission `HACKATHON_EVALUATION_PERMISSION.md:5-10`; participant-supplied
organizer clarification that source-available is acceptable,
`docs/jury/COMPLIANCE_CHECKLIST.md:41-43`). But the clarification is explicitly
"not an independently authenticated waiver" (`:43`), and items OPEN-16..19
(eligibility, license scope, disputes, editability) are portal-only
(`:28-31`). A cautious judge must pause here. Owner must declare the submitted
revision's license and confirm OPEN-17 in the portal.

N5 (LOW, macOS): a macOS stranger can install and serve (clean-room macOS legs
green per `docs/jury/FRONTIER90_REPORT_2026-11-01.md:11-18`; macOS GUI first-run
"CI-covered, not hand-tested" per `docs/QUICKSTART.md:3-5`) but realistically
cannot run the Glimmer 30B arm (~18 GB, CUDA pinning notes in
`docs/KNOWN_LIMITATIONS.md:29`, `docs/evidence/s5-tv-panel-31oct.md:22-24`).
Their local Meta experience is Llama 3B only. QUICKSTART correctly marks Glimmer
optional (`docs/QUICKSTART.md:46-48`), so this is a ceiling on reproducibility of
the most impressive inference, not a broken promise.

N6 (LOW, scale): ~30 jury docs plus evidence/benchmark trees is a lot to trust;
`JURY_START_HERE.md` fast-track mitigates it. Link/count-rot risk was addressed
on main@ae1194a (44 links + 8 images validated,
`docs/jury/JUDGE_SIMULATION_2026-11-01.md:76`) but that verification predates this
worktree and cannot be re-confirmed without git (see U1); N1 shows rot already
recurring on counts.

N7 (LOW, wording): `judge demo` is labeled "offline demo" (`README.md:111`,
`docs/QUICKSTART.md:24`) yet performs a live read-only discovery scan
(`src/cli.py:1811-1815`). Harmless (read-only, non-blocking for the verdict at
`src/cli.py:1825`), but "offline" oversells it; "no-hardware demo" would be exact.

N8 (INFO, accepted residues worth one glance): clean-shutdown exits 1 while
passing 8/8 (cosmetic, disclosed, `docs/jury/ADVERSARIAL_AUDIT_V2.md:45-50`); CI
Windows runners are Server SKUs, not consumer Win11 (disclosed, `:37-41`);
clean-room ZIP is rebuilt in-run from checkout, not fetched as a release asset
(`:27-33`) — a judge cannot fetch the identical bytes without checking out the
SHA; 28-Oct 2-taps→16-executions root cause still open (capped + instrumented,
`docs/KNOWN_LIMITATIONS.md:24`).

## 5. Fix-prioritized checklist (submission order)

P0 — before any portal submit (owner):
- [ ] P0-1: Sync all test counts to one verified number (N1). Files: `README.md`
      (lines 110 vs 131), `docs/jury/JURY_START_HERE.md` (line 40),
      `docs/jury/SUBMISSION_FIELDS_DRAFT.md` (line 55). Re-verify by running the
      suite once on the submitted SHA; needs engineering run, not docs-only.
- [ ] P0-2: Confirm in the portal: video requirement + max duration, scoring
      weights, bonus names/eligibility, OPEN-16..19 (per
      `docs/jury/COMPLIANCE_CHECKLIST.md:33-39` and
      `docs/jury/SUBMISSION_FIELDS_DRAFT.md:57-65`). Nothing in §1 above replaces
      this step.
- [ ] P0-3: Declare the submitted revision and its license (v0.2.0 MIT tag vs
      PolyForm HEAD — `docs/jury/SUBMISSION_FIELDS_DRAFT.md:16-19`); confirm
      OPEN-17 license scope; keep `HACKATHON_EVALUATION_PERMISSION.md` attached.

P1 — biggest jury-trust return, small cost:
- [ ] P1-1: If the owner-gated S5 manual-press + motion run lands, update the
      three canonical limit sentences (`README.md:16`, `README.md:99-101`,
      `docs/jury/VERIFIED_CAPABILITIES.md:21-23`) and the video close card
      (`docs/jury/VIDEO_BUILD_V2.md:39-41`) the same day. Needs owner +
      engineering coordination; auditor did NOT run interference-prone flows.
- [ ] P1-2: Add a 10-line "stranger script" to `docs/jury/JURY_START_HERE.md`
      with exact expected outputs (`DEMO_COMPLETE`, suite count, server URL) so
      a judge knows success when they see it. Docs-only.
- [ ] P1-3: Rename "offline demo" to "no-hardware demo" in `README.md:111` and
      `docs/QUICKSTART.md:24` (N7). Docs-only.

P2 — polish if time remains:
- [ ] P2-1: macOS-first-run note (python.org 3.14 installer, `python3` spelling,
      Llama-3B-only expectation per N5) in `docs/QUICKSTART.md`. Docs-only.
- [ ] P2-2: Attach the clean-room ZIP as a release asset with SHA (per
      `docs/jury/ADVERSARIAL_AUDIT_V2.md:27-33`). Needs engineering/release step.
- [ ] P2-3: Re-run the 44-link/8-image validation on the submitted SHA (N6).
      Needs engineering run.

## 6. Unresolved / UNKNOWN (with exact verification step)

- U1: Worktree branch/commit (`jury/first-place-02nov @ origin/main 2351308`)
  UNVERIFIED — git commands forbidden for this audit. Verify with:
  `git -C E:/OpenBridge-Overnight/worktrees/jury-first-place status -sb` and
  `git rev-parse HEAD` (owner/engineering, not the auditor).
- U2: Sign-up page (https://cerebralvalley.ai/e/meta-ai-developer-hackathon)
  rules content UNKNOWN — not fetched. Verify by reading the official rules in
  the portal; do not rely on the T-P summary rows in
  `docs/jury/COMPLIANCE_CHECKLIST.md:24,29-30`.
- U3: Actual execution of `judge demo`, the test suite, and the server on a
  stranger machine UNKNOWN — running them was forbidden. Verify with a fresh
  clone + `docs/QUICKSTART.md` on macOS and Windows (engineering-owned;
  clean-room CI legs are the current proxy evidence).
- U4: Final submitted video bytes UNKNOWN — the v2 jury cut
  (`docs/jury/VIDEO_BUILD_V2.md`) lives outside the repo
  (`E:\OpenBridge-Overnight\frontier-final\...`, not inspected; video artifacts
  out of scope) and portal upload is owner-only. Verify in the portal after
  owner upload.
- U5: `docs/showcase/index.html` offline behavior as CLAIMED
  (`docs/jury/BONUS_STRATEGY.md:64-68`) — existence verified (file present),
  rendering/interactivity NOT inspected. Verify by opening from a fresh clone
  with network disabled.

## 7. Engineering-coordination notes (not attempted)

Interference-prone or forbidden flows the auditor deliberately did not touch:
physical S5/S6 runs (owner-gated, `docs/jury/DEMO_PHYSICAL_RUNBOOK.md:3-5`),
test-suite execution, server startup, model pulls/loads, preflight probes,
portal submission, and any file modification outside this new audit file. P0-1,
P1-1, P2-2, P2-3, U1, U3 require owner/engineering hands.

## 8. Bottom line for first place

A stranger judge reaches a *positive, evidence-backed first impression in under
10 minutes* and can calibrate every headline claim to its proof within an hour —
the claim↔evidence discipline (matrix, registries, frozen oracles, published
losses, "Never claimed" list) is the submission's strongest jury asset and
directly serves Impact scrutiny, the Demo criterion, and Technical depth. The
credible threats to first place are N1 (self-contradicting test counts — fixable
in an hour), N2 (no motion footage — only partially fixable before the deadline),
and N4 (license/portal confirmations — owner-gated). Nothing found suggests
fabrication; every material limit the auditor probed was already disclosed at or
near the claim site. Fix P0, land P1-1 if the hardware cooperates, submit.
