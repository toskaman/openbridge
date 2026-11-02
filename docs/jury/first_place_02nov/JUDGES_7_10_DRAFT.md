# JUDGES 7–10 — Structured adversarial perspectives (DRAFT, 2026-11-02)

**Label: structured perspectives, NOT real jury votes.** These are four
simulated adversarial lenses (Demo/Storytelling; Skeptical Systems Engineer;
Accessibility/HCD; Grand Final). No score here is an organizer score, a vote,
or a predicted award. All scores are this document's own strict 0–10 lens
scores.

**Worktree as tasked (UNVERIFIED by this review):**
`E:/OpenBridge-Overnight/worktrees/jury-first-place`, branch
`jury/first-place-02nov` @ `origin/main 2351308`. Git commands were out of
scope for this review, so the SHA/branch is task-stated, not independently
confirmed. Verification step: owner runs `git rev-parse HEAD` and
`git status --short` in the worktree and records the output.

**Scoring-basis verification (do not assume weights).** The
Impact-30 / Meta-tooling-25 / Demo-25 / Technical-depth-20 split is
GUIDE-reported only: `docs/jury/COMPLIANCE_CHECKLIST.md:17` marks it
"GUIDE CONFIRMED" from a participant-provided Cerebral Valley Guide §8.
Both public sources fetched 2026-11-02 —
https://dev.meta.ai/events/global-hackathon and
https://cerebralvalley.ai/e/meta-ai-developer-hackathon — state only that
the Indie track is "judged on creativity, technical ambition, and whether
it works," with no percentage rubric found (full fetched text grepped for
`Impact|30%|25%|20%|scor|rubric|criteria`; only track phrases and
application-selection criteria matched). Treat every weight below as
**guide-reported, publicly UNVERIFIED**. Verification step: owner confirms
the judging rubric in the accepted Official Rules / submission portal
before finalizing any score-weighted claim (same step as
`docs/jury/COMPLIANCE_CHECKLIST.md:35`).

**Citation convention.** Every material claim cites `path:line` (repo
paths relative to the worktree root) or `URL + access date`. UNKNOWNs name
the exact verification step. No metric, quote, award, vote, or model
output is fabricated; all figures come from the cited line.

---

## Judge 7 — Demo / Storytelling: "Is the breakthrough clear in 15 s to a stranger?"

**Lens score (strict, own scale): 5.5/10** (guide-reported Demo 25% —
weight publicly UNVERIFIED, see above). **Verdict: NO — not in 15 s.**
The breakthrough is legible in ~60 s to a motivated reader, but the
storyboard's own timing places it at 0:32–1:25
(`docs/jury/DEMO_STORYBOARD_FINAL.md:14`), and the built cut is a silent
159.33 s jury cut (`docs/jury/VIDEO_BUILD_V2.md:4-6`), not a 15-second
cold open. A stranger pressing play sees problem/setup cards first, not
the TV→vacuum moment.

### 3 strengths

1. **One-story arc with cut discipline.** The final storyboard supersedes
   the feature tour with one arc and a cut list: any beat without its
   listed proof is DROPPED, never replaced with mock-ups
   (`docs/jury/DEMO_STORYBOARD_FINAL.md:3-6`, `:58-59`). The S5b
   dispatch-only fallback is pre-scripted (`:60-65`).
2. **Real press footage now exists for the core beat.** The 01-Nov IRL
   plan maps transcript-backed moments on camera: START press framing
   (tx-8abdd1eb window), DOCK press + "done, verified" + activity log
   18:50:28 (tx-63ee07451c4099ce), revoke → NOT PAIRED
   (`docs/jury/VIDEO_IRL_PLAN.md:27-30`; submission draft confirms both
   owner TV presses VERIFIED, `docs/jury/SUBMISSION_FIELDS_DRAFT.md:41-43`).
3. **Sparse narration that leaves room for screens.** ~80 words over
   180 s, one line per beat, with numbers required to match committed
   evidence at record time (`docs/jury/DEMO_NARRATION.md:6-7`, `:27-29`).

