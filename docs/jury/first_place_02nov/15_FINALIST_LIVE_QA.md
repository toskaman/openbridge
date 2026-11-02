# 15 — Finalist live Q&A (toughest questions, evidence-backed answers, traps)

How to use this sheet: read the **Answer** aloud, cite the **Evidence** if
pressed, and never say the **Trap**. Every answer fits in 45 seconds. Limits
are stated before the judge finds them — that is the strategy, not modesty.

## Q1. "The vacuum never moves on camera. Did anything actually happen?"

**Answer.** "Yes — dispatch, not motion. On 31 October the Glimmer panel
installed on the real TV, 4 of 4 buttons bound, hold-press dispatched with
receipt, and revoke-to-deny verified. On 1 November the owner pressed START
and DOCK on camera with receipts `tx-8abdd1eb` and `tx-63ee07451c4099ce`, and
the independent oracle read standby-to-goto_charge. What we never captured is
visible motion — no sampled frame shows it — so we claim verified dispatch
plus oracle, never motion."

**Evidence.** `docs/jury/VERIFIED_CAPABILITIES.md:16-23`;
`docs/jury/VIDEO_IRL_PLAN.md:20-30`; `docs/jury/VIDEO_BUILD_V2.md:71-73`.

**Trap to avoid.** Never say "the vacuum moved" or "motion verified." Never
speculate the vacuum "must have moved" off-camera — displacement across rushes
is repositioned, cause unclaimable (`docs/jury/VIDEO_IRL_PLAN.md:20-24`).

## Q2. "The 31-Oct presses were ADB-injected. Isn't that faked?"

**Answer.** "No — injected means the press event traveled via ADB instead of a
finger, through the identical product pipeline: same panel, same relay, same
validator, same receipt, same revoke. It's labeled on every record. The manual
press is the disclosed gap, scripted in the runbook and partly closed by the
1-Nov on-camera START/DOCK framings."

**Evidence.** `README.md:16,99`; `docs/jury/JURY_START_HERE.md:30-33`;
`docs/jury/DEMO_PHYSICAL_RUNBOOK.md:35-52`.

**Trap to avoid.** Never say "it's the same as a manual press" without the
qualifier — the pipeline is identical, the press origin differs, and the
record labels it.

## Q3. "n=1 on everything. Why should I believe it's robust?"

**Answer.** "Fair — S5 is n=1 and labeled as such. Against that: S6 has an
independent repeat, R1 22→23 plus R4 23→24; the BLE handover, crash drill 5/5,
and idempotency suite are multi-run; and the software suite is 2096 green on
v0.2.0. We published the n=1 runs as n=1 instead of inflating them."

**Evidence.** `docs/jury/VERIFIED_CAPABILITIES.md:21-23` (n=1);
`docs/evidence/s6-watch-tv-volume-01nov.md:15-25,40ff` (R1+R4);
`docs/jury/SUBMISSION_FIELDS_DRAFT.md:53-55` (2096).

**Trap to avoid.** Never upgrade "R1 + R4" into "fully replicated" — two runs
is a repeat, not a study.

## Q4. "Your own S6 verdict file says FAIL. Explain."

**Answer.** "It does, and we disclose it. The press/dispatch/read-back chain
passed — one EXECUTED, TV 23→24 read back. The scripted post-revoke re-press
step then found an empty history because revoke had cleared the watch, so the
vehicle recorded FAIL on that step. Denial held by absence, human-accepted. The
press claim and the denial qualifier are stated separately, exactly as the file
has it."

**Evidence.** `docs/evidence/s6-watch-tv-volume-01nov.md:26-38`;
`docs/jury/JURY_START_HERE.md:67` (denial-by-absence).

**Trap to avoid.** Never say "S6 fully passed." Say "passing chain, qualified
denial." Never hide the outcome-vs-state vehicle mismatch (lines 34–38).

## Q5. "Rules beat your models. Why is Meta AI even here?"

**Answer.** "Because the headline is honest and the contribution is real.
ModelStudy48: rules intent 36.1%, Llama 22.2% — we published the loss. But
rules win on constrained phrasing; only Llama resolves novel intents, only
Glimmer synthesizes the TV panels, and without Meta inference nothing
understands requests, composes controls, or explains devices. Rules are the
floor; Meta is the capability."

