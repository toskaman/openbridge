> **Français** · [English](THERMOCERAM.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# ThermoCeram × OpenBridge

<p align="center">
  <a href="https://thermoceram.fr/?ref=openbridge-github"><img src="../assets/readme/partner-thermoceram.svg" width="100%" alt="Partenaire matériel officiel : ThermoCeram, spécialiste français des radiateurs électriques connectés à inertie sèche mettant à disposition une unité en prêt R&D longue durée pour le banc de test OpenBridge"></a>
</p>

Le chauffage électrique n’a pas besoin de dépendre d’écosystèmes cloud fermés pour être intelligent, efficace et réactif. Basé en France, [ThermoCeram](https://thermoceram.fr/?ref=openbridge-github) est spécialisé dans les radiateurs électriques connectés à inertie sèche conçus pour un confort thermique stable et durable. Plutôt que de laisser inutilisée une unité 100 % fonctionnelle présentant un léger impact esthétique lié au transport, ThermoCeram met un radiateur à disposition en prêt R&D permanent longue durée sur le banc de test français d’OpenBridge.

[Découvrir les radiateurs électriques connectés à inertie sèche ThermoCeram](https://thermoceram.fr/?ref=openbridge-github).

| Matériel | Rôle dans OpenBridge |
|---|---|
| **Radiateur électrique connecté à inertie sèche** (prêt R&D permanent longue durée, léger impact esthétique transport, 100 % fonctionnel, reçu le 2026-12-22, inspection sur banc planifiée) | Actionneur thermique local de référence sur le banc de test français d’OpenBridge pour la régulation thermique locale sans cloud (LAN / MQTT / Matter) pilotée par des capteurs et des PC, les tests CI Windows et Linux, la validation d’un connecteur open source et la télémétrie d’ingénierie reproductible. |

## Résumé

Radiateur électrique connecté à inertie sèche français (`Alice blanc 2 000 W / TC-AL2000H-W`, prêt R&D longue durée, GLS `00LJOUBN`). Reçu le 2026-12-22 ; inspection et tests LAN/MQTT/Matter planifiés, aucun résultat revendiqué avant mesure.

## Statut

| Étape | Statut |
|---|---|
| Prêt R&D permanent longue durée convenu avec ThermoCeram (France) | Terminé |
| Confirmation du modèle et expédition de l’unité 100 % fonctionnelle (léger impact esthétique transport) | Reçu (confirmé par le propriétaire le 2026-12-22 ; modèle confirmé Alice blanc 2 000 W `TC-AL2000H-W`, GLS `00LJOUBN` ; inspection sur banc à suivre ; aucun résultat revendiqué avant mesure) |
| Réception sur banc, régulation thermique locale LAN / MQTT / Matter, tests CI Windows/Linux et connecteur MIT/Apache-2.0 | Planifié (unité reçue le 2026-12-22 ; non encore inspectée sur le réseau ni testée) |
| Guide d’installation reproductible, publication de la télémétrie d’ingénierie et médias partenaires autorisés | Planifié après vérification physique sur le banc de test |

## Périmètre prévu sur le banc de test (reçu, inspection en attente)

> **Mise à jour du 2026-12-22 :** la réception du radiateur sur le banc de test français OpenBridge a été confirmée
> par le propriétaire. L’identification du modèle et l’inspection réseau/interfaces n’ont pas encore démarré ; tout
> ce qui suit reste planifié et aucun résultat sur matériel réel n’est revendiqué avant mesure.

Le radiateur a été **reçu** dans le cadre d’un prêt R&D permanent longue durée (réception confirmée par le propriétaire le **2026-12-22**). L’unité présente un léger impact esthétique lié au transport et reste 100 % fonctionnelle. **Aucun résultat de test n’est revendiqué avant mesure sur le matériel physique.** Maintenant que le radiateur est sur notre banc de test français OpenBridge, notre évaluation planifiée portera sur :

- **Réception matérielle et inspection des interfaces :** documenter le modèle exact confirmé, les capacités firmware, les protocoles réseau locaux ainsi que le comportement électrique et fonctionnel de référence à réception.
- **Régulation thermique locale sans cloud (LAN / MQTT / Matter) :** concevoir et valider des boucles de régulation locale en LAN, MQTT et Matter pilotées directement par des capteurs locaux et des PC, sans recourir à un service cloud externe.
- **Tests CI Windows et Linux :** intégrer des suites de tests automatisées couvrant la découverte du connecteur, la lecture d’état, l’envoi de consignes et la gestion d’erreurs sur les pipelines CI Windows et Linux.
- **Connecteur open source et guide d’installation reproductible :** publier un connecteur sous licence permissive (MIT / Apache-2.0) accompagné d’un guide d’installation reproductible étape par étape pour permettre aux développeurs et utilisateurs de répliquer l’intégration locale.
- **Télémétrie d’ingénierie :** collecter et publier une télémétrie d’ingénierie vérifiée (latence de commande, synchronisation d’état, suivi de consigne thermique et stabilité locale) issue strictement des mesures effectuées sur l’unité physique après réception.
- **Visibilité partenaire et autorisation média :** coordonner les visuels produit autorisés, démonstrations sur banc et supports de visibilité partenaire mettant en valeur le matériel ThermoCeram piloté localement avec OpenBridge.

## Ce à quoi OpenBridge s’est engagé

- Créditer ThermoCeram comme partenaire matériel, avec des liens vers [thermoceram.fr](https://thermoceram.fr/?ref=openbridge-github), dans le README, le rapport de compatibilité matérielle, la page partenaire et le site du projet (vérifié en CI, voir [COMMITMENTS.fr.md](COMMITMENTS.fr.md)).
- Ne jamais publier ni revendiquer de résultats de test, de mesures ou de télémétrie qui n’ont pas été obtenus sur le vrai radiateur après réception sur le banc de test.
- Respecter les autorisations média convenues avec le partenaire et partager les retours d’ingénierie, liens de documentation et médias de démonstration avec ThermoCeram pour une visibilité mutuelle.

## Checklist média & visibilité (à réception du radiateur)

Utiliser cette checklist avant de publier des démonstrations, photos ou vidéos sur banc dès réception du radiateur ThermoCeram sur le banc de test français :

- [ ] **Lien de suivi dans les descriptions :** inclure `https://thermoceram.fr/?ref=openbridge-youtube` dans la description des vidéos de démo OpenBridge mettant en scène le radiateur.
- [ ] **Capture de démo sur matériel réel :** enregistrer des séquences réelles de régulation thermique locale LAN / MQTT / Matter pilotée par des capteurs et des PC sans cloud, et intégrer le crédit **ThermoCeram** dans la liste des partenaires.
- [ ] **Autorisation média et partage partenaire :** confirmer l’autorisation média avec ThermoCeram et transmettre les clips de démonstration finaux, photos et liens de télémétrie afin que ThermoCeram puisse les réutiliser sur son site web et ses canaux de communication.

**Extrait prêt à coller pour la description YouTube :**

> Partenaire matériel : ThermoCeram (radiateurs électriques connectés à inertie sèche, France)
> Site web : https://thermoceram.fr/?ref=openbridge-youtube

## Checklist YouTube & vidéo de démo (à réception du radiateur)

Utiliser cette checklist lors du tournage de la prochaine vidéo de démo OpenBridge et de la mise à jour des liens vidéo après réception du radiateur ThermoCeram :

- [ ] **Ligne de description YouTube :** inclure `• ThermoCeram, radiateur électrique connecté à inertie sèche Alice blanc 2 000 W (`TC-AL2000H-W`, prêt R&D longue durée reçu le 2026-12-22, GLS `00LJOUBN`, inspection sur banc planifiée) : https://thermoceram.fr/` (ou la ligne anglaise `• ThermoCeram, Connected dry-inertia electric radiator (R&D long-term loan received 2026-12-22, bench intake planned): https://thermoceram.fr/`) dans la description YouTube sous les partenaires matériels officiels (voir le modèle complet dans [CO_MARKETING.fr.md](CO_MARKETING.fr.md)).
- [ ] **Film et séquences matérielles :** ajouter le logo **ThermoCeram** à la liste des partenaires et enregistrer de vraies séquences de régulation thermique sur matériel réel dès l'arrivée du radiateur, puis partager les clips vidéo mis à jour avec Pierre Leblanc / ThermoCeram.
- [ ] **Mise à jour des liens vidéo GitHub :** à chaque publication de la nouvelle vidéo YouTube, mettre à jour l'URL de la vidéo de démo dans `README.md`, `README.fr.md`, `site/index.html`, `site/brief.html`, `docs/START_HERE.md` et `docs/START_HERE.fr.md`.
