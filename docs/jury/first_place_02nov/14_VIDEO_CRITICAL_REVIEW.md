# 14 — Independent critical video review (02 Nov 2026)

Scope: the v2 jury cut described in `docs/jury/VIDEO_BUILD_V2.md` (159.33 s,
1280x720, 30 fps, H.264 yuv420p, CRF 23, **silent**, 13.4 MB, + burned EN
subtitles + `video_v2/narration.srt` + thumbnail + SHA256SUMS + scene map;
`docs/jury/VIDEO_BUILD_V2.md:3-7`), built by the committed script
`scripts/video/build_jury_video.py` (`docs/jury/VIDEO_BUILD_V2.md:7-8).
I also reviewed the EDL source plan (`docs/jury/VIDEO_IRL_PLAN.md:39-58`),
the storyboard it instantiates (`docs/jury/DEMO_STORYBOARD_FINAL.md:10-18`),
the narration (`docs/jury/DEMO_NARRATION.md:11-19`), and the stills manifest
(`docs/jury/MEDIA_MANIFEST_V2.json:1`). I did NOT modify, re-render, or
re-encode any video artifact. No video bytes were opened in an editor; this
review judges the build doc + plan + manifests against the storyboard's own
proof column. Where the build doc and the storyboard conflict, actuals bind
(`docs/jury/VIDEO_BUILD_V2.md:78`).

## Verdict in 30 seconds

The cut is honest and reproducible — every input is real, rev-labeled, and
checkable — but it is a **verified-dispatch film, not a motion film**, at
159 s instead of the storyboard's 175–180 s. Beat 3 proves install → press →
dispatch → oracle → revoke; it does not show the vacuum moving, and it says so
on the close card (`docs/jury/VIDEO_BUILD_V2.md:39-41,71-73`). Beat 4 proves
the watch chain by stills + receipt, with "no camera footage" labeled
(`docs/jury/VIDEO_BUILD_V2.md:74-75`). Nothing is faked; two beats are thinner
than the storyboard promised. Fix list below is ordered by jury impact.

## Shot-by-shot: proves vs claims

Conventions: PROVES = a stranger can verify it from the frame + cited receipt.
CLAIMS = the narration/label asserts it. GAP = claim exceeds proof (must fix
or relabel). All timecodes are EDL/source values from
`docs/jury/VIDEO_IRL_PLAN.md:10-16,43-53` and build §3
(`docs/jury/VIDEO_BUILD_V2.md:45-52`).

### Title + suite + checks + replay (fallback skeleton, ~0–32 s region)

| Segment | PROVES | CLAIMS | GAP? |
|---|---|---|---|
| Title card ("Jury Cut / Final FRONTIER · with real-device footage" + honesty footer; `docs/jury/VIDEO_BUILD_V2.md:32-33`) | Film identity + honesty framing | "Real-device footage" present | No — IRL beats deliver it (EDL 1–9) |
| Suite run card (`video_v2/suite_run.txt`: 2096 tests, 297.8 s, exit 0; `docs/jury/VIDEO_BUILD_V2.md:14-16`) | 2096 green on the stamped lot-branch commit | Test health at record time | No, if the card shows the commit SHA. VERIFY: card must name the lot-branch rev, not `dd669c2` (replay's rev), or a stranger will conflate them |
| Check + replay-smoke cards (`check_run.txt`, `demo_smoke_run.txt`; `docs/jury/VIDEO_BUILD_V2.md:16-18`) | Fallback check PASS + replay smoke PASS | Safe subset reproduces | No |
| Replay `video_v2/replay_video/*.webm` with TRUE source rev overlay (`recorded rev dd669c2`; `docs/jury/VIDEO_BUILD_V2.md:19-20,76-77`) | UI flow as of `dd669c2` | Nothing current | No — overlay is the correct honesty call; predates Ask-hero follow-up #175 and says so |

### Beat 3 — the breakthrough (EDL 1–6 + S5b/S5c stills)

| # | Segment (source TC, speed) | PROVES | CLAIMS | GAP? |
|---|---|---|---|---|
| EDL-1 | 183541 t=30–34 @1x: Ask "start vacuum" THINKING + comet (`docs/jury/VIDEO_IRL_PLAN.md:45`) | A real Ask request rendered on the real TV | Request accepted | No |
| EDL-2 | 183541 t=40–46 @1.5x: inference comet (`docs/jury/VIDEO_IRL_PLAN.md:46`) | Inference took visible time | "Meta inference" (via provenance bar) | No, if the bar names model id + digest from the take (`docs/jury/DEMO_NARRATION.md:33`); VERIFY bar text on the QA sheet |
| EDL-3 | 182957 t=48–54 @1x: START press framing, Start highlighted + remote, `tx-8abdd1eb` (`docs/jury/VIDEO_IRL_PLAN.md:47`, `docs/jury/VIDEO_IRL_PLAN.md:27-30`) | Manual-press framing on camera in the attempt-1 window | START dispatched | No — strongest new evidence in the film; keep @1x (sacred per `docs/jury/VIDEO_IRL_PLAN.md:41`) |
| EDL-4 | 185018 t=8–12 @1x: DOCK press framing, `tx-63ee07451c4099ce` (`docs/jury/VIDEO_IRL_PLAN.md:48`) | Manual DOCK press framing | DOCK dispatched | No |
| EDL-5 | 185018 t=16–20 @2x: vacuum cutaway, labeled STATIC (`docs/jury/VIDEO_IRL_PLAN.md:49`) | The vacuum exists in the room | Nothing about motion (correctly) | No — the STATIC label is mandatory; without it this shot implies motion |
| EDL-6 | 185018 t=26–29.5 @1x: "Dock vacuum: done, verified" + activity log 18:50:28 (`docs/jury/VIDEO_IRL_PLAN.md:50`) | Receipt + log on screen | Verified dispatch | No |
| Stills | s5b ×3 (`tx-4a96f8f6`) + s5c ×3 (`tx-63ee07451c`), each frame carrying its repo path (`docs/jury/VIDEO_BUILD_V2.md:26-28`) | 31-Oct press→receipt→revoke chain + 01-Nov manual chain | Full chain incl. revoke→deny | No — repo-path-on-screen is the right provenance call |
| Oracle | standby→goto_charge for `tx-63ee07451c4099ce` (`docs/jury/VIDEO_IRL_PLAN.md:23-24`) | The drive command executed | NOT visible motion | **Structural gap (disclosed):** "no sampled IRL frame shows the vacuum moving; motion-scan verified" (`docs/jury/VIDEO_BUILD_V2.md:71-73`). The film is correct to claim DISPATCH VERIFIED + oracle only |

### Beat 4 — watch chain (stills + receipt)

| Segment | PROVES | CLAIMS | GAP? |
|---|---|---|---|
| Watch ×3 stills + `tx-5b326915` (`docs/jury/VIDEO_BUILD_V2.md:26-28`) | Controls rendered (owner-confirmed), one EXECUTED, TV 23→24 read back (`docs/evidence/s6-watch-tv-volume-01nov.md:15-25`) | Cross-device control from the wrist | No, **provided** the "no camera footage" label stays on screen (`docs/jury/VIDEO_BUILD_V2.md:74-75`). A jury that misses the label will assume footage exists |
| Missing | — | — | Camera run still owner-pending (`docs/jury/VIDEO_BUILD_V2.md:75`); denial-by-absence (not machine-denied re-press) per `docs/evidence/s6-watch-tv-volume-01nov.md:26-38` must not be narrated as "deny verified" without the qualifier |

### Beat 5 — safety (EDL 7–8 + refusal still)

| # | Segment | PROVES | CLAIMS | GAP? |
|---|---|---|---|---|
| EDL-7 | 183952 t=15–20 @1x: "Dock vacuum: Unavailable: lease stale" (`docs/jury/VIDEO_IRL_PLAN.md:51`) | Adverse outcome shown on the real TV | Honesty under failure | No — showing the adverse is the film's most jury-credible 5 seconds |
| EDL-8 | 185018 t=30–32.5 @1x: revoke → NOT PAIRED (`docs/jury/VIDEO_IRL_PLAN.md:52`) | Revocation visibly takes effect | Revocation works | No |
| Still | `refusal_channel.png` (seeded-UI shot, payload is a real refusal; `docs/jury/DEMO_STORYBOARD_FINAL.md:40`) | Refusal renders first-class | Refusal UX | No, if labeled seeded-UI per the manifest row |

### B-roll + scorecard + close

| Segment | PROVES | CLAIMS | GAP? |
|---|---|---|---|
| EDL-9 (optional) | 183541 t=80–82: "Pause vacuum: done, verified" — real on screen but **untranscripted, no tx** (`docs/jury/VIDEO_IRL_PLAN.md:31-34,53`) | Every button live-verifies (B-roll only) | **Trap:** any tx caption on this shot would be fabrication. Ship with NO tx caption or drop it |
| Scorecard (`docs/jury/VIDEO_BUILD_V2.md:34-38`) | S8 4→0 unsafe on 48 held-out ($0 local); strict-rescore analysis on record; ModelStudy48 rules 36.1% vs Llama 22.2% loss published; F90 1128 ops green; Glimmer 7× OOM reported | Measured, not claimed | No — the loss + OOM on the card is correct; cutting either would weaken trust |
| Close (`docs/jury/VIDEO_BUILD_V2.md:39-41`) | 3 proof rows (both tx ids) + motion GAP row + repo link + this doc's path | Complete honest summary | No |

### Craft verification (from the build doc, not re-tested by me)

`ffprobe`: h264/720p/yuv420p/30fps/159.33 s/ONE stream/no audio/14040282 bytes
(`docs/jury/VIDEO_BUILD_V2.md:56-57`); 12-frame QA + 2 full-res frames, bars-top /
subs-bottom no overlap (`docs/jury/VIDEO_BUILD_V2.md:58-60`); redaction sweep
clean, launcher artwork + bare-foot frame cut at EDL stage
(`docs/jury/VIDEO_BUILD_V2.md:61-64`); SHA256SUMS + 29-segment scene map
(`docs/jury/VIDEO_BUILD_V2.md:65-67`). I did not re-run ffprobe (no builds per
task scope) — treat as BUILD-DOC-ASSERTED, stranger-verifiable in one command.

## Fixes, by priority

**P0 — jury-trust blockers (fix before any portal upload):**

1. **Keep the motion GAP row on the close card, verbatim.** Dropping it turns
the film's most honest moment into an implied motion claim the footage cannot
support (`docs/jury/VIDEO_BUILD_V2.md:39-41,71-73`).
2. **EDL-9: no tx caption or cut it.** The Pause-verified frame is real but
untranscripted (`docs/jury/VIDEO_IRL_PLAN.md:31-34`). A tx caption here is the
only easy fabrication in the timeline.
3. **EDL-5 STATIC label must survive compression.** At 720p CRF 23 the 2 s @2x
cutaway is the shot most likely to be misread as motion. Verify legibility on
the QA sheet (`docs/jury/VIDEO_BUILD_V2.md:58-60`); if borderline, extend to
3 s @1.5x.
4. **Beat-4 "no camera footage" label must be on screen, not just in the doc.**
The stills + receipt are strong; an unlabeled beat invites a "staged footage"
attack in Q&A (`docs/jury/VIDEO_BUILD_V2.md:74-75`).

**P1 — strengthen the first-place case:**

5. **Suite card: print the lot-branch SHA next to 2096.** The replay overlay
says `dd669c2` while the suite ran on lot branch `718b401`
(`docs/jury/VIDEO_BUILD_V2.md:3,15-20`). One missing SHA invites a "which
revision?" question; two printed SHAs end it.
6. **EDL-2 bar: print model id + digest from the take** per
`docs/jury/DEMO_NARRATION.md:33`. "Meta inference" without a model string is
the film's softest Meta-attribution moment.
7. **Add the R1 repeat to the Beat-4 caption** (R1 22→23 + R4 23→24;
`docs/evidence/s6-watch-tv-volume-01nov.md:40ff` + R4 lines 15–25). "n=1"
is the cheapest attack on S6; "R1 + R4" defuses it for one line of text.
8. **Duration honesty:** the film is 159 s; the storyboard aspires to 175–180 s
(`docs/jury/VIDEO_BUILD_V2.md:78`). If the portal requires ~180 s, confirm the
max/min before upload (`docs/jury/COMPLIANCE_CHECKLIST.md:36`) — do NOT pad
with slow-mo or repeated shots to hit 180.

**P2 — polish if owner time allows:**

9. **Owner-pending camera run for S6** (press + effect in one frame;
`docs/jury/DEMO_PHYSICAL_RUNBOOK.md:60-73`). Highest marginal value of any
new footage; unlocks dropping the "no camera footage" label.
10. **Vacuum-motion take** (undocked, safe area, timestamped camera;
`docs/jury/DEMO_PHYSICAL_RUNBOOK.md:35-52`). Only footage that upgrades Beat 3
from verified-dispatch to motion; never simulate it.
11. **Refusal-timeline live-UI take** to replace the seeded-UI still
(`docs/jury/DEMO_STORYBOARD_FINAL.md:40`). Low value; the still is already
honest.

## What the film must never become

No terminal walls, no benchmark tables on screen (scorecard still only), no
mock-ups substituted for dropped beats (`docs/jury/DEMO_STORYBOARD_FINAL.md:55-59`).
Any beat without its listed proof is DROPPED with neighbors keeping timing —
the S5b DISPATCH ONLY fallback is the approved pattern
(`docs/jury/DEMO_STORYBOARD_FINAL.md:60-65`).

## UNKNOWNs (verification steps, owner-only)

- **Portal video requirement (required? max duration? min duration?).**
UNKNOWN — storyboard assumes ~180 s (`docs/jury/COMPLIANCE_CHECKLIST.md:36`).
Verify in the portal before final edit; current actual is 159.33 s
(`docs/jury/VIDEO_BUILD_V2.md:56`).
- **Whether the jury watches with sound.** UNKNOWN — the cut is intentionally
silent with burned subtitles (`docs/jury/VIDEO_BUILD_V2.md:4-6`). If the portal
flags silent video, add the narration voiceover from
`docs/jury/DEMO_NARRATION.md:11-19` without changing any claim.
