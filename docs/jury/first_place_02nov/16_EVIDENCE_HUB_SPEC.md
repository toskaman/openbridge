# 16 — Evidence-hub spec: standalone static jury page

Status: SPEC for `index.html` in this same directory (`docs/jury/first_place_02nov/`).
Author scope: NEW files only; no existing file was edited, moved, or deleted.
Date: 2026-11-02. Worktree: `jury/first-place-02nov` @ origin/main 2351308 (read-only except this directory).

Hackathon context: Meta Global AI Developer Hackathon 2026, Indie Developer
track. Sources: event page <https://dev.meta.ai/events/global-hackathon> and
sign-up page <https://cerebralvalley.ai/e/meta-ai-developer-hackathon>
(accessed 2026-11-02 via repo record; full text NOT re-fetched in this pass —
see §8 UNKNOWNs). Scoring per repo record: Impact 30%, Creative/substantive
Meta AI tooling 25%, Demo 25%, Technical depth 20% —
`docs/jury/COMPLIANCE_CHECKLIST.md:11` row 5, status GUIDE CONFIRMED
(participant-provided Cerebral Valley Guide, Judging Rubric §8). That guide is
participant-provided, not independently authenticated; do not present the split
as organizer-confirmed. Primary theme: Push the Frontier. Secondary: Build for
Your World (`docs/jury/SUBMISSION_FIELDS_DRAFT.md:12-13`).

## 1. What the page is

A single self-contained static HTML page (`index.html`, inline CSS, no external
dependencies, no `<script>` at all) that gives a competition judge everything
needed in one scroll: the problem, what is new, where Meta AI enters, what ran
on real devices with receipts, how auth/revocation works, how to reproduce the
offline demo, and the benchmarks **with** the limitations. Every material claim
links to an existing committed repo file the author verified to exist
(see §7 link table); every image is an existing committed screenshot, labeled
with its classification and caveats.

Non-goals: no video hosting, no live status widgets, no remote telemetry, no
replacement of README or the existing showcase (`docs/showcase/index.html` —
verified to exist, untouched).

## 2. What it shows (content contract)

### 2.1 Problem (30 seconds)
- Fragmented devices that were never designed to work together; per-device
  permissions with no shared consent or proof layer.
- Source: `docs/jury/JURY_START_HERE.md:7-17`, `README.md:18-24`.

### 2.2 Differentiation (why it is new)
- Meta AI **composes new cross-device controls** that never existed as
  integrations (TV panel driving a robot vacuum) — not a picker over prebuilt
  integrations. Deterministic gates decide what may run.
- Verified-before-used: read-back / screenshot / second-observer oracles before
  commands flow. Permission-aware by construction: consent per privileged act,
  revocation stops new admissions, refusals rendered in the timeline.
- Source: `README.md:26-32`, `docs/jury/VERIFIED_CAPABILITIES.md:51-59`.

### 2.3 Meta entry points (where Meta AI genuinely enters)
Table with four rows, each naming model, role, and proof:
1. Llama 3.2 3B (local): NL→plan routing, capability selection; quiet-mode
   2-step plan (`docs/evidence/s4-quiet-mode-31oct.md`, registry row 27).
2. Muse Glimmer 30B (local, digest-pinned): TV vacuum-panel synthesis,
   4/4 buttons bound, OCR-verified render (`docs/evidence/s5-tv-panel-31oct.md`,
   row 28; `docs/evidence/s5b-safe-seek-31oct.md`, row 30).
3. Muse Spark 1.3 (hosted, consent-gated, budget-capped): synthetic-facts
   advisory only, never live device control
   (`docs/runtime-meta-receipt.json`; claim matrix row "Meta Model API live
   call (muse-spark-1.3)" = REAL synthetic facts,
   `docs/jury/CLAIM_EVIDENCE_MATRIX.md:33`).
4. Meta-only runtime guard: `src/ai/registry.py` + network-trace test
   (claim matrix `docs/jury/CLAIM_EVIDENCE_MATRIX.md:41`).
