> **Français** · [English](README.md)
> Version française. En cas d’écart, la version française fait foi. Une version anglaise peut être établie pour information ; toute version anglaise signée précisera sa propre clause de langue.

<p align="center">
  <img src="../assets/readme/partner-value.svg" width="100%" alt="Devenir partenaire d’OpenBridge : nouvelles fonctionnalités, interopérabilité, tests et benchmarks, compatibilité élargie. Étude de cas ENGO.">
</p>

# Devenir partenaire d’OpenBridge

**Vous concevez des appareils connectés. OpenBridge les fait fonctionner avec tout leur environnement.**

OpenBridge est une couche locale-first qui découvre les appareils d’un logement ou d’une entreprise, apprend ce que
chacun peut *vraiment* faire, et laisse une IA composer de nouveaux contrôles entre eux : les boutons de l’aspirateur
sur une TV, une télécommande TV sur une montre, des alertes dans des lunettes connectées. Chaque action exige
l’accord du propriétaire et est **vérifiée sur l’appareil réel** ensuite. OpenBridge fonctionne sous Windows, Linux,
macOS, Android, Android TV et Wear OS, sans dépendance d’exécution.

Pour un fabricant de matériel, cela signifie que votre produit cesse d’être une île.

---

## Ce que votre entreprise y gagne

| | Ce que vous obtenez | Pourquoi c’est important |
|---|---|---|
| ✨ | **De nouvelles fonctionnalités, sans nouveau firmware** | OpenBridge compose des contrôles, des alertes, de la voix et des flux inter-appareils par-dessus ce que votre appareil expose déjà. Vos clients obtiennent des capacités que vous n’avez jamais livrées. |
| 🔌 | **L’interopérabilité avec d’autres marques** | Votre appareil fonctionne avec des TV, montres, téléphones, routeurs, robots et PC d’autres fabricants, via un seul modèle de consentement et de vérification, et non une pile d’intégrations ponctuelles. |
| 🧪 | **Des suites de tests et des benchmarks complets** | Des centaines de tests automatisés écrits pour votre produit (protocole, cas limites, chemins d’échec), plus des benchmarks sur le matériel réel. Ils continuent de tourner à chaque changement, sur trois systèmes d’exploitation en CI. |
| 📈 | **Une compatibilité plus large** | Votre appareil devient joignable par USB, Wi-Fi, BLE ou via un appareil relais (un PC sans Bluetooth peut joindre des appareils BLE par un téléphone), sur 6 plateformes et même sur des machines Windows anciennes. |
| 🖥️ | **Un émulateur de votre appareil** | Un modèle logiciel fidèle de votre produit, pour que vos développeurs, votre QA et vos commerciaux puissent faire des démos et des tests sans unité sur le bureau. |
| 🐞 | **Un retour d’expert sur votre API / SDK** | Des rapports détaillés et reproductibles d’un intégrateur du monde réel : bizarreries, contournements de firmware, lacunes de documentation. |
| 🧾 | **Un rapport de compatibilité public et vérifié** | Chaque affirmation s’appuie sur un dossier de preuves. Les résultats émulés sont signalés comme émulés ; seules les exécutions sur appareil réel comptent comme preuve physique. |
| ⭐ | **De la visibilité** | Votre marque mise en avant comme partenaire matériel sur la page du projet, dans les vidéos de démonstration et dans la documentation. |

---

## Partenaires actuels

