> **Français** · [English](README.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Shelly H&T Gen3 — Guide d’intégration complet

<p align="center">
  <a href="https://sawatell.shop/"><img src="../../assets/readme/partner-sawatell.svg" width="100%" alt="Partenaire matériel officiel : Sawatell, capteur de température et d’humidité Shelly H&amp;T Gen3"></a>
</p>

<p align="center">
  <a href="https://sawatell.shop/products/shelly-plus-gen3-h-t-capteur-temperature-humidite"><img src="https://img.shields.io/badge/Shelly_H%26T_Gen3-Sawatell-2dd4bf?style=for-the-badge" alt="Shelly H&T Gen3 chez Sawatell"></a>
  <a href="../../DEVICE_EVIDENCE.json"><img src="https://img.shields.io/badge/Statut-REAL_HARDWARE_VERIFIED-1f2a52?style=for-the-badge" alt="Statut : vérifié sur matériel réel"></a>
  <a href="../../HARDWARE_TEST_MATRIX.md"><img src="https://img.shields.io/badge/Preuves-2_exécutions-0b5fa5?style=for-the-badge" alt="Deux exécutions vérifiées"></a>
</p>

Cette page est le guide d’intégration complet du capteur de température et d’humidité **Shelly H&T Gen3**, envoyé à
OpenBridge par le partenaire matériel **[Sawatell](https://sawatell.shop/)** (Poitiers, France). Il part d’une boîte
fermée, arrive à une lecture locale vérifiée, puis couvre la fréquence de remontée de 5 minutes demandée pour le
banc Sawatell, la collecte locale HTTP et MQTT, et les contrôles CI/CD.

Le guide s’adresse à un développeur qui n’a jamais vu le capteur. Chaque commande est prête à copier une fois les
paramètres remplacés. Chaque statut est étiqueté : **vérifié sur matériel réel**, **validé sur l’émulateur** ou
**prévu**.

## En bref

| Élément | Valeur |
|---|---|
| Appareil | Shelly H&T Gen3, modèle `S3SN-0U12A`, firmware `1.4.5` sur l’unité du banc |
| Partenaire | [Sawatell](https://sawatell.shop/), fiche produit officielle [Shelly Plus / Gen3 H&T](https://sawatell.shop/products/shelly-plus-gen3-h-t-capteur-temperature-humidite) |
| Mesuré sur l’unité réelle | BLE GATT : 18,6 °C, 58,6 % HR. Wi-Fi HTTP : 20,8 °C, 52,5 % HR, RSSI -44 dBm (première exécution) ; 20,2 °C, 52,2 % HR, RSSI -46 dBm et un écran Companion `VERIFIED` (exécution croisée). 11 déc. 2026 |
| Transports | HTTP RPC local, BLE GATT RPC, BTHome v2 passif, MQTT Gen3, découverte mDNS |
| Écritures | Désactivées par défaut ; un réglage d’affichage réversible (C/F) est en opt-in ; le Wi-Fi passe par une commande séparée |
| Réseau | Wi-Fi 2,4 GHz uniquement ; aucun compte cloud, aucun hub |
| Python | 3.12 ou plus récent ; bibliothèque standard seule (BLE : paquet facultatif `bleak`) |
| Preuves | [Exécution BLE](../../evidence/shelly-ble-11dec.md) · [Exécution Wi-Fi](../../evidence/shelly-wifi-11dec.md) · [registre](../../DEVICE_EVIDENCE.json) |

## Sommaire

1. [Ce que fait l’intégration](#1-ce-que-fait-lintégration)
2. [Fonctionnement](#2-fonctionnement)
3. [Prérequis](#3-prérequis)
4. [Installer OpenBridge](#4-installer-openbridge)
5. [Trouver le capteur](#5-trouver-le-capteur)
6. [Lire en Bluetooth LE](#6-lire-en-bluetooth-le)
7. [Rejoindre le réseau Wi-Fi](#7-rejoindre-le-réseau-wi-fi-une-fois-opt-in)
8. [Lire en HTTP local](#8-lire-en-http-local)
9. [Fréquence de remontée sur alimentation USB](#9-fréquence-de-remontée-sur-alimentation-usb-5-minutes)
10. [MQTT](#10-mqtt-facultatif)
11. [BTHome v2 passif](#11-bthome-v2-passif-facultatif)
12. [Utiliser le capteur dans OpenBridge](#12-utiliser-le-capteur-dans-openbridge)
13. [Banc de test et CI](#13-banc-de-test-et-ci)
14. [Dépannage](#14-dépannage)
15. [Sécurité et confidentialité](#15-sécurité-et-confidentialité)
16. [Preuves](#16-preuves)
17. [Support](#17-support)

## 1. Ce que fait l’intégration

OpenBridge lit le capteur **sur votre propre réseau** et ajoute la fraîcheur, l’état de veille et la provenance.
Il n’invente jamais de mesure et ne modifie jamais l’appareil de lui-même.

### Transports pris en charge

| Transport | Sens | Ce qu’OpenBridge lit | Statut sur matériel réel |
|---|---|---|---|
| **HTTP RPC local** | Lecture LAN | `Shelly.GetStatus`, `Shelly.GetDeviceInfo`, `HT_UI.GetConfig` | **Vérifié** le 11 déc. 2026 |
| **mDNS** (`_shelly._tcp`) | Découverte LAN | IP, port, `gen`, `app`, version firmware, id d’appareil (haché dans le graphe) | **Vérifié** le 11 déc. 2026 |
| **BLE GATT RPC** | Client local en lecture seule | `Shelly.GetStatus`, `Shelly.GetDeviceInfo` | **Vérifié** le 11 déc. 2026 |
| **BTHome v2 passif** | Écoute BLE passive | Température, humidité, batterie, alimentation externe | Décodeur testé sur émulateur ; aucune annonce BTHome observée sur ce modèle |
| **MQTT Gen3** | Abonnement à un broker local | `status/temperature:0`, `status/humidity:0`, `status/devicepower:0`, `status/wifi`, `events/rpc` | Validé sur émulateur ; broker réel prévu |

### Ce qu’OpenBridge peut faire, et ne peut pas faire

- ✅ Lire la température, l’humidité, le niveau et la tension de pile, l’alimentation externe, le RSSI Wi-Fi, le modèle et le firmware.
- ✅ Rapporter `freshness`, `sleep_state`, `reading_age_s`, `last_seen_utc` et `source_transport` avec chaque lecture.
- ✅ Découvrir le capteur en mDNS ou en Bluetooth LE.
- ✅ Changer l’unité d’affichage (C/F) seulement avec `allow_writes=True`, avec relecture et annulation exacte ; le runtime garde les écritures désactivées.
- ✅ Rejoindre un réseau Wi-Fi 2,4 GHz une fois, par une commande séparée en opt-in.
- ❌ Changer le firmware, redémarrer, réinitialiser, ou modifier MQTT, le cloud, le BLE, les webhooks, les scripts, les planifications ou tout autre réglage.
- ❌ Lire pendant la veille profonde. OpenBridge renvoie la dernière lecture connue, avec son âge affiché.

## 2. Fonctionnement

Le capteur dort entre deux fenêtres de réveil pour économiser sa pile et éviter l’auto-échauffement. Le port
HTTP 80 est fermé pendant la veille. OpenBridge traite la veille comme un état normal, pas comme une erreur.

| Étape | Ce qui se passe |
|---|---|
| Découverte | mDNS annonce `_shelly._tcp` ; le BLE annonce le nom `ShellyHTG3-…` |
| Lecture | L’adaptateur appelle le transport HTTP RPC ou BLE GATT et n’analyse que les champs autorisés |
| Validation | Température bornée à -40…85 °C, humidité à 0…100 %, RSSI à -120…0 dBm |
| Cache | La dernière lecture valide est conservée avec un âge monotone et une date UTC RFC 3339 |
| Sortie | `facts()` renvoie les mesures et les métadonnées de fraîcheur ; l’`id` brut, la MAC et l’IP LAN restent privés |

Le runtime ne sert jamais une valeur en cache comme si elle était live. Un capteur endormi donne
`sleep_state: sleeping_cached` avec `reading_age_s`, ou `sleeping_no_data` si aucune lecture n’a jamais eu lieu.

## 3. Prérequis

- **Capteur :** Shelly H&T Gen3 (modèle `S3SN-0U12A`). Les autres modèles Shelly Gen3 ne sont pas couverts par cet adaptateur.
- **Alimentation :** 4 piles AA (LR6) 1,5 V, ou une alimentation USB-C pour le banc. L’USB-C change le mode de remontée.
- **Réseau :** un réseau Wi-Fi 2,4 GHz. Le H&T Gen3 ne rejoint pas les réseaux 5 GHz.
- **Hôte :** Windows, Linux ou macOS avec Python 3.12 ou plus récent.
- **Bluetooth (facultatif) :** une clé Bluetooth LE (4.2 ou plus récente) et la dépendance facultative `bleak>=3.1.0,<4`.
- **Accès :** le capteur doit être accessible physiquement pour appuyer une fois sur son bouton `SEt`.

## 4. Installer OpenBridge

~~~sh
git clone https://github.com/toskaman/openbridge.git
cd openbridge
python -m pip install -e .
python -m pip install "bleak>=3.1.0,<4"   # seulement pour le BLE GATT et la mise en service BLE
python -m src.cli --version
~~~

OpenBridge s’exécute depuis le clone ; une installation en wheel n’est pas prise en charge, car l’application lit
des fichiers placés à côté du code. Aucun compte cloud n’est nécessaire.

## 5. Trouver le capteur

### mDNS

Réveillez le capteur par une courte pression sur `SEt`, puis lancez une recherche bornée :

~~~sh
python -c "from src.fabric import mdns; import json; print(json.dumps(mdns.discover(services=['_shelly._tcp']), indent=2))"
~~~

Une réponse saine contient une entrée `instances` avec `gen: 3`, `app: HTG3`, la version firmware, le port et
l’adresse privée. La sortie de recherche peut aussi contenir l’id brut de l’appareil ; OpenBridge le hache avant
son entrée dans le graphe. L’adresse sert localement et n’est jamais écrite dans les documents publics.

### Bluetooth LE

Une écoute BLE passive montre le nom annoncé `ShellyHTG3-…` quand le capteur est réveillé. Sous Windows, utilisez
une clé Bluetooth LE (4.2 ou plus récente) avec le bon pilote ; voir le [dépannage](#14-dépannage). Gardez
l’adresse BLE privée.

## 6. Lire en Bluetooth LE

Le BLE fonctionne sans Wi-Fi et sans aucun compte. Il fonctionne seulement quand le capteur est réveillé.

~~~sh
python -c "from src.adapters.shelly_ht_g3 import ShellyHtG3, ShellyHtG3BleRpcTransport; d=ShellyHtG3(ShellyHtG3BleRpcTransport('<adresse BLE>', timeout=20)); print(d.facts())"
~~~

Forme de sortie attendue (valeurs de l’exécution du 11 déc. 2026) :

~~~text
[{'name': 'temperature_c', 'value': 18.6, 'unit': 'C'},
 {'name': 'humidity_pct', 'value': 58.6, 'unit': '%'},
 {'name': 'external_power', 'value': True, 'unit': ''},
 {'name': 'source_transport', 'value': 'ble_gatt_rpc', 'unit': ''},
 {'name': 'freshness', 'value': 'fresh', 'unit': ''},
 {'name': 'sleep_state', 'value': 'awake', 'unit': ''}]
~~~

Si le capteur s’endort pendant la connexion, le transport lève `ShellyHtG3Sleeping`. C’est normal. Appuyez sur
`SEt` et relisez.

## 7. Rejoindre le réseau Wi-Fi (une fois, opt-in)

L’adaptateur est en lecture seule et ne change jamais le Wi-Fi. Pour la première installation seulement, une
commande séparée envoie `WiFi.SetConfig` en BLE avec le SSID de la station, le mot de passe et `enable: true`.

### Avant de commencer

1. Utilisez un réseau **2,4 GHz**. Un réseau 5 GHz seul échouera.
2. Appuyez une fois sur `SEt` pour réveiller le capteur.
3. Préparez l’adresse BLE.

### Lancer la commande

~~~sh
python -m src.adapters.shelly_ht_g3_commission --address <adresse BLE> --ssid <SSID 2,4 GHz> --yes
~~~

La commande demande le mot de passe Wi-Fi. Pour un script, lisez une ligne sur stdin :

~~~sh
printf '%s\n' "$WIFI_PASSWORD" | python -m src.adapters.shelly_ht_g3_commission --address <adresse BLE> --ssid <SSID 2,4 GHz> --password-stdin --yes
~~~

### Ce que la commande écrit

- Elle envoie seulement `config.sta` (SSID, mot de passe, `enable: true`), puis interroge `Shelly.GetStatus` jusqu’à ce que le capteur annonce une IP ou que le délai expire.
- Elle ne redémarre jamais, ne met pas à jour le firmware et ne change aucun autre réglage.
- Le mot de passe n’est jamais journalisé, stocké ni renvoyé.
- Sur l’unité du banc, la réponse a été `wifi_status: connected`, `connected: true`, `restart_required: false`.
- Si la confirmation échoue, la configuration reste stockée. Réveillez le capteur et relancez la commande pour la vérifier.

## 8. Lire en HTTP local

Une fois le Wi-Fi rejoint, lisez le capteur par son adresse LAN :

~~~sh
python -c "from src.adapters.shelly_ht_g3 import ShellyHtG3, ShellyHtG3HttpTransport; print(ShellyHtG3(ShellyHtG3HttpTransport('<adresse LAN>')).facts())"
~~~

La première lecture Wi-Fi sur le banc a renvoyé **20,8 °C**, **52,5 % HR**, **RSSI -44 dBm**, avec
`source_transport: http_rpc`, `freshness: fresh`, `sleep_state: awake` et `reading_age_s: 0`.

### Fraîcheur et états de veille

| Champ | Signification |
|---|---|
| `freshness: fresh` | La lecture est dans la fenêtre TTL du transport (15 min sur USB, 2 h sur pile) |
| `freshness: stale` | La lecture est valide mais plus ancienne que le TTL ; affichez-la comme datée, jamais comme live |
| `sleep_state: awake` | Le capteur a répondu pendant cette lecture |
| `sleep_state: sleeping_cached` | Le capteur n’a pas répondu ; la dernière lecture valide revient avec son âge |
| `sleep_state: sleeping_no_data` | Le capteur n’a pas répondu et aucune lecture n’existe ; `facts()` est vide |
| `reading_age_s` | Secondes depuis la dernière lecture valide, lues sur une horloge monotone |
| `source_transport` | `http_rpc`, `ble_gatt_rpc`, `ble_bthome_v2`, `mqtt_gen3` ou `http_push` |

Une réponse vide est honnête : OpenBridge ne remplace jamais une mesure absente par `0 °C` ou `0 %`.

## 9. Fréquence de remontée sur alimentation USB (5 minutes)

Sawatell a demandé **une remontée toutes les 5 minutes sur alimentation USB-C**, pour valider la collecte locale
HTTP et MQTT, un banc CI/CD prévisible et les tests d’automatisation entre appareils. Shelly documente ce mode
alimenté par USB : le capteur remonte toutes les 5 minutes, **que les seuils de température ou d’humidité soient
atteints ou non**. L’intervalle est fixé par le firmware ; il n’existe pas de réglage de 5 minutes à modifier.

Sur pile, le comportement diffère : une remontée périodique toutes les 2 heures, plus des remontées déclenchées par
le franchissement d’un seuil. Le banc valide donc la cadence USB ; les remontées sur seuil relèvent d’un test séparé
sur pile, si nécessaire.

**Statut : comportement documenté ; l’exécution d’acceptation de 60 minutes a démarré le 11 décembre 2026 à 16 h 49 (heure locale) et était encore en attente au moment de la rédaction. Elle n’a pas produit de PASS.** Cette section est un protocole, pas un résultat mesuré. Sources : [schémas de réveil Shelly](https://support.shelly.cloud/en/support/solutions/articles/103000226308-wake-up-schemes-and-data-reporting-for-shelly-plus-h-t-and-shelly-gen3-h-t-devices) · [spécifications Shelly H&T Gen3](https://www.shelly.com/products/shelly-h-t-gen3-1).

### Ce que fait le capteur

- Sur alimentation USB-C, `DevicePower:0.external.present` vaut `true` et le capteur remonte toutes les 5 minutes, sans attendre un changement de seuil.
- Sur pile, il se réveille à intervalles fixés, remonte toutes les 2 heures, et envoie une remontée en plus quand un seuil de température ou d’humidité est franchi.
- L’intervalle USB de 5 minutes est préréglé par le firmware ; OpenBridge ne le change pas.
- Le capteur continue de dormir entre les fenêtres : une requête HTTP peut expirer même quand la cadence est correcte.

### Ce que fait OpenBridge

- L’adaptateur en lecture seule **observe** la cadence ; il ne change pas la configuration de veille ou de remontée.
- Chaque lecture réussie rafraîchit le cache ; chaque expiration renvoie la lecture en cache avec un âge honnête.
- Sur USB, la fenêtre fraîche est de 15 minutes : une cadence de 5 minutes reste `fresh` entre deux remontées.
- Pour une collecte continue, préférez MQTT (le broker reçoit chaque remontée) à un sondage HTTP serré.

### Test d’acceptation sur le banc

1. Alimentez le capteur en USB-C et appuyez une fois sur `SEt`.
2. Lancez le collecteur : abonnement MQTT, ou sondage HTTP toutes les 30 s qui tolère `ShellyHtG3Sleeping`.
3. Enregistrez 60 minutes d’horodatages sans réveil manuel.
4. Comparez les écarts entre remontées au tableau ci-dessous.

| Contrôle | Condition de réussite |
|---|---|
| Échantillons | Au moins 10 remontées réussies en 60 min |
| Intervalle médian | 300 s ± 10 % (270–330 s) |
| Écart maximal | 600 s ou moins |
| Honnêteté | Aucune valeur inventée pendant une expiration ; `reading_age_s` augmente jusqu’à la remontée suivante |
| Fraîcheur | Chaque nouvelle remontée renvoie `freshness: fresh` et `sleep_state: awake` |
| Remontées inconditionnelles | Les remontées de 5 minutes continuent sans aucun changement de température ou d’humidité |

Consignez le résultat dans un nouveau fichier de preuve et dans `docs/DEVICE_EVIDENCE.json`. D’ici là, la valeur de
5 minutes est une cible de banc, pas une vérification. Le protocole complet, avec le volet Zigbee, est dans le
[plan de banc Sawatell](../sawatell/BENCH_PLAN.md).

### Résultat croisé (11 déc. 2026)

Après une pression sur `SEt`, la lecture HTTP live a renvoyé **20,2 °C / 52,2 % HR / RSSI -46 dBm**, avec
`fresh/awake` et l’alimentation USB. Une recherche mDNS bornée a trouvé `_shelly._tcp` et enregistré le capteur
dans le graphe. L’action `companion_show_sensors` a été `BLOCKED` avant cet enregistrement, puis **`VERIFIED`** ;
le Companion appairé a affiché `20,2°C · 52,2% · USB`. Le reçu complet, avec les autres appareils et les limites
exactes, est dans [la preuve croisée](../../evidence/wifi-cross-device-11dec.md).

Cette exécution confirme la chaîne locale Wi-Fi Shelly → OpenBridge → Companion. Elle ne confirme **pas** la
cadence de 5 minutes : le collecteur de 60 minutes était encore en attente, et un sondage HTTP ne peut pas
réveiller le capteur. Préférez MQTT avec statut retenu pour la cadence Sawatell, et gardez HTTP pour une lecture
à la demande.

## 10. MQTT (facultatif)

MQTT est le meilleur collecteur pour une cadence de 5 minutes, car le broker reçoit chaque remontée au lieu de
sonder un port HTTP endormi.

1. Le propriétaire active MQTT sur le capteur (application ou interface web Shelly) et le pointe vers un broker local. OpenBridge ne change jamais ce réglage.
2. OpenBridge s’abonne en lecture seule à `<prefix>/status/temperature:0`, `<prefix>/status/humidity:0`, `<prefix>/status/devicepower:0`, `<prefix>/status/wifi` et `<prefix>/events/rpc`.
3. Les lectures retenues survivent à la veille ; l’adaptateur garde les valeurs en cache avec `max_age=None`.

Statut : le parseur, l’ingestion TCP MQTT 3.1.1 en boucle locale et l’E2E Home Assistant en boucle locale
(`sensor.shelly_ht_g3_*`) sont **émulés / simulés** (`EMULATED / SIMULATED + HA`, pas du matériel réel) — voir
[sawatell-simulated-suite-11dec.fr.md](../../evidence/sawatell-simulated-suite-11dec.fr.md) et la configuration YAML
MQTT compagnon pour Home Assistant [ha_sawatell_mqtt.yaml](../sawatell/tests/homeassistant/ha_sawatell_mqtt.yaml).
L’exécution live de cadence USB-C de 60 minutes et l’exécution sur un broker Mosquitto physique restent **prévues** ;
voir le [plan de banc Sawatell](../sawatell/BENCH_PLAN.fr.md). La configuration générique est dans le
[guide MQTT](../../MQTT.fr.md).

## 11. BTHome v2 passif (facultatif)

OpenBridge inclut un décodeur pour les données de service BTHome v2 en clair (`0xFCD2`) des capteurs Shelly. Shelly
documente le Bluetooth du H&T Gen3 pour l’inclusion, et aucune annonce BTHome n’a été capturée sur cette unité :
traitez ce chemin comme **non vérifié sur ce modèle**. Si une capture montre du BTHome, OpenBridge décode la
température, l’humidité, la pile, la tension de pile et l’alimentation externe, et signale `bthome_encrypted` sans
deviner quand le chiffrement est actif.

- Aucun Wi-Fi et aucun compte ne sont nécessaires.
- La radio BLE de l’hôte doit être allumée, et le capteur doit annoncer BTHome.
- Statut : le décodeur et l’ingestion sont **validés sur l’émulateur** ; une capture BTHome réelle est prévue.
- Une balise répétée avec le même `packet_id` ne rafraîchit pas artificiellement la fraîcheur.

## 12. Utiliser le capteur dans OpenBridge

Le runtime expose la primitive en lecture seule `shelly_ht_g3_read`. Elle renvoie les mêmes faits, le libellé de
source, les métadonnées de fraîcheur et un résumé court comme `USB · 20.8 C · 52.5 %`.

Lancez le serveur local dans un terminal. Il reste actif ; appuyez sur `Ctrl+C` dans ce terminal pour l’arrêter :

~~~sh
python -m src.cli serve --port 18765
~~~

Ouvrez `http://127.0.0.1:18765` pour la page locale. La lecture passe par la primitive runtime
`shelly_ht_g3_read`, utilisée par les fonctions capteurs d’OpenBridge et le Companion appairé
(`companion_show_sensors`). Si le port 18765 est déjà utilisé, ajoutez `--port 18766` et ouvrez l’adresse
correspondante.

Dans un second terminal, vérifiez la découverte depuis la CLI :

~~~sh
python -m src.cli devices discover --providers mdns,ble
python -m src.cli devices list
python -m src.cli devices inspect "<nom de l’appareil>"
~~~

Utilisez la valeur `label` affichée par `devices list`, entre guillemets ; la valeur `key` n’est pas acceptée.
`devices list` lit l’instantané de la CLI écrit par `devices discover`, et la page ne le lit pas. La découverte peut
demander une fenêtre de réveil ; appuyez sur `SEt` si le capteur dort.

> **Écran Companion :** un appui depuis un Companion fixe maintenant son propre `relay_id`, donc l’écran reste sur ce téléphone.
> Pour un appel direct, passez un `relay_id` explicite ; avec plusieurs Companions en ligne, OpenBridge refuse avec
> `AMBIGUOUS_RELAY` au lieu de sélectionner le premier. C’est testé unitairement, pas rejoué sur deux téléphones physiques.
> L’enregistrement dans le graphe est obligatoire : une lecture directe réussie ne suffit pas.

Exemples d’automatisations que le capteur peut alimenter, avec l’accord du propriétaire :

- Température ambiante au-dessus de 24 °C : afficher une alerte sur le téléphone ou la montre appairés, et proposer de baisser le chauffage.
- Humidité au-dessus de 65 % : demander d’aérer la pièce, avec un rappel si le niveau reste haut.
- Perte de l’alimentation USB : signaler que le capteur passe sur pile, donc que la cadence attendue change.

Ce sont des exemples, pas des affirmations d’automatisations testées sur cette unité. OpenBridge exige toujours le
consentement pour une action qui change un autre appareil, et relit l’autre appareil après l’action.

### Sur un casque de réalité mixte

Tant que la passerelle spatiale tourne, elle interroge le capteur chaque seconde, car sur alimentation USB il ne
répond qu’environ 4 s toutes les 6 minutes à peu près. Mesuré sur le vrai capteur dans la nuit du 30 au 31 décembre
2026 ; la passerelle a capté deux relevés, à 6 minutes d’écart : 20,4 °C, 60,1 % HR, puis 20,5 °C, 59,7 % HR. Entre deux relevés, le casque reçoit la dernière mesure avec l’heure où elle a
été prise, pendant 24 heures au plus, et l’état `asleep`. La passerelle ne fait que lire ; elle ne change aucun
réglage du capteur.

## 13. Banc de test et CI

Tests ciblés de cette intégration :

~~~sh
python -m pytest tests/partners/test_shelly_ht_g3.py tests/partners/test_shelly_ht_g3_commission.py tests/runtime/test_primitives.py tests/fabric/test_ble_discovery.py tests/fabric/test_mqtt.py -v
~~~

Suites de pré-validation simulées et Home Assistant en boucle locale (`EMULATED / SIMULATED + HA` — pas du matériel
réel, en attente des exécutions live de cadence USB-C de 60 minutes et sur broker Mosquitto physique ; documentées
dans [sawatell-simulated-suite-11dec.fr.md](../../evidence/sawatell-simulated-suite-11dec.fr.md) avec
[ha_sawatell_mqtt.yaml](../sawatell/tests/homeassistant/ha_sawatell_mqtt.yaml)) :

~~~sh
python -m pytest tests/unit/test_shelly_cadence_simulated.py tests/fabric/test_mqtt_z2m_sensors.py docs/partners/sawatell/tests/e2e/test_shelly_mqtt_and_ha.py docs/partners/sawatell/tests/e2e/test_sonoff_zigbee_and_ha.py -v
~~~

Contrôles du dépôt utilisés par la CI :

~~~sh
python -m unittest discover -s tests
python -m dev.device_registry --check
python -m dev.check_docs
~~~

Le rapport de compatibilité matérielle est généré depuis `docs/DEVICE_EVIDENCE.json` ; lancez
`python -m dev.device_registry --render` après avoir ajouté une preuve, et ne modifiez jamais la matrice à la main.
Le plan de banc décrit la tâche CI prévue qui mesure la cadence de 5 minutes et enregistre un reçu à chaque
exécution.

## 14. Dépannage

| Symptôme | Cause | Correction |
|---|---|---|
| mDNS et HTTP ne trouvent rien | Le capteur dort et le port 80 est fermé | Appuyez sur `SEt`, puis réessayez pendant la fenêtre de réveil |
| `ShellyHtG3Sleeping` | Veille profonde normale | Utilisez la lecture en cache et son `reading_age_s`, ou réessayez après un réveil |
| La mise en service Wi-Fi échoue | Réseau 5 GHz, mauvais mot de passe, ou capteur endormi | Utilisez un réseau 2,4 GHz, vérifiez le mot de passe, appuyez sur `SEt` et réessayez |
| Le scan BLE Windows ne voit rien | Pilote Microsoft générique sur certaines clés Realtek | Installez le pilote Realtek `1.9.1038.3024` pour la clé StarTech BT 5.3 (`VID_14B0` / `PID_047A`), puis réénumérez-la |
| La pile affiche `0 %` et `0,01 V` | L’alimentation USB-C est présente sur cette unité | Lisez `external_power: true` ; ne traitez pas `0 %` comme une pile vide |
| Une lecture renvoie `[]` | Aucune lecture n’a jamais été observée et le capteur dort | Réveillez-le une fois ; `facts()` est vide exprès plutôt qu’inventé |

## 15. Sécurité et confidentialité

- **Lecture seule par défaut** (`allow_writes=False`). La primitive runtime refuse les écritures.
- **Refus de politique :** firmware, OTA, redémarrage, réinitialisation usine, Wi-Fi, MQTT, cloud, auth, BLE, webhooks, scripts, KVS et planifications sont refusés avant tout envoi réseau.
- **Deux opt-ins explicites :** l’unité d’affichage (C/F) est un réglage réversible qui exige `allow_writes=True`, avec relecture et annulation exacte ; la commande séparée de mise en service Wi-Fi exige `--yes` et n’écrit que le SSID et le mot de passe de la station.
- **LAN seulement :** les requêtes HTTP vont vers des adresses locales, sans redirection 3xx et avec un délai de 4 s.
- **Privé par défaut :** l’`id` brut, l’adresse MAC et l’IP LAN sont exclus de `facts()` et des preuves publiques, et le graphe utilise une identité salée `opaque('shelly_id', …)`. **Corrigé le 11 déc. 2026 :** quand un label mDNS exposerait le nom d’hôte ou la MAC (`shellyhtg3-<mac>`, MAC de 12 hexadécimaux seule, ou forme avec deux-points/tirets), il est remplacé par `Shelly H&T Gen3` ; un nom TXT convivial non identifiant est conservé. L’hôte est haché dans le graphe ; l’`id`/la MAC bruts ne sont pas stockés. Test de régression : `tests/unit/test_discovery.py` couvre les deux ordres de fusion et les trois formes de MAC. Ce correctif est testé unitairement, pas rejoué sur le capteur réel.
- **Secrets :** le mot de passe Wi-Fi est lu à l’invite ou sur stdin, utilisé une fois, et jamais journalisé ni stocké.

## 16. Preuves

| Exécution | Ce qui a été mesuré | Dossier |
|---|---|---|
| BLE GATT, 11 déc. 2026 | 18,6 °C, 58,6 % HR, modèle `S3SN-0U12A`, firmware `1.4.5`, alimentation externe | [shelly-ble-11dec.md](../../evidence/shelly-ble-11dec.md) |
| Wi-Fi + HTTP + mDNS, 11 déc. 2026 | 20,8 °C, 52,5 % HR, RSSI -44 dBm, `wifi_status: connected`, mDNS `HTG3` | [shelly-wifi-11dec.md](../../evidence/shelly-wifi-11dec.md) |
| Wi-Fi croisé, 11 déc. 2026 | 20,2 °C, 52,2 % HR, RSSI -46 dBm ; mDNS `_shelly._tcp` ; `companion_show_sensors` `VERIFIED` sur le Companion | [wifi-cross-device-11dec.md](../../evidence/wifi-cross-device-11dec.md) |
| Pré-validation simulée et boucle locale HA, 11 déc. 2026 (`EMULATED / SIMULATED + HA` — PAS du matériel réel) | Cadence simulée 60 min (12 remontées, médiane 300 s), MQTT 3.1.1 TCP en boucle locale, E2E HA + [ha_sawatell_mqtt.yaml](../sawatell/tests/homeassistant/ha_sawatell_mqtt.yaml) (en attente des exécutions live 60 min et Mosquitto physique) | [sawatell-simulated-suite-11dec.fr.md](../../evidence/sawatell-simulated-suite-11dec.fr.md) |

Les exécutions BLE et la première exécution Wi-Fi sont `VERIFIED` dans [DEVICE_EVIDENCE.json](../../DEVICE_EVIDENCE.json)
et figurent dans la [HARDWARE_TEST_MATRIX.md](../../HARDWARE_TEST_MATRIX.md) générée. L’exécution croisée
ci-dessus est un reçu de banc et ne modifie pas le registre. BTHome v2 passif, le MQTT en boucle locale, la
cadence simulée de 60 minutes et la suite Home Assistant en boucle locale restent **émulés / simulés** (sans
modifier le registre) en attente des exécutions live USB-C de 60 minutes et sur Mosquitto physique.

## 17. Support

- **Matériel et produit :** [Sawatell](https://sawatell.shop/), la [fiche produit Shelly Plus / Gen3 H&T](https://sawatell.shop/products/shelly-plus-gen3-h-t-capteur-temperature-humidite).
- **Intégration :** [info@lepcpro.fr](mailto:info@lepcpro.fr), avec la commande exacte, la sortie et la version firmware du capteur. N’envoyez jamais le mot de passe Wi-Fi ni l’adresse LAN privée.
- **Engagements partenaire :** [Sawatell × OpenBridge](../SAWATELL.fr.md) · [engagements](../COMMITMENTS.fr.md) · [plan de banc](../sawatell/BENCH_PLAN.fr.md) · [backlog d’améliorations](IMPROVEMENTS.fr.md).

<p align="center"><sub>Construit avec le kit d’intégration OpenBridge sous Apache 2.0. Shelly H&T Gen3 fourni par Sawatell. La version anglaise fait foi.</sub></p>
