# 01 — Official Rubric and Eligibility (Indie track, 02 Nov 2026)

- **Role:** eligibility analyst (read-only; this file is the deliverable, all else untouched).
- **Event:** Meta Global AI Developer Hackathon 2026, **Indie Developer track**.
- **Declared themes:** Primary **Push the Frontier**, Secondary **Build for Your World**
  (Source: `E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/jury/SUBMISSION_FIELDS_DRAFT.md:11-13`).
- **Date of analysis:** 2026-11-02. Web sources accessed **2026-11-02**.
- **Method:** fetched both public official pages in full on 2026-11-02 and read the five
  assigned guide docs cover-to-cover. No portal access, no submission made, no results fabricated.
- **Inspected sources (this file only cites bodies actually opened):**
  1. `https://dev.meta.ai/events/global-hackathon` (accessed 2026-11-02, full page dumped and searched).
  2. `https://cerebralvalley.ai/e/meta-ai-developer-hackathon` (accessed 2026-11-02, full page dumped and searched).
  3. `https://cerebralvalley.ai/e/meta-ai-developer-hackathon/waiver` (accessed 2026-11-02; JS-only
     `Loading...` shell, no usable body — content UNKNOWN).
  4. `E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/jury/COMPLIANCE_CHECKLIST.md` (lines 1-44).
  5. `E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/jury/BONUS_STRATEGY.md` (lines 1-76).
  6. `E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/jury/JURY_START_HERE.md` (lines 1-71).
  7. `E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/jury/CLAIM_EVIDENCE_MATRIX.md` (lines 1-70).
  8. `E:/OpenBridge-Overnight/worktrees/jury-first-place/docs/jury/SUBMISSION_FIELDS_DRAFT.md` (lines 1-65).

> **CRITICAL DISTINCTION — READ FIRST.**
> The public official pages publish **application-selection criteria** (who gets one of 20,000
> participant spots) and short **track judging descriptors** (one sentence per track).
> They do **NOT** publish a weighted final-project scoring rubric, video/repo/license/new-work
> rules, or bonus rules. The weighted percentages (Impact 30 / Meta tooling 25 / Demo 25 /
> Technical depth 20) come **only** from the participant-provided Cerebral Valley Guide §8
> as reported in the repo checklist — they are **Section (b) GUIDE claims, NOT Section (a)
> official organizer-confirmed requirements**.
> (Selection criteria: both official pages, "How Applications are Reviewed", accessed 2026-11-02;
> scoring percentages: `COMPLIANCE_CHECKLIST.md:17` citing Guide §8.)

---

## (a) Official organizer-confirmed requirements (public pages, 2026-11-02)

Every item below was read verbatim on at least one of the two official pages on 2026-11-02.
"Evidence needed" = what the owner must retain/link to prove compliance.

### A-01 — Event format, prize pool, one track per project

- **Requirement:** Virtual, worldwide event; free to enter **if selected**; **$1,000,000** total
  cash prize pool across two tracks; **every project enters one track**.
- **Exact page text:** "$1,000,000 in total prizes. Every project enters one track."
- **Evidence needed:** portal track selection screenshot/record showing exactly one track
  (`Indie Developer`); submission receipt.
- **Sources:**
  - `https://dev.meta.ai/events/global-hackathon` ("Participant Tracks", accessed 2026-11-02).
  - `https://cerebralvalley.ai/e/meta-ai-developer-hackathon` ("Participant Tracks", accessed 2026-11-02).

### A-02 — Indie Developer track definition + judging descriptor (FINAL judging, unweighted)

- **Requirement:** Indie track is "For individual builders and students."
- **Judging descriptor (full official text, no weights published):**
  "Judged on creativity, technical ambition, and whether it works."
- **What this is NOT:** not a percentage rubric; not Impact/Tooling/Demo/Depth — those
  weights appear nowhere on either official page (full-text search 2026-11-02 returned zero hits
  for scoring/percentages/video/repository/license).
- **Evidence needed:** portal Track field = Indie Developer; demo proves all three descriptor
  elements (creative use, ambitious build, working run). Map each descriptor element to a
  timestamped demo moment plus a runnable judge path.
- **Sources:** both URLs above, Track 1 / Indie developer track sections (accessed 2026-11-02).

### A-03 — Startup track descriptor (context only; NOT our track)

