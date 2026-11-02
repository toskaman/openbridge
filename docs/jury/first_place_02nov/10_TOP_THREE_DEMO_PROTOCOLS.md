# Top-three demo protocols (demo strategist, 02-Nov-2026)

Worktree: `E:/OpenBridge-Overnight/worktrees/jury-first-place`
(branch `jury/first-place-02nov`). Companion to
`09_WOW_OPPORTUNITIES_RANKED.md` (34 ideas scored; these three won).
No production changes; implementation needs are recorded as
engineering-request entries at the end of each protocol. No existing file
was edited.

Standing gates (all protocols): owner presence + awake hardware for any
physical step; no recording without new explicit media authorization;
preflight GO via `python scripts/verify/demo_preflight.py --timeout 30`
(`docs/jury/DEMO_PHYSICAL_RUNBOOK.md:20-31`); redaction of serials, IPs,
keys, faces before anything leaves the PC
(`docs/jury/DEMO_PHYSICAL_RUNBOOK.md:102-105`); any beat without its
listed proof is DROPPED, never replaced with mock-ups
(`docs/jury/DEMO_STORYBOARD_FINAL.md:58-59`).

---

## Protocol F1 — "Find my vacuum from the couch" (A1, T2 panel hero)

Theme: Push the Frontier. This is the verified S5b chain, staged as the
spine of the demo.

- Exact user prompt (typed into Ask OpenBridge by the owner):
  `Create a control panel on my TV so I can find my robot vacuum`
- Devices / capabilities: Owner Android TV (Companion 0.12.0+, panel host)
  + Owner Tuya robot vacuum (FIND/seek + state reads) + PC server on this
  branch. Prereqs: `docs/jury/DEMO_PHYSICAL_RUNBOOK.md:14-18`.
- Model contribution: local Muse Glimmer 30B-Q4 (pinned id + digest,
  no cloud fallback: `src/ai/glimmer.py:4-6`) synthesized the T2 panel
  proposal (Find vacuum + Volume up/down) in the recorded 31-Oct-AM
  session; install/dispatch/receipt/revoke are receipted under
  tx-4a96f8f626a1adc5 (`docs/jury/CLAIM_EVIDENCE_MATRIX.md:61`, row 30).
  Runtime call is Meta-only by construction
  (`src/ai/registry.py:6-8,23-24`). Llama 3B is NOT on this path; no
  Glimmer call is made live on stage (see U4 in the companion file).
- Execution sequence (16 beats, mirrors the §5 runbook
  `docs/jury/DEMO_PHYSICAL_RUNBOOK.md:35-52`): 1) owner types the prompt;
  2) `devices discover` lists TV + vacuum; 3) capability manifest +
  recorded Glimmer proposal shown with model id + digest; 4) strict
  validator verdict VALID; 5) owner reviews and approves; 6) install on
  the real TV, receipt shown; 7) T2 panel renders on TV (photo); 8) owner
  manual press of FIND (hands visible; if ADB-injected, label it
  ADB-injected exactly as the record does); 9) hold-press dispatched,
  receipt tx shown; 10) 15×2 s poll oracle runs (fault 0 expected);
  11) outcome + limitations written to the ledger; 12) control revoked,
  revocation receipt; 13) further invocation denied (DENIED/REVOKED in
  the Activity timeline); 14) cleanup confirmation.
- Approval boundaries: owner approves the install (step 5) and performs
  the press (step 8); vacuum must be in the owner-approved safe area
  before anything moves; consent is per invocation; revocation stops new
  admissions. No step auto-executes from a model proposal.
- Observable effect: T2 panel visible on the real TV; FIND dispatch
  receipt; oracle poll progression; panel gone after revoke; denied
  re-press rendered red in the timeline.
- Verification oracle: independent 15-poll read-back (recorded: 15×2 s
  polls, fault 0) + Tuya re-read + revoke→deny receipt
  (`docs/jury/JURY_START_HERE.md:64`). Beep is NOT machine-proven and is
  never claimed as such (`docs/jury/CLAIM_EVIDENCE_MATRIX.md:61`).
