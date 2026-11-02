# Defensible breakthrough — OpenBridge jury pack (first-place track, 02 Nov 2026)

Companion to `07_COMPETITIVE_LANDSCAPE.md` (same citation rules; web accessed
2026-11-02). Goal: isolate the narrow claim that survives fair comparison.

## 1. What OpenBridge does NOT claim (invention ledger)

- Orchestration: Node-RED flows, n8n workflows, HA automations, SmartThings Rules
  all predate it (§07 §1.2/1.3/1.1/1.8).
- Local control / hubs / dashboards: HA (1500+ integrations, auto-generated
  dashboards), openHAB (400+ techs), SmartThings Edge all exceed OB breadth
  (§07 §3.1/§3.2/§3.7).
- Local-LLM device control: HA + Ollama ships it (experimental, Assist API,
  exposed-entity scoping — §07 §1.1). OB credits this explicitly.
- Capability abstractions: SmartThings Capability model, HA entity model, Matter
  device models (§07 §3.5).
- Phone↔desktop control: KDE Connect (§07 §1.4).

## 2. The narrow breakthrough (one sentence)

**Local Meta models compose new cross-device controls that never existed as
integrations — and every AI proposal clears deterministic validation, explicit
owner consent, and independent read-back before and after anything acts, with
revocation verified as denial — demonstrated on heterogeneous real hardware
with per-run receipts.**

Six elements, all required; no inspected competitor combines all six in one
system (§07 §2): (1) AI-synthesized NEW controls, (2) deterministic gates,
(3) per-act consent, (4) independent read-back, (5) verified revocation,
(6) local Meta models + receipted real-hardware runs. Each element alone exists
elsewhere — the conjunction is the claim.

## 3. Evidence per element (repo citations, branch jury/first-place-02nov)

1. New controls: Glimmer 30B TV vacuum panel, 4/4 buttons bound, OCR-verified
   render, installed on real TV, hold-press dispatched (tx-ab731d7b885b5e1a) —
   docs/jury/CLAIM_EVIDENCE_MATRIX.md:58; docs/jury/JURY_START_HERE.md:63.
2. Deterministic gates: Meta proposes (`authorizes_execution: false`,
   digest-pinned); gates authorize; refusals are first-class (TDD 3/3) —
   docs/jury/VERIFIED_CAPABILITIES.md:53-59,67-68; matrix:64.
3. Consent: per-privileged-act owner approval, fingerprint-bound previews —
   README.md:30; VERIFIED_CAPABILITIES.md:53-59.
4. Read-back: adb dumpsys (TV vol 22→21), Tuya re-read (dock ack), 15×2s polls
   (S5b), MUSIC 23→24 + repeat R1 (S6) — JURY_START_HERE.md:63-67; matrix:57,61,66.
5. Revocation: revoke→deny verified (S5), relay_revoke (S5b), watch cleared (S6) —
   matrix:58,61,66; JURY_START_HERE.md:63-64.
6. Local Meta + receipts: Llama 3B plans, Glimmer 30B panels; Meta-only registry
   (`META_MODELS`, `ALLOWED_HOSTS`, loopback-must-be-local) —
   src/ai/registry.py:6-7,23-25; 35 evidence rows (26 real hardware) —
   README.md:24.

Honest limits shipped with the claim: S5/S5b presses ADB-injected (labeled);
vacuum motion never observed; n=1 runs; watch shots absent —
JURY_START_HERE.md:30-33; VERIFIED_CAPABILITIES.md:21-23.

## 4. Pitch versions

### 10 seconds

"Meta AI invents controls your devices never had — a TV remote for your vacuum —
and every move is approved by you, proven by read-back, and revocable."

### 30 seconds

"Your devices were never designed to work together. OpenBridge lets local Meta
AI compose new cross-device controls — a TV panel driving a robot vacuum — that
no integration ever built. Nothing runs on AI's word alone: deterministic gates
validate it, you approve it, independent read-back proves it, and revocation
verifiably stops it. Real hardware, per-run receipts, limits labeled."

### 60 seconds

"Home Assistant gives you 1500 integrations and auto-generated dashboards; we
credit that fully. OpenBridge answers a different question: what about the
control nobody ever built? Our local Llama and Glimmer models compose it — a TV
panel for a robot vacuum, a watch button that quiets the room — from verified
capabilities. Then the AI steps back: deterministic gates validate the proposal,
you consent per act, the devices act, and independent oracles — OCR, system
dumps, device re-reads — prove the outcome. Revoke any grant and denial is
verified, not assumed. Thirty-five receipted runs on real phones, TVs, watches,
a vacuum, and a router — with every gap labeled, from injected presses to
unobserved motion. Meta proposes; proof disposes."

### 3 minutes (spoken spine + proof beats)

1. (0:00–0:30) The gap: integrations cover what vendors imagined; everything
   else needs a human wiring flows. Name the credited incumbents (HA, Node-RED,
   SmartThings) and what they own.
2. (0:30–1:15) The breakthrough live: ask in plain language → Glimmer panel
   appears on the real TV → press → vacuum dispatched → read-back confirms →
   revoke → denial verified. Cite tx-ab731d7b885b5e1a on screen.
3. (1:15–2:00) The safety spine: proposal ≠ permission. Show validation →
   fingerprint-bound preview → consent → execution → oracle → receipt; show a
   refusal rendered in the timeline.
4. (2:00–2:40) Breadth in 3 beats: quiet-mode pair (Llama plan, TV+vacuum),
   BLE relay handover (TV→phone), watch→TV volume (owner press, read-back).
5. (2:40–3:00) Honest close: state two limits aloud (injected presses,
   unobserved motion), restate the conjunction claim, invite reproduction
   (`python -m unittest discover -s tests`; `python -m src.cli judge demo`).

## 5. Anticipated judge objections (with honest answers)

- "HA + Ollama already does local AI control." Agree; narrow to: OB synthesizes
  *new* controls (not existing entities), wraps each in consent + oracle +
  verified revocation, and enforces Meta-only local models in code.
- "n=1, injected presses — is this real?" Partially: dispatch, revocation, and
  read-back are real-hardware verified; presses and motion are labeled gaps with
  an owner-gated runbook to close them. Never overclaim.
- "Why not just build an HA integration?" That yields one more prebuilt path;
  OB's thesis is on-demand synthesis of the path nobody prebuilt, fenced by gates.
- "Cloud Spark usage?" Blocked: no key, $0 spent (matrix:59); hosted Spark
  answered only synthetic facts with consent (matrix:33). Runtime is local Meta
  models + rules.

## 6. UNKNOWNs (do not pitch until verified)

- Percentage scoring split (see §07 §0) — pitch to the verified criteria
  (creativity, technical ambition, whether it works) instead.
- Whether any competitor added AI-synthesized controls after 2026-11-02 —
  re-check HA/n8n/SmartThings release notes before the final round.
