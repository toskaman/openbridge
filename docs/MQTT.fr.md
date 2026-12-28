> **Français** · [English](MQTT.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Passerelle MQTT

Connectez OpenBridge à un broker MQTT local (Mosquitto et équivalents), et les prises et variateurs Tasmota,
les relais Shelly Gen1, les capteurs Shelly Gen2+/Gen3 (en lecture seule) et les lumières et prises
Zigbee2MQTT le rejoignent immédiatement — avec la couche propre à OpenBridge par-dessus : actions autorisées
par liste, relecture avant de dire « c’est fait », Undo exact, reçus et refus.

> **État de validation :** validé par émulateur contre un faux broker en boucle locale
> (`tests/fabric/test_mqtt.py` : vecteurs de codec, connexion/abonnement/publication, Tasmota, Shelly Gen1,
> capteurs Shelly Gen2+/Gen3, Zigbee2MQTT, découverte, ingestion). Aucune exécution contre un vrai broker
> Mosquitto pour l’instant.

## Connexion

Pointez OpenBridge vers le broker (LAN uniquement, nom d’utilisateur/mot de passe facultatifs) :

```python
from src.adapters import mqtt as M
from src.fabric import mqtt_ingest as MI
from src.fabric.registry import Registry

client = M.Client('192.168.1.10', username='openbridge', password='...')
client.connect()
reg = Registry()
MI.ingest_mqtt(reg, client, salt, seconds=5.0)
```

La même chose en ligne de commande (les mots de passe passent uniquement par l’environnement, jamais sur la
ligne de commande) :

```sh
openbridge mqtt discover --host 192.168.1.10 --user openbridge --password-env MQTT_PASSWORD
openbridge mqtt read --host 192.168.1.10 --family shelly_gen3_sensor --id shellyhtg3-demo
openbridge mqtt do --host 192.168.1.10 --family tasmota --id tasmota_plug --action power --value on --consent ALLOW
openbridge mqtt do --host 192.168.1.10 --family z2m --id bulb --action brightness --value 50 --consent ALLOW
```

## Ce qu’OpenBridge peut faire

| Appareil | Lectures | Actions | Undo |
|---|---|---|---|
| Prise/variateur Tasmota | power, brightness | on, off, brightness, toggle | exact (power, brightness) |
| Relais Shelly Gen1 | power, watts | on, off, toggle | exact (power) |
| Capteur Shelly Gen2+/Gen3 | temperature_c, humidity_pct, battery_pct, battery_v, external_power, wifi_rssi_dbm | lecture seule | n/a |
| Lumière/prise Zigbee2MQTT | power, brightness | on, off, brightness, toggle | exact (power, brightness) |

Chaque écriture est publiée en QoS 1 et relue depuis les topics d’état (fenêtre de 6 s par défaut) ; une action
encore non confirmée est signalée comme *non vérifiée*, jamais comme faite. Un appareil silencieux n’est jamais
signalé comme ayant réussi non plus (`test_silent_device_never_reported_done`).

## Refusé par la politique

Aucun chemin de firmware, OTA, réinitialisation ou configuration n’existe dans le transport (`Update`, `Reset`
et consorts n’ont pas d’émetteur) ; `POLICY` les refuse avant tout envoi, comme partout ailleurs.

## Topics (conventions fixes)

- Tasmota : lit `tele/<t>/STATE`, `stat/<t>/POWER`, `stat/<t>/RESULT` ; écrit `cmnd/<t>/Power|Dimmer`.
- Shelly Gen1 : lit `shellies/<id>/relay/<n>` (+ `/power` en watts) ; écrit `.../command`.
- Capteurs Shelly Gen2+/Gen3 (ex. Shelly H&T Gen3) : lit `<prefix>/status/temperature:0`,
  `<prefix>/status/humidity:0`, `<prefix>/status/devicepower:0`, `<prefix>/status/wifi` et
  `<prefix>/events/rpc` (`NotifyFullStatus` / `NotifyStatus`) ; lecture seule, conserve les valeurs en cache
  pendant la veille profonde (`max_age=None`).
- Zigbee2MQTT : lit `zigbee2mqtt/<name>` ; écrit `zigbee2mqtt/<name>/set` (brightness 0–254).

La découverte s’abonne à `tele/+/STATE`, `shellies/+/relay/+`, `zigbee2mqtt/+`,
`+/status/temperature:0`, `+/status/humidity:0` et `+/events/rpc` pendant une durée bornée ; les
topics bridge, availability et `/set` sont ignorés. Les topics bruts restent hors de l’instantané du graphe
(uniquement des identifiants opaques et des libellés) ; voir le test d’ingestion.

## Prévu : un vrai broker (ChinaPC W6)

Zigbee2MQTT et Mosquitto tournent sur le ChinaPC W6, sur du matériel réel, avec un capteur de mouvement et un capteur
d’ouverture appairés ([preuve](evidence/sonoff-w6-21dec.md)). Relire la prise connectée sur son topic
`zigbee2mqtt/<name>`, indépendamment de Home Assistant, fait partie de l’évaluation ChinaPC et n’est pas encore exécuté
([plan](partners/CHINAPC.fr.md)).

## Limites

- Sous-ensemble de MQTT 3.1.1 : QoS 0–1, pas de TLS (LAN uniquement, documenté), pas de service de messages
  retenus, pas de MQTT 5.
- Le support Shelly Gen2+/Gen3 couvre actuellement la lecture seule des capteurs (`status/*` et `events/rpc`, validé par émulateur uniquement ; aucun essai sur un vrai broker Mosquitto pour l’instant) ; le pilotage/écriture RPC-sur-MQTT Shelly Gen2+/Gen3 et les volets/stores Tasmota ne sont pas encore implémentés.
- Le client fonctionne par interrogation, sans thread d’arrière-plan : les appelants doivent interroger
  régulièrement.
