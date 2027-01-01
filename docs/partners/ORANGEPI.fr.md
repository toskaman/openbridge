> **Français** · [English](ORANGEPI.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Orange Pi × OpenBridge

<p align="center">
  <a href="http://www.orangepi.org/"><img src="../assets/readme/partner-orangepi.svg" width="100%" alt="Partenaire matériel officiel : Orange Pi (Shenzhen Xunlong Software CO., Limited, Shenzhen, Chine), fournissant un ordinateur monocarte Orange Pi 6 Plus compatible Linux et Windows pour le banc de test OpenBridge"></a>
</p>

L’automatisation inter-appareils locale-first et les bancs de test multi-OS continus s’appuient sur des ordinateurs monocartes ouverts et polyvalents plutôt que sur des hubs cloud fermés. Basé à Shenzhen en Chine, [Orange Pi](http://www.orangepi.org/) (`Shenzhen Xunlong Software CO., Limited`) conçoit des ordinateurs monocartes et cartes de développement open source, dont l’[Orange Pi 6 Plus](http://www.orangepi.org/html/hardWare/computerAndMicrocontrollers/details/Orange-Pi-6-Plus.html) compatible Linux et Windows. Pour soutenir l’interopérabilité matérielle open source et la validation sur banc multi-OS, Orange Pi a convenu le 2026-12-24 de fournir un échantillon **Orange Pi 6 Plus** pour le banc de test OpenBridge ; l’échantillon a été expédié le 2026-12-31 par envoi suivi China Post (pas encore reçu ; aucun résultat sur matériel réel revendiqué avant réception).

[Découvrir Orange Pi](http://www.orangepi.org/) · [Page produit Orange Pi 6 Plus](http://www.orangepi.org/html/hardWare/computerAndMicrocontrollers/details/Orange-Pi-6-Plus.html).

| Matériel | Rôle dans OpenBridge |
|---|---|
| **Orange Pi 6 Plus** (ordinateur monocarte / carte de développement compatible Linux et Windows ; convenu le 2026-12-24, expédié le 2026-12-31 via China Post, en attente de réception) | Hôte ordinateur monocarte sur le banc de test OpenBridge pour la réception matérielle et l’inspection des interfaces, la mise en route sous Linux et Windows, la validation du runtime OpenBridge et de l’automatisation inter-appareils, les exécutions sur banc CI/CD continu, la rédaction d’un connecteur et d’un guide d’intégration MIT/Apache-2.0, ainsi que des retours d’ingénierie structurés. |

## Résumé

Partenaire matériel (`Shenzhen Xunlong Software CO., Limited`, Shenzhen, Chine) fournissant un ordinateur monocarte Orange Pi 6 Plus compatible Linux et Windows pour le banc de test OpenBridge. Convenu le 2026-12-24 ; échantillon expédié le 2026-12-31 par envoi suivi China Post ; pas encore reçu, aucun résultat sur matériel réel revendiqué avant réception.

## Statut

| Étape | Statut |
|---|---|
| Partenariat convenu avec Shenzhen Xunlong Software CO., Limited (Shenzhen, Chine) | Terminé, 24 déc. 2026 |
| Expédition suivie via China Post de l’échantillon Orange Pi 6 Plus | Expédié, 31 déc. 2026 — pas encore reçu ; aucun résultat sur matériel réel revendiqué avant réception |
| Réception matérielle et inspection des interfaces, mise en route Linux et Windows, et validation du runtime OpenBridge / banc CI/CD continu | Planifié (démarrage dès l’arrivée de l’Orange Pi 6 Plus sur le banc de test) |
| Connecteur et guide d’intégration MIT/Apache-2.0, retour d’ingénierie et visibilité en vidéo de démonstration / hackathon | Planifié après vérification physique sur le banc de test |

## Périmètre prévu sur le banc de test (en attente de réception du matériel)

L’échantillon **Orange Pi 6 Plus** a été expédié le 2026-12-31 par envoi suivi China Post et n’est pas encore arrivé. **Aucun résultat de test n’est revendiqué avant l’arrivée effective du matériel.** Dès réception de la carte sur le banc de test OpenBridge, notre évaluation portera sur :

- **Réception matérielle et inspection des interfaces :** documenter la révision matérielle reçue, l’alimentation, les interfaces d’entrées/sorties embarquées et l’identification système à l’arrivée physique sur le banc.
- **Mise en route Linux et Windows :** valider l’installation propre des systèmes d’exploitation, la stabilité au démarrage, le réseau, la prise en charge des périphériques et l’administration locale sous Linux et sous Windows.
- **Validation du runtime OpenBridge et du banc CI/CD continu :** déployer OpenBridge localement sur l’Orange Pi 6 Plus pour des flux d’automatisation inter-appareils et intégrer la carte au banc de test CI/CD continu multi-OS.
- **Connecteur MIT/Apache-2.0 et guide d’intégration :** publier un connecteur sous licence permissive (MIT / Apache-2.0) accompagné d’un guide d’installation reproductible couvrant la configuration Linux et Windows sur l’Orange Pi 6 Plus.
- **Retour d’ingénierie :** partager des retours d’ingénierie structurés et reproductibles ainsi que des observations vérifiées sur matériel réel avec Shenzhen Xunlong Software CO., Limited.
- **Vidéo de démonstration et visibilité hackathon :** présenter la vraie carte Orange Pi 6 Plus exécutant OpenBridge dans les vidéos de démonstration et les hackathons physiques une fois la validation matérielle terminée.

## Ce à quoi OpenBridge s’est engagé

- Créditer Orange Pi comme partenaire matériel officiel, avec des liens vers [orangepi.org](http://www.orangepi.org/) et la page produit [Orange Pi 6 Plus](http://www.orangepi.org/html/hardWare/computerAndMicrocontrollers/details/Orange-Pi-6-Plus.html), dans le README, le rapport de compatibilité matérielle, la page partenaire et le site du projet (vérifié en CI, voir [COMMITMENTS.fr.md](COMMITMENTS.fr.md)).
- Ne jamais publier ni revendiquer de résultats de test, de mesures ou de variantes matérielles qui n’ont pas été vérifiés physiquement sur la vraie Orange Pi 6 Plus après réception sur le banc de test.
- Partager les retours d’ingénierie vérifiés, la documentation d’intégration reproductible et les médias de démonstration avec Shenzhen Xunlong Software CO., Limited une fois les tests terminés.

## Checklist média & visibilité (à réception du matériel)

Utiliser cette checklist avant de publier des démonstrations, photos ou vidéos sur banc dès réception de l’Orange Pi 6 Plus sur le banc de test :

- [ ] **Liens partenaire dans les descriptions :** inclure `http://www.orangepi.org/` et `http://www.orangepi.org/html/hardWare/computerAndMicrocontrollers/details/Orange-Pi-6-Plus.html` dans la description des vidéos de démo OpenBridge mettant en scène l’Orange Pi 6 Plus.
- [ ] **Capture de démo sur matériel réel :** enregistrer des séquences réelles de la mise en route Linux et Windows, de l’automatisation inter-appareils OpenBridge et de l’exécution sur banc CI/CD sur l’Orange Pi 6 Plus, et intégrer le crédit **Orange Pi** dans la liste des partenaires.
- [ ] **Partage partenaire :** transmettre les clips de démonstration finaux, photos et liens de retours d’ingénierie à Shenzhen Xunlong Software CO., Limited une fois la vérification sur matériel réel terminée.

**Extrait prêt à coller pour la description YouTube :**

> Partenaire matériel : Orange Pi (ordinateur monocarte Orange Pi 6 Plus)
> Site web : http://www.orangepi.org/ | Produit : http://www.orangepi.org/html/hardWare/computerAndMicrocontrollers/details/Orange-Pi-6-Plus.html

## Checklist YouTube & vidéo de démo (à réception du matériel)

Utiliser cette checklist lors du tournage de la prochaine vidéo de démo OpenBridge et de la mise à jour des liens vidéo après réception de l’Orange Pi 6 Plus :

- [ ] **Ligne de description YouTube :** inclure `• Orange Pi, Ordinateur monocarte Orange Pi 6 Plus compatible Linux et Windows (expédié le 2026-12-31, pas encore reçu) : http://www.orangepi.org/ | http://www.orangepi.org/html/hardWare/computerAndMicrocontrollers/details/Orange-Pi-6-Plus.html` (ou la ligne anglaise `• Orange Pi, Orange Pi 6 Plus single-board computer supporting Linux and Windows (shipped 2026-12-31, not received yet): http://www.orangepi.org/ | http://www.orangepi.org/html/hardWare/computerAndMicrocontrollers/details/Orange-Pi-6-Plus.html`) dans la description YouTube sous les partenaires matériels officiels (voir le modèle complet dans [CO_MARKETING.fr.md](CO_MARKETING.fr.md)).
- [ ] **Film et séquences matérielles :** ajouter le logo **Orange Pi** à la liste des partenaires et enregistrer de vraies séquences de l’Orange Pi 6 Plus exécutant OpenBridge sous Linux et Windows dès que la carte est arrivée et testée, puis partager les clips vidéo mis à jour avec Orange Pi.
- [ ] **Mise à jour des liens vidéo GitHub :** à chaque publication de la nouvelle vidéo YouTube, mettre à jour l’URL de la vidéo de démo dans `README.md`, `README.fr.md`, `site/index.html`, `site/brief.html`, `docs/START_HERE.md` et `docs/START_HERE.fr.md`.

## Contact

Pour la coordination du partenariat, les ressources média ou le suivi technique relatif à cette évaluation, contacter [info@lepcpro.fr](mailto:info@lepcpro.fr).
