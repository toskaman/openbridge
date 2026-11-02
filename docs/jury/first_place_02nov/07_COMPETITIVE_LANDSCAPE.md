# Competitive landscape — OpenBridge jury pack (first-place track, 02 Nov 2026)

Method: every material claim carries a citation (repo `path + line`, or `URL + access date`).
Rule applied throughout: a competitor is never said to lack a feature unless the
checked sources were actually inspected — otherwise the cell says UNKNOWN with the
exact verification step. All web sources accessed 2026-11-02 unless noted.

## 0. Scoring context — what is verified vs assumed

- VERIFIED (public pages): Indie Developer track is "judged on creativity,
  technical ambition, and whether it works"; themes are "Build for Your World"
  and "Push the Frontier" —
  https://dev.meta.ai/events/global-hackathon (accessed 2026-11-02),
  https://cerebralvalley.ai/e/meta-ai-developer-hackathon (accessed 2026-11-02).
- UNKNOWN: the percentage split "Impact 30% / Creative tooling 25% / Demo 25% /
  Technical depth 20%". It appears in the task brief but was NOT found on either
  public page fetched above, and a repo search of `docs/jury/*.md` for
  scoring/percentage terms returned zero hits.
  Verify by: opening the participant guide / submission portal / organizer Discord
  and quoting the scoring section verbatim before using percentages in any
  jury-facing claim.

## 1. Competitor profiles (factual, cited)

### 1.1 Home Assistant (HA)

- Open-source home automation; "puts local control and privacy first"; "1500+
  integrations" — https://www.home-assistant.io/ (accessed 2026-11-02).
- Integration catalog filters by connection (Local/Cloud) and IoT class (Local
  Push/Polling, Cloud Push/Polling…) —
  https://www.home-assistant.io/integrations/ (accessed 2026-11-02).
- Automations = triggers + conditions + actions, built in a no-code editor; plus
  scripts (saved step lists), scenes (saved device states), blueprints (shared
  templates) — https://www.home-assistant.io/docs/automation/ (accessed 2026-11-02).
- Dashboards: "comes with a dashboard out of the box, automatically generated
  from the devices you add"; visual drag-and-drop builder; per-audience boards
  (kitchen tablet, guests) —
  https://www.home-assistant.io/dashboards/ (accessed 2026-11-02).
- Local AI: the Ollama integration "adds a conversation agent … powered by a
  local Ollama server"; device control through it is explicitly "an experimental
  feature that provides the AI access to the Assist API"; control is scoped to
  user-exposed entities; requires an external Ollama server —
  https://www.home-assistant.io/integrations/ollama/ (accessed 2026-11-02).
- Permissions: policies attach to groups; the owner is always exempt; the only
  policy category is `entities` (entity/device/area/domain/all) with
  read/control/edit; built-in groups Administrators / Users / Read-only; Users
  control the same entities as admins — admin-ness only gates configuration —
  https://contributors.home-assistant.io/core/internals/permissions/ (accessed 2026-11-02).
- Auth model: first user is owner with special privileges; admin toggle per user —
  https://www.home-assistant.io/docs/authentication (via search snippet, accessed 2026-11-02;
  page body not opened — verify before quoting verbatim).
- Matter: HA announced official CSA Matter certification (first open-source
  project) — https://www.allthethings.best/home-assistant-announces-official-matter-certification/
  (secondary report, via search snippet, accessed 2026-11-02; verify against CSA
  certified-product list before citing as fact).

### 1.2 Node-RED

- Flow-based visual programming: nodes (one input, many outputs), flows (tabs),
  context (node/flow/global), messages (`msg.payload` convention), subflows,
  installable palette nodes — https://nodered.org/docs/user-guide/concepts
  (accessed 2026-11-02). IoT-oriented IF/THEN wiring incl. device nodes —
  http://docs.particle.io/reference/cloud-apis/node-red (via search snippet, accessed 2026-11-02).
