> **Français** · [English](GLASSES.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Lunettes ENGO : messages, TV, aspirateur, voix et sport

OpenBridge installe une petite interface calme sur les lunettes ActiveLook / ENGO (ENGO 1, 2 et 3, y compris ENGO 3
Photochromic) : vos messages, une télécommande TV, l’aspirateur robot, les commandes vocales depuis le microphone du
téléphone et un mode sport (course, vélo, intervalles, Ghost, navigation GPX). En français ou en anglais.

![Tous les écrans des lunettes, rendus par HUD Studio](img/glasses_contact_sheet.png)

## Comment tout s’articule

```
phone (OpenBridge Companion) --messages, voice-->  PC: openbridge glasses run  --frames-->  glasses (Bluetooth) or HUD Studio
                                                    |
                                                    +--typed actions through the gate--> TV (ADB), robot vacuum (Tuya)
```

- **Messages :** l’application Companion lit les notifications des applications que vous autorisez (Discord, Telegram,
  SMS, Google Messages, Samsung Messages ; WhatsApp et Signal sur demande) après avoir accordé l’accès aux
  notifications dans les réglages Android (bouton « Messages sur mes lunettes »). Le PC les récupère par le relais
  appairé et chiffré. Ils restent en mémoire (les 50 derniers), ne sont jamais écrits sur disque et ne reçoivent
  jamais de réponse en votre nom. Mode confidentialité : afficher le texte, seulement l’expéditeur, ou rien.
- **TV :** volume, changement d’application (YouTube, Netflix, Prime Video, Disney+, Spotify, Plex, Twitch, myCANAL,
  VLC, Kodi), télécommande complète (flèches, OK, retour, accueil, lecture/pause) et mise en veille / réveil, sur un
  Android TV / Google TV relié par ADB. Les lunettes affichent le volume et l’application à l’écran, relus depuis la TV.
- **Aspirateur :** démarrer, mettre en pause, retour à la base, localiser (bip).
- **Voix :** maintenez le micro de l’application Companion et parlez, en français ou en anglais. Le téléphone
  enregistre, le PC transcrit localement, le modèle de commandes propre à OpenBridge comprend (« baisse le son de la
  télé », « start the vacuum ») et les lunettes montrent ce qui a été entendu et ce qui a été fait. Tout ce que les
  lunettes n’ont pas le droit de faire est refusé et signalé.

## Un PC sans Bluetooth : le téléphone porte la liaison

```
openbridge glasses run --link phone             # the paired phone's Bluetooth talks to the glasses
openbridge glasses run --link phone --mirror    # ... and HUD Studio on the PC shows the same frames
```

Le Companion OpenBridge appairé (0.14.0 ou ultérieur) se connecte lui-même aux lunettes (opérations de relais
`glasses_connect`, `glasses_write`, `glasses_events`, `glasses_disconnect`) ; le PC envoie les frames ActiveLook par
le canal de relais signé et chiffré (USB ou Wi-Fi) et récupère les gestes. Portée, par construction : seul un appareil
exposant le service ActiveLook reste connecté, le PC ne peut écrire que la caractéristique ActiveLook RX, et le
désappairage coupe la liaison. Fermez d’abord l’application ENGO : les lunettes n’acceptent qu’une connexion à la fois.

**Oracle depuis le microphone du téléphone :** ouvrez l’écran Oracle dans le Companion et parlez. Les téléphones dotés
d’un service de reconnaissance vocale Android transcrivent sur le téléphone ; ceux qui n’en ont pas (observé sur un
Blackview BV9300 Pro) enregistrent de courtes phrases et le PC les transcrit localement, puis répond avec l’Oracle et
affiche la réponse sur les lunettes. Les réponses longues sont découpées en pages dans la grande police ; un geste de
la main affiche la page suivante.

**L’Oracle est un module facultatif, propre à chaque Companion.** Désactivez-le et le bouton Oracle disparaît de ce
téléphone ou de cette montre ; réactivez-le de la même manière, par trois chemins :

- sur le PC, dans **Controls** (l’écran de personnalisation des Companion), encadré **Modules** de l’écran sélectionné ;
- `openbridge glasses module oracle on|off [--relay <relay id>]` ;
- en le tapant ou en le disant sur le Companion : « active l’Oracle », « retire l’Oracle », « turn off the Oracle »
  (reconnu sans aucun modèle ; les quasi-homophones de la reconnaissance vocale comme « Loracle » sont acceptés).

L’interrupteur est stocké sur l’appareil (opération de relais `set_modules`, Companion 0.14.0 ou ultérieur) et son état
est confirmé au PC.

**Companion 0.15 :** six modules au lieu d’un (Oracle, Messages, Sport, TV, Aspirateur, Capteurs du téléphone) ; un
module désactivé sur le téléphone cache son menu sur les lunettes en moins de 15 s. Le Companion affiche aussi une
copie en direct de l’écran des lunettes, utilise les touches de volume comme suivant / retour, envoie le GPS et les
capteurs sport Bluetooth du téléphone aux écrans sport quand le propriétaire l’autorise, et peut piloter seul les
lunettes quand le PC est absent (mode autonome). Détails :
[Android Companion](ANDROID_COMPANION.fr.md#0150-27-novembre-2026).

## Montre Wear OS : tous les contrôles ENGO 3 à la volée (ENGO × ActiveLook by Microoled)

Quand une montre Wear OS exécutant OpenBridge Companion (`android.hardware.type.watch` / `form_factor: watch`) est
détectée, chaque contrôle matériel et HUD de l’ENGO 3 tient proprement sur la montre, réparti sur quatre pages de
`<= 12` contrôles (`main`, `screens`, `display`, `align`), chacune avec une tuile d’état en direct et passant par le
canal signé `RemoteControls` + `Router` + `Executor` d’OpenBridge (compétence `engo_control`) :

- **Contrôles couverts :** navigation (`next`, `ok`, `back`, `home`, pavé directionnel), les 9 écrans HUD (`home`,
  `inbox`, `oracle`, `voice`, `sport`, `tv`, `vacuum`, `calibration`, `settings`), alimentation de l’écran BLE (`0x00`),
  luminosité (`0x10`), luminosité automatique ALS (`0x22`), activation du tap / geste sur la branche (`0x21`),
  effacement OLED (`0x01`), décalage d’alignement optique (`0x09`), rotation à 180°, mode confidentialité, langue
  (`FR`/`EN`), unités (`metric`/`imperial`) et effacement de la boîte de réception.
- **Aucun encombrement sans montre appairée :** le bouton montre du Companion (`ENGO 3 Controls`) ne s’affiche que sur
  du matériel `watch`, et l’interface Web du PC (`Controls` et `Settings`) masque le panneau montre dès que
  `GET /api/v2/engo_watch_controls` renvoie `watch_detected: false`.
- **Activation à la volée :** demandez par texte ou par voix en français ou en anglais (depuis la montre, le téléphone
  ou Ask OpenBridge du PC — par exemple `« affiche tous les contrôles ENGO 3 sur ma montre »`,
  `« affiche les réglages de la ENGO 3 sur la montre »`, `« masque les contrôles ENGO de la montre »`), basculez dans
  **Settings / Controls** quand une montre est détectée, ou lancez
  `openbridge glasses watch-controls show|hide|status`.

## Caractéristiques d’affichage mesurées sur une vraie ENGO 3 (26 novembre 2026)

- **Orientation :** les deux axes sont inversés et un texte droit nécessite la rotation de texte 4 ; OpenBridge le fait
  par défaut (`--rotate on` tourne l’image de 180° pour un montage inhabituel).
- **Couleurs :** les niveaux de gris apparaissent en jaune ; l’ENGO 3 dispose de 81 couleurs rouge-vert (pas de bleu,
  pas de blanc), dessinées avec les commandes de couleur et la palette officielle. OpenBridge utilise le vert (ok),
  l’orange (avertissement), le rouge (refusé) et le lime (accent).
- **Zone visible :** x de 0 à ~292 et y de 0 à ~236 du panneau 304 x 256 sur notre paire (`openbridge glasses set
  --x-offset N` décale l’image si une autre paire diffère).
- **Entrée :** l’ENGO 3 n’a qu’une entrée, le **double tap sur la branche** (un événement de geste, valeur 1). Les taps
  simples n’envoient rien ; 3-4 taps envoient encore un seul événement ; le geste de la main ne fait rien (ENGO 2
  uniquement). Donc : double tap = suivant (le firmware des lunettes met environ 2 s à l’enregistrer, et 3-4 taps
  produisent encore un seul événement — c’est dans le firmware, pas dans OpenBridge ; voir [suggestions pour ENGO](partners/engo/ENGO_FEATURE_REQUESTS.md)) ;
  sur le carrousel d’accueil, le menu sélectionné s’ouvre après 3 s ; les boutons **Next / Open / Back / Home**
  apparaissent dans le Companion quand les lunettes sont connectées ; et « suivant », « ouvre », « retour », « accueil »
  dits (ou tapés) seuls sur le Companion font la même chose.
- **Caractères :** les polices sont limitées à l’ASCII ; les accents sont repliés (`été` -> `ete`).
- **Polices :** hauteurs de ligne 24 / 24 / 38 / 64 px pour les identifiants 0-3 (24 px est le plus petit texte) ; un
  mot de n lettres mesure environ n x hauteur / 2 de large. Chaque écran OpenBridge (accueil, messages, TV, volume,
  applications, télécommande, aspirateur, voix, Oracle, sport, navigation, Ghost, intervalles, réglages, calibration,
  alertes) est disposé pour ces tailles dans la fenêtre visible : les titres et les lignes de liste utilisent la police
  de 38 px et repassent à 24 px quand le texte ne tient pas.
- **Anciens écrans de démonstration ENGO** (les 38 fonctionnalités HUD Studio, le pont ENGO AI) dessinent en
  coordonnées haut-gauche ; l’adaptateur ActiveLook convertit chaque frame vers le repère natif à la sortie
  (`to_native`) et remplace leurs identifiants de couleur par les couleurs de la palette sur l’ENGO 3. Ils s’affichent
  désormais droits dans les lunettes et dans l’émulateur ; certains de leurs textes longs dépassent encore du bord.
- **Arcs :** les angles de l’appareil correspondent aux angles logiques (0 à 3 heures, dans le sens horaire à l’écran),
  départ entre 0 et 359.
- HUD Studio et l’émulateur dessinent les frames de la même manière (axes inversés, rotation du texte, palette
  rouge-vert).

Ce que les lunettes ne savent pas encore faire, et ce que nous avons demandé à ENGO :
[suggestions pour ENGO](partners/engo/ENGO_FEATURE_REQUESTS.md).

## Sport

Accueil → **Sport** ouvre course, vélo, navigation, Ghost et intervalles. Le tableau de bord affiche l’allure ou la
vitesse, la distance, le temps, la fréquence cardiaque avec sa zone, la cadence et la puissance quand un capteur les
envoie. Les capteurs Bluetooth standard sont décodés (fréquence cardiaque, vitesse et cadence de course, vitesse et
cadence de vélo, puissance, home trainers, batterie). Une valeur devenue obsolète n’est plus affichée comme actuelle.

- **Navigation :** chargez une trace ou un itinéraire GPX. Les lunettes affichent le prochain virage avec une flèche et
  sa distance (annoncée à 200 m et 50 m), la distance restante, un avertissement de sortie de route (au-delà de 40 m,
  levé sous 25 m) et l’arrivée.
- **Ghost :** courez contre une session précédente ; l’écran indique combien de secondes et de mètres vous êtes devant
  ou derrière, ainsi que l’heure d’arrivée projetée.
- **Intervalles :** `6x400@4:15` signifie 10 min d’échauffement, 6 × 400 m à 4:15 /km avec 90 s de récupération, 10 min
  de retour au calme ; les lunettes affichent l’étape, la cible et ce qui reste, et annoncent chaque changement.
- Les tours sont pris automatiquement à chaque kilomètre.

```
openbridge glasses run --link studio --sport run --gpx parcours.gpx --max-hr 190
openbridge glasses run --link studio --sport run --workout 6x400@4:15
openbridge glasses run --link studio --sport run --gpx parcours.gpx --simulate 3.2   # SIMULATED walk along the track
```

`--simulate` déplace une fausse position le long de la trace à la vitesse indiquée (m/s), pour essayer la navigation à
la maison ; tout ce qu’il produit est marqué comme simulé. En sortie réelle, le Companion (0.15 ou ultérieur) fournit la
position GPS du téléphone, quand vous l’autorisez.

## Langue

**Settings → Language** sur les lunettes bascule Français / English. Depuis le PC :

```
openbridge glasses set --lang fr            # auto | fr | en (auto follows the system, English otherwise)
openbridge glasses set --hud-lang en        # follow | fr | en: glasses in another language than the app
openbridge glasses set --units imperial     # metric | imperial, independent of the language
```

L’application Companion propose le même choix (le bouton de langue, en premier dans ses boutons système : Auto →
Français → English). Distances, temps et allures suivent la langue (`1,2 km` / `1.2 km`). L’interface Web du PC a le
même commutateur FR / EN (barre supérieure).

## Se déplacer

Sur l’ENGO 1 / 2, le capteur de gestes (un geste de la main devant le verre droit) pilote tout :

| Geste | Action |
|---|---|
| 1 geste | élément suivant |
| 2 gestes rapides | ouvrir / appuyer |
| 3 gestes rapides | retour |

Sur l’ENGO 3, un double tap sur la branche est la seule entrée : double tap = suivant, le carrousel d’accueil ouvre le
menu sélectionné après 3 s, et ouvrir / retour / accueil viennent des boutons du Companion ou de la voix. L’indication
en bas de chaque écran dit ce qui s’applique (`tap next, say open` sur l’ENGO 3).

Les mêmes menus répondent à `openbridge glasses press next|prev|ok|back|home|up|down|left|right`, à la touche `G` de
HUD Studio et à la voix. Un nouveau message glisse en haut pendant six secondes ; deux gestes l’ouvrent.

## Écrans de site (industrie)

`openbridge glasses run --site` ajoute un menu **Site** et quatre écrans pour l’industrie : une alarme machine acquittée
par un double tap, un véhicule qui approche (radar, anneaux de prudence et de danger, NO SIGNAL quand une balise se
tait), une procédure suivie pas à pas avec un rapport horodaté, et les messages du site. Des automates (Modbus TCP),
MQTT et un webhook HTTP les alimentent ; chaque réponse revient au site. Guide complet : [INDUSTRIAL_HUD.md](INDUSTRIAL_HUD.fr.md).
Filmé sur une vraie ENGO 3 Photochromic le 3 décembre 2026, avec les taps envoyés par le PC
([preuve](evidence/engo3-industrial-03dec.md)).

## Sécurité

- **Rien n’agit avant que vous l’accordiez, une fois, sur le PC**, en énumérant exactement ce que les lunettes peuvent
  faire : `openbridge glasses grant --allow tv_remote,tv_apps,tv_power,vacuum --consent ALLOW`
  (`openbridge glasses revoke` le retire). L’autorisation plus un geste ou une commande vocale délibérés comptent comme
  consentement pour une action, comme les télécommandes de montre.
- Chaque action est une primitive OpenBridge typée (`device_action` key / launch_app, `tv_sleep` / `tv_wake`,
  `tuya_command`) exécutée par l’executor, avec son reçu. Seules les touches, applications et commandes d’aspirateur
  listées ci-dessus sont accessibles ; taper du texte, déverrouiller, les portes de garage et les alarmes ne le sont pas.
- Les lectures (volume de la TV, application à l’écran) ne changent rien.

## Commandes

```
openbridge glasses preview --out captures/glasses        # every screen as PNG + a contact sheet, no glasses needed
openbridge glasses grant --allow tv_remote,tv_apps,vacuum --consent ALLOW
openbridge glasses run --link studio                     # HUD Studio (python -m src.adapters.hud_studio --model "ENGO 3")
openbridge glasses run --link ble                        # real glasses over Bluetooth from this PC
openbridge glasses run --link ble --takeover             # take the glasses over from another OpenBridge process
openbridge glasses set --privacy sender --apps discord,telegram,sms,messages
openbridge glasses set --rotate on                       # if the calibration arrow is not at the top left
openbridge glasses notify --app telegram --from "Maman" --text "Tu viens ?"
openbridge glasses say "monte le son de la télé"
openbridge glasses run --link ble --site --mqtt 127.0.0.1 --webhook 8795    # industrial screens + site feeds
openbridge glasses hud --message '{"type":"alarm","id":"p7","severity":"critical","title":"Press 7 overheating"}'
openbridge glasses status
openbridge glasses watch-controls status|show|hide --page main --lang fr
```

`python dev/glasses_e2e.py --out <dir> [--tv-volume] [--voice]` pilote un hub en cours d’exécution étape par étape via
son port de contrôle et enregistre une capture HUD Studio après chaque étape.

## État (3 décembre 2026)

| Partie | État |
|---|---|
| Menus, messages, écrans TV et aspirateur, écran vocal | Vérifiés de bout en bout dans HUD Studio via `openbridge glasses run` ; menus, messages et Oracle aussi sur la vraie ENGO 3 (26-27 nov.) |
| Compréhension vocale (transcription téléphone → modèle de commandes → action) | Vérifiée : « monte / baisse le son de la télé » → volume + / - ; « commande une pizza » refusé |
| Actions TV | Atteignent la barrière de contrôle ; pas exécutées sur la TV (aucune liaison ADB au moment du test) |
| Actions aspirateur | Câblées à travers la barrière ; pas exécutées (aucun test physique demandé) |
| Accès aux notifications du Companion + `get_notifications` | Vérifié sur le téléphone avec la vraie ENGO 3 (26-27 nov. 2026) |
| Sport, intervalles, Ghost, navigation GPX | Moteurs et écrans testés sur des données simulées et dans HUD Studio |
| Capteurs Bluetooth (fréquence cardiaque, RSC, CSC, puissance, home trainer) | Décodeurs testés sur les dispositions d’octets standard ; aucun capteur réel connecté pour l’instant |
| Transport Bluetooth (MTU, contrôle de flux, un seul contrôleur, reconnexion) | Testé unitairement ; à mesurer sur la vraie paire |
| Français / English (lunettes et Companion) | Construit et testé ; commutateur du Companion à essayer sur le téléphone |
| Vraie ENGO 3 Photochromic via le Bluetooth du téléphone (26 nov. 2026) | Vérifié par le propriétaire qui les portait : menus droits et lisibles, couleurs de la palette, réponse de l’Oracle à une question prononcée dans le téléphone affichée sur les lunettes |
| Vraie ENGO 3 Photochromic en Bluetooth depuis le PC | Non testé (ce PC n’a pas de Bluetooth : la liaison passe par le téléphone). Orientation, zone visible, couleurs et délai du tap mesurés sur la vraie paire via le téléphone (26-27 nov.). Procédure : [rapport de validation](partners/engo/22_REAL_HARDWARE_VALIDATION_REPORT.md) |

En déplacement (sans PC à proximité), le Companion 0.15 ou ultérieur porte la liaison Bluetooth, fournit le GPS et
fonctionne en autonome. Écrans industriels filmés sur la vraie paire (3 déc. 2026) :
[preuve](evidence/engo3-industrial-03dec.md).

Chaque fonctionnalité, son état et ses preuves : [matrice de traçabilité](partners/engo/21_FEATURE_TRACEABILITY_MATRIX.md).
Les contrats sous-jacents : [contrats API et données](partners/engo/24_API_AND_DATA_CONTRACTS.md).
