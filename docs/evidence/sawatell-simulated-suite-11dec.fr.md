> **Français** · [English](sawatell-simulated-suite-11dec.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Sawatell × OpenBridge — Suite de pré-validation simulée et boucle locale Home Assistant (2026-12-11)

> **PRÉ-VALIDATION ÉMULÉE / SIMULÉE ET BOUCLE LOCALE HOME ASSISTANT (`EMULATED / SIMULATED + HA` — PAS DU MATÉRIEL RÉEL)**
>
> Chaque résultat de ce document provient d’émulateurs d’appareils déterministes, d’un broker TCP MQTT 3.1.1 en boucle locale et d’un harnais Home Assistant en boucle locale. **Aucune des exécutions ci-dessous n’est une mesure sur matériel physique**, et aucune n’ajoute d’entrée `VERIFIED` dans [DEVICE_EVIDENCE.json](../DEVICE_EVIDENCE.json) ni dans [HARDWARE_TEST_MATRIX.md](../HARDWARE_TEST_MATRIX.md).
>
> Le matériel physique (**SONOFF SNZB-02LD**, **SONOFF SNZB-06P** et le **coordinateur Zigbee 3.0**) est attendu dans les prochaines semaines, et les exécutions réelles de **cadence USB-C de 60 minutes** et sur **broker Mosquitto physique** du **Shelly H&T Gen3** restent **prévues** sur le banc. Chaque scénario simulé et Home Assistant ci-dessous est prêt à être rejoué directement sur le matériel physique dès son arrivée, sans modifier les critères d’acceptation réussite/échec.

- **Classification :** `EMULATED / SIMULATED & HOME ASSISTANT LOOPBACK PRE-VALIDATION (NOT REAL HARDWARE)`
- **Partenaire matériel :** [Sawatell](https://sawatell.shop/) (Poitiers, France)
- **Date (UTC) :** `2026-12-11`
- **Appareils modélisés :** Shelly H&T Gen3 (`S3SN-0U12A`, firmware `1.4.5`), SONOFF `SNZB-02LD`, SONOFF `SNZB-06P`, SONOFF `ZBDongle-E` (coordinateur Zigbee 3.0)
- **Transports exercés (émulés/boucle locale) :** HTTP RPC émulé (`ShellyHtG3Emulator`), broker TCP MQTT 3.1.1 en boucle locale (`ShellyGen3Sensor`, `Zigbee2MqttSensor`), E2E Home Assistant en boucle locale (`ZHA` / `Zigbee2MQTT` + YAML capteur MQTT)
- **Impact sur le registre :** Aucun — les affirmations sur matériel réel restent strictement limitées à [shelly-ble-11dec.md](shelly-ble-11dec.md) et [shelly-wifi-11dec.md](shelly-wifi-11dec.md)

## Arrivée du matériel et statut du banc réel

| Périmètre du banc | Statut matériel physique | Pré-validation simulée et Home Assistant |
|---|---|---|
| Shelly H&T Gen3 — BLE GATT, mise en service Wi-Fi, HTTP RPC, mDNS | `REAL_HARDWARE_VERIFIED` (11 déc. 2026) | Couvert par les suites unitaires/partenaire |
| Jalon 1 — Cadence USB-C de 5 min sur 60 min du Shelly H&T Gen3 | **Prévu** (capture live de 60 min en attente sur le banc) | `EMULATED / SIMULATED + HA` pré-validé (`test_shelly_cadence_simulated.py`) |
| Jalon 2 — MQTT Mosquitto Shelly H&T Gen3 + flux inter-appareils HA | **Prévu** (exécution sur broker Mosquitto physique en attente) | `EMULATED / SIMULATED + HA` pré-validé (`test_shelly_mqtt_and_ha.py`) |
| Jalon 3 — SONOFF `SNZB-02LD`, `SNZB-06P`, coordinateur Zigbee 3.0 (`ZBDongle-E`) | **Prévu** (matériel physique attendu dans les prochaines semaines) | `EMULATED / SIMULATED + HA` pré-validé (`test_mqtt_z2m_sensors.py`, `test_sonoff_zigbee_and_ha.py`) |
| Configuration YAML MQTT Home Assistant | Prête à pointer vers Mosquitto + Zigbee2MQTT physiques à réception | Pré-validée dans [ha_sawatell_mqtt.yaml](../partners/sawatell/tests/homeassistant/ha_sawatell_mqtt.yaml) |

## Jalon 1 (Simulé) — Cadence USB-C de 5 minutes sur 60 minutes du Shelly H&T Gen3

- **Modules exercés :** `ShellyHtG3Emulator`, [scripts/verify/shelly_cadence.py](../../scripts/verify/shelly_cadence.py), `tests/unit/test_shelly_cadence_simulated.py`
- **Périmètre :** Capture USB-C simulée sur 60 minutes validant le générateur de reçu exact et les seuils d’acceptation définis dans le [plan de banc Sawatell](../partners/sawatell/BENCH_PLAN.fr.md).

| Invariant | Seuil du banc | Résultat simulé (`EMULATED / SIMULATED`) |
|---|---|---|
| Nombre de remontées en 60 min | Au moins 10 remontées | **12 remontées** collectées (une par fenêtre de réveil de 5 minutes) |
| Intervalle médian | 300 s ± 10 % (270–330 s) | Médiane de **300 s** |
| Écart maximal | 600 s ou moins | **300 s** (<= 600 s) |
| Remontées inconditionnelles | Poursuite à température et humidité constantes | Confirmé : les 12 remontées en mode USB sont émises à température et humidité constantes |
| Honnêteté de veille | Aucune valeur inventée en veille profonde ; âge monotone | Confirmé : `ShellyHtG3Sleeping` géré honnêtement ; les lectures en cache vieillissent jusqu’au réveil ; l’état vide renvoie `sleeping_no_data` |
| TTL de fraîcheur USB | TTL USB de 15 minutes (900 s) ; lectures de réveil `fresh` | Confirmé : chaque remontée de réveil est `fresh` / `awake`, et expire proprement après 900 s |
| Confidentialité (zéro PII) | Aucun SSID, mot de passe, id brut, MAC ou IP LAN | Confirmé : zéro PII dans la sortie de l’adaptateur, les journaux et le reçu JSON de cadence |

~~~sh
python -m pytest tests/unit/test_shelly_cadence_simulated.py -v
~~~

## Jalon 2 (Simulé + HA) — MQTT 3.1.1 TCP en boucle locale et E2E Home Assistant (Shelly H&T Gen3)

- **Modules exercés :** Broker TCP MQTT 3.1.1 en boucle locale, `ShellyGen3Sensor` (`src/adapters/mqtt.py`, `src/fabric/mqtt_ingest.py`), E2E Home Assistant en boucle locale (`docs/partners/sawatell/tests/e2e/test_shelly_mqtt_and_ha.py`)
- **Périmètre :** Ingestion MQTT locale complète sur un vrai socket TCP MQTT 3.1.1 en boucle locale couplée à la synchronisation d’entités Home Assistant (`sensor.shelly_ht_g3_*`) et aux actions inter-appareils soumises à consentement.

| Invariant | Comportement attendu | Résultat simulé + HA (`EMULATED / SIMULATED + HA`) |
|---|---|---|
| Ingestion TCP MQTT 3.1.1 en boucle locale | Analyser `status/temperature:0`, `status/humidity:0`, `status/devicepower:0`, `status/wifi`, `events/rpc` et les messages retenus pendant la veille | Confirmé sur broker TCP MQTT 3.1.1 en boucle locale avec `ShellyGen3Sensor` |
| Mapping d’entités Home Assistant | Exposer les lectures Shelly via les entités `sensor.shelly_ht_g3_*` | Confirmé en E2E Home Assistant en boucle locale |
| Application stricte de la lecture seule | L’adaptateur capteur et la primitive runtime bloquent les écritures par défaut (`allow_writes=False`) | Confirmé : les tentatives d’écriture non autorisées sont refusées avant émission |
| Action inter-appareils HA pièce chaude (`> 24 °C`) | Déclencher l’action HA seulement après consentement explicite, vérifier la relecture, prendre en charge l’annulation exacte (Undo) | Confirmé : consentement exigé, état post-action relu et vérifié, Undo exact restaure l’état antérieur |
| Action inter-appareils HA pièce humide (`> 65 %`) | Déclencher l’action HA seulement après consentement explicite, vérifier la relecture, prendre en charge l’annulation exacte (Undo) | Confirmé : consentement exigé, état post-action relu et vérifié, Undo exact restaure l’état antérieur |
| Garde-fous fraîcheur et perte USB | Signaler honnêtement les valeurs périmées et le passage USB vers pile sans inventer de donnée live | Confirmé : expiration TTL et transition `external_power: false` propagées proprement |

~~~sh
python -m pytest docs/partners/sawatell/tests/e2e/test_shelly_mqtt_and_ha.py -v
~~~

## Jalon 3 (Simulé + HA) — SONOFF SNZB-02LD, SNZB-06P, ZBDongle-E et E2E Home Assistant

- **Modules exercés :** `src/adapters/sonoff_zigbee_emulator.py` (émulateurs `SNZB-02LD`, `SNZB-06P`, `ZBDongle-E`), `Zigbee2MqttSensor` (`src/adapters/mqtt.py`, `src/fabric/mqtt_ingest.py`), `tests/fabric/test_mqtt_z2m_sensors.py`, `docs/partners/sawatell/tests/e2e/test_sonoff_zigbee_and_ha.py`
- **Périmètre :** Émulation bout en bout d’un coordinateur Zigbee 3.0 et des capteurs SONOFF sur un broker TCP MQTT 3.1.1 en boucle locale et un harnais Home Assistant en boucle locale couvrant les configurations `ZHA` et `Zigbee2MQTT`.

| Invariant | Comportement attendu | Résultat simulé + HA (`EMULATED / SIMULATED + HA`) |
|---|---|---|
| Émulation coordinateur Zigbee 3.0 et interview | Émuler l’interview `ZBDongle-E` (EFR32MG21), la disponibilité, le LQI et les topics `zigbee2mqtt/<nom>` | Confirmé dans `sonoff_zigbee_emulator.py` et le broker TCP MQTT 3.1.1 en boucle locale |
| Ingestion `Zigbee2MqttSensor` | Analyser `SNZB-02LD` (température, pile, LQI) et `SNZB-06P` (booléen d’occupation, LQI) en lecture seule | Confirmé dans `test_mqtt_z2m_sensors.py` et `test_sonoff_zigbee_and_ha.py` |
| Entités Home Assistant (`ZHA` / `Zigbee2MQTT`) | Exposer `sensor.snzb02ld_temperature` et `binary_sensor.snzb06p_occupancy` compatibles avec `ZHA` et `Zigbee2MQTT` | Confirmé en E2E Home Assistant en boucle locale |
| Automatisation HA sur présence (`SNZB-06P`) | Exiger un consentement explicite avant d’agir sur un autre appareil HA, vérifier la relecture et exécuter un Undo exact | Confirmé : consentement vérifié, relecture validée, Undo exact restaure l’état initial |
| Automatisation HA sonde froide (`SNZB-02LD`) | Déclencher l’automatisation seuil froid avec consentement explicite, relecture vérifiée et Undo exact | Confirmé : consentement vérifié, relecture validée, Undo exact restaure l’état initial |
| Garde-fou faux positifs pièce vide | Maintenir `occupancy: false` sans aucune transition parasite durant une fenêtre pièce vide | Confirmé : le garde-fou pièce vide reste stable sans faux déclenchement |
| Filtrage confidentialité radar et IEEE | Réduire la présence à un booléen ; retirer les trames radar 5,8 GHz brutes et les adresses IEEE Zigbee des faits, du graphe et des journaux | Confirmé : données radar brutes et identifiants IEEE retirés avant la sortie d’ingestion |

~~~sh
python -m pytest tests/fabric/test_mqtt_z2m_sensors.py docs/partners/sawatell/tests/e2e/test_sonoff_zigbee_and_ha.py -v
~~~

## Configuration YAML MQTT pour Home Assistant

La configuration YAML MQTT compagnon pour Home Assistant est publiée dans [docs/partners/sawatell/tests/homeassistant/ha_sawatell_mqtt.yaml](../partners/sawatell/tests/homeassistant/ha_sawatell_mqtt.yaml).

- Définit les entités MQTT locales pour tout le trio Sawatell : `sensor.shelly_ht_g3_*` (température, humidité, alimentation externe, RSSI), `sensor.snzb02ld_temperature` et `binary_sensor.snzb06p_occupancy`.
- Aligne les préfixes de topics et charges utiles de disponibilité sur Mosquitto local et `Zigbee2MQTT` / `ZHA`, sans aucune dépendance cloud et en lecture seule côté capteurs.
- Pré-validée par les suites simulées en boucle locale ci-dessus ; prête à être chargée directement face au broker Mosquitto physique et au coordinateur Zigbee dès l’arrivée du matériel physique.

## Reproduire la suite complète simulée et Home Assistant

~~~sh
python -m pytest tests/unit/test_shelly_cadence_simulated.py tests/fabric/test_mqtt_z2m_sensors.py docs/partners/sawatell/tests/e2e/test_shelly_mqtt_and_ha.py docs/partners/sawatell/tests/e2e/test_sonoff_zigbee_and_ha.py -v
python -m dev.device_registry --check
python -m dev.check_docs
~~~

## Limites et passage sur matériel réel

- **Pas une preuve sur matériel physique :** Les émulateurs ne mesurent pas les interférences RF 2,4 GHz réelles, la dérive réelle de l’horloge de veille du Shelly H&T Gen3 sur 60 minutes, le comportement réseau/persistance d’un Mosquitto physique, la stabilité LQI/interview Zigbee réelle, la précision de référence ±0,5 °C du `SNZB-02LD` ni les réflexions radar 5,8 GHz réelles du `SNZB-06P`.
- **Critères matériel réel inchangés :** Tous les critères d’acceptation réussite/échec du [plan de banc Sawatell](../partners/sawatell/BENCH_PLAN.fr.md) restent obligatoires sur matériel physique.
- **Reprise directe à réception :** Dès l’arrivée des capteurs physiques `SONOFF SNZB-02LD`, `SONOFF SNZB-06P` et du coordinateur Zigbee 3.0 dans les prochaines semaines — ainsi qu’à l’issue des exécutions live de 60 minutes sur USB-C et sur Mosquitto physique pour le Shelly H&T Gen3 — le même script de vérification (`scripts/verify/shelly_cadence.py`), les mêmes adaptateurs et le même YAML Home Assistant seront exécutés sur matériel réel pour publier des fichiers de preuve `REAL_HARDWARE_VERIFIED` distincts (`docs/evidence/shelly-cadence-<date>.md` et `docs/evidence/sonoff-zigbee-<date>.md`).

**Liens :** [Sawatell × OpenBridge](../partners/SAWATELL.fr.md) · [Plan de banc](../partners/sawatell/BENCH_PLAN.fr.md) · [Guide Shelly H&T Gen3](../partners/shelly_ht_g3/README.fr.md) · [YAML MQTT Home Assistant](../partners/sawatell/tests/homeassistant/ha_sawatell_mqtt.yaml)
