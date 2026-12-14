# Vérification CLI du protocole Day 14 / Day 30 (ChinaPC W6)

- Date (Paris) : 2026-12-14
- Document audité : `docs/partners/chinapc/DAY14_DAY30_PROTOCOL.md` (lu en entier, 256 lignes)
- Périmètre : lecture seule. Le protocole n'a pas été modifié.
- Méthode : `python -m dev.w6_eval --help`, puis `--help` de chaque sous-commande citée,
  un appel séparé par sous-commande, jamais en chaîne. Même méthode pour le second CLI cité
  (`python -m src.cli ha soak`) : aide racine, aide `ha`, aide `ha soak`, en appels séparés.
- répertoire de travail : le sous-dossier `OpenBridge`.
- Preuve : ligne d'aide exacte relevée dans la sortie `--help`, ou absence dans la liste des noms.

## Comptage

- Sous-commandes `dev.w6_eval` citées dans le protocole : 10. Sous-commandes interrogées : 10/10.
- Options `--...` uniques citées dans le protocole : 21 (20 pour `dev.w6_eval`, plus `--entity`
  pour `src.cli ha soak` ; `--consent` existe dans les deux CLI).
- Appels d'aide effectués : 14 (11 pour `dev.w6_eval` : racine + 10 sous-commandes ;
  3 pour `src.cli` : racine + `ha` + `ha soak`).

## Commandes citées

