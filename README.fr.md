<h1 align="center">OpenBridge</h1>

<p align="center">Connectez les appareils que vous avez déjà, faites-les se piloter entre eux, et donnez-leur des fonctions qu'ils n'avaient pas.</p>

<p align="center">
  <a href="https://toskaman.github.io/openbridge/try.html"><img src="https://img.shields.io/badge/Essayer-dans_le_navigateur-7c3aed?style=for-the-badge" alt="Essayer dans le navigateur"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/Licence-AGPL--3.0-1f6feb?style=for-the-badge" alt="Licence : AGPL-3.0"></a>
</p>

<p align="center"><sub><a href="README.md">Read in English</a> · <a href="https://toskaman.github.io/openbridge/">Site web</a></sub></p>

**Le problème :** chaque marque enferme ses appareils dans sa propre appli, donc ce que vous possédez déjà ne peut pas fonctionner ensemble et les commandes que vous voulez n'existent pas.

- 🗣️ **De nouvelles commandes en une phrase.** « Mets les boutons de l'aspirateur sur la TV », « fais de ma montre une télécommande » : OpenBridge le construit avec vos appareils.
- 🏠 **Tourne chez vous.** Un petit modèle d'IA tourne sur un PC chez vous. Pas besoin de compte cloud.
- ✅ **Vous gardez la main.** Il attend votre accord, vérifie sur l'appareil que c'est fait, et annule exactement les changements de réglage. Une commande ponctuelle (lancer l'aspirateur, une commande sur le PC) ne s'annule pas.
- 🔒 **Des limites dures.** Des règles fixes dans le code refusent serrures et alarmes, quoi que dise l'IA.
- 🔌 **Marche avec ce que vous avez.** Téléphones, TV et montres Android, Home Assistant, MQTT, routeurs, lunettes ENGO, PC.
- 📦 **Édition démo en une commande.** Windows, Linux, macOS ou Docker ; édition complète depuis les sources. Open source (AGPL-3.0).

## Trois façons de lancer OpenBridge

Choisissez un parcours. Les commandes d’installation sont plus bas.

| Parcours | Python | Modèle entraîné OpenBridge |
|---|---|---|
| **Simulation** — [ouvrir dans le navigateur](https://toskaman.github.io/openbridge/try.html) · rien à installer, aucun appareil, aucun modèle | — | — |
| **Édition démo** — [une commande](#édition-démo-une-commande), zip Windows ou Docker | Windows : 3.14 inclus · Linux/macOS : 3.12+ · Docker : 3.14 | **Non** — modèles publics uniquement |
| **Édition complète** — [depuis les sources](#édition-complète-depuis-les-sources) : `git clone`, puis `python -m src.server` | 3.14 · bibliothèque standard uniquement | **Oui, si installé (non fourni)** |

L’édition complète utilise `openbridge-intent` en premier lorsqu’il est installé ; sinon le modèle public Llama 3.2 3B ou l’analyseur déterministe. L’édition démo ne l’utilise jamais.

<p align="center">
  <a href="https://youtu.be/EU9ymzJjFwE" title="Voir le film OpenBridge sur YouTube"><img src="docs/assets/readme/film-poster.jpg" width="100%" alt="Voir le film OpenBridge (3 min) sur YouTube"></a>
  <br><sub><b><a href="https://youtu.be/EU9ymzJjFwE">Voir le film</a></b> (3 min, YouTube, en anglais)</sub>
</p>

Je le développe seul et je le teste sur mes propres appareils : [voir ce qui marche sur du vrai matériel](#prouvé-sur-du-vrai-matériel). Vous l'avez essayé avec autre chose ? [Dites-moi ce qui casse](https://github.com/toskaman/openbridge/issues).

## OpenBridge et Home Assistant

Home Assistant lance les automatisations que vous configurez. OpenBridge peut utiliser ses appareils ([guide, en anglais](docs/HOME_ASSISTANT.md)) et ajoute ce qu'il n'a pas :

- de nouvelles commandes créées à partir d'une phrase, sur l'écran de votre choix (TV, montre, téléphone, lunettes), sans tableau de bord à construire ;
- une vérification sur l'appareil après chaque action, et une annulation exacte des changements de réglage (lumières, Home Assistant, MQTT, Tuya, réglages Android). Home Assistant n'a pas d'annulation intégrée.

## Essayer en 2 minutes (sans matériel)

Dans le navigateur, sans rien installer : la [simulation](https://toskaman.github.io/openbridge/try.html). Il y a aussi une [liste de compatibilité](https://toskaman.github.io/openbridge/compatibility.html) et des [mesures de performance](https://toskaman.github.io/openbridge/benchmarks.html).

### Édition démo (une commande)

Installation en une commande (édition démo, sans droits administrateur ; chaque installeur vérifie le résultat avec la démo hors ligne) :

```sh
# Windows (PowerShell) : télécharge le zip avec Python inclus et vérifie son SHA-256
irm https://raw.githubusercontent.com/toskaman/openbridge/main/scripts/install/install.ps1 | iex

# Linux et macOS (Python 3.12 ou plus récent requis)
curl -fsSL https://raw.githubusercontent.com/toskaman/openbridge/main/scripts/install/install.sh | sh

# Docker (publié sur votre machine uniquement)
docker run --rm -p 127.0.0.1:18765:18765 ghcr.io/toskaman/openbridge:latest
```

Puis ouvrez http://127.0.0.1:18765. Vous pouvez aussi [télécharger le zip Windows](https://github.com/toskaman/openbridge/releases/latest)
(environ 15 Mo, Python inclus), le décompresser et double-cliquer sur *Start OpenBridge*.

Les téléchargements sont l'**édition démo** : modèles d'IA publics uniquement (Llama 3.2 3B si vous l'installez dans
Ollama, sinon aucun modèle), jamais le modèle entraîné d'OpenBridge.

### Édition complète (depuis les sources)

L'**édition complète** tourne depuis les sources (Python 3.14, aucun autre paquet) :

```sh
git clone https://github.com/toskaman/openbridge.git
cd openbridge
python -m src.cli demo      # démo hors ligne, sans appareil
python -m src.server        # puis ouvrir http://127.0.0.1:18765
```

`python -m pip install -e .` ajoute les commandes `openbridge` et `openbridge-server`. Pour contribuer :
[CONTRIBUTING.fr.md](CONTRIBUTING.fr.md).

Documentation : [index français](docs/README.fr.md), [démarrage rapide](docs/QUICKSTART.fr.md), [tutoriels](docs/tutorials/README.fr.md), [brancher votre propre appareil](docs/INTEGRATE_YOUR_DEVICE.fr.md), [sécurité](SECURITY.fr.md), [confidentialité](docs/PRIVACY.fr.md), [RGPD](docs/GDPR.fr.md), [index anglais](docs/README.md).

<!-- partners:start (promised to partners, checked in CI: see docs/partners/COMMITMENTS.md) -->
<p align="center">
  <sub><b>Partenaires matériel</b></sub>
  <br><br>
  <a href="https://www.engoeyewear.com"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/partners/engo-white.png"><img src="docs/assets/partners/engo-black.png" height="34" alt="ENGO smart glasses"></picture></a>
  &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;
  <a href="https://www.activelook.net"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/partners/activelook-white.svg"><img src="docs/assets/partners/activelook-black.svg" height="40" alt="ActiveLook by Microoled"></picture></a>
  &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;
  <a href="https://heltec.cn/"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/partners/heltec-white.svg"><img src="docs/assets/partners/heltec-black.svg" height="40" alt="Heltec Automation"></picture></a>
  <br><br>
  <a href="https://www.elecrow.com"><img src="docs/assets/partners/elecrow.png" height="32" alt="Elecrow"></a>
  &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;
  <a href="https://www.airgradient.com"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/partners/airgradient-white.svg"><img src="docs/assets/partners/airgradient-color.svg" height="40" alt="AirGradient"></picture></a>
  &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;
  <a href="https://szboxking.com"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/partners/chinapc-white.png"><img src="docs/assets/partners/chinapc-black.png" height="34" alt="ChinaPC"></picture></a>
  &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;
  <a href="https://www.ssk.cn/"><img src="docs/assets/partners/ssk.png" height="38" alt="SSK Technology"></a>
  &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;
  <a href="https://sawatell.shop/"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/partners/sawatell-plate.png"><img src="docs/assets/partners/sawatell.png" height="38" alt="Sawatell"></picture></a>
  &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;
  <a href="https://www.lattepanda.com/"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/partners/lattepanda-white.svg"><img src="docs/assets/partners/lattepanda-black.svg" height="38" alt="LattePanda by DFRobot"></picture></a>
  &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;
  <a href="https://www.kalea-informatique.com/"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/partners/kalea-white.png"><img src="docs/assets/partners/kalea.png" height="22" alt="Kalea Informatique"></picture></a>
  <br><sub><a href="https://www.engoeyewear.com">ENGO</a> × <a href="https://www.activelook.net">ActiveLook</a> · <a href="https://heltec.cn/">Heltec</a> <a href="https://heltec.org/project/wifi-lora-32-v4/">WiFi LoRa 32 V4</a> · <a href="https://www.elecrow.com">Elecrow</a> <a href="https://www.elecrow.com/crowpanel-advance-4-3-hmi-esp32-800x480-ai-display-ips-touch-artificial-intelligent-screen.html">CrowPanel Advance 4,3 pouces</a> + ESP32-H2 · <a href="https://www.airgradient.com">AirGradient</a> <a href="https://www.airgradient.com/shop/#!/AirGradient-ONE-Indoor-Monitor-I-9PSL-Kit/p/594725501">ONE Indoor Monitor I-9PSL</a> · <a href="https://szboxking.com">ChinaPC</a> W6 mini PC + ZBDongle-E · <a href="https://www.ssk.cn/">SSK</a> DK204 NVMe/SATA docking station · <a href="https://sawatell.shop/">Sawatell</a> Shelly H&amp;T Gen3 + SONOFF SNZB-02LD + SNZB-06P · <a href="https://www.lattepanda.com/">LattePanda</a> by <a href="https://www.dfrobot.com/">DFRobot</a> <a href="https://www.lattepanda.com/lattepanda-3-delta">LattePanda 3 Delta</a> · <a href="https://www.kalea-informatique.com/">Kalea Informatique</a> hub USB 7 ports à interrupteurs</sub>
</p>
<!-- partners:end -->

---

## Nouveautés

<!-- whatsnew:start (newest first, "YYYY-MM-DD HH:MM" Paris time; update on EVERY change, see AGENTS.md) -->

- `2026-12-08 18:30` **Nouvelle page d'accueil : trois façons de lancer OpenBridge, et 49 entrées vérifiées.** La page compare désormais la simulation, l'édition démo en une commande et l'édition complète depuis les sources, avec le chiffre public aligné sur le registre : **49 entrées vérifiées** — **39 en matériel réel**, **7 en VM**, **3 en émulateurs officiels**. [Site](https://toskaman.github.io/openbridge/) · [Registre](docs/DEVICE_EVIDENCE.json)
- `2026-12-08 14:35` **Tests d'intégration du cycle de soak : échecs bornés et nettoyage réel de l'arbre.** `run_cycle` est désormais une fonction de module couverte par sept tests d'intégration pour l'horodatage avant `Popen`, les erreurs de sortie et hors timeout, le chemin de timeout 124, l'échec de `Popen` et un vrai arbre parent/petit-enfant qui doit s'arrêter avant le retour du cycle ; aucun soak de 9 heures n'est lancé. [Runner](scripts/verify/nightly_soak.py) · [Tests](tests/integration/test_nightly_soak_cycle.py)
- `2026-12-08 14:01` **Matrice d'exécution CLI read-only : 15 commandes strictement read-only plus 5 initialiseurs au premier usage, 20 snapshots seedés.** Le CLI classe désormais les commandes read-only par surface (identité, catalogue, état local, historique, preuves, appareils) et en exécute 20 contre des racines privée/evidence temporaires avec des seeds explicites, des gardes réseau/sous-processus/Core/coffre et des vérifications d'état octet par octet. Chaque résultat JSON est normalisé et épinglé dans [snapshots.json](tests/cli/snapshots.json) ; aucun fichier `src/` n'a été modifié. [Matrice](tests/cli/read_only_matrix.py) · [Tests](tests/unit/test_cli_read_only_matrix.py)
- `2026-12-08 13:17` **Manifeste des smokes E2E et orchestrateur borné.** Les 24 smokes navigateur ont désormais un manifeste avec les modes `hermetic`, `hardware` et `manual` ; 20 sont hermétiques, 19 démarrent leur propre serveur et un n'en a pas besoin, tandis que les trois vérifications matériel/réseau réel et celle à serveur externe restent opt-in. L'orchestrateur lance les scripts sélectionnés séquentiellement avec un timeout par script, le nettoyage de l'arbre, des logs et un résumé JSON. [Manifeste](tests/e2e/smoke_manifest.py) · [Runner](tests/e2e/run_smokes.py)
- `2026-12-08 12:54` **Infrastructure de test : contrôles CLI read-only hermétiques et runner nocturne plus sûr.** Huit commandes CLI read-only tournent de bout en bout avec des racines privée/evidence temporaires, des gardes réseau et sous-processus et des vérifications d'état octet par octet ; le runner nocturne enregistre les vrais horodatages, borne chaque cycle, nettoie l'arbre de processus en cas de timeout ou d'erreur et ne passe que si les métriques F90, la durée et l'arrêt propre concordent. Les 20 smokes navigateur hermétiques partagent une politique de locale ; 19 démarrent leur serveur HTTP via le helper commun, et `control_consent` n'en a pas besoin. [Tests read-only](tests/unit/test_cli_read_only.py) · [Runner](scripts/verify/nightly_soak.py)

<details>
<summary>Mises à jour précédentes</summary>

- `2026-12-07 17:52` **Matrice d'interopérabilité de 2 733 scénarios.** Des tests déterministes pilotent les vrais adaptateurs Home Assistant, MQTT et Tuya sur tous les domaines/actions cartographiés, 1 440 bornes de valeurs, l'Undo exact, les refus de politique, 11 scénarios de panne de transport et 920 ordres FR/EN par nom ou par pièce ; les 221 paires action/appareil uniques passent aussi par le vrai chemin Executor (consentement, reçu, read-back). La matrice a révélé et corrigé des correspondances floues entre un mot de pièce ou un mot court et un autre appareil. Tous les transports sont simulés et étiquetés comme tels. [Matrice](tests/interop/SCENARIO_MATRIX.md)

- `2026-12-07 17:17` **Les confirmations du Companion se lisent d'un coup d'œil.** Les résultats s'affichent au-dessus des commandes rapides dans une pastille verte ✓ quand le PC a confirmé l'action (les restaurations et rejeux déjà faits comptent comme des succès), rouge ! pour un refus, ou ambre … pendant qu'un timeout attend un résultat tardif ; un succès tardif remplace le rappel, un nouveau profil efface l'ancienne pastille et le texte du timeout est localisé. Le titre d'accueil web équilibre ses deux lignes au lieu de laisser un « ? » orphelin, et le texte d'exemple du champ de saisie n'est plus coupé. Couvert par des tests de contrat de résultat et de CSS compilé. [Relais Companion](companion/android/src/fr/openbridge/companion/RelayServer.java)
- `2026-12-07 15:40` **Presses Companion : fin des faux « Not confirmed ».** Une pression exécutée confirme désormais au téléphone avant les mises à jour de statut facultatives, réessaie un résultat perdu au prochain poll signé, et le Companion accepte un résultat jusqu'à 60 s en retard ; les contrôles inconnus ou révoqués reçoivent un refus explicite au lieu de disparaître de l'historique PC. La régression couvre cinq pressions dont un résultat perdu, la ligne de succès téléphone et cinq lignes d'historique PC. [Code](src/runtime/remote_controls.py)
- `2026-12-07 02:24` **SSK DK204 Pro : `53,1k IOPS`, `45,25 Gio` vérifiés SHA-256 & audit SCSI VPD/BOS.** Mesuré la station DK204 de [SSK Technology](https://www.ssk.cn/) sous Windows `UASPStor` (`446,42 Mio/s` lecture Q8 simple baie, `444,62` L / `413,75 Mio/s` É double baie, `27 091` simple / `53 085,6` double baie IOPS 4K Q32, `45,25 Gio` vérifiés SHA-256 sur stress `300 s` + cooldown `60 s` à `39–41 °C`, `0` erreur) et sous Linux `usbip` BOT (`130,68 Mio/s` brut, sérialisation `1 637 IOPS`, audit matériel `smartctl` `Data Units`), vérifié la capacité `SuperSpeedPlus 10Gbps` (BOS + `EX_V2 flags=0xb`) et isolé la collision SCSI `VPD 0x80`/`0x83` (`012345678976` / `0x32031301c8934f14`) ainsi que `lsblk -D` `0B` BOT vs `VPD 0xB2 LBPU=1` ; `uas` Linux natif, `10 Gbps` Gen 2, SATA & clonage hors ligne à venir. [Preuve](docs/evidence/ssk-dk204-06dec.md) · [Retour technique](docs/partners/ssk/TECHNICAL_FEEDBACK.md)
- `2026-12-06 23:00` **À faire si vous utilisez l'Elecrow CrowPanel avec ESPHome : mettre son jeton sur le PC.** Depuis la mise à jour de sécurité, OpenBridge n'ouvre le port réseau de l'écran que si le PC connaît le jeton de l'écran : mettez la même valeur que `ob_hub_token` dans `OPENBRIDGE_CROWPANEL_TOKEN` (ou le coffre d'OpenBridge), puis redémarrez OpenBridge, sinon l'écran ne peut plus se connecter. Le firmware natif de la CrowPanel n'est pas concerné. [Comment (en anglais)](docs/partners/ELECROW.md#esphome-panel-set-the-token-on-the-pc-required-since-6-dec-2026)
- `2026-12-06 21:30` **Suites de l'audit de sécurité : pont chiffré par défaut, pont Wi-Fi CrowPanel plus sûr.** OpenBridge refuse désormais les agents PC qui ne chiffrent pas leur liaison (`OPENBRIDGE_ALLOW_PLAIN=1` laisse entrer les anciens, avec un avertissement à chaque fois) ; le pont Wi-Fi de l'écran Elecrow CrowPanel n'ouvre son port réseau qu'une fois son jeton configuré, ne lit le jeton que dans un en-tête et peut être réservé à l'adresse de l'écran ; des clients lents ou bloqués ne peuvent plus accaparer le serveur local (avec 200 à la fois, une requête normale répond en moins d'1 s) ; les contributions externes demandent un CLA signé ; le module audio PC passe maintenant ses tests sous Linux et macOS. [Modèle de menaces (en anglais)](docs/THREAT_MODEL.md) · [Changelog](CHANGELOG.md)
- `2026-12-06 16:16` **SSK DK204 reçue sur le banc de test.** La station d'accueil cloner double baie M.2 NVMe / SATA SSK DK204 de [SSK Technology](https://www.ssk.cn/) est arrivée sur le banc de test (expédiée depuis la France) pour les modèles d'IA locaux, jeux de données et images de test ; benchmarks sur matériel réel à venir. [Page partenaire](docs/partners/SSK.md)
- `2026-12-06 15:25` **Elecrow CrowPanel fonctionne désormais en Wi-Fi (`Verified by OpenBridge`).** Le firmware de la CrowPanel Advance 4.3 prend en charge l'USB et le TCP Wi-Fi direct sur le canal chiffré `v5 sealed` (`panel.set_wifi` stocke la configuration en NVS sans renvoyer le mot de passe, `4,46 ms` médiane en Wi-Fi, reconnexion `1,41 s`). Les tests réels des 5 et 6 déc. valident le badge `elecrow-crowpanel43-01`. [Preuve](docs/evidence/crowpanel-43-wifi-06dec.md) · [Guide](docs/tutorials/06-crowpanel-control-panel.md)
- `2026-12-06 13:30` **Hub tactile Elecrow CrowPanel 4,3" & relais audio Bluetooth PC :** démarrage automatique de `CrowPanelBridge`, prompts Web UI, STT vocal local, modèle LVGL 4 onglets assaini et API `/api/v2/crowpanel/*` durcie ; streaming audio WASAPI du PC vers Companion `0.37.0` (`AudioActivity`, `BtAudioManager`, coffre Keystore) avec schémas OpenAPI `/api/v2/audio/*` validés. [Notes Elecrow](docs/partners/ELECROW.md)
- `2026-12-06 12:30` **La liaison avec l'écran Elecrow CrowPanel est maintenant chiffrée.** Le firmware de l'écran parle le canal scellé v5 avec OpenBridge, y compris quand OpenBridge l'exige ; les réponses arrivent environ 5 fois plus vite qu'avec l'ancienne liaison (19,5 ms au lieu de 93 ms) et la reconnexion prend toujours moins de 4 s. Testé sur la vraie carte. [Preuve](docs/evidence/crowpanel-43-features-05dec.md)
- `2026-12-05 23:55` **Elecrow CrowPanel : validation sur l'écran, liste des appareils, micro.** OpenBridge peut maintenant demander un Approuver / Refuser sur l'écran (seul un vrai appui approuve), afficher la liste des appareils avec leur état et enregistrer le micro de l'écran. La reconnexion prend moins de 4 s au lieu d'une minute, et les boutons ne tremblent plus quand on appuie. Testé sur la vraie carte ; le haut-parleur n'a pas été entendu (aucun branché). [Preuve](docs/evidence/crowpanel-43-features-05dec.md) · [Guide d'installation](docs/tutorials/06-crowpanel-control-panel.md)
- `2026-12-05 21:45` **Module ESP32-H2 d'Elecrow : bloqué par un défaut de carte.** Le module tourne maintenant avec le firmware radio Thread d'Espressif (son firmware d'usine est sauvegardé), mais sur la CrowPanel de test le sélecteur qui branche le module éteint toute la carte ; rien n'est donc encore vérifié, à signaler à Elecrow. [Notes](docs/partners/elecrow/ESP32-H2_MATTER_THREAD.md)
- `2026-12-05 20:15` **Rapports de benchmark par appareil.** Chaque appareil a maintenant un rapport public avec sa latence, son taux de réussite et la vérification que chaque action interdite est refusée, mesurés sur son émulateur en CI à chaque changement, à côté des essais enregistrés sur du vrai matériel (CrowPanel, agents Windows, téléphone). Les chiffres d'émulateur sont signalés comme tels. [Rapports](docs/benchmark/devices/README.md)

- `2026-12-05 19:30` **Durcissement sécurité, transactions et gouvernance :** `pc_job` impose désormais le consentement complet par PC, `WindowsBridge` v4 isole les connexions non authentifiées avant handshake, `TransactionEngine` lie l'empreinte à chaque champ d'adaptateur, `DeviceAgent` verrouille les exécutions concurrentes et gère sans erreur les échecs pré-journal, `StateStore` ajoute des points de panne crash-drill, le `Companion` chiffre sa clé dans Android Keystore et verrouille `aead1` dès l'appairage CPace, `bench.py` resserre ses plafonds sous la seconde, et [docs/CLA.md](docs/CLA.md) encadre la double licence. [Journal](CHANGELOG.md)
- `2026-12-05 18:25` **Elecrow CrowPanel : OpenBridge sur l'écran tactile.** La CrowPanel Advance 4.3 fait tourner un firmware OpenBridge avec jusqu'à 8 tuiles ; OpenBridge envoie les tuiles par USB et chaque appui peut piloter n'importe quel appareil qu'il contrôle. Testé sur la vraie carte : tuiles affichées, les appuis sur l'écran arrivent dans OpenBridge, boucles de tuiles sans erreur. [Preuve](docs/evidence/crowpanel-43-05dec.md) · [Page partenaire](docs/partners/ELECROW.md)
- `2026-12-05 18:20` **Agents PC : liaison chiffrée (v5).** OpenBridge et les agents BridgeWindows pour Windows (y compris le build XP) et Linux s'accordent sur un canal chiffré (X25519, XChaCha20-Poly1305) quand les deux le gèrent ; une capture de la liaison ne montre aucun contenu lisible et un octet modifié la coupe. Les anciens agents gardent la liaison authentifiée mais non chiffrée tant qu'ils ne sont pas mis à jour. [Limites](docs/KNOWN_LIMITATIONS.md)
- `2026-12-04 18:55` **Nouveau partenaire matériel : Kalea Informatique.** [Kalea Informatique](https://www.kalea-informatique.com/), marque française de composants informatiques, de connectivité et d'interfaces depuis 2006, nous envoie un hub USB 7 ports avec un interrupteur par port : le banc de test peut alimenter et redémarrer ses appareils USB (cartes ESP32, clé Zigbee, téléphones) un par un. [Page partenaire](docs/partners/KALEA.md)
- `2026-12-04 13:55` **100 appareils simulés, tous les boutons au vert.** Une flotte stateful (79 Home Assistant, 20 MQTT, 1 Tuya) tourne sur les vrais adapters ; les nouvelles skills `home_set`/`home_command`/`home_undo` donnent à chaque appareil ses boutons Companion à la demande, chacun pressé et annulé exactement en tests, plus ordres vocaux et rapport readiness. [Preuve](docs/evidence/interop-100-04dec.md)
- `2026-12-03 22:35` **Modèle vocal téléphone v4 : 184/184, moitié moins lourd.** Le modèle de commandes embarqué (Qwen3.5-0.8B) répond juste à tous les prompts du test gelé ; la version Q4_K_M (510 Mo, sans perte vs q8_0) devient le `intent.gguf` tablette. [Protocole edge](docs/EDGE_VOICE_PLAN.md)
- `2026-12-03 17:50` **Le README dit enfin quel problème OpenBridge résout.** Une phrase sur le problème et six lignes sur ce qu'il fait, tout en haut, et les liens vers le dépôt affichent maintenant une vraie image d'aperçu au lieu de la carte GitHub par défaut. [Image d'aperçu](docs/assets/readme/social-preview.png)
- `2026-12-03 15:27` **OpenBridge 0.6.0 : installation en une commande.** Windows, Linux, macOS ou Docker, testée sur des machines neuves en CI. Les téléchargements sont l'édition démo (modèles d'IA publics uniquement, jamais le modèle entraîné d'OpenBridge) ; l'édition complète tourne depuis les sources. Aussi : un [modèle de menaces](docs/THREAT_MODEL.md), les [permissions](docs/PERMISSIONS.md), un [guide de contribution](CONTRIBUTING.md), l'[architecture](docs/ARCHITECTURE.md) et une doc plus claire. [Journal](CHANGELOG.md)
- `2026-12-03 11:15` **Nouveau partenaire matériel : LattePanda by DFRobot.** L'équipe LattePanda nous offre une [LattePanda 3 Delta](https://www.lattepanda.com/lattepanda-3-delta) (Intel N5105, Wi-Fi 6, Bluetooth 5.2, coprocesseur Arduino) pour le banc de test : les lunettes ENGO sur son propre Bluetooth au lieu du relais téléphone, et une petite passerelle de site pour les écrans industriels. Matériel en route. [Page partenaire](docs/partners/LATTEPANDA.md)
- `2026-12-03 01:30` **Vraies images au lieu de l'émulateur pour les écrans industriels.** Le guide et le dossier ENGO montrent maintenant des images filmées sur une vraie ENGO 3 Photochromic ; les vidéos de démo montrent les vraies lunettes à côté du scénario. Correctif trouvé sur la vraie paire : le libellé DANGER ne passe plus sous la barre latérale clignotante. [Guide](docs/INDUSTRIAL_HUD.md)
- `2026-12-03 00:58` **Écrans industriels filmés sur une vraie ENGO 3.** Les quatre démos (alarme machine, chariot avec SANS SIGNAL, consignation, messages du site) ont tourné sur une ENGO 3 Photochromic via le lien téléphone et ont été filmées à travers le verre ; les double taps venaient du PC, le porteur tenait la caméra. [Preuve](docs/evidence/engo3-industrial-03dec.md) · [vidéos](https://github.com/toskaman/openbridge-industrial-hud/tree/main/docs/media/real)
- `2026-12-02 23:40` **Écrans industriels sur les lunettes ENGO.** Alarmes machine acquittées d'un double tap, chariots en approche (avec SANS SIGNAL quand une balise se tait) et procédures de consignation suivies pas à pas avec un rapport horodaté. Les systèmes du site envoient de courts messages JSON en MQTT, par webhook HTTP ou en Modbus TCP ; chaque réponse leur revient. Montré dans l'émulateur HUD Studio, pas encore filmé sur la vraie paire. `openbridge glasses run --site`. [Guide](docs/INDUSTRIAL_HUD.md) · [kit de démo et vidéos](https://github.com/toskaman/openbridge-industrial-hud)
- `2026-12-02 19:40` **Nouvelle page « Essayer ».** La [simulation dans le navigateur](https://toskaman.github.io/openbridge/try.html?lang=fr) explique maintenant ce que fait OpenBridge, propose une visite guidée, allume chaque étape (demander, planifier, approuver, agir, vérifier) au moment où elle se produit, et ajoute des appareils animés, des scénarios de sécurité à lancer en un clic, une comparaison simulation / réel et une FAQ. Toujours sans réseau ni traceur.
- `2026-12-02 17:15` **Page d'installation pour les nouveaux appareils.** Ouvrez une seule adresse sur un nouveau portable, PC, Raspberry Pi ou appareil Android : OpenBridge le reconnaît grâce à son navigateur (Windows 64 bits, ARM64, XP/7, Linux, Android) et propose le bon agent ou le Companion. Rien à taper : acceptez l'ordinateur sur votre PC OpenBridge (le même code s'affiche des deux côtés) et l'agent se connecte tout seul. Les appareils découverts sans client la proposent en premier, et un appareil qui ouvre la page apparaît dans Connecter un appareil. `openbridge install-page`. [Guide](docs/INSTALL_PAGE.md)
- `2026-12-02 15:15` **Nouveau partenaire matériel : Sawatell.** Sawatell (Poitiers), spécialiste de la domotique, de la sécurité connectée et de l'IoT, nous envoie un Shelly H&T Gen3 (température et humidité en Wi-Fi), un SONOFF SNZB-02LD (sonde de température Zigbee étanche) et un SONOFF SNZB-06P (capteur de présence Zigbee) pour le banc de test. [Page partenaire](docs/partners/SAWATELL.md)
- `2026-12-02 13:50` **Nouvelle version du film :** le film OpenBridge de 3 minutes sur YouTube pointe maintenant vers [la dernière version](https://youtu.be/EU9ymzJjFwE).
- `2026-12-02 12:35` **Logo SSK Technology :** le logo officiel de SSK (transparent) apparaît dans la bande des partenaires, la bannière partenaire et sur le site. [Page partenaire](docs/partners/SSK.md)
- `2026-12-02 12:10` **Nouveau partenaire matériel : SSK Technology.** SSK, spécialiste du stockage depuis plus de 24 ans, nous envoie une station d'accueil NVMe/SATA pour le banc de test : les disques des modèles d'IA locaux, des jeux de données et des images de test. [Page partenaire](docs/partners/SSK.md)
- `2026-12-02 01:20` **Refonte premium des widgets d'accueil.** Les widgets Tableau de bord et Lunettes adoptent des cartes en verre sombre, des pastilles de statut en en-tête, des points d'état colorés sur les lignes d'appareils et des boutons d'action affinés. Companion 0.36.0.
- `2026-12-02 00:35` **Luminosité auto des lunettes et connexion propre :** désactivez le capteur de lumière ambiante dans le noir pour un contrôle manuel complet via le curseur ; la connexion efface désormais la bannière persistante sur les verres et applique aussitôt votre luminosité enregistrée. Companion 0.35.0.
- `2026-12-02 00:05` **Correction des scans Bluetooth du relais en Wi-Fi :** les scans du PC vers le relais n'échouent plus avec une erreur « replay » trompeuse ; chaque scan dispose désormais d'un délai couvrant toute sa durée sur chaque URL, tandis que les opérations courtes conservent le basculement rapide.
- `2026-12-01 22:15` **Réglage de maintien éveillé du relais dans les Paramètres :** choisissez de maintenir les verrous CPU et Wi-Fi pour garder le relais joignable écran éteint, ou de les désactiver pour économiser la batterie ; appliqué immédiatement pendant le service. Companion 0.34.0.
- `2026-12-01 21:58` **Le Companion affiche ses points de connexion joignables :** la page Appareils affiche désormais une ligne Lien (adresse Wi-Fi, USB-ADB ou réseau local) et l'état mDNS ; le relais remonte aussi ses points de transport au PC pour la bascule. Companion 0.33.0.
- `2026-12-01 21:55` **Fonctionnement complet du Companion en arrière-plan :** le relais, la télécommande des lunettes, les capteurs et le mot-clé vocal survivent désormais à l'écran éteint, au mode Doze et au redémarrage (les services activés sont restaurés automatiquement) ; verrous CPU et Wi-Fi maintenus pendant le service, avec invite d'exemption d'optimisation de la batterie. Companion 0.32.0.
- `2026-11-30 12:57` **Un README plus simple :** ce que fait OpenBridge en quelques phrases, depuis le bureau où il est testé, quand Home Assistant suffit, et ce qui tourne sur du vrai matériel. Moins de jargon, plus de slogan.
- `2026-11-30 12:35` **Nouveau partenaire matériel : ChinaPC.** Un mini-PC W6 avec une clé Sonoff ZBDongle-E arrive, pour tester Home Assistant avec ZHA, puis Zigbee2MQTT, une coupure de courant, et OpenBridge par-dessus ; `python -m dev.w6_eval` mesure chaque phase, avec des bilans à J14 et J30. Rien de mesuré pour l'instant. [ChinaPC](docs/partners/CHINAPC.md)
- `2026-11-30 01:20` **Une page d'accueil plus claire :** une phrase simple sur ce que fait OpenBridge, qui le construit et sur quels appareils, et « Essayer en 2 minutes » juste après le film. Crédits des partenaires inchangés.
- `2026-11-30 00:54` **OpenBridge passe en open source (GNU AGPL-3.0) :** utilisez-le, modifiez-le et partagez-le librement, entreprises comprises ; une licence commerciale reste possible pour les produits fermés, et la licence d'évaluation de 90 jours n'est plus nécessaire. [Licences](docs/LICENSING.md)
- `2026-11-29 01:35` **Appairer le Companion avec un QR code :** le PC affiche un QR code, le téléphone le scanne et il est appairé, rien à saisir (les TV et montres saisissent le code affiché dessous) ; même sécurité CPace, valable 2 minutes et une seule fois. Companion 0.17.0.
- `2026-11-29 01:16` **Banc matériel chaque nuit :** `python -m dev.nightly_bench` appuie chaque nuit sur un vrai contrôle du Companion sur le téléphone de test (tâche planifiée Windows) et garde le résultat dans `artifacts/bench/` ; les textes de fiche pour le Companion sont prêts dans `fastlane/metadata`.
- `2026-11-29 01:06` **L'interface du PC parle français :** appuyez sur **FR** en haut (ou utilisez un navigateur réglé en français) et l'accueil, les appareils, les contrôles personnalisés, l'assistant et les pages du Companion passent en français ; un test empêche qu'un nouveau texte arrive sans traduction. [Docs](docs/README.md)
- `2026-11-28 19:57` **Profils d'appareils à écrire vous-même, nouveautés dans l'app, versions signées du Companion :** ce que propose « Générer depuis mes appareils » vient maintenant de petits fichiers JSON (ajoutez-en un pour votre modèle, sans code), la page d'accueil du PC affiche ces nouveautés, le Companion dit ce qui est nouveau après une mise à jour, et un workflow publie l'APK signé. [Profils d'appareils](docs/DEVICE_PROFILES.md)
- `2026-11-28 19:48` **Nommez vos appareils, puis dites-le :** renommez n'importe quel appareil (« PC1 », « Port USB lampe », « Télé du salon »), ajoutez d'autres noms, puis tapez ou dites « démarre le PC1 » ou « allume le port USB lampe » sur le PC ou un Companion ; les nombres en lettres, les lettres épelées et les petites erreurs de la dictée sont compris, le Wake-on-LAN démarre les PC nommés, et les ordres venant du téléphone ne s'exécutent que pour les appareils que vous autorisez. [Guide](docs/DEVICE_NAMES.md)
- `2026-11-28 18:34` **Prêt tout de suite, et testable chaque nuit :** après la découverte, OpenBridge mesure seul ce que chaque appareil Android sait faire (un téléphone obtient son curseur de volume), l'accueil propose l'étape suivante (créer votre écran, mettre à jour le Companion), quatre tutoriels courts avec de vraies captures, et un banc qui appuie sur les boutons d'un vrai téléphone et vérifie le résultat. [Tutoriels](docs/tutorials/README.md)
- `2026-11-28 18:17` **Mettre à jour le Companion depuis le PC :** le Companion 0.16.0 indique sa version, le PC signale quand un écran est en retard, et **Mettre à jour** dans la page Contrôles installe la nouvelle app par USB ou débogage Wi-Fi, en gardant l'appairage et vos écrans. [Guide du Companion](docs/ANDROID_COMPANION.md#0160-28-november-2026)
- `2026-11-28 18:15` **Messages clairs, moins d'appuis perdus :** le Companion dit ce qui ne va pas en mots simples et dans sa langue (français ou anglais), un appareil inactif depuis une minute est revérifié au lieu d'être refusé, un curseur de volume mesure la plage de volume tout seul, un téléphone appairé n'apparaît plus en double, et `openbridge serve` charge vos appairages comme `python -m src.server`. [Dépannage](docs/TROUBLESHOOTING.md#what-the-companion-screen-says-after-a-press)
- `2026-11-28 17:18` **Écrans personnalisés testés sur un vrai téléphone :** sur un Blackview BV9300 Pro, la nouvelle mise en page, les boutons, l'étape de confirmation et la modification sur l'écran (déplacer, ajouter sur l'onglet affiché, retirer) ont fonctionné de bout en bout ; ce test a aussi corrigé un Companion mis à jour traité comme ancien tant qu'il n'était pas réappairé. [Preuves](docs/evidence/companion-layout-v3-28nov.md)
- `2026-11-28 16:17` **Écrans personnalisés sur téléphones, TV et montres :** le Companion affiche maintenant votre mise en page (onglets, sections, colonnes, icônes, couleurs, interrupteurs, curseurs, thème) et a son propre mode **Modifier** : déplacer, restyler, retirer ou ajouter des contrôles directement sur l'écran, enregistré sur le PC. [Guide](docs/CUSTOM_CONTROLS.md#on-the-companion)
- `2026-11-28 15:59` **Vos propres écrans Companion :** les contrôles personnalisés ont maintenant des pages (onglets), des sections par appareil, des icônes, des couleurs, des interrupteurs, des curseurs et un thème, un bouton « Générer depuis mes appareils », et chaque écran est un fichier JSON lisible que l'on peut éditer (rechargement en direct, JSON Schema). [Guide](docs/CUSTOM_CONTROLS.md)
- `2026-11-27 15:55` **Le réglage manuel gagne enfin :** sur la vraie ENGO 3 ([ENGO](https://www.engoeyewear.com) / [ActiveLook by Microoled](https://www.activelook.net)), le capteur de lumière auto écrasait visiblement tout niveau manuel ; régler la luminosité coupe donc l'auto d'abord (bouton ALS pour le réactiver).
- `2026-11-27 15:30` **Les réponses Oracle arrivent de nouveau dans les lunettes :** l'envoi d'une carte réponse vers l'ENGO 3 ([ENGO](https://www.engoeyewear.com) / [ActiveLook by Microoled](https://www.activelook.net)) plantait sur un appel à une fonction d'envoi qui n'a jamais existé ; il passe maintenant par l'envoi normal, prouvé en direct sur le vrai matériel avec une carte affichée et confirmée dans les lunettes.
- `2026-11-27 14:15` **Fiabilité et nettoyage :** un abonnement MQTT refusé lève une erreur au lieu de rester bloqué, la découverte ignore les appareils périmés, la boucle micro ne bloque plus l'audio et signale les erreurs, et l'écran EXPECTANT des secouristes ([ENGO](https://www.engoeyewear.com) / [ActiveLook by Microoled](https://www.activelook.net)) s'affiche au lieu de planter ; plus des noms locaux insensibles à la casse et un grand nettoyage des imports inutilisés.
- `2026-11-27 13:45` **Modèle IA verrouillé pour chaque classe d'appareils :** une matrice de 73 tests verrouille le modèle de commandes officiel, les intentions vocales, l'ancrage de découverte et l'Oracle pour chaque classe d'appareils, et corrige le modèle à qui l'on disait que les skills téléphone/PC/lunettes marchaient partout (contrôles [ENGO](https://www.engoeyewear.com) / [ActiveLook by Microoled](https://www.activelook.net) inclus) ; les calculs anglais dictés comme « 12 divided by 4 » répondent instantanément. [Matrice](tests/unit/test_ai_device_matrix.py)
- `2026-11-27 12:30` **Contrôles complets ENGO 3 sur montre Wear OS ([ENGO](https://www.engoeyewear.com) × [ActiveLook by Microoled](https://www.activelook.net)) :** affichez à la volée (texte, voix ou options) tous les contrôles ENGO 3 sur une montre Wear OS (navigation, 9 écrans HUD, écran ON/OFF, luminosité, ALS, tap/gestes, rotation 180°, recalage optique, confidentialité et messages) ; les menus restent masqués si aucune montre n'est détectée. [Lunettes](docs/GLASSES.md) · [Page partenaire](docs/partners/ENGO.md)
- `2026-11-27 01:00` **OpenBridge Companion 0.15 : page lunettes, capteurs du téléphone, mode autonome et IA sur le téléphone :** une copie en direct de ce qu'affichent les lunettes, les touches de volume comme télécommande, des tuiles et un widget ; des cartes par appareil ; six modules que les lunettes suivent ; des profils (maison, vélo, bureau) ; le GPS et les capteurs sport du téléphone pour les écrans sport ; un Oracle visuel ; le téléphone pilote seul les lunettes quand le PC est absent ; et un petit modèle, la dictée et un modèle de commandes entraîné sur le PC, qui tournent sur le téléphone sans réseau. [Companion](docs/ANDROID_COMPANION.md#0150-27-november-2026)
- `2026-11-26 20:30` **Latence du tap ENGO 3 attribuée au firmware :** les ~2 s avant qu'un double tap soit pris en compte, et les taps supplémentaires ignorés, viennent de la détection de tap des lunettes, pas d'OpenBridge (notre chaîne fait moins de 100 ms). Documenté, avec une demande firmware concrète, dans les [suggestions pour ENGO](docs/partners/engo/ENGO_FEATURE_REQUESTS.md).
- `2026-11-26 18:50` **Tous les écrans des lunettes redessinés pour la vraie ENGO 3 :** messages, TV, sport, navigation, réglages et écran vocal tiennent dans l'écran avec ses vraies tailles de police ; les anciens écrans de démonstration ENGO s'affichent aussi à l'endroit et en couleur, et l'émulateur ne les dessine plus à l'envers. Ce qu'on aimerait d'ENGO ensuite est dans un [fichier de suggestions](docs/partners/engo/ENGO_FEATURE_REQUESTS.md). [Lunettes](docs/GLASSES.md)
- `2026-11-26 16:10` **L'Oracle devient un module optionnel par Companion :** activez-le ou retirez-le depuis le PC (Contrôles > Modules, ou `openbridge glasses module oracle on|off`) ou en disant « active / retire l'Oracle » sur le téléphone. [Lunettes](docs/GLASSES.md)
- `2026-11-26 15:45` **Lunettes ENGO 3 pilotées via le téléphone :** un PC sans Bluetooth utilise celui du téléphone ; posez une question à l'Oracle à voix haute sur le téléphone, la réponse s'affiche dans les lunettes, en couleur. [Lunettes](docs/GLASSES.md)
- `2026-11-25 23:58` **Partenaires visibles dans les logs & la CI GitHub :** les noms des entreprises partenaires (ENGO, ActiveLook by Microoled, Heltec Automation, Elecrow, AirGradient) sont journalisés explicitement à chaque exécution CI et imposés dans `AGENTS.md`.
- `2026-11-25 16:15` **Oracle vocal pour ENGO 3 et multi-micros :** calcul local instantané, recherche web en cache avec préchargement, LLM local en VRAM, relais Android/Wear OS en long-polling (`Oracle ENGO`) et connecteur micro universel (`mic_oracle`) affichés sur le HUD ENGO 3.
- `2026-11-25 13:20` **AirGradient devient partenaire matériel :** un capteur AirGradient ONE (I-9PSL) apporte la qualité de l'air à OpenBridge, lue via son API locale. [Page partenaire](docs/partners/AIRGRADIENT.md)
- `2026-11-25 12:50` **Boutons sur mesure :** créez vos propres boutons pour votre TV, montre ou téléphone, enregistrez-les en profils et changez en un clic. [Guide](docs/CUSTOM_CONTROLS.md)
- `2026-11-25 00:55` Section **Nouveautés** en tête de page : chaque mise à jour, avec date et heure.
- `2026-11-24 20:03` **Elecrow devient partenaire matériel :** CrowPanel Advance 4,3" (ESP32-S3) et ESP32-H2 pour Matter / Thread. Les engagements envers les partenaires sont vérifiés en CI.
- `2026-11-24 16:28` **Nouveau README :** plus court, chiffres de preuve en haut, français dans [README.fr.md](README.fr.md).
- `2026-11-24 15:07` **Heltec Automation devient partenaire matériel :** une carte WiFi LoRa 32 V4 fait passer l'agent ESP32 de QEMU au vrai matériel.
- `2026-11-24 14:38` **Adaptateur vocal partenaire mesuré :** 98,6 % des demandes d'une marque comprises (45,1 % avant), sans perte ailleurs. [Résultats](docs/PARTNER_VOICE_MODEL.md)
- `2026-11-24 13:48` **Testé sur l'émulateur du casque PICO OS 6 :** appairage, aller-retour signé, relais révoqué refusé. [Guide](docs/PICO_EMULATOR.md)
- `2026-11-24 12:44` **Le modèle vocal v4 d'OpenBridge devient officiel**, entraîné aussi sur les tâches ménagères. [Entraînement](docs/AI_TRAINING.md)
- `2026-11-23 20:27` **Lunettes ENGO :** vues sport et navigation, français / anglais.
- `2026-11-23 19:10` **Hub des lunettes ENGO :** messages, TV, aspirateur et voix dans votre champ de vision. [Lunettes](docs/GLASSES.md)
- `2026-11-23 14:48` **Demande quand il hésite :** le modèle vocal vous pose la question au lieu de deviner.
- `2026-11-23 13:55` **Version 0.5.0 et offre partenaire :** licence d'évaluation gratuite de 90 jours, intégration d'un appareil depuis son OpenAPI. [Offres](docs/partners/PLANS.md)

</details>

<!-- whatsnew:end -->

<sub>Heures de Paris. Historique complet : [CHANGELOG](CHANGELOG.md).</sub>

---

## En action

<sub>Filmé au téléphone devant les vrais appareils, fin octobre et début novembre 2026.</sub>

<table>
  <tr>
    <td align="center" width="33%">
      <img src="docs/assets/readme/demo-tv-vacuum.webp" width="260" alt="Dire « démarre l'aspirateur » à la TV démarre l'aspirateur robot"><br>
      <b>On parle à la TV, l'aspirateur démarre</b><br>
      <sub>La TV n'avait aucun bouton pour l'aspirateur avant.</sub>
    </td>
    <td align="center" width="33%">
      <img src="docs/assets/readme/demo-watch-creates-tv-controls.webp" width="260" alt="Demander à la montre des boutons de volume pour la TV, puis les utiliser"><br>
      <b>La montre comme télécommande de la TV</b><br>
      <sub>Je demande des boutons de volume, puis je m'en sers.</sub>
    </td>
    <td align="center" width="33%">
      <img src="docs/assets/readme/demo-refused.webp" width="260" alt="OpenBridge refuse une action car l'état de l'appareil n'est pas à jour"><br>
      <b>Un refus</b><br>
      <sub>Il n'a pas pu confirmer l'état de l'aspirateur, donc il n'a rien fait et a dit pourquoi.</sub>
    </td>
  </tr>
</table>

<p align="center">
  <a href="https://youtu.be/TZaxCcRmrLQ" title="Voir la démo sur YouTube"><img src="docs/assets/readme/demo-poster.jpg" width="70%" alt="Démo : je parle à la TV, ou à la montre, et l'aspirateur robot démarre"></a>
  <br><sub><a href="https://youtu.be/TZaxCcRmrLQ">Voir la démo complète</a> (3 min, YouTube, en anglais), filmée au téléphone sur les vrais appareils.</sub>
</p>

## Comment ça marche

1. OpenBridge cherche les appareils de votre réseau, et ceux en Bluetooth à travers un téléphone ou une TV, et note ce que chacun accepte.
2. Vous demandez quelque chose, à l'écrit ou à la voix, depuis le PC, un téléphone, la TV ou une montre.
3. Il propose le changement ou les nouveaux boutons, et attend votre accord.
4. Il envoie la commande, relit l'appareil pour vérifier le résultat et, pour un changement de réglage, garde de quoi l'annuler.

Plus de détails (en anglais) : [pourquoi OpenBridge, et ce qui existe déjà](docs/WHY_OPENBRIDGE.md).

<p align="center">
  <img src="docs/assets/readme/interop-demo.svg" alt="Animation : une montre, une tablette, un PC portable, un téléphone, un frigo, un casque VR et des lunettes connectées gagnent de nouvelles fonctions et pilotent des lampes, une machine à café, une prise et un aspirateur robot" width="100%">
  <br><sub><i>Certaines scènes sont des concepts. Ce qui est vérifié sur du vrai matériel est listé dans <a href="#prouvé-sur-du-vrai-matériel">Prouvé sur du vrai matériel</a>.</i></sub>
</p>

## Prouvé sur du vrai matériel

| Appareil | Ce qu'OpenBridge en fait | Testé sur |
|---|---|---|
| TV Android | Panneaux de commande créés à la demande, requêtes vocales, volume | le vrai appareil |
| Samsung Galaxy Watch7 | Requêtes vocales, boutons ajoutés et retirés en direct | le vrai appareil |
| Téléphones Android (Xiaomi, Blackview) | Application compagnon, appairage, relais Bluetooth | les vrais appareils |
| Aspirateur robot Tuya | Démarrer, pause, retour à la base, avec vérification de son état ensuite | le vrai appareil |
| Freebox Delta | Liste des appareils du réseau (lecture seule) | le vrai appareil |
| PC Windows | Agent à distance ; chaque tâche demande votre accord | les vrais appareils |
| Lunettes ENGO 3 | Menus et messages dans les lunettes, via le téléphone | le vrai appareil |
| Windows XP, Windows 7, Linux | Petit agent | machines virtuelles |
| ESP32, Pixel 6, PICO OS 6 | Agent natif et application compagnon | émulateurs officiels |
| Elecrow CrowPanel Advance 4.3 | Panneau tactile, actions hub en direct (2 runs jour 1 vérifiés ; run jour 2 badge + ESP32-H2 à faire) | le vrai appareil ([preuve](docs/evidence/elecrow-crowpanel-43-04dec.md)) |
| AirGradient ONE (I-9PSL) | Qualité de l'air pour des alertes et des automatisations, via son API locale | intégration en cours |
| ChinaPC W6 avec un kit Zigbee | Hôte Home Assistant avec un capteur d'ouverture et une prise connectée | matériel en route |

Chaque résultat a sa fiche dans le [registre des preuves](docs/DEVICE_EVIDENCE.json). Le registre contient actuellement **49 entrées vérifiées** : **39 sur du vrai matériel**, **7 dans des machines virtuelles avec OS invité complet** et **3 sur des émulateurs officiels de plateforme**. Les tests sur émulateur sont signalés comme tels et ne comptent pas comme preuve sur matériel. Voir aussi les [limites connues](docs/KNOWN_LIMITATIONS.md).

## Partenaires matériel

<p align="center">
  <a href="https://www.engoeyewear.com"><img src="docs/assets/readme/partner-engo.svg" width="100%" alt="Official hardware partner: ENGO smart glasses, powered by ActiveLook by Microoled"></a>
</p>

<p align="center">
  <a href="https://heltec.cn/"><img src="docs/assets/readme/partner-heltec.svg" width="100%" alt="Official hardware partner: Heltec Automation, WiFi LoRa 32 V4 development board"></a>
</p>

<p align="center">
  <a href="https://www.elecrow.com"><img src="docs/assets/readme/partner-elecrow.svg" width="100%" alt="Official hardware partner: Elecrow, CrowPanel Advance 4.3-inch (ESP32-S3) and ESP32-H2 module"></a>
</p>

<p align="center">
  <a href="https://www.airgradient.com"><img src="docs/assets/readme/partner-airgradient.svg" width="100%" alt="Official hardware partner: AirGradient, AirGradient ONE Indoor Monitor I-9PSL kit"></a>
</p>

<p align="center">
  <a href="https://szboxking.com"><img src="docs/assets/readme/partner-chinapc.svg" width="100%" alt="Official hardware partner: ChinaPC, W6 mini PC (Celeron N3450) with a Sonoff ZBDongle-E for Home Assistant and Zigbee"></a>
</p>

<p align="center">
  <a href="https://www.ssk.cn/"><img src="docs/assets/readme/partner-ssk.svg" width="100%" alt="Official hardware partner: SSK Technology, SSK DK204 NVMe/SATA docking station for the OpenBridge test bench"></a>
</p>

<p align="center">
  <a href="https://sawatell.shop/"><img src="docs/assets/readme/partner-sawatell.svg" width="100%" alt="Official hardware partner: Sawatell, Shelly H&amp;T Gen3, SONOFF SNZB-02LD and SNZB-06P sensors for the OpenBridge test bench"></a>
</p>

<p align="center">
  <a href="https://www.lattepanda.com/"><img src="docs/assets/readme/partner-lattepanda.svg" width="100%" alt="Official hardware partner: LattePanda by DFRobot, LattePanda 3 Delta x86 single-board computer for the OpenBridge test bench"></a>
</p>

<p align="center">
  <a href="https://www.kalea-informatique.com/"><img src="docs/assets/readme/partner-kalea.svg" width="100%" alt="Official hardware partner: Kalea Informatique, 7-port USB hub with an on/off button per port for the OpenBridge test bench"></a>
</p>

<p align="center"><a href="docs/partners/HARDWARE_PARTNERS.md">En savoir plus sur nos partenaires →</a></p>

## Remerciements

Merci à Simon Peyton Jones pour son soutien à OpenBridge. Pour un projet mené par une seule personne, ça compte beaucoup.

<a id="for-device-makers"></a>
## Pour les fabricants

Si vous fabriquez des appareils connectés et voulez qu'ils fonctionnent avec OpenBridge, je peux écrire l'intégration, un émulateur de votre appareil et des tests lancés à chaque version. En échange, je demande du matériel à garder et un contact technique. Plus de détails dans le [programme partenaire](docs/partners/README.md) (en anglais), ou écrivez à [info@lepcpro.fr](mailto:info@lepcpro.fr?subject=OpenBridge%3A%20Hardware%20partnership).

## À propos

Je suis développeur indépendant (AMD ROCm Certified Associate) et je travaille seul sur OpenBridge. Mes autres projets sont sur [mon profil GitHub](https://github.com/toskaman). Contact : [info@lepcpro.fr](mailto:info@lepcpro.fr?subject=OpenBridge).

---

<sub>« OpenBridge » est un nom provisoire ; le projet sera renommé plus tard. Licence : open source sous [GNU AGPL-3.0](LICENSE). Le kit d'intégration est sous [Apache 2.0](LICENSES/Apache-2.0.txt). Les entreprises qui ne peuvent pas suivre l'AGPL peuvent obtenir une [licence commerciale](docs/partners/PARTNER_LICENSE.md#version-française). [Licences](docs/LICENSING.md) · [Composants tiers](THIRD_PARTY.md) · [Journal des changements](CHANGELOG.md) · [Anciennes versions du README](docs/archive/README_HISTORY.md)</sub>
