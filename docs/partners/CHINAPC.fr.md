> **Français** · [English](CHINAPC.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# ChinaPC × OpenBridge

<p align="center">
  <a href="https://szboxking.com"><img src="../assets/readme/partner-chinapc.svg" width="100%" alt="Partenaire matériel officiel : ChinaPC, mini-PC W6 (Celeron N3450) avec un Sonoff ZBDongle-E pour Home Assistant et Zigbee"></a>
</p>

**[ChinaPC](https://szboxking.com)** est un partenaire matériel d’OpenBridge. ChinaPC vend des mini-PC et du matériel Home Assistant. ChinaPC a envoyé à OpenBridge un mini-PC W6, à conserver sur le banc de test après l’évaluation, avec un kit Zigbee pour le tester comme hôte Home Assistant. Le kit est en main ; le PC W6 est en finition avant les exécutions physiques Home Assistant ci-dessous.

| Matériel | Rôle dans OpenBridge |
|---|---|
| **Mini-PC ChinaPC W6 (Intel Celeron N3450)** | Hôte Home Assistant OS sur le banc de test, puis nœud Home Assistant piloté par OpenBridge. |
| **Sonoff ZBDongle-E** (EFR32MG21) | Coordinateur Zigbee, utilisé par ZHA ou par Zigbee2MQTT, jamais par les deux en même temps. |
| **Un capteur d’ouverture Zigbee et une prise connectée Zigbee** (avec une lampe branchée dessus) | Le scénario de test : la porte s’ouvre, la prise de la lampe s’allume et son nouvel état est relu. |

## Plan d’évaluation

Convenu avec ChinaPC et suivi dans le [ticket #243](https://github.com/toskaman/openbridge/issues/243). Chaque phase se déroule seule, sur le vrai W6, dans cet ordre :

1. **Home Assistant OS + ZHA.** Automatisation `capteur d’ouverture → prise connectée` ; la lampe est vue allumée et le nouvel état de la prise est relu.
2. **Home Assistant OS + Zigbee2MQTT + Mosquitto**, sur la même ZBDongle-E et les mêmes appareils, après l’arrêt de ZHA. Même scénario, puis comparaison de ZHA et Zigbee2MQTT : latence, stabilité, firmware du coordinateur (EmberZNet / EZSP).
3. **Coupure de courant et redémarrage automatique.** Couper l’alimentation, la rétablir : le W6 doit démarrer seul (BIOS *Restore on AC Power Loss*), la ZBDongle-E doit revenir et l’automatisation doit fonctionner de nouveau sans intervention.
4. **OpenBridge par-dessus**, une fois Home Assistant autonome : consentement explicite, relecture indépendante de l’état, annulation exacte et refus de sécurité.

Puis deux rapports : **[Jour 14](chinapc/DAY_14_REPORT.md)** et **[Jour 30](chinapc/DAY_30_REPORT.md)**. Pour reproduire chaque étape : [guide de reproductibilité W6](chinapc/W6_REPRODUCIBILITY.md). Le runner qui mesure et journalise chaque phase : `python -m dev.w6_eval` ([ce qu’il fait](chinapc/README.md#the-runner)).

## État

| Étape | État |
|---|---|
| Partenariat confirmé par ChinaPC | Fait, plan d’évaluation ouvert le 30 novembre 2026 ([#243](https://github.com/toskaman/openbridge/issues/243)) |
| W6, ZBDongle-E, capteur d’ouverture et prise connectée reçus | Fait, kit en main ; PC W6 en finition, exécutions physiques en attente |
| Phase 1 : Home Assistant OS + ZHA | Prévu / en attente de livraison du matériel |
| Phase 2 : Zigbee2MQTT + Mosquitto, comparé à ZHA | Prévu / en attente de livraison du matériel |
| Phase 3 : coupure de courant et redémarrage automatique | Prévu / en attente de livraison du matériel |
| Phase 4 : OpenBridge de bout en bout | Prévu / en attente de livraison du matériel |
| Rapport Jour 14 | Prévu (modèle prêt) |
| Rapport Jour 30 | Prévu (modèle prêt) |
| Entrée dans le [rapport de compatibilité matérielle](../HARDWARE_TEST_MATRIX.md) | Inscrit comme partenaire ; les lignes de test ne sont ajoutées qu’une fois une exécution sur le vrai W6 réussie |

Comme pour chaque appareil, rien n’est revendiqué avant d’être vérifié sur le matériel réel. Les tests automatisés du runner utilisent un Home Assistant simulé et un broker simulé ; ils testent le runner, pas le W6, et ne sont jamais comptés comme résultats.

## Ce à quoi OpenBridge s’est engagé

Ces engagements sont suivis dans [partners.json](partners.json) et vérifiés en CI ([COMMITMENTS.md](COMMITMENTS.fr.md)), afin qu’ils ne puissent pas disparaître silencieusement.

1. **Crédit partenaire.** ChinaPC est inscrit comme partenaire matériel, avec un lien vers szboxking.com, dans le [README](../../README.fr.md), le [guide d’installation](../QUICKSTART.fr.md), le [rapport de compatibilité matérielle](../HARDWARE_TEST_MATRIX.md) et sur le site du projet.
2. **L’évaluation ouverte.** Les quatre phases ci-dessus, exécutées sur le vrai W6, publiées dans les rapports [Jour 14](chinapc/DAY_14_REPORT.md) et [Jour 30](chinapc/DAY_30_REPORT.md), échecs inclus.
3. **Le W6 reste sur le banc.** Une fois évalué, il continue à faire tourner les tests Home Assistant d’OpenBridge sur les versions suivantes.

## Contact

info@lepcpro.fr (anglais ou français).