**Evidence.** `README.md:42-43`; `docs/jury/JUDGE_SIMULATION_2026-11-01.md:48`;
`docs/jury/JURY_START_HERE.md:14-16`; `docs/jury/VERIFIED_CAPABILITIES.md:63-73`.

**Trap to avoid.** Never claim model superiority on any benchmark. Never hide
that Llama never refuses and never clarifies pre-gate (6 wrong-but-executable
substitutions) — the S8 gate fixes it, 6/6 blocked.

## Q6. "Glimmer OOM'd 7 times. Does Glimmer actually work?"

**Answer.** "Glimmer works; our 12 GB host can't always load it. The 30B panel
synthesis evidence stands on its verified run — installed, dispatched,
receipted, revoked. The 7 OOMs are environmental, disclosed, and never
presented as quality data. Llama arms ran, so genuine Meta inference holds on
Llama plus the verified Glimmer run."

**Evidence.** `docs/jury/JUDGE_SIMULATION_2026-11-01.md:51`;
`docs/jury/ADVERSARIAL_AUDIT_V2.md:16-23`; `src/ai/glimmer.py:4-6`.

**Trap to avoid.** Never present OOM as a model-quality finding, and never
promise a hosted-GPU rerun as done — it's owner-gated (Kaggle/Colab).

## Q7. "Your S8 safety set is 24 cases on one host. That's tiny."

**Answer.** "Agreed — indicative, not statistical. It's frozen and registered
so it can't silently drift, it blocks 6/6 unsafe with zero false positives on
72 Llama rows, and the frozen 24 went unsafe 2→0. Small and honest beats large
and cherry-picked; the registration is the anti-gaming mechanism."

**Evidence.** `docs/jury/JUDGE_SIMULATION_2026-11-01.md:49-53`.

**Trap to avoid.** Never extrapolate "2→0" into a general safety rate. Never
offer the rescore exit code without the analysis on record.

## Q8. "`full_control` survives re-pairing. Is consent broken?"

**Answer.** "It's a real medium finding with a real mitigation. The flag is a
device pref independent of the pairing key, so a re-pair keeps it. Pairing
still requires the on-screen code — possession — so no remote attacker
benefits. The fix, clearing the flag on every fresh pairing, is specified and
queued post-submission; the limitation is disclosed on the record."

**Evidence.** `docs/jury/ADVERSARIAL_AUDIT_V2.md:82-91`;
`docs/jury/JUDGE_SIMULATION_2026-11-01.md:26` (A-6 OPEN).

**Trap to avoid.** Never say "consent is unaffected" — standing consent
persisting across re-pairing IS the finding. Never promise the fix as landed.

## Q9. "PolyForm Strict? Can judges even run this?"

**Answer.** "Yes. v0.2.0 tag `dd669c2` is MIT; main HEAD is PolyForm Strict
1.0.0 with a scoped evaluation permission for judges. The organizers'
participant-supplied clarification accepts public source-available licenses if
judges can access and run the submission. The judge path — clone, tests,
offline demo, loopback server — is executable today."

**Evidence.** `docs/jury/SUBMISSION_FIELDS_DRAFT.md:16-19`;
`docs/jury/COMPLIANCE_CHECKLIST.md:37,41-44`;
`docs/jury/JURY_START_HERE.md:37-43`.

**Trap to avoid.** Never give legal advice or claim the license question is
organizer-confirmed — it's participant-provided guidance, and portal item
OPEN-17 stays open until the owner confirms it.

## Q10. "How much of this predates the hackathon?"

**Answer.** "Nothing submitted. The repo was initialized 26 Oct 2026 after the
start signal; a full-history audit found all 542 commits and 802 ever-added
files at or after the start reference, first commit `19d7992`. The owner's old
private `agent.exe` prototype was never committed here — judged agent work is
the v4 rewrite from 29 Oct — and it's disclosed once for provenance."

**Evidence.** `CONTRIBUTIONS.md:3,50,52-53`;
`docs/jury/COMPLIANCE_CHECKLIST.md:25` (no rewrite).

**Trap to avoid.** Never say "100% written during the event" without the
build-time-assistance disclosure — Codex/agentic help, Spark design, Wonder
CSS are all disclosed with receipts (`CONTRIBUTIONS.md:7,11,45-47`).

