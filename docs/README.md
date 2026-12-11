# Documentation

> 🇫🇷 **[Lire cet index en français](README.fr.md)** · English is the default and canonical documentation language.
>
> 🧭 **New here?** [Start here](START_HERE.md): a short path for decision-makers, engineers and QA.
>
> 🏠 [Home Assistant bridge](HOME_ASSISTANT.md) · 🧰 [Integrate your device](INTEGRATE_YOUR_DEVICE.md) · 🛠️ [Contributing](../.github/CONTRIBUTING.md)

Start with the [project overview and install](../README.md). The first table is the current documentation; the
second one is history, kept for provenance. The [French index](README.fr.md) gives the same map in French, and
[LANGUAGE.md](LANGUAGE.md) explains which pages are translated.

## Languages

English is the default and canonical documentation language. French readers can start at the [French index](README.fr.md); [LANGUAGE.md](LANGUAGE.md) explains the translation rules and which reference pages stay English.

## Current

| Need | Read |
|---|---|
| Install and first run | [Install in one command](../README.md#try-it-in-2-minutes-no-hardware-needed), [quickstart](QUICKSTART.md), [offline demo](OFFLINE_DEMO.md), [tutorials (one task each)](tutorials/README.md), [platforms](PLATFORMS.md), [headless / server use](HEADLESS_DEPLOYMENT.md) |
| How it is built | [Architecture (one page)](ARCHITECTURE.md), [universal device architecture](UNIVERSAL_DEVICE_ARCHITECTURE.md), [contributing](../.github/CONTRIBUTING.md), [code of conduct](../.github/CODE_OF_CONDUCT.md) |
| Language | English is the default and canonical documentation language. The PC interface is also in English and French (**FR / EN** at the top; translations: `src/ui/i18n/fr.json`). French documentation starts at the [French index](README.fr.md); the rules are in [LANGUAGE.md](LANGUAGE.md). |
| AI models | [Connect your own AI / API](AI_PROVIDERS.md), [own command model and training](AI_TRAINING.md), [model evaluation index](MODEL_USAGE_AND_EVALUATION.md). Public downloads run the demo edition (public models only, see [architecture](ARCHITECTURE.md#editions)). |
| Your own buttons | [Custom controls: buttons and profiles per screen](CUSTOM_CONTROLS.md), [device profiles (what Generate proposes)](DEVICE_PROFILES.md), [skills](SKILLS.md), [skill packs](SKILL_PACKS.md) |
| Your own names | [Name your devices, then say it](DEVICE_NAMES.md) ("démarre le PC1", "allume le port USB lampe") |
| Devices | [Android Companion](ANDROID_COMPANION.md), [air quality](AIR_QUALITY.md), [smart glasses](GLASSES.md), [industrial HUD](INDUSTRIAL_HUD.md), [HUD Studio emulator](HUD_STUDIO.md), [MQTT](MQTT.md), [Tuya local](TUYA_LOCAL.md), [Home Assistant](HOME_ASSISTANT.md), [routers](ROUTER_ADAPTERS.md), [Freebox](FREEBOX_INTEGRATION.md), [Bluetooth](BLUETOOTH_LOCAL_AND_REMOTE.md), [discovery](DISCOVERY_PROTOCOLS.md), [capabilities](DEVICE_CAPABILITIES.md) |
| Something went wrong | [Troubleshooting](TROUBLESHOOTING.md), including what each Companion message means; [support policy](SUPPORT.md) |
| Testing on real hardware | [Hardware bench for the Companion](HARDWARE_BENCH.md), [test matrix](HARDWARE_TEST_MATRIX.md), [evidence ledger](evidence/EVIDENCE_LEDGER.md) |
| Security and privacy | [Security policy](../.github/SECURITY.md), [threat model](THREAT_MODEL.md), [permissions and approvals](PERMISSIONS.md), [relay security](RELAY_SECURITY.md), [boundaries](safety/BOUNDARIES.md), [privacy](PRIVACY.md), [GDPR](GDPR.md), [transactions and undo](TRANSACTION_AND_UNDO.md) |
| Scope and risks | [Known limitations](KNOWN_LIMITATIONS.md), [device scope](DEVICE_SCOPE.md), [risk register](RISK_REGISTER.md), [roadmap](ROADMAP.md) |
| Partners | [Partner program](partners/README.md), [hardware partners](partners/HARDWARE_PARTNERS.md), [ENGO × OpenBridge](partners/ENGO.md), [ENGO R&D hub](partners/engo/README.md) |
| API and contracts | [HTTP API](api/HTTP.md), [runtime contract](coordination/DEVICE_CAPABILITY_CONTRACT_V1.md), [routing contract](contracts/B2_SKILL_ROUTING_CONTRACT.md), [CLI reference](CLI_REFERENCE.md) |
| Forge | [Guide](forge/README.md), [publication contract](forge/VERIFIED_PUBLICATION.md), [architecture](forge/CAPABILITY_FORGE_ARCHITECTURE.md) |
| Licences and attribution | [Licensing](LICENSING.md), [third-party notices](THIRD_PARTY.md), [licence](../LICENSE) |
| Ideas in development (not integrated) | [OpenBridge without a PC](concepts/PC_LESS_OPENBRIDGE.md), [native Matter plan](MATTER_PLAN.md) |
| Design | [Palette, fonts, title scale, badges, themes and screenshots](DESIGN.md) |
| Workspace maintenance | [Layout and safe cleanup](WORKSPACE.md) |

## Translations

The French index mirrors this page and links every translated guide. All current non-generated top-level guides, contributor/security pages, tutorials, partner landing pages, generated integration READMEs and the main API/safety pages have French counterparts; the generated hardware matrix, historical evidence, machine-readable contracts and deep technical dossiers remain English and are described in French in that index, with a [French reading guide](HARDWARE_TEST_MATRIX_GUIDE.fr.md) for the matrix.

## Reference pages kept in English

Generated data and provenance records keep their original bytes: [hardware test matrix](HARDWARE_TEST_MATRIX.md) with its [French reading guide](HARDWARE_TEST_MATRIX_GUIDE.fr.md), [evidence ledger](evidence/EVIDENCE_LEDGER.md), [OpenAPI](api/openapi.json), [archives](archive/) and [audits](audits/). The [French index](README.fr.md) gives their role in French and links them without translating their contents.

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
