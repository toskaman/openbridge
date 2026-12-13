<p align="center">
  <img src="docs/assets/brand/mark.svg" width="72" height="72" alt="Logo OpenBridge">
</p>

<h1 align="center">OpenBridge</h1>

<p align="center"><b>N'importe quel appareil pilote n'importe quel autre — à la volée.</b></p>

<p align="center"><sub>Une phrase suffit. OpenBridge crée les écrans et les commandes qu'un appareil n'a jamais eus, et relie chaque appareil aux autres.</sub></p>

<p align="center"><sub>Open source (AGPL-3.0) · tourne chez vous · pas de compte cloud · Android, TV, montre, lunettes connectées, PC, Home Assistant</sub></p>

<p align="center">
  <a href="https://toskaman.github.io/openbridge/try.html"><img src="https://img.shields.io/badge/Essayer-dans_le_navigateur-7c3aed?style=for-the-badge" alt="Essayer dans le navigateur"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/Licence-AGPL--3.0-1f6feb?style=for-the-badge" alt="Licence : AGPL-3.0"></a>
</p>

<p align="center"><sub><a href="README.md">Read in English</a> · <a href="https://toskaman.github.io/openbridge/">Site web</a> · <a href="#démarrage-rapide">Démarrage rapide</a> · <a href="docs/README.fr.md">Toute la documentation</a></sub></p>

<p align="center"><sub><b>Projet en cours.</b> Un seul développeur, pas d'entreprise, pas de financement. Tout ce qui est décrit ici marche déjà sur mes propres appareils ; le reste se construit.</sub></p>

---

## Le problème

Chaque marque enferme ses appareils dans sa propre application. Donc ce que vous avez déjà ne peut pas fonctionner ensemble, et les commandes que vous voulez n'existent pas.

OpenBridge est la couche qui manque entre eux :

- **Il trouve vos appareils** sur le réseau et en Bluetooth, et retient ce que chacun accepte vraiment.
- **Il crée les commandes qui manquent** à partir d'une phrase, sur l'écran que vous choisissez : TV, montre, téléphone ou lunettes.
- **Il vérifie son propre travail.** Après chaque action, il relit l'appareil, et il annule exactement les changements de réglage.
- **Il reste chez vous.** Un petit modèle d'IA tourne sur votre PC. Pas de compte cloud, pas de tableau de bord à construire.
- **Il prête ce qui manque.** Un PC sans Bluetooth utilise le Bluetooth d'un téléphone ou d'une TV ; un appareil sans Wi-Fi utilise le Wi-Fi d'un autre. La fonction vient de l'appareil qui l'a.
- **Il a des limites dures.** Des règles fixes dans le code refusent serrures et alarmes, quoi que dise l'IA.

## Une demande, de bout en bout

> **Vous, à la TV :** « Mets les boutons de l'aspirateur sur la TV. »

| Étape | Ce qui se passe |
|---|---|
| 1 | OpenBridge trouve l'aspirateur robot et la TV, et lit ce que chacun accepte. |
| 2 | Il propose deux nouveaux boutons pour la TV : **Démarrer** et **Retour à la base**. Rien n'est encore envoyé. |
| 3 | Il attend votre accord. |
| 4 | Il envoie la demande, puis relit l'aspirateur : *en marche, confirmé* — ou un honnête *non vérifié*. |

**Résultat :** deux boutons sur une TV qui n'en avait jamais eu. Aucun matériel à ajouter, aucune application à installer sur la TV, aucun tableau de bord à construire.