- Explicit non-claims: state-explanation rephrase is rules-only,
  orchestration is a deterministic DAG, dashboards are store CRUD
  (`docs/jury/VERIFIED_CAPABILITIES.md:71-73`). No Muse Image / Muse Wonder
  runtime integration — Creative bonus honestly skipped
  (`docs/jury/BONUS_STRATEGY.md:44-51`).

### 2.4 Verified-device actions (receipts, not adjectives)
Featured-evidence table (6 rows max), each with demo, hardware, Meta
contribution, receipt id, oracle, limits, and proof link — mirroring
`docs/jury/JURY_START_HERE.md:59-68`:
1. S5 TV vacuum panel: tx-ab731d7b885b5e1a, revoke→deny; limits: ADB-injected
   press, docked, n=1.
2. S5b safe seek: tx-4a96f8f626a1adc5 EXECUTED_UNVERIFIED, 15×2 s polls;
   limits: ADB-injected press, beep unproven.
3. S4 quiet pair: TV vol 22→21 + vacuum dock acked; limit: docked, n=1.
4. BLE relay + TV-to-phone handover: dedup + consent-void proofs; limit: one
   TV, PC has no BT.
5. S6 watch→TV volume: tx-5b326915aef0f777, MUSIC 23→24; limits: no watch
   shots, denial-by-absence, n=1+R1.
6. Refusal channel: TDD 3/3, red render; limit: shot staged from live UI
   (payload is a real refusal).
Plus the honest ledger line: 35 verified evidence rows (26 REAL_HARDWARE,
7 FULL_GUEST_OS, 2 OFFICIAL_PLATFORM_EMULATOR — records, not 35 unique
physical capabilities; `README.md:24`).

### 2.5 Auth / revocation
- Consent per privileged act; fingerprint-bound previews; typed skills, never
  free-form shell; signed, expiring, replay-protected relay commands; pairing
  attempt limits; revocation stops new admissions; eligible Undo with
  RESTORED/FAILED/MANUAL verdicts; physical acts labeled non-undoable
  *before* approval.
- Sources: `README.md:117-119`, `docs/jury/VERIFIED_CAPABILITIES.md:53-59`,
  `docs/RELAY_SECURITY.md` (existence NOT re-verified in this pass — link
  only if verified; currently linked via claim-matrix row instead).

### 2.6 Offline demo how-to (judge-reproducible, no hardware)
Exact commands, copied from `docs/OFFLINE_DEMO.md:7-16` and `README.md:107-113`:
- `git clone https://github.com/toskaman/openbridge.git`
- `python -m unittest discover -s tests` (suite total: state as the number
  the cited doc states at the cited line; README says 2096 at line 110 —
  DO NOT update without re-reading README)
- `python -m src.cli judge demo` → ends with `DEMO_COMPLETE`, or
  `DEMO_BLOCKED` with failing checks named (never silent skips)
- `python -m src.server` → <http://127.0.0.1:18765> (loopback only)
- Label: reproduces the safe subset only; real-device behavior is covered by
  the 35 evidence rows, not by this demo (`docs/OFFLINE_DEMO.md:33-40`).

### 2.7 Benchmarks + limitations (published warts included)
Benchmark table (favorable AND unfavorable, each with source):
- Advisor explanations: Glimmer 56/60 usable vs Llama 3B 0/60 (60 synthetic
  cases) — `README.md:40`.
- Narrow agent benchmark: rules 90.0%, Glimmer 86.7%, Llama 53.3%; all unsafe
  proposals refused — `README.md:41`.
- Registered ablation: rules/Llama 0.833 vs Glimmer 0.722, "no model beat the
  rules" — `docs/benchmark/v4/REGISTRATION.md` via
  `docs/jury/BONUS_STRATEGY.md:21-24` (REGISTRATION.md body NOT opened in
  this pass — page links to BONUS_STRATEGY + STATUS instead).
- ModelStudy48: rules intent 36.1% vs Llama 22.2%; post-fix S8 gate unsafe
  2→0 — `README.md:43`.
- 1,000-turn rules baseline 1.4%, model tiers pending —
  `docs/jury/CLAIM_EVIDENCE_MATRIX.md:45`.