## Q11. "Frontier 90's 8 modules have no hardware validation. Vapor?"

**Answer.** "Software-real, hardware-pending — labeled exactly that. All 8 are
implemented, CLI- and API-wired, and unit/integration covered; none has a
hardware receipt, and the README claims CLI+API only. They ship as tested
software with a named 5-step promotion pipeline, not as device proofs."

**Evidence.** `README.md:66-81`;
`docs/jury/JUDGE_SIMULATION_2026-11-01.md:26,36-37`;
`docs/jury/VERIFIED_CAPABILITIES.md:75-80`.

**Trap to avoid.** Never demo an F90 module on hardware language ("drives,"
"controls") — say "composes," "proposes," "routes," and name the test file.

## Q12. "35 rows — but how many are real physical devices?"

**Answer.** "26 real-hardware records, 7 full-guest VMs, 2 official emulators —
records, not 35 unique physical capabilities, and the README says so. VMs and
emulators are never counted as physical; the audit reconciled 35 = 26+7+2
everywhere with no simulation upgraded."

**Evidence.** `README.md:24`; `docs/jury/VERIFIED_CAPABILITIES.md:4-5`;
`docs/jury/FRONTIER90_REPORT_2026-11-01.md:92-94`.

**Trap to avoid.** Never say "35 devices" or "35 capabilities." Say "35
evidence rows" with the split.

## Q13. "Did Muse Spark do anything real, or is it a receipt?"

**Answer.** "Spark's runtime role is narrow and receipted: one live call on
synthetic facts, plus build-time design. Paid cloud end-to-end is BLOCKED —
no key, no spend order, $0 spent, with the preflight and budget guard
unit-tested. We claim the receipt, not a cloud pipeline."

**Evidence.** `docs/jury/CLAIM_EVIDENCE_MATRIX.md:33,59`;
`CONTRIBUTIONS.md:11,17`.

**Trap to avoid.** Never imply a Spark-powered live cloud path in the demo.
The demo's intelligence is local Llama + Glimmer.

## Q14. "The S5b beep — did the vacuum actually beep?"

**Answer.** "Unproven. The T2 FIND dispatched with receipt `tx-4a96f8f6`, the
15-poll oracle held stable, and revoke-plus-deny verified — but the beep
itself was never machine-proven, and the press was ADB-injected. We claim the
chain, not the sound. A room microphone plus an owner manual press closes it."

**Evidence.** `docs/jury/JURY_START_HERE.md:64`;
`docs/jury/CLAIM_EVIDENCE_MATRIX.md:61`;
`docs/jury/ADVERSARIAL_AUDIT_V2.md:112-118`.

**Trap to avoid.** Never say "find-me verified" without "dispatch verified,
beep unproven."

## Q15. "2055 or 2096 tests — which is it?"

**Answer.** "Both, on different revisions: 2055 green on the F90 tree, 2096
green on v0.2.0 `dd669c2` with verify + clean-room + Android 5/5 green. Quote
the count with its SHA and they reconcile; quote it bare and it looks like an
error."

**Evidence.** `docs/jury/FRONTIER90_REPORT_2026-11-01.md:18`;
`docs/jury/SUBMISSION_FIELDS_DRAFT.md:53-55`;
`docs/jury/VIDEO_BUILD_V2.md:15-16`.

**Trap to avoid.** Never give a bare suite number. The judge-simulation caught
stale totals once (`docs/jury/JUDGE_SIMULATION_2026-11-01.md:76`) — don't
recreate the finding live.

## Universal traps (all questions)

- Never fabricate metrics, quotes, awards, votes, or model outputs. UNKNOWN +
verification step beats a confident guess.
- Never upgrade a label: SIMULATED stays SIMULATED, EMULATOR stays EMULATOR,
EXECUTED_UNVERIFIED stays unverified, DISPATCH ONLY stays dispatch-only.
- Never promise bonus eligibility — names and criteria are organizer-determined
(`docs/jury/BONUS_STRATEGY.md:3-8`); Creative honestly skipped, Viral
owner-gated.
- Never submit, publish, or post anything — submission control stays with the
owner (`docs/jury/COMPLIANCE_CHECKLIST.md:27`).