- Security model: "By default, the Node-RED editor is not secured — anyone who
  can access its IP address can access the editor and deploy changes"; suited
  "only … on a trusted network"; hardening = HTTPS, editor/admin `adminAuth`
  (credentials or OAuth/OpenID), HTTP-node security —
  https://nodered.org/docs/user-guide/runtime/securing-node-red (accessed 2026-11-02).
- No per-action consent gate, no per-act revocation, and no built-in independent
  read-back oracle were found in the two inspected core pages (concepts,
  securing-node-red). Individual contrib nodes may implement their own checks —
  UNKNOWN per node; verify per node at https://flows.nodered.org/.

### 1.3 n8n

- "Fair-code licensed workflow automation tool that combines AI features with
  business process automation"; cloud or self-hosted —
  https://docs.n8n.io/ (accessed 2026-11-02).
- AI agents two ways: the AI Agent node ("connect a chat model and one or more
  tools, and the agent decides which tools to call") and the newer standalone
  Agents builder, marked Preview ("can make mistakes") —
  https://www.lilachbullock.com/n8n-ai-agents/ and
  http://dev.to/crypteasensei/n8n-ai-agent-tutorial-2026… (secondary reports via
  search snippets, accessed 2026-11-02; verify against docs.n8n.io AI-agent pages).
- Self-hosted AI starter kit ships n8n + Ollama + Qdrant + Postgres via Docker —
  secondary report via search snippet (accessed 2026-11-02; verify at
  https://github.com/n8n-io/self-hosted-ai-starter-kit).
- Credential store, workspace roles, execution logs: NOT inspected — UNKNOWN.
  Verify at https://docs.n8n.io/credentials/ and user-management pages before
  claiming anything about n8n permissions/revocation.

### 1.4 KDE Connect

- Cross-device (phone/desktop) integration: file/link share, phone-file browsing,
  notification sync + reply, pre-defined/custom remote commands, multimedia
  control, presentation remote, virtual trackpad/input, ring-my-phone, battery
  level — https://kdeconnect.kde.org/ (accessed 2026-11-02).
- Trust/permissions: per-plugin toggles; Android permissions map to plugins
  (notification access, storage, SMS/phone, accessibility for remote input,
  background location for trusted networks) —
  https://play.google.com/store/apps/details?id=org.kde.kdeconnect_tp and
  https://www.linuxfordevices.com/tutorials/linux/kde-connect (via search snippets,
  accessed 2026-11-02).
- Pairing-based trust; unpairing as trust removal: NOT verified on an official
  page — UNKNOWN. Verify at https://userbase.kde.org/KDEConnect.
- AI-generated controls, consent-per-act gates, read-back oracles: not found on
  the inspected official pages (homepage + store listing). Absence-of-evidence,
  not evidence-of-absence — do not cite as "KDE Connect lacks X" beyond the
  inspected pages.

### 1.5 Amazon Alexa (smart home)

- Matter devices "connect directly to Alexa without a separate hub or skill …
  control your device locally, reducing latency and improving reliability" —
  https://developer.amazon.com/en-US/docs/alexa/smarthome/matter-support.html
  (via search snippet, accessed 2026-11-02).
- Local protocols: BLE mesh, Matter over Wi-Fi/Thread, Zigbee; cloud path via
  Smart Home Skill API v3 / Alexa Connect Kit / Alexa Built-in —
  https://developer.amazon.com/en-US/docs/alexa/smarthome/what-is-smart-home.html
  and …/smart-home-general-apis.html (via search snippets, accessed 2026-11-02).
- Per-act consent gates / read-back oracles / per-device revocation semantics:
  NOT inspected — UNKNOWN. Verify in Alexa developer docs before claiming.

### 1.6 Google Home

- Local Home SDK "adds a local fulfillment path to route smart home intents"
  (Local Execution + Local Query); developers ship a TypeScript/JavaScript
  fulfillment app — https://developers.home.google.com/local-home/docs
  (via search snippet, accessed 2026-11-02).
- Matter "adds a local fulfillment path … you do not need to write a local
  fulfillment app for Matter" — https://developers.home.google.com/matter/overview
  (via search snippet, accessed 2026-11-02).
