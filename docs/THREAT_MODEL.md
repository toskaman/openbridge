# OpenBridge threat model

> 🇫🇷 [Lire en français](THREAT_MODEL.fr.md)

OpenBridge inspects and controls real physical devices in homes and workplaces. This document lists the assets, trust boundaries, current protections, and known gaps shown in the repository today.

## Scope and assets

In scope are the PC runtime, local web UI, CLI, Companion relays (Android phone, TV, Wear OS watch), device adapters, industrial HUD feeds, AI model routes, and the ENGO / ActiveLook glasses link.

- **Devices and their state:** phones, Android TVs, watches, PCs, routers, Home Assistant and MQTT devices, and industrial PLC readings.
- **Owner data:** device inventory, typed and spoken requests, receipts, approvals, learning logs, links, skills, and optional quality counts ([PRIVACY.md](PRIVACY.md), [GDPR.md](GDPR.md)).
- **Pairing secrets and tokens:** Companion pairing keys, session CSRF tokens, webhook Bearer tokens, BridgeWindows PSKs, Freebox app tokens, Home Assistant tokens, and connected AI API keys.
- **AI models:** pinned local Ollama models and optional owner-connected AI endpoints ([AI_PROVIDERS.md](AI_PROVIDERS.md)).
- **Glasses link:** ActiveLook / ENGO HUD display frames, notifications, industrial alerts, and operator tap responses ([INDUSTRIAL_HUD.md](INDUSTRIAL_HUD.md)).

## Trust boundaries

The tables below review seven boundaries using STRIDE: Spoofing (S), Tampering (T), Repudiation (R), Information disclosure (I), Denial of service (D), and Elevation of privilege (E). A protection is claimed only when a repository file shows it.

### 1. PC runtime and local web UI

| Threat (STRIDE letter + plain words) | What protects it today | Residual risk / gap |
|---|---|---|
| **S:** Remote web page sends requests to localhost pretending to be the UI. | Loopback bind `127.0.0.1` (the Docker image binds `0.0.0.0` inside the container and is published on the host loopback only, `-p 127.0.0.1:18765:18765`; the Host check below still applies), exact `Host` and `Origin` checks, 32-byte `X-CSRF-Token` checked with `hmac.compare_digest`, restrictive CSP ([src/server.py](../src/server.py), [release/THREAT_REVIEW.md](release/THREAT_REVIEW.md)). | Same-user local malware can contact loopback and read the session token; loopback is not an OS-user boundary ([RISK_REGISTER.md](RISK_REGISTER.md)). |
| **T:** Action or shell changes after the owner clicks consent, or Undo targets the wrong setting. | UI invalidates consent on command/shell edit, consumes consent before dispatch, and binds Undo to the original value ([release/CONTROL_CONSENT_REVIEW.md](release/CONTROL_CONSENT_REVIEW.md)). CLI requires preview-bound `--consent`; `--yes` cannot bypass ([src/cli.py](../src/cli.py)). | API consent proves a local caller sent consent, not human comprehension ([release/THREAT_REVIEW.md](release/THREAT_REVIEW.md)). |
| **I:** Secrets or private device IDs leak to the browser, logs, or public files. | Secrets stay in Windows DPAPI vault or env vars and are never served to the browser; raw Android serials stay inside the adapter; graph uses salted pseudonyms ([safety/BOUNDARIES.md](safety/BOUNDARIES.md), [GDPR.md](GDPR.md), [src/fabric/credential_vault.py](../src/fabric/credential_vault.py)). | Outside Windows, no OS secret store integration exists yet ([AI_PROVIDERS.md](AI_PROVIDERS.md), [src/server.py](../src/server.py)). Public receipts still need human privacy review ([release/THREAT_REVIEW.md](release/THREAT_REVIEW.md)). |
| **D:** Slow HTTP clients or repeated planning calls exhaust threads or CPU. | Bounded request bodies (64 KiB manifest cap in [src/server.py](../src/server.py)) with a 15 s total body deadline; request line + headers must arrive within 10 s in total; at most 128 connections at once, and when full the client that has waited longest for its headers is cut first ([src/runtime/http_guard.py](../src/runtime/http_guard.py); 200 slow clients do not delay a normal request, `tests/unit/test_http_guard.py`). Forge caps workspaces at 8 sessions and 1800 s TTL ([release/THREAT_REVIEW.md](release/THREAT_REVIEW.md)). | No per-caller rate limit on planning calls; a local process can still keep 128 connections busy with complete, slow requests ([release/THREAT_REVIEW.md](release/THREAT_REVIEW.md)). |
| **E:** Unapproved PC job or deep Windows control runs on the host. | Deep Windows rights stay off unless opted in ([src/fabric/pc_consent.py](../src/fabric/pc_consent.py)); `pc_run` is never bindable to a Companion button ([src/runtime/control_profiles.py](../src/runtime/control_profiles.py)). | The BridgeWindows link is encrypted (v5 sealed) and v4 agents are refused by default; `OPENBRIDGE_ALLOW_PLAIN=1` re-admits them (authenticated, not encrypted, a warning at each connection). The sealed offer itself is not MAC-covered, so `OPENBRIDGE_ALLOW_PLAIN=1` also re-opens a downgrade by an active LAN attacker ([RISK_REGISTER.md](RISK_REGISTER.md)). |

