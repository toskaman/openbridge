# OpenBridge permissions and approvals

> 🇫🇷 [Lire en français](PERMISSIONS.fr.md)

This guide explains what OpenBridge is allowed to do, who approves each action, and how to turn each feature off. Every statement below matches the repository code and documentation today.

## 1. Consent and approvals before actions

**What it can do**
- Run allowlisted typed primitives, workflows, device links, saved skills, and PC jobs after explicit owner approval ([src/cli.py](../src/cli.py), [safety/BOUNDARIES.md](safety/BOUNDARIES.md)).
- Bind CLI actions to `--consent ALLOW` or a preview hash (`--consent <hash>`) so `--yes` cannot bypass approval ([src/cli.py](../src/cli.py)).
- Bind each web UI consent checkbox to one exact command and shell, consuming consent before dispatch ([release/CONTROL_CONSENT_REVIEW.md](release/CONTROL_CONSENT_REVIEW.md)).
- Enable deep Windows PC control only if the owner opts in per PC ([src/fabric/pc_consent.py](../src/fabric/pc_consent.py)).

**What it cannot do**
- Execute an AI proposal without owner approval ([safety/BOUNDARIES.md](safety/BOUNDARIES.md)).
- Reuse one consent checkbox across two commands or after editing the command or shell ([release/CONTROL_CONSENT_REVIEW.md](release/CONTROL_CONSENT_REVIEW.md)).
- Write to routers or ISP boxes; they are read-only by policy ([TRANSACTION_AND_UNDO.md](TRANSACTION_AND_UNDO.md)).
- Run newly saved or imported skills and device links before the owner approves them ([src/cli.py](../src/cli.py)).

**How to turn it off**
- Deny pending approvals with `openbridge approvals deny`, revoke capabilities with `openbridge capabilities revoke <capability_id>`, or remove links and skills (`openbridge links remove ID`, `openbridge skills remove ID`) ([src/cli.py](../src/cli.py), [GDPR.md](GDPR.md)).
- Leave per-PC full control off (it is off by default; stored in `pc_full_control.json`, [src/server.py](../src/server.py)).

## 2. Read-back and undo

**What it can do**
- Save a durable SQLite snapshot before writing, read back the real device state after writing, and undo to the exact original state or recover after a crash ([TRANSACTION_AND_UNDO.md](TRANSACTION_AND_UNDO.md), [src/core/transactions.py](../src/core/transactions.py)).
- Record environment changes made outside the transaction engine (Companion install, ADB Wi-Fi, re-enabled app, Bluetooth, Freebox auth) and restore selected items on "Finish session" ([TRANSACTION_AND_UNDO.md](TRANSACTION_AND_UNDO.md), [src/fabric/session.py](../src/fabric/session.py)).

**What it cannot do**
- Write when exact restoration is impossible (`can_restore` fails closed) or overwrite external changes ([TRANSACTION_AND_UNDO.md](TRANSACTION_AND_UNDO.md)).
- Redirect Undo by changing a UI dropdown after a verified change ([release/CONTROL_CONSENT_REVIEW.md](release/CONTROL_CONSENT_REVIEW.md)).
- Mark an unconfirmed result as verified; unconfirmed writes are labelled unverified ([SECURITY.md](../.github/SECURITY.md)).
- Automatically undo items without a programmatic inverse; those are shown as `MANUAL` with exact steps ([TRANSACTION_AND_UNDO.md](TRANSACTION_AND_UNDO.md)).

**How to turn it off**
- Snapshot, read-back, and fail-closed guards are built into the runtime and cannot be turned off for physical writes ([safety/BOUNDARIES.md](safety/BOUNDARIES.md)).
- Undo a session action with `openbridge sessions undo` (requires `--consent`) or use the "Finish session" restore list ([src/cli.py](../src/cli.py), [TRANSACTION_AND_UNDO.md](TRANSACTION_AND_UNDO.md)).

