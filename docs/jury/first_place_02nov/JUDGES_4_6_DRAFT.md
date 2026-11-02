# Judges 4–6 (DRAFT) — Impact · Product Adoption · Computer Security

**Status:** DRAFT, structured adversarial perspectives, not human judges. Written 2026-11-02 against worktree `E:/OpenBridge-Overnight/worktrees/jury-first-place` (branch `jury/first-place-02nov`, base origin/main 2351308 per task brief; commit not re-verified — no git commands run per task constraints, so every citation below is file+line, not SHA).

**How to read scores:** strict provisional sub-scores. The 30/25/25/20 weights come ONLY from a participant-provided guide (`docs/jury/COMPLIANCE_CHECKLIST.md:17` "GUIDE CONFIRMED … Participant-provided Cerebral Valley Guide, Judging Rubric, §8") and were NOT found on either public page fetched 2026-11-02 (`https://dev.meta.ai/events/global-hackathon`, `https://cerebralvalley.ai/e/meta-ai-developer-hackathon` — both say only Indie track is "judged on creativity, technical ambition, and whether it works"). Owner must confirm weights in the portal (`docs/jury/COMPLIANCE_CHECKLIST.md:35`). Scores below are therefore expressed on their natural scale AND mapped to the guide weight with an UNVERIFIED flag.

**Sources inspected (bodies opened, not just grep):** `docs/jury/JURY_START_HERE.md`, `COMPLIANCE_CHECKLIST.md`, `BONUS_STRATEGY.md`, `CLAIM_EVIDENCE_MATRIX.md`, `VERIFIED_CAPABILITIES.md`, `FRONTIER90_REPORT_2026-11-01.md`, `JUDGE_SIMULATION_2026-11-01.md`, `ADVERSARIAL_AUDIT_18.md`, `ADVERSARIAL_AUDIT_V2.md`, `SUBMISSION_FIELDS_DRAFT.md`, `DEMO_BRIEF.md`, `DEMO_STORYBOARD_FINAL.md`, `VIDEO_BUILD_V2.md`, `MEDIA_MANIFEST_V2.json`, `README.md`, `docs/KNOWN_LIMITATIONS.md`, `docs/RELAY_SECURITY.md`, `docs/evidence/s5-tv-panel-31oct.md` (§chain+T1–T3), `docs/evidence/s5b-safe-seek-31oct.md` (lead+limits), `docs/evidence/s6-watch-tv-volume-01nov.md` (R4+R1+harness), `src/core/policy.py`, `src/core/gate.py`, `src/fabric/permissions.py` (catalog+parsers), `src/fabric/aead.py` (full), `src/fabric/relay.py:1-349` (protocol+verify+manager+revoke), `src/fabric/relay_store.py:1-100`, `src/fabric/credential_vault.py` (full), `src/fabric/session.py` (full), `src/adapters/windows_bridge.py:1-150` (lifecycle+handshake head), plus targeted line reads of `src/server.py` (loopback/aead negotiation), `src/runtime/api_v2.py` (consent gates), `src/adapters/tuya_local.py` (move/auto-stop). Test files were NOT executed (no test runs per task constraints); test paths below are cited from docs, not verified by running.

---

## Judge 4 — Impact (guide weight 30%, UNVERIFIED — see header)

**Strict provisional score: 16/30** (5.3/10 on substance; weight unconfirmed publicly).

**Lens:** does Meta AI meeting the real world produce a new, consequential capability for the Indie track ("creativity, technical ambition, whether it works" per both event pages, accessed 2026-11-02), under primary theme Push the Frontier and secondary Build for Your World (`docs/jury/SUBMISSION_FIELDS_DRAFT.md:12-13`)?

### Strengths