### 2. Companion relay over USB, Wi-Fi, and LAN

The one consent exception: a Companion installed on an attached device (paired or not) that is behind is updated to the signed Companion built on this PC without a new prompt; the update keeps the pairing and the app data. Every other install still needs consent.

| Threat (STRIDE letter + plain words) | What protects it today | Residual risk / gap |
|---|---|---|
| **S:** LAN attacker impersonates a paired phone, TV, or watch. | On-screen pairing code with 5-attempt limit ([src/server.py](../src/server.py)); CPace PAKE in Companion 0.13.0 ([src/fabric/cpace.py](../src/fabric/cpace.py), [RISK_REGISTER.md](RISK_REGISTER.md)); HMAC-signed messages with expiring nonces; PC polls device; the only port the PC opens for a phone is the update download described below ([RELAY_SECURITY.md](RELAY_SECURITY.md)). | CPace is required by default: legacy PBKDF2 pairing (offline guessing of a recorded 6-digit code) is refused unless the owner sets `OPENBRIDGE_PAIRING_ALLOW_LEGACY=1` for a Companion too old for CPace ([src/fabric/relay.py](../src/fabric/relay.py)). Relays paired before that change keep their keys. |
| **T:** Network attacker reads, alters, or replays relay messages. | `aead1` encrypt-then-MAC for Companion 0.10.0+ with plaintext refused afterwards ([src/fabric/aead.py](../src/fabric/aead.py), [RELAY_SECURITY.md](RELAY_SECURITY.md)); +/-30 s timestamp window; each `request_id` runs once ([RELAY_SECURITY.md](RELAY_SECURITY.md)). | Pre-negotiation or legacy traffic remains signed-but-plaintext on the LAN ([RELAY_SECURITY.md](RELAY_SECURITY.md)). |
| **R:** Someone else presses a granted control on a paired device, or a device sends false observations. | Signed outcomes and gesture/touch evidence are logged; observations are observe-only and never trigger actions alone ([RELAY_SECURITY.md](RELAY_SECURITY.md), [RISK_REGISTER.md](RISK_REGISTER.md)). | No on-device user auth; anyone holding an unlocked paired phone or watch can press granted controls ([RELAY_SECURITY.md](RELAY_SECURITY.md)). |
| **D:** Phantom touches or rapid presses repeat actions. | Hold-to-send, one press in flight (up to 20 s), 0.5 s rate limit, and suspension after more than 3 presses in 10 s ([RELAY_SECURITY.md](RELAY_SECURITY.md)). | Root cause of phantom touches on an unworn watch stays unproven; at-most-once delivery can lose a press on crash ([RELAY_SECURITY.md](RELAY_SECURITY.md)). |
| **E:** Compromised Companion tries to run ungranted skills or parameters. | Companion holds only `{control_id, label}`; PC owns skill, target, and params, drops unknown IDs, and checks grant generation and relay key fingerprint under lock ([RELAY_SECURITY.md](RELAY_SECURITY.md), [src/runtime/remote_controls.py](../src/runtime/remote_controls.py)). | An operation already admitted before revocation or shutdown may finish ([RELAY_SECURITY.md](RELAY_SECURITY.md)). |

### 3. Industrial HUD site feeds (HTTP webhook, MQTT, Modbus TCP)