## 3. Companion on a phone, TV, or watch

**What it can do**
- Run bounded BLE scans when the PC asks, returning observe-only results ([BLUETOOTH_LOCAL_AND_REMOTE.md](BLUETOOTH_LOCAL_AND_REMOTE.md), [RELAY_SECURITY.md](RELAY_SECURITY.md)).
- Show owner-granted buttons (`{control_id, label}`), queue one long-press request at a time, and display the PC's signed outcome ([RELAY_SECURITY.md](RELAY_SECURITY.md)).
- Queue typed commands for the PC and relay the ENGO glasses BLE link ([src/runtime/companion_commands.py](../src/runtime/companion_commands.py), [src/glasses/phone_feed.py](../src/glasses/phone_feed.py)).
- Report standing full-control consent from the device if enabled on the device ([src/runtime/remote_controls.py](../src/runtime/remote_controls.py)).

**What it cannot do**
- Pick the skill, target, or parameters of a control; invent unknown IDs; or bind `pc_run` to a button ([RELAY_SECURITY.md](RELAY_SECURITY.md), [src/runtime/control_profiles.py](../src/runtime/control_profiles.py)).
- Repeat a request ID or send an action on a short tap (hold-to-send is required, [RELAY_SECURITY.md](RELAY_SECURITY.md)).
- Open a connection to the PC on its own; the PC polls the Companion over the signed relay channel ([RELAY_SECURITY.md](RELAY_SECURITY.md)).
- Trigger actions from BLE observations alone ([RISK_REGISTER.md](RISK_REGISTER.md)).

**How to turn it off**
- Revoke every control on a relay with `openbridge dashboards revoke --relay <RID> --consent <hash>` or clear controls in the PC UI ([src/cli.py](../src/cli.py), [src/runtime/control_profiles.py](../src/runtime/control_profiles.py)).
- Close the Companion app on the device to stop scans and active relay polling ([BLUETOOTH_LOCAL_AND_REMOTE.md](BLUETOOTH_LOCAL_AND_REMOTE.md)).

## 4. Smart glasses (ENGO / ActiveLook)

**What it can do**
- Show menus, phone notifications, TV/vacuum controls, VoiceAI Oracle answers, and industrial HUD screens (alarms, vehicle proximity, procedures, site messages) ([INDUSTRIAL_HUD.md](INDUSTRIAL_HUD.md), [src/glasses/hub.py](../src/glasses/hub.py)).
- Send wearer double-tap answers (`acked`, `seen`, `step_done`, `procedure_finished`, `info_seen`) back to OpenBridge and connected site feeds ([INDUSTRIAL_HUD.md](INDUSTRIAL_HUD.md)).

**What it cannot do**
- Replace guards, emergency stops, certified anti-collision, or person-detection systems ([INDUSTRIAL_HUD.md](INDUSTRIAL_HUD.md)).
- Report single taps on ENGO 3; double taps arrive about 2 s late, and firmware fonts omit accents ([INDUSTRIAL_HUD.md](INDUSTRIAL_HUD.md)).
- Show a silent close vehicle as clear; it shows `NO SIGNAL` ([INDUSTRIAL_HUD.md](INDUSTRIAL_HUD.md)).

**How to turn it off**
- Stop `openbridge glasses run`, or revoke the glasses hub grant with `openbridge glasses` ([src/glasses/cli.py](../src/glasses/cli.py)).
- Omit `--site` to keep industrial HUD screens disabled ([INDUSTRIAL_HUD.md](INDUSTRIAL_HUD.md)).

## 5. Network exposure and default listeners