1. **A real Meta-composed cross-device control, receipted end to end.** Glimmer 30B synthesized a 4-button TV vacuum panel, 4/4 bound, OCR-verified render, hold-press dispatched as `tx-ab731d7b885b5e1a`, revoke→deny verified on real TV 11 + vacuum hardware (`docs/evidence/s5-tv-panel-31oct.md:66-78,88-109`; `docs/jury/JURY_START_HERE.md:63`). Llama 3B planned the quiet-mode pair with TV vol 22→21 read-back (`docs/jury/JURY_START_HERE.md:65`). This is the "new machine capability via Meta models" the Frontier theme asks for (`docs/jury/COMPLIANCE_CHECKLIST.md:15`).
2. **Impact honesty raises credibility instead of deflating it.** Losing benchmarks are published (rules 36.1% vs Llama 22.2%, Glimmer OOM; `README.md:42-43`), the T3 substitution FAIL is preserved (`docs/evidence/s5-tv-panel-31oct.md:121-128`), n=1 and adb-injected presses are labeled inline (`docs/jury/JURY_START_HERE.md:30-33`). A judge can trust the impact that IS claimed.
3. **Breadth of real-hardware proof for a solo Indie build.** 35 registry rows (26 real hardware + 7 full-guest + 2 emulator; `docs/jury/VERIFIED_CAPABILITIES.md:4-5`), BLE relay handover (`docs/jury/JURY_START_HERE.md:66`), S6 watch→TV volume with independent repeat R1 (`docs/evidence/s6-watch-tv-volume-01nov.md:40-51`), refusal-as-outcome channel (`docs/jury/JURY_START_HERE.md:68`).

### Weaknesses (severity + judging impact)

