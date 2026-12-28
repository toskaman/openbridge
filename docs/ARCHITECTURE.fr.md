> **Français** · [English](ARCHITECTURE.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Architecture d’OpenBridge

OpenBridge s’exécute sur un PC local avec Python 3.12+ et la bibliothèque standard. Il découvre les appareils, propose des actions ou des contrôles personnalisés, vérifie la politique et le consentement du propriétaire, confirme les résultats par relecture de l’état de l’appareil (read-back) et enregistre les changements réversibles pour pouvoir les annuler. Voir [UNIVERSAL_DEVICE_ARCHITECTURE.md](UNIVERSAL_DEVICE_ARCHITECTURE.fr.md) pour le modèle de tissu d’appareils en cinq couches.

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

## Ce qui s’exécute et où

- `src/` : runtime du PC, serveur HTTP limité à la boucle locale, CLI, adaptateurs d’appareils, tissu d’appareils, routage IA local et runtime des capacités.
- `companion/` : application Companion pour Android, Android TV et Wear OS (`companion/android/`), avec les écrans de contrôle personnalisés, le relais Bluetooth LE, les notifications et le relais pour lunettes.
- `site/` : pages statiques du site (`index.html`, `try.html`, `compatibility.html`, `benchmarks.html`, `integrate.html`, `brief.html`).
- `dev/` : diagnostics développeur, scripts d’appairage, benchmarks, exécuteurs de banc matériel et contrôles CI (`dev/check_whats_new.py`, `dev/device_registry.py`).
- `scripts/` : scripts de compilation, d’installation, de vérification (`scripts/verify/bench.py`), de packaging des versions et de génération des ressources du README.
- `tests/` : tests automatisés unitaires, runtime, fabric, forge, contrat, e2e, substrate, voix, intégration et partenaires.

## Les principales parties de `src/`

- `src/adapters/` : adaptateurs de protocoles et émulateurs propres à chaque appareil (ActiveLook/ENGO, Android ADB, Freebox, Home Assistant, MQTT, Tuya local, UPnP-IGD, pont Windows et appareils partenaires).
- `src/ai/` : runtime consultatif limité aux modèles Meta épinglés, modèle de commandes propre à OpenBridge, analyseur déterministe d’intentions vocales FR/EN, reconnaissance vocale locale et Oracle VoiceAI.
- `src/core/` : agent d’appareil vérifiable, portail d’action déterministe, inspection de politique en lecture seule et transactions de réglages réversibles avec annulation exacte.
- `src/fabric/` : découverte bornée (mDNS, SSDP, BLE, relais), registre d’appareils conservateur, sécurité des relais CPace/AEAD et intelligence adaptative des routes.
- `src/forge/` : compilation déterministe des capacités par Capability Forge, validation de plans JSON non fiables et transplantation de capacités entre appareils.
- `src/glasses/` : hub des lunettes connectées ENGO et ActiveLook, panneau de dessin, menus, moteurs de sport et de navigation, et flux HUD industriels.
- `src/mcp/` : serveur Model Context Protocol (MCP) en lecture seule sur stdio pour le tissu d’appareils OpenBridge (`src/mcp/server.py`).
- `src/runtime/` : surface locale `/api/v2`, exécution des commandes, compétences typées, registre de primitives sûres, profils d’interface personnalisés, workflows et magasin d’état.
- `src/substrate/` : noyau de confiance V4 qui compile les manifestes rédigés par un modèle, lie les approbations du propriétaire et exécute des primitives typées préconstruites.
- `src/ui/` : ressources et traductions de l’interface web locale (par exemple `src/ui/i18n/fr.json` ; les docstrings des modules ne figurent pas dans la carte du dépôt).
- `src/cli.py` : CLI OpenBridge exposant au terminal les mêmes fonctionnalités de base que l’interface graphique.
- `src/server.py` : serveur HTTP limité à la boucle locale (`127.0.0.1:18765` par défaut), avec des frontières explicites pour l’hôte, l’origine et la protection CSRF.

## Comment circule une requête

1. **Phrase ou bouton :** une requête arrive depuis l’interface web, la CLI, le Companion Android/TV/montre ou les lunettes ENGO.
2. **Compréhension :** OpenBridge résout la requête d’abord avec son propre modèle de commandes (`src/ai/own_model.py`), puis avec des modèles Meta locaux comme Llama 3.2 3B épinglé (`src/ai/local_meta.py`), ou avec l’analyseur déterministe d’intentions FR/EN (`src/ai/voice_intent.py`).
3. **Compétence et capacité :** l’intention est associée à une compétence enregistrée (`src/runtime/skills.py`) et à une capacité typée (`src/runtime/capabilities.py`, `src/runtime/primitives.py`).
4. **Politique, portail et consentement :** des règles de politique fixes (`src/core/policy.py`) et le portail déterministe (`src/core/gate.py`) vérifient que l’action est autorisée et attendent l’approbation du propriétaire (`src/core/agent.py`, `src/runtime/command.py`).
5. **Adaptateur et appareil :** une fois l’action approuvée, le runtime appelle le transport typé de l’adaptateur (`src/adapters/`, `src/fabric/relay.py`) pour n’envoyer à l’appareil que des commandes ou des réglages figurant sur la liste autorisée.
6. **Read-back et annulation :** OpenBridge relit l’état de l’appareil pour vérifier le changement et enregistre le réglage précédent dans `src/core/transactions.py` pour une annulation exacte.

## Où vivent les données

- **Configuration du dépôt :** les fichiers suivis dans le dépôt comprennent `config/runtime_models.json`, `config/voice_profiles`, `docs/partners/partners.json` et `docs/DEVICE_EVIDENCE.json`.
- **Fichiers d’exécution propres à l’utilisateur :** l’état local du runtime (`src/runtime/state_store.py`), les appairages de relais durables (`src/fabric/relay_store.py`), les fichiers d’interface personnalisés et les secrets protégés par le système d’exploitation (DPAPI Windows via `src/fabric/credential_vault.py`) vivent en dehors de l’arborescence de travail du dépôt ; les journaux temporaires vivent en dehors de l’état de travail ([QUICKSTART.md](QUICKSTART.fr.md)), et les journaux du banc nocturne sont écrits dans `artifacts/bench/`. Les chemins exacts du répertoire de données utilisateur ne sont pas documentés dans les fichiers joints (voir [WORKSPACE.md](WORKSPACE.fr.md)).

## Tests et CI

- **Tests unitaires et smoke :** exécutez `python -m unittest discover -s tests -v` pour lancer la suite de tests (bibliothèque standard uniquement ; les tests des scripts Google Home demandent `pytest` et `PyYAML>=6`, ainsi que `tzdata` sous Windows, comme dans `.github/workflows/verify.yml`. À l’exécution les deux sont facultatifs : extras `[yaml]` et `[tz]` de `pyproject.toml`). Les contrôles de pull request exécutent aussi `python -m unittest tests.unit.test_whats_new tests.unit.test_partner_commitments` et `python -m dev.device_registry --check`.
- **Workflows CI** (`.github/workflows/`) : `verify.yml` s’exécute à chaque push et pull request sur Windows, Ubuntu et macOS
  avec Python 3.14.4 (tests unitaires, contrôle What’s new, micro-benchmarks, émulateur ENGO, contrôles navigateur) ; `install.yml`
  installe l’édition démo sur des runners Windows, Ubuntu et macOS neufs ainsi que dans Docker ; `cleanroom.yml` est le laboratoire
  d’installation manuel plus lourd ; `release-windows.yml` et `docker.yml` construisent le téléchargement Windows et l’image de conteneur pour
  chaque version ; `android.yml` et `companion-release.yml` construisent le Companion ; `codeql.yml`, `scorecard.yml`,
  `forge.yml` et `pages.yml` couvrent l’analyse de code, les contrôles de chaîne d’approvisionnement, la suite Forge et le site web.

## Éditions

`src/runtime/edition.py` résout le palier actif par ordre de priorité : licence hors ligne signée valide (`OB1.*`) → `OB_EDITION` → fichier marqueur `EDITION` → `'full'`.

| Palier | Parcours | Modèles et droits |
|---|---|---|
| `demo` | Téléchargements publics open source (zip Windows, Docker, installeurs en une commande) | Modèles publics uniquement (Llama 3.2 3B épinglé via Ollama ou analyseur déterministe) ; le modèle entraîné d’OpenBridge est désactivé |
| `full` / `community` | Exécution open source depuis les sources (`git clone`) | Toutes les capacités locales sans bridage ; le modèle de commandes OpenBridge (`own_model`) est autorisé s’il est installé |
| `pro` | Commercial (licence hors ligne signée `OB1.*`) | `own_model`, `fleet_ota`, `cloud_relay` |
| `enterprise` | Commercial (licence hors ligne signée `OB1.*`) | `own_model`, `fleet_ota`, `cloud_relay`, `rbac`, `siem_audit` |
| `oem` | Commercial (licence hors ligne signée `OB1.*`) | `own_model`, `fleet_ota`, `cloud_relay`, `rbac`, `siem_audit`, `oem_sdk` |

`demo` et `full` / `community` sont les parcours open source publics ; `pro`, `enterprise` et `oem` sont les paliers commerciaux adossés à une licence (voir les [offres commerciales](partners/PLANS.fr.md)).

## Lacunes connues

- Le paquet Python s’appelle encore `src` (`python -m src.server`, `python -m src.cli`) parce qu’« OpenBridge » est un nom de travail provisoire et que le paquet sera renommé avec le projet.
- Voir [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.fr.md) pour les limites fonctionnelles et matérielles actuelles.
