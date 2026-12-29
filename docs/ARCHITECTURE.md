# OpenBridge architecture

> 🇫🇷 [Lire en français](ARCHITECTURE.fr.md)

OpenBridge runs on a local PC using Python 3.12+ and the standard library. It discovers devices, proposes actions or custom controls, checks policy and owner consent, verifies outcomes by read-back, and records reversible changes for undo. See [UNIVERSAL_DEVICE_ARCHITECTURE.md](UNIVERSAL_DEVICE_ARCHITECTURE.md) for the five-layer device fabric model.

```text
User (Web UI / CLI / Android, TV, Watch Companion / ENGO Glasses)
  |
  v
[src/server.py | src/cli.py]
  |
  v
[src/ai/]  own command model -> pinned Llama 3.2 3B -> deterministic intent parser
  |
  v
[src/runtime/ & src/core/]  skill/capability -> policy & gate -> owner consent
  |
  v
[src/fabric/ & src/adapters/]  typed transport (LAN / BLE relay / ADB / HA / MQTT)
  |
  v
[Device] ---> read-back verification ---> receipt & exact undo
```

## What runs where

- `src/`: PC runtime, loopback HTTP server, CLI, device adapters, device fabric, local AI routing, and capability runtime.
- `companion/`: Android, Android TV, and Wear OS Companion app (`companion/android/`) for custom control screens, Bluetooth LE relay, notifications, and glasses relay.
- `site/`: Static website pages (`index.html`, `try.html`, `compatibility.html`, `benchmarks.html`, `integrate.html`, `brief.html`).
- `dev/`: Developer diagnostics, pairing scripts, benchmarks, hardware bench runners, and CI checks (`dev/check_whats_new.py`, `dev/device_registry.py`).
- `scripts/`: Build, setup, verification (`scripts/verify/bench.py`), release packaging, and README asset scripts.
- `tests/`: Automated unit, runtime, fabric, forge, contract, e2e, substrate, voice, integration, and partner tests.

## The main pieces of `src/`

- `src/adapters/`: Device-specific protocol adapters and emulators (ActiveLook/ENGO, Android ADB, Freebox, Home Assistant, MQTT, Tuya local, UPnP-IGD, Windows bridge, and partner devices).
- `src/ai/`: Pinned Meta-only advisory runtime, OpenBridge's own command model, deterministic FR/EN voice intent parser, local speech-to-text, and VoiceAI Oracle.
- `src/core/`: Verifiable device agent, deterministic action gate, read-only policy inspection, and reversible-setting transactions with exact undo.
- `src/fabric/`: Bounded discovery (mDNS, SSDP, BLE, relay), conservative device registry, CPace/AEAD relay security, and adaptive route intelligence.
- `src/forge/`: Capability Forge deterministic capability compilation, untrusted JSON plan validation, and cross-device capability transplantation.
- `src/glasses/`: ENGO and ActiveLook smart glasses hub, drawing panel, menus, sport and navigation engines, and industrial HUD feeds.
- `src/mcp/`: Read-only Model Context Protocol (MCP) server over stdio for the OpenBridge device fabric (`src/mcp/server.py`).
- `src/runtime/`: Local `/api/v2` surface, command execution, typed skills, safe primitives registry, custom UI profiles, workflows, and state store.
- `src/substrate/`: V4 trust kernel that compiles model-authored manifests, binds owner approvals, and executes prebuilt typed primitives.
- `src/ui/`: Local web interface assets and translations (such as `src/ui/i18n/fr.json`; module docstrings are not listed in the repo map).
- `src/cli.py`: OpenBridge CLI exposing the same core features as the GUI from a terminal.
- `src/server.py`: Loopback-only HTTP server (`127.0.0.1:18765` by default) with explicit host/origin and CSRF boundaries.

## How a request flows

