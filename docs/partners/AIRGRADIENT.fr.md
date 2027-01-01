> **Français** · [English](AIRGRADIENT.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# AirGradient × OpenBridge

<p align="center">
  <a href="https://www.airgradient.com"><img src="../assets/readme/partner-airgradient.svg" width="100%" alt="Partenaire matériel officiel : AirGradient, kit AirGradient ONE Indoor Monitor I-9PSL-DE (SKU #I-9PSL-DE_kit)"></a>
</p>

**[AirGradient](https://www.airgradient.com)** est un partenaire matériel d’OpenBridge. AirGradient fabrique des capteurs de qualité de l’air open source : conceptions matérielles ouvertes, firmware ouvert et API locale documentée directement sur le capteur.

| Matériel | Rôle dans OpenBridge |
|---|---|
| **[AirGradient ONE Indoor Monitor I-9PSL-DE (kit DIY Display Edition, SKU #I-9PSL-DE_kit)](https://www.airgradient.com/shop/#!/AirGradient-ONE-Indoor-Monitor-I-9PSL-Kit/p/594725501)** | Capteur intérieur sur ESP32-C3 : PM1 / PM2,5 / PM10, indices CO₂, COV et NOx, température et humidité, avec écran OLED et barre LED. Conservé de façon permanente sur le banc de test de référence OpenBridge (prêt d’évaluation long terme pour la R&D). Objectif : faire de la qualité de l’air une source qu’OpenBridge lit sur le réseau local et transforme en alertes et automatisations approuvées par le propriétaire. |

## Résumé

Capteur de qualité de l'air open source (kit AirGradient ONE I-9PSL-DE, reçu le 2026-12-10, prêt R&D longue durée). Banc REST et UART fait le 2026-12-10. MQTT hors ligne en direct observé sur le broker du banc le 2026-12-22 ; son fichier de preuve n’est pas encore publié, il n’est donc pas compté comme vérifié.

## Ce que nous construisons

1. **Découverte et mesures REST locales.** Trouver le capteur sur le réseau local (il s’annonce en mDNS) et lire ses valeurs actuelles depuis son API locale (`/measures/current`), sans compte cloud.
2. **MQTT local hors ligne.** Le moniteur publie aussi chaque relevé sur `airgradient/readings/<serialno>` ; OpenBridge découvre ce sujet et inscrit le moniteur dans le graphe d’appareils en lecture seule, entièrement hors ligne et sans dépendance cloud. Les réglages restent sur la voie REST locale : le MQTT est ici un canal de lecture, jamais un canal de commande.
3. **La qualité de l’air sur chaque écran.** Afficher les mesures sur la TV, la montre, le téléphone ou les lunettes ENGO, et sous forme de boutons ou de lignes d’état dans les [contrôles personnalisés](../CUSTOM_CONTROLS.fr.md).
4. **Alertes et automatisations, avec consentement.** Par exemple un rappel sur la montre quand le CO₂ monte, ou l’aspirateur robot et un purificateur programmés selon les particules fines. Chaque action passe toujours par l’approbation et la relecture.
5. **Lecture seule par défaut.** L’API locale reste strictement en lecture seule (`/measures/current`) par défaut ; les écritures de réglages (`PUT /config` pour la barre LED, l’affichage ou la calibration) restent hors périmètre tant qu’elles ne sont pas validées sur matériel réel et explicitement demandées.
6. **Documentation des pinouts.** Documenter les pinouts matériels ESP32-C3 / I-9PSL-DE et les connexions relevées sur le kit assemblé.
7. **Stress-tests UART, REST local et MQTT & fiabilité longue durée.** Exécuter des stress-tests reproductibles sur les voies UART, REST local et MQTT hors ligne, suivis de tests de fiabilité longue durée sur le banc de test de référence.

## État

| Étape | État |
|---|---|
| Partenariat conclu | Fait, 25 novembre 2026 |
| Expédié | Fait, 26 novembre 2026 (envoi suivi) |
| AirGradient ONE I-9PSL-DE (`#I-9PSL-DE_kit`) reçu et assemblé | Fait, 10 décembre 2026 (enregistré sur le banc de test de référence — prêt d’évaluation long terme ; modules SHT40/SGP41 absents du colis) |
| Adaptateur API locale, mDNS `_airgradient._tcp`, stress-test REST & UART passif et dossier de preuve | Fait, 10 décembre 2026 (`387/387` reqs REST OK, `20` lignes UART, `led_bar_test` + Undo exact, [preuves](../evidence/airgradient-one-10dec.md)) |
| Consentement, relecture et Undo exact depuis le W6 | Fait, 21 décembre 2026 (deux exécutions, `/config` de l’appareil relu indépendamment, [preuve](../evidence/airgradient-phase4-21dec.md)) |
| Découverte et ingestion MQTT câblées (`airgradient/readings/<serialno>` -> graphe d’appareils, lecture seule) | Fait, 10 déc. 2026 (broker en boucle locale ; `tests/fabric/test_mqtt_airgradient.py`) |
| Exécution MQTT locale hors ligne sur un vrai broker | Observée le 2026-12-22, fichier de preuve en attente : le moniteur pointé vers le broker Mosquitto du banc (identifiant et liste de droits, sans cloud), les mesures sont arrivées sur son sujet `airgradient/readings/…` environ une fois par minute. Aucun fichier de preuve daté n’est encore publié : ce n’est donc pas compté comme une exécution vérifiée. L’essai précédent, le 2026-12-21, n’avait rien reçu ([preuve](../evidence/airgradient-phase4-21dec.md)) |
| Soak MQTT de plusieurs heures | Démarré le 2026-12-22 ; aucun résultat publié pour l’instant |
| Rapport de premier jalon à AirGradient | Pas encore envoyé. Il reprendra les résultats REST et UART et la preuve MQTT |
| Entrée dans le [rapport de compatibilité matérielle](../HARDWARE_TEST_MATRIX.md) | Fait (`airgradient-one-01` enregistré dans [DEVICE_EVIDENCE.json](../DEVICE_EVIDENCE.json)) |

**Suivi, 2027-01-01.** Soak MQTT W6 (2026-12-22 au 2026-12-23) : `574/574` messages sur `9,97 h`, un seul écart de `1570 s` (`#43`→`#44`), boot `0/0`, `2` reconnexions `EOFError` le 2026-12-24, SHT40/SGP41 absents ; contrôle en direct du 2027-01-01 : REST HTTP `200`, UART `767 B` via Kalea, publication MQTT en direct OK ([preuve](../evidence/airgradient-mqtt-2027-01-01.md)).

Comme pour chaque appareil, rien n’est revendiqué avant d’être vérifié sur le matériel réel. Les valeurs d’exemple montrées dans les illustrations sont étiquetées comme exemples.

## Ce à quoi OpenBridge s’est engagé

Ces engagements sont suivis dans [partners.json](partners.json) et vérifiés en CI ([COMMITMENTS.md](COMMITMENTS.fr.md)), afin qu’ils ne puissent pas disparaître silencieusement.

1. **Crédit partenaire et visibilité GitHub.** AirGradient est inscrit comme partenaire matériel dans la section partenaires du README ([github.com/toskaman/openbridge](https://github.com/toskaman/openbridge)), avec des liens vers airgradient.com et vers la page produit du kit AirGradient ONE I-9PSL-DE (`#I-9PSL-DE_kit`), ainsi que logo et lien sur le profil GitHub du mainteneur ([github.com/toskaman](https://github.com/toskaman)).
2. **Crédit dans le dépôt et les rapports.** AirGradient est crédité dans le [README](../../README.fr.md), le [guide d’installation](../QUICKSTART.fr.md), le [rapport de compatibilité matérielle](../HARDWARE_TEST_MATRIX.md) et sur le site du projet.
3. **Driver natif, documentation des pinouts et validation sur banc.** Driver natif OpenBridge (REST local `/measures/current` en lecture seule par défaut + MQTT local hors ligne), documentation des pinouts, stress-tests UART / REST local / MQTT et tests de fiabilité longue durée sur le banc de test de référence.
4. **Rapport de premier jalon.** Envoi d’un rapport technique complet à AirGradient à l’atteinte du premier jalon.
5. **Vidéos de démonstration et hackathons physiques.** Présence de l’AirGradient ONE sur matériel réel dans les vidéos de démonstration OpenBridge et les hackathons physiques.
6. **Gouvernance marque et co-marketing.** Encadrée par [CO_MARKETING.fr.md](CO_MARKETING.fr.md) ([CO_MARKETING.md](CO_MARKETING.md)). Le logo (`partner-airgradient.svg`) et cette page partenaire sont publiés dans le cadre du kit matériel open source ; AirGradient a confirmé l’utilisation de son logo et de ses liens le 16 décembre 2026 (voir la section « Autorisation média » ci-dessous).

## Autorisation média

Confirmée le 16 décembre 2026 par AirGradient à l’auteur d’OpenBridge : **OpenBridge peut utiliser le logo
AirGradient et les liens vers airgradient.com et le kit AirGradient ONE I-9PSL-DE** dans le README, la
documentation, le site du projet et les vidéos de démonstration OpenBridge. Les résultats de test présentés avec le
logo restent limités à ce qui a été mesuré sur le matériel réel.

## Contact

info@lepcpro.fr (anglais ou français).