- Permissions API: apps request structure/device access via the user's Google
  account; denied device types stay inaccessible —
  https://developers.home.google.com/apis/android/permissions (via search snippet,
  accessed 2026-11-02).
- AI-generated new controls / independent read-back / revocation semantics: NOT
  inspected — UNKNOWN.

### 1.7 Apple HomeKit / Home app

- Home app controls accessories across Apple devices; home hub (Apple TV/HomePod)
  enables remote access + automations; scenes + automations (time, location,
  sensor, accessory-triggered) — https://www.apple.com/nz/ios/home/ and
  https://support.apple.com/en-afri/102313 (via search snippets, accessed 2026-11-02).
- iCloud syncs configuration across the user's devices; control can be shared
  with other iCloud users —
  https://support.apple.com/en-euro/guide/icloud/mm46097bf3b2/icloud (via search
  snippet, accessed 2026-11-02).
- Local-AI control generation / read-back / revocation: NOT inspected — UNKNOWN.

### 1.8 Samsung SmartThings

- Hub-connected devices via Matter, Zigbee, Z-Wave, LAN; Lua-based Edge Drivers
  "translate device-specific protocols … into the SmartThings Capability model"
  and "run locally on the Hub" — https://developer.smartthings.com/docs/devices/hub-connected/get-started
  (via search snippet, accessed 2026-11-02); Rules API executes automations locally —
  https://developer.samsung.com/smartthings/blog/en/2021/08/19/new-smartthings-edge-for-devices-and-automations
  (via search snippet, accessed 2026-11-02).
- Note: SmartThings' "Capability model" is the closest industry analogue to a
  capability abstraction — credit it; OpenBridge's differentiator is AI
  *synthesis* of new capabilities, not the abstraction itself.
- Consent/read-back/revocation semantics: NOT inspected — UNKNOWN.

### 1.9 openHAB

- "Vendor and technology agnostic open source automation software"; "more than
  400 different technologies and systems"; rules engine (triggers, scripts,
  actions, notifications, voice); runs on Linux/macOS/Windows/Pi/Docker/Synology —
  https://www.openhab.org/ (accessed 2026-11-02).
- "No Cloud Required … keeps your data privately at home and talks directly to
  your local devices"; cloud-friendly via connectors —
  https://www.openhab.org/ (accessed 2026-11-02).
- Matter binding supports Matter spec 1.6.1 and earlier, "allows local control
  of openHAB devices from other ecosystems" —
  https://next.openhab.org/addons/bindings/matter/ (via search snippet, accessed 2026-11-02).
- AI-generated controls / consent gates / read-back / revocation: NOT inspected — UNKNOWN.

### 1.10 Matter (Connectivity Standards Alliance)