### Up to 5 weaknesses (severity + impact)

1. **[HIGH] Breakthrough delayed past 15 s by design.** Beats 0–12
   (problem) and 12–32 (fabric) precede the breakthrough at 0:32
   (`docs/jury/DEMO_STORYBOARD_FINAL.md:12-14`). Impact: the exact
   question asked — 15-second clarity — fails structurally, whatever the
   footage quality.
2. **[HIGH] No visible motion anywhere; the closing line overreaches.**
   "No sampled IRL frame shows the vacuum moving (motion-scan verified)"
   (`docs/jury/VIDEO_BUILD_V2.md:71-73`); the vacuum is stationary in
   every appearance and its displacement happened off-camera
   (`docs/jury/VIDEO_IRL_PLAN.md:20-26`). Impact: narration closes with
   "Meta AI that moves real hardware, provably"
   (`docs/jury/DEMO_NARRATION.md:28`) — a stranger sees dispatch
   receipts, not movement.
3. **[MEDIUM] Silent-only built cut.** The jury cut is 1280x720 silent
   with burned EN subtitles (`docs/jury/VIDEO_BUILD_V2.md:4-6`); ffprobe
   shows ONE stream, video only, no audio track at all (`:56-57`).
   Impact: no voiceover take exists; the narration script
   (`docs/jury/DEMO_NARRATION.md:11-19`) is unrecorded, so emotional
   carry rests entirely on cards and subtitles.
4. **[MEDIUM] Watch chain has no camera footage.** Beat 4 uses committed
   stills + receipt tx-5b326915, labeled "no camera footage"
   (`docs/jury/VIDEO_BUILD_V2.md:74-75`). Impact: the second wow moment
   is a still, weakening the mid-video arc.
5. **[LOW] Replay/UI revision mismatch.** The replay UI predates the
   Ask-hero follow-up and keeps its true source rev (dd669c2) rather
   than current (`docs/jury/VIDEO_BUILD_V2.md:76-77`). Impact: minor
   staleness, honestly labeled — costs polish, not credibility.

### Top rejection reason

A stranger cannot distinguish this from a well-documented remote control
in the first 15 seconds, because the design shows them setup first and
the payoff (dispatch receipts without visible motion) under-delivers the
closing claim.

### Fixes (owner actions only)

1. Cold-open recut: first 10 s = TV panel + manual START press +
   "done, verified" receipt (footage already inventoried,
   `docs/jury/VIDEO_IRL_PLAN.md:43-53`), then title. Keeps total ≤159 s.
