> **Français** · [English](HARDWARE_PARTNERS.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Partenaires matériel

[← Retour au README](../../README.fr.md) · [Version française](#version-française)

## ENGO × ActiveLook

<p align="center">
  <a href="https://www.engoeyewear.com"><img src="../assets/readme/partner-engo.svg" width="100%" alt="Partenaire matériel officiel : lunettes connectées ENGO, propulsées par ActiveLook by Microoled"></a>
</p>

**[ENGO](https://www.engoeyewear.com)** conçoit des lunettes connectées à affichage tête haute à Grenoble, en France, sur la plateforme **[ActiveLook](https://www.activelook.net)**, l’écran micro-OLED ultra-léger de Microoled. ENGO a envoyé à OpenBridge une paire d’ENGO 3, et OpenBridge fonctionne désormais dessus, via le Bluetooth du téléphone ([ce qui marche](ENGO.fr.md), [ce que nous aimerions qu’ENGO fasse ensuite](engo/ENGO_FEATURE_REQUESTS.md)) :

- 👀 **Un état visible d’un coup d’œil :** voyez ce que font vos appareils sans sortir votre téléphone.
- 🔔 **Des alertes qui vous trouvent :** une action refusée, un appareil hors ligne, une tâche longue terminée.
- ✅ **Des confirmations sous les yeux :** « Fait, vérifié » s’affiche là où vous regardez déjà.

<p align="center">
  <a href="https://www.engoeyewear.com"><img src="https://img.shields.io/badge/Discover_the_glasses-engoeyewear.com-111111?style=for-the-badge" alt="Découvrir les lunettes ENGO"></a>
  <a href="ENGO.fr.md"><img src="https://img.shields.io/badge/Integration_plan-ENGO_×_OpenBridge-e7f11f?style=for-the-badge&labelColor=1a1a1a" alt="Plan d’intégration"></a>
</p>

## Heltec × ESP32

<p align="center">
  <a href="https://heltec.cn/"><img src="../assets/readme/partner-heltec.svg" width="100%" alt="Partenaire matériel officiel : Heltec Automation, carte de développement WiFi LoRa 32 V4"></a>
</p>

**[Heltec Automation](https://heltec.cn/)** fabrique du matériel IoT et LoRa : cartes de développement ESP32, modules et nœuds LoRa / LoRaWAN. Heltec a fourni à OpenBridge une carte de développement **Heltec WiFi LoRa 32 V4R8** (`ESP32-S3R8` + `SX1262` + `KCT8103L` FEM, Wi-Fi, Bluetooth LE, écran OLED). Merci Heltec !

- 🔧 **Intégration matérielle réelle ESP32-S3R8 :** fonctionnelle en **USB** et **Wi-Fi STA (`v5 sealed`)**, faisant passer l’agent ESP32 d’OpenBridge de QEMU au matériel physique ([tutoriel](../tutorials/07-heltec-wifi-lora-v4.fr.md)).
- 📶 **Radio LoRa sub-GHz (`SX1262` + `KCT8103L` FEM) :** configurée en **EU868 (868 MHz)** avec le préréglage RF **Meshtastic EU868 LongFast**.
- ✅ **Statut de vérification :** **4 exécutions du Jour 1 vérifiées** sur matériel réel ([preuve](../evidence/heltec-v4r8-09dec.md), [retour technique](heltec/TECHNICAL_FEEDBACK.md)) ; la **session du 11 déc. sur un 2e jour UTC n’est pas qualifiante** (lecture Wi-Fi de même canal, aucune observation indépendante) ; **badge en attente** ([preuve du 2e jour](../evidence/heltec-v4r8-wifi-11dec.md)).

<p align="center">
  <a href="https://heltec.cn/"><img src="https://img.shields.io/badge/Discover_Heltec-heltec.cn-0b5fa5?style=for-the-badge" alt="Découvrir Heltec Automation"></a>
  <a href="https://heltec.org/project/wifi-lora-32-v4/"><img src="https://img.shields.io/badge/The_board-WiFi_LoRa_32_V4-1f2a52?style=for-the-badge" alt="Heltec WiFi LoRa 32 V4"></a>
  <a href="HELTEC.fr.md"><img src="https://img.shields.io/badge/Partner_page-Heltec_×_OpenBridge-0b5fa5?style=for-the-badge" alt="Page partenaire Heltec"></a>
</p>

Détails, mise en route et vérification : [page partenaire Heltec](HELTEC.fr.md) · [tutoriel](../tutorials/07-heltec-wifi-lora-v4.fr.md) · [preuve](../evidence/heltec-v4r8-09dec.md) · [retour technique](heltec/TECHNICAL_FEEDBACK.md).

## Elecrow

<p align="center">
  <a href="https://www.elecrow.com"><img src="../assets/readme/partner-elecrow.svg" width="100%" alt="Partenaire matériel officiel : Elecrow"></a>
</p>

**[Elecrow](https://www.elecrow.com)** fabrique des écrans, cartes et modules ESP32. Elecrow envoie à OpenBridge un **[CrowPanel Advance 4,3 pouces](https://www.elecrow.com/crowpanel-advance-4-3-hmi-esp32-800x480-ai-display-ips-touch-artificial-intelligent-screen.html)** tactile (ESP32-S3) et un module **ESP32-H2** (Thread / Zigbee / Matter).

- **Un panneau de commande tactile :** les commandes OpenBridge sur un écran dédié, au mur ou sur un bureau.
- **Des tests Matter et Thread** avec l’ESP32-H2 ([notes prévues](elecrow/ESP32-H2_MATTER_THREAD.md), aucun résultat revendiqué pour l’instant).

Détails, engagements et autorisation média : [page partenaire Elecrow](ELECROW.fr.md).

## AirGradient

<p align="center">
  <a href="https://www.airgradient.com"><img src="../assets/readme/partner-airgradient.svg" width="100%" alt="Partenaire matériel officiel : AirGradient, kit AirGradient ONE Indoor Monitor I-9PSL"></a>
</p>

**[AirGradient](https://www.airgradient.com)** fabrique des capteurs de qualité de l’air open source : conceptions matérielles ouvertes, firmware ouvert et API locale documentée. AirGradient envoie à OpenBridge un **[AirGradient ONE Indoor Monitor I-9PSL (kit)](https://www.airgradient.com/shop/#!/AirGradient-ONE-Indoor-Monitor-I-9PSL-Kit/p/594725501)** : PM1 / PM2,5 / PM10, CO₂, COV, NOx, température et humidité, sur un ESP32-C3.

- 🌬️ **Des automatisations sensibles à l’air :** la qualité de l’air devient une information à laquelle vos autres appareils peuvent réagir, avec votre accord (un rappel sur la montre quand le CO₂ monte, le purificateur ou l’aspirateur programmés selon les particules fines).
- 🏠 **Local d’abord :** les mesures viennent de l’API locale du capteur sur votre réseau ; aucun compte cloud n’est nécessaire.

<p align="center">
  <a href="https://www.airgradient.com"><img src="https://img.shields.io/badge/Discover_AirGradient-airgradient.com-1c75bc?style=for-the-badge" alt="Découvrir AirGradient"></a>
  <a href="https://www.airgradient.com/shop/#!/AirGradient-ONE-Indoor-Monitor-I-9PSL-Kit/p/594725501"><img src="https://img.shields.io/badge/The_monitor-AirGradient_ONE_I--9PSL-1f2a52?style=for-the-badge" alt="AirGradient ONE Indoor Monitor I-9PSL"></a>
</p>

Détails et engagements : [page partenaire AirGradient](AIRGRADIENT.fr.md).

## ChinaPC

<p align="center">
  <a href="https://szboxking.com"><img src="../assets/readme/partner-chinapc.svg" width="100%" alt="Partenaire matériel officiel : ChinaPC, mini-PC W6 (Celeron N3450) avec un Sonoff ZBDongle-E pour Home Assistant et Zigbee"></a>
</p>

**[ChinaPC](https://szboxking.com)** vend des mini-PC et du matériel Home Assistant. ChinaPC a fourni à OpenBridge un **mini-PC W6** (Intel Celeron N3450), conservé sur le banc de test, avec un Sonoff ZBDongle-E. Le `2026-12-18`, le W6 et le ZBDongle-E (`10C4:EA60`, `EmberZNet 7.4.4.0`) ont été audités et mis en service sous Windows 10 Pro comme hôte OpenBridge permanent (`OpenBridge 0.7.0 [all]`, Mosquitto `2.1.4`, Zigbee2MQTT `2.14.4`, capteur `SNZB-03P` sans app Android, `263/263` tests loopback/émulés PASS sur W6 ; [preuves](../evidence/chinapc-w6-18dec.md), [retour R&D](chinapc/TECHNICAL_FEEDBACK.md)). Le banc Home Assistant OS bare-metal (`issue #243`, capteur d’ouverture, prise connectée, bilans J14/J30) reste planifié et non exécuté.

- **Hôte Home Assistant, testé ouvertement :** ZHA, puis Zigbee2MQTT sur la même clé, comparés ; puis une coupure de courant pour vérifier que le W6 redémarre et que l’automatisation revient seule ([plan, ticket #243](https://github.com/toskaman/openbridge/issues/243)).
- **Puis OpenBridge par-dessus :** consentement, relecture indépendante, annulation exacte et refus de sécurité sur un vrai Home Assistant avec de vrais appareils Zigbee. Bilans à J14 et J30 ; les résultats HA OS bare-metal restent `not run` jusqu’au passage du banc HA OS.

Détails et engagements : [page partenaire ChinaPC](CHINAPC.fr.md).

## SSK Technology

<p align="center">
  <a href="https://www.ssk.cn/"><img src="../assets/readme/partner-ssk.svg" width="100%" alt="Partenaire matériel officiel : SSK Technology, station d’accueil et cloneur double baie M.2 NVMe / SATA SSK DK204 pour le banc de test OpenBridge"></a>
</p>

**[SSK Technology](https://www.ssk.cn/)** est spécialiste du stockage depuis plus de 24 ans. SSK a fourni à OpenBridge une **station d’accueil et cloneur double baie M.2 NVMe / SATA SSK DK204** (reçue le 6 décembre 2026, sans SSD inclus), conservée sur le banc de test pour permuter les disques qui contiennent les modèles d’IA locaux, les jeux de données et les images de test utilisés par la CI et les benchmarks. Le 6 décembre 2026, des benchmarks et des relevés thermiques sur matériel réel ont été mesurés sous Windows UASP (jusqu’à `413.87 MiB/s` en lecture simple baie, `446.79 MiB/s` en lecture double baie, pics à `35 °C / 41 °C`, `0` erreur sur 120 s de charge) et sous Linux via `usbip` BOT (`134.21 / 133.47 MiB/s` en lecture brute, pics à `33 °C / 40 °C`, `0` erreur), ainsi que des contrôles d’identité USB double baie ([preuve](../evidence/ssk-dk204-06dec.md), [retour technique](ssk/TECHNICAL_FEEDBACK.md)). Les tests de clonage hors ligne et de Linux `uas` natif restent prévus et n’ont pas encore été exécutés. Ce n’est pas un appareil connecté : il reste en coulisses.

Détails et engagements : [page partenaire SSK Technology](SSK.fr.md).

## Sawatell

<p align="center">
  <a href="https://sawatell.shop/"><img src="../assets/readme/partner-sawatell.svg" width="100%" alt="Partenaire matériel officiel : Sawatell, capteurs Shelly H&amp;T Gen3, SONOFF SNZB-02LD et SNZB-06P pour le banc de test OpenBridge"></a>
</p>

**[Sawatell](https://sawatell.shop/)** (Poitiers, France) conçoit et installe des solutions de domotique, de sécurité connectée et d’IoT. Sawatell a envoyé à OpenBridge un **Shelly H&T Gen3** (température et humidité en Wi-Fi, écran e-paper), une **SONOFF SNZB-02LD** (sonde de température Zigbee étanche avec écran LCD) et un **SONOFF SNZB-06P** (capteur de présence humaine Zigbee, radar 5,8 GHz). Le Shelly est sur le banc et **vérifié sur matériel réel** : 18,6 °C / 58,6 % HR en Bluetooth LE, 20,8 °C / 52,5 % HR en HTTP local avec découverte mDNS. La cible du banc est une remontée toutes les 5 minutes sur alimentation USB-C, plus les remontées déclenchées par un changement. Les capteurs SONOFF attendent un coordinateur Zigbee 3.0 : si l’envoi attendu n’arrive pas d’ici le 18 déc. 2026, OpenBridge en achète un à ses frais.

Détails, guide et engagements : [page partenaire Sawatell](SAWATELL.fr.md) · [guide complet Shelly H&T Gen3](shelly_ht_g3/README.fr.md) · [plan de banc](sawatell/BENCH_PLAN.fr.md) · [backlog d’améliorations](shelly_ht_g3/IMPROVEMENTS.fr.md).

## Kalea Informatique

<p align="center">
  <a href="https://www.kalea-informatique.com/"><img src="../assets/readme/partner-kalea.svg" width="100%" alt="Partenaire matériel officiel : Kalea Informatique, hub USB 7 ports avec un interrupteur par port pour le banc de test OpenBridge"></a>
</p>

**[Kalea Informatique](https://www.kalea-informatique.com/)** est une marque française de composants informatiques, de connectivité et d’interfaces électroniques, conçus et sélectionnés depuis 2006. Kalea Informatique envoie à OpenBridge un **hub USB 7 ports avec un interrupteur par port**, à conserver sur le banc de test : chaque appareil USB du banc (cartes ESP32, clé Zigbee, téléphones Android en ADB) reste branché, et chacun peut être éteint et redémarré seul. Aucun résultat revendiqué avant l’arrivée du matériel.

Détails et engagements : [page partenaire Kalea Informatique](KALEA.fr.md).

## RetroGear

<p align="center">
  <a href="https://retrogear.gg/?ref=openbridge-github"><img src="../assets/readme/partner-retrogear.svg" width="100%" alt="Partenaire matériel officiel : RetroGear, consoles portables d’émulation Anbernic retournées pour le banc de test OpenBridge"></a>
</p>

**[RetroGear](https://retrogear.gg/?ref=openbridge-github)** est un spécialiste basé aux Pays-Bas du rétrogaming et des [consoles portables d’émulation](https://retrogear.gg/en/collections/emulation-handhelds?ref=openbridge-github) (Anbernic, Miyoo, TrimUI et Game Boy modifiées). Dans une démarche de tech circulaire qui prolonge la vie du matériel, RetroGear envoie à OpenBridge des **consoles portables Anbernic retournées** à conserver sur le banc de test pour les essais d’interopérabilité Linux et Android, de contrôleurs et d’affichage. Le matériel est en route ; aucun résultat n’est revendiqué avant son arrivée.

Détails et engagements : [page partenaire RetroGear](RETROGEAR.fr.md).

## ThermoCeram

<p align="center">
  <a href="https://thermoceram.fr/"><img src="../assets/readme/partner-thermoceram.svg" width="100%" alt="Partenaire matériel officiel : ThermoCeram, radiateur électrique connecté à inertie sèche pour les essais de régulation thermique locale sur le banc de test OpenBridge"></a>
</p>

**[ThermoCeram](https://thermoceram.fr/)** est une marque française de **radiateurs électriques connectés à inertie sèche**. ThermoCeram rejoint OpenBridge dans le cadre d’un prêt permanent d’évaluation R&D longue durée (expédition de l’unité prévue le 16 déc. 2026) afin de tester la régulation thermique locale en LAN/MQTT/Matter sans dépendance au cloud. Le matériel est en attente de livraison ; aucun résultat n’est revendiqué avant son arrivée.

Détails et engagements : [page partenaire ThermoCeram](THERMOCERAM.fr.md).

## ELMICRO Computer

<p align="center">
  <a href="https://elmicro.com/"><img src="../assets/readme/partner-elmicro.svg" width="100%" alt="Partenaire matériel officiel : ELMICRO Computer, kit adaptateur USB vers CAN LAWICEL CANUSB avec câble OBD-II pour la télémétrie automobile Listen-Only sur le banc de test OpenBridge"></a>
</p>

**[ELMICRO Computer](https://elmicro.com/)** (Leipzig, Allemagne) est un fabricant et distributeur de matériel électronique qui soutient OpenBridge via son fonds de soutien aux projets open source avec un kit adaptateur USB vers CAN **[LAWICEL CANUSB](https://www.canusb.com/)** et son câble OBD-II (expédition DHL en attente). Sur le banc de test, il servira à la télémétrie OBD-II en mode Listen-Only sous Linux `slcan` / SocketCAN et via port COM VCP sous Windows. Le matériel est en attente de livraison ; aucun résultat de test n’est revendiqué avant son arrivée.

Détails et engagements : [page partenaire ELMICRO Computer](ELMICRO.fr.md).

## Magedok

<p align="center">
  <a href="https://www.magedok.com/"><img src="../assets/readme/partner-magedok.svg" width="100%" alt="Partenaire matériel officiel : Magedok, moniteur industriel 16 pouces 2K donné de façon permanente pour le banc de test CI/CD continu Windows et Linux"></a>
</p>

**[Magedok](https://www.magedok.com/)** conçoit des moniteurs portables et industriels destinés aux postes de travail et déploiements embarqués en continu. Magedok a fait don de façon permanente d’un **moniteur industriel 16 pouces 2K** (expédié le 2026-12-17 via Amazon Logistics, suivi `FR3310287056`, délai estimé ~3 jours) pour le banc de test CI/CD continu Windows et Linux d’OpenBridge, où il servira à l’automatisation d’affichage multi-OS, à la projection locale de tableaux de bord et de HUD inter-appareils, ainsi qu’à la stabilité et à la télémétrie CI continues. Le matériel est en transit / en attente de livraison ; aucun résultat de test n’est revendiqué avant son arrivée.

Détails et engagements : [page partenaire Magedok](MAGEDOK.fr.md).

## Devenez le prochain partenaire

**ENGO, Heltec, Elecrow, AirGradient, ChinaPC, SSK, Sawatell, Kalea Informatique, RetroGear, ThermoCeram, ELMICRO Computer et Magedok ont fait le premier pas. Vos appareils pourraient être les suivants.**

<p align="center">
  <a href="README.fr.md"><img src="../assets/readme/partner-value.svg" width="100%" alt="Devenir partenaire d’OpenBridge : nouvelles fonctionnalités, interopérabilité, tests et benchmarks, compatibilité élargie. Étude de cas ENGO : 38 fonctionnalités HUD, 82 tests, un émulateur professionnel et 19 documents techniques, puis vérifiés sur la paire réelle."></a>
</p>

Si vous fabriquez ou vendez des appareils connectés (domotique, aspirateurs robots, TV et boîtiers décodeurs, objets portables, routeurs et box Internet, cartes IoT / maker, équipements automobiles ou industriels), OpenBridge fait de votre produit un citoyen de chaque foyer où il entre :

- ✨ **De nouvelles fonctionnalités** que votre appareil n’a jamais eues : contrôles créés par l’IA, alertes, voix, flux entre appareils.
- 🔌 **L’interopérabilité** avec les TV, montres, téléphones, routeurs, robots et PC d’autres marques.
- 🧪 **Des suites de tests et des benchmarks complets** écrits pour votre produit et exécutés sur le matériel réel, en CI sur trois systèmes d’exploitation.
- 📈 **Une compatibilité plus large :** USB, Wi-Fi, BLE ou relais, sur 6 plateformes, même les anciens Windows.
- 🖥️ **Un émulateur de votre appareil**, une revue experte de votre API / SDK, un **rapport de compatibilité public et vérifié**, et votre marque mise en avant ici comme ENGO.

**Vos ingénieurs peuvent commencer aujourd’hui, gratuitement :** OpenBridge est open source sous [AGPL-3.0](../../LICENSE), votre entreprise peut donc le tester avec vos produits en interne, sans signature et sans limite de durée. `python -m src.cli partner new "Votre appareil"` génère un adaptateur, un émulateur et des tests qui passent dès le premier jour ([guide](../INTEGRATE_YOUR_DEVICE.fr.md)). Community, Partner et OEM côte à côte : **[Plans](PLANS.fr.md)**.

**Ce que je demande en retour :** 📦 **du matériel à conserver** (des unités données ou un prêt permanent, jamais un prêt limité dans le temps, pour que les tests et benchmarks continuent à chaque version), la documentation de l’API / du SDK et un contact technique.

🔐 **Votre code et vos données restent à vous.** Le kit d’intégration est sous Apache 2.0 et votre code garde votre licence ; une licence commerciale est disponible si vous ne pouvez pas suivre l’AGPL, et je travaille volontiers sous votre NDA : les documents confidentiels n’arrivent jamais dans ce dépôt. [Licences](../LICENSING.fr.md#licence-commerciale) · [Sécurité](../../.github/SECURITY.fr.md) · [Confidentialité](../PRIVACY.fr.md)

<p align="center">
  <a href="README.fr.md"><img src="https://img.shields.io/badge/📘_Partner_program-What_you_gain-1f2a52?style=for-the-badge" alt="Programme partenaire"></a>
  <a href="PLANS.md"><img src="https://img.shields.io/badge/📋_Plans-Community_free_(AGPL)-2dd4bf?style=for-the-badge" alt="Plans"></a>
  <a href="mailto:info@lepcpro.fr?subject=OpenBridge%3A%20Hardware%20partnership"><img src="https://img.shields.io/badge/📩_info@lepcpro.fr-Let's_talk-2dd4bf?style=for-the-badge" alt="Écrivez-moi"></a>
  <a href="../../site/OpenBridge-Partner-Brief.pdf"><img src="https://img.shields.io/badge/📄_Partner_brief-PDF,_1_page-1f2a52?style=for-the-badge" alt="Plaquette partenaire (PDF)"></a>
  <a href="https://github.com/toskaman/openbridge/discussions/categories/partner-requests"><img src="https://img.shields.io/badge/💬_Partner_requests-Discussions-1f2a52?style=for-the-badge" alt="Demandes de partenariat sur Discussions"></a>
</p>
<p align="center"><sub>Je réponds en anglais et en français. Les licences commerciales et les partenariats d’intégration sont disponibles sur demande.</sub></p>

## Version française

**[Elecrow](https://www.elecrow.com)** a rejoint le projet comme **partenaire matériel** : Elecrow nous envoie un écran tactile **[CrowPanel Advance 4,3 pouces](https://www.elecrow.com/crowpanel-advance-4-3-hmi-esp32-800x480-ai-display-ips-touch-artificial-intelligent-screen.html)** (ESP32-S3) et un module **ESP32-H2** (Thread / Zigbee / Matter), pour un écran de commande OpenBridge et des tests Matter / Thread ([page partenaire](ELECROW.fr.md)).

**[AirGradient](https://www.airgradient.com)** a rejoint le projet comme **partenaire matériel** : AirGradient nous envoie un **[AirGradient ONE Indoor Monitor I-9PSL (kit)](https://www.airgradient.com/shop/#!/AirGradient-ONE-Indoor-Monitor-I-9PSL-Kit/p/594725501)**, un capteur de qualité de l’air open source (particules fines PM1 / PM2,5 / PM10, CO₂, COV, NOx, température, humidité). La qualité de l’air devient une information à laquelle vos autres appareils peuvent réagir, avec votre accord, et tout passe par l’API locale du capteur, sans compte cloud ([page partenaire](AIRGRADIENT.fr.md)).

**[ChinaPC](https://szboxking.com)** a rejoint le projet comme **partenaire matériel** : ChinaPC a fourni un **mini-PC W6** (Intel Celeron N3450), conservé sur le banc de test, avec une clé Sonoff ZBDongle-E. Le `2026-12-18`, le W6 et le ZBDongle-E (`10C4:EA60`, `EmberZNet 7.4.4.0`) ont été audités et mis en service sous Windows 10 Pro comme hôte OpenBridge permanent (`OpenBridge 0.7.0 [all]`, Mosquitto `2.1.4`, Zigbee2MQTT `2.14.4`, capteur `SNZB-03P` sans app Android, `263/263` tests loopback/émulés PASS sur W6 ; [preuves](../evidence/chinapc-w6-18dec.md), [retour R&D](chinapc/TECHNICAL_FEEDBACK.md)). Le banc Home Assistant OS bare-metal (`issue #243`, capteur d’ouverture, prise connectée, bilans J14/J30) reste planifié et non exécuté ([page partenaire](CHINAPC.fr.md), [plan](https://github.com/toskaman/openbridge/issues/243)).

**[SSK Technology](https://www.ssk.cn/)** a rejoint le projet comme **partenaire matériel** : SSK, spécialiste du stockage depuis plus de 24 ans, a fourni une **station d’accueil et cloneur double baie M.2 NVMe / SATA SSK DK204** (reçue le 6 décembre 2026, sans SSD inclus), conservée sur le banc de test pour les disques des modèles d’IA locaux, des jeux de données et des images de test. Le 6 décembre 2026, les benchmarks et relevés thermiques sur matériel réel ont été mesurés sous Windows UASP (jusqu’à `413,87 MiB/s` en lecture simple baie, `446,79 MiB/s` en lecture double baie, pics à `35 °C / 41 °C`, `0` erreur sur 120 s de charge) et sous Linux en BOT via `usbip` (`134,21 / 133,47 MiB/s` en lecture brute, pics à `33 °C / 40 °C`, `0` erreur), ainsi que la vérification d’identité USB double baie ([rapport de preuve](../evidence/ssk-dk204-06dec.md), [retour technique](ssk/TECHNICAL_FEEDBACK.md)). Les tests de clonage hors ligne et Linux `uas` sur matériel natif restent prévus et n’ont pas encore été exécutés ([page partenaire](SSK.fr.md)).

**[Sawatell](https://sawatell.shop/)** (Poitiers) a rejoint le projet comme **partenaire matériel** : Sawatell, spécialiste de la domotique, de la sécurité connectée et de l’IoT, nous envoie un **Shelly H&T Gen3** (température et humidité en Wi-Fi, écran e-paper), un **SONOFF SNZB-02LD** (sonde de température Zigbee étanche avec écran LCD) et un **SONOFF SNZB-06P** (capteur de présence humaine Zigbee, radar 5,8 GHz) pour le banc de test. Aucun résultat annoncé avant l’arrivée du matériel ([page partenaire](SAWATELL.fr.md)).

**[Kalea Informatique](https://www.kalea-informatique.com/)** a rejoint le projet comme **partenaire matériel** : marque française de composants informatiques, de connectivité et d’interfaces électroniques depuis 2006, Kalea Informatique nous envoie un **hub USB 7 ports avec un interrupteur par port**, qui restera sur le banc de test : chaque appareil USB du banc (cartes ESP32, clé Zigbee, téléphones Android en ADB) reste branché et peut être éteint et redémarré seul. Aucun résultat annoncé avant l’arrivée du matériel.

**[RetroGear](https://retrogear.gg/?ref=openbridge-github)** a rejoint le projet comme **partenaire matériel** : spécialiste basé aux Pays-Bas du rétrogaming et des [consoles portables d’émulation](https://retrogear.gg/en/collections/emulation-handhelds?ref=openbridge-github) (Anbernic, Miyoo, TrimUI et Game Boy modifiées), RetroGear s’inscrit dans une démarche de tech circulaire et nous envoie des **consoles portables Anbernic retournées** pour le banc de test OpenBridge. Le matériel est en route, aucun résultat annoncé avant l’arrivée du matériel ([page partenaire](RETROGEAR.fr.md)).

**[ThermoCeram](https://thermoceram.fr/)** a rejoint le projet comme **partenaire matériel** : marque française de **radiateurs électriques connectés à inertie sèche**, ThermoCeram rejoint OpenBridge via un prêt permanent d’évaluation R&D longue durée (expédition prévue le 16 décembre 2026) pour tester la régulation thermique locale en LAN/MQTT/Matter sans dépendance au cloud. Le matériel est en attente de livraison, aucun résultat annoncé avant son arrivée ([page partenaire](THERMOCERAM.fr.md)).

**[ELMICRO Computer](https://elmicro.com/)** (Leipzig, Allemagne) a rejoint le projet comme **partenaire matériel** : fabricant et distributeur de matériel électronique, ELMICRO Computer soutient OpenBridge via son fonds de soutien aux projets open source avec un kit adaptateur USB vers CAN **[LAWICEL CANUSB](https://www.canusb.com/)** et son câble OBD-II (expédition DHL en attente) pour la télémétrie OBD-II en mode Listen-Only sous Linux `slcan` / SocketCAN et via port COM VCP sous Windows. Le matériel est en attente de livraison, aucun résultat de test n’est revendiqué avant son arrivée ([page partenaire ELMICRO Computer](ELMICRO.fr.md)).

**[Magedok](https://www.magedok.com/)** a rejoint le projet comme **partenaire matériel** : spécialiste des écrans portables et industriels, Magedok a fait don de façon permanente d’un **moniteur industriel 16 pouces 2K** (expédié le 2026-12-17 via Amazon Logistics, suivi `FR3310287056`, délai estimé ~3 jours) pour le banc de test CI/CD continu Windows et Linux d’OpenBridge (automatisation d’affichage multi-OS, projection locale de tableaux de bord et HUD inter-appareils, stabilité et télémétrie CI). Le matériel est en transit / en attente de livraison, aucun résultat de test n’est revendiqué avant son arrivée ([page partenaire Magedok](MAGEDOK.fr.md)).

**ENGO** (Grenoble) a rejoint le projet comme **partenaire matériel** : ses lunettes à affichage tête haute, basées sur la plateforme ActiveLook de Microoled, affichent désormais l’état de vos appareils et les réponses de l’Oracle directement dans votre champ de vision (testé sur une vraie paire ENGO 3, via le Bluetooth du téléphone).

**[Heltec Automation](https://heltec.cn/)** a aussi rejoint le projet comme **partenaire matériel** : Heltec a fourni une carte de développement **Heltec WiFi LoRa 32 V4R8** (`ESP32-S3R8` + `SX1262` + `KCT8103L` FEM, Wi-Fi, Bluetooth LE, écran OLED), intégrée sur matériel réel en USB et Wi-Fi STA (`v5 sealed`) avec la radio EU868 868 MHz et le préréglage RF Meshtastic EU868 LongFast — Jour 1 vérifié ; la session du 11 déc. sur un 2e jour UTC n’est pas qualifiante (oracle Wi-Fi de même canal, aucune observation indépendante) ; badge en attente ([page partenaire](HELTEC.fr.md), [tutoriel](../tutorials/07-heltec-wifi-lora-v4.fr.md), [rapport de preuve](../evidence/heltec-v4r8-09dec.md), [retour technique](heltec/TECHNICAL_FEEDBACK.md)). Merci Heltec !

**Vous fabriquez ou distribuez des appareils connectés ?** Rejoignez ENGO. Je cherche des partenaires pour du **matériel à conserver** (don ou prêt permanent, jamais de prêt limité dans le temps, pour que les tests et benchmarks tournent à chaque version) et un accès à vos **API / SDK**. En échange : une **intégration native** dans OpenBridge, des **scripts dédiés**, de **nouvelles fonctionnalités**, des **centaines voire milliers de tests et benchmarks sur le matériel réel**, un **rapport de compatibilité public et vérifié**, et un retour technique détaillé sur votre API.

🔐 **Votre code et vos données restent à vous** : le kit d’intégration est sous Apache 2.0 et votre code garde votre licence ; une licence commerciale est possible si vous ne pouvez pas suivre l’AGPL, et je travaille volontiers sous NDA ([conditions](PARTNER_LICENSE.fr.md#version-française)). [Plaquette partenaire (PDF, en anglais)](../../site/OpenBridge-Partner-Brief.pdf) · [Site du projet](https://toskaman.github.io/openbridge/)

📩 **info@lepcpro.fr**
