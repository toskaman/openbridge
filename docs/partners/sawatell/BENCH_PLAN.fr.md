> **Français** · [English](BENCH_PLAN.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Sawatell × OpenBridge — Plan de banc de test

<p align="center">
  <a href="https://sawatell.shop/"><img src="../../assets/readme/partner-sawatell.svg" width="100%" alt="Partenaire matériel officiel : Sawatell, capteurs Shelly H&amp;T Gen3, SONOFF SNZB-02LD et SNZB-06P pour le banc de test OpenBridge"></a>
</p>

<p align="center">
  <a href="https://sawatell.shop/"><img src="https://img.shields.io/badge/Sawatell-sawatell.shop-2dd4bf?style=for-the-badge" alt="Sawatell"></a>
  <a href="https://sawatell.shop/products/shelly-plus-gen3-h-t-capteur-temperature-humidite"><img src="https://img.shields.io/badge/Shelly_H%26T_Gen3-fiche_produit-1f2a52?style=for-the-badge" alt="Fiche produit Shelly H&amp;T Gen3"></a>
  <a href="../../DEVICE_EVIDENCE.json"><img src="https://img.shields.io/badge/Preuves-registre-0b5fa5?style=for-the-badge" alt="Registre des preuves"></a>
</p>

Ce plan décrit ce qu’OpenBridge va mesurer sur le banc Sawatell, comment il va le mesurer, et ce qui compte comme
réussite. Il couvre les deux points demandés par Sawatell :

1. **Shelly H&T Gen3 sur alimentation USB-C : une remontée toutes les 5 minutes**, le mode USB du firmware. Shelly
   documente que ce mode remonte **que les seuils soient atteints ou non** ; l’intervalle est fixé, ce n’est pas un
   réglage. Le but est de valider la collecte locale HTTP et MQTT, le banc CI/CD, et les scénarios d’automatisation
   entre appareils. Les remontées sur seuil et la remontée périodique de 2 heures relèvent du mode pile, testées
   séparément si nécessaire.
2. **Un coordinateur Zigbee et les capteurs SONOFF** : le coordinateur est attendu d’un collaborateur ; s’il
   n’arrive pas à temps, OpenBridge en achète un à ses frais.

Le statut est honnête : le Shelly est sur le banc et deux exécutions réelles sont vérifiées. L’exécution live de
cadence USB-C de 60 minutes et l’exécution sur broker Mosquitto physique restent **prévues** (les deux exigent le
capteur éveillé sur USB-C ; à l’audit du 2026-12-21 il était endormi/injoignable). **Mise à jour 2026-12-21 :** le
banc Zigbee n’attend plus de coordinateur — un SONOFF ZBDongle-E tourne sur l’hôte banc W6 sous Zigbee2MQTT 2.14.4
(EmberZNet 7.4.4) avec un capteur de mouvement SNZB-03P et un capteur d’ouverture SNZB-04P appairés, et OpenBridge
fournit désormais un adaptateur + ingest SONOFF dédié (`src/adapters/sonoff_zigbee.py`). En parallèle, les jalons 1 à 3 disposent
de suites de pré-validation en boucle locale `EMULATED / SIMULATED + HA` et d’une configuration YAML MQTT Home
Assistant documentées dans [sawatell-simulated-suite-11dec.fr.md](../../evidence/sawatell-simulated-suite-11dec.fr.md)
— prêtes à être rejouées sur le matériel physique dès son arrivée sans modifier aucun critère d’acceptation
matériel réel. Aucun résultat physique n’est revendiqué avant d’être mesuré.

## Objectif

- Transformer la demande du partenaire en contrôles réussite/échec que chacun peut relancer.
- Garder chaque affirmation adossée à un fichier de preuve daté.
- Montrer à Sawatell où en est son matériel dans l’intégration, à tout moment.
- Garder le banc local : aucun compte cloud, aucun verrouillage fournisseur, aucune collecte cachée.

## Inventaire du banc

| Matériel | Rôle | Statut |
|---|---|---|
| **Shelly H&T Gen3** (`S3SN-0U12A`, firmware `1.4.5`) | Température et humidité Wi-Fi, BLE GATT, BTHome, MQTT | **Reçu et vérifié** le 11 déc. 2026 |
| **SONOFF SNZB-02LD** | Sonde de température Zigbee étanche avec écran LCD | Commandé ; livraison à confirmer |
| **SONOFF SNZB-06P** | Capteur de présence humaine Zigbee (radar 5,8 GHz) | Commandé ; livraison à confirmer |
| **Coordinateur Zigbee** | Coordinateur USB Zigbee 3.0 pour le banc | **Pas sur le banc** ; plan d’approvisionnement ci-dessous |
| **Hôte du banc** | PC Windows et mini-PC ChinaPC W6 pour le côté Zigbee et MQTT | Disponible ou prévu |
| **Broker local** | Mosquitto sur le réseau local, sans cloud | Prévu pour l’exécution MQTT |

## Jalon 1 — Shelly H&T Gen3 : cadence de 5 minutes

### Mise en place

1. Alimentez le capteur en USB-C. `DevicePower:0.external.present` doit lire `true`.
2. Gardez le capteur sur le réseau 2,4 GHz déjà configuré le 11 déc. 2026.
3. Placez l’hôte à bonne portée Wi-Fi. L’exécution vérifiée a mesuré un RSSI de -44 dBm.
4. N’appuyez pas sur `SEt` pendant la capture, sauf pour la démarrer.

### Procédure

1. Lancez un collecteur pendant 60 minutes :
   - **Préféré :** un broker Mosquitto local avec le capteur qui publie les topics MQTT Gen3.
   - **Repli :** un sondage HTTP toutes les 30 s qui tolère `ShellyHtG3Sleeping` et enregistre chaque réponse.
2. Enregistrez pour chaque remontée : heure UTC, transport, température, humidité, `external_power`, `reading_age_s`, `freshness`, `sleep_state`.
3. Gardez le journal brut. Ne modifiez pas les horodatages.
4. Refaites la même capture un autre jour avant de déclarer la cadence stable.

### Critères d’acceptation

| Contrôle | Condition de réussite |
|---|---|
| Remontées | Au moins 10 remontées réussies en 60 minutes |
| Intervalle médian | 300 s ± 10 % (270–330 s) |
| Écart maximal | 600 s ou moins |
| Remontées inconditionnelles | Les remontées de 5 minutes continuent sans aucun changement de température ou d’humidité |
| Honnêteté | Aucune valeur inventée pendant une expiration ; l’âge augmente jusqu’à la remontée suivante |
| Fraîcheur | Chaque nouvelle remontée est `fresh` ; le TTL USB est de 15 minutes |
| Confidentialité | Aucun SSID, mot de passe, id brut, MAC ou IP LAN dans le journal ou le fichier de preuve |

### Ce que nous consignons

Le repli HTTP est mesuré par `scripts/verify/shelly_cadence.py` ; il compte une remontée par fenêtre de réveil et
écrit le reçu JSON avec `--out`. Un nouveau fichier `docs/evidence/shelly-cadence-<date>.md` avec les horodatages
bruts, les écarts calculés, le firmware, le commit, l’hôte et le résultat. Une entrée `VERIFIED` correspondante va
dans `docs/DEVICE_EVIDENCE.json`, puis la matrice matérielle est régénérée. D’ici là, la cadence de 5 minutes est un
**comportement firmware documenté**, pas une mesure sur ce banc. Sources : [schémas de réveil Shelly](https://support.shelly.cloud/en/support/solutions/articles/103000226308-wake-up-schemes-and-data-reporting-for-shelly-plus-h-t-and-shelly-gen3-h-t-devices) · [spécifications Shelly H&T Gen3](https://www.shelly.com/products/shelly-h-t-gen3-1).

**Pré-validation simulée (`EMULATED / SIMULATED + HA`, pas du matériel réel) :** `tests/unit/test_shelly_cadence_simulated.py`
exerce `ShellyHtG3Emulator` avec `scripts/verify/shelly_cadence.py` sur une capture USB-C simulée de 60 minutes
(12 remontées, médiane de 300 s, écart maximal de 300 s <= 600 s, remontées inconditionnelles, honnêteté de veille,
TTL USB de 15 min, zéro PII) ; voir [sawatell-simulated-suite-11dec.fr.md](../../evidence/sawatell-simulated-suite-11dec.fr.md).
Les critères d’acceptation sur matériel réel ci-dessus restent inchangés jusqu’à la fin de la capture live sur le banc.

## Jalon 2 — Collecte locale et automatisation

### Collecte HTTP

- Lisez `Shelly.GetStatus` pendant les fenêtres de réveil ; ne réessayez jamais en boucle serrée.
- Vérifiez qu’un capteur endormi renvoie `sleeping_cached` avec un âge, et `sleeping_no_data` quand rien n’a été lu.
- Confirmez le résumé du runtime et le libellé de source (`Shelly H&T Gen3 local HTTP`).

### Collecte MQTT

- Le propriétaire active MQTT sur le capteur et le pointe vers le broker local. OpenBridge ne change pas ce réglage.
- Abonnez-vous à `<prefix>/status/temperature:0`, `status/humidity:0`, `status/devicepower:0`, `status/wifi` et `events/rpc`.
- Confirmez que les valeurs retenues survivent à une fenêtre de veille et que le parseur accepte les notifications complètes et partielles.
- Statut aujourd’hui : **validé sur émulateur** (`EMULATED / SIMULATED + HA`). L’ingestion TCP MQTT 3.1.1 en boucle locale avec `ShellyGen3Sensor`, l’E2E Home Assistant en boucle locale (`sensor.shelly_ht_g3_*`) et [ha_sawatell_mqtt.yaml](tests/homeassistant/ha_sawatell_mqtt.yaml) sont pré-validés dans `docs/partners/sawatell/tests/e2e/test_shelly_mqtt_and_ha.py` (voir [sawatell-simulated-suite-11dec.fr.md](../../evidence/sawatell-simulated-suite-11dec.fr.md)). L’exécution sur le broker Mosquitto physique reste le contrôle d’acceptation sur matériel réel.

### Banc CI/CD

- Ajoutez une tâche de banc qui lit le capteur, vérifie la dernière fraîcheur et lance les tests Shelly ciblés.
- Quand le capteur est absent, la tâche doit rapporter `SKIPPED` avec une raison claire, jamais un faux succès.
- Stockez un reçu JSON par exécution : heure UTC, firmware, transport, valeurs, âge, commit, résultat.
- Gardez la CI publique indépendante du LAN privé : les exécutions publiques utilisent l’émulateur ; les exécutions de banc restent locales ou sur un runner auto-hébergé.

### Scénarios entre appareils

| Scénario | Déclencheur | Résultat attendu | Statut |
|---|---|---|---|
| Alerte pièce chaude | Température au-dessus de 24 °C | Alerte sur le téléphone ou la montre appairés, avec consentement | Prévu |
| Rappel pièce humide | Humidité au-dessus de 65 % | Rappel vocal ou affiché d’aérer la pièce | Prévu |
| Perte de l’alimentation USB | `external_power` passe à `false` | La cadence attendue change ; l’interface dit que le capteur est sur pile | Prévu |
| Garde-fou donnée périmée | Capteur endormi plus longtemps que le TTL | La valeur est affichée comme périmée, jamais comme live | Prévu |
| Flux inter-marques | Une lecture Shelly pilote un autre appareil partenaire | Consentement, action, relecture et annulation exacte sur l’autre appareil | Prévu |

Chaque scénario a besoin de l’autre appareil sur le banc. D’ici là, son statut sur banc physique reste `Prévu`, sans
capture présentée comme preuve sur matériel réel. En boucle locale `EMULATED / SIMULATED + HA`, les flux
inter-appareils Home Assistant pièce chaude (`> 24 °C`) et pièce humide (`> 65 %`) (consentement explicite,
relecture vérifiée, Undo exact et lecture seule capteur) sont pré-validés dans `docs/partners/sawatell/tests/e2e/test_shelly_mqtt_and_ha.py`
et documentés dans [sawatell-simulated-suite-11dec.fr.md](../../evidence/sawatell-simulated-suite-11dec.fr.md).

## Jalon 3 — Banc Zigbee (SONOFF)

### Exigence du coordinateur

- **Zigbee 3.0**, USB, local uniquement, sans cloud fournisseur.
- Pris en charge par **Zigbee2MQTT** ou **ZHA** sur l’hôte du banc.
- Portée suffisante pour une pièce, avec une rallonge USB pour éloigner le coordinateur de l’hôte et des ports USB 3.
- Un canal Zigbee fixe, choisi loin du canal Wi-Fi 2,4 GHz utilisé (par exemple Zigbee 15/20/25).

| Candidat | Puce | Pourquoi | Statut |
|---|---|---|---|
| **SONOFF ZBDongle-E** | EFR32MG21 | Zigbee 3.0, largement pris en charge par Zigbee2MQTT et ZHA, facile à sourcer | Recommandé |
| **SONOFF ZBDongle-P** | CC2652P | Alternative éprouvée si le modèle E est indisponible | Repli |

Aucun coordinateur n’est sur le banc aujourd’hui. Aucun résultat n’est revendiqué pour l’un ou l’autre modèle.

### Plan d’approvisionnement

1. Le collaborateur de Sawatell doit envoyer un coordinateur compatible. OpenBridge attend une confirmation d’expédition.
2. **Point de décision : 18 déc. 2026.** Si aucune confirmation d’expédition n’est arrivée d’ici là, OpenBridge achète un SONOFF ZBDongle-E à ses frais.
3. L’achat est fait par OpenBridge, pas par Sawatell : **aucun coût et aucune action pour Sawatell**.
4. Le reçu et le modèle sont notés dans l’inventaire du banc ; le coordinateur reste sur le banc pendant toute la durée de l’intégration.

Ce calendrier est une proposition, pas un engagement de Sawatell.

### Étapes d’intégration

1. Notez le modèle, la puce et la version firmware du coordinateur.
2. Installez Zigbee2MQTT (version figée) sur l’hôte du banc, avec le broker Mosquitto local ; sans cloud.
3. Ouvrez l’appairage pour une fenêtre bornée, interrogez le SNZB-02LD et le SNZB-06P, puis fermez le réseau.
4. Nommez les deux appareils et confirmez leurs topics d’état `zigbee2mqtt/<nom>` et de disponibilité.
5. Mappez les champs des capteurs dans l’ingestion MQTT locale d’OpenBridge :
   - SNZB-02LD : température, pile, qualité de liaison.
   - SNZB-06P : booléen d’occupation ou de présence, pile, qualité de liaison.
6. Gardez le mapping en lecture seule. Toute automatisation qui réagit à la présence exige le consentement du propriétaire.
7. Écrivez le fichier de preuve et ajoutez l’entrée au registre.

### Critères d’acceptation

| Contrôle | Condition de réussite |
|---|---|
| Interview | Les deux capteurs terminent l’interview ; modèle, firmware et LQI sont consignés |
| Précision SNZB-02LD | Lecture à ±0,5 °C d’un thermomètre de référence dans la même pièce, sur 30 minutes |
| Événements SNZB-02LD | Un vrai changement de température produit une remontée dans Zigbee2MQTT et dans OpenBridge |
| Détection SNZB-06P | Présence détectée en 3 s ou moins à une distance de marche normale |
| Faux positifs SNZB-06P | Aucun événement d’occupation sur une capture de 30 minutes dans une pièce vide |
| Stabilité | 30 minutes sans perte d’appareil ; le journal du coordinateur ne montre aucun échec d’interview |
| Confidentialité | La présence est réduite à un booléen ; aucun radar brut, aucune caméra, aucun cloud, aucune rétention longue |
| Preuves | Un fichier de preuve daté, une entrée au registre, une matrice régénérée et un rapport partenaire |

**Pré-validation simulée + Home Assistant (`EMULATED / SIMULATED + HA`, pas du matériel réel) :** En attendant
l’arrivée du matériel physique dans les prochaines semaines, `src/adapters/sonoff_zigbee_emulator.py` (`SNZB-02LD`,
`SNZB-06P`, `ZBDongle-E`), `Zigbee2MqttSensor` (`tests/fabric/test_mqtt_z2m_sensors.py`), l’E2E MQTT 3.1.1 TCP en
boucle locale + Home Assistant `ZHA`/`Zigbee2MQTT` (`docs/partners/sawatell/tests/e2e/test_sonoff_zigbee_and_ha.py`) et
[ha_sawatell_mqtt.yaml](tests/homeassistant/ha_sawatell_mqtt.yaml) pré-valident `sensor.snzb02ld_temperature`,
`binary_sensor.snzb06p_occupancy`, les flux consentement/relecture/Undo sur présence et sonde froide, le garde-fou
faux positifs pièce vide et le filtrage confidentialité radar/IEEE (voir
[sawatell-simulated-suite-11dec.fr.md](../../evidence/sawatell-simulated-suite-11dec.fr.md)). Chaque critère
d’acceptation physique ci-dessus reste inchangé et obligatoire dès l’arrivée du matériel réel.

### Confidentialité

Le SNZB-06P mesure la présence, une donnée sensible dans un logement. OpenBridge garde la valeur en local, la
réduit au minimum nécessaire, n’enregistre jamais de radar brut, et demande le consentement avant qu’un autre
appareil réagisse. Le propriétaire peut désactiver l’automatisation à tout moment.

## Calendrier

| Date | Jalon | Statut |
|---|---|---|
| 11 déc. 2026 | BLE GATT, mise en service Wi-Fi, HTTP RPC et mDNS vérifiés sur le Shelly | **Fait** |
| 12–16 déc. 2026 | Capture de cadence de 60 minutes sur USB-C, première exécution | Prévu |
| 17–19 déc. 2026 | Exécution sur un vrai broker Mosquitto et acceptation MQTT | Prévu |
| 18 déc. 2026 | Point de décision du coordinateur Zigbee | En attente |
| 22–31 déc. 2026 | Coordinateur Zigbee, Zigbee2MQTT et intégration SONOFF | Prévu, dépend du matériel |
| Janvier 2027 | Deuxième capture de cadence, soak de nuit, rapport partenaire | Prévu |

Les dates sont des cibles pour un petit banc. Un retard matériel décale les lignes dépendantes ; il ne change pas
les critères d’acceptation.

## Livrables

| Livrable | Où | Statut |
|---|---|---|
| Guide d’intégration Shelly complet | [shelly_ht_g3/README.fr.md](../shelly_ht_g3/README.fr.md) | Publié |
| Backlog d’améliorations et d’optimisations | [shelly_ht_g3/IMPROVEMENTS.fr.md](../shelly_ht_g3/IMPROVEMENTS.fr.md) | Publié |
| Page partenaire Sawatell | [SAWATELL.fr.md](../SAWATELL.fr.md) | Publiée |
| Preuve BLE réelle | [shelly-ble-11dec.md](../../evidence/shelly-ble-11dec.md) | Publiée, `VERIFIED` |
| Preuve Wi-Fi et HTTP réelle | [shelly-wifi-11dec.md](../../evidence/shelly-wifi-11dec.md) | Publiée, `VERIFIED` |
| Preuve de cadence | `docs/evidence/shelly-cadence-<date>.md` | Prévue (matériel réel) |
| Preuve Zigbee | `docs/evidence/sonoff-zigbee-<date>.md` | Prévue (matériel réel) |
| Générateur de reçu de banc | [shelly_cadence.py](../../../scripts/verify/shelly_cadence.py) | Publié |
| Rapport de pré-validation simulée et HA | [sawatell-simulated-suite-11dec.fr.md](../../evidence/sawatell-simulated-suite-11dec.fr.md) | Publié (`EMULATED / SIMULATED + HA`, pas du matériel réel) |
| Configuration YAML MQTT Home Assistant | [ha_sawatell_mqtt.yaml](tests/homeassistant/ha_sawatell_mqtt.yaml) | Publiée (`EMULATED / SIMULATED + HA`, prête pour le banc physique) |
| Suites de tests simulées et HA | `tests/unit/test_shelly_cadence_simulated.py`, `tests/fabric/test_mqtt_z2m_sensors.py`, `docs/partners/sawatell/tests/e2e/test_shelly_mqtt_and_ha.py`, `docs/partners/sawatell/tests/e2e/test_sonoff_zigbee_and_ha.py` | Publiées (`EMULATED / SIMULATED + HA`) |

## Risques

| Risque | Impact | Réduction |
|---|---|---|
| Le coordinateur Zigbee n’arrive pas | Le jalon Zigbee glisse | Point de décision le 18 déc. 2026 ; OpenBridge achète un ZBDongle-E |
| La livraison SONOFF glisse | Le jalon Zigbee glisse | Le firmware du coordinateur et Zigbee2MQTT peuvent être validés d’abord avec un appareil de test |
| Rupture de compatibilité Zigbee2MQTT | L’intégration casse après une mise à jour | Version figée, notée dans la preuve, mise à jour volontaire |
| Interférences 2,4 GHz | Remontées manquées, LQI plus bas | Canal Zigbee fixe, rallonge USB, revue du canal Wi-Fi, RSSI/LQI consignés |
| Le propriétaire n’active pas MQTT | Le collecteur préféré est indisponible | Repli HTTP avec états de veille honnêtes ; MQTT reste opt-in |
| Le capteur dort pendant un test | Les expirations ressemblent à des échecs | Traiter la veille comme un état normal, mesurer sur 60 minutes, ne jamais inventer de valeur |

## Contacts

- **Sawatell :** [sawatell.shop](https://sawatell.shop/), fiche produit [Shelly Plus / Gen3 H&T](https://sawatell.shop/products/shelly-plus-gen3-h-t-capteur-temperature-humidite).
- **Intégration OpenBridge :** [info@lepcpro.fr](mailto:info@lepcpro.fr).
- **Liens :** [Sawatell × OpenBridge](../SAWATELL.fr.md) · [engagements](../COMMITMENTS.fr.md) · [guide Shelly](../shelly_ht_g3/README.fr.md) · [backlog](../shelly_ht_g3/IMPROVEMENTS.fr.md).