2. Downgrade the closing line to what footage shows ("Meta AI that
   drives real hardware, receipted") unless a motion take lands; keep
   the motion-GAP card (`docs/jury/VIDEO_BUILD_V2.md:39-41`).
3. Record the narration voiceover as an alternate audio track (script
   ready, `docs/jury/DEMO_NARRATION.md:11-19`); confirm portal audio
   rules first (video max is portal-UNKNOWN,
   `docs/jury/COMPLIANCE_CHECKLIST.md:36`).

### Proof that would change the score

One continuous timestamped take: owner hand presses TV panel control →
vacuum visibly moves or audibly beeps on camera → receipt + oracle note
appear (the runbook's steps 9–12, `docs/jury/DEMO_PHYSICAL_RUNBOOK.md:45-48`
with the §5 shot list `:93-100`). That single clip moves this lens to
8/10; without it the ceiling is ~6 even with a recut.

---

## Judge 8 — Skeptical Systems Engineer: "Falsify the novelty — is this scripts/integrations/existing automation?"

**Lens score (strict, own scale): 6.0/10** (touches guide-reported
Technical depth 20% + Meta tooling 25% — weights publicly UNVERIFIED).
**Verdict: novelty survives, narrowed.** The falsification campaign below
kills the broad reading ("AI runs the system") but not the narrow one
("Meta inference composes one verified cross-device control surface that
did not exist as an integration"). The irreplicable core rests on few
runs — that is the honest score driver.

### 3 strengths (falsification attempts that FAILED)

1. **The TV panel is model-composed, not a prebuilt integration.**
   Glimmer 30B proposed the panel; 4/4 controls bound, OCR-verified
   render, hold-press dispatched (tx-ab731d7b885b5e1a), revoke→deny
   VERIFIED on real TV + vacuum hardware
   (`docs/jury/VERIFIED_CAPABILITIES.md:16-18`; claim row
   `docs/jury/CLAIM_EVIDENCE_MATRIX.md:58`). A scripts-only replica
   would need the panel authored by hand — the synthesis step is the
   part with no script equivalent.
2. **Runtime is Meta-models-only by enforced mechanism, not policy
   prose.** `src/ai/registry.py:1-8` pins exactly three Meta models and
   two hosts; any other model/endpoint raises `RegistryInvalid`
   (`src/ai/registry.py:21-26`). Static + network-trace verified
   (`docs/jury/CLAIM_EVIDENCE_MATRIX.md:41`).
3. **Independent oracles + refusal channel raise the bar above "demo
   scripts."** The S6 watch→TV chain (owner press, no watch adb,
   MUSIC 23→24 read back via dumpsys + TV log, R1 repeat, revoke
   owner-confirmed) is a genuinely adversarial-grade receipt
   (`docs/jury/CLAIM_EVIDENCE_MATRIX.md:66`;
   `docs/jury/DEMO_PHYSICAL_RUNBOOK.md:75-85`). The S8 gate blocks 6/6
   unsafe substitutions with 0 false positives on 72 Llama rows
   (`docs/jury/JUDGE_SIMULATION_2026-11-01.md:49-52`).

### Up to 5 weaknesses — the falsification battery (severity + impact)

1. **[HIGH] Oct-31 panel presses were ADB-injected; vacuum motion never
   observed; n=1.** Stated in the docs themselves:
   `docs/jury/VERIFIED_CAPABILITIES.md:21-22` and the README hero
   caption (`README.md:16`). The 01-Nov manual START/DOCK presses
   (`docs/jury/SUBMISSION_FIELDS_DRAFT.md:41-43`) close the press gap
   but the motion gap stands (`docs/jury/VIDEO_IRL_PLAN.md:20-26`).
   Impact: a skeptic can fairly say no end-to-end "AI moved matter on
   camera" run exists yet.
2. **[HIGH] The headline benchmark favors the baseline.** ModelStudy48:
   rules intent 36.1% vs Llama 3B 22.2% — "neither arm wins overall"
   (`README.md:43`); registered ablation "no model beat the rules
   (0.833/0.833/0.722)" (`README.md:42`). Impact: invites "why not just
   rules?" — the team publishes the loss honestly, but the optics cost
   is real and self-flagged as HIGH-optics
   (`docs/jury/JUDGE_SIMULATION_2026-11-01.md:48`).
3. **[MEDIUM] Much of the "agentic" surface is deterministic.**
   Orchestration is a deterministic DAG, state-explanation rephrase is
   rules-only, dashboards are store CRUD
   (`docs/jury/VERIFIED_CAPABILITIES.md:71-73`); the earlier audit found
   "rules select predefined ops; Meta models do not yet drive
   end-to-end runs" (`docs/jury/ADVERSARIAL_AUDIT_18.md:52-54`). The
   composer itself frames the model as untrusted proposer with per-step
   refusals (`src/runtime/composer.py:1-16`). Impact: the Forgot-the-AI
   test — remove inference and keep plumbing — leaves a working,
   dumber system, exactly as the README concedes (`README.md:36`).
4. **[MEDIUM] Glimmer runtime evidence is single-session.**
   Glimmer 30B: 7 load attempts, 7 OOM on the 12 GB host since; only
   the 31-Oct AM session stands
   (`docs/jury/JUDGE_SIMULATION_2026-11-01.md:51`;
   `docs/jury/ADVERSARIAL_AUDIT_V2.md:16-23`). Impact: the flagship
   "Meta composes" evidence cannot currently be re-run by anyone on
   equivalent hardware.
5. **[MEDIUM] Frontier-90 breadth is software-tested only.**
   All 8 new capabilities are "Implemented, wired, covered by
   unit/integration tests — hardware validation pending for each"
   (`README.md:68`); transplantation additionally refuses real
   hardware by rule — simulated companions only
   (`src/forge/transplant.py:8`). Impact: a breadth skeptic counts
   eight unvalidated claims; the docs label them correctly, but they
   add surface without weight.

### Top rejection reason

"Impressive deterministic fabric with thin, single-session model calls
on top — the one thing only Meta inference does (panel synthesis) ran
once and can't be re-run on the stated hardware."

### Fixes (owner actions only)

1. Second Glimmer panel run on stronger hardware (hosted GPU rerun is
   the documented acceptance path,
   `docs/jury/ADVERSARIAL_AUDIT_V2.md:20-21`) → kills weakness 4.
2. One Llama-novel-intent highlight reel: Llama is "the only arm that
   resolves novel intents" (`README.md:43`) — exhibit 3 such cases with
   receipts to answer weakness 2 without hiding the aggregate loss.
3. Mark F90 modules in every jury-facing surface as the README does
   ("hardware validation pending", `README.md:68`) — already true;
   do not let any cut imply otherwise.

### Proof that would change the score

A second independent Glimmer-composed control (different device pair,
different panel) with the full install→dispatch→revoke→deny receipt
chain: moves this lens to 8/10 by proving composition generalizes. A
hosted-GPU re-run receipt of the existing panel moves it to 7/10.

---

## Judge 9 — Accessibility / HCD: "Cognitive load, consent visibility, accessibility claim support"

**Lens score (strict, own scale): 5.0/10** (touches guide-reported
Impact 30% — weight publicly UNVERIFIED). **Verdict: consent is
exemplary; accessibility is unclaimed and unevidenced; cognitive load is
high for non-technical users.** The product is safe to operate but
demanding to understand, and no accessibility conformance can be
credited on this record.

### 3 strengths

1. **Consent is visible, per-act, and revocable.** Owner consent per
   privileged act, fingerprint-bound previews, revocation stopping new
   admissions, refusals shown in the timeline
   (`README.md:30`, `README.md:119`); the runbook records approval as
   its own receipted step (`docs/jury/DEMO_PHYSICAL_RUNBOOK.md:42`).
2. **Refusals are first-class outcomes, not silent failures.** Denied
   presses render in the Activity timeline, TDD 3/3
   (`docs/jury/VERIFIED_CAPABILITIES.md:58`;
   `docs/jury/CLAIM_EVIDENCE_MATRIX.md:64`). The VIDEO v2 cut even
   spends proof-seconds on an adverse "lease stale" moment
   (`docs/jury/VIDEO_IRL_PLAN.md:52`).
3. **Honest REAL vs SIMULATED labeling reduces user confusion.**
   Automated demos using fixtures/replays are labeled SIMULATED or
   REPLAY where they appear, never counted as physical proof
   (`README.md:24`); physical acts are labeled non-undoable BEFORE
   approval (`README.md:55`).

### Up to 5 weaknesses (severity + impact)

1. **[HIGH] No accessibility conformance evidence exists.** A
   case-insensitive grep of `docs/jury/*.md|*.json` + `README.md` on
   2026-11-02 for `accessib|WCAG|screen reader|contrast|alt
   text|keyboard|...` returned only video caption/subtitle references
   and one "connection planner + tutorials" note — zero WCAG,
   screen-reader, contrast, keyboard-navigation, or font-size evidence.
   The product UI is English-only by requirement
   (`docs/jury/ADVERSARIAL_AUDIT_18.md:84-92`). Impact: no
   accessibility credit can be claimed; any such claim would be
   fabrication. Verification step for any future claim: named WCAG
   criterion + tool/manual test record + commit.
2. **[HIGH] The built video excludes blind audiences entirely.** Silent
   cut, burned subtitles only, and ffprobe confirms a single video
   stream with no audio track at all
   (`docs/jury/VIDEO_BUILD_V2.md:4-6`, `:56-57`). Impact: deaf viewers
   are served (burned EN subtitles), blind viewers get literally
   nothing — no voiceover, no audio description. The narration script
   exists only on paper (`docs/jury/DEMO_NARRATION.md:11-19`).
3. **[MEDIUM] Standing consent survives re-pairing without a fresh tap.**
   Observed: phone re-pair kept `full_control: true` because the flag
   is a device pref independent of the pairing key
   (`docs/jury/ADVERSARIAL_AUDIT_V2.md:82-91`). Impact: consent
   visibility's one structural hole; mitigated (fresh pairing still
   needs the on-screen code) but undisclosed-to-user state.
   Recommended fix is documented (`:88-89`) as post-submission.