Une commande ponctuelle (lancer l'aspirateur, une commande sur le PC) ne s'annule pas. Un changement de réglage (une lampe, une entité Home Assistant, un réglage Android) est annulé exactement.

<p align="center">
  <a href="https://youtu.be/EU9ymzJjFwE" title="Voir le film OpenBridge sur YouTube"><img src="docs/assets/readme/film-poster.jpg" width="100%" alt="Voir le film OpenBridge (3 min) sur YouTube"></a>
  <br><sub><b><a href="https://youtu.be/EU9ymzJjFwE">Voir le film</a></b> (3 min, YouTube, en anglais)</sub>
</p>

## Nouveautés

<!-- whatsnew:start (newest first, "YYYY-MM-DD HH:MM" Paris time; update on EVERY change, see AGENTS.md) -->

- `2026-12-13 18:40` **Le guide de contribution français énonce la même règle « What’s new » que l’anglais :** il dit maintenant que le bloc tient 3 éléments datés sans ligne non datée, que le test et la porte échouent au-delà de trois, et que `python -m dev.check_whats_new --fix` ramène les deux README. [Guide](.github/CONTRIBUTING.fr.md)
- `2026-12-13 18:30` **Le journal nomme le commit sur lequel le travail repose vraiment :** l’entrée de `18:10` citait `8452df907`, d’avant le second rebase ; elle cite maintenant `ff40b93a4` et 65 commits, et chaque autre empreinte des deux journaux a été vérifiée comme un commit de `main`. [CHANGELOG](CHANGELOG.md)
- `2026-12-13 18:30` **Les scripts d’entraînement v5 ont eu une passe de simplification :** `train_lora.py` refuse maintenant un corpus et un `--resume` invalides avant d’importer torch, garde l’ancien point de reprise quand une sauvegarde est coupée, et charge un adaptateur existant par un seul chemin de code ; `wait_for_run.py` a perdu deux options inutiles et son compteur de tours ; les tests ont perdu les cas redondants et gagné les deux refus au démarrage. [Entraînement](dev/ai_training/train_lora.py) · [Attente](dev/ai_training/wait_for_run.py) · [Tests](tests/unit/test_train_lora_encoding.py)
- `2026-12-13 17:52` **Taille des Nouveautés réparée :** le bloc retombe à exactement trois entrées datées via l’outil de taille prévu. [Porte](dev/check_whats_new.py)
- `2026-12-13 17:25` **Les bumps pip Dependabot appliqués ensemble :** tinytuya 1.21.2, pillow 13.0.0 et piper-tts 1.9.0 arrivent en un seul changement combiné, épingle du préflight et documentation courante alignées. [Métadonnées du projet](pyproject.toml) · [Préflight](src/runtime/preflight.py)
- `2026-12-13 17:20` **Forge installe la dépendance crypto Meshtastic comme Verify :** son échec isolé du matin venait du paquet `cryptography` manquant, maintenant installé par la tâche. [Workflow Forge](.github/workflows/forge.yml)
- **L’image de démo se reconstruit et Verify met moins en file :** le commentaire final qui cassait le parse du Dockerfile est passé au-dessus du `FROM` ; les runs Verify sur push couvrent seulement `main`, les runs de PR remplacés s’annulent, et chaque tâche est bornée en durée. [Dockerfile](Dockerfile) · [Workflow Verify](.github/workflows/verify.yml)
- **Les PR Dependabot n’échouent plus à la porte « Nouveautés » :** la tâche CI saute les bumps de manifestes `dependabot[bot]` (les tests complets tournent toujours), comme l’exemption CLA ; la règle reste inchangée pour les changements humains. [Workflow](.github/workflows/verify.yml)
- **La file en attente, le snapshot et le cycle de vie des capacités écrivent de façon atomique :** les derniers stores CLI rejoignent tmp+replace ; les écritures directes restantes sont des sorties délibérées ou un cache tolérant. [CLI](src/cli.py)
- **Le store de capacités de la CLI écrit de façon atomique :** les candidats préparés rejoignent tmp+replace comme tous les autres stores. [CLI](src/cli.py)
- **Les sessions sport tirées du téléphone écrivent de façon atomique :** la dernière écriture directe du flux téléphone des lunettes rejoint tmp+replace ; les écritures directes restantes sont des sorties ponctuelles délibérées. [Flux téléphone des lunettes](src/glasses/phone_feed.py)
- **La config Home Assistant et le heartbeat des lunettes écrivent maintenant de façon atomique :** les deux dernières écritures directes rejoignent le protocole tmp+replace ; un audit affiné confirme aussi que chaque ouverture réseau porte un timeout explicite. [Adaptateur Home Assistant](src/adapters/home_assistant.py) · [Transport des lunettes](src/glasses/transport.py)
- **Le test CLI conversationnel mocke au nom lié :** il stube maintenant `cli.build_opener`, la fabrique d’opener réellement appelée par le module. [Tests du contexte conversationnel](tests/runtime/test_conversation_context.py)
- **La preuve de clôture a attrapé un dernier site qui suivait les redirections :** un appel d’intention CLI avec import local de `urlopen` refuse maintenant aussi ; 28 sites vérifiés, le téléchargement TTS seule exception documentée. [CLI](src/cli.py)
- **Toutes les écritures atomiques de stores partagent le retry de contention Windows :** quinze sites frères rejoignent la sauvegarde voice sur un helper unique à réessais bornés ; le refus persistant se propage toujours. [Remplacement atomique partagé](src/fabric/atomic_write.py)
- **La sauvegarde des paramètres voix résiste à la contention d’écriture Windows :** le remplacement atomique réessaie brièvement au lieu de perdre l’écriture quand un autre processus tient le fichier. [Sauvegarde des paramètres voix](src/voice.py)
- **Les openers urllib de l’oracle partagent le contexte TLS :** les derniers sites HTTPS implicites alignés ; chaque opener dans `src/` refuse maintenant les redirections et partage le contexte vérifiant. [Oracle](src/ai/oracle.py)
- **Contrôle de fuite d’endurance corrigé sur le vrai invariant :** aucun thread supplémentaire survivant (<= 0), au lieu d’un zéro exact que des sorties de threads daemon sans rapport cassaient. [Test d’endurance](tests/fabric/test_endurance.py)
- **Deux mocks de la matrice IA réalignés :** ils stubent maintenant la fabrique d’opener réellement appelée par le code oracle, au lieu d’un `urlopen` contourné. [Tests de la matrice IA](tests/unit/test_ai_device_matrix.py)
- **Audit des redirections clos :** la sonde préflight et les adaptateurs partenaires générés refusent aussi ; seul le téléchargement de voix TTS sans identifiants suit encore, documenté dans le code. [Préflight](src/runtime/preflight.py) · [Kit partenaire](src/partner_kit.py)
- **L’oracle refuse les redirections sur ses deux transports HTTP :** les appels cloud porteurs de clés ne peuvent plus être emportés hors de leur point de terminaison par un 302. [Oracle](src/ai/oracle.py)
- **La CLI refuse aussi les redirections partout :** ses quatre sites HTTP alignés sur le patron des voisins, appels chat maintenant sur le contexte TLS partagé. [CLI](src/cli.py)
- **Les transports ESPHome et OpenWrt refusent les redirections :** un audit exhaustif des openers a trouvé les derniers sites en `urlopen` nu qui suivaient encore les 3xx ; les deux refusent maintenant comme tous les autres adaptateurs. [Transport ESPHome](src/adapters/esphome_light.py) · [Transport OpenWrt](src/adapters/openwrt_router.py)
- **Le TR-064 du FRITZ!Box refuse les redirections :** son opener Digest était le dernier qui les suivait encore ; les appels SOAP authentifiés ne peuvent plus être emportés hors du routeur. [Transport FRITZ!Box](src/adapters/fritzbox_router.py)
- **Le transport TR-064 réel du FRITZ!Box a maintenant un test d’interop en boucle locale :** SOAP Digest en HTTP, fautes de services optionnels et réponses fail-closed épinglées. [Tests d’interop FRITZ!Box](tests/unit/test_fritzbox_interop.py)
- **Le transport réel OpenWrt a maintenant un test d’interop en boucle locale :** JSON-RPC LuCI en HTTP, repli fichier de baux et réponses fail-closed épinglés. [Tests d’interop OpenWrt](tests/unit/test_openwrt_interop.py)
- **Le test de réessai guidé interroge son état :** plus de sleep fixe de 0,15 s avant d’affirmer RETRYING. [Tests de guidage](tests/fabric/test_guidance.py)
- **Deux tests se synchronisent sur l’état réel au lieu d’attentes fixes :** les tests hang/concurrence des primitives attendent des événements ; le test de feature téléphone du HUD interroge le statut avec échéance. [Tests des primitives](tests/runtime/test_primitives.py) · [Tests HUD studio](tests/unit/test_hud_studio.py)
- **La récupération de description SSDP refuse les redirections :** le dernier opener qui les suivait encore refuse maintenant comme tous les autres adaptateurs. [Fetch SSDP](src/fabric/ssdp.py)
- **Tests de serveur plein du garde HTTP dé-flakés :** ils se synchronisent maintenant sur l’état des handlers, pas seulement le sémaphore de connexions (échouaient seulement sous charge de suite complète). [Tests du garde HTTP](tests/unit/test_http_guard.py)
- **Le contexte TLS partagé utilise l’API SSL publique :** mêmes défauts de vérification, sans internes privés d’urllib. [Contexte TLS partagé](src/fabric/netguard.py)
- **Les imports Piper suivent le renommage de piper-tts :** `piper_tts` d’abord avec repli `piper` ; suite vocale vérifiée sur 1.8 et 1.9. [TTS](src/tts.py)
- **Le temps de stabilisation TV devient un seam ctx (`tv_settle_s`) :** le défaut production reste 2 s ; les tests avec faux appareil tournent en millisecondes. [Primitives](src/runtime/primitives.py)
- **Le test chaos de timeout n’attend plus son handler dormant :** faux serveur threadé, 5,00 s → 0,51 s. [Test réseau chaos](tests/fabric/test_chaos_network.py)
- **Les tests de sonde CLI sont hermétiques :** les tests models/doctor stubent la sonde de modèle local au lieu de joindre un vrai point de terminaison (fichier maintenant 0,53 s). [Tests CLI](tests/unit/test_cli.py)
- **Le subscribe MQTT attend son SUBACK :** plus de drain fixe de 0,3 s par filtre (phase subscribe de la découverte 2,1 s → ~0,4 s ici). [Client MQTT](src/adapters/mqtt.py)
- **L’arbre de parseurs de la CLI est construit une fois par processus :** les invocations en processus ne reconstruisent plus ~150 feuilles à chaque fois (tests de surface 11 s → 0,45 s). [Point d’entrée CLI](src/cli.py)
- **Les appels du modèle local, des fournisseurs personnalisés et du MCP partagent aussi le contexte TLS :** les derniers openers par appel ne reconstruisent plus le magasin OS. [Client de modèle local](src/ai/local_meta.py)
- **Un seul contexte TLS partagé pour tous les openers d’adaptateurs :** centralisé dans netguard, couvrant maintenant aussi Freebox, l’IGD UPnP, SSDP et le relay. [Contexte TLS partagé](src/fabric/netguard.py)
- **DLNA et Home Assistant partagent un seul contexte TLS :** plus de rechargement du magasin de certificats OS à chaque appel (tests wire 5,4 s → moins de 0,6 s ici). [Adaptateur DLNA](src/adapters/dlna.py)
- **Les workers STT en timeout sont abandonnés sans délai :** terminaison d’abord au lieu d’un délai de grâce de 5 s (test de timeout 12,2 s → 2,4 s ici). [Worker STT](src/ai/stt_local.py)
- **L’arrêt vocal interrompt vraiment la lecture sous Windows :** lecture winsound asynchrone depuis un fichier temporaire, donc l’arrêt et la fermeture n’attendent plus la fin de la phrase. [Lecteur vocal](src/voice.py)
- **La génération du corpus d’entraînement est ~3× plus rapide, sortie identique au bit près :** tokenisation regex et mémoïsation dans le générateur (15,5 s → 5,4 s ici). [Générateur de corpus](dev/ai_training/make_dataset.py)
- **Le test de parité CLI `ask` est hermétique :** il ne sonde plus un vrai Ollama local (51,7 s → 5,1 s ici, sans risque de chat de 120 s si un modèle épinglé répond). [Test de parité](tests/unit/test_cli_parity.py)
- **L’IGD UPnP testée en HTTP réel sur boucle locale :** fausse passerelle, description et SOAP, IP externe masquée, redirection et non-XML refusés. [Test d’interopérabilité UPnP IGD](tests/unit/test_upnp_igd_interop.py)
- **Le transport ESPHome Light testé en HTTP réel :** faux web_server en boucle locale, réglages typés avec Undo exact, numéro de série brut hors du snapshot. [Test d’interopérabilité ESPHome](tests/unit/test_esphome_light_interop.py)
- **L’ingest Freebox testé de bout en bout en HTTP réel :** fausse API Freebox OS en boucle locale, autorisation d’application officielle, liens registre observe-only, capacités d’écriture BLOCKED. [Test d’interopérabilité Freebox](tests/unit/test_freebox_interop.py)
- **Le test SBOM suit dynamiquement les épingles de pyproject :** les versions de bleak, pillow et playwright sont lues depuis `pyproject.toml`, donc les bumps Dependabot ne cassent plus le test sur des littéraux périmés. [Test SBOM](tests/unit/test_sbom.py)
- **Les bords de découverte épinglés par des tests :** déduplication USN SSDP et filtrage de portée via la vraie boucle discover, mDNS sans enregistrement A sans point de terminaison, et refus d’hôte vide côté Cast. [Tests](tests/unit/test_parser_robustness.py)
- **L’ingest Home Assistant jusqu’au contrôle testé en HTTP réel :** API HA en local vers le registre (snapshot vérifié sans identifiants d’entités ni URL), puis actions Executor vérifiées et annulation exacte via le vrai adaptateur. [Tests](tests/unit/test_ha_ingest_interop.py)
- **Chaque action CI et l’image Docker de base épinglées par SHA/digest :** 83 lignes `uses:` des workflows et l’image Python de base résolvent maintenant vers des commits immuables, ce qui ferme les 93 alertes d’épingles ; Dependabot garde les épingles à jour. [Workflows](.github/workflows/verify.yml) · [Dockerfile](Dockerfile)
- **Alertes CodeQL simples restantes corrigées ou supprimées avec motif :** un bug latent d’échappement identité dans le script de contraste partenaire, une normalisation d’apostrophes sans effet dans son audit i18n, un mode de stub plus strict, une garde de longueur dans le parseur de suivi, et sept suppressions `codeql[...]` justifiées. [Script de contraste](docs/partners/airgradient_one/tests/frontend/scripts/contrast.mjs)
- **La porte « Nouveautés » sait se tailler elle-même, Dependabot déclaré :** `dev.check_whats_new --fix` garde les trois entrées datées les plus récentes dans les deux README ; les mises à jour hebdomadaires github-actions et pip sont maintenant configurées. [Porte](dev/check_whats_new.py) · [Dependabot](.github/dependabot.yml)
- **Les parseurs de découverte échouent fermés, surfaces des émulateurs sous contrat :** `ssdp.parse_description` retourne `None` sur XML malformé comme documenté ; des tests de robustesse, de contrat et de cas limites wire épinglent les parseurs et les huit paires adaptateur/émulateur. [Parseur](src/fabric/ssdp.py) · [Tests](tests/unit/test_parser_robustness.py)
- **Trois alertes de code CodeQL corrigées à la racine :** l’évaluateur mathématique de l’Oracle abandonne `eval` pour un parcours AST à liste blanche, le basculeur de modules du Companion utilise spread, et les appels LAN CrowPanel refusent les redirections via un opener partagé. [Oracle](src/ai/oracle.py) · [Pont CrowPanel](src/runtime/crowpanel_bridge.py)
- **Chaque Executor possède sa table de runners :** remplacer un runner sur une instance ne peut plus fuiter dans tous les autres Executors du processus. [Executor](src/runtime/primitives.py)
- **La découverte média testée depuis les octets du réseau :** des paquets mDNS et SSDP construits à la main traversent les vrais parseurs et ingests jusqu’à des opérations Executor vérifiées sur les émulateurs wire, plus des clients CASTV2 et SOAP bruts écrits dans le fichier de test. [Tests](tests/unit/test_media_discovery_interop.py)
- **Un test de routage ne fuit plus ses espions media :** il mutait le dict partagé `Executor.RUNNERS` sans le restaurer, empoisonnant les appels `media_set` suivants dans le même processus ; les espions vivent maintenant dans un dict d’instance. [Test](tests/runtime/test_media_routing_cast_dlna.py)
- **Le bump Pillow 13 accidentel est annulé :** un mauvais numéro de PR a mergé le bump Dependabot pillow 12.2.0 vers 13.0.0 pendant l’audit et cassait `test_sbom` ; l’épingle revient à 12.2.0 en attendant une revue délibérée. [Test SBOM](tests/unit/test_sbom.py)
- **Le bloc « Nouveautés » du README est ramené à trois entrées datées :** le bloc comptait huit entrées datées, désordonnées après un rebase en conflit, ce qui faisait échouer `test_whats_new` dans la suite complète ; les trois plus récentes gardent leur date et les anciennes continuent en historique non daté, le journal complet et daté restant dans [CHANGELOG](CHANGELOG.md). [Test](tests/unit/test_whats_new.py)
- **L’émulateur wire DLNA refuse le SOAP avec DOCTYPE :** un audit a trouvé l’alerte CodeQL `py/xml-bomb` sur son parse XML ; il met maintenant en défaut les corps `<!DOCTYPE`/`<!ENTITY` avant le parse, comme le vrai adaptateur, avec un test de régression. [Émulateur](src/adapters/dlna_wire_emulator.py)
- **Cast et DLNA prouvés sur le réseau, avec chargement d’URL :** des émulateurs wire TLS CASTV2 et HTTP SOAP en local pilotent les vrais adaptateurs de bout en bout — volume/mute vérifiés avec annulation exacte, commandes de transport, chargement d’une URL média sur chacun, la pile complète des primitives, et des entités `media_player` via Home Assistant ; `python -m dev.media_wire_demo` affiche l’exécution. Aucun appareil réel pour le moment. [Émulateur Cast](src/adapters/cast_wire_emulator.py) · [Émulateur DLNA](src/adapters/dlna_wire_emulator.py) · [Tests](tests/unit/test_media_wire_emulation.py)
- **Le contrôle du corpus fait maintenant partie du chemin documenté :** `docs/AI_TRAINING.md` et sa version française lancent `python dev/ai_training/make_dataset_v5.py --check --out <dossier>` avant l’évaluation de référence et le fine-tuning, donc un corpus périmé arrête le chemin avec `STALE` et le code 1 au lieu de rester une commande à retenir. [Guide](docs/AI_TRAINING.fr.md) · [Constructeur](dev/ai_training/make_dataset_v5.py)
- **Le tableau matériel du README est généré depuis `docs/DEVICE_ROWS.json` :** les 13 lignes du tableau matériel sont maintenant générées depuis `docs/DEVICE_ROWS.json`, dont les identifiants et les environnements sont vérifiés contre `docs/DEVICE_EVIDENCE.json`, `--check` gardant les deux README en phase ; le texte des lignes et le tableau ne changent pas. [Générateur](scripts/site/device_rows.py) · [Lignes](docs/DEVICE_ROWS.json)
- **Le corpus v5 porte une empreinte et la fenêtre de jetons LoRA est mesurée :** `make_dataset_v5.py` écrit maintenant `manifest.json` (SHA-256 et nombre de lignes par fichier, plus empreinte à fins de ligne normalisées) avec `--check` (affiche `STALE` et sort avec le code 1 en cas d’écart, ce qui repère un dossier comme le premier `data_v5` construit sans `help.tutorial`) et `--write-manifest`. `train_lora.py` dimensionne désormais la fenêtre depuis le corpus chargé arrondie à 64 (mesuré sur `data_v5b` avec `llama-3.2-3b-instruct` : 4 738 lignes, max 3 094, p99 3 081, 127 au-delà de 3 072, toutes au-delà de l’ancien défaut 2 560, fenêtre 3 136), en gardant `--max-len` et la garde `unsupervised` avant le premier pas. [Corpus](dev/ai_training/make_dataset_v5.py) · [Entraînement](dev/ai_training/train_lora.py)
- **Les chiffres du README suivent le registre des preuves :** le résumé du menu et le paragraphe disent maintenant 58 résultats vérifiés (48 sur du vrai matériel, 7 en machine virtuelle, 3 sur émulateur) au lieu de 56 et 46, et le journal ne lie plus le dossier local `readme-review/`, donc le contrôle de documentation passe sur un clone propre. [Registre](docs/DEVICE_EVIDENCE.json)
- **Les icônes du site peuvent être refaites, et une porte les contrôle :** `python -m dev.build_brand_icons` régénère `mark-180/192/512.png` depuis `mark.png` sur la couleur du site ; `--check`, désormais dans `dev.check_all`, vérifie que chaque fichier existe, qu’il est un PNG carré de la bonne taille et sans canal alpha, et affiche SKIP quand Pillow manque. [Script](dev/build_brand_icons.py)
- **La CI tourne maintenant là où adb existe vraiment :** un nouveau job `adb` installe les outils Android sur Ubuntu et lance `scripts/verify/adb_smoke.py`, qui vérifie que `adb version` répond, que la découverte attend un appareil au lieu d’échouer, que `adb devices -l` est lu et qu’une capture sur un numéro de série absent est refusée. Jusqu’ici, les tests unitaires ne tournaient que sans adb. [Job](.github/workflows/verify.yml) · [Contrôle](scripts/verify/adb_smoke.py)
 par une demande, du début à la fin :** la page ouvre sur une promesse simple et une ligne « en cours de construction », ajoute un exemple en quatre étapes avec ce qui s’annule et ce qui ne s’annule pas, dit qu’un appareil prête le Bluetooth ou le Wi-Fi qui manque à un autre, range les 9 logos partenaires en grille 3 × 3 et cache les commandes d’installation et le tableau des 13 appareils derrière trois menus déroulants ; `README.fr.md` suit le même ordre, et les blocs CI des faits d’installation, des partenaires et de « What’s new » sont inchangés. [README](README.md)
 en lecture seule liste la nouvelle primitive `ui_generate` :** le changement du corpus v5 a ajouté `ui.generate` à `capabilities list` sans régénérer `tests/cli/snapshots.json`, donc le test de matrice échouait sous Windows, Linux et macOS ; l’instantané est régénéré et la seule ligne modifiée est cette primitive. [Instantané](tests/cli/snapshots.json)
 une icône d’écran d’accueil et un manifeste web :** `site/manifest.webmanifest` liste `mark-192.png` et `mark-512.png`, générés depuis `docs/assets/brand/mark.png` sur la couleur du site, et les six pages lient `mark-180.png` comme icône iOS ainsi que le manifeste ; un test du site vérifie que les trois fichiers existent. [Manifeste](site/manifest.webmanifest)
 toutes les vérifications locales :** `python -m dev.check_all` lance en processus séparés les contrôles de documentation, « What’s new », des faits d’installation, du thème web, des médias du README et du registre d’appareils, nomme chaque résultat, ajoute les tests unitaires avec `--tests` et signale quand le hook pre-commit n’est pas installé. Le test de régression d’ancre construit maintenant sa page dans un dossier temporaire, donc une exécution ratée ne laisse aucun fichier dans `docs/`. [Porte](dev/check_all.py)
 échoue proprement quand adb manque :** `AndroidAdapter` demande d’abord `_require_executable()`, donc `screencap`, `pull_file`, `push_file`, `shell`, `install_companion` et `forward_companion` lèvent `ADB operation unavailable` au lieu de passer `None` au lanceur ; le point d’entrée d’installation le traduit déjà en `DEVICE_UNAVAILABLE`. [Adaptateur](src/adapters/android.py) · [Test](tests/unit/test_android_no_adb.py)
 reçoit une entrée « What’s new », et un hook pre-commit le fait respecter :** `AGENTS.md` précise que la règle couvre les tests, la CI, la documentation, les traductions et les fichiers de règles, et `scripts/git-hooks/pre-commit` lance `python -m dev.check_whats_new --staged`, donc un commit local sans entrée est bloqué. `dev/check_docs.py` ignore les dossiers de prévisualisation locaux, et l’affiche du film du README est le nouveau visuel. [Hook](scripts/git-hooks/pre-commit)
 répond aux questions d’installation et de dépannage, et teste ce qu’un appareil sait faire :** la nouvelle compétence `help.tutorial` associe une question à l’un des 20 identifiants de sujet et le PC lit la réponse dans les tutoriels, `TROUBLESHOOTING.fr.md` et `INSTALL_FACTS.json`, validée avant affichage ; `capability_probe` rejoint le catalogue vocal, donc « teste ce que la TV sait faire » marche, même sans modèle. [Aide](src/runtime/tutorial_help.py) · [Tests](tests/runtime/test_help_tutorial.py) · [Entraînement](docs/AI_TRAINING.fr.md)

<!-- whatsnew:end -->

<sub>Heures de Paris. Historique complet : [CHANGELOG](CHANGELOG.md).</sub>

## Hardware partners

<!-- partners:start (promised to partners, checked in CI: see docs/partners/COMMITMENTS.md) -->
<table align="center">
  <tr>
    <td width="33%" align="center"><a href="https://www.engoeyewear.com"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/partners/engo-white.png"><img src="docs/assets/partners/engo-black.png" width="168" alt="ENGO smart glasses"></picture></a></td>
    <td width="33%" align="center"><a href="https://www.activelook.net"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/partners/activelook-white.svg"><img src="docs/assets/partners/activelook-black.svg" width="180" alt="ActiveLook by Microoled"></picture></a></td>
    <td width="33%" align="center"><a href="https://heltec.cn/"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/partners/heltec-white.svg"><img src="docs/assets/partners/heltec-black.svg" width="175" alt="Heltec Automation"></picture></a></td>
  </tr>
  <tr>
    <td width="33%" align="center"><a href="https://www.elecrow.com"><img src="docs/assets/partners/elecrow.png" width="180" alt="Elecrow"></a></td>
    <td width="33%" align="center"><a href="https://www.airgradient.com"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/partners/airgradient-white.svg"><img src="docs/assets/partners/airgradient-color.svg" width="92" alt="AirGradient"></picture></a></td>
    <td width="33%" align="center"><a href="https://szboxking.com"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/partners/chinapc-white.png"><img src="docs/assets/partners/chinapc-black.png" width="180" alt="ChinaPC"></picture></a></td>
  </tr>
  <tr>
    <td width="33%" align="center"><a href="https://www.ssk.cn/"><img src="docs/assets/partners/ssk.png" width="90" alt="SSK Technology"></a></td>
    <td width="33%" align="center"><a href="https://sawatell.shop/"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/partners/sawatell-plate.png"><img src="docs/assets/partners/sawatell.png" width="115" alt="Sawatell"></picture></a></td>
    <td width="33%" align="center"><a href="https://www.kalea-informatique.com/"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/partners/kalea-white.png"><img src="docs/assets/partners/kalea.png" width="180" alt="Kalea Informatique"></picture></a></td>
  </tr>
  <tr>
    <td colspan="3" align="center"><sub><a href="https://www.engoeyewear.com">ENGO</a> × <a href="https://www.activelook.net">ActiveLook</a> · <a href="https://heltec.cn/">Heltec</a> <a href="https://heltec.org/project/wifi-lora-32-v4/">WiFi LoRa 32 V4</a> · <a href="https://www.elecrow.com">Elecrow</a> <a href="https://www.elecrow.com/crowpanel-advance-4-3-hmi-esp32-800x480-ai-display-ips-touch-artificial-intelligent-screen.html">CrowPanel Advance 4,3 pouces</a> + ESP32-H2 · <a href="https://www.airgradient.com">AirGradient</a> <a href="https://www.airgradient.com/shop/#!/AirGradient-ONE-Indoor-Monitor-I-9PSL-Kit/p/594725501">ONE I-9PSL</a> · <a href="https://szboxking.com">ChinaPC</a> W6 + ZBDongle-E · <a href="https://www.ssk.cn/">SSK</a> DK204 · <a href="https://sawatell.shop/">Sawatell</a> Shelly H&amp;T Gen3 + SONOFF SNZB-02LD + SNZB-06P · <a href="https://www.kalea-informatique.com/">Kalea Informatique</a> hub USB 7 ports</sub></td>
  </tr>
</table>
<!-- partners:end -->

<p align="center"><sub><a href="docs/partners/HARDWARE_PARTNERS.md">En savoir plus sur nos partenaires →</a></sub></p>

## Démarrage rapide

Trois façons de le lancer. Choisissez la vôtre.

<a id="essayer-en-2-minutes-sans-matériel"></a>

<!-- install-facts:start -->

| Parcours | Python | Modèle entraîné OpenBridge |
|---|---|---|
| **Simulation** — [ouvrir dans le navigateur](https://toskaman.github.io/openbridge/try.html) · rien à installer, aucun appareil, aucun modèle | — | — |
| **Édition démo** — [une commande](#édition-démo-une-commande), zip Windows ou Docker | Windows : 3.14 inclus · Linux/macOS : 3.12+ · Docker : 3.14 | **Non** — modèles publics uniquement |
| **Édition complète** — [depuis les sources](#édition-complète-depuis-les-sources) : `git clone`, puis `python -m src.server` | 3.14 · bibliothèque standard uniquement | **Oui, si installé (non fourni)** |

<!-- install-facts:end -->

### Édition démo (une commande)

Installation en une commande. Sans droits administrateur. Chaque installeur vérifie le résultat avec la démo hors ligne.

<details>
<summary><b>Voir les commandes d'installation</b> — Windows, Linux et macOS, Docker</summary>

```sh
# Windows (PowerShell) : télécharge le zip avec Python inclus et vérifie son SHA-256
irm https://raw.githubusercontent.com/toskaman/openbridge/main/scripts/install/install.ps1 | iex

# Linux et macOS (Python 3.12 ou plus récent requis)
curl -fsSL https://raw.githubusercontent.com/toskaman/openbridge/main/scripts/install/install.sh | sh

# Docker (publié sur votre machine uniquement)
docker run --rm -p 127.0.0.1:18765:18765 ghcr.io/toskaman/openbridge:latest
```

Puis ouvrez http://127.0.0.1:18765. Vous pouvez aussi [télécharger le zip Windows](https://github.com/toskaman/openbridge/releases/latest) (environ 15 Mo, Python inclus), le décompresser et double-cliquer sur *Start OpenBridge*.

Les téléchargements sont l'**édition démo** : modèles d'IA publics uniquement (Llama 3.2 3B si vous l'installez dans Ollama, sinon aucun modèle). Ils n'utilisent jamais le modèle entraîné d'OpenBridge.

</details>

### Édition complète (depuis les sources)

Python 3.14, aucun autre paquet.

<details>
<summary><b>Voir les commandes</b> — clonage, démo hors ligne, serveur</summary>

```sh
git clone https://github.com/toskaman/openbridge.git
cd openbridge
python -m src.cli demo      # démo hors ligne, sans appareil
python -m src.server        # puis ouvrir http://127.0.0.1:18765
```

L'édition complète utilise `openbridge-intent` en premier lorsqu'il est installé ; sinon le modèle public Llama 3.2 3B ou l'analyseur déterministe. `python -m pip install -e .` ajoute les commandes `openbridge` et `openbridge-server`.

</details>

## Comment ça marche

1. **Découvrir.** OpenBridge cherche les appareils de votre réseau, et ceux en Bluetooth à travers un téléphone ou une TV.
2. **Demander.** Vous dites ou écrivez ce que vous voulez, depuis le PC, un téléphone, la TV ou une montre.
3. **Valider.** Il propose le changement ou les nouveaux boutons, et attend votre accord.
4. **Vérifier.** Il envoie la commande, relit l'appareil et garde de quoi annuler un changement de réglage.

Plus de détails (en anglais) : [pourquoi OpenBridge, et ce qui existe déjà](docs/WHY_OPENBRIDGE.md).

<p align="center">
  <img src="docs/assets/readme/interop-demo.svg" alt="Animation : une montre, une tablette, un PC portable, un téléphone, un frigo, un casque VR et des lunettes connectées gagnent de nouvelles fonctions et pilotent des lampes, une machine à café, une prise et un aspirateur robot" width="100%">
  <br><sub><i>Certaines scènes sont des concepts. Ce qui est vérifié sur du vrai matériel est dans le tableau plus bas.</i></sub>
</p>

## En action

<p align="center"><sub>Filmé au téléphone devant les vrais appareils, fin octobre et début novembre 2026.</sub></p>

<table>
  <tr>
    <th width="33%" align="center">La TV démarre l'aspirateur</th>
    <th width="33%" align="center">La montre en télécommande</th>
    <th width="33%" align="center">Un refus</th>
  </tr>
  <tr>
    <td width="33%" align="center"><img src="docs/assets/readme/demo-tv-vacuum.webp" width="170" alt="Dire « démarre l'aspirateur » à la TV démarre l'aspirateur robot"><br><sub>La TV n'avait aucun bouton pour l'aspirateur avant.</sub></td>
    <td width="33%" align="center"><img src="docs/assets/readme/demo-watch-creates-tv-controls.webp" width="170" alt="Demander à la montre des boutons de volume pour la TV, puis les utiliser"><br><sub>Je demande des boutons de volume, puis je m'en sers.</sub></td>
    <td width="33%" align="center"><img src="docs/assets/readme/demo-refused.webp" width="170" alt="OpenBridge refuse une action car l'état de l'appareil n'est pas à jour"><br><sub>Il n'a pas pu confirmer l'état de l'aspirateur, donc il n'a rien fait et a dit pourquoi.</sub></td>
  </tr>
</table>

<p align="center">
  <a href="https://youtu.be/TZaxCcRmrLQ" title="Voir la démo sur YouTube"><img src="docs/assets/readme/demo-poster.jpg" width="50%" alt="Démo : je parle à la TV, ou à la montre, et l'aspirateur robot démarre"></a>
  <br><sub><a href="https://youtu.be/TZaxCcRmrLQ"><b>Voir la démo complète</b></a> (3 min, YouTube, en anglais) — les mêmes appareils, en une prise.</sub>
</p>

## Prouvé sur du vrai matériel

Je le développe seul et je le teste sur mes propres appareils. Voici ce qui marche aujourd'hui.

<details>
<summary><b>Ouvrir la liste des appareils</b> — 13 appareils, 58 résultats vérifiés (48 sur du vrai matériel, 7 en machine virtuelle, 3 sur émulateur)</summary>

<!-- device-rows:start -->

| Appareil | Ce qu'OpenBridge en fait | Testé sur |
|---|---|---|
| TV Android | Panneaux de commande créés à la demande, requêtes vocales, volume | le vrai appareil |
| Samsung Galaxy Watch7 | Requêtes vocales, boutons ajoutés et retirés en direct | le vrai appareil |
| Téléphones Android (Xiaomi, Blackview) | Application compagnon, appairage, relais Bluetooth | les vrais appareils |
| [Aspirateur robot Tuya](docs/TUYA_LOCAL.fr.md) | Démarrer, pause, retour à la base, avec vérification de son état | le vrai appareil |
| Freebox Delta | Liste des appareils du réseau (lecture seule) | le vrai appareil |
| PC Windows | Agent à distance ; chaque tâche demande votre accord | les vrais appareils |
| Lunettes ENGO 3 | Menus et messages dans les lunettes, via le téléphone | le vrai appareil |
| [Elecrow CrowPanel Advance 4.3](docs/evidence/elecrow-crowpanel-43-04dec.md) | Panneau tactile, actions hub en direct (2 essais le jour 1 ; essai du jour 2 pour le badge et ESP32-H2 à faire) | le vrai appareil |
| [Heltec WiFi LoRa 32 V4](docs/partners/HELTEC.fr.md) | LoRa 868 MHz et Meshtastic EU868, par USB et Wi-Fi (4 essais le jour 1 ; badge en attente) | le vrai appareil |
| Windows XP, Windows 7, Linux | Petit agent | machines virtuelles |
| ESP32, Pixel 6, PICO OS 6 | Agent natif et application compagnon | émulateurs officiels |
| AirGradient ONE | Qualité de l'air pour des alertes et des automatisations, via son API locale | intégration en cours |
| ChinaPC W6 avec un kit Zigbee | Hôte Home Assistant avec un capteur d'ouverture et une prise connectée | matériel en route |

<!-- device-rows:end -->

Chaque résultat a sa fiche dans le [registre des preuves](docs/DEVICE_EVIDENCE.json) : **58 entrées vérifiées** — **48 sur du vrai matériel**, **7 dans des machines virtuelles avec OS invité complet**, **3 sur des émulateurs officiels**. Les tests sur émulateur sont signalés comme tels et ne comptent jamais comme preuve sur matériel. Voir aussi les [limites connues](docs/KNOWN_LIMITATIONS.md).

</details>

Vous l'avez essayé avec autre chose ? [Dites-moi ce qui casse](https://github.com/toskaman/openbridge/issues).

## OpenBridge et Home Assistant

Home Assistant lance les automatisations que vous configurez. OpenBridge utilise ses appareils ([guide, en anglais](docs/HOME_ASSISTANT.md)) et ajoute deux choses qu'il n'a pas :

- de nouvelles commandes créées à partir d'une phrase, sur l'écran que vous choisissez, sans tableau de bord à construire ;
- une vérification sur l'appareil après chaque action, et une annulation exacte des changements de réglage (lumières, Home Assistant, MQTT, Tuya, réglages Android).

<a id="for-device-makers"></a>
## Pour les fabricants

Si vous fabriquez des appareils connectés et voulez qu'ils fonctionnent avec OpenBridge, je peux écrire l'intégration, un émulateur de votre appareil et des tests lancés à chaque version. En échange, je demande du matériel à garder et un contact technique. Plus de détails dans le [programme partenaire](docs/partners/README.md) (en anglais), ou écrivez à [info@lepcpro.fr](mailto:info@lepcpro.fr?subject=OpenBridge%3A%20Hardware%20partnership).

## Documentation

[Démarrage rapide](docs/QUICKSTART.fr.md) · [Tutoriels (une tâche par page)](docs/tutorials/README.fr.md) · [Brancher votre propre appareil](docs/INTEGRATE_YOUR_DEVICE.fr.md) · [Contribuer](.github/CONTRIBUTING.fr.md) · [Sécurité](.github/SECURITY.fr.md) · [Confidentialité](docs/PRIVACY.fr.md) · [RGPD](docs/GDPR.fr.md) · [Index français](docs/README.fr.md) · [Index anglais](docs/README.md)

## Remerciements

- Merci à [Simon Peyton Jones](https://en.wikipedia.org/wiki/Simon_Peyton_Jones) pour son soutien à OpenBridge. Pour un projet mené par une seule personne, ça compte beaucoup.
- Merci à [TOWINIA](https://www.okpcbarcelona.com) d'avoir proposé un serveur de test hébergé pour OpenBridge. Nous avons finalement choisi une autre solution, mieux adaptée à notre façon de travailler, mais nous apprécions de voir des entreprises soutenir des projets open source.

## À propos

Je suis développeur indépendant (AMD ROCm Certified Associate) et je travaille seul sur OpenBridge. Mes autres projets sont sur [mon profil GitHub](https://github.com/toskaman). Contact : [info@lepcpro.fr](mailto:info@lepcpro.fr?subject=OpenBridge).

---

<sub>« OpenBridge » est un nom provisoire ; le projet sera renommé plus tard. Licence : open source sous [GNU AGPL-3.0](LICENSE). Le kit d'intégration est sous [Apache 2.0](LICENSES/Apache-2.0.txt). Les entreprises qui ne peuvent pas suivre l'AGPL peuvent obtenir une [licence commerciale](docs/partners/PARTNER_LICENSE.md#version-française). [Licences](docs/LICENSING.md) · [Composants tiers](docs/THIRD_PARTY.fr.md) · [Journal des changements](CHANGELOG.md) · [Anciennes versions du README](docs/archive/README_HISTORY.md)</sub>
