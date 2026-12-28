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

<p align="center"><sub><a href="README.md">Read in English</a> · <a href="https://toskaman.github.io/openbridge/">Site web</a> · <a href="docs/START_HERE.fr.md">Commencez ici (5 min)</a> · <a href="#démarrage-rapide">Démarrage rapide</a> · <a href="docs/README.fr.md">Toute la documentation</a></sub></p>

<p align="center"><sub>Version actuelle : cœur v0.8.0 · Companion Android 0.42.0 · <a href="docs/partners/PLANS.md">Licence commerciale et partenariats matériel</a> · <a href="mailto:info@lepcpro.fr?subject=OpenBridge%3A%20Licence%20commerciale">info@lepcpro.fr</a></sub></p>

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
  <a href="https://youtu.be/HESx2HJ7bas" title="Voir le film OpenBridge sur YouTube"><img src="docs/assets/readme/film-poster.jpg" width="100%" alt="Voir le film OpenBridge (3 min) sur YouTube"></a>
  <br><sub><b><a href="https://youtu.be/HESx2HJ7bas">Voir le film</a></b> (3 min, YouTube, en anglais)</sub>
</p>

## Nouveautés

<!-- whatsnew:start (nouveautés d'abord, « AAAA-MM-JJ HH:MM » heure de Paris ; mettre à jour à CHAQUE changement, voir AGENTS.md) -->

- `2026-12-28 22:35` **OpenBridge 0.8.0 préparée :** la version passe de 0.7.0 à 0.8.0 avec tout ce qui a été intégré depuis le 13 décembre, et le Companion Android passe à 0.42.0.
- `2026-12-28 22:34` **La commande d’installation Linux et macOS refonctionne :** elle demandait un fichier qu’aucune version ne contenait ; les prochaines versions le publient, la commande le vérifie, et désinstaller ne touche jamais à vos données.
- `2026-12-28 22:33` **`pip install .` donne l’application complète :** un tiers des routes de lecture et `openbridge backup` échouaient une fois installés ; chaque commande, page et route est maintenant vérifiée depuis une installation propre.
- `2026-12-28 22:40` **Automatisation ChinaPC W6 plus sûre et sécurité locale renforcée :** la lumière du couloir s'éteint après un arrêt ou une coupure de courant, un dongle Zigbee débranché est détecté, les installateurs gardent un `mosquitto.conf` existant, et le port de mise à jour du téléphone ne s'ouvre que pour un téléphone appairé.
- `2026-12-28 22:50` **Les pages partenaires disent où en est vraiment chaque appareil :** le README, le site et chaque page partenaire concordent désormais, en anglais et en français, sur ce qui est reçu, testé, pas encore exécuté ou en attente d'arrivée.
- `2026-12-28 22:45` **Une seule langue à la fois dans l'interface PC :** l'assistant de connexion (Tuya, Home Assistant, pont Windows) est en anglais quand l'interface est en anglais, Créer, Explorer, Automatisations, Réglages, Relecture et Diagnostics sont maintenant en français quand elle est en français, et les automatisations suggérées affichent leur description au lieu de « [object Object] ».
- `2026-12-25 01:33` **Remise au vert CI : démarrage serveur non bloquant, races & runners macOS :** déplacement de la découverte et des warmups/serveur APK hors du thread principal avant `serve_forever()` dans `src/server.py` (corrige les `TimeoutError` / `no UI in 60s` macOS), démarrage du keeper WindowsBridge dans `_auth_lock` (`src/adapters/windows_bridge.py`, corrige `test_keeper_stops_on_close`), attente de `bridge/state` et `bridge/info` avec marge `5.0s` dans `dev/w6_eval.py` (corrige `test_slow_retained_delivery_still_reads_bridge`), fichier log temporaire + `PYTHONUNBUFFERED=1` + `ProxyHandler({})` + timeout `5s` + dump d'erreur dans `scripts/verify/clean_install_check.py`, et rééquilibrage `install.yml` + `browser-macos` vers `macos-15-intel`.
- `2026-12-25 00:40` **Correctif du scan de secrets cleanroom release-pack :** `tests/runtime/test_api_v2_secret_redact.py` assemble désormais dynamiquement ses chaînes de secrets synthétiques de test, débloquant `cleanroom.yml` / `scripts/release_pack.py app` sans affaiblir les règles du scanner.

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
    <td width="33%" align="center"><a href="https://retrogear.gg/?ref=openbridge-github"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/partners/retrogear-white.svg"><img src="docs/assets/partners/retrogear-black.svg" width="180" alt="RetroGear"></picture></a></td>
    <td width="33%" align="center"><a href="https://thermoceram.fr/"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/partners/thermoceram-white.png"><img src="docs/assets/partners/thermoceram-black.png" width="180" alt="ThermoCeram"></picture></a></td>
    <td width="33%" align="center"><a href="https://elmicro.com/"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/partners/elmicro-white.svg"><img src="docs/assets/partners/elmicro-black.svg" width="180" alt="ELMICRO Computer - LAWICEL CANUSB"></picture></a></td>
  </tr>
  <tr>
    <td width="33%" align="center"><a href="https://www.magedok.com/"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/partners/magedok-white.png"><img src="docs/assets/partners/magedok-black.png" width="180" alt="Magedok"></picture></a></td>
    <td></td>
    <td></td>
  </tr>
  <tr>
    <td colspan="3" align="center"><sub><a href="https://www.engoeyewear.com">ENGO</a> × <a href="https://www.activelook.net">ActiveLook</a> · <a href="https://heltec.cn/">Heltec</a> <a href="https://heltec.org/project/wifi-lora-32-v4/">WiFi LoRa 32 V4</a> · <a href="https://www.elecrow.com">Elecrow</a> <a href="https://www.elecrow.com/crowpanel-advance-4-3-hmi-esp32-800x480-ai-display-ips-touch-artificial-intelligent-screen.html">CrowPanel Advance 4,3 pouces</a> + ESP32-H2 · <a href="https://www.airgradient.com">AirGradient</a> <a href="https://www.airgradient.com/shop/#!/AirGradient-ONE-Indoor-Monitor-I-9PSL-Kit/p/594725501">ONE I-9PSL</a> · <a href="https://szboxking.com">ChinaPC</a> W6 + kit Zigbee (<a href="docs/partners/CHINAPC.fr.md">en service sous Windows 10</a>) · <a href="https://www.ssk.cn/">SSK</a> DK204 · <a href="https://sawatell.shop/">Sawatell</a> Shelly H&amp;T Gen3 · <a href="https://www.kalea-informatique.com/">Kalea Informatique</a> hub USB 7 ports · <a href="https://retrogear.gg/?ref=openbridge-github">RetroGear</a> consoles portables d'émulation (<a href="docs/partners/RETROGEAR.fr.md">Anbernic, en attente d'arrivée</a>) · <a href="https://thermoceram.fr/">ThermoCeram</a> radiateur connecté à inertie sèche (<a href="docs/partners/THERMOCERAM.fr.md">reçu, pas encore testé</a>) · <a href="https://elmicro.com/">ELMICRO</a> <a href="https://www.canusb.com/">LAWICEL CANUSB</a> (<a href="docs/partners/ELMICRO.fr.md">en attente d'arrivée</a>) · <a href="https://www.magedok.com/">Magedok</a> moniteur industriel 16 pouces 2K (<a href="docs/partners/MAGEDOK.fr.md">sur le banc</a>) · <a href="https://esphome.io">ESPHome</a> protocole lumière locale (<a href="docs/partners/esphome_light/README.md">panneaux CrowPanel &amp; lumières ESPHome</a>)</sub></td>
  </tr>
</table>
<!-- partners:end -->

<p align="center"><sub><a href="docs/partners/HARDWARE_PARTNERS.fr.md">En savoir plus sur nos partenaires →</a></sub></p>

## Démarrage rapide

Trois façons de le lancer. Choisissez la vôtre.

<a id="essayer-en-2-minutes-sans-matériel"></a>

<!-- install-facts:start -->

| Parcours | Python | Modèle entraîné OpenBridge |
|---|---|---|
| **Simulation** — [ouvrir dans le navigateur](https://toskaman.github.io/openbridge/try.html) · rien à installer, aucun appareil, aucun modèle | — | — |
| **Édition démo** — [une commande](#édition-démo-une-commande), zip Windows ou Docker | Windows : 3.14 inclus · Linux/macOS : 3.12+ · Docker : 3.14 | **Non** — modèles publics uniquement |
| **Édition complète** — [depuis les sources](#édition-complète-depuis-les-sources) : `git clone`, puis `python -m src.server` | 3.12+ · bibliothèque standard uniquement | **Oui, si installé (non fourni)** |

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

OpenBridge s’ouvre alors tout seul dans votre navigateur. Sinon, ouvrez manuellement http://127.0.0.1:18765, ou lancez *OpenBridge* depuis le menu Démarrer. Vous pouvez aussi [télécharger le zip Windows](https://github.com/toskaman/openbridge/releases/latest/download/OpenBridge-Windows-x64.zip) (environ 18 Mo, Python inclus), le décompresser et double-cliquer sur *Start OpenBridge*.

Si Windows SmartScreen affiche « Windows a protégé votre PC » : cliquez sur *Plus d’informations*, puis *Exécuter quand même*. L’installateur ci-dessus vérifie le SHA-256 du téléchargement avant d’exécuter quoi que ce soit.

Les téléchargements sont l'**édition démo** : modèles d'IA publics uniquement (Llama 3.2 3B si vous l'installez dans Ollama, sinon aucun modèle). Ils n'utilisent jamais le modèle entraîné d'OpenBridge.

</details>

### Édition complète (depuis les sources)

Python 3.12 ou plus récent, aucun autre paquet.

<details>
<summary><b>Voir les commandes</b> — clonage, démo hors ligne, serveur</summary>

```sh
git clone https://github.com/toskaman/openbridge.git
cd openbridge
python -m src.cli demo      # démo hors ligne, sans appareil
python -m src.server        # puis ouvrir http://127.0.0.1:18765
```

L'édition complète utilise `openbridge-intent` en premier lorsqu'il est installé ; sinon le modèle public Llama 3.2 3B ou l'analyseur déterministe. `python -m pip install .` (ou `python -m pip install -e .` en mode éditable) installe les commandes `openbridge` et `openbridge-server`.

</details>

**Éditions (`src/runtime/edition.py`) :** OpenBridge définit 6 paliers — `demo` (téléchargements publics, modèles publics uniquement), `full` / `community` (parcours open source depuis les sources, toutes les capacités locales dont le modèle de commandes OpenBridge s'il est installé), et les paliers commerciaux sous licence `pro`, `enterprise` et `oem` débloqués via des licences hors ligne signées `OB1.*` (`fleet_ota`, `cloud_relay`, `rbac`, `siem_audit`, `oem_sdk`). Voir [docs/ARCHITECTURE.fr.md#éditions](docs/ARCHITECTURE.fr.md#éditions) et les [offres commerciales](docs/partners/PLANS.fr.md).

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
<summary><b>Ouvrir la liste des appareils</b> — 13 appareils, 62 résultats vérifiés (52 sur du vrai matériel, 7 en machine virtuelle, 3 sur émulateur)</summary>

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
| [Elecrow CrowPanel Advance 4.3](docs/partners/ELECROW.fr.md) | Panneau de commande tactile, par USB et Wi-Fi (badge Verified by OpenBridge obtenu ; tests ESP32-H2 bloqués par un défaut du panneau) | le vrai appareil |
| [Heltec WiFi LoRa 32 V4](docs/partners/HELTEC.fr.md) | LoRa 868 MHz et Meshtastic EU868, par USB et Wi-Fi (badge Verified by OpenBridge obtenu le 2026-12-21) | le vrai appareil |
| Windows XP, Windows 7, Linux | Petit agent | machines virtuelles |
| ESP32, Pixel 6, PICO OS 6 | Agent natif et application compagnon | émulateurs officiels |
| AirGradient ONE | Qualité de l'air pour des alertes et des automatisations, via son API locale (vérifié sur l'appareil réel, 2026-12-10 ; MQTT réel observé le 2026-12-22, fichier de preuve en attente) | le vrai appareil |
| ChinaPC W6 avec un kit Zigbee | Serveur OpenBridge + Zigbee2MQTT sous Windows 10 avec capteurs d'ouverture/mouvement (kit complet reçu ; tests Home Assistant et prise connectée non exécutés ; rapports Jour 14/30 en cours) | intégration en cours |

<!-- device-rows:end -->

Chaque résultat a sa fiche dans le [registre des preuves](docs/DEVICE_EVIDENCE.json) : **62 entrées vérifiées** — **52 sur du vrai matériel**, **7 dans des machines virtuelles avec OS invité complet**, **3 sur des émulateurs officiels**. Les tests sur émulateur sont signalés comme tels et ne comptent jamais comme preuve sur matériel. Voir aussi les [limites connues](docs/KNOWN_LIMITATIONS.md).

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

[Commencez ici (5 min)](docs/START_HERE.fr.md) · [Démarrage rapide](docs/QUICKSTART.fr.md) · [Tutoriels (une tâche par page)](docs/tutorials/README.fr.md) · [Brancher votre propre appareil](docs/INTEGRATE_YOUR_DEVICE.fr.md) · [Contribuer](.github/CONTRIBUTING.fr.md) · [Sécurité](.github/SECURITY.fr.md) · [Confidentialité](docs/PRIVACY.fr.md) · [RGPD](docs/GDPR.fr.md) · [Index français](docs/README.fr.md) · [Index anglais](docs/README.md)

## Remerciements

- Merci à [Simon Peyton Jones](https://en.wikipedia.org/wiki/Simon_Peyton_Jones) pour son soutien à OpenBridge. Pour un projet mené par une seule personne, ça compte beaucoup.
- Merci à [TOWINIA](https://www.okpcbarcelona.com) d'avoir proposé un serveur de test hébergé pour OpenBridge. Nous avons finalement choisi une autre solution, mieux adaptée à notre façon de travailler, mais nous apprécions de voir des entreprises soutenir des projets open source.

## À propos

Je suis développeur indépendant (AMD ROCm Certified Associate) et je travaille seul sur OpenBridge. Mes autres projets sont sur [mon profil GitHub](https://github.com/toskaman). Contact : [info@lepcpro.fr](mailto:info@lepcpro.fr?subject=OpenBridge).

---

<sub>« OpenBridge » est un nom provisoire ; le projet sera renommé plus tard. Licence : open source sous [GNU AGPL-3.0](LICENSE). Le kit d'intégration est sous [Apache 2.0](LICENSES/Apache-2.0.txt). Les entreprises qui ne peuvent pas suivre l'AGPL peuvent obtenir une [licence commerciale](docs/partners/PARTNER_LICENSE.md#version-française). [Licences](docs/LICENSING.md) · [Composants tiers](docs/THIRD_PARTY.fr.md) · [Journal des changements](CHANGELOG.md) · [Anciennes versions du README](docs/archive/README_HISTORY.md)</sub>