4. **[MEDIUM] High cognitive load: receipts, digests, and tx ids face
   the end user.** Provenance overlays show model id + digest + commit
   SHA + receipt id (`docs/jury/DEMO_NARRATION.md:33-34`); the §5
   runbook is a 16-step procedure (`docs/jury/DEMO_PHYSICAL_RUNBOOK.md:35-52`).
   Impact: a non-technical user must parse developer artifacts to feel
   safe; trust is proven but not legible.
5. **[LOW] Stale pairing codes linger past TTL; voice loop is
   clarification-only with known STT flaws.** Expired codes stay on
   screen and are then refused (`docs/jury/ADVERSARIAL_AUDIT_V2.md:92-96`);
   the voice loop documents imperfect STT and near-silence
   hallucination (`docs/jury/CLAIM_EVIDENCE_MATRIX.md:63`).
   Impact: minor confusion vectors, both honestly documented.

### Top rejection reason

"This team proves safety to engineers but never demonstrates usability
for humans — and the silent-only video means a blind judge cannot
evaluate the demo at all."

### Fixes (owner actions only)

1. Record the narration voiceover as an audio track (script ready) or
   add an audio-description pass — cheapest HIGH-severity fix available.
2. Apply the documented `full_control` reset-on-repair (
   `docs/jury/ADVERSARIAL_AUDIT_V2.md:88-89`) and code-expiry UI clear
   (`:95`) before submission if owner time allows; else keep both
   disclosed.