- **Requirement (for contrast):** "For teams and founders building a real product.
  Judged on technical execution and whether it holds up in production."
- **Evidence needed:** none for this entry except proof it did **not** enter this track
  (portal Track field).
- **Sources:** both URLs above, Track 2 / Startup track sections (accessed 2026-11-02).

### A-04 — Project themes (both tracks)

- **Requirement:** every project should fit one of two themes (selection criterion A-08
  explicitly scores theme fit).
- **Theme 1 — Build for Your World:** "Bring Meta's models into your domain. Solve a problem
  you know firsthand, free up time and mental space, and make something possible that wasn't before."
- **Theme 2 — Push the Frontier:** "Use Meta's models to tackle challenges in software, robotics,
  manufacturing, energy, materials and beyond. Give a machine a new capability, accelerate a
  scientific experiment, or unlock a better way to understand and control a physical system. Show us
  what becomes possible when these models meet the real world."
- **Evidence needed:** portal Theme field(s) + one-paragraph theme-fit statement per theme claimed;
  OpenBridge claims Primary Push the Frontier (Meta-composed TV panel driving a real vacuum)
  per `COMPLIANCE_CHECKLIST.md:15` — that mapping itself is a repo claim, not an organizer confirmation.
- **Sources:** both URLs above, "Project Themes" sections (accessed 2026-11-02).

### A-05 — Permitted Meta tooling direction (models + coding agent + open weights)

- **Requirement (directional, not an exhaustive allow-list):** build with Meta's newest models.
- **dev.meta.ai text:** "Use the Muse Spark series, Muse Image and SAM 3.1 through Meta Model API,
  run Meta open weights models, and code faster with Muse Code agentic coding agent."
- **Cerebral Valley text:** "Use the Muse Spark series, **Muse Wonder**, Muse Image and SAM 3.1
  through Meta Model API, run Meta open weights models, and code faster with Muse Code coding agent."
  (Muse Wonder appears **only** on the Cerebral Valley page — discrepancy flagged, not resolved.)
- **Evidence needed:** submission "Meta AI usage" statement naming each Meta model/API actually
  invoked at runtime with receipts (API receipts, pinned digests, run logs); keep dev-time assistants
  out of the runtime claim (repo asserts Meta-only runtime per `COMPLIANCE_CHECKLIST.md:22`, to be
  proven by its own tests, not by organizer confirmation).
- **Sources:** both URLs above, "About the Hackathon" sections (accessed 2026-11-02).

### A-06 — Key dates (all official dates on one table)

| Milestone | Official date/time | Evidence needed |
|---|---|---|
| Applications open | Oct 13, 9:00 AM ET | N/A (past; acceptance record proves selection) |
| Applications deadline | Oct 25, 11:59 PM ET, or earlier if 20,000 spots filled | acceptance notification |
| Approval notification | by Oct 26, 9:00 AM ET | approval email/record |
| Hackathon begins | Oct 26 (kickoff livestream) | N/A |
| Workshops + Discord office hours | Oct 27 – Nov 4 | N/A |
| **Project submissions due** | **Nov 4, 9:00 PM ET** | **timestamped submission receipt before the cutoff** |
| Judging | Nov 4 – Nov 8 | N/A (organizer window) |
| Closing ceremony / winners | Nov 9 (live finals, winners announced) | N/A |

- **Change clause:** "*Dates may be subject to change at Meta's sole discretion. Any change will
  be posted on this page.*" Evidence needed: re-check both pages on submission day and screenshot them.
- **Sources:** both URLs above, "Key Dates" sections (accessed 2026-11-02).

### A-07 — Participation cap, rolling review, early close

- **Requirement:** maximum **20,000 accepted applicants**; applications evaluated on a rolling basis;
  organizers may close the portal immediately once the cap is satisfied, even before the posted deadline.
- **Evidence needed:** acceptance record; no action now except confirming the entrant was selected.
- **Sources:** both URLs above, "Apply Now" sections (accessed 2026-11-02).

### A-08 — APPLICATION-selection criteria (NOT final-project judging) — two criteria, equal weight

- **Requirement (selection only):** "We review every application against two criteria, using only your
  answers on the application form: 1. Your project idea: how clear and feasible your proposed project
  is, and how well it fits one of the two project themes. 2. Your technical skill: the technical skill
  shown in the AI project you describe, including what you built and the techniques you used. Links to
  your GitHub, LinkedIn or a shipped product help us verify your experience and skill but are not required."
