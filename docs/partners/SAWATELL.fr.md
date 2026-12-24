> **Français** · [English](SAWATELL.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Sawatell × OpenBridge

<p align="center">
  <a href="https://sawatell.shop/"><img src="../assets/readme/partner-sawatell.svg" width="100%" alt="Partenaire matériel officiel : Sawatell, capteurs Shelly H&amp;T Gen3, SONOFF SNZB-02LD et SNZB-06P pour le banc de test OpenBridge"></a>
</p>

**[Sawatell](https://sawatell.shop/)** (Poitiers, France) conçoit et installe des solutions de domotique, de sécurité
connectée et d’IoT pour les logements et les entreprises, avec des marques certifiées et interopérables. Sawatell fournit trois
capteurs pour le banc de test OpenBridge. Le Shelly H&T Gen3 est sur le banc et vérifié sur matériel réel ; les
capteurs SONOFF restent à venir.

| Matériel | Rôle dans OpenBridge | Documentation |
|---|---|---|
| **[Shelly H&T Gen3](https://sawatell.shop/products/shelly-plus-gen3-h-t-capteur-temperature-humidite)** | Capteur de température et d’humidité Wi-Fi avec écran e-paper. Un capteur Wi-Fi sans hub, lu localement en HTTP, Bluetooth LE ou MQTT. | [Guide d’intégration complet](shelly_ht_g3/README.fr.md) |
| **SONOFF SNZB-02LD** | Sonde de température Zigbee étanche avec écran LCD (frigo, aquarium, tuyaux). Rejoint le banc Zigbee (Zigbee2MQTT + un coordinateur Zigbee 3.0). | [Plan de banc](sawatell/BENCH_PLAN.fr.md) |
| **SONOFF SNZB-06P** | Capteur de présence humaine Zigbee (radar 5,8 GHz). La présence devient une information à laquelle d’autres appareils peuvent réagir, avec consentement. | [Plan de banc](sawatell/BENCH_PLAN.fr.md) |

## Résumé

Distributeur IoT français (Poitiers) fournissant Shelly H&T Gen3 (preuves BLE/Wi-Fi HTTP publiées), SONOFF SNZB-02LD et SNZB-06P. Guides publiés ; soak de cadence et tests Zigbee restent planifiés.

## Statut actuel

| Étape | Statut |
|---|---|
| Partenariat confirmé par Sawatell | Terminé, 2 déc. 2026 |
| Shelly H&T Gen3 livré | Reçu sur le banc, 11 déc. 2026 |
| Lecture BLE GATT | `REAL_HARDWARE_VERIFIED` : 18,6 °C, 58,6 % HR, modèle `S3SN-0U12A`, firmware `1.4.5` |
| Mise en service Wi-Fi, HTTP RPC et mDNS | `REAL_HARDWARE_VERIFIED` : 20,8 °C, 52,5 % HR, RSSI -44 dBm, `wifi_status: connected` |
| Remontée toutes les 5 minutes sur USB-C | **Prévue** (matériel réel) : mode USB Shelly toutes les 5 minutes quels que soient les seuils ; exécution live de 60 minutes en attente sur le banc. `EMULATED / SIMULATED + HA` : cadence simulée de 12 remontées sur 60 min pré-validée (`test_shelly_cadence_simulated.py`) |
| Vrai broker MQTT et BTHome v2 passif | **Prévus** (matériel réel) : broker Mosquitto physique et captures BTHome réelles en attente. `EMULATED / SIMULATED + HA` : MQTT 3.1.1 TCP en boucle locale + E2E Home Assistant pré-validés (`test_shelly_mqtt_and_ha.py`) |
| Coordinateur Zigbee | **Prévu** (matériel réel) : pas sur le banc ; attendu dans les prochaines semaines du collaborateur de Sawatell, achat de repli par OpenBridge. `EMULATED / SIMULATED + HA` : émulateur `ZBDongle-E` prêt |
| SONOFF SNZB-02LD et SNZB-06P | **Prévus** (matériel réel) : attendus dans les prochaines semaines. `EMULATED / SIMULATED + HA` : émulateurs de capteurs et ingestion `Zigbee2MqttSensor` pré-validés |
| Intégration Zigbee | **Prévue** (matériel réel) : dépend de l’arrivée du coordinateur et des capteurs. `EMULATED / SIMULATED + HA` : MQTT 3.1.1 en boucle locale + E2E Home Assistant `ZHA`/`Zigbee2MQTT` pré-validés (`test_sonoff_zigbee_and_ha.py`) |
| Pré-validation simulée et Home Assistant | `EMULATED / SIMULATED + HA` (pas du matériel réel) : suites Jalons 1–3, [rapport simulé](../evidence/sawatell-simulated-suite-11dec.fr.md) et [YAML MQTT HA](sawatell/tests/homeassistant/ha_sawatell_mqtt.yaml) publiés, prêts à être rejoués sur matériel physique |
| Documents partenaire | Guide, plan de banc, backlog d’améliorations et rapport de pré-validation simulée/HA publiés |

Toutes les affirmations sur matériel réel sont consignées dans [DEVICE_EVIDENCE.json](../DEVICE_EVIDENCE.json) et
dans la [HARDWARE_TEST_MATRIX.md](../HARDWARE_TEST_MATRIX.md) générée. Les résultats émulés restent étiquetés comme
émulés.

## Plan de banc de test

Sawatell a demandé deux choses. Les deux sont écrites comme des contrôles réussite/échec dans le
**[plan de banc Sawatell × OpenBridge](sawatell/BENCH_PLAN.fr.md)** :

1. **Shelly H&T Gen3 sur alimentation USB-C : une remontée toutes les 5 minutes.** C’est le mode USB du firmware : il remonte quels que soient les changements de seuil, et l’intervalle n’est pas un réglage. Sur pile, le capteur ajoute des remontées sur seuil et une remontée périodique de 2 heures. Le plan valide la collecte locale HTTP et MQTT, le banc CI/CD et les scénarios d’automatisation entre appareils. Condition de réussite : au moins 10 remontées en 60 minutes, intervalle médian 300 s ± 10 %, écart maximal de 600 s ou moins, et aucune valeur inventée.
2. **Banc Zigbee :** un coordinateur Zigbee 3.0 (SONOFF ZBDongle-E recommandé), puis le SNZB-02LD et le SNZB-06P via Zigbee2MQTT. Le coordinateur est attendu d’un collaborateur ; si aucune confirmation d’expédition n’arrive d’ici le 18 déc. 2026, OpenBridge en achète un à ses frais, sans coût ni action pour Sawatell.

Le plan liste aussi les fichiers de preuve, les risques et les dates proposées. Aucun résultat n’est revendiqué
avant l’exécution matérielle ; les dates sont des cibles, pas des résultats.

## Documents

| Document | Contenu |
|---|---|
| [Guide d’intégration complet Shelly H&T Gen3](shelly_ht_g3/README.fr.md) | Installation, découverte, lecture BLE, mise en service Wi-Fi, HTTP, cadence de 5 minutes, MQTT, BTHome, runtime, CI/CD, dépannage, sécurité |
| [Backlog d’améliorations Shelly H&T Gen3](shelly_ht_g3/IMPROVEMENTS.fr.md) | 25 améliorations priorisées avec contrôles d’acceptation, et ce qui est volontairement hors périmètre |
| [Plan de banc Sawatell × OpenBridge](sawatell/BENCH_PLAN.fr.md) | Protocole de cadence de 5 minutes, collecte locale, CI/CD, coordinateur Zigbee et intégration SONOFF |
| [Preuve BLE](../evidence/shelly-ble-11dec.md) | Première lecture réelle, 18,6 °C et 58,6 % HR, avec la procédure |
| [Preuve Wi-Fi](../evidence/shelly-wifi-11dec.md) | Mise en service, mDNS et lecture HTTP, 20,8 °C et 52,5 % HR, avec les limites |
| [Suite de pré-validation simulée et Home Assistant (11 déc. 2026)](../evidence/sawatell-simulated-suite-11dec.fr.md) | `EMULATED / SIMULATED + HA` (pas du matériel réel) : cadence simulée Jalons 1–3, MQTT 3.1.1 TCP en boucle locale, émulateurs SONOFF Zigbee et E2E Home Assistant prêts à être rejoués sur matériel physique |
| [Configuration MQTT Home Assistant (YAML)](sawatell/tests/homeassistant/ha_sawatell_mqtt.yaml) | `EMULATED / SIMULATED + HA` : définitions locales MQTT sensor et binary_sensor pour Shelly H&T Gen3, SONOFF SNZB-02LD et SNZB-06P |

## Ce à quoi OpenBridge s’est engagé

- Créditer Sawatell comme partenaire matériel, avec un lien vers [sawatell.shop](https://sawatell.shop/), dans le README, le rapport de compatibilité matérielle et le site du projet (vérifié en CI, voir [COMMITMENTS.fr.md](COMMITMENTS.fr.md)).
- Ne jamais publier de résultats qui n’ont pas été mesurés sur les vrais capteurs.
- Publier le protocole de cadence de 5 minutes et le plan Zigbee avant les exécutions, puis publier les résultats mesurés avec leurs limites.
- Garder l’intégration locale et en lecture seule par défaut : aucun compte cloud, aucun verrouillage fournisseur, aucune collecte cachée.
- Acheter le coordinateur Zigbee de repli à ses propres frais si l’envoi du collaborateur n’arrive pas à temps.

## Contact

Partenariat matériel : [info@lepcpro.fr](mailto:info@lepcpro.fr).