| Threat (STRIDE letter + plain words) | What protects it today | Residual risk / gap |
|---|---|---|
| **S:** Unauthorized host injects fake alarms, procedures, or forklift alerts. | Webhook binds `127.0.0.1` by default and requires a Bearer token (`hmac.compare_digest`) off localhost; MQTT and Modbus refuse non-local hosts ([src/glasses/industrial_feed.py](../src/glasses/industrial_feed.py), [INDUSTRIAL_HUD.md](INDUSTRIAL_HUD.md)). | Loopback webhook needs no token if `--webhook-token` is unset. MQTT message authentication and Modbus TCP peer authentication are not documented ([src/glasses/industrial_feed.py](../src/glasses/industrial_feed.py)). |
| **T:** Malformed JSON or tampered LAN packets corrupt HUD state or write to a PLC. | JSON capped at 16 KiB and 50 items, validated before apply; Modbus uses read-only function 3 with header checks ([INDUSTRIAL_HUD.md](INDUSTRIAL_HUD.md), [src/glasses/industrial_feed.py](../src/glasses/industrial_feed.py)). | Webhook HTTP, MQTT, and Modbus TCP transport encryption (TLS/MQTTS) are not documented ([src/glasses/industrial_feed.py](../src/glasses/industrial_feed.py)). |
| **I:** Operator answers or callback traffic leak or go to an unintended host. | Webhook returns `Cache-Control: no-store` and `X-Content-Type-Options: nosniff`; MQTT password comes from `OB_MQTT_PASSWORD` ([src/glasses/industrial_feed.py](../src/glasses/industrial_feed.py), [INDUSTRIAL_HUD.md](INDUSTRIAL_HUD.md)). | `--webhook-callback` must be an http(s) URL on the local network (refused otherwise at startup) and is called with no proxy and no redirect ([src/glasses/industrial_feed.py](../src/glasses/industrial_feed.py), `tests/unit/test_industrial_callback.py`). HTTPS is not required on the LAN and the callback carries no authentication. |
| **D:** Message flood or silent vehicle hides an active hazard. | 16 KiB body cap, 50-item batch cap, 500-event buffer cap; silent vehicle in caution or danger shows `NO SIGNAL`, never clear ([src/glasses/industrial_feed.py](../src/glasses/industrial_feed.py), [INDUSTRIAL_HUD.md](INDUSTRIAL_HUD.md)). | Per-client rate limiting on `/hud` and callback thread caps are not documented ([src/glasses/industrial_feed.py](../src/glasses/industrial_feed.py)). |

### 4. Bluetooth LE to the glasses

| Threat (STRIDE letter + plain words) | What protects it today | Residual risk / gap |
|---|---|---|
| **S:** Nearby BLE device impersonates the glasses or another peripheral. | Local PC BLE runs passive scans up to 10 s and never connects; only static-random addresses are strong identity ([BLUETOOTH_LOCAL_AND_REMOTE.md](BLUETOOTH_LOCAL_AND_REMOTE.md)). | BLE pairing, bonding, and peer authentication for the ActiveLook / ENGO link between Companion and glasses are not documented. |
| **T:** Nearby attacker injects display frames or fake double taps over BLE. | PC-to-Companion hop uses the signed/AEAD relay channel ([RELAY_SECURITY.md](RELAY_SECURITY.md)); glasses hub requires a revocable grant ([src/glasses/cli.py](../src/glasses/cli.py)). | BLE link encryption and frame authentication between Companion and glasses are not documented. |
| **R:** Another person wearing the glasses acknowledges an alarm or procedure step. | Industrial answers record `--operator`, event type, timestamp, and `reaction_s` ([INDUSTRIAL_HUD.md](INDUSTRIAL_HUD.md)). | Wearer authentication on the glasses is not documented. |
| **D:** Radio interference or firmware latency delays acknowledgements. | Escalating alarm severity requires a new acknowledgement; silent close vehicles show `NO SIGNAL` ([INDUSTRIAL_HUD.md](INDUSTRIAL_HUD.md)). | ENGO 3 firmware reports double taps about 2 s late, drops accents, and does not report single taps ([INDUSTRIAL_HUD.md](INDUSTRIAL_HUD.md)). |

### 5. Home Assistant and MQTT gateways

