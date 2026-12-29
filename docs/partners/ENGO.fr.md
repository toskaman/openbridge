> **Français** · [English](ENGO.md)
> Version française. En cas d’écart, la version anglaise fait foi.

<p align="center">
  <a href="https://www.engoeyewear.com"><img src="../assets/readme/partner-engo.svg" width="100%" alt="Partenaire matériel officiel : lunettes connectées ENGO, propulsées par ActiveLook by Microoled"></a>
</p>

# ENGO × OpenBridge

**Vos appareils, dans votre champ de vision.**

[ENGO](https://www.engoeyewear.com) conçoit des lunettes connectées à affichage tête haute (HUD) à Grenoble, en France. Elles reposent sur [ActiveLook](https://www.activelook.net), la plateforme d’affichage micro-OLED ultra-légère et basse consommation de Microoled, pilotée en Bluetooth Low Energy.

ENGO est le premier partenaire matériel officiel d’OpenBridge. **La paire ENGO 3 Photochromic est arrivée en novembre 2026 ; deux exécutions VERIFIED via le Bluetooth du téléphone couvrent les menus HUD, les cartes Oracle et les gestes.** Les autres fonctions (TV, aspirateur, écrans de sport, voix) sont testées sur émulateur seulement et ne comptent pas comme preuve matérielle ; le Bluetooth direct depuis un PC n’est pas encore validé.

## Résumé

Lunettes connectées ENGO 3 (ActiveLook par Microoled) intégrées en BLE avec menus tête haute et réponses OpenBridge vérifiés sur matériel réel.

## Générations de matériel prises en charge

| Modèle | Poids | Optique et affichage | Batterie | Connectivité | Particularités |
|---|---|---|---|---|---|
| **ENGO 1** (2021) | ~42 g | MicroOLED (jaune monochrome) | 10–12 h | BLE 4.2 | Capteur de geste de proximité |
| **ENGO 2** (2022+) | 36 g (Std) / 41 g (Lrg) | MicroOLED (jaune monochrome, 10k nits) | 10–12 h | BLE 5.0 | Station à broches magnétiques, IP54 |
| **ENGO 3** (actuel) | **38,5 g** (Std) / **41 g** (Cycliste) | **MicroOLED multicolore** (zones vert/ambre/rouge) | **18–20 h** | **Bluetooth 5.4** | Alertes par zone de couleur, IP55, application engo Compagnon |
| **ENGO 3 Titanium** | **28,9 g** (impression 3D) | **MicroOLED multicolore** | **24 h+** | **Bluetooth 5.4** | Monture en titane imprimée en 3D de qualité aérospatiale |

## Pourquoi un affichage tête haute

OpenBridge permet déjà de demander à n’importe quel écran (TV, montre, téléphone, PC) de commander les appareils autour de vous. Les lunettes ajoutent ce qu’aucun autre écran ne peut offrir : **une information qui vous atteint sans que vous alliez la chercher.**

| Situation | Sans lunettes | Avec ENGO + OpenBridge |
|---|---|---|
| Vous renvoyez l’aspirateur à sa base | Il faut aller voir ou ouvrir une application | « Aspirateur · retour à la base » s’affiche, puis « À la base ✓ » |
| Une action est refusée pour raisons de sécurité | Vous le découvrez plus tard, dans le journal d’activité | La raison s’affiche immédiatement dans votre champ de vision |
| Vous câblez un banc de test | Vous quittez l’écran des yeux pour chaque mesure | Les valeurs des capteurs et les alertes restent visibles |
| Un appareil quitte le réseau | Rien, jusqu’à ce qu’une action échoue | Une alerte courte, au moment où cela arrive |

## Ce qui fonctionne aujourd’hui sur une vraie ENGO 3 (26–27 novembre 2026)

- **Un PC sans Bluetooth ne pose pas de problème :** le Companion OpenBridge sur le téléphone maintient la liaison Bluetooth et relaie les trames par le canal relais signé et chiffré.
- **Posez une question au téléphone, lisez la réponse dans les lunettes :** la réponse de l’Oracle est paginée en grande police.
- **Chaque écran OpenBridge est dessiné pour le vrai panneau :** l’orientation, la palette rouge-vert de 81 couleurs, les vraies tailles de police et la fenêtre visible ont été mesurées sur la paire, et chaque écran est agencé pour elles. Les anciens écrans de démonstration ENGO sont convertis à la volée.
- **La navigation sans le téléphone en main :** double tap sur la branche = suivant, le menu d’accueil s’ouvre seul après 3 s, et les boutons Next / Open / Back / Home ainsi que des mots vocaux simples sur le téléphone.
- **Tous les contrôles ENGO 3 sur une montre Wear OS (implémentés et testés unitairement) :** quand un Companion Wear OS est détecté, chaque contrôle ENGO 3 / ActiveLook (navigation, les 9 écrans HUD, alimentation de l’écran `0x00`, luminosité `0x10`, auto-luminosité ALS `0x22`, tap/gestes `0x21`, rotation 180°, décalage optique `0x09`, confidentialité, langue, unités) est envoyé sur 4 pages signées de `<= 12` contrôles, par texte, voix ou options d’interface — masqué quand aucune montre n’est détectée. *(Testé unitairement sur des trames BLE capturées et un relais de montre simulé ; session physique montre Wear OS + ENGO 3 en attente de matériel.)*

Détails et mesures : [guide des lunettes](../GLASSES.fr.md) · [preuve, 26 novembre 2026](../evidence/engo3-phone-link-26nov.md) · [preuve, 27 novembre 2026](../evidence/engo3-oracle-push-27nov.md).

**Ce que nous aimerions qu’ENGO fasse ensuite** (plus de gestes de tap, des polices accentuées, une police plus petite, deux connexions à la fois…) : [suggestions pour ENGO](engo/ENGO_FEATURE_REQUESTS.md), tenues à jour au fil du développement.

## Ce que nous construisons

- **Écrans industriels (nouveau ; affichage filmé sur la vraie ENGO 3 le 3 décembre 2026, taps depuis le PC) :** alarmes machine acquittées d’un double tap, proximité de chariot avec NO SIGNAL sur une balise silencieuse, et procédures de consignation pas à pas, alimentées par MQTT, un webhook HTTP ou Modbus TCP. [Guide](../INDUSTRIAL_HUD.fr.md) · [dossier 27](engo/27_INDUSTRIAL_LIGHT_AR.md) · [kit de démo et vidéos](https://github.com/toskaman/openbridge-industrial-hud)

1. **Adaptateur ActiveLook.** Découvrir et appairer les lunettes comme n’importe quel autre appareil OpenBridge, avec un dossier de preuve vérifié.
2. **Mises en page d’état.** Une vue compacte et lisible d’un coup d’œil des appareils qui vous importent.
3. **Alertes et confirmations.** Refus, appareils hors ligne et reçus « Fait, vérifié » envoyés à l’écran.
4. **Affichage uniquement, par conception.** Les lunettes montrent des informations ; elles ne déclenchent jamais d’action privilégiée seules. Chaque action passe toujours par l’approbation et la relecture.

👉 **Ouvrez le dossier technique dédié : [hub R&D ENGO × OpenBridge](engo/README.md)**<br>
*(Spécifications matérielles détaillées, manuel du protocole BLE, guide de l’émulateur, catalogue de plus de 10 fonctionnalités et architecture d’intégration)*

## Progression

- [x] Partenariat confirmé avec ENGO
- [x] Matériel reçu (ENGO 3 Photochromic, novembre 2026)
- [x] Connexion Bluetooth sur le matériel réel, via le téléphone ([preuve](../evidence/engo3-phone-link-26nov.md))
- [x] Menus et écrans d’état sur les lunettes, dessinés pour le vrai panneau
- [x] Réponses de l’Oracle sur les lunettes, depuis le micro du téléphone
- [ ] Alertes et confirmations depuis de vraies actions d’appareils (TV, aspirateur)
- [ ] Bluetooth directement depuis un PC qui en a
- [ ] Démo filmée avec TV, montre et aspirateur robot
- [ ] Rapport de compatibilité public et vérifié

Chaque étape sera consignée dans le [registre de preuves](../DEVICE_EVIDENCE.json) une fois exécutée sur les vraies lunettes, avec les mêmes règles que le reste du projet : rien de simulé n’est jamais compté comme preuve physique.

## Statut (2026-12-28)

| Élément | Statut |
|---|---|
| Crédit partenaire + lien (README, site web) | Fait (imposé par le CI, voir `partners.json`) |
| Exécutions vérifiées sur la vraie ENGO 3 | 2, par le Bluetooth du téléphone ([26 nov.](../evidence/engo3-phone-link-26nov.md), [27 nov.](../evidence/engo3-oracle-push-27nov.md)) |
| Catalogue de fonctions HUD (38 fonctions) | Rendues et mesurées sur l’émulateur (HUD Studio) ; pas une preuve matérielle |
| Rapport envoyé à ENGO | Fait, 28 novembre 2026 |
| Crédit + lien ActiveLook (README, site web) | Fait (imposé par le CI, entrée dédiée dans `partners.json`) |
| Adaptateur bridge IA ENGO (`src/adapters/engo_ai_bridge.py`) | Fait — livrable enregistré dans `partners.json` |
| Adaptateur ActiveLook + émulateur (`src/adapters/activelook.py`) | Fait — livrable enregistré dans `partners.json` |
| Couverture unitaire | 6× `tests/unit/test_engo_*.py` + `tests/unit/test_activelook.py` |
| Ingest fabric / sonde de découverte automatique | Non câblé — les lunettes s'appairent manuellement en BLE ; pas de module d'ingest par conception |
| Pack de spécifications (`docs/partners/engo/`, 31 fichiers, 38 en récursif) | Référence R&D interne (protocole, HUD, moteurs de mise en page) — hors de l'accord partenaire limité au crédit ; pas un livrable suivi |

## Liens

- Lunettes ENGO : [engoeyewear.com](https://www.engoeyewear.com)
- Plateforme ActiveLook : [activelook.net](https://www.activelook.net)
- Programme partenaire : [ce qu’apporte un partenariat](README.fr.md)
- OpenBridge : [retour au projet](../../README.fr.md)

<sub>Les noms et logos ENGO, ActiveLook et Microoled sont des marques de leurs propriétaires respectifs et sont affichés ici dans le cadre du partenariat matériel.</sub>
