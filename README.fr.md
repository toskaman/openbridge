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

<!-- install-facts:start -->

| Parcours | Python | Modèle entraîné OpenBridge |
|---|---|---|
| **Simulation** — [ouvrir dans le navigateur](https://toskaman.github.io/openbridge/try.html) · rien à installer, aucun appareil, aucun modèle | — | — |
| **Édition démo** — [une commande](#édition-démo-une-commande), zip Windows ou Docker | Windows : 3.14 inclus · Linux/macOS : 3.12+ · Docker : 3.14 | **Non** — modèles publics uniquement |
| **Édition complète** — [depuis les sources](#édition-complète-depuis-les-sources) : `git clone`, puis `python -m src.server` | 3.14 · bibliothèque standard uniquement | **Oui, si installé (non fourni)** |

<!-- install-facts:end -->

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

- `2026-12-10 16:30` **Qualité de l'air : demandez avec vos mots, la réponse est simple.** La page Air quality répond à des questions comme « Quelle est la qualité de l'air ? », « Y a-t-il des particules ? » ou « Faut-il aérer ? » par bon, moyen ou mauvais en français (good, medium or bad en anglais) et ce qu'il faut faire, sans chiffres ; seule une question directe sur les seuils les donne. Français et anglais, hors ligne, 62 formulations testées, et la réponse est dite avec la même voix locale quand elle est active. [Guide](docs/AIR_QUALITY.fr.md)
- `2026-12-10 16:25` **Tableau d'installation et page Tuya local : lisibles sur tous les écrans.** La page d'accueil et les deux README comparent la simulation, l'édition démo et l'édition complète dans un seul tableau d'installation, avec la version de Python et le modèle entraîné pour chaque parcours. La page Tuya local documente les 12 points de données, deux réglages réversibles, 12 commandes typées, un vidage `status()` sûr et les limites de compatibilité ; ses tableaux et sa navigation tiennent sur téléphone, tablette et ordinateur, en français et en anglais. [Tableau d'installation](https://toskaman.github.io/openbridge/#install) · [Tuya local](https://toskaman.github.io/openbridge/tuya-local.html)
- `2026-12-10 16:20` **Alertes vocales de qualité de l'air (AirGradient ONE) : le PM2.5 et le CO2 dits à voix haute.** La page Air quality lit l'AirGradient ONE sur votre réseau et dit une phrase quand le PM2.5 dépasse 500 µg/m³ (quelqu'un vape ou fume, il faut aérer), quand le CO2 dépasse 1500 ppm (beaucoup de CO2, pas assez d'aération) et quand le CO2 atteint 1800 ppm ou plus (c'est dangereux, ouvrez tout de suite, maux de tête et confusion possibles). Français et anglais, avec une voix neuronale Piper de 63 Mo sur le PC, la voix Windows en secours et la voix du navigateur en dernier recours ; un curseur de volume et un interrupteur sur le PC et dans le Companion (0.38.0). Lecture seule : rien ne part vers un cloud. [Guide](docs/AIR_QUALITY.fr.md)
- `2026-12-10 12:40` **AirGradient ONE (`I-9PSL-DE`) : intégration locale native et preuve matérielle réelle.** Découverte mDNS `_airgradient._tcp`, adaptateur REST local `airgradient_one` (lecture seule par défaut, pseudonymisation du numéro de série, réglages opt-in réversibles + Undo, parseur MQTT hors ligne), `airgradient_one_emulator`, primitives runtime et `airgradient_bench.py` vérifiés sur le kit `I-9PSL-DE_kit` réel (`387/387` requêtes HTTP, capture UART USB-CDC passive, `led_bar_test` + Undo ; `SHT40`/`SGP41` absents du colis). [Partenaire](docs/partners/AIRGRADIENT.fr.md) · [Preuves](docs/evidence/airgradient-one-10dec.md)
- `2026-12-09 13:25` **Heltec WiFi LoRa 32 V4R8 (LoRa 868 MHz + préréglage Meshtastic)** — Vérification matérielle double USB (`COM13`) et Wi-Fi STA TCP `v5 sealed` (`X25519 + HKDF-SHA256 + XChaCha20-Poly1305`) sur la [WiFi LoRa 32 V4](https://heltec.org/project/wifi-lora-32-v4/) de [Heltec Automation](https://heltec.cn/), avec contrôle 868 MHz `SX1262` + FEM `KCT8103L`, préréglage Meshtastic EU868 LongFast (`869.525 MHz SF11 BW250`, `0x24B4`) + en-têtes OTA 16 octets, `heltec_lora_emulator`, `heltec_lora_ingest` et `TECHNICAL_FEEDBACK.md` pour la R&D Heltec (Jour 1 sur >=2 jours UTC vérifié ; RX OTA sur un 2e nœud 868 MHz en attente). [Partenaire](docs/partners/HELTEC.fr.md) · [Tutoriel](docs/tutorials/07-heltec-wifi-lora-v4.fr.md)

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
| [Aspirateur robot Tuya](docs/TUYA_LOCAL.fr.md) | Démarrer, pause, retour à la base, avec vérification de son état ensuite | le vrai appareil |
| Freebox Delta | Liste des appareils du réseau (lecture seule) | le vrai appareil |
| PC Windows | Agent à distance ; chaque tâche demande votre accord | les vrais appareils |
| Lunettes ENGO 3 | Menus et messages dans les lunettes, via le téléphone | le vrai appareil |
| Windows XP, Windows 7, Linux | Petit agent | machines virtuelles |
| ESP32, Pixel 6, PICO OS 6 | Agent natif et application compagnon | émulateurs officiels |
| Elecrow CrowPanel Advance 4.3 | Panneau tactile, actions hub en direct (2 runs jour 1 vérifiés ; run jour 2 badge + ESP32-H2 à faire) | le vrai appareil ([preuve](docs/evidence/elecrow-crowpanel-43-04dec.md)) |
| [Heltec WiFi LoRa 32 V4](https://heltec.org/project/wifi-lora-32-v4/) (V4R8) | LoRa 868 MHz (`SX1262` + FEM `KCT8103L`) + préréglage Meshtastic EU868 LongFast sur USB (`COM13`) et Wi-Fi STA TCP `v5 sealed` (Jour 1 sur >=2 jours UTC vérifié ; RX OTA sur 2e nœud 868 MHz en attente) | le vrai appareil ([partenaire](docs/partners/HELTEC.fr.md) · [tutoriel](docs/tutorials/07-heltec-wifi-lora-v4.fr.md)) |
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
