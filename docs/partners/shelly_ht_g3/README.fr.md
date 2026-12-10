> **Français** · [English](README.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Shelly H&T Gen3 — Intégration OpenBridge

Partenaire matériel : **[Sawatell](https://sawatell.shop/)** — fiche produit :
**[Shelly Plus / Gen3 H&T](https://sawatell.shop/products/shelly-plus-gen3-h-t-capteur-temperature-humidite)**
(voir aussi [Sawatell × OpenBridge](../SAWATELL.fr.md)).

> **État de validation :** `SIMULATED_VERIFIED` (émulateur, HTTP RPC en boucle locale, vecteurs de trames
> BTHome v2, faux broker MQTT Gen3, découverte mDNS et tests de primitive runtime). La preuve sur matériel
> réel ne sera enregistrée dans [DEVICE_EVIDENCE.json](../../DEVICE_EVIDENCE.json) et publiée dans
> [HARDWARE_TEST_MATRIX.md](../../HARDWARE_TEST_MATRIX.md) qu’après une exécution vérifiée sur le capteur physique.

## Transports pris en charge

| Transport | Mode | Détails | Comportement en veille profonde |
|---|---|---|---|
| **Shelly Gen3 HTTP RPC** | Lecture LAN locale (lecture seule par défaut) | `GET /rpc/Shelly.GetStatus`, `GET /rpc/Shelly.GetDeviceInfo`, `GET /rpc/HT_UI.GetConfig` (LAN uniquement, sans redirections 3xx) | En cas de timeout pendant le sommeil, repli sur le dernier état connu avec `reading_age_s`, `last_seen_utc`, `freshness` et `sleep_state` — aucune mesure inventée |
| **BLE passif + BTHome v2** | Écoute locale passive (`0xFCD2`) | Décode les données de service BTHome v2 en clair (`temperature_c`, `humidity_pct`, `battery_pct`, `battery_v`, `external_power`) ; signale `bthome_encrypted` sans deviner | Fonctionne pendant la veille Wi-Fi lorsque les balises BTHome sont actives et la radio BLE de l’hôte allumée |
| **MQTT Gen2+/Gen3** | Broker LAN local (lecture seule) | S’abonne à `<prefix>/status/temperature:0`, `humidity:0`, `devicepower:0`, `wifi` et `<prefix>/events/rpc` ([guide MQTT](../../MQTT.fr.md)) | Conserve les lectures retenues en cache pendant la veille (`max_age=None`) ; validé sur émulateur, pas encore testé sur un vrai broker Mosquitto |
| **mDNS (`_shelly._tcp`)** | Découverte LAN passive | Découvre l’IP, le port et l’identifiant salé `shelly_id` durant les fenêtres de réveil | Sonde opportuniste non bloquante classant les timeouts comme veille sans faire échouer la découverte |

## Veille profonde et procédure de réveil

Le Shelly H&T Gen3 passe en veille profonde entre deux remontées pour éviter l’auto-échauffement et préserver la pile, en fermant son port HTTP 80 lorsqu’il dort :

1. **Réveil bouton (`SEt`)** : appuyez sur le bouton physique situé à l’arrière/à l’intérieur du boîtier (marqué `SEt`) pour réveiller immédiatement le capteur lors de la configuration ou pour une lecture locale HTTP RPC / mDNS instantanée.
2. **Alimentation externe USB-C** : alimenter le capteur en USB-C passe `external_power = true` (`DevicePower:0.external.present`), ce qui réduit l’intervalle de réveil/remontée (généralement toutes les 5 minutes sur alimentation USB-C). Le port USB sert uniquement à l’alimentation — OpenBridge n’utilise aucun chemin console série ni flash.
3. **Cache honnête** : lorsque le port HTTP 80 expire en veille profonde, OpenBridge n’invente jamais de valeur (`0 °C` / `0 %`). Si aucune mesure n’a encore été reçue, il rapporte `sleep_state = sleeping_no_data` avec des faits vides ; si une mesure antérieure existe, il rapporte `sleep_state = sleeping_cached` avec `reading_age_s`, `last_seen_utc` et `freshness` (`fresh` ou `stale`).

## Sécurité, confidentialité et politique

- **Lecture seule par défaut** (`allow_writes=False`) : la primitive runtime `shelly_ht_g3_read` lit uniquement les mesures et métadonnées de fraîcheur.
- **Refusé par `POLICY`** : mises à jour firmware, OTA, redémarrage, réinitialisation usine, Wi-Fi, MQTT, Cloud, Auth, BLE, webhooks, scripts, KVS et planifications sont refusés avant tout envoi réseau.
- **Privé par défaut** : l’identifiant brut `id`, l’adresse MAC et l’IP LAN privée sont exclus de `facts()`, des instantanés du graphe et des preuves publiques ; l’identité du graphe utilise `opaque('shelly_id', ...)` salé.

## Fichiers et vérification

- Adaptateur : [src/adapters/shelly_ht_g3.py](../../../src/adapters/shelly_ht_g3.py)
- Émulateur : [src/adapters/shelly_ht_g3_emulator.py](../../../src/adapters/shelly_ht_g3_emulator.py)
- Ingestion graphe : [src/fabric/shelly_ht_g3_ingest.py](../../../src/fabric/shelly_ht_g3_ingest.py)
- Tests : [tests/partners/test_shelly_ht_g3.py](../../../tests/partners/test_shelly_ht_g3.py)

~~~sh
python -m pytest tests/partners/test_shelly_ht_g3.py tests/runtime/test_primitives.py tests/fabric/test_ble_discovery.py tests/fabric/test_mqtt.py -v
~~~