- **Weighting:** "Both criteria are weighted equally." Cut-offs: eligible applications meeting minimum
  scoring cut-offs accepted automatically up to 20,000; others accepted by score if space allows.
  "Answers to questions 13 to 16 help us improve our developer programs and are not used in selection."
- **Evidence needed:** none for final submission (this gates entry, not prizes); retain acceptance proof.
  **Do not cite these two criteria as the final-project rubric.**
- **Sources:** both URLs above, "How Applications are Reviewed" sections (accessed 2026-11-02).

### A-09 — Application integrity

- **Requirement:** "Duplicate applications, false identity information or spam will be disqualified
  at Sponsor's sole discretion."
- **Evidence needed:** single truthful application; submit from the owner's own account
  (repo standing rule per `COMPLIANCE_CHECKLIST.md:29`).
- **Sources:** both URLs above (accessed 2026-11-02).

### A-10 — Geographic / sanctions ineligibility (organizer-confirmed exclusions)

- **Requirement:** "Open worldwide, except in countries where local law prohibits participation or the
  receipt of an award. Void where prohibited by law." Ineligible: (i) targets of US/EU/UN/UK trade
  sanctions or export controls; (ii) persons acting for such targets; (iii) persons/organizations
  organized or located in **Belarus, China, Russia, Ukraine, Syria**, or any comprehensively sanctioned
  country/region (**Crimea, Donetsk, Luhansk regions of Ukraine, Cuba, North Korea, Iran**).
- **Evidence needed:** owner self-certification of residency/organization location + sanctions-screen
  note dated before submission; no repo file can prove this — it is an owner attestation.
- **Sources:** both URLs above, eligibility bullets (accessed 2026-11-02).

### A-11 — Employment / affiliation ineligibility (organizer-confirmed exclusions)

- **Requirement:** "Employees, contractors, and interns of Meta and Cerebral Valley,
  government-affiliated individuals, and members of their immediate families (spouse, domestic partner,
  parents, legal guardian, legal ward, children, siblings and each of their respective spouses) and
  individuals living in the same household as such individuals, are not eligible."
- **Evidence needed:** owner self-certification that no exclusion applies, dated before submission.
- **Sources:** both URLs above, eligibility bullets (accessed 2026-11-02).

### A-12 — Official Rules acceptance (the binding document lives in the portal)

- **Requirement:** "Official Rules will be published before the Hackathon begins on October 26, 2026
  and must be accepted by the selected participants." A linked "Application Overview and Event Waiver"
  exists at `/waiver` but returned only a JS shell on 2026-11-02 (content UNKNOWN — see U-01).
- **Evidence needed:** dated screenshot/export of the **accepted** Official Rules text + acceptance
  record (account, timestamp); every OPEN item in Section (e) is resolved against this document, not
  against this analysis file.
- **Sources:** both URLs above (accessed 2026-11-02); waiver URL fetched 2026-11-02 with no usable body.

### A-13 — Inference-partner support (NOT a requirement)

- **Organizer-published fact (Cerebral Valley page only):** Baseten ($100 credits + 2M TPM to select
  participants), Modal ($100 credits), Fireworks ($100 credits + workshop) for Meta open-weight models.
- **Evidence needed:** none unless the entry claims partner credits — then keep the grant receipt.
- **Source:** `https://cerebralvalley.ai/e/meta-ai-developer-hackathon` ("Partners", accessed 2026-11-02).

### A-14 — What the official public pages do NOT confirm (verified absence, 2026-11-02)

Full-text search of both dumped pages for `scor*, rubric, weight, percent, video, repositor*,
licen*e, new work, pre-existing, bonus, viral, community vote` returned **no** final-rubric
percentages, video mandate, repository mandate, license mandate, new-work rule, or bonus award names.
Those items live in Sections (b)/(c)/(e) only. Do not present them as organizer-confirmed.

---

## (b) Participant-guide requirements (NOT organizer-confirmed on public pages)

Source chain: the repo checklist reports a **participant-provided Cerebral Valley Guide** (§§4, 7, 8, 9)
plus a Discord clarification and a 1-Nov organizer clarification supplied by the owner.
The analyst did **not** have the Guide body or the Discord/clarification bodies — only the checklist's
characterization of them. Treat every G-item as **unverified-against-source** until the owner opens the
Guide/portal and quotes it verbatim.