**What it can do**
- Bind the main server and web UI to loopback `127.0.0.1` only (for example `openbridge serve --headless --port 18765`, [src/server.py](../src/server.py), [HEADLESS_DEPLOYMENT.md](HEADLESS_DEPLOYMENT.md)). `--host 0.0.0.0` exists for the Docker image only: publish the port on the host loopback (`docker run -p 127.0.0.1:18765:18765 ...`); requests are still answered only when addressed to `127.0.0.1:18765`.
- Bind the industrial HUD webhook to `127.0.0.1:8795` by default ([src/glasses/industrial_feed.py](../src/glasses/industrial_feed.py)).
- Open opt-in LAN listeners only when started explicitly: BridgeWindows agent (`--windows-bridge` on a specific LAN bind address, [src/server.py](../src/server.py), [RISK_REGISTER.md](RISK_REGISTER.md)), headless agent (`openbridge agent start --port 9876`, [HEADLESS_DEPLOYMENT.md](HEADLESS_DEPLOYMENT.md)), and the time-limited LAN install/APK portal ([src/fabric/apk_portal.py](../src/fabric/apk_portal.py)).
- Run the read-only MCP server over stdio with no listening socket ([src/mcp/server.py](../src/mcp/server.py)).

**What it cannot do**
- Expose the main web UI on LAN interfaces by default ([src/server.py](../src/server.py)).
- Listen on the PC for incoming Companion connections ([RELAY_SECURITY.md](RELAY_SECURITY.md)).
- Send telemetry, analytics, or crash reports ([PRIVACY.md](PRIVACY.md)).

**How to turn it off**
- Stop the server or agent with Ctrl+C, SIGTERM, or service stop; shutdown drains requests, flushes journals, and closes listeners ([HEADLESS_DEPLOYMENT.md](HEADLESS_DEPLOYMENT.md)).
- Omit `--windows-bridge` and `--webhook-host` to keep HTTP listeners on loopback only.

## 6. Industrial HUD webhook and tokens

**What it can do**
- Accept `POST /hud` JSON payloads (`openbridge.hud/1`, up to 16 KiB and 50 messages) and serve `GET /hud/state` and `GET /hud/events?after=N` ([INDUSTRIAL_HUD.md](INDUSTRIAL_HUD.md), [src/glasses/industrial_feed.py](../src/glasses/industrial_feed.py)).
- Optionally POST every wearer answer as JSON to `--webhook-callback URL`. The URL must be on the local network (refused at startup otherwise); it is called with no proxy and no redirect ([src/glasses/industrial_feed.py](../src/glasses/industrial_feed.py)).

**What it cannot do**
- Bind to any address other than `127.0.0.1`, `localhost`, or `::1` without `--webhook-token`; startup raises `ValueError` ([src/glasses/industrial_feed.py](../src/glasses/industrial_feed.py)).
- Accept requests with a missing or wrong `Authorization: Bearer <token>` when a token is set (checked with `hmac.compare_digest`, [src/glasses/industrial_feed.py](../src/glasses/industrial_feed.py)).
- Apply malformed or oversized payloads; they fail with HTTP 400 or 413 ([src/glasses/industrial_feed.py](../src/glasses/industrial_feed.py)).

**How to turn it off**
- Omit `--webhook` when starting `openbridge glasses run`, omit `--webhook-callback` to stop outbound POSTs, or stop the glasses hub ([INDUSTRIAL_HUD.md](INDUSTRIAL_HUD.md)).

## 7. Modbus TCP read-only poller

**What it can do**
- Poll holding registers on a LAN PLC using Modbus TCP function code 3 (`1..125` registers per read) and raise or clear HUD alarms from thresholds with hysteresis ([src/glasses/industrial_feed.py](../src/glasses/industrial_feed.py), [INDUSTRIAL_HUD.md](INDUSTRIAL_HUD.md)).

**What it cannot do**
- Write registers, write coils, or alter PLC state; only function code 3 is implemented ([src/glasses/industrial_feed.py](../src/glasses/industrial_feed.py)).
- Poll any non-local or public IP address; `netguard.local_host` raises `PermissionError` ([src/glasses/industrial_feed.py](../src/glasses/industrial_feed.py)).