- Interoperability standard for smart home/IoT; "always allowing local control
  as an option"; fixed device models (e.g. On/Off, Level Control) every
  controller understands; 300+ member companies incl. Amazon, Apple, Google,
  Samsung — https://en.wikipedia.org/wiki/Connected_Home_over_IP and vendor
  explainers (via search snippets, accessed 2026-11-02; for jury-grade citation,
  verify against https://csa-iot.org/all-solutions/matter/ — NOT opened).
- Matter is a *protocol*, not an agent: it standardizes control paths but does
  not itself generate controls, gate consent per act, or verify outcomes —
  framing inference from the above sources; protocol-conformance specifics UNKNOWN.

## 2. Comparison matrix

Legend: YES = confirmed in an inspected source · PARTIAL = confirmed subset ·
NO(page) = not found on the inspected pages only (not a global claim) ·
UNKNOWN = not inspected, verification step in §4.
"OB" = OpenBridge, cited to repo paths (branch jury/first-place-02nov).

| Dimension | Home Assist. | Node-RED | n8n | KDE Connect | Alexa | Google Home | HomeKit | SmartThings | openHAB | Matter | OpenBridge |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Discovery (auto-find devices) | YES (1500+ integrations, catalog)¹ | PARTIAL (per-node) | UNKNOWN | YES (LAN pair)⁴ | YES (Matter commiss.) | YES (commission) | YES (pair) | YES (hub protocols) | YES (400+ techs)⁹ | YES (commission) | YES (mDNS/SSDP/ADB/Freebox/BLE-relay)ⓐ |
| Capability modeling | YES (entity/device/area model)³ | NO(page) (msgs/flows)² | UNKNOWN | NO(page) (plugins)⁴ | YES (Skill APIs) | YES (traits; not opened → treat as PARTIAL) | YES (accessory model) | YES (Capability model)⁸ | YES (things/channels; PARTIAL — not opened) | YES (fixed device models)¹⁰ | YES (verified-capability graph, strong-ID merge)ⓑ |
| Cross-device actions | YES (automations trigger/cond/action)³ | YES (flows)² | YES (workflows)³ⁿ | YES (remote cmd/media/input)⁴ | YES (routines; PARTIAL — not opened) | YES (automations; PARTIAL — not opened) | YES (scenes/autom.)⁷ | YES (Rules API local)⁸ | YES (rules)⁹ | NO(page) (protocol only) | YES (DAG workflows, quiet-mode pair)ⓒ |
| AI-generated NEW controls | PARTIAL (auto dashboard from devices; LLM controls existing entities only)¹ᵈ | NO(page) | PARTIAL (agents call existing tools)³ⁿ | NO(page) | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | NO(page) | YES (Glimmer TV panel bound 4/4, installed, dispatched)ⓓ |
| Device-independent surfaces | YES (per-audience dashboards, apps)¹ᵈ | PARTIAL (dashboard nodes; not opened) | UNKNOWN | PARTIAL (phone↔desktop only)⁴ | PARTIAL (app/voice) | PARTIAL (app/voice) | YES (all Apple devices)⁷ | YES (app) | YES (web/iOS/Android)⁹ | NO(page) | YES (phone/TV/Watch7 companions, migration)ⓔ |
| Permission enforcement | YES (group entity policies; owner exempt)¹ᵖ | PARTIAL (editor/admin auth; per-act NO(page))²ˢ | UNKNOWN | PARTIAL (per-plugin toggles + OS perms)⁴ | PARTIAL (skill enablement; per-act UNKNOWN) | PARTIAL (Permissions API grants)⁶ | PARTIAL (home sharing; per-act UNKNOWN) | UNKNOWN | UNKNOWN | PARTIAL (fabric ACLs; UNKNOWN — not opened) | YES (per-act consent + fingerprint-bound preview)ⓕ |
| Verification / read-back | PARTIAL (state display; oracle UNKNOWN) | NO(page) | UNKNOWN | NO(page) | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | NO(page) | YES (independent oracles: OCR, dumpsys, Tuya re-read, polls)ⓖ |
| Revocation (+ verified deny) | PARTIAL (remove user/integration; verified-deny UNKNOWN) | NO(page) | UNKNOWN | UNKNOWN (unpair — verify) | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | PARTIAL (fabric removal; verify) | YES (revoke→deny verified, relay_revoke)ⓗ |
| Local-model operation | YES (Ollama conversation agent, experimental control)¹ᵒ | NO(page) (calls external models) | PARTIAL (self-hosted + Ollama kit; verify) | NO(page) | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | NO(page) | YES (Llama 3B + Glimmer 30B local, digest-pinned, Meta-only registry)ⓘ |
| Unknown-device extensibility | YES (custom integrations/HACS; PARTIAL — HACS not opened) | YES (custom nodes)² | YES (custom nodes/code)³ⁿ | NO(page) | UNKNOWN | UNKNOWN | UNKNOWN | PARTIAL (custom Edge drivers)⁸ | YES (bindings)⁹ | PARTIAL (certified types only) | YES (5-step promotion pipeline; transplant path)ⓙ |

Citation keys (all web accessed 2026-11-02):
¹ homepage fetch · ¹ᵈ /dashboards/ fetch · ¹ᵒ /integrations/ollama/ fetch ·
¹ᵖ contributors permissions fetch · ³ /docs/automation/ fetch · ² concepts fetch ·
²ˢ securing-node-red fetch · ³ⁿ docs.n8n.io fetch + secondary AI-agent reports ·
⁴ kdeconnect.kde.org fetch + store snippet · ⁶–¹⁰ search-snippet sources named in §1.
Repo keys: ⓐ CLAIM_EVIDENCE_MATRIX.md:24 · ⓑ same:25 · ⓒ VERIFIED_CAPABILITIES.md:53-59
+ matrix:46,57 · ⓓ matrix:58 + JURY_START_HERE.md:63 · ⓔ VERIFIED_CAPABILITIES.md:38-44
+ README.md:54 · ⓕ README.md:30 + VERIFIED_CAPABILITIES.md:53-59 ·
ⓖ JURY_START_HERE.md:63-67 + matrix:57-58,61,66 · ⓗ matrix:58,61 + JURY_START_HERE.md:63-64 ·
ⓘ src/ai/registry.py:6-7,23-24 + VERIFIED_CAPABILITIES.md:67-68 ·
ⓙ VERIFIED_CAPABILITIES.md:77-80 + README.md:68-79.

## 3. Fairness ledger — what competitors definitively HAVE (never claim otherwise)

1. Local control without cloud: HA, openHAB, SmartThings Edge, Matter, HomeKit,
   Google/Amazon local paths — all predate and exceed OB scale.
2. Auto-generated UI from devices: HA ships this out of the box (§1.1). OB's
   claim is strictly narrower: AI synthesis of a *new cross-device control that
   never existed as an integration* (§2 row 4), not dashboards.
3. Local-LLM device control: HA + Ollama does this today (experimental, Assist
   API, exposed-entity scoping — §1.1). OB's narrower claims: Meta-models-only
   runtime (registry-enforced), digest-pinned local models, and per-act consent +
   read-back + revocation around every AI proposal.
4. Visual cross-device orchestration: Node-RED flows, n8n workflows (+ AI agents
   calling tools), HA automations/scripts/scenes/blueprints, SmartThings Rules.
   OB does not invent orchestration; its DAG composer is one more instance.
5. Capability abstractions: SmartThings Capability model, HA entity/device/area
   model, Matter device models, openHAB things/channels. OB's graph + strong-ID
   merge is an implementation, not an invention.
6. Phone↔desktop cross-device control with per-feature toggles: KDE Connect.
7. Multi-protocol hubs with local execution: SmartThings, HA, openHAB at far
   larger device breadth (1500+/400+ vs OB's 35 evidence rows — README.md:24).

## 4. UNKNOWNs with exact verification steps

| # | Unknown | Verify by |
|---|---|---|
| U1 | Hackathon percentage scoring | Open participant guide/portal; quote scoring section verbatim |
| U2 | n8n credentials/roles/revocation | Open https://docs.n8n.io/credentials/ + user-management pages |
| U3 | n8n Agents GA vs Preview status | Open docs.n8n.io AI-agent pages (secondary reports say Preview) |
| U4 | KDE Connect unpair semantics | Open https://userbase.kde.org/KDEConnect |
| U5 | Alexa/Google/HomeKit per-act consent, read-back, revocation | Open respective developer docs; do not assume absence |
| U6 | HA Matter certification (secondary report) | Check CSA certified-product list |
| U7 | Matter fabric ACL specifics | Open https://csa-iot.org/all-solutions/matter/ + spec |
| U8 | Node-RED contrib-node safety features | Check per-node pages at https://flows.nodered.org/ |
| U9 | OB S5/S5b/S6 press/motion gaps (known limits) | Read DEMO_PHYSICAL_RUNBOOK.md + KNOWN_LIMITATIONS.md before demo claims |

## 5. Sources

Repo (branch jury/first-place-02nov @ 2351308): docs/jury/JURY_START_HERE.md,
docs/jury/VERIFIED_CAPABILITIES.md, docs/jury/CLAIM_EVIDENCE_MATRIX.md,
docs/jury/FRONTIER90_REPORT_2026-11-01.md, docs/jury/DEMO_BRIEF.md, README.md,
src/ai/registry.py. Web: all URLs above, accessed 2026-11-02; snippet-only
sources are labeled as such and must be opened before verbatim quotation.