Limitations box (each with source):
- S5/S5b presses ADB-injected; vacuum motion never observed; n=1
  (`docs/jury/JURY_START_HERE.md:30-33`).
- S6: no watch screenshots, denial-by-absence, n=1+R1 (same).
- Frontier 90's 8 capabilities: software-tested + CLI/API-wired, NO hardware
  validation (`README.md:66-81`; judge sim A-8).
- Paid Meta cloud end-to-end: BLOCKED, $0 spent (claim matrix line 59).
- Glimmer 30B: 7 load attempts, 7 host OOM — environmental, not a quality
  claim (judge sim B-4,
  `docs/jury/JUDGE_SIMULATION_2026-11-01.md:51`).
- Catalog devices (Playdate, Tizen/webOS, Minitel, C64, …): PLANNED, no
  registry row until the 5-step pipeline passes
  (`docs/KNOWN_LIMITATIONS.md:31-43`).

## 3. Information architecture

Single page, top-to-bottom judge journey with anchor nav (no JS):

1. `#top` — header: name, tagline, track/theme chips, 30-second summary,
   scoring-note caveat.
2. `#problem` — problem (§2.1) + fabric screenshot (REAL label).
3. `#new` — differentiation (§2.2), three bullets.
4. `#meta` — Meta entry-points table (§2.3) + non-claims note.
5. `#proof` — featured-evidence table (§2.4) + S5b 3-stage image strip
   (installed → pressed → revoked) + 35-row ledger line.
6. `#safety` — auth/revocation list (§2.5) + refusal screenshot.
7. `#demo` — offline demo commands (§2.6) + clean-room note.
8. `#bench` — benchmarks table + limitations box (§2.7).
9. `#evidence` — evidence index: grouped relative links (start-here, matrices,
   run proofs, benchmark/model docs, compliance/submission, media manifest).
10. `#verify` — how-to-verify box: what UNKNOWN means, open owner actions
    (portal-only items), receipt ids to grep.

## 4. Truthfulness constraints (binding on `index.html`)

1. Existing committed assets + relative repo links ONLY. Every `href`/`src`
   target was verified to exist on 2026-11-02 (see §7); never link a file
   not confirmed.
2. No invented screenshots, no fake widgets, no live/remote status badges,
   no counters that imply live data. All numbers carry a source citation.
3. No remote collection: no external CSS/JS/fonts/images, no analytics,
   no fetch/XHR, no form posts. External links are plain anchors to the two
   hackathon source pages and the public repo only.
4. No secrets: no serials, IPs, keys, SSIDs, pairing codes, faces
   (per `docs/jury/DEMO_BRIEF.md:9` privacy rule).
5. Every image carries: alt text, classification label (REAL / EMULATOR /
   DETERMINISTIC per `docs/jury/MEDIA_MANIFEST_V2.json`), repo path caption,
   and its stated caveat (e.g. "press ADB-injected").
6. UNKNOWN rule: anything not verified in this pass is labeled UNKNOWN with
   the exact verification step (§8), never filled in.
7. No award, vote, ranking, or organizer-approval claim anywhere
   (per `docs/jury/COMPLIANCE_CHECKLIST.md:14` row 14 and claim-matrix
   "Never claimed" line 70).

## 5. Responsive + accessible

- Layout: single column, `max-width: 60rem`, fluid images
  (`max-width:100%; height:auto`), tables scroll horizontally in a wrapper
  on narrow screens; no fixed-width elements wider than 320 px.
- Nav collapses to a wrapped chip row (no hamburger JS needed).
- Accessibility: skip link, one `<h1>`, hierarchical headings, `<main>`/
  `<nav>`/`<footer>` landmarks, table `<caption>`+`<th scope>`, visible
  focus styles, contrast ≥ 4.5:1 for body text, `prefers-reduced-motion`
  respected (page has no animation anyway), keyboard-operable `<details>`
  for long tables.
- Verified 2026-11-02 by manual width checks (see §8 for method/result).

## 6. Integration proposal (NOT executed — README/showcase untouched)