1. **Sentence or button:** A request arrives from the web UI, CLI, Android/TV/Watch Companion, or ENGO glasses.
2. **Understanding:** OpenBridge resolves the request using its own command model first (`src/ai/own_model.py`), then local Meta models such as the pinned Llama 3.2 3B (`src/ai/local_meta.py`), or the deterministic FR/EN intent parser (`src/ai/voice_intent.py`).
3. **Skill and capability:** The intent maps to a registered skill (`src/runtime/skills.py`) and typed capability (`src/runtime/capabilities.py`, `src/runtime/primitives.py`).
4. **Policy, gate, and consent:** Fixed policy rules (`src/core/policy.py`) and the deterministic gate (`src/core/gate.py`) check that the action is allowed and wait for owner approval (`src/core/agent.py`, `src/runtime/command.py`).
5. **Adapter and device:** Once approved, the runtime calls the adapter's typed transport (`src/adapters/`, `src/fabric/relay.py`) to send only allowlisted commands or settings to the device.
6. **Read-back and undo:** OpenBridge reads the device state back to verify the change and saves the previous setting in `src/core/transactions.py` for exact undo.

## Where data lives

- **Repository config:** Tracked files in the repository include `config/runtime_models.json`, `config/voice_profiles`, `docs/partners/partners.json`, and `docs/DEVICE_EVIDENCE.json`.
- **Per-user runtime files:** Local runtime state (`src/runtime/state_store.py`), durable relay pairings (`src/fabric/relay_store.py`), custom UI files, and OS-protected secrets (Windows DPAPI via `src/fabric/credential_vault.py`) live outside the repository working tree; temporary journals live outside working state ([QUICKSTART.md](QUICKSTART.md)), and nightly bench logs write to `artifacts/bench/`. Exact user data directory paths are not documented in the attached files (see [WORKSPACE.md](WORKSPACE.md)).

## Tests and CI

- **Unit and smoke tests:** Run `python -m unittest discover -s tests -v` to run the test suite (standard library only; the Google Home script tests need `pytest` and `PyYAML>=6`, plus `tzdata` on Windows, as in `.github/workflows/verify.yml`. At run time both are optional: the `[yaml]` and `[tz]` extras in `pyproject.toml`). PR checks also run `python -m unittest tests.unit.test_whats_new tests.unit.test_partner_commitments` and `python -m dev.device_registry --check`.
- **CI workflows** (`.github/workflows/`): `verify.yml` runs on every push and pull request on Windows, Ubuntu and macOS
  with Python 3.14.4 (unit tests, What's new gate, micro-benchmarks, ENGO emulator, browser checks); `install.yml`
  installs the demo edition on fresh Windows, Ubuntu and macOS runners and in Docker; `cleanroom.yml` is the heavier
  manual install lab; `release-windows.yml` and `docker.yml` build the Windows download and the container image for
  each release; `android.yml` and `companion-release.yml` build the Companion; `codeql.yml`, `scorecard.yml`,
  `forge.yml` and `pages.yml` cover code scanning, supply-chain checks, the Forge suite and the website.

## Editions

`src/runtime/edition.py` resolves the active tier in priority order: a valid offline signed license (`OB1.*`) → `OB_EDITION` → the `EDITION` marker file → `'full'`.

| Tier | Path | Models & entitlements |
|---|---|---|
| `demo` | Public open-source downloads (Windows zip, Docker, one-command installers) | Public models only (pinned Llama 3.2 3B via Ollama or deterministic parser); OpenBridge's own trained model is disabled |
| `full` / `community` | Public open-source source builds (`git clone`) | Full local capabilities with no local throttling; OpenBridge's own command model (`own_model`) allowed when installed |
| `pro` | Commercial (`OB1.*` offline signed license) | `own_model`, `fleet_ota`, `cloud_relay` |
| `enterprise` | Commercial (`OB1.*` offline signed license) | `own_model`, `fleet_ota`, `cloud_relay`, `rbac`, `siem_audit` |
| `oem` | Commercial (`OB1.*` offline signed license) | `own_model`, `fleet_ota`, `cloud_relay`, `rbac`, `siem_audit`, `oem_sdk` |

`demo` and `full` / `community` are the public open-source paths; `pro`, `enterprise`, and `oem` are commercial license-backed entitlement tiers (see [commercial plans](partners/PLANS.md)).

## Known gaps

- The Python package is still named `src` (`python -m src.server`, `python -m src.cli`) because "OpenBridge" is a provisional working name and the package will be renamed with the project.
- See [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md) for current functional and hardware limits.