1. **[HIGH — caps Frontier impact] Physical effect is dispatch-verified, never motion-observed.** S5 vacuum already docked 100% so "no motion was observable" (`docs/evidence/s5-tv-panel-31oct.md:105-106`); S5b beep is `EXECUTED_UNVERIFIED`, "not machine-proven" (`docs/evidence/s5b-safe-seek-31oct.md` Honest-limits section; `docs/jury/CLAIM_EVIDENCE_MATRIX.md:61`); storyboard beat 3 still PENDING owner run (`docs/jury/DEMO_STORYBOARD_FINAL.md:14`); jury video discloses "vacuum motion not visible on camera" (`docs/jury/VIDEO_BUILD_V2.md:39-41,71-73`). A Frontier judge scores moving atoms, not receipts about atoms. Impact: −6 to −8 of 30 until one motion-observed run exists.
2. **[HIGH — weakens "whether it works"] The two flagship presses were not human presses.** S5 press was "adb swipe 1500 ms … NOT a manual tap" (`docs/evidence/s5-tv-panel-31oct.md:92-96`); S5b the same (`docs/evidence/s5b-safe-seek-31oct.md` Chain section). Only S6 used a real owner press — on the watch, for a volume step, with "no watch shots" and denial-by-absence (`docs/jury/JURY_START_HERE.md:31-32`; `docs/evidence/s6-watch-tv-volume-01nov.md:26-38`). Impact: −4; the demo story a voter remembers has an asterisk on every press.
3. **[MEDIUM — narrows real-world consequence] n=1 everywhere, one TV model, foreground-only.** Gaps "n=1" stated (`docs/jury/VERIFIED_CAPABILITIES.md:21-23`); "one TV model, foreground scans by design, Doze soak untested" (`docs/jury/VERIFIED_CAPABILITIES.md:32`); BLE verified via phone+TV relays only, "this PC has no Bluetooth" (`docs/KNOWN_LIMITATIONS.md:4`). No evidence of a second home, second vacuum, or multi-day stability. Impact: −3; reads as lab proof, not world impact.
4. **[MEDIUM — theme dilution] Frontier 90's 8 new capabilities are software-tested only.** Transplantation, migration, composer, routing, diagnostics, voice normalization, structured results, portable dashboards are all "Software-tested", "hardware validation pending for each" (`README.md:66-81`; `docs/jury/JUDGE_SIMULATION_2026-11-01.md:26` A-8). They add breadth on paper but zero observed physical impact. Impact: −2; a strict judge discounts them to zero until one hardware run each.
5. **[LOW — second-order impact unproven] No adoption, retention, or replication evidence by design.** "No retention/telemetry story by design" (`docs/jury/ADVERSARIAL_AUDIT_18.md:104-110`); cleanroom proves installability, not that any second human succeeded (`docs/jury/ADVERSARIAL_AUDIT_V2.md:25-33` notes even the ZIP isn't a published release asset). Impact: −1; acceptable for a 10-day hackathon, but "Build for Your World" wants at least one world beyond the author's.

### Strongest rejection reason

> The entry's own evidence file says the vacuum never observably moved and the flagship presses were injected over adb — so the "Meta AI moves real hardware" headline is, on the current record, dispatch-verified software impact with an honest but unclosed physical gap. A first-place Frontier award needs one camera-visible, meter-read physical effect.

### Concrete fixes (no new claims needed, just runs)

1. One owner manual press on the S5 panel + one camera-visible vacuum motion (or audible beep on room mic), receipted, per the already-scripted runbook (`docs/jury/DEMO_PHYSICAL_RUNBOOK.md` via `docs/jury/JURY_START_HERE.md:32-33`; fallback S5b mic plan in `docs/jury/ADVERSARIAL_AUDIT_V2.md:112-118`).
2. One S6 camera take (watch press → TV effect in frame) to retire "footage PENDING" (`docs/jury/DEMO_STORYBOARD_FINAL.md:15`; stills-only status in `docs/jury/VIDEO_BUILD_V2.md:74-75`).
3. One repeat of S5 on a second day (n=1 → n=2) with the same oracle, to blunt the lab-fluke objection.

### What proof would raise the score

- Motion-observed S5 + manual press: +6 (score → ~22/30).
- Plus S6 footage + n=2: +3 more (→ ~25/30).
- Plus one second-site replication (friend's TV/vacuum, even partial): +2 (→ ~27/30). Without any of these, 16/30 stands.

---

## Judge 5 — Product Adoption (spans Demo 25% + Community; weights UNVERIFIED — see header)

**Strict provisional score: 5.0/10** (maps to ~12–13/25 on the guide's Demo weight if confirmed; Community Vote is a separate award, criteria third-party-only per `docs/jury/COMPLIANCE_CHECKLIST.md:13,60`).

**Lens:** can a stranger find it, run it, trust it, and stay — in minutes, without the author's hardware or help?

### Strengths

1. **Genuinely reproducible safe subset.** Clone → 2k unit tests → offline `judge demo` → loopback server is a 4-command path (`docs/jury/JURY_START_HERE.md:37-47`; `README.md:107-113`), clean-room 8/8 green (`docs/jury/FRONTIER90_REPORT_2026-11-01.md:13-14`), Android lab 5/5 (`docs/jury/SUBMISSION_FIELDS_DRAFT.md:53-55`). Fixtures + browser smokes cover the no-hardware judge (`docs/jury/JURY_START_HERE.md:45-46`).
2. **Onboarding docs are jury-grade.** 30s/2min/5min/10min ladder (`docs/jury/JURY_START_HERE.md:7-57`), claim↔evidence matrix for every claim (`docs/jury/CLAIM_EVIDENCE_MATRIX.md:1-3`), honest "Never claimed" list (`docs/jury/CLAIM_EVIDENCE_MATRIX.md:69-70`), physical runbook for owners. A stranger never wonders "but does X really work".
3. **Trust UX is a differentiator.** Fingerprint-bound previews, consent per privileged act, revocation, refusals rendered in the timeline rather than hidden (`README.md:119`; `docs/jury/JURY_START_HERE.md:68`; `docs/RELAY_SECURITY.md:20-27`). This is the adoption feature most hackathon demos lack.

### Weaknesses (severity + judging impact)

1. **[HIGH — adoption ceiling] Current HEAD license blocks the adoption flywheel.** HEAD is PolyForm Strict 1.0.0: "redistribution, modification, and derivative works are not licensed" (`README.md:143-145`); only the v0.2.0 tag stays MIT (`docs/jury/SUBMISSION_FIELDS_DRAFT.md:16-19`). The "public source-available is acceptable" reading is participant-provided organizer guidance, "not an independently authenticated waiver" (`docs/jury/COMPLIANCE_CHECKLIST.md:41-44`), and license scope is OPEN-17 (`docs/jury/SUBMISSION_FIELDS_DRAFT.md:18,61-62`). A community cannot fork, fix, or extend HEAD — fatal for Community Vote and post-event growth. Impact: −2.0; the single biggest adoption risk.
2. **[HIGH — first-impression damage] Evidence counts drift across the docs a judge reads first.** Tests: 2055 (`docs/jury/JURY_START_HERE.md:40`), 2096 (`README.md:110`; `docs/jury/SUBMISSION_FIELDS_DRAFT.md:55`), 2082 (`docs/jury/JUDGE_SIMULATION_2026-11-01.md:33`); video: 78 s fallback vs 159.33 s jury cut vs 175–180 s storyboard aspiration (`docs/jury/VIDEO_BUILD_V2.md:56-58,78,82-84`). Each number may be true at its revision, but a skimming judge or voter sees inconsistency, not provenance. Impact: −1.0.
3. **[MEDIUM — demo completeness] No single 180 s video satisfies the storyboard yet.** Recording is BLOCKED without new owner authorization (`docs/jury/DEMO_STORYBOARD_FINAL.md:5-6`); S5 motion and S6 footage both PENDING owner runs (same file:14-15); the v2 cut is silent 159 s with labeled gaps (`docs/jury/VIDEO_BUILD_V2.md:3-6,71-78`). Viral award is therefore BLOCKED (`docs/jury/BONUS_STRATEGY.md:53-62`). Impact: −1.0 on Demo; community voters vote for videos, not matrices.
4. **[MEDIUM — hardware onboarding cliff] The exciting half needs the author's exact hardware + owner in the room.** S5/S6 physical takes are owner-gated (`docs/jury/VERIFIED_CAPABILITIES.md:21-23`); pairing "requires the Companion app open on screen" (`docs/KNOWN_LIMITATIONS.md:23`); local Glimmer needs ~18 GB model, digest-pinned, and OOMs on the author's own 12 GB host 7/7 (`README.md:115`; `docs/jury/JUDGE_SIMULATION_2026-11-01.md:51`). A voter's laptop runs the plumbing, never the magic. Impact: −0.5.
5. **[LOW — growth story absent] Privacy-first means zero growth instrumentation, stated as out of scope** (`docs/jury/ADVERSARIAL_AUDIT_18.md:104-110`). Defensible, but "Product Adoption" as a lens has no funnel, no second-user anecdote, no gallery entry yet (gallery submission owner-owned, missing; `docs/jury/BONUS_STRATEGY.md:64-70`). Impact: −0.5.

### Strongest rejection reason

> The repo a voter would adopt is HEAD, and HEAD's PolyForm Strict license forbids redistribution, modification, and derivatives — so the project asks the community to vote for software the community cannot build on. Until the submitted revision's license is declared portal-clean and community-compatible, adoption scores stay capped no matter how good the docs are.

### Concrete fixes

1. Declare the submitted revision + license in the portal before the deadline and close OPEN-17 (`docs/jury/SUBMISSION_FIELDS_DRAFT.md:18,61-62`); if the submitted tag is the MIT v0.2.0, say so in one line at the top of `JURY_START_HERE.md` so voters land on the forkable revision.
2. Sync the three headline numbers (tests, rows, video duration) to one revision with a "counts as of <tag>" line; the link-audit precedent exists (`docs/jury/JUDGE_SIMULATION_2026-11-01.md:76`).
3. Ship the gallery entry + one authentic owner post from participant accounts (owner-owned; `docs/jury/BONUS_STRATEGY.md:60-62`) so Community has something to find.
4. Publish the release ZIP as a release asset (PH10; `docs/jury/ADVERSARIAL_AUDIT_V2.md:27-33`) so "reproducible" means downloadable bytes, not a checkout procedure.

### What proof would raise the score

- License declared portal-clean on the submitted revision + counts synced: +1.5 (→ 6.5/10).
- Plus story-complete ~180 s video uploaded: +1.5 (→ 8.0/10).
- Plus one documented second-human install-and-demo (friend/stranger, offline subset is fine): +1.0 (→ 9.0/10). UNKNOWN today: portal video max/requirements and gallery format/deadline — verify in portal per `docs/jury/SUBMISSION_FIELDS_DRAFT.md:59-60`.

---

## Judge 6 — Computer Security (feeds Technical depth 20%, UNVERIFIED — see header)

**Strict provisional score: 5.5/10** (strong mechanism design, real residual holes, all disclosed; would be 3/10 if any hole were hidden — none is).

**Lens:** stress-test authorization, privacy, transport security, revocation, and physical-action claims against the code actually read. Every bullet below names the file+line that decides it.

### Strengths (each verified in code, not in prose)

1. **Relay protocol is a genuinely closed, signed, replay-protected design.** Closed operation set (`src/fabric/relay.py:16-18`), HMAC-SHA256 over canonical JSON (`src/fabric/relay.py:51-53`), per-command nonce + 30 s TTL (`src/fabric/relay.py:37,89-92`), verify enforcing MAC→protocol→expiry→replay in that order with a dict-only nonce cache that refuses rather than evicting live nonces (`src/fabric/relay.py:98-129`, `MAX_NONCES=512` at :95). Relay replies are treated as untrusted: strict shape/size validation (`src/fabric/relay.py:132-147`), requests restricted to `{request_id, control_id}` from owner grants with unknown/revoked controls dropped (`src/fabric/relay.py:162-185`). No-redirect, no-proxy transport that refuses scope escape (`src/fabric/relay.py:328-349`).
2. **Defense in depth around enrollment, storage, and consent.** Enroll validates before assignment so refused enrolls leave no partial state (`src/fabric/relay.py:242-263`); scan admission is atomic under `RLock` with a mid-flight revoke/permission re-check that voids revoked observations (`src/fabric/relay.py:240,279-316`); pairing keys live only in the OS vault (DPAPI on Windows), metadata in atomic JSON, no silent plaintext fallback — store disables itself without a vault and corrupt files fail closed (`src/fabric/relay_store.py:1-7,44-47,63-80`; `src/fabric/credential_vault.py:1-2,53-54`); mutating APIs require explicit `consent: true` with 400/403/409 refusals (`src/runtime/api_v2.py:779-780,921-922,967-968` per targeted read); server binds loopback only (`src/server.py:1,465` per targeted read); aead1 negotiated at pairing with plaintext refused afterwards (`src/fabric/aead.py:84-96`, esp. :90; negotiation at `src/server.py:629-633` per targeted read).
3. **Revocation and blast-radius semantics are honest and enforced at dispatch time.** `revoke()` pops the relay under lock and the local key is gone regardless of whether the best-effort `revoke_access` reaches the device (`src/fabric/relay.py:318-325`); grant generation + key fingerprint + ±30 s device-time window + lease binding + per-control rate limit and burst suspension are checked at dispatch (`docs/RELAY_SECURITY.md:20-27`, consistent with the code paths read); re-pair replaces the old pairing and deletes the old vault key (`src/fabric/relay_store.py:71-75`); physical acts are labeled non-undoable BEFORE approval (`README.md:55`; undo scope corrected to journaled setting changes only, `docs/KNOWN_LIMITATIONS.md:103`); manual vacuum moves always end with auto-`stop` ≤3 s (`src/adapters/tuya_local.py:12,137` per targeted read).

### Weaknesses (severity + judging impact)

1. **[HIGH — authentication strength] 6-digit pairing code falls to offline brute force if the transcript is captured, yielding the long-lived relay key.** The repo's own limitation says it plainly: PBKDF2-HMAC-SHA256 200k code "still falls to offline brute force … (minutes on GPU), yielding the long-lived relay key"; PAKE follow-up "needs a Companion protocol change + reinstall on every device" (`docs/KNOWN_LIMITATIONS.md:23`; key derivation at `src/fabric/relay.py:45-48`). Mitigations are real but partial: 5 guesses per pending pairing, rate-limited pair_requests, USB enrollment recommended, loopback HTTP (same limitation line). A security judge treats "minutes on GPU → long-lived key" as the protocol's ceiling no matter how good the MAC layer is. Impact: −1.5; the fix is architectural (PAKE), not a patch.
2. **[HIGH — transport confidentiality, scoped] BridgeWindows v4 is authenticated-but-plaintext on the LAN.** "Payloads are authenticated, not encrypted. Keep the link on a trusted LAN" (`docs/KNOWN_LIMITATIONS.md:14`); "passive observer sees screenshots/files/commands; forgery still needs the PSK" (:28); README caveats agree (`README.md:121`); the v5 sealed transport (X25519+HKDF+XChaCha20-Poly1305) is "design only" (:28). Code side: mutual HMAC challenge-response, PSK≥16 enforced, no 0.0.0.0 listen (`src/adapters/windows_bridge.py:1-9,58-62` per read) — authentication is done right, confidentiality is absent. The `pc_job` exception (arbitrary owner-typed commands, cannot be undone; `docs/KNOWN_LIMITATIONS.md:12,102`) rides this plaintext link. Impact: −1.0; "trusted LAN" is an assumption, not a control, and screenshots/commands are high-value plaintext.
3. **[MEDIUM — authorization residue] `full_control` standing consent survives re-pairing without a fresh tap.** Observed medium: "pair → allow full control → re-pair with a new code → flag kept" because the flag is a device pref independent of the pairing key; pairing still needs the on-screen code so no remote attacker benefits; fix (clear on fresh pairing) recommended post-submission (`docs/jury/ADVERSARIAL_AUDIT_V2.md:82-91`). Code reads the flag strictly (`reported_full_control` strict bool, `src/fabric/relay.py:156-159`) but strictness at read time does not cure staleness across re-pair. Related: companion `full_control` reset unvalidated (A1) still OPEN pending emulator-validated Java change (`docs/jury/JUDGE_SIMULATION_2026-11-01.md:24`). Impact: −1.0; a consent flag that outlives the ceremony that created it is exactly what an authorization judge hunts.
4. **[MEDIUM — physical-action semantics] Revocation stops new admissions, not admitted operations — and the flagship physical chain has an unproven root cause in its history.** "An operation already admitted before shutdown or revocation may finish; this is not physical cancellation" (`docs/RELAY_SECURITY.md:26`); "Revocation stops new admissions, not an already-admitted physical operation" (`docs/KNOWN_LIMITATIONS.md:109`). Separately, the 28 Oct 2-taps→16-executions root cause "is still open"; current containment is burst limiter + per-entry evidence (`docs/KNOWN_LIMITATIONS.md:24`; `docs/RELAY_SECURITY.md:39`). Both are disclosed, and at-most-once + "Not confirmed" no-retry (`docs/RELAY_SECURITY.md:32,38`) is the right posture — but a judge scoring physical safety notes that the scariest event in the log is unexplained. Impact: −0.5.
5. **[LOW — privacy, well-bounded] Residual privacy surface is small but real.** Cloud escalation is "data minimisation, not anonymity: device categories and relative timing are sent after review" (`docs/KNOWN_LIMITATIONS.md:96`); optional voice service sends audio off-PC, transcript is proposal-only (`docs/KNOWN_LIMITATIONS.md:100`); anyone holding a paired unlocked device can press granted controls — no on-device user auth, impact bounded by grant + revocation + rate limits (`docs/RELAY_SECURITY.md:35-37`); stale pairing codes linger past the 120 s TTL (refused, cosmetic; `docs/jury/ADVERSARIAL_AUDIT_V2.md:92-96`). Counterweights: no secrets in repo/logs/captures scanned at release (:99), relay id fragment in video is a random session id (`docs/jury/VIDEO_BUILD_V2.md:61-63`), Meta-only runtime statically + trace enforced (`docs/jury/CLAIM_EVIDENCE_MATRIX.md:41`). Impact: −0.5.

### Authorization / privacy / transport / revocation / physical-action verdicts (one line each, code-grounded)

- **Authorization:** grants + key fingerprint + lease + rate/burst checked at dispatch; relay can only name `{control_id}`, never skill/target/params (`src/fabric/relay.py:162-185`) — SOUND, minus the re-pair `full_control` residue above.
- **Privacy:** local-first, consent-gated cloud/voice, minimization-not-anonymity honestly labeled — SOUND for a hackathon; no on-device auth is the accepted gap.
- **Transport:** relay channel aead1 sealed post-negotiation with plaintext refusal (`src/fabric/aead.py:84-96`); BridgeWindows v4 plaintext-on-LAN is the exception — SPLIT verdict, lan-only until v5.
- **Revocation:** local-exile semantics (`src/fabric/relay.py:318-325`) + grant-generation checks + vault-key deletion (`src/fabric/relay_store.py:82-92`) — SOUND for new admissions; no physical cancellation, as disclosed.
- **Physical-action claims:** typed skills (no raw DP numbers from clients), per-command consent, auto-stop moves, non-undoable labeling pre-approval, `EXECUTED_UNVERIFIED` where no oracle exists — CLAIMS MATCH CODE; motion itself unobserved is an Impact gap, not a security lie.

### Strongest rejection reason

> The pairing ceremony — the root of trust for every relay key — uses a 6-digit code that the project's own docs admit falls to offline GPU brute force in minutes if the transcript is captured, yielding a long-lived key; combined with a consent flag that survives re-pairing and a plaintext PC bridge carrying arbitrary `pc_job` commands, a security-first judge cannot call this first-place hardening yet, however excellent the MAC/replay/revocation machinery above that root is.

### Concrete fixes (ordered by leverage)

1. Ship PAKE (SPAKE2/CPACE) enrollment per the documented follow-up (`docs/KNOWN_LIMITATIONS.md:23`) — or, short of that, shorten relay-key lifetime + require re-confirmation for `full_control`-gated skills so a brute-forced key buys less.
2. Clear `full_control` on every fresh pairing + require one tap to re-allow, with the stated acceptance test (re-pair → flag false until tapped; `docs/jury/ADVERSARIAL_AUDIT_V2.md:87-89`), and land the open A1 companion reset (`docs/jury/JUDGE_SIMULATION_2026-11-01.md:24`).
3. Implement sealed v5 for BridgeWindows per the existing design doc (PSK-confirmed X25519 + HKDF + XChaCha20-Poly1305, no silent downgrade; `docs/KNOWN_LIMITATIONS.md:28`) — or restrict `pc_job` to USB/adb-forward transports until v5 ships.
4. Clear the stale pairing-code card on TTL expiry (`docs/jury/ADVERSARIAL_AUDIT_V2.md:92-96`) and add a cross-restart pair-start cooldown to close the "5-guess budget resets on fresh pair-start" acceptance (`docs/KNOWN_LIMITATIONS.md:23`).
5. Resolve or formally bound the 2→16 amplification: keep the "unresolved" label (`docs/jury/FRONTIER90_REPORT_2026-11-01.md:35-37`) but add a fuzzed-adversarial-relay run (the current FakeCompanion is "cooperative, not adversarial; no fuzzed-relay run" — `docs/jury/ADVERSARIAL_AUDIT_18.md:30-41`) as the acceptance bar.

### What proof would raise the score

- Fix #2 landed + tested: +1.0 (→ 6.5/10).
- Plus v5 sealed bridge OR `pc_job` transport restriction: +1.0 (→ 7.5/10).
- Plus PAKE enrollment or key-lifetime hardening with a third-party-readable ceremony description: +1.5 (→ 9.0/10).
- Fuzzed-relay run alone: +0.5. UNKNOWN requiring verification: Companion-side (Java/Kotlin) enforcement of nonce cache, aead1 mirror, and hold-to-send was NOT re-read in this pass (out of the assigned small-inspection budget) — verify `RelayServer.java`/`Aead` class mirror claims (`src/fabric/aead.py:8`) before citing device-side guarantees as verified.

---

## Cross-cutting notes for the jury-first-place push

1. **Scoring weights are the weakest citation in the whole pack.** Everything else cites file+line; the 30/25/25/20 split cites a participant-provided guide no judge can see (`docs/jury/COMPLIANCE_CHECKLIST.md:17`). If the portal shows different weights, Judge 4's and Judge 5's mappings shift. Verification step: owner opens the accepted Official Rules + portal and confirms items 5–8, 13, 16–19 (`docs/jury/COMPLIANCE_CHECKLIST.md:35`).
2. **The three judges agree on the top-3 fix list:** (a) one manual-press + motion-observed S5 run; (b) submitted-revision license declared portal-clean; (c) `full_control` re-pair clearing. Those three moves lift all three scores simultaneously.
3. **Nothing in this draft upgrades any SIMULATED/UNVERIFIED/BLOCKED label.** Paid Meta cloud stays BLOCKED with $0 spent (`docs/jury/CLAIM_EVIDENCE_MATRIX.md:59`); cloud escalation stays SIMULATED without an ACCEPTED live receipt (:32); F90 stays software-tested (`README.md:66-81`); Glimmer runtime numbers stay OOM-blocked on the author host (`docs/jury/JUDGE_SIMULATION_2026-11-01.md:51`).
4. **No git, build, test, install, network-write, or device action was taken in this pass** per task constraints. All verdicts rest on the file bodies listed in the header, read 2026-11-02, plus the two public event pages fetched 2026-11-02.