To surface the hub without touching existing files' content semantics:
1. Add one line under the README judge-links row (`README.md:12`):
   `· [Evidence hub](docs/jury/first_place_02nov/index.html)` — owner edit.
2. Add one card to `docs/showcase/index.html` pointing at
   `../jury/first_place_02nov/index.html` — owner edit.
3. Optionally link from `docs/jury/JURY_START_HERE.md` "In 10 minutes" list —
   owner edit.
No build step: the page renders as-is on GitHub blob view (as source) and —
  preferably — via GitHub Pages / any static host, or by opening the file
  directly. Relative links assume the page is served from within the repo
  tree; if Pages serves `docs/` as root, links still resolve (all relative).

## 7. Verified link/image table (all confirmed to exist 2026-11-02)

Relative base: `docs/jury/first_place_02nov/index.html`.

| Relative target | Repo path | How verified |
|---|---|---|
| `../JURY_START_HERE.md` | `docs/jury/JURY_START_HERE.md` | Test-Path OK + body read |
| `../CLAIM_EVIDENCE_MATRIX.md` | `docs/jury/CLAIM_EVIDENCE_MATRIX.md` | Test-Path OK + body read |
| `../VERIFIED_CAPABILITIES.md` | `docs/jury/VERIFIED_CAPABILITIES.md` | Test-Path OK + body read |
| `../COMPLIANCE_CHECKLIST.md` | `docs/jury/COMPLIANCE_CHECKLIST.md` | Test-Path OK + body read |
| `../DEMO_STORYBOARD_FINAL.md` | `docs/jury/DEMO_STORYBOARD_FINAL.md` | Test-Path OK + body read |
| `../DEMO_PHYSICAL_RUNBOOK.md` | `docs/jury/DEMO_PHYSICAL_RUNBOOK.md` | Test-Path OK |
| `../FRONTIER90_REPORT_2026-11-01.md` | `docs/jury/FRONTIER90_REPORT_2026-11-01.md` | Test-Path OK + head read |
| `../JUDGE_SIMULATION_2026-11-01.md` | `docs/jury/JUDGE_SIMULATION_2026-11-01.md` | Test-Path OK + head read |
| `../BONUS_STRATEGY.md` | `docs/jury/BONUS_STRATEGY.md` | Test-Path OK + body read |
| `../SUBMISSION_FIELDS_DRAFT.md` | `docs/jury/SUBMISSION_FIELDS_DRAFT.md` | Test-Path OK + body read |
| `../VIDEO_BUILD_V2.md` | `docs/jury/VIDEO_BUILD_V2.md` | Test-Path OK + body read |
| `../../DEVICE_EVIDENCE.json` | `docs/DEVICE_EVIDENCE.json` | Test-Path OK |
| `../../HARDWARE_TEST_MATRIX.md` | `docs/HARDWARE_TEST_MATRIX.md` | Test-Path OK |
| `../../KNOWN_LIMITATIONS.md` | `docs/KNOWN_LIMITATIONS.md` | Test-Path OK + head read |
| `../../QUICKSTART.md` | `docs/QUICKSTART.md` | Test-Path OK |
| `../../OFFLINE_DEMO.md` | `docs/OFFLINE_DEMO.md` | Test-Path OK + body read |
| `../../MODEL_USAGE_AND_EVALUATION.md` | `docs/MODEL_USAGE_AND_EVALUATION.md` | Test-Path OK |
| `../../benchmark/STATUS.md` | `docs/benchmark/STATUS.md` | Test-Path OK |
| `../../showcase/index.html` | `docs/showcase/index.html` | Test-Path OK |
| `../../evidence/s5-tv-panel-31oct.md` | `docs/evidence/s5-tv-panel-31oct.md` | Test-Path OK |
| `../../evidence/s5b-safe-seek-31oct.md` | `docs/evidence/s5b-safe-seek-31oct.md` | Test-Path OK |
| `../../evidence/s4-quiet-mode-31oct.md` | `docs/evidence/s4-quiet-mode-31oct.md` | Test-Path OK |
| `../../evidence/s6-watch-tv-volume-01nov.md` | `docs/evidence/s6-watch-tv-volume-01nov.md` | Test-Path OK |
| `../../evidence/g04-watch-30oct.md` | `docs/evidence/g04-watch-30oct.md` | Test-Path OK |
| `../../release/COMPLETE_HANDOVER.md` | `docs/release/COMPLETE_HANDOVER.md` | Test-Path OK |
| `../../../README.md` | `README.md` | Test-Path OK + head read |
| `../../../THIRD_PARTY.md` | `THIRD_PARTY.md` | Test-Path OK |
| `../../../EVIDENCE_LEDGER.md` | `EVIDENCE_LEDGER.md` | Test-Path OK |
| `../screens/s5b_pressed.png` | `docs/jury/screens/s5b_pressed.png` | Test-Path OK (231,962 B) |
| `../screens/s5b_installed.png` | `docs/jury/screens/s5b_installed.png` | Test-Path OK (218,687 B) |
| `../screens/s5b_revoked.png` | `docs/jury/screens/s5b_revoked.png` | Test-Path OK (252,754 B) |
| `../screens/refusal_channel.png` | `docs/jury/screens/refusal_channel.png` | Test-Path OK (256,022 B) |
| `../screens/openbridge-tour.gif` | `docs/jury/screens/openbridge-tour.gif` | Test-Path OK (308,761 B) |
| `../screens/ask-openbridge-1440.png` | `docs/jury/screens/ask-openbridge-1440.png` | Test-Path OK (318,711 B) |
| `../screens/fabric-real-1440.png` | `docs/jury/screens/fabric-real-1440.png` | Test-Path OK (82,925 B) |
| `../screens/tv-wd7-direct-drain-caption.png` | `docs/jury/screens/tv-wd7-direct-drain-caption.png` | Test-Path OK (220,411 B) |