- Known failures / honest labels: prior press ADB-injected (labeled);
  vacuum motion never observed (n=1); without the owner run this beat is
  verified-dispatch (DISPATCH ONLY), never motion
  (`docs/jury/DEMO_STORYBOARD_FINAL.md:60-65`). If the TV link drops, the
  receipt degrades to EXECUTED_UNVERIFIED rather than success
  (`docs/jury/DEMO_PHYSICAL_RUNBOOK.md:128-134`).
- Screenshot needs: Ask prompt + model identity; schema + VALID; TV with
  T2 panel; manual press (hands visible); poll oracle mid-run; revoke +
  denied timeline; cleanup confirmation. Committed stills already on
  file: `docs/jury/screens/s5b_installed.png`, `s5b_pressed.png`,
  `s5b_revoked.png` (REAL, `docs/jury/MEDIA_MANIFEST_V2.json:1`).
- Video budget: 50 s of ~180 s (beats 32–85 in
  `docs/jury/DEMO_STORYBOARD_FINAL.md:14`). Proof moments at ×1 speed
  only; waits may be ×1.5–×2 labeled on screen
  (`docs/jury/VIDEO_BUILD_V2.md:21-24`).
- Fallback: the one-command scripted S5/S5b UI replay
  (`python scripts/run/demo_fallback.py`) with pinned REPLAY · SIMULATED
  banners and verbatim receipts
  (`docs/jury/DEMO_FALLBACK.md:11-24`); or the S5b DISPATCH ONLY beat
  with zero motion claimed. Never simulated footage as physical proof.
- Owner: jury-agent stages, scripts, and cuts; engineering owns only ER
  items below. Physical execution is owner-gated, never delegated.

Engineering requests (ER-F1): ER-F1.1 — confirm the T2 panel bundle from
the 31-Oct record still installs verbatim on the current Companion
(build + install check, no behavior change). ER-F1.2 — pre-stage the
15-poll oracle display for legibility at 720p (font size only).
No new features, no new hardware.

---

## Protocol F2 — "Quiet mode for my call" (B1, Llama-planned scene)

Theme: Build for Your World. The everyday counterpart: a spoken
situation, a planned pair, dual read-back.

- Exact user prompt (typed or spoken by the owner):
  `Quiet the living room for my call: turn the TV down and dock the vacuum`
- Devices / capabilities: Owner Android TV (volume set/step with dumpsys
  read-back) + Owner Tuya robot vacuum (dock + ack) + optional Galaxy
  Watch7 as the approval surface (S6 chain). Prereqs: same as F1 plus
  watch awake, not dozing
  (`docs/jury/DEMO_PHYSICAL_RUNBOOK.md:14-18`).
- Model contribution: local Llama 3.2 3B (`llama3.2:3b-instruct-q4_K_M`,
  registry `src/ai/registry.py:6`) composes the 2-step NL→plan
  (TV vol 22→21 + vacuum dock) exactly as in the VERIFIED S4 run
  (`docs/jury/CLAIM_EVIDENCE_MATRIX.md:57`, row 27). Deterministic gates
  validate targets/commands/params; Meta proposes, gates authorize
  (`docs/jury/VERIFIED_CAPABILITIES.md:53-58`). Optional S8 gate card:
  unsafe substitutions 6→0 with zero correct proposals blocked
  (`docs/jury/SUBMISSION_FIELDS_DRAFT.md:44-46`).
- Execution sequence: 1) owner issues the prompt; 2) Llama plan renders
  as two preview cards (TV volume −1, vacuum dock) with model id; 3)
  strict validator verdict VALID per step; 4) owner approves (PC or
  watch); 5) TV volume dispatched → read back via `adb dumpsys audio`
  (recorded: 22→21); 6) vacuum dock dispatched → acked + stable Tuya
  re-read; 7) pair receipt closes the scene; 8) grants revoked; 9) denied
  re-press shown in the timeline; 10) cleanup confirmation.
- Approval boundaries: one approval covers exactly the two previewed
  steps (fingerprint-bound preview); dock is labeled non-undoable BEFORE
  approval and has no Undo (`docs/jury/VERIFIED_CAPABILITIES.md:56-58`);
  volume change is eligible for Undo with a per-change verdict. Vacuum
  must already be in a safe state/area; no motion is staged for effect.
- Observable effect: TV volume OSD steps down; vacuum state flips to
  docked/charging in the read-back; pair receipt; revoke→deny in the
  timeline.
