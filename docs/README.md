# Documentation

> 🧭 **New here?** [Start here](START_HERE.md): a short path for decision-makers, engineers and QA.
>
> 🏠 [Home Assistant bridge](HOME_ASSISTANT.md) · 🧰 [Integrate your device](INTEGRATE_YOUR_DEVICE.md) · 🛠️ [Contributing](../CONTRIBUTING.md)

Start with the [project overview and install](../README.md). The first table is the current documentation; the
second one is history, kept for provenance.

## Current

| Need | Read |
|---|---|
| Install and first run | [Install in one command](../README.md#try-it-in-2-minutes-no-hardware-needed), [quickstart](QUICKSTART.md), [offline demo](OFFLINE_DEMO.md), [tutorials (one task each)](tutorials/README.md), [platforms](PLATFORMS.md), [headless / server use](HEADLESS_DEPLOYMENT.md) |
| How it is built | [Architecture (one page)](ARCHITECTURE.md), [universal device architecture](UNIVERSAL_DEVICE_ARCHITECTURE.md), [contributing](../CONTRIBUTING.md), [code of conduct](../CODE_OF_CONDUCT.md) |
| Language | The PC interface is in English and French: **FR / EN** at the top (translations: `src/ui/i18n/fr.json`). |
| AI models | [Connect your own AI / API](AI_PROVIDERS.md), [own command model and training](AI_TRAINING.md), [model evaluation index](MODEL_USAGE_AND_EVALUATION.md). Public downloads run the demo edition (public models only, see [architecture](ARCHITECTURE.md#editions)). |
| Your own buttons | [Custom controls: buttons and profiles per screen](CUSTOM_CONTROLS.md), [device profiles (what Generate proposes)](DEVICE_PROFILES.md), [skills](SKILLS.md), [skill packs](SKILL_PACKS.md) |
| Your own names | [Name your devices, then say it](DEVICE_NAMES.md) ("démarre le PC1", "allume le port USB lampe") |
| Devices | [Android Companion](ANDROID_COMPANION.md), [smart glasses](GLASSES.md), [industrial HUD](INDUSTRIAL_HUD.md), [HUD Studio emulator](HUD_STUDIO.md), [MQTT](MQTT.md), [Home Assistant](HOME_ASSISTANT.md), [routers](ROUTER_ADAPTERS.md), [Freebox](FREEBOX_INTEGRATION.md), [Bluetooth](BLUETOOTH_LOCAL_AND_REMOTE.md), [discovery](DISCOVERY_PROTOCOLS.md), [capabilities](DEVICE_CAPABILITIES.md) |
| Something went wrong | [Troubleshooting](TROUBLESHOOTING.md), including what each Companion message means; [support policy](SUPPORT.md) |
| Testing on real hardware | [Hardware bench for the Companion](HARDWARE_BENCH.md), [test matrix](HARDWARE_TEST_MATRIX.md), [evidence ledger](evidence/EVIDENCE_LEDGER.md) |
| Security and privacy | [Security policy](../SECURITY.md), [threat model](THREAT_MODEL.md), [permissions and approvals](PERMISSIONS.md), [relay security](RELAY_SECURITY.md), [boundaries](safety/BOUNDARIES.md), [privacy](PRIVACY.md), [GDPR](GDPR.md), [transactions and undo](TRANSACTION_AND_UNDO.md) |
| Scope and risks | [Known limitations](KNOWN_LIMITATIONS.md), [device scope](DEVICE_SCOPE.md), [risk register](RISK_REGISTER.md), [roadmap](../ROADMAP.md) |
| Partners | [Partner program](partners/README.md), [hardware partners](partners/HARDWARE_PARTNERS.md), [ENGO × OpenBridge](partners/ENGO.md), [ENGO R&D hub](partners/engo/README.md) |
| API and contracts | [HTTP API](api/HTTP.md), [runtime contract](coordination/DEVICE_CAPABILITY_CONTRACT_V1.md), [routing contract](contracts/B2_SKILL_ROUTING_CONTRACT.md), [CLI reference](CLI_REFERENCE.md) |
| Forge | [Guide](forge/README.md), [publication contract](forge/VERIFIED_PUBLICATION.md), [architecture](forge/CAPABILITY_FORGE_ARCHITECTURE.md) |
| Licences and attribution | [Licensing](LICENSING.md), [third-party notices](../THIRD_PARTY.md), [licence](../LICENSE) |
| Ideas in development (not integrated) | [OpenBridge without a PC](concepts/PC_LESS_OPENBRIDGE.md), [native Matter plan](MATTER_PLAN.md) |
| Workspace maintenance | [Layout and safe cleanup](WORKSPACE.md) |

## History (Meta AI hackathon, October–November 2026)

Kept for provenance; they describe that time and do not override the current documentation. Licence statements
in them predate the move to the GNU AGPL-3.0 (30 November 2026).

| Topic | Read |
|---|---|
| Jury and demo | [Jury start here](jury/JURY_START_HERE.md), [showcase page](showcase/index.html), [final storyboard](jury/DEMO_STORYBOARD_FINAL.md), [physical runbook](jury/DEMO_PHYSICAL_RUNBOOK.md), [claim ↔ evidence matrix](jury/CLAIM_EVIDENCE_MATRIX.md) |
| Release status and evidence then | [Release status](archive/RELEASE_STATUS.md), [evidence index](archive/RELEASE_EVIDENCE.md), [consolidated checkpoints](archive/RELEASE_CHECKPOINTS.md), [hardware test history](HARDWARE_TEST_HISTORY.md) |
| Submission | [Worksheet](release/SUBMISSION_EVIDENCE.md), [jury rehearsal](release/JURY_REHEARSAL.md), [submission drafts](archive/submission/) |
| Results then | [Routing results](evaluation/routing-v1/RESULTS.md), [Forge v2 results](forge/evaluation-v2/RESULTS.md), [draft freeze guide](evaluation/routing-v1/explain/FREEZE_GUIDE.md) |
| Earlier pages | [README history](archive/README_HISTORY.md), [FSL licensing option (not adopted)](archive/LICENSING_FSL_OPTION.md), [Meta visual design proposal](archive/visual-meta-proposal.md), [free-credit policy (retired)](safety/FREE_CREDITS.md), [persistence](runtime/PERSISTENCE.md) |

Frozen registrations, gold labels, prompts, receipts and checksums keep their original files and bytes.
