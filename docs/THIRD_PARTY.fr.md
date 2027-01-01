> **Français** · [English](THIRD_PARTY.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Matériels tiers

Inventaire revu le 27 octobre 2026. Aucun poids de modèle, police tierce, image téléchargée ni ressource applicative historique n’est redistribué dans ce dépôt. Les dépendances facultatives sont installées séparément. Cet inventaire n’est ni une validation juridique ni une garantie de conformité ; examinez les artefacts exacts et les conditions applicables avant de distribuer une version packagée.

## Licence du code propre à OpenBridge (applicable aux révisions nouvellement licenciées)

Le code source propre au dépôt OpenBridge est proposé sous [GNU Affero General Public License v3.0](../LICENSE) (`AGPL-3.0-only`) depuis le 30 novembre 2026, à l’exception du kit d’intégration (`src/partner_kit.py` et les fichiers qu’il génère, ainsi que `docs/INTEGRATE_YOUR_DEVICE.md`), qui est sous [Apache License 2.0](../LICENSES/Apache-2.0.txt). Une licence commerciale est disponible comme alternative à l’AGPL ([licences](LICENSING.fr.md)). Cela ne **remplace pas** les conditions distinctes ci-dessous pour les dépendances, les poids de modèles, les SDK, les services hébergés et les autres ressources tierces. Voir les [licences](LICENSING.fr.md).

## Runtime, outils et paquets facultatifs

| Matériel | Usage | Licence / référence amont principale |
|---|---|---|
| Bibliothèque standard Python 3.14.4 | Runtime de l’application | Licence PSF et notices des composants inclus : https://docs.python.org/3/license.html |
| API HTML/CSS/JavaScript du navigateur | Interface ; aucune bibliothèque JavaScript externe | Les conditions de mise en œuvre du navigateur s’appliquent aux navigateurs installés séparément. |
| Playwright 1.63.0 | Vérification navigateur facultative en développement | Apache-2.0 : https://github.com/microsoft/playwright-python/blob/main/LICENSE |
| pyee 16.1.2 | Dépendance de Playwright | MIT : https://github.com/jfhbrook/pyee/blob/main/LICENSE |
| greenlet 3.5.6 | Dépendance de Playwright | Licences et notices MIT / PSF-2.0 : https://github.com/python-greenlet/greenlet/blob/master/LICENSE |
| typing_extensions 4.16.0 | Dépendance de développement | PSF-2.0 : https://github.com/python/typing_extensions/blob/main/LICENSE |
| bleak 3.1.0 | Bluetooth PC facultatif | MIT : https://github.com/hbldh/bleak/blob/develop/LICENSE |
| tinytuya 1.20.0 | Protocole local Tuya facultatif, lié au propriétaire (`src/adapters/tuya_local.py` import paresseux, appairage `dev/tuya_link.py`) | MIT : https://github.com/jasonacox/tinytuya/blob/master/LICENSE |
| winrt-runtime et projections BLE Windows | Dépendances Bluetooth Windows facultatives ; résolvez les versions depuis l’environnement installé | MIT : https://github.com/pywinrt/pywinrt/blob/main/LICENSE ; relevez les versions exactes des wheels installés avant le packaging. |
| Ollama | Service d’inférence local installé séparément | Code MIT : https://github.com/ollama/ollama/blob/main/LICENSE. Les poids de modèles ont des licences distinctes ci-dessous. |
| Outils en ligne de commande du SDK Android, build-tools 34.0.0, android-34, ADB | Outillage facultatif de compilation et d’appareil pour le Companion | Contrat du SDK : https://developer.android.com/studio/terms ; la distribution Android platform-tools inclut ses propres notices. Le SDK et les outils ne sont pas redistribués. Le Companion utilise les API du framework Android sans bibliothèque tierce. |
| actions/checkout v4, actions/setup-python v5 | CI uniquement | MIT : https://github.com/actions/checkout/blob/v4/LICENSE et https://github.com/actions/setup-python/blob/v5/LICENSE |

Les versions de développement épinglées sont dans `pyproject.toml` (`[dependency-groups].dev`) ; les versions d’exécution facultatives (`bleak`, `tinytuya`, `pillow`) sont dans `pyproject.toml` (`[project.optional-dependencies]`). Ces déclarations de version n’épinglent pas tous les artefacts wheel transitifs ni les binaires de navigateur. S’ils sont intégrés plus tard, relevez leurs licences, notices et empreintes exactes depuis la distribution réelle au lieu de traiter cet inventaire source comme un manifeste binaire.

Réaudité le 1er novembre 2026 (Frontier 90) : `requirements*.txt` inchangés depuis la base F30, le runtime applicatif toujours limité à la bibliothèque standard, et tous les ajouts F90 (`src/ai/voice_normalize.py`, `src/fabric/diagnostics.py`, `src/fabric/route_intel.py`, `src/forge/meta_result.py`, `src/forge/transplant.py`, `src/runtime/composer.py`, `src/runtime/dashboard_port.py`, `src/runtime/migrate.py`, `src/runtime/nl_followup.py`) n’importent que la bibliothèque standard et des modules internes au dépôt. Cette réaudit a ajouté la ligne `tinytuya` qui manquait ci-dessus ; aucun autre écart n’a été trouvé.

## Poids de modèles facultatifs et services hébergés

### Meta Muse Glimmer 30B

Modèle amont : https://huggingface.co/meta-models/Muse-Glimmer-30B. Meta indique explicitement que les **poids** utilisent Apache License 2.0 : https://dev.meta.ai/docs/muse-glimmer. Cela est distinct de la licence MIT de l’implémentation Ollama. Licence principale : https://huggingface.co/meta-models/Muse-Glimmer-30B/blob/main/LICENSE. Politique d’usage principale : https://huggingface.co/meta-models/Muse-Glimmer-30B/blob/main/USAGE_POLICY.md. La page de modèle de Meta présente également cette politique comme applicable à l’accès et à l’usage : https://dev.meta.ai/models/muse-glimmer.

OpenBridge utilise le modèle `muse-glimmer:30b-q4_K_M` téléchargé séparément depuis https://registry.ollama.com/library/muse-glimmer/tags pour des explications consultatives locales et des propositions soumises à validation. Le **manifeste de registre épinglé SHA-256**, et non l’empreinte d’un fichier de poids individuel, est `de878ce33ad81d060001db1469a02eebe4d86f0ad58cfe52dc062fdcbe4464c1`. Source de l’épinglage : `src/ai/glimmer.py`, `config/runtime_models.json` ; preuve d’inférence réelle : `docs/evidence/receipts/glimmer-smoke-receipt.json` et `docs/forge/tv-glimmer-live-receipt.json`. Aucune nouvelle inférence n’a été effectuée pour cet inventaire.

Revue des notices : la liste racine amont examinée le 27 octobre 2026 expose LICENSE et USAGE_POLICY.md ; aucune NOTICE racine distincte n’était visible. Une requête GET de métadonnées sur le service isolé existant, port 11439, a ensuite confirmé le digest du catalogue installé. Le manifeste installé enveloppe un blob de manifeste de registre original de 783 octets dont le SHA-256 correspond au digest épinglé ; ce manifeste original ne liste que les couches projector, model et params, sans couche de licence ni de NOTICE. Aucun poids n’a été lu et aucune inférence n’a été demandée. Cela réduit l’incertitude de packaging mais ne prouve pas que le binaire du modèle ne contient pas de notices intégrées ; voir `docs/release/GLIMMER_METADATA_AUDIT.md`. Avant de redistribuer un artefact de modèle, examinez le manifeste et les couches exactes et conservez les mentions de copyright, de licence et de NOTICE applicables, y compris les exigences de la section 4 d’Apache. OpenBridge ne redistribue actuellement aucun poids. N’appliquez pas la licence de Llama ni sa phrase d’attribution à Glimmer comme s’il s’agissait de la même licence.

### Meta Llama 3.2 3B Instruct

Modèle `llama3.2:3b-instruct-q4_K_M` ; amont https://huggingface.co/meta-llama/Llama-3.2-3B-Instruct et https://www.llama.com/llama3_2/license/. La Llama 3.2 Community License et l’Acceptable Use Policy s’appliquent, séparément du code du runtime. Copyright © Meta Platforms, Inc. All Rights Reserved. **Built with Llama.** L’utilisateur télécharge les poids séparément ; aucun n’est redistribué ici. Manifeste de registre épinglé SHA-256 : `a80c4f17acd55265feec403c7aef86be0c25983ab279d83f3bcd3abbcb5b8b72` (`src/ai/local_meta.py`, `config/runtime_models.json`). Reçu : `docs/evidence/receipts/local-meta-smoke-receipt.json`.

### openbridge-intent (modèle de commandes propre à OpenBridge)

`openbridge-intent:v6` (et v4, `openbridge-intent:latest`) est Llama 3.2 3B Instruct plus un adaptateur LoRA entraîné pour OpenBridge (`dev/ai_training`, `docs/AI_TRAINING.md`), construit et servi localement par l’Ollama du propriétaire. En tant que dérivé de Llama 3.2, la Llama 3.2 Community License et l’Acceptable Use Policy s’y appliquent ; **Built with Llama.** Ni l’adaptateur ni les poids fusionnés ne sont redistribués dans ce dépôt ou dans le téléchargement Windows. Digest épinglé : `c845cc3b7d7b6009c68f8d1bf04a41b38eaca35e1acfbced2f5897f6ee0d2ac0` (v6), `6e20da0a7dbd2ddc0bded47c9a2a6b3cdf2cbc3719d5eccca8ad50d2a433bf60` (v4) (`src/ai/own_model.py`, `config/runtime_models.json`). Une distribution ultérieure du modèle exige d’examiner d’abord les conditions d’attribution et de nommage de la licence.

### Meta hébergé et contributions de développement

Muse Spark 1.3 est un service hébergé séparément, pas des poids livrés ; son appel d’exécution synthétique enregistré est `docs/runtime-meta-receipt.json`. La direction visuelle Muse Spark et la génération de thèmes Muse Wonder 1.0 sont des contributions de développement documentées dans `docs/evidence/receipts/meta-design-receipt.json` et `docs/forge/meta-web-design-receipt.json`. Ces services ne doivent pas être étiquetés Apache-2.0 simplement parce que les poids de Glimmer le sont. Les conditions du compte et du service, ainsi que les droits sur les sorties, doivent être examinés par les participants au regard des conditions acceptées pour le compte réel. L’URL des conditions de service n’a pas été vérifiée pendant cet audit ; obtenez les conditions applicables depuis le compte développeur authentifié. Aucune nouvelle requête hébergée n’est autorisée par cet inventaire ; une nouvelle confirmation des crédits promotionnels est nécessaire au préalable.