- Verification oracle: independent `adb dumpsys audio` snapshots
  bracketing the TV step + Tuya state re-read bracketing the dock step
  (the S4 oracle pattern, `docs/jury/JURY_START_HERE.md:65`). S6-style
  TV-side event log match where available
  (`docs/jury/DEMO_PHYSICAL_RUNBOOK.md:75-85`).
- Known failures / honest labels: recorded run is docked-state, n=1;
  motion not observed (`docs/jury/CLAIM_EVIDENCE_MATRIX.md:57`). If the
  TV sleeps mid-scene, ADB drops and the receipt is honestly
  EXECUTED_UNVERIFIED; `tv_wake` cannot remote power-on this TV — the
  owner wakes it with the remote, then verification proceeds
  (`docs/jury/DEMO_PHYSICAL_RUNBOOK.md:128-134`). No blind retry after
  an uncertain dispatch (`docs/jury/DEMO_PHYSICAL_RUNBOOK.md:87-89`).
- Screenshot needs: prompt + Llama plan cards; VALID verdicts; TV OSD
  before/after; vacuum state before/after; pair receipt; revoke + denied
  timeline. No committed S4 stills exist — all six are capture-on-day
  (owner-authorized) or honestly omitted.
- Video budget: 30 s of ~180 s. Fits the storyboard's beats 2–5 window;
  if the watch-approval variant is used, +10 s borrowed from the montage
  beat, never from F1.
- Fallback: single-leg scene (TV volume only, fully read-backed) if the
  vacuum is unreachable — preflight exit 2 runs the reachable half only
  (`docs/jury/DEMO_PHYSICAL_RUNBOOK.md:26-28`); or the offline replay
  path per F1. S5b remains the ready-made DISPATCH ONLY substitute
  (`docs/jury/DEMO_STORYBOARD_FINAL.md:62-65`).
- Owner: jury-agent scripts and cuts; engineering owns ER items below;
  owner performs prompt + approval + any manual gesture.

Engineering requests (ER-F2): ER-F2.1 — verify the S4 Llama plan prompt
still resolves on the current tree against the frozen 2-step oracle
(read-only re-run, receipt only). ER-F2.2 — if the watch-approval variant
is chosen, confirm the exact S6 grant/consent path covers a scene
approval with no new grant type (config only; else drop the variant).
No new skills, no new hardware.

---

## Protocol F3 — "Talk to the watch, trust the answer" (D1, voice trust)

Theme: Push the Frontier (honest AI) + Build for Your World (hands-busy
owner). The spectacle is restraint: the system transcribes locally,
reports honestly, and refuses to guess.

- Exact user prompt (spoken by the owner into the Watch7):
  `Turn the TV down one step` (EN; FR variant: `Baisse la télé d'un cran`)
- Devices / capabilities: Galaxy Watch7 (mic + QUICK CONTROLS + command
  queue) + PC server (drain + local STT + parse) + Owner Android TV
  (report caption surface over direct LAN). Verified precedents: watch
  voice loop over direct LAN, 3 spoken orders fetched + locally
  transcribed + signed reports (row 35); TV direct-LAN drain with adb
  down and caption on screen (row 33)
  (`docs/jury/CLAIM_EVIDENCE_MATRIX.md:65-67`).
- Model contribution: local Meta STT transcribes watch-mic audio on the
  PC (`src/runtime/command_drain.py:50-59`); the low-tier local parse
  reports the outcome; deterministic normalization repairs only for
  matching while the original transcript is preserved for audit, and a
  repaired-only match takes the clarification path, never the proposal
  path (`src/ai/voice_normalize.py:10-17`). The drain reports outcomes —
  it never auto-approves or executes from this channel
  (`src/runtime/command_drain.py:9-10`). Expected stage outcome, matching
  the verified record: a signed clarification-first report, not a silent
  execution (rows 32/35 produced clarifications only, no wrong-skill).
- Execution sequence: 1) owner speaks the order into the watch; 2) watch
  queues it and shows "Got it"; 3) PC drain fetches the clip over direct
  LAN; 4) local Meta STT transcribes (transcript shown verbatim,
  warts included); 5) low-tier parse → clarification-first signed report;
  6) report caption renders on the TV (adb may stay down throughout, as
  in row 33); 7) owner confirms or rephrases on the watch; 8) on explicit
  confirmation, the single action dispatches through the normal
  consent→receipt path; 9) grant revoked, denied re-press in the
  timeline; 10) cleanup confirmation.
