> **Français** · [English](INDUSTRIAL_HUD.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Écrans industriels sur lunettes ENGO : alarmes, véhicules, procédures

OpenBridge affiche les informations en direct d’un site sur des lunettes ENGO / ActiveLook by Microoled et renvoie
les réponses du porteur : une alarme machine acquittée d’un double tap, un chariot qui approche, une procédure de
consignation suivie pas à pas. Tout système envoie de petits messages JSON par MQTT, un webhook HTTP ou des registres
Modbus TCP ; rien n’est installé sur les machines du site.

![Les écrans industriels sur une vraie ENGO 3 Photochromic, filmés à travers la lentille](img/industrial_screens.jpg)

*Une vraie ENGO 3 Photochromic, filmée à travers la lentille le 3 décembre 2026 (lien téléphone, appuis envoyés par le port de contrôle) :
alarmes critique et d’avertissement, chariot en attention et en danger, une étape de procédure et la fin de la procédure.
[Preuve](evidence/engo3-industrial-03dec.md) · [vidéos](https://github.com/toskaman/openbridge-industrial-hud/tree/main/docs/media).*

Kit de démonstration (simulateurs, quatre démonstrations scriptées, vidéos, exemples, guide d’intégration) :
[toskaman/openbridge-industrial-hud](https://github.com/toskaman/openbridge-industrial-hud).

## Lancer

```
openbridge glasses run --link studio --site                         # screens on, messages from the control port
openbridge glasses run --link ble --site --operator "j.martin" \
  --mqtt 10.0.0.20:1883 \
  --webhook 8795 --webhook-host 10.0.0.31 --webhook-token "$OB_HUD_TOKEN" \
  --modbus 10.0.0.50:502 --modbus-rules site/modbus_rules.json
openbridge glasses hud --message '{"type":"alarm","id":"p7","severity":"critical","title":"Press 7 overheating"}'
openbridge glasses hud --file procedure.json
openbridge glasses hud                                              # what the wearer sees + the last answers
python -m src.glasses.industrial --preview captures/industrial --lang fr    # PNG of every screen
```

| Option | Effet |
|---|---|
| `--site` | écrans industriels actifs ; une entrée **Site** apparaît en premier sur l’accueil des lunettes (alarmes, procédure, véhicules) |
| `--mqtt HOST[:PORT]` | s’abonner à `openbridge/hud/in/#` (`--mqtt-topic`) ; les réponses sont publiées sur `openbridge/hud/out/<event>/<id>`. Brokers du réseau local uniquement ; mot de passe dans `OB_MQTT_PASSWORD` |
| `--webhook PORT` | `POST /hud`, `GET /hud/state`, `GET /hud/events?after=N`. Lié à 127.0.0.1 sauf avec `--webhook-host` ; toute autre adresse exige un jeton Bearer |
| `--webhook-callback URL` | chaque réponse y est envoyée en POST au format JSON |
| `--modbus HOST[:PORT]` + `--modbus-rules FILE` | interroge les registres de maintien (fonction 3, lecture seule) et déclenche / efface des alarmes selon des seuils, avec hystérésis. Appareils du réseau local uniquement |
| `--operator NAME` | écrit comme `by` dans chaque réponse |

## Messages (`openbridge.hud/1`)

```json
{"type": "alarm", "id": "press-7/oil-temp", "severity": "critical", "title": "Press 7 overheating",
 "value": 86.4, "unit": "°C", "limit": 85, "location": "Line B - Station 3", "source": "plc-line-b"}
{"type": "clear", "id": "press-7/oil-temp"}
{"type": "proximity", "id": "forklift-12", "label": "Forklift 12", "distance_m": 4.2, "bearing_deg": -60, "speed_kmh": 8}
{"type": "procedure", "id": "loto-press-7", "title": "Lockout press 7",
 "steps": [{"text": "Stop the press at the console", "check": "RUN light off"}, "Open main isolator Q1"]}
{"type": "info", "id": "wo-4521", "title": "Work order #4521", "text": "Press 7 filter, before 2 pm", "ttl_s": 30}
```

Un objet ou une liste de 50 au maximum, UTF-8, 16 Kio au maximum ; les messages mal formés sont refusés avec une raison, jamais
appliqués à moitié. Référence complète des champs : [SCHEMA.md du kit de démonstration](https://github.com/toskaman/openbridge-industrial-hud/blob/main/docs/SCHEMA.md).

## Ce que le porteur voit et fait

| Écran | Affiche | Entrée |
|---|---|---|
| Alarme | pastille de gravité (la critique pulse), titre, valeur en grande police avec sa limite, emplacement | double tap (ENGO 3) ou OK : acquitter ; l’alarme en attente suivante suit |
| Véhicule | nom, distance en grande police, côté et vitesse, radar vu de dessus avec anneaux d’attention et de danger | double tap : vu (muet 10 s sauf s’il se rapproche) |
| Procédure | étape n / total, barre de progression, l’étape dans la plus grande police qui tient, son contrôle en vert, un avertissement en orange | double tap : étape terminée ; téléphone / voix « précédent » : revenir en arrière ; résumé à la fin |
| Message du site | une carte au-dessus de l’écran en cours | double tap : fermer ; il expire aussi |

Priorités : véhicule en danger (ou silencieux alors qu’il est proche) > alarme non acquittée > véhicule en attention > procédure >
les menus du porteur. Un écran du site poussé par le moteur est retiré quand il n’est plus nécessaire, et le porteur revient
là où il était.

## Réponses

Chaque réponse est un enregistrement JSON avec `event`, `id`, `at`, `by`, `via` et `source` : `raised`, `severity`, `cleared`,
`acked` (avec `reaction_s`, mesuré depuis la gravité actuelle), `zone`, `seen`, `track_cleared`,
`procedure_started`, `step_done`, `step_undone`, `procedure_finished` (avec le `report` chronométré complet), `info_seen`.

## Position de sécurité

Une couche d’information, jamais une fonction de sécurité : elle ne remplace ni les protections, ni les arrêts d’urgence, ni les
systèmes certifiés d’anti-collision ou de détection de personnes. Un véhicule qui cesse d’émettre alors qu’il est dans la zone
d’attention ou de danger affiche **NO SIGNAL**, jamais « libre ». Le poller Modbus ne fait que lire. Les brokers et hôtes publics
sont refusés. Une gravité plus élevée d’une alarme déjà acquittée exige un nouvel acquittement.

## Code et tests

- `src/glasses/industrial.py` : validation des messages, moteur (alarmes, véhicules, procédure, piste d’audit), les quatre
  écrans, le menu Site, les aperçus.
- `src/glasses/industrial_feed.py` : `MqttFeed`, `WebhookFeed`, `ModbusPoller` (bibliothèque standard uniquement).
- `tests/unit/test_glasses_industrial.py` : messages, acquittement par appui via le hub, escalade, priorités de proximité et
  NO SIGNAL, rapport de procédure, cartes d’information, rendu via l’émulateur, webhook sur une vraie socket, MQTT entrant/sortant,
  seuils et hystérésis Modbus contre un faux automate. Tout est SIMULÉ ou en boucle locale.

## Ce que le firmware des lunettes améliorerait

L’ENGO 3 signale un double tap environ 2 s après le geste, et ses polices n’ont pas d’accents (`°C` s’affiche `C`,
`été` s’affiche `ete`). Les deux points comptent ici : un acquittement devrait être enregistré immédiatement, et les messages du site
sont écrits dans la langue du site. Voir [I9, I1 et T1 dans les demandes ENGO](partners/engo/ENGO_FEATURE_REQUESTS.md).