3. Add one "plain-language receipt" line per approval (what happens /
   how to undo / who to ask) without removing the technical overlay.

### Proof that would change the score

A recorded voiceover/audio-description track plus one observed
first-time-user session (stranger completes Ask→approve→revoke without
help, with consent comprehension checked) moves this lens to 7/10. A
named-criterion accessibility self-check (even partial, honestly
scoped) moves it further.

---

## Judge 10 — Grand Final: all-angles challenge, disqualification risks, memorability verdict

**First-place readiness (strict, own scale): 6.5/10. Verdict: SHORTLIST,
NOT FIRST PLACE as-is — the most honest entry in the room, one
proof-clip away from the win.** Nothing here is disqualifying today, but
three portal-UNKNOWNs must be closed by the owner before submission, and
the demo ceiling (no visible motion) caps the memorability that first
place requires.

### 3 strengths (why this can still win)

1. **The honesty system IS the memorable differentiator.** Published
   losing benchmarks (rules 36.1% vs Llama 22.2%, `README.md:43`),
   single-stream silent video that refuses to fake motion
   (`docs/jury/VIDEO_BUILD_V2.md:39-41`, `:71-73`), adverse lease-stale
   footage kept in the cut (`docs/jury/VIDEO_IRL_PLAN.md:52`), and a
   claim matrix where pending stays pending
   (`docs/jury/CLAIM_EVIDENCE_MATRIX.md:3`). No competitor can attack
   credibility — the entry attacks itself first.
