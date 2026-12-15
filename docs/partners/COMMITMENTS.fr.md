> **Français** · [English](COMMITMENTS.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Engagements partenaires (à lire avant de modifier le README, la documentation ou le site)

Les partenaires matériel donnent à OpenBridge de vrais appareils. En retour, OpenBridge leur fait des promesses. Ces
promesses doivent **toujours** être tenues, à travers chaque réécriture du README, chaque refonte du site et chaque
réorganisation de la documentation.

## Règles

1. **La liste des promesses se trouve dans [partners.json](partners.json).** Ajoutez-y d’abord un partenaire ou une
   promesse.
2. **La CI l’impose.** [`tests/unit/test_partner_commitments.py`](../../tests/unit/test_partner_commitments.py)
   échoue si le lien d’un partenaire disparaît d’un fichier listé dans `credit_required_in`, si un lien produit
   disparaît d’un fichier de `product_link_required_in`, ou si un fichier livrable promis manque.
3. **Ne supprimez jamais un crédit** pour raccourcir ou nettoyer une page. Déplacez-le, restylez-le, mais gardez-le,
   avec le lien.
4. **N’inventez jamais de résultats.** Un rapport partenaire dit « prévu » tant que le test n’a pas été exécuté sur
   le vrai appareil.
5. **Les fichiers générés conservent aussi les crédits.** Le rapport de compatibilité matérielle est généré par
   `python -m dev.device_registry --render`, qui lit `partners.json` ; ne le modifiez pas à la main.
6. **Quand un partenaire demande quelque chose de nouveau**, ajoutez-le à `partners.json`, à la page du partenaire et
   à ce tableau, dans le même changement.

## Engagements actuels

| Partenaire | Promesse | Où | Statut |
|---|---|---|---|
| ENGO | Crédité comme partenaire matériel, avec un lien | README, site du projet | Fait |
| Heltec | Crédité comme partenaire matériel, avec des liens vers heltec.cn et la page produit Heltec WiFi LoRa 32 V4 | README, site du projet | Fait |
| Heltec | Intégration Heltec WiFi LoRa 32 V4R8 (firmware ESP-IDF 5.5.6 `v5 sealed` double transport USB+Wi-Fi, adaptateur/émulateur/ingest OpenBridge, préréglage RF Meshtastic EU868 LongFast, tutoriel, retour technique et vérification sur matériel réel) | [HELTEC.fr.md](HELTEC.fr.md), [heltec/TECHNICAL_FEEDBACK.md](heltec/TECHNICAL_FEEDBACK.md), [tutoriel 07](../tutorials/07-heltec-wifi-lora-v4.fr.md), [preuves](../evidence/heltec-v4r8-09dec.md) | Livré : `BridgeWindows-v4/agents/esp32-ob/heltec_v4/` (firmware ESP-IDF 5.5.6 `v5 sealed` USB+Wi-Fi), `src/adapters/heltec_lora.py`, `src/adapters/heltec_lora_emulator.py`, `src/fabric/heltec_lora_ingest.py`, préréglage RF Meshtastic EU868 LongFast, [HELTEC.md](HELTEC.md) / [HELTEC.fr.md](HELTEC.fr.md), [heltec/TECHNICAL_FEEDBACK.md](heltec/TECHNICAL_FEEDBACK.md), [tutoriel 07](../tutorials/07-heltec-wifi-lora-v4.md) / [.fr.md](../tutorials/07-heltec-wifi-lora-v4.fr.md), RX/TX LoRa Over-the-Air bi-nœuds (`2026-12-09`, 2 cartes V4R8, RSSI -73..-75 dBm, SNR +5,5..+12,25 dB, 0 erreur CRC) et interopérabilité filaire bidirectionnelle vérifiée face au firmware officiel Meshtastic `v2.7.26.54e0d8d` (`HELTEC_V4_R8`, `EU_868`, `preamble_len=16`, AES-128-CTR + Protobuf ; 4 exécutions `REAL_HARDWARE` Jour 1 dans [preuves](../evidence/heltec-v4r8-09dec.md)). Restant : badge vert `Verified by OpenBridge` en attente ; la session du 2026-12-11 sur un 2e jour UTC n’est pas qualifiante (aucune observation indépendante) ; 4 exécutions qualifiantes sur 1 jour UTC |
| Elecrow | Listé comme partenaire matériel, avec un lien direct vers la page produit CrowPanel Advance 4.3 pouces | Section partenaires du README | Fait |
| Elecrow | Crédité avec un lien vers elecrow.com | README, guide d’installation (docs/QUICKSTART.md), rapport de compatibilité matérielle, site du projet | Fait |
| Elecrow | Rapport technique sur les tests ESP32-H2 Matter / Thread | [elecrow/ESP32-H2_MATTER_THREAD.md](elecrow/ESP32-H2_MATTER_THREAD.md) | En cours : module flashé et prêt, tests bloqués par un défaut de la carte CrowPanel ([retour](elecrow/TECHNICAL_FEEDBACK.md)) |
| Elecrow | Autorisation de réutiliser les captures et vidéos des démos d’intégration | Enregistré dans [ELECROW.fr.md](ELECROW.fr.md#autorisation-média) | Accordée le 24 nov. 2026 |
| AirGradient | Crédité comme partenaire matériel, avec des liens vers airgradient.com et le kit AirGradient ONE I-9PSL-DE (SKU `#I-9PSL-DE_kit`) | README, guide d’installation (docs/QUICKSTART.md), rapport de compatibilité matérielle, site du projet | Fait |
| AirGradient | Logo partenaire et lien sur le profil GitHub du mainteneur | [github.com/toskaman](https://github.com/toskaman) (suivi dans [AIRGRADIENT.fr.md](AIRGRADIENT.fr.md)) | À faire / En cours |
| AirGradient | Driver natif OpenBridge (REST local `/measures/current` en lecture seule par défaut + MQTT local hors ligne), documentation des pinouts, stress-tests UART / REST local / MQTT et tests de fiabilité longue durée sur le banc de test de référence | [AIRGRADIENT.fr.md](AIRGRADIENT.fr.md), [preuves](../evidence/airgradient-one-10dec.md) | Driver REST/mDNS, primitives Undo, bench UART/REST (`387/387` OK), doc pinouts et parseur MQTT faits le 10 déc. 2026 ; broker MQTT réel & soak multi-heures en cours (`SHT40`/`SGP41` absents du colis) |
| AirGradient | Rapport complet de 1er jalon à Altair (`customer-support@airgradient.com`, Ticket `#1404`) et validation bilatérale formelle logo / co-marketing ([CO_MARKETING.fr.md](CO_MARKETING.fr.md)) | [AIRGRADIENT.fr.md](AIRGRADIENT.fr.md), [partners.json](partners.json) | En attente de jalon |
| AirGradient | Présence sur matériel réel dans les vidéos de démonstration et les hackathons physiques | [AIRGRADIENT.fr.md](AIRGRADIENT.fr.md) | Prévu |
| ChinaPC | Crédité comme partenaire matériel, avec un lien vers szboxking.com (le W6 est nommé, pas lié) | README, guide d’installation (docs/QUICKSTART.md), rapport de compatibilité matérielle, site du projet | Fait |
| ChinaPC | Évaluation du W6 en quatre phases (ZHA, Zigbee2MQTT, coupure de courant, OpenBridge), [issue #243](https://github.com/toskaman/openbridge/issues/243) | [chinapc/DAY_14_REPORT.md](chinapc/DAY_14_REPORT.md), [chinapc/DAY_30_REPORT.md](chinapc/DAY_30_REPORT.md) | Prévu, en attente de livraison du matériel |
| ChinaPC | Guide de reproductibilité pour l’installation du W6 | [chinapc/W6_REPRODUCIBILITY.md](chinapc/W6_REPRODUCIBILITY.md) | Prêt |
| SSK Technology | Crédité comme partenaire matériel, avec un lien vers ssk.cn (la station d’accueil cloner double baie SSK DK204 NVMe/SATA est nommée, pas liée) | README, rapport de compatibilité matérielle, site du projet | Fait |
| SSK Technology | Benchmarks DK204 sur matériel réel (Windows et Linux, débits de transfert, télémétrie thermique, exécutions de clonage hors ligne) et retour technique sur l’identité USB double baie | [SSK.md](SSK.fr.md), [ssk/TECHNICAL_FEEDBACK.md](ssk/TECHNICAL_FEEDBACK.md), [preuves](../evidence/ssk-dk204-06dec.md) | Benchmarks Windows UASP et Linux (`usbip` BOT), télémétrie thermique et vérifications `/dev/disk/by-id` faits ([preuves](../evidence/ssk-dk204-06dec.md)) ; clonage hors ligne et Linux `uas` natif prévus ; retour technique prêt à envoyer à SSK ([ssk/TECHNICAL_FEEDBACK.md](ssk/TECHNICAL_FEEDBACK.md)) |
| Sawatell | Crédité comme partenaire matériel, avec un lien vers sawatell.shop (Shelly H&T Gen3, SONOFF SNZB-02LD et SNZB-06P sont nommés, pas liés) | README, rapport de compatibilité matérielle, site du projet | Fait |
| Sawatell | Guide d’intégration complet Shelly H&T Gen3, protocole de cadence de 5 minutes sur USB-C, backlog d’améliorations et d’optimisations, et plan de banc Zigbee avec les capteurs SONOFF | [shelly_ht_g3/README.fr.md](shelly_ht_g3/README.fr.md), [shelly_ht_g3/IMPROVEMENTS.fr.md](shelly_ht_g3/IMPROVEMENTS.fr.md), [sawatell/BENCH_PLAN.fr.md](sawatell/BENCH_PLAN.fr.md) | Publiés le 11 déc. 2026 ; l’exécution de cadence de 60 minutes, le vrai broker MQTT et les exécutions Zigbee sont prévus, pas revendiqués |
| Kalea Informatique | Crédité comme partenaire matériel, avec un lien vers kalea-informatique.com (le hub USB 7 ports est nommé, pas lié) | README, rapport de compatibilité matérielle, site du projet | Fait |
| Kalea Informatique | Validation sur matériel réel du hub Kalea Informatique USB DATA3.2 GEN2 HUB 7 Data Ports (`HUB USB 3.2 10G x7 on-off`, VIA Labs VL822), retour technique d’ingénierie et suite de benchmark reproductible | [KALEA.fr.md](KALEA.fr.md), [kalea/TECHNICAL_FEEDBACK.md](kalea/TECHNICAL_FEEDBACK.md), [preuves](../evidence/kalea-hub-12dec.md), [`dev/kalea_hub_bench.py`](../../dev/kalea_hub_bench.py) | Livré (Jour 1, `2026-12-12`) : cascade VL822 4 nœuds sous Windows 10 (`SS 5G` + `HS 480M`, `individual_ppps`), AirGradient ONE + CrowPanel-43 `v5 sealed` simultanés (`p50=31.28 ms`, `panel.set_devices` `93.6 ms`), `0` erreur Event Log et passthrough aval WSL2 `usbipd` ([preuves](../evidence/kalea-hub-12dec.md)) ; retour technique ([kalea/TECHNICAL_FEEDBACK.md](kalea/TECHNICAL_FEEDBACK.md)) et suite de bench ([`dev/kalea_hub_bench.py`](../../dev/kalea_hub_bench.py)) livrés. Restant : exécution Jour 2 sur un jour UTC distinct (`>=2` jours UTC) pour le badge `Verified by OpenBridge`, Linux natif (`uhubctl`), macOS et tests stockage `10 Gbps` |
| RetroGear | Crédité comme partenaire matériel, avec des liens vers [retrogear.gg](https://retrogear.gg/?ref=openbridge-github) et la [collection de consoles d’émulation](https://retrogear.gg/en/collections/emulation-handhelds?ref=openbridge-github) | README, rapport de compatibilité matérielle, site du projet, [RETROGEAR.fr.md](RETROGEAR.fr.md) | Fait |
| RetroGear | Évaluation sur banc des consoles portables d’émulation Anbernic retournées (retours clients non vérifiés) : configurations OS, interopérabilité Linux/Android/HID/BLE/Wi-Fi, contrôles inter-appareils, guides d’intégration, connecteurs MIT/Apache-2.0, télémétrie CI publique et vidéo de démonstration produit 2D/3D optionnelle (avec extension future Miyoo, TrimUI et consoles Android si l’essai est concluant) | [RETROGEAR.fr.md](RETROGEAR.fr.md), [RETROGEAR.md](RETROGEAR.md) | Pending hardware arrival (en attente de réception du matériel, aucun résultat revendiqué avant réception) |
