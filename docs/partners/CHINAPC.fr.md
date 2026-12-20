> **Français** · [English](CHINAPC.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# ChinaPC × OpenBridge

<p align="center">
  <a href="https://szboxking.com"><img src="../assets/readme/partner-chinapc.svg" width="100%" alt="Partenaire matériel officiel : ChinaPC, mini-PC W6 (Celeron N3450) avec un Sonoff ZBDongle-E pour Home Assistant et Zigbee"></a>
</p>

**[ChinaPC](https://szboxking.com)** est un partenaire matériel d’OpenBridge. ChinaPC vend des mini-PC et du matériel Home Assistant. ChinaPC a fourni à OpenBridge un mini-PC W6, à conserver sur le banc de test après l’évaluation, avec un kit Zigbee pour le tester comme hôte Home Assistant.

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

![ChinaPC W6 dual-mode architecture](../assets/partners/chinapc-w6-architecture.svg)

## État

| Étape | État |
|---|---|
| Partenariat confirmé par ChinaPC | Fait, plan d’évaluation ouvert le 30 novembre 2026 ([#243](https://github.com/toskaman/openbridge/issues/243)) |
| Réception du matériel (W6, ZBDongle-E, capteur d’ouverture & prise) | W6 (`DESKTOP-MO9NGSS`) et Sonoff ZBDongle-E reçus et vérifiés le 18 décembre 2026 ; banc Home Assistant OS (capteur d’ouverture et prise connectée) planifié |
| Audit pré-banc Windows 10 Pro, pilotes & débloat | Fait sur le vrai W6 (`DESKTOP-MO9NGSS`) — OS `21H2 -> 22H2 (19045.6466)`, SM Bus `5AD4` Erreur 28 -> OK, GPU Intel HD 500 `31.0.101.2145`, Realtek GbE `10.79.50.1003`, DPTF `8.7.10802.26924`, Everest `1.2.9.2`, TXEI `1725.4.0.1191`, OneDrive/Copilot/télémétrie/WSearch + 17 LXP et 59 FoD de langue purgés (`en-US` conservé), `hiberfil.sys` 2397,3 Mo -> 0, mode sans veille + imprimantes/LAN/Wi-Fi/BT/SMB/Defender préservés. Voir [rapport Windows 10](chinapc/windows10/W6_WINDOWS10_REPORT.fr.md), [scripts reproductibles](../../scripts_w6/README.md) et [pack pilotes W10](../../w6_driver_pack/README.md) |
| Vérification pré-banc Sonoff ZBDongle-E (Windows 10 22H2) | Fait sur le vrai W6 (`DESKTOP-MO9NGSS`, 18 décembre 2026) — Silicon Labs CP2102N `10C4:EA60` (`USB\VID_10C4&PID_EA60`, `COM3`), `CM_PROB_FAILED_INSTALL` initial résolu par le pilote Windows Update Silicon Labs CP210x `11.5.0.417` (`2025-12-10`, `silabser.inf` / `oem40.inf` -> `CM_PROB_NONE`, inclus dans `w6_driver_pack/`) ; sonde série directe sur `COM3` : `Gecko Bootloader v2.04.02`, `EmberZNet 7.4.4.0` (`EZSP v13`, `stackType = 0x02`, `build = 0`, `type = 0xAA`) — déjà à jour en dernière version officielle ITEAD `v7.4.4` (`ncp-uart-sw_EZNet7.4.4_V1.0.0.gbl`), conforme Zigbee2MQTT `ember >= 7.4.4` |
| Hôte permanent OpenBridge Windows 10 Pro (Mode A) | Livré et LIVE sur le vrai W6 (`2026-12-18`) : OpenBridge `0.7.0 [all]` + Mosquitto `2.1.4` + Zigbee2MQTT `2.14.4` installés et vérifiés, avec appairage `SNZB-03P` sans application Android (`snzb03p_motion`, `263/263` tests loopback/émulés PASS sur W6) et installateur reproductible `-DryRun`. Voir [guide hôte OpenBridge W6](chinapc/W6_OPENBRIDGE_HOST.md), [installateur hôte](../../scripts_w6/w6_install_openbridge_host.ps1) et [fiche preuve REAL_HARDWARE](../evidence/chinapc-w6-18dec.md) |
| Retours techniques OEM / R&D (`P1`/`P2`/`P3`) | Livré (`2026-12-18`) : `ShiJi 128GB SATA SSD` (`156.19 MB/s` écriture `fsync`), RAM `4×1.5 GB / 5993.4 MB` vs `8 GB`, BIOS `AMI HL0201`, `MEDIACOM GTZS` vs `UNIQCELL Q15.6`, `C:\Test_Tool` (`854` fichiers / `596.5 MB`), `Secure Boot=False / TPM=False` (`TPM-WMI 1801`), `GbE 100 Mbps`, `TZ01_0 = 47.1 °C`, `0` erreur PnP, CP210x `11.5.0.417` (`10C4:EA60`), ES8336 I2C, AC 3165 EOL et hygiène RF USB. Voir [TECHNICAL_FEEDBACK.md](chinapc/TECHNICAL_FEEDBACK.md) et [benchmark JSON](chinapc/windows10/logs/w6_rd_benchmark_2026-12-18.json) |
| Phase 1 : Home Assistant OS + ZHA | Planifié (banc Home Assistant OS : capteur d’ouverture et prise connectée) |
| Phase 2 : Zigbee2MQTT + Mosquitto, comparé à ZHA | Planifié (banc Home Assistant OS : capteur d’ouverture et prise connectée) |
| Phase 3 : coupure de courant et redémarrage automatique | Planifié (banc Home Assistant OS) |
| Phase 4 : OpenBridge de bout en bout | Planifié (banc Home Assistant OS) |
| Rapport Jour 14 | Prévu (modèle prêt) |
| Pré-requis banc (2026-12-20) | En cours : BIOS `American Megatrends Inc. HL0201` (`2026-09-14`) relevé (*Restore on AC Power Loss → Power On* et photo écran encore à faire) ; réservation DHCP statique active (Freebox OS, `ChinaPC-W6` / `DESKTOP-MO9NGSS`, IP LAN stable réservée) ; ZBDongle-E détectée sous Windows (`COM3`, `VID_10C4&PID_EA60`, `Status: OK`, branchée en direct — écart documenté vs rallonge USB 2.0) ; hôte OpenBridge durci (auto-démarrage/reprise sans limite 72 h, découverte fabric automatique -> `graph_ready: true`, 24 appareils LAN) |
| Rapport Jour 30 | Prévu (modèle prêt) |
| Entrée dans le [rapport de compatibilité matérielle](../HARDWARE_TEST_MATRIX.md) | Inscrit comme partenaire ; les lignes de test ne sont ajoutées qu’une fois une exécution sur le vrai W6 réussie |

Comme pour chaque appareil, rien n’est revendiqué avant d’être vérifié sur le matériel réel. Les tests automatisés du runner utilisent un Home Assistant simulé et un broker simulé ; ils testent le runner, pas le W6, et ne sont jamais comptés comme résultats. Dernière exécution émulée (`SIMULATED`, 2026-12-20) : `pytest tests/unit/test_w6_eval_emulated.py tests/unit/test_partner_commitments.py -q` (`61 passed, 95 subtests passed`).

## Ce à quoi OpenBridge s’est engagé

Ces engagements sont suivis dans [partners.json](partners.json) et vérifiés en CI ([COMMITMENTS.md](COMMITMENTS.fr.md)), afin qu’ils ne puissent pas disparaître silencieusement.

1. **Crédit partenaire.** ChinaPC est inscrit comme partenaire matériel, avec un lien vers szboxking.com, dans le [README](../../README.fr.md), le [guide d’installation](../QUICKSTART.fr.md), le [rapport de compatibilité matérielle](../HARDWARE_TEST_MATRIX.md) et sur le site du projet.
2. **L’évaluation ouverte.** Les quatre phases ci-dessus, exécutées sur le vrai W6, publiées dans les rapports [Jour 14](chinapc/DAY_14_REPORT.md) et [Jour 30](chinapc/DAY_30_REPORT.md), échecs inclus.
3. **Le W6 reste sur le banc.** Une fois évalué, il continue à faire tourner les tests Home Assistant d’OpenBridge sur les versions suivantes.

## Contact

info@lepcpro.fr (anglais ou français).