**How to turn it off**
- Omit `--modbus` and `--modbus-rules` when running `openbridge glasses run`, or stop the glasses hub ([INDUSTRIAL_HUD.md](INDUSTRIAL_HUD.md)).

## 8. AI models (local and owner-connected)

**What it can do**
- Run pinned local Meta models on loopback Ollama by default (Fast: Llama 3.2 3B; Smart: Muse Glimmer 30B) and local speech-to-text with no cloud traffic ([AI_PROVIDERS.md](AI_PROVIDERS.md), [src/ai/stt_local.py](../src/ai/stt_local.py)).
- Call an owner-added OpenAI-compatible or Ollama API only after the owner configures it by hand and grants explicit consent for each non-loopback request ([AI_PROVIDERS.md](AI_PROVIDERS.md)).

**What it cannot do**
- Ship or call a built-in paid cloud model ([safety/BOUNDARIES.md](safety/BOUNDARIES.md), [AI_PROVIDERS.md](AI_PROVIDERS.md)).
- Call an unlisted endpoint, follow HTTP redirects, use system proxies, or store `api_key` in `ai_providers.json` ([AI_PROVIDERS.md](AI_PROVIDERS.md)).
- Use plain `http://` outside loopback and private LAN ([AI_PROVIDERS.md](AI_PROVIDERS.md)).
- Skip preview, consent, or read-back verification when proposing an action ([AI_PROVIDERS.md](AI_PROVIDERS.md)).

**Demo edition:** the public downloads (Windows zip, Docker image, one-command installers) use public models only: the pinned Llama 3.2 3B when it is installed in Ollama, otherwise no model. OpenBridge's own trained command model is never used there ([src/runtime/edition.py](../src/runtime/edition.py)).

**How to turn it off**
- Remove a provider and its stored key with `python -m src.cli ai remove <name>`, or deactivate it in Settings -> Connected AI or via `POST /api/v2/ai/providers/activate` with `{"name": null}` ([AI_PROVIDERS.md](AI_PROVIDERS.md)).
- Devices stay fully usable without any AI model running ([AI_PROVIDERS.md](AI_PROVIDERS.md)).

## 9. How to revoke a device

**What it can do**
- Revoke all buttons on a paired Companion immediately with `openbridge dashboards revoke --relay <RID> --consent <hash>` ([src/cli.py](../src/cli.py)), or revoke the pairing from the PC so the pairing key is removed and all grants for that relay stop ([PRIVACY.md](PRIVACY.md), [RELAY_SECURITY.md](RELAY_SECURITY.md)).
- Re-pairing a Companion also invalidates prior grants because grants are bound to the relay key fingerprint ([RELAY_SECURITY.md](RELAY_SECURITY.md)).
- Erase local integration data with `openbridge ai remove <name>`, `openbridge learn reset --consent ALLOW`, `openbridge quality disable --forget`, `openbridge skills remove ID`, `openbridge links remove ID`, or by deleting the data folder (`%LOCALAPPDATA%\OpenBridge` or `~/.local/share/OpenBridge`) ([AI_PROVIDERS.md](AI_PROVIDERS.md), [GDPR.md](GDPR.md)).

**What it cannot do**
- Physically cancel an operation already admitted before revocation or shutdown, or recall observation bytes already delivered ([RELAY_SECURITY.md](RELAY_SECURITY.md), [release/THREAT_REVIEW.md](release/THREAT_REVIEW.md)).
- Unpair a Companion via a documented CLI subcommand: a dedicated CLI unpair command is not documented yet in the attached files.

**How to turn it off**
- Revoke the relay controls and pairing from the PC, stop the OpenBridge server (`server_close` halts polling and new dispatch admissions, [RELAY_SECURITY.md](RELAY_SECURITY.md)), and run "Finish session" restore or remove the data folder ([TRANSACTION_AND_UNDO.md](TRANSACTION_AND_UNDO.md), [GDPR.md](GDPR.md)).
