# 18 — Top-5 pre-deadline action plan (02 Nov 2026)

Deadline: Nov 4, 9:00 PM ET — `docs/jury/COMPLIANCE_CHECKLIST.md:13`.
Ranking = rubric weight x feasibility x evidence strength. Weights are
GUIDE-reported only (`docs/jury/COMPLIANCE_CHECKLIST.md:17`), absent from both
public pages (https://dev.meta.ai/events/global-hackathon,
https://cerebralvalley.ai/e/meta-ai-developer-hackathon, accessed 2026-11-02).
Panel baseline: ~60/100 INTERNAL DIAGNOSTIC, SHORTLIST not first place —
`03_WEIGHTED_JURY_SCORECARD.md:34-36`, `02_TEN_JUDGES_ADVERSARIAL_REPORT.md:38-52`.

## Ranked actions

### 1. S5 manual-press + observed-motion run (owner-gated physical runbook)

- **Owner: OWNER-ONLY** (needs owner hands + awake hardware + media consent).
- **Why:** lifts Impact (30) + Demo (25) together — 55% of guide weight. Current
  state: dispatch + revocation VERIFIED, full story not —
  `docs/jury/VERIFIED_CAPABILITIES.md:13-23`; storyboard beat 3 PENDING —
  `docs/jury/DEMO_STORYBOARD_FINAL.md:14` (per `03:53-58`); v2 cut is
  dispatch-film-not-motion-film — `14_VIDEO_CRITICAL_REVIEW.md:17-26`.
- **Steps:** execute `docs/jury/DEMO_PHYSICAL_RUNBOOK.md` §2: owner manual FIND
  press on the real TV panel (hands visible), hold-press dispatch, 15x2s oracle,
  vacuum motion captured on camera, revoke-to-deny, receipts kept.
- **Acceptance:** new receipted run with (a) manual-press provenance labeled,
  (b) at least one sampled frame showing vacuum displacement, (c) tx ids +
  oracle log committed or attached to the submission; §14 P0 labels updated.
- **If time runs out:** cut the motion capture first, keep the manual press:
  a labeled manual-press + oracle run still closes the ADB-injected gap; never
  claim motion without a frame (`15_FINALIST_LIVE_QA.md:7-22`).
- **If skipped:** Impact stays ~55 and Demo ~55; J4/J7 verdicts stand.

### 2. Portal verification sweep + license declaration

- **Owner: OWNER-ONLY** (only the owner holds the accepted Rules + portal).
- **Why:** eligibility gate. Weights, video max, bonus names, OPEN-16..19 and
  editability are all portal-only —
  `docs/jury/COMPLIANCE_CHECKLIST.md:28-31,35`;
  license is MIT at v0.2.0 tag vs PolyForm Strict 1.0.0 at HEAD —
  `docs/jury/SUBMISSION_FIELDS_DRAFT.md:16-19`; organizer clarification says
  source-available is acceptable if judges can run the demo —
  `docs/jury/COMPLIANCE_CHECKLIST.md:41-43` (participant-provided, unauthenticated).
- **Steps:** (a) open accepted Official Rules + portal; record weights, video
  min/max, bonus names/opt-ins, OPEN-16..19 answers; (b) declare the submitted
  revision's license; (c) confirm repo stays public with a working judge path.
- **Acceptance:** one dated note (portal screenshots or checklist fill-in) with
  weights, video spec, each bonus opt-in, OPEN-16..19 resolutions, declared
  license + revision; submission fields updated accordingly.
- **If time runs out:** cut bonus opt-ins last detail first; never cut the
  license declaration or the video-max check (wrong duration = rejection risk).
- **If skipped:** every percentage and bonus claim stays UNCONFIRMED; J5/J10
  adoption verdicts stand.

### 3. Video P0 honesty/clarity patch + duration fit

- **Owner: ENGINEERING-REQUEST** (rebuild via committed script; owner uploads).
- **Why:** Demo is 25% guide weight. V2 is honest but thin on beats 3-4 and
  silent at 159.33s — `14_VIDEO_CRITICAL_REVIEW.md:17-26`; storyboard assumes
  ~175-180s — `docs/jury/DEMO_STORYBOARD_FINAL.md:1` (per `17:39-43`); portal
  max is UNKNOWN until action 2 completes.
- **Steps:** apply §14 P0 list (EDL-9 no-tx-caption, STATIC + no-footage labels,
  GAP row), suite card must name the stamped lot-branch rev (not dd669c2),
  provenance bar names model id + digest; re-encode with the committed script
  only; fit within portal max once known.
- **Acceptance:** new cut + SHA256SUMS + scene map; every beat's PROVES/CLAIMS
  matches §14 table; duration within portal spec; no mock-up beats
  (`docs/jury/DEMO_STORYBOARD_FINAL.md:58-59` per `10:14-17`).
- **If time runs out:** ship labels-only patch (captions + GAP row) without new
  footage; never pad with replay or repositioned-motion frames.
- **If skipped:** J7 Demo stays 5.5/10; breakthrough still unclear in 15s.

### 4. Suite-count + CI reconciliation at the submitted SHA

- **Owner: ENGINEERING-REQUEST** (one rerun + docs sync).
- **Why:** Tech depth is 20% guide weight and counts are credibility. Totals
  drift across revisions (2055 F90 tree vs 2096 v0.2.0) —
  `13_JURY_PITCH_PACKAGE.md:20-23`; rule is revision-bound quoting.
- **Steps:** rerun the unittest suite once at the exact submitted SHA, re-check
  Actions at that SHA, sync the four citing files to `count@rev` form.
- **Acceptance:** single line per rev (e.g. 2096/2096 @ `<sha>`, exit 0,
  seconds); CI green linked; no bare count without rev remains in 13/14/16/17
  scope docs.
- **If time runs out:** keep the revision-bound wording patch only (no rerun);
  never invent a reconciled number.
- **If skipped:** stranger-jury N1 contradiction stands (`17` §N1).

### 5. Gallery entry + DRAFT launch posts (owner review, then post)

- **Owner: OWNER-ONLY** (participant's own accounts; analyst posted nothing).
- **Why:** unblocks Community PARTIAL and Viral BLOCKED bonuses —
  `11_BONUS_PRIZE_OPPORTUNITY_MATRIX.md` (per prior result 3); drafts exist with
  mandatory honesty constraints — `12_COMMUNITY_AND_LAUNCH_DRAFTS.md:8-29`.
- **Steps:** owner reviews/edits all four drafts, replaces every [BRACKET],
  confirms portal engagement/vote rules first (platforms, window, anti-gaming),
  submits gallery entry, posts from owner accounts.
- **Acceptance:** gallery entry live + URLs recorded; posts carry ADB-injected /
  motion-unobserved limits; no incentives, automation, or fabricated metrics.
- **If time runs out:** cut to gallery entry only (one URL); skip social posts.
- **If skipped:** Community/Viral stay PARTIAL/BLOCKED; no other slice moves.

## Already DONE by jury agents (do not redo)

- Rubric/eligibility separation + portal checklist (01), 10-judge report (02),
  weighted scorecard (03), impact case (04), Meta-essential + ablation (05/06),
  competitive + breakthrough (07/08), demo strategy + protocols (09/10),
  bonus matrix + launch drafts (11/12), pitch + video review + live QA
  (13/14/15), evidence-hub page (16 + index.html), reproducibility audit (17).

## Explicitly NOT recommended pre-deadline

- Fresh live Glimmer composition on stage (EVI=1, OOM risk) — `09:46`.
- New hardware or new integrations — violates EVI-gating (`09:36-38`).
- Paid Spark reruns without written authorization + supervised budget (`06:46-48`).
- Accessibility conformance claims — zero evidence on record (`02` J9).