### G-01 — Weighted final rubric: Impact 30 / Meta tooling 25 / Demo 25 / Technical depth 20 [GUIDE ONLY]

- **Claimed requirement:** "Scoring: impact 30 / Meta tooling 25 / technical depth 20 / demo 25"
  per `COMPLIANCE_CHECKLIST.md:17`, attributed to "Participant-provided Cerebral Valley Guide,
  Judging Rubric, §8".
- **Label variance flagged:** the task brief phrases the 25% slice as "Creative/substantive Meta AI
  tooling" while the checklist says "Meta tooling". The Guide's verbatim label is UNKNOWN.
- **NOT on official pages:** verified absent 2026-11-02 (see A-14).
- **Evidence needed:** (1) verbatim screenshot/quote of Guide §8 with weights, sub-criteria, and
  tie-breaks; (2) per-criterion evidence map (Impact→users/outcomes; Tooling→Meta receipts;
  Demo→video + live run; Depth→architecture/tests/ablations). Until (1) exists, optimize for both
  the one-sentence official Indie descriptor (A-02) and this claimed weighting.
- **Source:** `COMPLIANCE_CHECKLIST.md:17` (accessed via file read 2026-11-02).

### G-02 — Demo video required, ~3 minutes [GUIDE ONLY]

- **Claimed requirement:** "Three-minute demo video required" per `COMPLIANCE_CHECKLIST.md:18`,
  attributed to "Guide, §7 Submission Process". Storyboard assumes ~180 s
  per `COMPLIANCE_CHECKLIST.md:36`; submission draft describes a rebuilt fallback cut + srt +
  thumbnail with physical footage explicitly NOT claimed per `SUBMISSION_FIELDS_DRAFT.md:29-32`.
- **NOT on official pages:** verified absent 2026-11-02.
- **Evidence needed:** (1) Guide §7 verbatim text (required vs. optional, max duration, file/hosting
  spec, resubmission rule); (2) portal upload confirmation; (3) video + captions + thumbnail files
  with duration proof. Confirm max duration before final edit.
- **Sources:** `COMPLIANCE_CHECKLIST.md:18,35-36`; `SUBMISSION_FIELDS_DRAFT.md:29-34,57-59`.

### G-03 — Public repository required; source-available license claimed acceptable [GUIDE ONLY]

- **Claimed requirement:** "Public repository required" per `COMPLIANCE_CHECKLIST.md:19`, attributed
  to "Guide, §§4 and 7". Attached participant-supplied clarification states "OSI-approved license not
  required; a public source-available license is acceptable if judges can run the demo"
  (same line; expanded at `COMPLIANCE_CHECKLIST.md:41-44`).
- **Current repo license posture (repo facts, not organizer approval):** PolyForm Strict 1.0.0 at HEAD
  with a scoped evaluation permission; MIT at release tag v0.2.0; history file cited —
  per `COMPLIANCE_CHECKLIST.md:43-44` and `SUBMISSION_FIELDS_DRAFT.md:16-19`.
- **NOT on official pages:** verified absent 2026-11-02. The clarification body itself was not inspected.
- **Evidence needed:** (1) Guide §§4,7 verbatim; (2) dated export of the clarification message;
  (3) portal license-field screenshot; (4) repo public + judge run path green on a clean clone.
- **Sources:** `COMPLIANCE_CHECKLIST.md:19,37,41-44`; `SUBMISSION_FIELDS_DRAFT.md:14-19`.

### G-04 — New work + disclosed pre-existing contributions [GUIDE ONLY]

- **Claimed requirement:** "New work and clear pre-existing contributions" per `COMPLIANCE_CHECKLIST.md:20`,
  attributed to "Guide §4 + Discord clarification". Provenance file: `CONTRIBUTIONS.md` (cited, body not
  in assigned scope — not verified here).
- **Repo hygiene claimed:** merges only, no force-push, no rebase of pushed branches, no history rewrite
  per `COMPLIANCE_CHECKLIST.md:23`.
- **Evidence needed:** (1) Guide §4 verbatim (hackathon-window rule, pre-existing disclosure format);
  (2) `CONTRIBUTIONS.md` attached to the submission with dates; (3) commit history showing windowed work.