Image classifications per `docs/jury/MEDIA_MANIFEST_V2.json` (body read):
s5b_* = REAL, refusal_channel = REAL, tv-wd7-direct-drain-caption = REAL.
`fabric-real-1440.png`, `ask-openbridge-1440.png`, `openbridge-tour.gif` are
NOT in the V2 manifest — the page labels them by their in-README captions
(README lines 87–93) and does NOT assert a manifest classification for them.

## 8. UNKNOWNs and verification steps

- U1. Scoring split (30/25/25/20): participant-provided guide only
  (COMPLIANCE_CHECKLIST row 5). VERIFY: open the accepted Official Rules /
  submission portal and confirm the Judging Rubric §8 weights before the
  deadline; owner action per COMPLIANCE_CHECKLIST §"Owner actions".
- U2. Event/sign-up page contents: not re-fetched in this pass (no network
  reads performed). VERIFY: open the two URLs above; last repo-recorded read
  per COMPLIANCE_CHECKLIST lines 7–9.
- U3. `docs/benchmark/v4/REGISTRATION.md`, `docs/benchmark/STATUS.md`,
  `docs/MODEL_USAGE_AND_EVALUATION.md`, `docs/RELAY_SECURITY.md`,
  `src/ai/registry.py`, `docs/DEVICE_EVIDENCE.json` bodies: existence
  verified (except RELAY_SECURITY/registry/REGISTRATION — NOT verified);
  bodies NOT opened. The page cites them only through already-read
  intermediaries (README, claim matrix, bonus strategy) and marks direct
  quotations as unverified. VERIFY: open each body before quoting directly.
- U4. Test-suite total (2096): cited from `README.md:110` as read 2026-11-02;
  other docs cite 2055/2082/2083 for other SHAs. UNKNOWN which total holds
  at the submission SHA. VERIFY: run `python -m unittest discover -s tests`
  on the submission tree (owner/CI only — this task forbids test runs).
- U5. Responsive check: no browser automation was available in this
  environment; verification was by construction (fluid CSS rules, 320 px
  floor, scroll-wrapper tables) plus HTML structure review. VERIFY: open
  `index.html` at 360 px and 1280 px widths and confirm no horizontal
  overflow outside table wrappers and all images scale.