| Threat (STRIDE letter + plain words) | What protects it today | Residual risk / gap |
|---|---|---|
| **S:** Untrusted host impersonates a local broker or Home Assistant server. | Shared local-network host guard ([src/fabric/netguard.py](../src/fabric/netguard.py)); MQTT refuses public brokers ([INDUSTRIAL_HUD.md](INDUSTRIAL_HUD.md)); entity IDs are hashed with instance or broker ([src/fabric/home_assistant_ingest.py](../src/fabric/home_assistant_ingest.py), [src/fabric/mqtt_ingest.py](../src/fabric/mqtt_ingest.py)). | TLS certificate verification and pinning for Home Assistant and MQTT brokers are not documented. |
| **T:** Untrusted LAN publisher triggers devices or spoofs state. | OpenBridge writes use typed primitives, `--consent ALLOW`, read-back, and receipts ([src/cli.py](../src/cli.py), [RISK_REGISTER.md](RISK_REGISTER.md)). | Broker ACLs and MQTT payload signing depend on the owner's broker setup; OpenBridge does not enforce them. |
| **I:** Home Assistant token or MQTT password leaks on disk or command line. | HA token is prompted hidden into the OS vault or read from `--token-env`, never argv ([src/cli.py](../src/cli.py)); MQTT HUD password uses `OB_MQTT_PASSWORD` ([INDUSTRIAL_HUD.md](INDUSTRIAL_HUD.md)). | Outside Windows, no OS vault integration exists yet, so tokens rely on environment variables ([AI_PROVIDERS.md](AI_PROVIDERS.md)). |
| **E:** Home Assistant token grants broader writes than intended. | OpenBridge exposes only allowlisted typed primitives with consent and `ha_undo` ([src/cli.py](../src/cli.py)). | Home Assistant long-lived access tokens carry the HA user's permissions; least-privilege token scoping is not documented. |

### 6. Local Ollama models

| Threat (STRIDE letter + plain words) | What protects it today | Residual risk / gap |
|---|---|---|
| **S:** Built-in model request routes to a remote or swapped server. | Fail-closed registry allows only `127.0.0.1` (`11437`, `11438`, `11434`); proxies and redirects disabled; no silent swap ([src/ai/registry.py](../src/ai/registry.py), [src/ai/local_meta.py](../src/ai/local_meta.py), [src/ai/glimmer.py](../src/ai/glimmer.py), [safety/BOUNDARIES.md](safety/BOUNDARIES.md)). | Registry checks configured identity, not benign weights or output correctness ([release/THREAT_REVIEW.md](release/THREAT_REVIEW.md)). |
| **T:** Prompt injection or bad plan triggers an unsafe physical write. | Model output is advisory only; deterministic gate, typed skills, and owner consent decide; no model text reaches ADB, routers, or a shell ([safety/BOUNDARIES.md](safety/BOUNDARIES.md), [src/core/gate.py](../src/core/gate.py)). | Local models are weak at planning; wrong proposals still depend on the owner reading previews ([RISK_REGISTER.md](RISK_REGISTER.md)). |
| **I:** Private facts or voice audio leave the machine. | Local models run on loopback; voice audio is transcribed locally and not saved; numeric allowlists bound agent facts ([PRIVACY.md](PRIVACY.md), [GDPR.md](GDPR.md), [src/ai/local_meta.py](../src/ai/local_meta.py)). | Transcribed request text can appear in local receipts and logs ([GDPR.md](GDPR.md)). |
| **D:** Large local models exhaust GPU VRAM. | STT VRAM admission with CPU fallback and worker isolation ([RISK_REGISTER.md](RISK_REGISTER.md)). | Multiple models still compete for one GPU; STT idle TTL is not shipped yet ([RISK_REGISTER.md](RISK_REGISTER.md)). |

### 7. Optional owner-connected AI APIs

| Threat (STRIDE letter + plain words) | What protects it today | Residual risk / gap |
|---|---|---|
| **S:** API key or prompt is forwarded to an unintended host. | Only the exact `(model, endpoint)` added by hand is allowed; HTTPS required outside loopback/LAN; proxies ignored; redirects refused ([AI_PROVIDERS.md](AI_PROVIDERS.md)). | Plain `http://` is allowed on private LAN addresses (`10/8`, `172.16/12`, `192.168/16`, `*.local`, `*.lan`), exposing keys on a shared LAN ([AI_PROVIDERS.md](AI_PROVIDERS.md)). |
| **T:** Remote API sends oversized or crafted output to force an action. | Replies capped at 512 KiB; intent parsing requires one JSON object (else escalation required); preview, consent, and read-back still apply ([AI_PROVIDERS.md](AI_PROVIDERS.md)). | A remote API can still propose a plausible wrong action that an owner approves by mistake. |
| **I:** Personal requests or API keys leave the PC unexpectedly. | Off by default; explicit consent required per non-loopback request (`--consent ALLOW-REMOTE` for tests); `ai_providers.json` refuses `api_key`; errors never echo keys or bodies ([AI_PROVIDERS.md](AI_PROVIDERS.md)). | Requests sent to a remote provider leave the PC under that provider's terms; no OS vault outside Windows ([GDPR.md](GDPR.md), [AI_PROVIDERS.md](AI_PROVIDERS.md)). |
| **D:** Slow or costly remote API stalls requests or runs up charges. | Timeout (`5..300` s, default 60 s) and `max_tokens` (`64..8192`, default 1024); kill switch applies; devices work with no AI ([AI_PROVIDERS.md](AI_PROVIDERS.md)). | OpenBridge has no built-in billing cap; spend limits depend on the external provider ([AI_PROVIDERS.md](AI_PROVIDERS.md)). |

