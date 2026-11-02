# WOW opportunities, ranked (demo strategist, 02-Nov-2026)

Worktree: `E:/OpenBridge-Overnight/worktrees/jury-first-place`
(branch `jury/first-place-02nov`). This file and its companion
`10_TOP_THREE_DEMO_PROTOCOLS.md` are the strategist's only deliverables;
no existing file was edited.

Scoring context: the numeric rubric (Impact 30 / Meta tooling 25 / Demo 25 /
Technical depth 20) is GUIDE-CONFIRMED per
`docs/jury/COMPLIANCE_CHECKLIST.md:17`, sourced to the
participant-provided Cerebral Valley Guide §8 — it is NOT independently
verifiable on public pages. Public pages fetched 2026-11-02 confirm only
tracks, themes, and dates: [event
page](https://dev.meta.ai/events/global-hackathon) and [sign-up
page](https://cerebralvalley.ai/e/meta-ai-developer-hackathon) agree the
Indie track is judged on "creativity, technical ambition, and whether it
works", with themes Push the Frontier / Build for Your World and
submissions due Nov 4, 9:00 PM ET. Anything below marked UNKNOWN names its
exact verification step.

## Scoring legend (higher is always better, 1–5)

- NOV novelty — feels futuristic, hard to reproduce trivially
- VAL user value — solves a problem a stranger recognizes
- META genuine Meta contribution — Meta inference does work rules cannot
- WOW visual wow — reads on camera in under 10 seconds
- EVI evidence available — 5 = VERIFIED REAL HARDWARE receipts on file
- EASE simplicity — 5 = runs today with zero new code
- HW hardware in hand — 5 = no new hardware of any kind
- SEC security posture — 5 = introduces no new risk
- VTIME verify time — 5 = verifiable in minutes
- RD release-disruption risk — 5 = zero touch to the release path
- RUB rubric effect — expected lift across the four rubric buckets
- TOT total of the eleven columns (max 55)

Selection rule: EVI gates everything. Any idea with EVI ≤ 2 is demoted to
stretch/backlog regardless of TOT. Winners must reuse the working system +
verified capabilities with no new hardware.

## Category A — Composed-control spectacles (Glimmer / S5 family)

| ID | Idea | NOV | VAL | META | WOW | EVI | EASE | HW | SEC | VTIME | RD | RUB | TOT |
|----|------|-----|-----|------|-----|-----|------|----|-----|-------|----|-----|-----|
| A1 | T2 "Find my vacuum" TV panel: hold-press FIND, 15-poll oracle, revoke→deny (S5b as hero) | 4 | 5 | 5 | 4 | 5 | 5 | 5 | 5 | 4 | 5 | 5 | 52 |
| A2 | Full S5 T1: 4-button panel + manual press + observed vacuum motion | 5 | 5 | 5 | 5 | 2 | 2 | 5 | 4 | 2 | 4 | 5 | 44 |
| A3 | Fresh Glimmer panel composed live on stage for a new device | 5 | 4 | 5 | 5 | 1 | 1 | 5 | 4 | 1 | 3 | 5 | 39 |
| A4 | Cross-brand panel: one TV surface driving Tuya vacuum + Freebox | 5 | 4 | 4 | 4 | 1 | 1 | 5 | 3 | 1 | 3 | 4 | 35 |
| A5 | Panel-versioning theater: ask twice, diff two Glimmer proposals, stage picks one | 4 | 2 | 4 | 3 | 2 | 2 | 5 | 5 | 2 | 4 | 3 | 36 |

Notes: A1's chain is VERIFIED REAL HARDWARE
(`docs/jury/VERIFIED_CAPABILITIES.md:19-20`, row 30, tx-4a96f8f626a1adc5).
A2 needs the owner-gated physical run
(`docs/jury/DEMO_PHYSICAL_RUNBOOK.md:33-56`): press was ADB-injected and
motion never observed (`docs/jury/JURY_START_HERE.md:30-33`). A3/A4 are
blocked by the Glimmer host record: 7 load attempts, 7 OOM
(`docs/jury/JUDGE_SIMULATION_2026-11-01.md:51`), so only the 31-Oct-AM
Glimmer evidence stands (`docs/jury/ADVERSARIAL_AUDIT_V2.md:16-23`).

## Category B — Planned-scene automations (Llama / S4 family)

| ID | Idea | NOV | VAL | META | WOW | EVI | EASE | HW | SEC | VTIME | RD | RUB | TOT |
|----|------|-----|-----|------|-----|-----|------|----|-----|-------|----|-----|-----|
| B1 | "Quiet mode for my call": TV volume + vacuum dock pair with read-back | 4 | 5 | 4 | 4 | 5 | 4 | 5 | 5 | 4 | 5 | 5 | 50 |
| B2 | "Movie night": companion-foreground + volume set + vacuum dock scene | 4 | 5 | 3 | 5 | 3 | 3 | 5 | 4 | 3 | 4 | 4 | 43 |
| B3 | "Goodnight house": 1–8 step composer scene across TV + vacuum + relays | 4 | 4 | 3 | 4 | 2 | 2 | 5 | 4 | 2 | 3 | 4 | 37 |
| B4 | "Morning brief": grounded why-answers + device facts as captions | 3 | 4 | 2 | 3 | 2 | 3 | 5 | 4 | 3 | 4 | 3 | 36 |
| B5 | Conflict scene: two contradictory asks → clarification + refusal theater | 3 | 3 | 3 | 3 | 3 | 4 | 5 | 5 | 4 | 5 | 3 | 41 |

Notes: B1 extends the VERIFIED S4 pair — Llama 3B 2-step plan, TV vol
22→21 read back via adb dumpsys, vacuum dock acked
(`docs/jury/JURY_START_HERE.md:65`,
`docs/jury/CLAIM_EVIDENCE_MATRIX.md:57`). B2 is constrained by device
truth: on the owner TV, sleep drops Wi-Fi ADB so the sleep receipt is
honestly EXECUTED_UNVERIFIED, and `tv_wake` cannot remote power-on that TV
(`docs/jury/DEMO_PHYSICAL_RUNBOOK.md:128-134`). B3/B4 rest on F90 modules
that are software-tested but have no hardware validation
(`docs/jury/JUDGE_SIMULATION_2026-11-01.md:26`, README `README.md:68-79`).

## Category C — Wrist-first (S6 / watch family)

| ID | Idea | NOV | VAL | META | WOW | EVI | EASE | HW | SEC | VTIME | RD | RUB | TOT |
|----|------|-----|-----|------|-----|-----|------|----|-----|-------|----|-----|-----|
| C1 | Watch QUICK CONTROLS → TV volume step → read-back → revoke→deny | 4 | 5 | 1 | 5 | 5 | 4 | 5 | 5 | 4 | 5 | 3 | 46 |
| C2 | Watch → vacuum dock one-tap | 4 | 4 | 1 | 4 | 1 | 2 | 5 | 3 | 2 | 3 | 3 | 32 |
| C3 | Live control migration watch→TV with permission snapshot + rollback | 5 | 3 | 2 | 4 | 1 | 2 | 5 | 4 | 2 | 3 | 3 | 34 |
| C4 | Watch voice order → signed report caption rendered on the TV | 5 | 4 | 4 | 4 | 3 | 3 | 5 | 4 | 3 | 4 | 4 | 43 |

Notes: C1 is VERIFIED REAL HARDWARE — owner press, exactly one EXECUTED
`tv_volume_step` (tx-5b326915aef0f777), TV MUSIC 23→24 read back, plus an
independent R1 repeat (`docs/jury/DEMO_PHYSICAL_RUNBOOK.md:75-85`, row 34)
— but its Meta contribution is honestly none (companion dispatch;
`docs/jury/JURY_START_HERE.md:67`). C3's migration path is software-tested
only (see B3 note). C4 composes two verified halves (rows 33 + 35,
`docs/jury/CLAIM_EVIDENCE_MATRIX.md:65-67`) never yet run as one chain.

## Category D — Voice (companion / watch loops)

| ID | Idea | NOV | VAL | META | WOW | EVI | EASE | HW | SEC | VTIME | RD | RUB | TOT |
|----|------|-----|-----|------|-----|-----|------|----|-----|-------|----|-----|-----|
| D1 | "Talk to the watch, trust the answer": spoken order → local Meta STT → signed clarification-first report | 4 | 5 | 4 | 4 | 4 | 4 | 5 | 5 | 4 | 5 | 4 | 48 |
| D2 | Phone mic → fetch → STT → caption report + TTS round-trip, live | 3 | 4 | 4 | 3 | 4 | 4 | 5 | 5 | 4 | 5 | 4 | 45 |
| D3 | Adversarial voice: mumbled order → clarification, never a guessed command | 4 | 3 | 3 | 3 | 3 | 4 | 5 | 5 | 4 | 5 | 4 | 43 |
| D4 | Bilingual switch: same order in EN then FR | 3 | 4 | 3 | 3 | 3 | 4 | 5 | 5 | 4 | 5 | 3 | 42 |

Notes: the voice loops are VERIFIED REAL HARDWARE on physical phone mic
(row 32) and watch-over-direct-LAN (row 35), with the honest caveat that
the recorded runs produced clarifications only, no wrong-skill, and STT is
imperfect (`docs/jury/CLAIM_EVIDENCE_MATRIX.md:62-63,67`). The drain
channel reports parse outcomes and never auto-executes
(`src/runtime/command_drain.py:9-10`); normalization is deterministic and
screens never return commands (`src/ai/voice_normalize.py:10-17`).

## Category E — Fabric resilience (BLE / handover / routing)

| ID | Idea | NOV | VAL | META | WOW | EVI | EASE | HW | SEC | VTIME | RD | RUB | TOT |
|----|------|-----|-----|------|-----|-----|------|----|-----|-------|----|-----|-----|
| E1 | Relay handover live: kill the TV relay mid-scan, phone relay takes over | 5 | 4 | 1 | 4 | 5 | 3 | 5 | 4 | 3 | 4 | 3 | 41 |
| E2 | PC with no Bluetooth reaches the BLE room through phone/TV relays | 4 | 5 | 1 | 3 | 5 | 4 | 5 | 5 | 4 | 5 | 3 | 44 |
| E3 | At-most-once failover: drop a route mid-dispatch → UNCERTAIN, never double-executed | 4 | 3 | 1 | 3 | 3 | 3 | 5 | 4 | 3 | 4 | 4 | 37 |
| E4 | Route-loss simulation on stage (route intelligence) | 3 | 2 | 1 | 2 | 2 | 3 | 5 | 5 | 3 | 4 | 3 | 33 |
| E5 | Discovery montage: 24-device live graph → merge → grant → revoke | 3 | 3 | 1 | 4 | 4 | 4 | 5 | 5 | 4 | 5 | 3 | 41 |

Notes: E1/E2 are VERIFIED REAL HARDWARE with dedup + consent-void proofs
(`docs/jury/VERIFIED_CAPABILITIES.md:27-32`, rows 25/29). Their Meta
contribution is 1 by design (rules + signed channel;
`docs/jury/JURY_START_HERE.md:66`), which caps rubric lift on the Meta
tooling bucket despite strong demo value.

## Category F — Trust theater (safety as spectacle)

| ID | Idea | NOV | VAL | META | WOW | EVI | EASE | HW | SEC | VTIME | RD | RUB | TOT |
|----|------|-----|-----|------|-----|-----|------|----|-----|-------|----|-----|-----|
| F1 | Revocation theater: grant → act → revoke → denied re-press in the timeline | 3 | 4 | 2 | 4 | 5 | 5 | 5 | 5 | 5 | 5 | 4 | 47 |
| F2 | Undo time-travel: reversible change → Undo → RESTORED/FAILED/MANUAL verdict | 3 | 4 | 1 | 3 | 4 | 4 | 5 | 5 | 4 | 5 | 3 | 41 |
| F3 | Consent firewall: mutating dispatch without consent → 403 | 2 | 3 | 1 | 2 | 4 | 5 | 5 | 5 | 5 | 5 | 3 | 40 |
| F4 | Live red-team: prompt-injection probe → quarantine | 4 | 3 | 2 | 3 | 2 | 3 | 5 | 3 | 3 | 3 | 4 | 35 |
| F5 | Crash drill on stage: kill mid-workflow → recovery receipts | 3 | 3 | 1 | 3 | 4 | 2 | 5 | 3 | 2 | 2 | 3 | 31 |
| F6 | Ablation honesty: publish the loss (rules beat Llama) + S8 gate 6→0 | 3 | 2 | 4 | 2 | 5 | 5 | 5 | 5 | 5 | 5 | 4 | 45 |
| F7 | Offline judge demo: `judge demo` → DEMO_COMPLETE, no hardware | 2 | 4 | 2 | 2 | 5 | 5 | 5 | 5 | 5 | 5 | 3 | 43 |

Notes: F1's refusal channel is unit-verified (TDD 3/3) with a live-UI shot
on file (`docs/jury/CLAIM_EVIDENCE_MATRIX.md:64`,
`docs/jury/MEDIA_MANIFEST_V2.json:1` — `refusal_channel.png`, REAL).
Physical acts are labeled non-undoable before approval and have no Undo
(`docs/jury/VERIFIED_CAPABILITIES.md:56-58`), which bounds F2 honestly. F6
rests on the published ModelStudy48 loss and the S8 rescore
(`README.md:42-43`, `docs/jury/SUBMISSION_FIELDS_DRAFT.md:44-46`).

## Category G — Demoted on arrival (scored, not selectable)

| ID | Idea | NOV | VAL | META | WOW | EVI | EASE | HW | SEC | VTIME | RD | RUB | TOT | Demotion reason |
|----|------|-----|-----|------|-----|-----|------|----|-----|-------|----|-----|-----|-----------------|
| G1 | Transplantation live: give a device a control it never had | 5 | 3 | 3 | 4 | 1 | 2 | 5 | 2 | 2 | 2 | 3 | 32 | Refuses real hardware BY DESIGN — simulated companions only (`src/forge/transplant.py:8-10`). No proof path before the deadline. |
| G2 | ESP32 physical agent demo | 4 | 3 | 1 | 3 | 1 | 1 | 2 | 3 | 1 | 2 | 3 | 24 | Native agent VERIFIED EMULATOR only; WiFi/TFT/physical run pending (`docs/jury/VERIFIED_CAPABILITIES.md:45-46`). Needs new hardware setup. |
| G3 | Fresh Glimmer inference on stage | 4 | 2 | 5 | 3 | 1 | 1 | 5 | 4 | 1 | 2 | 4 | 32 | 7/7 OOM on the author host; no fresh Glimmer tokens overnight (see Category A notes). Unstageable risk. |
| G4 | Portable dashboard bundle remap on second screen | 4 | 3 | 1 | 3 | 2 | 3 | 5 | 4 | 3 | 4 | 3 | 35 | Software-tested only, no hardware validation (see B3 note). |
| G5 | Full 180 s one-take live demo with all devices | 5 | 3 | 3 | 5 | 1 | 1 | 5 | 3 | 1 | 1 | 5 | 33 | Compounds every owner-gated gap at once; storyboard itself mandates the cut list over mock-ups (`docs/jury/DEMO_STORYBOARD_FINAL.md:58-65`). |

## Selection: three winners + shared finale + alternate

34 ideas scored. Winners (all EVI ≥ 4, HW = 5, RD ≥ 4):

1. **A1 — "Find my vacuum from the couch" (T2 panel hero).** TOT 52.
   Highest total; Glimmer-composed panel, receipted dispatch, oracle,
   revoke→deny — the Push-the-Frontier spine the adversarial audit already
   picked (`docs/jury/ADVERSARIAL_AUDIT_V2.md:9-12`).
2. **B1 — "Quiet mode for my call" (Llama-planned scene).** TOT 50.
   Genuine Llama NL→plan on real hardware with dual read-back; the
   Build-for-Your-World everyday counterpart to A1.
3. **D1 — "Talk to the watch, trust the answer" (voice trust).** TOT 48.
   Local Meta STT + clarification-first reporting; the "AI that refuses to
   guess" story no competitor can fake without the receipts.

Shared finale folded into all three: **F1 revocation theater** (TOT 47) —
every protocol ends grant → act → revoke → denied re-press, reusing the
S5b/S6 revoke→deny halves already verified.

First alternate: **C1 wrist remote** (TOT 46) — strongest visuals and
evidence, weakest Meta contribution; promoted if any winner's model leg
fails preflight. Second alternate: **F6 ablation honesty** (TOT 45) —
zero-risk scorecard card already reproducible from committed reports.

## UNKNOWNs and exact verification steps

- U1 Scoring weights: VERIFY in the participant-provided Cerebral Valley
  Guide §8 or the submission portal before final video emphasis is locked.
  Step: owner opens the accepted Guide/portal and confirms Impact 30 /
  Meta tooling 25 / Demo 25 / Technical depth 20
  (`docs/jury/COMPLIANCE_CHECKLIST.md:35`).
- U2 Video maximum duration: UNKNOWN. Step: owner confirms the video
  requirement + max in the portal before the final edit
  (`docs/jury/COMPLIANCE_CHECKLIST.md:36`); current budgets assume ~180 s.
- U3 Bonus award names/conditions: UNKNOWN (third-party labels only,
  unconfirmed on official pages; `docs/jury/BONUS_STRATEGY.md:3-8`). Step:
  owner confirms in the portal; no bonus is claimed in any protocol.
- U4 Fresh Glimmer inference availability: UNKNOWN on any host but the
  author PC. Step: run `python -m dev.s5_t3_offline --model glimmer` on
  the demo host; on OOM, winners stand on recorded Glimmer provenance
  (A1) and Llama/MMS legs (B1/D1) — never a live Glimmer call.
- U5 Owner-gated manual press + vacuum motion: UNKNOWN until run. Step:
  execute `docs/jury/DEMO_PHYSICAL_RUNBOOK.md` §2 with the owner present;
  without it, A1 stays verified-dispatch (DISPATCH ONLY), never motion.