- **Source:** `COMPLIANCE_CHECKLIST.md:20,23,39`.

### G-05 — Bonus awards exist with Guide §9 conditions [GUIDE CLAIM, INTERNALLY CONTESTED]

- **Checklist claim:** "Bonus awards and conditions" GUIDE CONFIRMED per Guide §9, naming
  "Most Viral, Open Weights, Community Vote, Agentic, Creative Build" (`COMPLIANCE_CHECKLIST.md:26`).
- **Direct conflict:** `BONUS_STRATEGY.md:3-8` states bonus criteria are **unannounced** (T-P summary
  only, ~Nov 10), award names are **provisional T-P labels (unconfirmed on official pages)**,
  eligibility is the organizers' sole determination, and "nothing here is organizer-confirmed"
  (`BONUS_STRATEGY.md:72-76`). **Both cannot be fully true; the Guide §9 body resolves it.**
- **NOT on official pages:** verified absent 2026-11-02 (no bonus names anywhere on either page).
- **Evidence needed:** Guide §9 verbatim (names, conditions, proof artifacts, deadlines); portal bonus
  opt-in screenshots; per-bonus receipts (open-weight digests, agentic run logs, viral/community metrics
  only if authentically earned — no fabricated engagement per `BONUS_STRATEGY.md:59-62`).
- **Sources:** `COMPLIANCE_CHECKLIST.md:26`; `BONUS_STRATEGY.md:3-8,72-76`; `SUBMISSION_FIELDS_DRAFT.md:60`.

### G-06 — Submission is a DRAFT; owner submits; portal-only rules not assumed [GUIDE PROCESS]

- **Claimed state:** "DRAFT ONLY. No portal submission made. Owner completes + submits before
  4 Nov 9 PM ET. Portal-only rules were NOT assumed" per `SUBMISSION_FIELDS_DRAFT.md:3-5`.
- **Draft fields (not requirements):** Name OpenBridge; Tagline "One AI. Many devices. New possibilities.";
  Track Indie Developer; Primary Push the Frontier; Secondary Build for Your World; repo URL; release v0.2.0;
  per `SUBMISSION_FIELDS_DRAFT.md:9-19`.
- **Evidence needed:** completed portal fields + submission receipt + SUBMITTED flag report-back
  per `SUBMISSION_FIELDS_DRAFT.md:63-65`.
- **Source:** `SUBMISSION_FIELDS_DRAFT.md:1-65`.

---

## (c) Third-party reports (NOT authoritative — never cite as rules)

| ID | Claim | Reported in | Why it is not a requirement |
|---|---|---|---|
| T-01 | "One track, one representative" | `COMPLIANCE_CHECKLIST.md:16` (labels the representative clause T-P) | Official pages confirm one track per project (A-01) but say nothing about representatives. |
| T-02 | Entrants own project; broad organizer license; no confidentiality | `COMPLIANCE_CHECKLIST.md:24` (marked T-P ONLY) | No IP/license text on public pages; binding text is the accepted Official Rules (A-12). |
| T-03 | Organizer license includes name/likeness; confirm exact scope | `COMPLIANCE_CHECKLIST.md:30` (marked T-P) | Same as T-02 — portal-only verification. |
| T-04 | Bonus criteria unannounced; ~Nov 10 timing | `BONUS_STRATEGY.md:4-5` (marked T-P summary only) | Conflicts with G-05's Guide-§9 claim; Guide body decides. |
| T-05 | Bonus names provisional/unconfirmed; open-weight named-model conditions suggested by "T-P kit" | `BONUS_STRATEGY.md:4-8,39-41` | Explicitly labeled unconfirmed; portal decides. |
| T-06 | Third-party rules summary generally | `COMPLIANCE_CHECKLIST.md:7-9` ("labeled T-P, not authoritative") | Checklist itself disclaims authority. |

**Evidence needed for all T-items:** replace with the accepted Official Rules / Guide / portal verbatim
text before the deadline; until then, cite as "third-party report, unverified" or not at all.

---

## (d) Recommendations (analyst opinion — NOT requirements)

Each R-item is advice for maximizing eligibility and judging under uncertainty. None is organizer-confirmed.

