> **Français** · [English](README.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Documentation

> 🧭 **Vous découvrez OpenBridge ?** [Commencez ici](START_HERE.fr.md) : un parcours court pour les décideurs, les ingénieurs et l’assurance qualité.
>
> 🏠 [Passerelle Home Assistant](HOME_ASSISTANT.fr.md) · 🧰 [Intégrer votre appareil](INTEGRATE_YOUR_DEVICE.fr.md) · 🛠️ [Contribuer](../.github/CONTRIBUTING.fr.md)

Commencez par la [présentation et l’installation](../README.fr.md). Le premier tableau ci-dessous est la documentation actuelle ; le second est l’historique, conservé pour la traçabilité.

## Langues

**L’anglais est la langue par défaut et la version canonique de la documentation.** Les pages françaises sont des traductions de travail : elles expliquent le même comportement et renvoient toujours vers la page anglaise. En cas de divergence, la page anglaise fait foi.

La matrice matérielle générée, les archives, les audits, les preuves, les contrats lisibles par machine et les dossiers techniques profonds des partenaires restent en anglais pour préserver leurs octets et leurs références. Chaque entrée reste accessible et décrite en français dans cet index ; la [matrice](HARDWARE_TEST_MATRIX.md) a en plus un [guide de lecture en français](HARDWARE_TEST_MATRIX_GUIDE.fr.md). La règle complète est dans [LANGUAGE.fr.md](LANGUAGE.fr.md).

## Documentation actuelle

| Besoin | À lire |
|---|---|
| Installer et démarrer | [Installation en une commande](../README.fr.md#essayer-en-2-minutes-sans-matériel), [démarrage rapide](QUICKSTART.fr.md), [démo hors ligne](OFFLINE_DEMO.fr.md), [tutoriels (une tâche par guide)](tutorials/README.fr.md), [plateformes](PLATFORMS.fr.md), [serveur sans interface](HEADLESS_DEPLOYMENT.fr.md) |
| Comprendre la construction | [Architecture (une page)](ARCHITECTURE.fr.md), [architecture universelle des appareils](UNIVERSAL_DEVICE_ARCHITECTURE.fr.md), [contribuer](../.github/CONTRIBUTING.fr.md), [code de conduite](../.github/CODE_OF_CONDUCT.fr.md) |
| Interface et langue | L’interface PC est disponible en anglais et en français : bouton **FR / EN** en haut (traductions : `src/ui/i18n/fr.json`). |
| Modèles d’IA | [Connecter votre propre IA / API](AI_PROVIDERS.fr.md), [modèle de commandes et entraînement](AI_TRAINING.fr.md), [usage et évaluation des modèles](MODEL_USAGE_AND_EVALUATION.fr.md). Les téléchargements publics exécutent l’édition démo (modèles publics uniquement, voir [architecture](ARCHITECTURE.fr.md#éditions)). |
| Vos propres boutons | [Contrôles personnalisés : boutons et profils par écran](CUSTOM_CONTROLS.fr.md), [profils d’appareils (ce que « Générer » propose)](DEVICE_PROFILES.fr.md), [skills](SKILLS.fr.md), [packs de skills](SKILL_PACKS.fr.md) |
| Vos propres noms | [Nommer vos appareils, puis le dire](DEVICE_NAMES.fr.md) (« démarre le PC1 », « allume le port USB lampe ») |
| Appareils | [Companion Android](ANDROID_COMPANION.fr.md), [qualité de l'air](AIR_QUALITY.fr.md), [lunettes connectées](GLASSES.fr.md), [HUD industriel](INDUSTRIAL_HUD.fr.md), [émulateur HUD Studio](HUD_STUDIO.fr.md), [MQTT](MQTT.fr.md), [Tuya local](TUYA_LOCAL.fr.md), [Home Assistant](HOME_ASSISTANT.fr.md), [routeurs](ROUTER_ADAPTERS.fr.md), [Freebox](FREEBOX_INTEGRATION.fr.md), [Bluetooth](BLUETOOTH_LOCAL_AND_REMOTE.fr.md), [découverte](DISCOVERY_PROTOCOLS.fr.md), [capacités](DEVICE_CAPABILITIES.fr.md) |
| Quelque chose ne va pas | [Dépannage](TROUBLESHOOTING.fr.md), notamment la signification de chaque message du Companion ; [politique de support](SUPPORT.fr.md) |
| Tester sur du vrai matériel | [Banc matériel pour le Companion](HARDWARE_BENCH.fr.md), [historique des tests matériels](HARDWARE_TEST_HISTORY.fr.md), [guide de lecture de la matrice](HARDWARE_TEST_MATRIX_GUIDE.fr.md), [matrice générée](HARDWARE_TEST_MATRIX.md) (anglais), [registre de preuves](evidence/EVIDENCE_LEDGER.md) (anglais) |
| Sécurité et confidentialité | [Politique de sécurité](../.github/SECURITY.fr.md), [modèle de menaces](THREAT_MODEL.fr.md), [permissions et approbations](PERMISSIONS.fr.md), [sécurité du relais](RELAY_SECURITY.fr.md), [limites](safety/BOUNDARIES.fr.md), [confidentialité](PRIVACY.fr.md), [RGPD](GDPR.fr.md), [transactions et annulation](TRANSACTION_AND_UNDO.fr.md) |
| Périmètre et risques | [Limites connues](KNOWN_LIMITATIONS.fr.md), [périmètre des appareils](DEVICE_SCOPE.fr.md), [registre des risques](RISK_REGISTER.fr.md), [feuille de route](ROADMAP.fr.md) |
| Partenaires | [Programme partenaire](partners/README.fr.md), [partenaires matériel](partners/HARDWARE_PARTNERS.fr.md), [ENGO × OpenBridge](partners/ENGO.fr.md), [résumé du hub ENGO](partners/engo/README.fr.md), [hub technique ENGO](partners/engo/README.md) (anglais), [intégration ESPHome](partners/esphome_light/README.fr.md), [FRITZ!Box](partners/fritzbox_router/README.fr.md), [OpenWrt](partners/openwrt_router/README.fr.md) |
| API et contrats | [API HTTP](api/HTTP.fr.md), [contrat runtime](coordination/DEVICE_CAPABILITY_CONTRACT_V1.md) (anglais), [contrat de routage](contracts/B2_SKILL_ROUTING_CONTRACT.md) (anglais), [référence CLI](CLI_REFERENCE.fr.md) |
| Forge | [Guide](forge/README.fr.md), [contrat de publication](forge/VERIFIED_PUBLICATION.md) (anglais), [architecture Forge](forge/CAPABILITY_FORGE_ARCHITECTURE.md) (anglais) |
| Licences et attribution | [Licences](LICENSING.fr.md), [notices tierces](THIRD_PARTY.fr.md), [licence](../LICENSE) |
| Idées en développement (non intégrées) | [OpenBridge sans PC](concepts/PC_LESS_OPENBRIDGE.md) (anglais), [plan Matter natif](MATTER_PLAN.fr.md) |
| Maintenance du workspace | [Organisation et nettoyage sûr](WORKSPACE.fr.md) |

## Traductions françaises

Les pages suivantes ont une version française complète, accessible par le lien indiqué ci-dessus :

- parcours : [démarrage](START_HERE.fr.md), [démarrage rapide](QUICKSTART.fr.md), [dépannage](TROUBLESHOOTING.fr.md), [plateformes](PLATFORMS.fr.md) ;
- référence : [CLI](CLI_REFERENCE.fr.md), [architecture](ARCHITECTURE.fr.md), [intégration d’un appareil](INTEGRATE_YOUR_DEVICE.fr.md), [page d’installation](INSTALL_PAGE.fr.md) ;
- appareils : [Companion Android](ANDROID_COMPANION.fr.md), [lunettes](GLASSES.fr.md), [contrôles personnalisés](CUSTOM_CONTROLS.fr.md), [Home Assistant](HOME_ASSISTANT.fr.md), [MQTT](MQTT.fr.md), [routeurs](ROUTER_ADAPTERS.fr.md), [Freebox](FREEBOX_INTEGRATION.fr.md), [Bluetooth](BLUETOOTH_LOCAL_AND_REMOTE.fr.md), [découverte](DISCOVERY_PROTOCOLS.fr.md), [Tuya local](TUYA_LOCAL.fr.md), [profils](DEVICE_PROFILES.fr.md), [noms](DEVICE_NAMES.fr.md), [apprentissage](DEVICE_LEARNING.fr.md) ;
- IA : [fournisseurs](AI_PROVIDERS.fr.md), [entraînement](AI_TRAINING.fr.md), [évaluation](MODEL_USAGE_AND_EVALUATION.fr.md), [protocole edge](EDGE_VOICE_PLAN.fr.md), [voix partenaire](PARTNER_VOICE_MODEL.fr.md) ;
- sécurité et droits : [modèle de menaces](THREAT_MODEL.fr.md), [permissions](PERMISSIONS.fr.md), [confidentialité](PRIVACY.fr.md), [RGPD](GDPR.fr.md), [licences](LICENSING.fr.md), [CLA](CLA.fr.md) ;
- support et projet : [support](SUPPORT.fr.md), [risques](RISK_REGISTER.fr.md), [transactions](TRANSACTION_AND_UNDO.fr.md), [workspace](WORKSPACE.fr.md), [feuille de route](ROADMAP.fr.md), [contribuer](../.github/CONTRIBUTING.fr.md), [sécurité](../.github/SECURITY.fr.md), [code de conduite](../.github/CODE_OF_CONDUCT.fr.md), [notices tierces](THIRD_PARTY.fr.md), [instructions aux assistants](../AGENTS.fr.md), [résumé du journal](../CHANGELOG.fr.md) ;
- API et sécurité : [HTTP](api/HTTP.fr.md), [sources et modèles](api/SOURCES_AND_MODELS.fr.md), [limites de sécurité](safety/BOUNDARIES.fr.md), [persistance](runtime/PERSISTENCE.fr.md), [Forge](forge/README.fr.md) ;
- partenaires et tutoriels : [programme partenaire](partners/README.fr.md), [partenaires matériel](partners/HARDWARE_PARTNERS.fr.md), [ENGO](partners/ENGO.fr.md), [Elecrow](partners/ELECROW.fr.md), [AirGradient](partners/AIRGRADIENT.fr.md), [ChinaPC](partners/CHINAPC.fr.md), [SSK](partners/SSK.fr.md), [Sawatell](partners/SAWATELL.fr.md), [pré-validation simulée Sawatell](evidence/sawatell-simulated-suite-11dec.fr.md), [Kalea](partners/KALEA.fr.md), [RetroGear](partners/RETROGEAR.fr.md), [ThermoCeram](partners/THERMOCERAM.fr.md), [ELMICRO](partners/ELMICRO.fr.md), [Magedok](partners/MAGEDOK.fr.md), [Orange Pi](partners/ORANGEPI.fr.md), [offres](partners/PLANS.fr.md), [licence partenaire](partners/PARTNER_LICENSE.fr.md), [engagements](partners/COMMITMENTS.fr.md), [intégration ESPHome](partners/esphome_light/README.fr.md), [FRITZ!Box](partners/fritzbox_router/README.fr.md), [OpenWrt](partners/openwrt_router/README.fr.md), [historique des tests](HARDWARE_TEST_HISTORY.fr.md), [index des tutoriels](tutorials/README.fr.md).

## Pages de référence conservées en anglais

Ces pages sont soit générées, soit des archives ou des preuves de provenance. Elles restent en anglais pour que leurs références, leurs octets et leurs checksums restent stables ; cet index en donne le rôle en français.

| Sujet | Page |
|---|---|
| Matrice matérielle générée | [HARDWARE_TEST_MATRIX.md](HARDWARE_TEST_MATRIX.md) — générée par `python -m dev.device_registry --render` ; ne pas modifier à la main. |
| Dossiers techniques profonds | [hub ENGO](partners/engo/README.md), [dossier Elecrow](partners/elecrow/), [retours SSK](partners/ssk/), [rapports ChinaPC](partners/chinapc/), [retour technique Magedok](partners/magedok/TECHNICAL_FEEDBACK.md), [retour technique Kalea](partners/kalea/TECHNICAL_FEEDBACK.md) (anglais) |
| API et schémas | [OpenAPI](api/openapi.json), [contrats](contracts/) (anglais) |
| Forge et contrats | [publication vérifiée](forge/VERIFIED_PUBLICATION.md), [architecture Forge](forge/CAPABILITY_FORGE_ARCHITECTURE.md), [contrats](contracts/) (anglais) |
| Preuves et benchmarks | [registre de preuves](evidence/EVIDENCE_LEDGER.md), [preuve hub Kalea (12 déc.)](evidence/kalea-hub-12dec.md), [statut des benchmarks](benchmark/STATUS.md), [matrice générée](HARDWARE_TEST_MATRIX.md) |
| Archives et audits | [archives](archive/), [audits](audits/), [jury](jury/), [release](release/) |

## Historique (hackathon Meta AI, octobre–novembre 2026)

Conservé pour la traçabilité ; ces pages décrivent cette période et ne remplacent pas la documentation actuelle. Les mentions de licence qui y figurent précèdent le passage à GNU AGPL-3.0 (30 novembre 2026).

| Sujet | À lire |
|---|---|
| Jury et démonstration | [Parcours jury](jury/JURY_START_HERE.md), [page showcase](showcase/index.html), [storyboard final](jury/DEMO_STORYBOARD_FINAL.md), [runbook physique](jury/DEMO_PHYSICAL_RUNBOOK.md), [matrice revendication ↔ preuve](jury/CLAIM_EVIDENCE_MATRIX.md) |
| État et preuves de l’époque | [État de release](archive/RELEASE_STATUS.md), [index des preuves](archive/RELEASE_EVIDENCE.md), [points de contrôle](archive/RELEASE_CHECKPOINTS.md), [historique matériel](HARDWARE_TEST_HISTORY.fr.md) |
| Soumission | [Feuille de travail](release/SUBMISSION_EVIDENCE.md), [répétition jury](release/JURY_REHEARSAL.md), [brouillons](archive/submission/) |
| Résultats de l’époque | [Résultats de routage](evaluation/routing-v1/RESULTS.md), [résultats Forge v2](forge/evaluation-v2/RESULTS.md), [guide de gel](evaluation/routing-v1/explain/FREEZE_GUIDE.md) |
| Pages antérieures | [Historique du README](archive/README_HISTORY.md), [option de licence FSL (non retenue)](archive/LICENSING_FSL_OPTION.md), [proposition visuelle Meta](archive/visual-meta-proposal.md), [crédits gratuits (retirés)](safety/FREE_CREDITS.md), [persistance](runtime/PERSISTENCE.fr.md) |

Les inscriptions gelées, les libellés de référence, les prompts, les reçus et les checksums conservent leurs fichiers et octets d’origine.
