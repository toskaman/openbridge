> **Français** · [English](ELMICRO.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# ELMICRO Computer × OpenBridge

<p align="center">
  <a href="https://elmicro.com/"><img src="../assets/readme/partner-elmicro.svg" width="100%" alt="Partenaire matériel officiel : ELMICRO Computer (Leipzig, Allemagne), fournissant un ensemble adaptateur interface USB-vers-CAN LAWICEL CANUSB avec câble OBD-II depuis son fonds de soutien Open-Source pour le banc de test OpenBridge"></a>
</p>

Le diagnostic et la télémétrie sur bus CAN industriel et automobile doivent rester accessibles via des interfaces locales ouvertes et déterministes, sans dépendre d’écosystèmes cloud fermés. Basé à Leipzig en Allemagne, [ELMICRO Computer](https://elmicro.com/) (`ELMICRO Computer GmbH & Co. KG`) est spécialisé dans les outils de développement embarqué et les interfaces de bus industriels, dont l’adaptateur USB-vers-CAN [LAWICEL CANUSB](https://www.canusb.com/). Pour soutenir l’interopérabilité matérielle open source, ELMICRO Computer a accepté de fournir un ensemble adaptateur interface USB-vers-CAN **LAWICEL CANUSB** avec câble OBD-II depuis son fonds de soutien Open-Source via DHL, sans obligation de retour ni de paiement (accepté le 2026-12-15 ; pas encore reçu).

[Découvrir ELMICRO Computer](https://elmicro.com/) · [Documentation produit LAWICEL CANUSB](https://www.canusb.com/).

| Matériel | Rôle dans OpenBridge |
|---|---|
| **Ensemble adaptateur interface USB-vers-CAN LAWICEL CANUSB avec câble OBD-II** (fourni depuis le fonds de soutien Open-Source d’ELMICRO Computer via DHL, sans obligation de retour ni de paiement, en attente de réception) | Pont matériel USB-vers-CAN de référence sur le banc de test OpenBridge pour Linux SocketCAN (`slcan` via `slcand` et `can-utils`), le pilote ASCII sur port COM virtuel Windows VCP (`S0..S8`, `O`, `L`, `t`/`T`), le mode de sécurité strictement passif Listen-Only (`L`) par défaut sur bus OBD-II véhicule (télémétrie vers ENGO HUD et Home Assistant), les tests d’endurance en boucle matérielle (loopback) et la validation d’un connecteur open source. |

## Résumé

Partenaire électronique allemand fournissant un adaptateur USB-vers-CAN LAWICEL CANUSB et un câble OBD-II depuis son fonds de soutien Open-Source (sans obligation de retour). Accepté le 2026-12-15 ; aucun suivi reçu, matériel pas encore arrivé, aucun résultat revendiqué.

## Statut

| Étape | Statut |
|---|---|
| Attribution depuis le fonds de soutien Open-Source convenue avec ELMICRO Computer GmbH & Co. KG (Leipzig, Allemagne) | Terminé, 15 déc. 2026 |
| Expédition via DHL de l’ensemble adaptateur USB-vers-CAN LAWICEL CANUSB avec câble OBD-II (sans obligation de retour ni de paiement) | Pas reçu. Aucune information de suivi ne nous est encore parvenue ; aucun résultat revendiqué avant réception |
| Réception sur banc, intégration Linux `slcan` / SocketCAN et pilote ASCII Windows VCP, télémétrie OBD-II Listen-Only et tests d’endurance loopback | Planifié (démarrage dès l’arrivée du kit LAWICEL CANUSB sur le banc de test) |
| Connecteur MIT/Apache-2.0, guide d’installation reproductible, retours d’ingénierie et médias partenaires autorisés | Planifié après vérification physique sur le banc de test |

## Périmètre prévu sur le banc de test (en attente de réception du matériel)

L’ensemble adaptateur interface USB-vers-CAN **LAWICEL CANUSB** avec câble OBD-II doit être expédié via DHL depuis le fonds de soutien Open-Source d’ELMICRO Computer, sans obligation de retour ni de paiement. **Aucun résultat de test n’est revendiqué avant l’arrivée effective du matériel.** Dès réception du kit sur notre banc de test OpenBridge, notre évaluation portera sur :

- **Réception matérielle et inspection des interfaces :** documenter la révision matérielle LAWICEL CANUSB reçue, l’énumération USB série FTDI, le brochage DB9 et le câblage de l’adaptateur OBD-II à réception.
- **Linux SocketCAN (`slcan` via `slcand` et `can-utils`) :** valider l’attachement noyau `slcan` avec `slcand`, la configuration des débits binaires, l’activation de l’interface réseau `can0` ainsi que la capture et l’inspection de trames via `can-utils` (`candump`, `cansniffer` et `cansend` sur boucle de banc isolée).
- **Pilote ASCII sur port COM virtuel Windows VCP (`S0..S8`, `O`, `L`, `t`/`T`) :** concevoir et vérifier le cadrage série déterministe sur le pilote port COM virtuel Windows (VCP) avec le jeu de commandes ASCII LAWICEL (`S0..S8` pour la sélection du débit, `O` ouverture normale, `L` ouverture en écoute seule et décodage des trames standard 11 bits `t` et étendues 29 bits `T`).
- **Mode de sécurité strict Listen-Only (`L`) par défaut sur bus OBD-II véhicule :** imposer le mode Listen-Only (`L`) par défaut lors de toute connexion à un bus OBD-II véhicule afin de garantir un comportement strictement passif (aucun arbitrage ni acquittement ACK sur le bus), avec routage local de la télémétrie décodée vers **ENGO HUD** et **Home Assistant**.
- **Tests d’endurance en boucle matérielle (loopback soak tests) :** exécuter des tests d’endurance continus sur plusieurs heures en boucle CAN matériel-à-matériel sur banc isolé pour mesurer le débit de trames, la stabilité d’horodatage, la tenue des tampons et l’absence de perte sur les paliers de débit (`S0..S8`).
- **Connecteur open source et guide d’installation reproductible :** publier un connecteur sous licence permissive (MIT / Apache-2.0) accompagné d’un guide d’installation reproductible étape par étape couvrant Linux (`slcand` / `can-utils`), la configuration port COM Windows VCP et le câblage passif sécurisé OBD-II.
- **Retours d’ingénierie et autorisation média :** partager les retours d’ingénierie structurés et la télémétrie vérifiée sur banc avec ELMICRO Computer, et coordonner les photos produit autorisées et séquences de démonstration mettant en valeur le LAWICEL CANUSB avec OpenBridge.

## Ce à quoi OpenBridge s’est engagé

- Créditer ELMICRO Computer comme partenaire matériel officiel, avec des liens vers [elmicro.com](https://elmicro.com/) et [canusb.com](https://www.canusb.com/), dans le README, le rapport de compatibilité matérielle, la page partenaire et le site du projet (vérifié en CI, voir [COMMITMENTS.fr.md](COMMITMENTS.fr.md)).
- Ne jamais publier ni revendiquer de résultats de test, de mesures ou de télémétrie qui n’ont pas été obtenus sur le vrai matériel LAWICEL CANUSB après réception sur le banc de test.
- Respecter les autorisations média convenues avec le partenaire et partager les retours d’ingénierie, liens de documentation et médias de démonstration avec ELMICRO Computer pour une visibilité mutuelle.

## Checklist média & visibilité (à réception du matériel)

Utiliser cette checklist avant de publier des démonstrations, photos ou vidéos sur banc dès réception du kit LAWICEL CANUSB sur le banc de test :

- [ ] **Liens partenaire dans les descriptions :** inclure `https://elmicro.com/` et `https://www.canusb.com/` dans la description des vidéos de démo OpenBridge mettant en scène l’adaptateur LAWICEL CANUSB.
- [ ] **Capture de démo sur matériel réel :** enregistrer des séquences réelles sous Linux `slcan` (`slcand` / `can-utils`) et Windows VCP ASCII (`S0..S8`, `O`, `L`, `t`/`T`), des tests d’endurance loopback et de la télémétrie passive Listen-Only (`L`) vers ENGO HUD / Home Assistant, et intégrer le crédit **ELMICRO Computer / LAWICEL CANUSB** dans la liste des partenaires.
- [ ] **Autorisation média et partage partenaire :** confirmer l’autorisation média avec ELMICRO Computer et transmettre les clips de démonstration finaux, photos et liens de retours d’ingénierie afin qu’ELMICRO Computer puisse les réutiliser sur son site web et ses canaux de communication.

**Extrait prêt à coller pour la description YouTube :**

> Partenaire matériel : ELMICRO Computer (interface USB-vers-CAN LAWICEL CANUSB)
> Sites web : https://elmicro.com/ | https://www.canusb.com/

## Checklist YouTube & vidéo de démo (à réception du matériel)

Utiliser cette checklist lors du tournage de la prochaine vidéo de démo OpenBridge et de la mise à jour des liens vidéo après réception du kit LAWICEL CANUSB :

- [ ] **Ligne de description YouTube :** inclure `• ELMICRO Computer, Ensemble adaptateur interface USB-vers-CAN LAWICEL CANUSB avec câble OBD-II (fonds de soutien Open-Source, expédition en cours) : https://elmicro.com/ | https://www.canusb.com/` (ou la ligne anglaise `• ELMICRO Computer, LAWICEL CANUSB USB-to-CAN interface adapter set with OBD-II cable (Open-Source support pool, shipping in progress): https://elmicro.com/ | https://www.canusb.com/`) dans la description YouTube sous les partenaires matériels officiels (voir le modèle complet dans [CO_MARKETING.fr.md](CO_MARKETING.fr.md)).
- [ ] **Film et séquences matérielles :** ajouter le logo **ELMICRO Computer / LAWICEL CANUSB** à la liste des partenaires et enregistrer de vraies séquences de télémétrie CAN et de tests d’endurance loopback sur matériel réel dès l’arrivée du kit, puis partager les clips vidéo mis à jour avec ELMICRO Computer.
- [ ] **Mise à jour des liens vidéo GitHub :** à chaque publication de la nouvelle vidéo YouTube, mettre à jour l’URL de la vidéo de démo dans `README.md`, `README.fr.md`, `site/index.html`, `site/brief.html`, `docs/START_HERE.md` et `docs/START_HERE.fr.md`.
