> **Français** · [English](MQTT.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Passerelle MQTT

Connectez OpenBridge à un broker MQTT local (Mosquitto et équivalents), et les prises et variateurs Tasmota,
les relais Shelly Gen1 et les lumières et prises Zigbee2MQTT le rejoignent immédiatement — avec la couche propre
à OpenBridge par-dessus : actions autorisées par liste, relecture avant de dire « c’est fait », Undo exact,
reçus et refus.

> **État de validation :** validé par émulateur contre un faux broker en boucle locale
> (`tests/fabric/test_mqtt.py`, 14 tests : vecteurs de codec, connexion/abonnement/publication, les trois
> familles, découverte, ingestion). Aucune exécution contre un vrai broker pour l’instant.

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
openbridge mqtt do --host 192.168.1.10 --family tasmota --id tasmota_plug --action power --value on --consent ALLOW
openbridge mqtt do --host 192.168.1.10 --family z2m --id bulb --action brightness --value 50 --consent ALLOW
```

## Ce qu’OpenBridge peut faire

| Appareil | Lectures | Actions | Undo |
|---|---|---|---|
| Prise/variateur Tasmota | power, brightness | on, off, brightness, toggle | exact (power, brightness) |
| Relais Shelly Gen1 | power, watts | on, off, toggle | exact (power) |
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
- Zigbee2MQTT : lit `zigbee2mqtt/<name>` ; écrit `zigbee2mqtt/<name>/set` (brightness 0–254).

La découverte s’abonne à `tele/+/STATE`, `shellies/+/relay/+` et `zigbee2mqtt/+` pendant une durée bornée ; les
topics bridge, availability et `/set` sont ignorés. Les topics bruts restent hors de l’instantané du graphe
(uniquement des identifiants opaques et des libellés) ; voir le test d’ingestion.

## Prévu : un vrai broker (ChinaPC W6)

L’évaluation ChinaPC W6 fait tourner Zigbee2MQTT et Mosquitto sur du matériel réel, et relit la prise connectée
sur son topic `zigbee2mqtt/<name>`, indépendamment de Home Assistant ([plan](partners/CHINAPC.fr.md)). En attente de
la livraison du matériel ; d’ici là, l’état ci-dessus reste valable.

## Limites

- Sous-ensemble de MQTT 3.1.1 : QoS 0–1, pas de TLS (LAN uniquement, documenté), pas de service de messages
  retenus, pas de MQTT 5.
- Pas de Shelly Gen2+ (dialecte RPC-sur-MQTT différent), pas encore de volets/stores Tasmota (même schéma).
- Le client fonctionne par interrogation, sans thread d’arrière-plan : les appelants doivent interroger
  régulièrement.