2. **Provenance and eligibility paper trail is unusually complete.**
   Fresh repo with start reference 2026-10-26T16:24:00Z, no backdating
   (`CONTRIBUTIONS.md:1-7`); 542-commit start-date audit with zero
   predating the start (`docs/jury/ADVERSARIAL_AUDIT_18.md:19-28`);
   Meta design/runtime contributions separately receipted
   (`CONTRIBUTIONS.md:11`, `:17`); no award/eligibility claims made
   (`docs/jury/COMPLIANCE_CHECKLIST.md:26`).
3. **Stranger-reproducible safe subset.** Clean-room install checks,
   offline `judge demo` → DEMO_COMPLETE, fixtures and browser smokes
   run without the author's hardware
   (`docs/jury/JURY_START_HERE.md:37-47`; submission draft
   `docs/jury/SUBMISSION_FIELDS_DRAFT.md:33-34`). A judge can verify
   something tonight, not just watch something.

### Up to 5 weaknesses / risks (severity + impact)

1. **[HIGH] License-scope item OPEN-17 must be closed at the submitted
   revision.** Release tag v0.2.0 is MIT; main HEAD is PolyForm Strict
   1.0.0 (owner PR #170, 01-Nov); the draft correctly says to declare
   the submitted revision's license and confirm portal license-scope
   item OPEN-17 (`docs/jury/SUBMISSION_FIELDS_DRAFT.md:16-19`). The
   organizer clarification accepting source-available licenses is
   participant-provided, "not an independently authenticated waiver"
   (`docs/jury/COMPLIANCE_CHECKLIST.md:43-44`). Impact: submit the
   wrong revision or skip the declaration and this becomes an
   eligibility incident. Verification step: owner confirms the portal's
   license clause and submits the declared revision.
2. **[HIGH] Four portal-UNKNOWNs remain owner-gated.** Eligibility
   exclusions (OPEN-16), organizer license scope (OPEN-17),
   disputes/governing law (OPEN-18), submission editability after
   submit (OPEN-19) — none on public pages; owner must confirm in the
   accepted rules + portal (`docs/jury/COMPLIANCE_CHECKLIST.md:28-31`,
   `:35-39`). The 3-minute video requirement itself is GUIDE-reported,
   not publicly verified (`:18` vs this review's 2026-11-02 page
   fetch). Impact: any one of these can convert a strong entry into a
   procedural rejection. Deadline: Nov 4, 9:00 PM ET
   (`docs/jury/COMPLIANCE_CHECKLIST.md:13`).
3. **[MEDIUM] Demo ceiling: verified-dispatch without visible effect.**
   Carried by every prior judge pass (C-1,
   `docs/jury/JUDGE_SIMULATION_2026-11-01.md:74`; residual 3, `:93`;
   FRONTIER90 gap, `docs/jury/FRONTIER90_REPORT_2026-11-01.md:108`).
   Impact: first place usually needs one undeniable "it moved" moment;
   this entry's closest is an oracle row (standby→goto_charge,
   `docs/jury/VIDEO_IRL_PLAN.md:23-24`).
4. **[MEDIUM] Single-hardware, n=1 fragility.** One TV model, one
   vacuum, one watch; key chains run once plus at most one repeat
   (S6 R1, `docs/jury/CLAIM_EVIDENCE_MATRIX.md:66`; S5 "n=1",
   `docs/jury/VERIFIED_CAPABILITIES.md:21-22`). Impact: "does it work
   anywhere but the author's living room?" is the obvious final-round
   question; clean-room + emulator coverage only partly answers it.
5. **[LOW] Bonus-chasing surface is correctly narrow — keep it that
   way.** Creative is honestly skipped (no Muse Image/Wonder runtime
   integration, `docs/jury/BONUS_STRATEGY.md:44-51`); Viral is
   owner-blocked (`:53-62`); award names are provisional third-party
   labels, unconfirmed on official pages (`:5-8`). Impact: low risk
   only while the entry keeps refusing to overclaim — any late
   decorative model call would damage the honesty brand.

### Top rejection reason (the one that kills first place)

