> **Français** · [English](CHINAPC.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# ChinaPC × OpenBridge

<p align="center">
  <a href="https://szboxking.com"><img src="../assets/readme/partner-chinapc.svg" width="100%" alt="Partenaire matériel officiel : ChinaPC, mini-PC W6 (Celeron N3450) avec un Sonoff ZBDongle-E, un capteur d’ouverture Zigbee et une prise connectée"></a>
</p>

**[ChinaPC](https://szboxking.com)** est un partenaire matériel d’OpenBridge. ChinaPC vend des mini-PC et du matériel Home Assistant. ChinaPC a envoyé à OpenBridge un mini-PC W6, à conserver sur le banc de test après l’évaluation, avec un kit Zigbee pour le tester comme hôte Home Assistant. Le kit complet a été reçu, prise connectée comprise. **Aujourd’hui, le W6 tourne sous Windows 10 avec OpenBridge, Mosquitto et Zigbee2MQTT. Home Assistant OS y tourne dans une machine virtuelle depuis le 2026-12-30 :** les phases 1, 2 et 4 ci-dessous ont réussi, la coupure de courant reste à faire.

| Matériel | Rôle dans OpenBridge |
|---|---|
| **Mini-PC ChinaPC W6 (Intel Celeron N3450)** | Aujourd’hui : serveur OpenBridge et Zigbee2MQTT du banc de test (Windows 10) et, depuis le 2026-12-30, Home Assistant OS dans une machine virtuelle, piloté par OpenBridge. Prévu : Home Assistant OS démarré directement depuis une clé USB pour le test de coupure de courant. |
| **Sonoff ZBDongle-E** (EFR32MG21) | Coordinateur Zigbee, utilisé par ZHA ou par Zigbee2MQTT, jamais par les deux en même temps. |
| **Un capteur d’ouverture Zigbee et une prise connectée Zigbee** (avec une lampe branchée dessus) | Le scénario de test : la porte s’ouvre, la prise de la lampe s’allume et son nouvel état est relu. |

## Résumé

Mini-PC ChinaPC W6 (Celeron N3450) avec coordinateur Zigbee Sonoff ZBDongle-E, capteur d'ouverture et prise connectée. Kit expédié le 2026-12-11 et reçu en entier. Le W6 est en service sur le banc depuis son premier audit (2026-12-16), sous Windows 10 ; les phases 1, 2 et 4 ont réussi le 2026-12-30 avec Home Assistant OS dans une machine virtuelle, et la coupure de courant n’est pas exécutée.

## Plan d’évaluation

Convenu avec ChinaPC et suivi dans le [ticket #243](https://github.com/toskaman/openbridge/issues/243). Chaque phase se déroule seule, sur le vrai W6, dans cet ordre :

1. **Home Assistant OS + ZHA.** Automatisation `capteur d’ouverture → prise connectée` ; la lampe est vue allumée et le nouvel état de la prise est relu.
2. **Home Assistant OS + Zigbee2MQTT + Mosquitto**, sur la même ZBDongle-E et les mêmes appareils, après l’arrêt de ZHA. Même scénario, puis comparaison de ZHA et Zigbee2MQTT : latence, stabilité, firmware du coordinateur (EmberZNet / adaptateur `ember` dans Zigbee2MQTT 2.x).
3. **Coupure de courant et redémarrage automatique.** Couper l’alimentation, la rétablir : le W6 doit démarrer seul (BIOS *Restore on AC Power Loss*), la ZBDongle-E doit revenir et l’automatisation doit fonctionner de nouveau sans intervention.
4. **OpenBridge par-dessus**, une fois Home Assistant autonome : consentement explicite, relecture indépendante de l’état, annulation exacte et refus de sécurité.

Puis deux rapports : **[Jour 14](chinapc/DAY_14_REPORT.md)** et **[Jour 30](chinapc/DAY_30_REPORT.md)**. Pour reproduire chaque étape : [guide de reproductibilité W6](chinapc/W6_REPRODUCIBILITY.md). Le runner qui mesure et journalise chaque phase : `python -m dev.w6_eval` ([ce qu’il fait](chinapc/README.md#the-runner)).

## État

| Étape | État |
|---|---|
| Partenariat confirmé par ChinaPC | Fait, plan d’évaluation ouvert le 30 novembre 2026 ([#243](https://github.com/toskaman/openbridge/issues/243)) |
| W6, ZBDongle-E, capteur d’ouverture et prise connectée reçus | Fait. Expédié le 2026-12-11 ; le kit complet est en main, prise connectée comprise (confirmé par le propriétaire le 2026-12-28). Le jour exact de réception n’a pas été noté ; le premier audit du W6 est daté du 2026-12-16 ([rapport Windows 10](chinapc/windows10/W6_WINDOWS10_REPORT.fr.md)) |
| W6 en service sur le banc | Fait, sous Windows 10 (`DESKTOP-MO9NGSS`) : OpenBridge, Mosquitto et Zigbee2MQTT ([preuve, 18 déc.](../evidence/chinapc-w6-18dec.md)). Depuis le 2026-12-30, Home Assistant OS 18.4 y tourne aussi dans une machine virtuelle ([relevé](../evidence/chinapc-haos-vm-30dec.md)) et est relié à Zigbee2MQTT |
| BIOS et alimentation | BIOS `American Megatrends Inc. HL0201` (`2026-09-14`) relevé ; *Restore on AC Power Loss → Power On* et sa photo d’écran restent à faire |
| Réseau | Réservation DHCP statique active. OpenBridge n’écoute qu’en boucle locale. Le port MQTT `1883` a une écoute LAN authentifiée (identifiant par utilisateur et liste de droits) depuis le 2026-12-22 |
| Zigbee | ZBDongle-E sur `COM3`, pilotée par Zigbee2MQTT 2.x (adaptateur `ember`) ; `SNZB-04P` (contact de porte) et `SNZB-03P` (mouvement) appairés ([preuve, 21 déc.](../evidence/sonoff-w6-21dec.md)). La prise connectée, une SONOFF `S60ZBTPF`, a été appairée le 2026-12-30 |
| Phase 1 : Home Assistant OS + ZHA | **Réussie le 2026-12-30 :** 10 ouvertures de porte sur 10 vérifiées, en 112 à 405 ms, dans une machine virtuelle, solution acceptée par ChinaPC pour les premiers tests fonctionnels. L’automatisation a aussi refonctionné après un arrêt brutal de la machine virtuelle, une coupure de courant simulée ([preuve](../evidence/chinapc-phase1-30dec.md)) |
| Phase 2 : Zigbee2MQTT + Mosquitto, comparé à ZHA | **Mesure Zigbee2MQTT réussie le 2026-12-30 :** 10 ouvertures de porte sur 10 vérifiées, en 48 à 59 ms. Deux mesures précédentes du même jour ont échoué (5 et 9 sur 10) à cause de l’outil de test d’OpenBridge, corrigé depuis ([preuve](../evidence/chinapc-phase2-30dec.md)). Délai médian de 52 ms, contre 152 ms avec ZHA le même jour, dans des conditions qui n’étaient pas identiques ([comparaison](../evidence/chinapc-phase1-30dec.md)) |
| Phase 3 : coupure de courant et redémarrage automatique | Non exécutée. Convenu avec ChinaPC : évaluée à part, sur un autre disque ou un autre W6 |
| Phase 4 : OpenBridge de bout en bout | **Réussie le 2026-12-30, 2 mesures sur 2,** sur la vraie prise à travers Home Assistant et Zigbee2MQTT : refus sans consentement, changement avec relecture indépendante, Undo exact, refus de sécurité ([preuve](../evidence/chinapc-phase4-30dec.md)). Les mêmes contrôles avaient réussi le 2026-12-21 avec l’AirGradient ONE ([preuve](../evidence/airgradient-phase4-21dec.md)). Non exécutée sous ZHA |
| Rapport Jour 14 | En cours : [rédigé sur le vrai déploiement Windows](chinapc/DAY_14_REPORT.md), phases 1, 2 et 4 réussies, phase 3 (coupure de courant) non exécutée |
| Rapport Jour 30 | En cours, non clos ([brouillon](chinapc/DAY_30_REPORT.md)) |
| Entrée dans le [rapport de compatibilité matérielle](../HARDWARE_TEST_MATRIX.md) | Inscrit comme partenaire ; les lignes de test ne sont ajoutées qu’une fois une exécution sur le vrai W6 réussie |

Comme pour chaque appareil, rien n’est revendiqué avant d’être vérifié sur le matériel réel. Les tests automatisés du runner utilisent un Home Assistant simulé et un broker simulé ; ils testent le runner, pas le W6, et ne sont jamais comptés comme résultats. Dernière exécution émulée (`SIMULATED`, 2026-12-20) : `pytest tests/unit/test_w6_eval_emulated.py tests/unit/test_partner_commitments.py -q` (`61 passed, 95 subtests passed`).

## Ce à quoi OpenBridge s’est engagé

Ces engagements sont suivis dans [partners.json](partners.json) et vérifiés en CI ([COMMITMENTS.md](COMMITMENTS.fr.md)), afin qu’ils ne puissent pas disparaître silencieusement.

1. **Crédit partenaire.** ChinaPC est inscrit comme partenaire matériel, avec un lien vers szboxking.com, dans le [README](../../README.fr.md), le [guide d’installation](../QUICKSTART.fr.md), le [rapport de compatibilité matérielle](../HARDWARE_TEST_MATRIX.md) et sur le site du projet.
2. **L’évaluation ouverte.** Les quatre phases ci-dessus, exécutées sur le vrai W6, publiées dans les rapports [Jour 14](chinapc/DAY_14_REPORT.md) et [Jour 30](chinapc/DAY_30_REPORT.md), échecs inclus.
3. **Le W6 reste sur le banc.** Une fois évalué, il continue à faire tourner les tests Home Assistant d’OpenBridge sur les versions suivantes.

## Contact

info@lepcpro.fr (anglais ou français).