- **R-01 — Satisfy both rubrics.** Structure the submission to win the official one-sentence Indie
  descriptor (A-02: creativity, technical ambition, whether it works) AND the claimed Guide weighting
  (G-01). Evidence map: creativity→Meta-composed controls narrative; ambition→multi-device verified
  scope; works→clean-clone judge run + video. Basis: A-02 + G-01.
- **R-02 — Resolve the Guide §8/§9 conflict first.** Open Guide §§7–9 in the portal and quote them
  verbatim into the submission record before locking the video edit and bonus opt-ins. Basis: G-01/G-05 conflict.
- **R-03 — Keep the repository public and runnable.** Preserve the `JURY_START_HERE.md` 5-minute judge
  path (clone → unit suite → `judge demo` → server) per `JURY_START_HERE.md:35-47`; do not let license
  edits break the judge run. Basis: G-03.
- **R-04 — Declare the submitted revision's license explicitly.** State both the release-tag license and
  the HEAD license in the portal exactly as drafted (`SUBMISSION_FIELDS_DRAFT.md:16-19`) and attach the
  evaluation-permission file; screenshot the portal license field. Basis: G-03 + U-03.
- **R-05 — Attach CONTRIBUTIONS.md and keep history clean.** Disclose pre-existing work with dates;
  no force-push, no rebase of pushed branches, no backdated commits (repo hygiene per
  `COMPLIANCE_CHECKLIST.md:23`). Basis: G-04.
- **R-06 — Confirm video spec before the final edit.** Duration cap, file/hosting, captions, and
  resubmission rule are all UNKNOWN until Guide §7 + portal are read (U-05). Do not claim physical
  footage that does not exist (`SUBMISSION_FIELDS_DRAFT.md:29-32`). Basis: G-02.
- **R-07 — Claim only inspected Meta usage.** Name each runtime Meta model with its receipt; keep
  build-time-only contributions (e.g., theme CSS per `BONUS_STRATEGY.md:44-51`) labeled as build-time,
  never as runtime integration. Do not add decorative model calls for eligibility. Basis: A-05 + G-01.
- **R-08 — Treat bonuses as opt-in candidates, never as promises.** Pursue Agentic + Open Weight on
  existing receipts, Community on the same materials, Viral only with owner-authorized authentic posting,
  Creative honestly skipped — per the strategy's own verdicts (`BONUS_STRATEGY.md:72-76`). No fabricated
  engagement or votes. Basis: G-05.
- **R-09 — Submit early from the owner account; keep the receipt.** Deadline Nov 4, 9:00 PM ET (A-06);
  portal editability after submit is UNKNOWN (U-06). Screenshot every portal page. Basis: A-06/A-09/G-06.
- **R-10 — Self-certify exclusions in writing.** Record dated owner attestations for A-10 (sanctions/
  geography) and A-11 (employment/affiliation) before submitting. Basis: A-10/A-11.

---

## (e) Unknown / portal-only requirements (verify in accepted Rules + portal before Nov 4, 9 PM ET)

Every U-item is **UNKNOWN** on public evidence. Each names the exact verification step.