## Safety limits

OpenBridge is an information layer. It never replaces certified safety systems such as machine guards, emergency stops, certified anti-collision, or person-detection systems ([INDUSTRIAL_HUD.md](INDUSTRIAL_HUD.md)).

- A vehicle that stops reporting while in the caution or danger zone shows `NO SIGNAL`, never "clear" ([INDUSTRIAL_HUD.md](INDUSTRIAL_HUD.md)).
- The Modbus poller reads holding registers only and never writes to a PLC ([src/glasses/industrial_feed.py](../src/glasses/industrial_feed.py)).
- Higher severity on an acknowledged alarm requires a new acknowledgement ([INDUSTRIAL_HUD.md](INDUSTRIAL_HUD.md)).
- ENGO 3 glasses report double taps about 2 s late, so the HUD must not be used for time-critical stops ([INDUSTRIAL_HUD.md](INDUSTRIAL_HUD.md)).

## Known gaps and next steps

- **No external security review yet:** an external security review has not been done yet. Automated checks (CodeQL, OpenSSF Scorecard, Sigstore build attestations) and bounded internal source reviews exist ([SECURITY.md](../.github/SECURITY.md), [release/THREAT_REVIEW.md](release/THREAT_REVIEW.md)), but they do not replace an independent audit or penetration test.
- **Legacy Companion pairing:** CPace is mandatory by default; update the remaining older Companions to 0.13.0+ so `OPENBRIDGE_PAIRING_ALLOW_LEGACY` is never needed ([src/fabric/relay.py](../src/fabric/relay.py)).
- **BridgeWindows transport:** v5 sealed is required by default since 6 Dec 2026; still to do: the Arduino ESP32 agents (v4 only, need `OPENBRIDGE_ALLOW_PLAIN=1`), MAC-covering the sealed offer in a future protocol version, and a 24 h soak ([RISK_REGISTER.md](RISK_REGISTER.md)).
- **CrowPanel ESPHome LAN bridge (port 18799):** plain HTTP with a shared token in the `X-OpenBridge-Token` header, because ESPHome's HTTP client cannot do the sealed channel; anyone on the LAN can read the token and replay panel actions (home controls only). It opens only when a token is configured, and `OPENBRIDGE_CROWPANEL_IP` refuses every other client address ([src/runtime/crowpanel_bridge.py](../src/runtime/crowpanel_bridge.py)). The ESP-IDF CrowPanel firmware (BridgeWindows-v4) uses the sealed link instead.
- **Companion update listener (port 18871):** plain HTTP on the PC's private LAN address, open only while a Companion is paired and an APK is ready. It serves two paths, the signed manifest and the APK; each request needs an HMAC made with the paired key, is valid 120 s and works once. Socket timeouts and a cap of 8 connections apply. The phone checks the manifest signature, the APK hash and the signing certificate before it asks to install. Remaining risk: anyone on the LAN can see the APK go by and can keep the 8 connections busy; used nonces are forgotten when OpenBridge restarts, inside the 120 s window ([src/runtime/companion_update.py](../src/runtime/companion_update.py)).
- **Non-Windows secret store:** add OS vault support outside Windows so tokens and pairings do not depend on env vars or memory ([AI_PROVIDERS.md](AI_PROVIDERS.md), [src/server.py](../src/server.py)).
- **Industrial feed hardening:** add TLS/MQTTS options, callback authentication and per-client rate limiting to [`src/glasses/industrial_feed.py`](../src/glasses/industrial_feed.py) (the callback is already limited to the local network).
- **Glasses BLE link:** document BLE pairing, encryption, and wearer-authentication assumptions for the ActiveLook / ENGO hop.
- **Same-user malware and HTTP DoS:** loopback tokens do not stop local malware running as the same OS user; header and body deadlines and a connection cap exist ([src/runtime/http_guard.py](../src/runtime/http_guard.py)), per-caller rate limits do not ([RISK_REGISTER.md](RISK_REGISTER.md), [release/THREAT_REVIEW.md](release/THREAT_REVIEW.md)).

## How to report

Do not open a public issue or discussion for a security problem. Follow [SECURITY.md](../.github/SECURITY.md) and email `info@lepcpro.fr` with the subject `[SECURITY] OpenBridge`. Acknowledgements normally arrive within 3 working days.