| Commande ou option citée | Existe | Preuve (ligne d'aide exacte ou absence) |
|---|---|---|
| `python -m dev.w6_eval` (racine) | oui | `usage: python -m dev.w6_eval [-h] [--out OUT] [--measured-on MEASURED_ON] {preflight,phase1,phase2,compare,power-before,power-after,diagnose,soak,phase4,history} ...` |
| `preflight` | oui | `usage: python -m dev.w6_eval preflight [-h] --stack {zha,z2m} [--mqtt-host MQTT_HOST] ...` ; présent dans la liste racine `{preflight,phase1,phase2,compare,power-before,power-after,diagnose,soak,phase4,history}` |
| `phase1` (lignes 78, 94) | oui | `usage: python -m dev.w6_eval phase1 [-h] --door DOOR --plug PLUG [--mqtt-host MQTT_HOST] ... [--trials TRIALS] [--window WINDOW] [--z2m-plug Z2M_PLUG] [--firmware FIRMWARE] [--confirm-lamp]` |
| `phase2` (ligne 79) | oui | `usage: python -m dev.w6_eval phase2 [-h] --door DOOR --plug PLUG [--mqtt-host MQTT_HOST] ... [--trials TRIALS] [--window WINDOW] [--z2m-plug Z2M_PLUG] [--firmware FIRMWARE] [--confirm-lamp]` |
| `compare` (ligne 70, 103 : `compare phase1.json phase2.json`) | oui | `usage: python -m dev.w6_eval compare [-h] zha z2m` |
| `power-before` (ligne 110) | oui | `usage: python -m dev.w6_eval power-before [-h] --door DOOR --plug PLUG ... [--automation AUTOMATION] [--boot-sensor BOOT_SENSOR] [--save SAVE]` |
| `power-after` (ligne 113) | oui | `usage: python -m dev.w6_eval power-after [-h] [--mqtt-host MQTT_HOST] ... --before BEFORE [--usb-list USB_LIST] [--trial] [--api-timeout API_TIMEOUT] [--poll POLL]` |
| `diagnose` (lignes 48, 87, 131, 193) | oui | `usage: python -m dev.w6_eval diagnose [-h] [--mqtt-host MQTT_HOST] ... [--door DOOR] [--plug PLUG] [--z2m-plug Z2M_PLUG] [--wifi-channel {1,2,3,4,5,6,7,8,9,10,11,12,13}] [--usb-list USB_LIST]` |
| `soak` (ligne 153) | oui | `usage: python -m dev.w6_eval soak [-h] [--mqtt-host MQTT_HOST] ... [--door DOOR] [--plug PLUG] [--automation AUTOMATION] [--boot-sensor BOOT_SENSOR] [--temp-sensor TEMP_SENSOR] [--duration-h DURATION_H] [--interval-s INTERVAL_S]` |
| `phase4` (lignes 135, 240-241) | oui | `usage: python -m dev.w6_eval phase4 [-h] [--mqtt-host MQTT_HOST] ... --plug PLUG [--z2m-plug Z2M_PLUG] [--consent CONSENT]` |
| `history` (lignes 16, 241 : `python -m dev.w6_eval history`) | oui | `usage: python -m dev.w6_eval history [-h]` |
| `python -m src.cli ha` (lignes 157, 245) | oui | `usage: openbridge ha [-h] {connect,status,devices,do,disconnect,say,soak} ...` |
| `python -m src.cli ha soak` (lignes 157, 245) | oui | `usage: openbridge ha soak [-h] [--json] ... [--consent CONSENT] [--providers PROVIDERS] [--server SERVER_URL] [--cycles CYCLES] [--seed SEED] [--include-covers] [--entity ENTITY]` |

## Options citées

| Option citée | Existe | Preuve (ligne d'aide exacte ou absence) |
|---|---|---|
| `--measured-on` (lignes 17, 256) | oui | Racine : `--measured-on MEASURED_ON` puis `hardware this run is on; write the truth (e.g. "test VM") when it is not the W6`. Niveau racine uniquement, avant la sous-commande (voir Écarts, remarque 3) |
| `--mqtt-password-env` (ligne 22) | oui | `preflight` (et `phase1`, `phase2`, `power-before`, `power-after`, `diagnose`, `soak`, `phase4`) : `[--mqtt-password-env MQTT_PASSWORD_ENV]` puis `env var holding the broker password (never on the command line)` |
| `--door` (lignes 41, 78, 79, 153) | oui | `phase1` : `--door DOOR           door sensor entity, e.g. binary_sensor.front_door_opening` ; aussi `phase2`, `power-before`, `diagnose`, `soak` |
| `--plug` (lignes 41, 78, 79, 135, 153) | oui | `phase1` : `--plug PLUG           smart plug entity, e.g. switch.lamp_plug` ; aussi `phase2`, `power-before`, `diagnose`, `soak`, `phase4` |
| `--firmware` (lignes 63, 78) | oui | `phase1` (et `phase2`) : `[--firmware FIRMWARE]` puis `--firmware FIRMWARE   ZHA coordinator firmware as shown by ZHA (phase 1; Zigbee2MQTT reports its own)` |
| `--trials` (ligne 78-79) | oui | `phase1` et `phase2` : `[--trials TRIALS]` |
| `--confirm-lamp` (lignes 78-79, 94) | oui | `phase1` et `phase2` : `[--confirm-lamp]` puis `--confirm-lamp        ask the operator to confirm the lamp is on, each trial` |
| `--z2m-plug` (lignes 79, 135) | oui | `phase2` : `[--z2m-plug Z2M_PLUG]` puis `--z2m-plug Z2M_PLUG   Zigbee2MQTT friendly name of the plug (phase 2 read-back)` ; aussi `phase1`, `diagnose`, `phase4` |
| `--mqtt-host` (lignes 79, 135, 153) | oui | `phase2`, `phase4`, `soak` (et les autres sous-commandes sauf `compare`/`history`) : `[--mqtt-host MQTT_HOST]` |
| `--wifi-channel` (ligne 87, sur `diagnose`) | oui | `diagnose` : `[--wifi-channel {1,2,3,4,5,6,7,8,9,10,11,12,13}]` puis `--wifi-channel {1,2,3,4,5,6,7,8,9,10,11,12,13}` et `2.4 GHz Wi-Fi channel in use at the bench; layer 3 computes the MHz overlap with the Zigbee channel` |
| `--save` (ligne 110) | oui | `power-before` : `[--save SAVE]` |
| `--before` (ligne 113) | oui | `power-after` : `--before BEFORE` (sans crochets dans l'usage, donc requis) |
| `--usb-list` (ligne 113) | oui | `power-after` : `[--usb-list USB_LIST]` puis `--usb-list USB_LIST   text file: \`ha hardware info\` or lsusb output` ; aussi `diagnose` |
| `--trial` (ligne 113) | oui | `power-after` : `[--trial]` puis `--trial               then ask for one door opening and check the plug` |
| `--consent` (lignes 135, 157, 245) | oui | `phase4` : `[--consent CONSENT]` ; `src.cli ha soak` : `[--consent CONSENT]` |
| `--automation` (ligne 153) | oui | `soak` (et `power-before`) : `[--automation AUTOMATION]` |
| `--boot-sensor` (ligne 153) | oui | `soak` : `[--boot-sensor BOOT_SENSOR]` ; `power-before` précise `e.g. sensor.system_monitor_last_boot` |
| `--temp-sensor` (lignes 153, 168, 206) | oui | `soak` : `[--temp-sensor TEMP_SENSOR]` |
| `--duration-h` (ligne 153) | oui | `soak` : `[--duration-h DURATION_H]` |
| `--interval-s` (ligne 153) | oui | `soak` : `[--interval-s INTERVAL_S]` |
| `--entity` (lignes 157, 245, sur `src.cli ha soak`) | oui | `ha soak` : `[--entity ENTITY]` puis `--entity ENTITY       only test this entity (repeat); recommended on a real home, e.g. --entity light.desk` |

## Écarts

Écarts d'existence (commande ou option citée absente du CLI) : **aucun**.
Les 10 sous-commandes `dev.w6_eval` citées et les 21 options `--...` uniques citées
existent toutes dans l'aide relevée.

Remarques (preuves par l'aide seule, sans correction au protocole) :

1. `write_report` (ligne 15) et `wait_ready` (ligne 120) sont absents de la liste racine
   `{preflight,phase1,phase2,compare,power-before,power-after,diagnose,soak,phase4,history}`.
   Le protocole les cite dans la colonne Source, comme étapes internes du runner ;
   aucune ligne de commande invoquée ne les appelle comme sous-commande. Ils sont donc
   hors périmètre « commandes CLI invoquées », et non des écarts d'existence de commande.
2. Valeurs par défaut affirmées mais non affichées dans `--help` : défauts `soak` de 24 h
   et 300 s (ligne 154) et fichier par défaut `power-before.json` (ligne 110). L'aide
   montre les options (`--duration-h DURATION_H`, `--interval-s INTERVAL_S`, `--save SAVE`)
   sans indiquer de défaut. Existence confirmée, défaut non prouvé par la seule aide.
3. Placement de `--measured-on` : l'aide racine le place avant la sous-commande
   (`usage: python -m dev.w6_eval [-h] [--out OUT] [--measured-on MEASURED_ON] {...} ...`),
   et il est absent des aides des sous-commandes relevées. Le protocole cite le flag
   (lignes 17, 256) sans ligne de commande complète le plaçant après une sous-commande.
4. Forme abrégée : les lignes 78-79, 110, 113 et 135 citent les sous-commandes seules
   (`phase1 ...`, `power-before`, `power-after ...`, `phase4 ...`) sans le préfixe
   `python -m dev.w6_eval`. Les noms sont exacts dans la liste racine.
5. Omission inverse (hors critère, signalée pour complétude) : `preflight` exige
   `--stack {zha,z2m}` selon son aide, mais le protocole ne donne aucune ligne de
   commande `preflight` complète et ne cite jamais `--stack`. Ce n'est pas une
   commande ou option citée absente du CLI.

## Vérification finale

- Nombre de sous-commandes citées interrogées : 10/10 pour `dev.w6_eval`, plus `ha`
  et `ha soak` pour `src.cli` (chaque aide en un appel séparé).
- Ce rapport existe : `docs/evidence/PROTOCOL_CLI_CHECK.md`.
- Aucun autre fichier modifié ; le protocole partenaire n'a pas été corrigé.