| ID | Unknown item | Why unknown | Exact verification step (owner, before deadline) |
|---|---|---|---|
| U-01 | Full Official Rules text + Event Waiver body | Promised "before Oct 26" (A-12); waiver URL returned only a JS shell on 2026-11-02 | Sign in → open accepted Official Rules + `…/waiver` → export full text with URL + timestamp → file with submission record. |
| U-02 | Entrant eligibility exclusions (age, residency, employment, Meta ties) | Public pages cover sanctions + employment (A-10/A-11) but checklist marks residual exclusions OPEN (`COMPLIANCE_CHECKLIST.md:30`) | Read accepted Rules eligibility section → self-certify each exclusion → note any age/ID verification. |
| U-03 | Organizer license scope (entry, name, likeness; duration; publicity) | T-P only (T-02/T-03); checklist OPEN (`COMPLIANCE_CHECKLIST.md:31`) | Read accepted Rules IP/license clause verbatim → record scope + duration → confirm submitted-revision license compatibility (G-03). |
| U-04 | Disputes / governing law / audit rights | Not on public pages; checklist OPEN (`COMPLIANCE_CHECKLIST.md:32`) | Read accepted Rules disputes clause → record forum, law, and any judging-audit rights. |
| U-05 | Video: required? max duration? spec? resubmission? | Guide §7 claimed (G-02) but body uninspected; checklist OPEN (`COMPLIANCE_CHECKLIST.md:33,36`) | Open Guide §7 + portal upload field → record required/optional, cap seconds, format/hosting, caption rules → screenshot → only then lock the edit. |
| U-06 | Submission editability after submit (video/repo link updates) | Not on public pages; checklist OPEN (`COMPLIANCE_CHECKLIST.md:33`) | In portal, locate edit/replace policy + versioning rule → screenshot → plan a buffer submission + final update if allowed. |
| U-07 | Bonus names, conditions, proof, deadlines | G-05 vs T-04/T-05 conflict; nothing on public pages | Open Guide §9 + portal bonus opt-ins → record verbatim names/conditions/deadlines → opt in only where receipts exist. |
| U-08 | Open-weight bonus proof standard (self-hosted quant OK? partner attestation? Llama-only counts?) | Flagged in `BONUS_STRATEGY.md:39-41`; no public rule | Read bonus rule verbatim → record accepted proof (digests, run logs, hardware attestation) → attach. |
| U-09 | Community/gallery voting rules (verified accounts, format, deadline, anti-fraud) | `BONUS_STRATEGY.md:64-70` + `SUBMISSION_FIELDS_DRAFT.md:60` flag as portal-only | Open gallery/voting page → record voter eligibility, window, format, fraud rules → screenshot. |
| U-10 | Viral/engagement measurement window + permitted promotion | `BONUS_STRATEGY.md:53-62` blocked on owner auth; no public rule | Read bonus rule → record metric, window, permitted channels → post only from participant accounts, no automation. |
| U-11 | Guide §§4/7/8 verbatim (weights, sub-criteria, tie-breaks, new-work window, repo spec) | Checklist characterizations only (G-01–G-04); bodies never inspected | Open the participant Guide in the portal → quote §§4/7/8 verbatim with screenshots → reconcile against this file. |
| U-12 | Submission field set + release-pack attachment format | Draft only (G-06); portal fields unseen | Open portal submission form → record every required/optional field + attachment spec → fill from draft, screenshot receipt. |

**Close-out rule:** this analysis is superseded the moment the owner exports the accepted Official Rules
and Guide §§4/7/8/9. Until then, Sections (b) and (c) are claims, Section (e) is UNKNOWN, and only
Section (a) may be called organizer-confirmed.

---

## Evidence index (every material claim → its source)

- Event identity, tracks, themes, tooling direction, dates, cap, selection criteria, exclusions,
  Rules-acceptance, change clause, judging window, partners: both URLs in §(a), accessed 2026-11-02.
- Scoring percentages + Guide §8: `COMPLIANCE_CHECKLIST.md:17`.
- Video mandate + Guide §7 + 180 s assumption: `COMPLIANCE_CHECKLIST.md:18,35-36`;
  `SUBMISSION_FIELDS_DRAFT.md:29-34,57-59`.
- Public repo + §§4/7 + license clarification: `COMPLIANCE_CHECKLIST.md:19,37,41-44`;
  `SUBMISSION_FIELDS_DRAFT.md:14-19`.
- New work + CONTRIBUTIONS.md + history hygiene: `COMPLIANCE_CHECKLIST.md:20,23,39`.
- Bonus Guide-§9 claim: `COMPLIANCE_CHECKLIST.md:26`; bonus unannounced/provisional counter-claim:
  `BONUS_STRATEGY.md:3-8,72-76`; per-bonus verdicts: `BONUS_STRATEGY.md:10-70`.
- T-P disclaimers: `COMPLIANCE_CHECKLIST.md:7-9,16,24,30`; `BONUS_STRATEGY.md:4-5,39-41`.
- Draft-only submission state + fields: `SUBMISSION_FIELDS_DRAFT.md:3-5,9-19,63-65`.
- Judge run path: `JURY_START_HERE.md:35-47`; claim-status vocabulary (context):
  `CLAIM_EVIDENCE_MATRIX.md:5-20`.
- Waiver content UNKNOWN: `https://cerebralvalley.ai/e/meta-ai-developer-hackathon/waiver`
  fetched 2026-11-02 (JS shell only).

*No awards, votes, metrics, model outputs, or organizer approvals are claimed in this file.
Unknowns are marked UNKNOWN with exact verification steps per the task contract.*
