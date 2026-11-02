# 13 — Jury pitch package (first-place bid, 02 Nov 2026)

Branch: `jury/first-place-02nov` @ origin/main 2351308. Read-only worktree; this file is new.
Contest: Meta Global AI Developer Hackathon 2026, Indie Developer track.
Track judging (public pages): "creativity, technical ambition, and whether it works"
([event page](https://dev.meta.ai/events/global-hackathon), accessed 2026-11-02;
[sign-up page](https://cerebralvalley.ai/e/meta-ai-developer-hackathon), accessed 2026-11-02).
Deadline Nov 4, 9:00 PM ET (both pages, Key Dates, accessed 2026-11-02).
Scoring percentages (Impact 30 / Meta tooling 25 / Demo 25 / Technical depth 20):
NOT published on either public page (verified 2026-11-02) — participant-provided
Cerebral Valley Guide only, per `docs/jury/COMPLIANCE_CHECKLIST.md:17` (row 5,
GUIDE CONFIRMED). Treat percentages as GUIDE-ONLY, not organizer-confirmed.
Primary theme: Push the Frontier. Secondary: Build for Your World
(`docs/jury/SUBMISSION_FIELDS_DRAFT.md:12-13`).

Spine for every pitch below:
PROBLEM > IMPOSSIBLE-LOOKING REQUEST > META CONTRIBUTION >
VERIFIED PHYSICAL ACTION > SAFETY/CONSENT > GENERALIZED CAPABILITY > REAL-WORLD VALUE.

Numbers rule: suite count is revision-bound. 2096/2096 on v0.2.0 `dd669c2`
(`docs/jury/SUBMISSION_FIELDS_DRAFT.md:53-55`, `docs/jury/VIDEO_BUILD_V2.md:15-16`);
2055/2055 on the earlier F90 tree (`docs/jury/FRONTIER90_REPORT_2026-11-01.md:18`,
`docs/jury/JURY_START_HERE.md:40`). Never quote one number without its revision.

## 10-second hook (say verbatim, ~25 words)

"I asked my TV to control my robot vacuum. Meta AI built the panel on the spot —
installed, pressed, receipted, revoked — on real hardware, 31 October."

Grounding: S5 chain `docs/evidence/s5-tv-panel-31oct.md:1-12`;
limits (ADB-injected press, docked, motion unobserved) `README.md:16`,
`docs/jury/VERIFIED_CAPABILITIES.md:21-23`.

## 30-second elevator (say verbatim, ~75 words)

"Our devices were never designed to work together. OpenBridge discovers them,
proves every capability before using it, and lets local Meta models compose new
cross-device controls — a TV panel driving a robot vacuum — through strict
validation, your approval, and independent read-back. Dispatch plus revocation
are verified on real hardware; the full story with a manual press and observed
motion is scripted and owner-gated, not yet run."

Grounding: 30s source `docs/jury/JURY_START_HERE.md:9-17`;
S5 status "IMPLEMENTED, NOT YET FULLY VALIDATED"
`docs/jury/VERIFIED_CAPABILITIES.md:13-14`; runbook owner-gating
`docs/jury/DEMO_PHYSICAL_RUNBOOK.md:3-5`.

## 60-second technical pitch (say verbatim, ~150 words)

"OpenBridge is a permission-aware device fabric. Deterministic discovery —
mDNS, SSDP, ADB, Freebox, BLE via relays — builds one graph with strong-ID
merge and per-link grants. You ask in plain language. A local Meta model —
Llama 3.2 3B for plans, Muse Glimmer 30B for control panels — proposes a
typed control or plan. It cannot execute: a fail-closed registry admits only
pinned Meta models, a deterministic validator checks every target, command,
and parameter, and a gate returns allow-with-consent or deny. You approve a
fingerprint-bound preview; the command travels a signed, expiring,
replay-protected channel; an independent oracle reads the result back; you get
a receipt; revocation verifiably stops the next press. Proven on 31 October:
Glimmer panel on a real TV, 4 of 4 buttons bound, hold-press dispatched
`tx-ab731d7b885b5e1a`, revoke-to-deny verified. Llama planned the quiet-mode
pair — TV volume 22 to 21 plus vacuum dock — both read back. Thirty-five
evidence rows: 26 real hardware, 7 full-guest VMs, 2 official emulators."

Grounding, in order: discovery+graph `docs/jury/CLAIM_EVIDENCE_MATRIX.md:24-25`;
models `src/ai/local_meta.py:13-15`, `src/ai/glimmer.py:4-6`;
registry `src/ai/registry.py:6-31`; gate `src/core/gate.py:1-23`;
proposal/refusal envelopes `src/forge/meta_result.py:1-29`;
S5 `docs/jury/JURY_START_HERE.md:63`; S4 `docs/jury/JURY_START_HERE.md:65`;
35 rows `docs/jury/VERIFIED_CAPABILITIES.md:4-5`.

## 3-minute narration script (180 s, follows the storyboard beats)

Keep the committed narration where it exists
(`docs/jury/DEMO_NARRATION.md:11-19`) and extend only with verified deltas
(01-Nov manual chain, motion gap). Sparse delivery, ~80 words spoken; screens
carry the proof. If a beat's proof is missing on the day, drop the beat per
the cut list (`docs/jury/DEMO_STORYBOARD_FINAL.md:58-65`) — never voice over
a claim the footage doesn't show.

| Time | Say (verbatim) | Show |
|---|---|---|
| 0:00–0:12 | "Our homes are full of devices that were never designed to work together." | `5 islands: PC, phone, TV, watch, vacuum` over real discovery stills |
| 0:12–0:32 | "OpenBridge discovers them and proves every capability before using it." | `Discover my environment` → topology with evidence chips (REAL_HARDWARE receipts) |
| 0:32–1:25 | "Ask in plain language — Meta AI composes new controls, and the TV obeys." | Request → Glimmer proposal → VALID → panel on real TV → press → dispatch receipt `tx-8abdd1eb` / `tx-63ee07451c4099ce` → oracle standby-to-goto_charge. On-screen label: DISPATCH VERIFIED + oracle. Motion: NOT shown (see gap note) |
| 1:25–1:52 | "Even the watch on your wrist can drive another machine — with your consent." | Watch QUICK CONTROLS stills + receipt `tx-5b326915`, TV 23→24 read-back. Label: no camera footage (`docs/jury/VIDEO_BUILD_V2.md:74-75`) |
| 1:52–2:20 | "Nothing runs without approval, and every refusal is shown, not hidden." | Approval → receipt → revoke → NOT PAIRED / DENIED (`docs/jury/screens/refusal_channel.png`; IRL revoke EDL-8) |
| 2:20–2:40 | "Local Meta models, a crash-proof ledger, and labels you can trust." | Scorecard still: S8 unsafe 4→0 on 48 held-out ($0 local), rules-vs-Llama loss published, F90 1128 ops green, Glimmer OOM disclosed (`docs/jury/VIDEO_BUILD_V2.md:34-38`) |
| 2:40–3:00 | "OpenBridge — Meta AI that moves real hardware, provably." | Close card: 3 proof rows + motion GAP row + repo link (`docs/jury/VIDEO_BUILD_V2.md:39-41`) |

Motion-gap note (say only if asked, show always on close card):
"No sampled camera frame shows the vacuum moving; the oracle proves the drive
command, not visible motion" (`docs/jury/VIDEO_IRL_PLAN.md:20-26`,
`docs/jury/VIDEO_BUILD_V2.md:71-73`). Recorded as missing, never faked.

## 1-page executive overview (hand this to a non-technical judge)

**Problem.** Five devices, five islands: PC, phone, TV, watch, vacuum. No shared
control plane, no proof anything worked, no way to revoke it.

**Impossible-looking request.** "Create a control panel on my TV so I can
operate my robot vacuum." No such integration exists. Nothing prebuilt to pick.

**Meta contribution.** Local Muse Glimmer 30B synthesizes the panel from
verified capabilities; local Llama 3.2 3B plans multi-step routines. Without
Meta inference there is no plain-language control, no generated panels, no
usable explanations — only static plumbing
(`docs/jury/JURY_START_HERE.md:14-16`).

**Verified physical action.** 31 Oct, real TV + real vacuum: panel installed,
4/4 controls bound, OCR-verified render, hold-press dispatched, revoke-to-deny
verified (`docs/jury/VERIFIED_CAPABILITIES.md:16-18`, row 28). Quiet-mode pair:
TV 22→21 + vacuum dock, both read back (row 27). Watch chain: owner press on
Watch7 → TV MUSIC 23→24, read back, repeat R1 22→23 (row 34,
`docs/evidence/s6-watch-tv-volume-01nov.md:15-25`).

**Safety/consent.** Meta proposes; deterministic gates dispose. Fingerprint-bound
preview, explicit approval, signed expiring channel, independent read-back,
receipt, revocation. Refusals render in the timeline (TDD 3/3). Physical acts
are labeled non-undoable *before* approval (`docs/jury/VERIFIED_CAPABILITIES.md:53-59`).

**Generalized capability.** Same pipeline composes any control for any verified
capability: BLE relays with proven TV-to-phone handover (rows 25/29), 2nd-PC
jobs, Freebox inventory, legacy VMs, AVD, ESP32-QEMU
(`docs/jury/JURY_START_HERE.md:25-28`).

**Real-world value.** One permission-aware system from hardware you already own:
new controls composed on demand instead of bought as integrations, every action
proven and revocable. Indie-built, reproducible by a stranger: clone, 2096
tests, offline demo → DEMO_COMPLETE, loopback server
(`docs/jury/JURY_START_HERE.md:37-43`, revision-bound counts per Numbers rule).

**Honest limits (same page, same font).** S5/S5b presses ADB-injected; vacuum
motion never observed; S6 render owner-confirmed without watch screenshots;
F90's 8 new modules software-tested, hardware validation pending
(`docs/jury/JUDGE_SIMULATION_2026-11-01.md:36-37`).

## 1-page Meta architecture explainer (hand this to a technical judge)

**Runtime is Meta-only, enforced in code, not policy.**
`src/ai/registry.py:6-8` pins exactly three models
(`muse-spark-1.3`, `llama3.2:3b-instruct-q4_K_M`, `muse-glimmer:30b-q4_K_M`)
and two hosts (`api.meta.ai`, `127.0.0.1`); anything else raises
`RegistryInvalid` (`src/ai/registry.py:15-31`). Static + network-trace verified
(`docs/jury/CLAIM_EVIDENCE_MATRIX.md:41`).

**Local tiers (no cloud fallback).** Llama 3.2 3B on CPU `:11437`, digest-pinned
(`src/ai/local_meta.py:13-15) — NL→plan routing, capability selection.
Muse Glimmer 30B-Q4 on `:11438`, digest pinned to the official registry
manifest (`src/ai/glimmer.py:4-6`; `docs/jury/BONUS_STRATEGY.md:31-33`) —
structured TV panel synthesis. Cloud Spark answers synthetic facts only, with
explicit consent, inside a hard budget; paid end-to-end is BLOCKED ($0 spent)
(`docs/jury/CLAIM_EVIDENCE_MATRIX.md:59`).

**The model proposes; deterministic code disposes.** Every reply is exactly one
of Proposal / Clarification / Refusal (`src/forge/meta_result.py:1-29`);
payload smuggling is rejected whole; legacy spellings canonicalized. The gate
(`src/core/gate.py:7-23`) returns NO_ACTION, DENY, or REVIEW_REQUIRED — never
silent execution. S8 intent/effect gate blocks 6/6 unsafe substitutions with 0
false positives on 72 Llama rows; frozen 24-case set unsafe 2→0
(`docs/jury/JUDGE_SIMULATION_2026-11-01.md:49-53`).

**Receipted provenance.** Every Meta call records model id, digest, tokens, cost
(`README.md:46`). IRL beats carry `model: muse-glimmer:30b-q4_K_M · digest
de878ce3… · commit <SHA> · receipt <id>` (`docs/jury/DEMO_NARRATION.md:33`).

**Measured, not claimed.** Advisor explanations 56/60 usable (Glimmer, synthetic
eval with misses published); narrow agent benchmark rules 90.0% / Glimmer 86.7% /
Llama 53.3%, all unsafe refused (`README.md:40-41`). Losses published too:
registered ablation no model beat the rules; ModelStudy48 rules intent 36.1% vs
Llama 22.2% (`README.md:42-43`, `docs/jury/JUDGE_SIMULATION_2026-11-01.md:48`).
Glimmer 30B never completed an NL inference on the 12 GB host (7 OOMs,
environmental, disclosed) (`docs/jury/JUDGE_SIMULATION_2026-11-01.md:51`).

**Build-time vs runtime, disclosed separately.** Spark 1.3 visual direction
(26 Oct) and Wonder 1.0 theme CSS (27 Oct) are build-time design with retained
receipts — never presented as runtime use
(`CONTRIBUTIONS.md:11`, `CONTRIBUTIONS.md:45-47`;
`docs/jury/VERIFIED_CAPABILITIES.md:71-73`).

## Demo FAQ (8 answers, each under 60 words)

1. **Does it really work?** Yes on the receipted chains: S5 panel install +
dispatch + revoke→deny (row 28); S4 quiet pair with read-back (row 27); S6
watch→TV 23→24 plus R1 repeat (row 34); BLE handover (rows 25/29). Motion and
manual press are the disclosed gaps.
2. **What did Meta AI actually do?** Glimmer synthesized the TV panels; Llama
planned the quiet-mode pair and routes NL requests. Rules alone understand
nothing and compose nothing (`docs/jury/JURY_START_HERE.md:14-16`).
3. **Can I run it?** Yes: clone, `python -m unittest discover -s tests`
(revision-bound count), `python -m src.cli judge demo` → DEMO_COMPLETE,
`python -m src.server` → 127.0.0.1:18765
(`docs/jury/JURY_START_HERE.md:37-43`).
4. **Is the video real?** v2 is 159.33 s of real logs, real replay (rev-labeled
`dd669c2`), real IRL rushes, committed stills — silent, hashed, scene-mapped
(`docs/jury/VIDEO_BUILD_V2.md:3-7,54-67`). Beat 3 is verified-dispatch, not motion.
5. **What happens when it fails?** Refusals render in the timeline (TDD 3/3);
lease-stale and revoke-to-NOT-PAIRED are shown on camera (EDL 7–8); crash drill
5/5; idempotency answers UNCERTAIN instead of re-executing.
6. **Why should I trust the labels?** REAL vs SIMULATED vs EMULATOR is enforced
by the registry + evidence audit: 35 = 26+7+2 reconciled everywhere; no
simulation upgraded (`docs/jury/FRONTIER90_REPORT_2026-11-01.md:92-94`).
7. **What's hackathon-new?** Everything submitted: repo initialized 26 Oct 2026,
start ref 2026-10-26T16:24:00Z, 542-commit / 802-file audit clean
(`CONTRIBUTIONS.md:3,50`). Pre-existing `agent.exe` prototype disclosed once,
not submitted (`CONTRIBUTIONS.md:52-53`).
8. **What did you leave out?** Creative-build bonus honestly skipped (no Muse
Image/Wonder runtime); viral blocked on owner authorization; F90 modules await
hardware validation (`docs/jury/BONUS_STRATEGY.md:44-62`).

## Finalist live-rehearsal script (5 minutes, owner + hardware present)

Preflight first, read-only: `python scripts/verify/demo_preflight.py --timeout 30`
(exit 0 GO / 2 partial / 3 NO-GO; never pairs or moves anything)
(`docs/jury/DEMO_PHYSICAL_RUNBOOK.md:20-31`). Consent taps on record; safe area
agreed; devices awake (`docs/jury/DEMO_STORYBOARD_FINAL.md:46-52`).

- **0:00–0:45 — Problem + discovery.** Show 5 islands, run `devices discover`,
  point at evidence chips. Line: "proves every capability before using it."
- **0:45–2:45 — Breakthrough (S5 live or DISPATCH ONLY).** Owner types the
  request; show model id + digest; show schema + VALID; install; panel renders
  on TV; owner presses manually (hands visible, no ADB overlay); dispatch
  receipt; oracle read-back; revoke; denied re-press
  (`docs/jury/DEMO_PHYSICAL_RUNBOOK.md:35-52`). If motion unavailable: keep the
  DISPATCH ONLY label or drop to the safety beat — S5b is the ready-made
  fallback (`docs/jury/DEMO_STORYBOARD_FINAL.md:60-65`).
- **2:45–3:30 — Watch chain (S6).** Owner presses on watch; exactly one EXECUTED;
  independent read-back; revoke clears the watch
  (`docs/jury/DEMO_PHYSICAL_RUNBOOK.md:60-73`).
- **3:30–4:15 — Safety.** Permission review → approval → revocation → refused
  re-press in the Activity timeline; show lease-stale adverse if it occurs
  (adverse shown, never cut).
- **4:15–5:00 — Close + provenance.** Scorecard still; close card with gap row;
  repo link. State: "35 rows, 26 real hardware; limits on screen."

Cleanup every run, pass or fail: revoke all grants, verify denial, park the
vacuum safe, clear stale panels, remove temp journals
(`docs/jury/DEMO_PHYSICAL_RUNBOOK.md:107-111`).

## Defensible provenance / hackathon-only-work statement

"OpenBridge was built for this hackathon in this repository, initialized
26 October 2026 after the event started (start reference 2026-10-26T16:24:00Z;
`CONTRIBUTIONS.md:3`). A 30-Oct audit of full history found first commit
`19d7992` (2026-10-26T16:34:37Z) and zero of 542 commits / 802 ever-added files
predating the reference (`CONTRIBUTIONS.md:50`). Phase-1 source, UI, tests,
scripts, and product documents were authored fresh; no historical application
source, tests, or screenshots were copied (`CONTRIBUTIONS.md:5`). Runtime
inference is Meta-only — Llama 3.2 3B and Muse Glimmer locally, Muse Spark 1.3
for the recorded cloud call (`CONTRIBUTIONS.md:41`; enforced by
`src/ai/registry.py:6-31`). Build-time assistance (Codex/agentic environments
under the participant's direction; Spark visual direction 26 Oct; Wonder theme
CSS 27 Oct) is disclosed with retained receipts and never presented as runtime
model use (`CONTRIBUTIONS.md:7,11,45-47`). The owner's pre-existing private
`agent.exe` prototype was never committed here; judged agent work is the v4
rewrite starting 29 Oct (`CONTRIBUTIONS.md:52-53`). No git history rewrite, no
backdated commits, merges only (`docs/jury/COMPLIANCE_CHECKLIST.md:25`)."

UNKNOWN (needs owner verification in the accepted Official Rules / portal before
submission): entrant eligibility exclusions, organizer license scope, disputes /
jury-audit rights, submission editability after submit
(`docs/jury/COMPLIANCE_CHECKLIST.md:28-31`, items 16–19 OPEN). Verification step:
owner opens the accepted Official Rules + portal and fills items 16–19 per
`docs/jury/COMPLIANCE_CHECKLIST.md:33-40`.