- Approval boundaries: the voice channel can NEVER execute — parse
  outcomes are REPORTED only. Execution requires a separate explicit
  owner confirmation through the consented path. Uncertain speech stays
  in clarification; control presses and volume changes arriving via
  repaired-only matches are screened, never commanded
  (`src/ai/voice_normalize.py:5-8,16-17`).
- Observable effect: "Got it" on the watch → verbatim transcript on the
  PC → signed report caption on the TV → owner confirmation → single
  receipted effect (or an honest clarification loop, which IS the demo).
- Verification oracle: sha256-signed fetch of the mic clip + transcript
  preserved verbatim + signed report + (if confirmed) the standard
  dispatch receipt and independent read-back (row 32 pattern:
  `docs/jury/CLAIM_EVIDENCE_MATRIX.md:63`). Near-silence hallucination
  and the 60-char Heard truncation are documented row-35 behaviors to
  restate, not hide (`docs/jury/CLAIM_EVIDENCE_MATRIX.md:67`).
- Known failures / honest labels: STT is imperfect (documented
  mishearings: "mets"→"mas"/"mais", "télé"→"tellée";
  `src/ai/voice_normalize.py:3-4`); watch sleep mid-loop ends the take
  honestly (no blind retry); self-reported watch log + sleep timeouts at
  tail are on the record. If STT is unavailable, the report says so
  (None path, `src/runtime/command_drain.py:50-59`) — never a guessed
  transcript.
- Screenshot needs: watch "Got it"; PC transcript + parse outcome;
  TV caption; confirmation; receipt; revoke + denied timeline. Watch
  rendering has no adb screenshots by platform limitation
  (owner-confirmed, camera footage pending;
  `docs/jury/DEMO_PHYSICAL_RUNBOOK.md:82-85`) — camera stills or honest
  omission.
- Video budget: 30 s of ~180 s (transcript + caption + confirm/clarify).
  Pairs with the storyboard's watch beat
  (`docs/jury/DEMO_STORYBOARD_FINAL.md:15`).
- Fallback: phone-mic variant of the same loop (row 32: mic clips →
  signed fetch → STT → caption report + TTS), which needs no watch
  wakefulness; or a clarification-only take presented as the honesty
  story (D3 adversarial-voice framing from the companion file). Offline
  replay covers F1/F2 only — F3 has no replay bundle, so its fallback is
  the phone variant or the cut list.
- Owner: jury-agent scripts, prompts, and cuts; engineering owns ER
  items below; owner speaks, confirms, and keeps the watch awake.

Engineering requests (ER-F3): ER-F3.1 — confirm local STT availability
on the demo host (`stt_local.available()` path) and record the model id
for the provenance overlay (read-only check). ER-F3.2 — confirm the
direct-LAN drain + TV caption path from row 33 reproduces on the current
tree with adb down (read-only re-run, receipt only). No STT retraining,
no new parsers, no new hardware.

---

## Cross-protocol production notes (jury-agent owned)

- Total video budget: F1 50 s + F2 30 s + F3 30 s = 110 s of ~180 s;
  remainder per `docs/jury/DEMO_STORYBOARD_FINAL.md:10-18` (problem,
  fabric, safety, scorecard, close). IRL recipe, bars, and ×1-proof rule:
  `docs/jury/VIDEO_BUILD_V2.md:43-52`.
- Every take logs: revision (`git rev-parse HEAD`), scene times, source
  paths, receipt ids, model id + digest overlays, per the capture
  manifest (`docs/jury/DEMO_STORYBOARD_FINAL.md:30-42`).
- Staging captures go under `shots/` with `demo-s5-`/`demo-s6-` prefixes
  (git-ignored; author PC `E:/shots/`), never into the repo
  (`docs/jury/DEMO_PHYSICAL_RUNBOOK.md:102-105`).
- UNKNOWNs U1–U5 from the companion file apply unchanged; in particular,
  no recording without new explicit owner authorization and no motion
  claim without the owner-gated run.