- **[ENGO](ENGO.fr.md)** ([engoeyewear.com](https://www.engoeyewear.com)) : lunettes connectées à affichage tête haute, propulsées par ActiveLook by Microoled.
- **[Heltec Automation](HELTEC.fr.md)** ([heltec.cn](https://heltec.cn/)) : [WiFi LoRa 32 V4](https://heltec.org/project/wifi-lora-32-v4/) V4R8 (`ESP32-S3R8` + `SX1262` + `KCT8103L` FEM), intégrée en USB et Wi-Fi STA (`v5 sealed`) avec la radio EU868 868 MHz et le préréglage RF Meshtastic EU868 LongFast (badge `Verified by OpenBridge` obtenu le 2026-12-21. [Preuve du 2e jour](../evidence/heltec-v4r8-21dec.md) · [retour technique](heltec/TECHNICAL_FEEDBACK.md)).
- **[Elecrow](ELECROW.fr.md)** ([elecrow.com](https://www.elecrow.com)) : [CrowPanel Advance 4.3 pouces](https://www.elecrow.com/crowpanel-advance-4-3-hmi-esp32-800x480-ai-display-ips-touch-artificial-intelligent-screen.html) (ESP32-S3), vérifié sur la vraie carte (badge obtenu), avec un module ESP32-H2 pour Matter et Thread (panneau de remplacement `V1.4` reçu le `2026-12-31` ; Test 1 identité RCP Spinel et stabilité `20/20` vérifiés le `2027-01-01` — [preuve](../evidence/elecrow-h2-v14-01jan.md) ; Tests 2–6 pas encore exécutés, nécessitent un hôte OTBR et un appareil Matter over Thread).
- **[AirGradient](AIRGRADIENT.fr.md)** ([airgradient.com](https://www.airgradient.com)) : [AirGradient ONE Indoor Monitor I-9PSL](https://www.airgradient.com/shop/#!/AirGradient-ONE-Indoor-Monitor-I-9PSL-Kit/p/594725501) (kit), capteur de qualité de l’air intérieur open source, sur le banc et vérifié par son API locale.
- **[ChinaPC](CHINAPC.fr.md)** ([szboxking.com](https://szboxking.com)) : mini PC W6 (Intel Celeron N3450) avec un Sonoff ZBDongle-E, un capteur d’ouverture Zigbee et une prise connectée. Kit reçu ; le W6 est en service comme serveur OpenBridge et Zigbee2MQTT sous Windows 10. L’évaluation Home Assistant est planifiée et non exécutée ([plan](https://github.com/toskaman/openbridge/issues/243)).
- **[SSK Technology](SSK.fr.md)** ([ssk.cn](https://www.ssk.cn/)) : station d’accueil clonatrice double baie NVMe/SATA SSK DK204 pour le stockage du banc de test (modèles, jeux de données, images de test)
- **[Sawatell](SAWATELL.fr.md)** ([sawatell.shop](https://sawatell.shop/)) : Shelly H&T Gen3 (température et humidité en Wi-Fi), sur le banc de test et vérifié sur matériel réel
- **[Kalea Informatique](KALEA.fr.md)** ([kalea-informatique.com](https://www.kalea-informatique.com/)) : hub USB 7 ports avec un bouton marche/arrêt par port, pour alimenter et redémarrer un par un les appareils USB du banc de test (sur le banc, badge obtenu)
- **[RetroGear](RETROGEAR.fr.md)** ([retrogear.gg](https://retrogear.gg/?ref=openbridge-github)) : spécialiste néerlandais de la Circular Tech dédié au rétrogaming et aux consoles portables d’émulation, fournissant des consoles portables Anbernic issues de retours pour le banc de test (pas encore reçu ; aucun résultat de test revendiqué avant réception).
- **[ThermoCeram](THERMOCERAM.fr.md)** ([thermoceram.fr](https://thermoceram.fr/)) : radiateur électrique connecté à inertie sèche pour les essais de régulation thermique locale sur LAN/MQTT/Matter (modèle Alice, 2 000 W, prêt R&D longue durée, reçu le 2026-12-22 ; pas encore testé).
- **[ELMICRO Computer](ELMICRO.fr.md)** ([elmicro.com](https://elmicro.com/)) : adaptateur USB vers CAN [LAWICEL CANUSB](https://www.canusb.com/) avec câble OBD-II via le programme de soutien Open-Source (accepté le 2026-12-15, pas encore reçu ; aucun résultat de test revendiqué avant réception).
- **[Magedok](MAGEDOK.fr.md)** ([magedok.com](https://www.magedok.com/)) : moniteur industriel 16 pouces 2K donné de façon permanente pour le banc de test CI/CD continu Windows et Linux (sur le banc ; résolution, portrait et tableau de bord plein écran testés sous Windows, Linux sur le vrai moniteur pas encore testé).
- **[Orange Pi](ORANGEPI.fr.md)** ([orangepi.org](http://www.orangepi.org/)) : ordinateur monocarte [Orange Pi 6 Plus](http://www.orangepi.org/html/hardWare/computerAndMicrocontrollers/details/Orange-Pi-6-Plus.html) compatible Linux et Windows, fourni par Shenzhen Xunlong Software CO., Limited (convenu le 2026-12-24, expédié le 2026-12-31, en attente de réception ; aucun résultat de test revendiqué avant réception).

Ce qui a été promis à chaque partenaire est suivi dans [partners.json](partners.json) et vérifié en CI ([engagements](COMMITMENTS.fr.md)).

---

## Des preuves, pas des promesses : l’étude de cas ENGO

[ENGO](ENGO.fr.md) (lunettes connectées à affichage tête haute, construites sur la plateforme ActiveLook de Microoled) a accepté d’envoyer une
paire. **Avant même l’arrivée des lunettes**, OpenBridge a livré :

| Livré | Détails |
|---|---|
| **Un émulateur HUD professionnel** | [HUD Studio](engo/19_HUD_STUDIO_EMULATOR.md) : MicroOLED 304×256 fidèle au pixel près, avec vues Pixels / OLED / Lens, inspecteur de trames, métriques, enregistrement de session, export PNG/GIF et API de contrôle JSON. |
| **L’application officielle, pilotant l’émulateur** | L’application officielle ActiveLook pour Android (build de développement) dialogue avec HUD Studio via le même protocole binaire, ce qui exerce dès aujourd’hui le vrai chemin de code côté téléphone. |
| **38 fonctionnalités HUD, sur émulateur** | Des reçus d’action et du radar d’aspirateur à une porte d’abandon en deux phases et aux sous-titres en direct, chacune rendue et mesurée ([catalogue](engo/18_OPENBRIDGE_NEURAL_SENSORY_EXPANSION.md)). |
| **82 tests automatisés dédiés** | Encodeur de protocole, contrôle de flux, mises en page, gestes, passerelle IA et émulateur, tous au vert. |
| **19 documents techniques** | Spécifications matérielles, manuel du protocole BLE, référence complète des opcodes, dissecteur Wireshark, pièges de firmware, benchmark d’ergonomie ([résumé français du hub](engo/README.fr.md), [dossiers techniques en anglais](engo/README.md)). |

<p align="center">
  <img src="engo/img/hud_studio_overview.png" width="88%" alt="HUD Studio émulant les lunettes ENGO">
  <br><sub>HUD Studio émulant les lunettes ENGO. La paire est arrivée en novembre 2026 ; deux exécutions VERIFIED sur la vraie ENGO 3 figurent dans le registre.</sub>
</p>

---

## Comment cela fonctionne

<p align="center">
  <img src="../assets/readme/partner-process.svg" width="100%" alt="Comment se déroule un partenariat : envoyer un appareil, un adaptateur et un émulateur, des tests et des benchmarks, un rapport vérifié">
</p>

**Ce que nous demandons :** 📦 **du matériel à conserver** pour les formules Partenaire et OEM : des unités données ou prêtées de façon permanente. Pour le Pilote, un prêt limité à la durée du pilote et à la période d’acceptation est possible. L’intégration,
les tests de régression et les benchmarks tournent à chaque version pendant toute la durée de vie de l’intégration ; l’appareil doit donc rester sur
le banc de test. Plus l’accès aux API, SDK ou à la documentation développeur, et
un contact technique pour les questions d’intégration.

**Essayez d’abord, gratuitement :** OpenBridge est open source sous [AGPL-3.0](../../LICENSE) : vos ingénieurs peuvent
l’installer et le tester avec vos produits, en interne, sans signature ni limite de durée. Le contenu de chaque offre
(Community, Partner, OEM et des services comme les audits, les modèles vocaux et les skill packs) est détaillé sur [Offres](PLANS.fr.md).

---

## Qui recherchons-nous

| Catégorie | Exemples |
|---|---|
| 🏠 Maison connectée | prises, lumières, thermostats, serrures, capteurs, passerelles Matter / Thread / Zigbee |
| 🤖 Robots | aspirateurs et laveurs de sol robots, tondeuses, robots de piscine |
| 📺 Écrans | TV, boîtiers décodeurs, projecteurs, barres de son |
| ⌚ Objets portables | montres, lunettes connectées et HUD, bagues, capteurs de fitness |
| 🌐 Réseau | routeurs et box FAI, Wi-Fi maillé, NAS |
| 🔧 Makers et industrie | cartes ESP32 / IoT, passerelles industrielles, bancs de test |
| 🚗 Mobilité | bornes de recharge de VE, interfaces automobiles et de vélos électriques |

---

## Questions fréquentes

**OpenBridge modifie-t-il tout seul le comportement ou les réglages de mon appareil ?**
Non. Rien de privilégié ne s’exécute sans l’accord explicite du propriétaire, chaque action est vérifiée en relisant
l’appareil, et certaines catégories sont bloquées par politique (par exemple, OpenBridge ne modifie jamais les
réglages du routeur).

**Les données utilisateur vont-elles dans un cloud ?**
Non par défaut. L’IA tourne localement sur la machine de l’utilisateur ; OpenBridge ne fournit aucun modèle payant. Une IA hébergée n’est utilisée
que si le propriétaire en connecte une à la main ([détails](../AI_PROVIDERS.fr.md)).

**À qui appartient le code d’intégration ?**
À vous. Le kit d’intégration et tout ce que génère `openbridge partner new` (adaptateur, émulateur, tests, checklist)
sont sous **Apache 2.0**, et le code que vous écrivez vous appartient, sous la licence que vous choisissez : vous pouvez le garder dans votre propre
dépôt et le livrer. Le cœur d’OpenBridge sur lequel il s’exécute est sous [GNU AGPL-3.0](../../LICENSE) : libre d’utilisation, de modification et de test, et
un produit qui l’embarque suit l’AGPL ; pour le livrer sans publier vos changements, une
[licence commerciale](PARTNER_LICENSE.fr.md) écrite remplace l’AGPL. Détails : [licences](../LICENSING.fr.md).

**Notre documentation peut-elle rester confidentielle ?**
Un travail sous NDA peut être organisé : ce que vous partagez confidentiellement reste hors du dépôt public, et
seul ce que vous approuvez est publié.

---

<p align="center">
  <a href="mailto:info@lepcpro.fr?subject=OpenBridge%3A%20Hardware%20partnership"><img src="https://img.shields.io/badge/📩_Become_a_partner-info@lepcpro.fr-2dd4bf?style=for-the-badge" alt="Devenir partenaire"></a>
  <a href="PLANS.md"><img src="https://img.shields.io/badge/📋_Plans-Evaluation_free_·_Partner_·_OEM-1f2a52?style=for-the-badge" alt="Offres"></a>
  <a href="ENGO.md"><img src="https://img.shields.io/badge/Case_study-ENGO_×_OpenBridge-e7f11f?style=for-the-badge&labelColor=1a1a1a" alt="Étude de cas ENGO"></a>
  <a href="../../site/OpenBridge-Partner-Brief.pdf"><img src="https://img.shields.io/badge/📄_Partner_brief-PDF,_1_page-1f2a52?style=for-the-badge" alt="Brief partenaire (PDF)"></a>
  <a href="https://toskaman.github.io/openbridge/"><img src="https://img.shields.io/badge/🌐_Website-openbridge-0d1330?style=for-the-badge" alt="Site du projet"></a>
</p>
<p align="center"><sub>Réponses en anglais et en français. [Sécurité](../../.github/SECURITY.fr.md) · [Confidentialité](../PRIVACY.fr.md) · <a href="../../README.md">Retour au projet</a>.</sub></p>