"The entry proves dispatch and refuses to prove motion — admirable
honesty, but the trophy goes to the entry whose breakthrough a tired
judge SEES in the first minute."

### Fixes (owner actions only, deadline-ordered)

1. Before Nov 4 9 PM ET: close OPEN-16..19 in the portal, declare the
   submitted revision + license, confirm video max duration, keep the
   submission receipt (`docs/jury/SUBMISSION_FIELDS_DRAFT.md:57-65`).
2. If any device-evening exists: record the Judge-7 proof clip
   (manual press → visible/audible effect → receipt); recut the cold
   open around it.
3. Otherwise: ship the 159 s jury cut as-is with the motion-GAP card
   intact — do not stretch, simulate, or imply motion.

### Proof that would change the score

The Judge-7 clip + closed portal checklist moves Grand Final readiness
to 8.5/10 (genuine first-place contention). Either alone moves it to
7.5/10. As the package stands — honest, reproducible, motionless, with
portal items open — 6.5/10 is the strict ceiling.

---

## Cross-cutting UNKNOWNs (exact verification steps)

| # | UNKNOWN | Exact verification step |
|---|---|---|
| U1 | Organizer judging weights | Owner reads accepted Official Rules / portal rubric; until then weights are guide-reported only (`docs/jury/COMPLIANCE_CHECKLIST.md:17`) |
| U2 | Video requirement + max duration | Owner confirms in portal before final edit (`docs/jury/COMPLIANCE_CHECKLIST.md:36`); built cut is 159.33 s (`docs/jury/VIDEO_BUILD_V2.md:4`) |
| U3 | Portal license acceptance of PolyForm Strict 1.0.0 at HEAD | Owner confirms OPEN-17 and declares submitted revision's license (`docs/jury/SUBMISSION_FIELDS_DRAFT.md:16-19`) |
| U4 | Eligibility exclusions / disputes / editability | Owner confirms OPEN-16/18/19 in accepted rules (`docs/jury/COMPLIANCE_CHECKLIST.md:28-31`) |
| U5 | Bonus award names + criteria | Unannounced; provisional T-P labels only (`docs/jury/BONUS_STRATEGY.md:5-8`); verify in portal post-Nov-10 info |
| U6 | Worktree SHA/branch at review time | Owner records `git rev-parse HEAD` + `git status --short` (git out of scope for this review) |
| U7 | Any accessibility conformance | No evidence on record (see Judge 9 weakness 1); future claims need named criterion + test record |

## Files inspected (read-only) for this review

`docs/jury/JURY_START_HERE.md`, `DEMO_BRIEF.md`,
`DEMO_STORYBOARD_FINAL.md`, `DEMO_NARRATION.md`,
`DEMO_PHYSICAL_RUNBOOK.md`, `VERIFIED_CAPABILITIES.md`,
`COMPLIANCE_CHECKLIST.md`, `CLAIM_EVIDENCE_MATRIX.md`,
`FRONTIER90_REPORT_2026-11-01.md`, `JUDGE_SIMULATION_2026-11-01.md`,
`ADVERSARIAL_AUDIT_18.md`, `ADVERSARIAL_AUDIT_V2.md`,
`SUBMISSION_FIELDS_DRAFT.md`, `VIDEO_BUILD_V2.md`, `VIDEO_IRL_PLAN.md`,
`MEDIA_MANIFEST.md`, `MEDIA_MANIFEST_V2.json`, `BONUS_STRATEGY.md`,
`README.md` (lines 1–119), `CONTRIBUTIONS.md` (lines 1–45),
`src/ai/registry.py` (lines 1–32), `src/runtime/composer.py` (lines
1–60), `src/forge/transplant.py` (lines 1–50); public pages
https://dev.meta.ai/events/global-hackathon and
https://cerebralvalley.ai/e/meta-ai-developer-hackathon (fetched +
full-text grepped 2026-11-02). No existing file was modified; no git,
build, test, install, network-write, or device action was taken.

