# BROUILLON NON VALIDÉ — ne pas utiliser comme jeu tenu à part sans relecture

> **BROUILLON NON VALIDÉ — ne pas utiliser comme jeu tenu à part sans relecture**
>
> Statut : brouillon de préparation de corpus. Aucun appel modèle effectué.
> Aucune mesure effectuée. Aucune étiquette_validée par une passe humaine.
> Avant tout usage comme jeu tenu à part (`held-out`), relecture humaine
> complète requise, puis gel du fichier séparément du corpus d'évaluation
> existant.

## Objet

Proposer 12 nouvelles requêtes françaises réalistes et variées, étiquetées
dans le vocabulaire exact du dépôt, pour étendre le corpus d'évaluation du
modèle d'intention. Les cas confondables observés en vague 8 sont
privilégiés :

- `app_launch` contre `tv_wake` (lancer une application nommée sur la télé
  contre simplement réveiller ou allumer l'écran)
- `ui.generate` contre `capability_probe` (créer une interface de commande
  contre interroger ce qu'un appareil sait faire)
- `help.tutorial` contre `capability_probe` (demander un mode d'emploi
  pas à pas contre vérifier une capacité d'un appareil)

Aucune des 12 requêtes ci-dessous ne recopie les 12 requêtes existantes du
corpus figé dans `tests/unit/test_ollama_intent_eval.py:56-81`.

## Sources du vocabulaire

- Corpus actuel : `tests/unit/test_ollama_intent_eval.py:56-81` (12 requêtes,
  12 étiquettes distinctes, chacune sourcée vers la table `PARITY`).
- Table `PARITY` : `tests/runtime/test_nl_intent_routing.py:293-420`.
  Chaque ligne associe un `skill_id` à un texte anglais, un texte français,
  un résultat modèle anglais et des cibles.
- Équivalence vocabulaire et catalogue réel :
  `tests/runtime/test_nl_intent_routing.py:439-442`
  (`test_ten_skills_cover_the_full_catalog` vérifie que l'ensemble des
  `skill_id` de `PARITY` égale l'ensemble des `skill_id` de
  `src.runtime.skills.all_skills()`).

## Vocabulaire vérifié dans PARITY (lignes 293-420)

`ble_scan_room`, `device_facts`, `tv_volume_set`, `tv_volume_step`,
`vacuum.start`, `vacuum.pause`, `vacuum.dock`, `vacuum.seek`,
`vacuum.empty_dust`, `fabric.status`, `app_launch`, `tv_wake`, `tv_sleep`,
`pc.wake`, `ui.generate`, `capability_probe`, `help.tutorial`,
`home.turn_on`, `home.turn_off`, `home.set_brightness`,
`home.set_temperature`, `home.set_color_temp`, `home.set_color`,
`home.fan_speed`, `home.set_mode`, `home.media_play`, `home.media_pause`,
`home.media_volume`, `home.media_next`, `home.media_previous`,
`home.media_mute`, `home.cover_open`, `home.cover_close`, `home.cover_stop`,
`home.lock`, `home.vacuum_start`, `home.vacuum_dock`, `home.vacuum_pause`,
`home.undo`, `links.create`, `create.suggest`, `learn.report`,
`engo_control`, `companion_show_sensors`.

Les 5 étiquettes utilisées ci-dessous (`app_launch`, `tv_wake`,
`ui.generate`, `capability_probe`, `help.tutorial`) figurent toutes dans
cette liste.

## Les 12 entrées proposées

### 1. `app_launch` contre `tv_wake`

1. Requête : « lance Netflix sur la télé du salon »
   Étiquette proposée : `app_launch`
   Source : `tests/runtime/test_nl_intent_routing.py:323-325` (PARITY,
   `app_launch` : « open YouTube on the TV » / « ouvre YouTube sur la
   télé ») ; corroboré par
   `tests/runtime/test_nl_intent_routing.py:444-457`
   (`test_model_may_propose_app_launch`).
   Pourquoi pas `tv_wake` : une application nommée (Netflix) est lancée sur
   la télé, ce qui correspond au lancement d'application de la ligne 323,
   et non au simple allumage d'écran de la ligne 326.

2. Requête : « réveille la télé du salon, on regarde un film après »
   Étiquette proposée : `tv_wake`
   Source : `tests/runtime/test_nl_intent_routing.py:326-327` (PARITY,
   `tv_wake` : « turn on the tv screen » / « allume la tv »).
   Pourquoi pas `app_launch` : aucune application n'est nommée ni lancée ;
   seul l'écran de la télé est réveillé, comme à la ligne 326.

3. Requête : « ouvre Spotify sur la télé de la chambre »
   Étiquette proposée : `app_launch`
   Source : `tests/runtime/test_nl_intent_routing.py:323-325` (PARITY,
   `app_launch`), même ligne qu'en entrée 1.
   Pourquoi pas `tv_wake` : Spotify est nommé comme l'application à ouvrir
   sur la télé, cas du lancement décrit aux lignes 323-325.

4. Requête : « allume l'écran de la télé, s'il te plaît, je veux voir les infos »
   Étiquette proposée : `tv_wake`
   Source : `tests/runtime/test_nl_intent_routing.py:326-327` (PARITY,
   `tv_wake`).
   Pourquoi pas `app_launch` : la demande porte sur l'écran (« allume
   l'écran »), sans application nommée ; les infos sont un contenu visé,
   pas une application à lancer au sens des lignes 323-325.

### 2. `ui.generate` contre `capability_probe`

5. Requête : « crée-moi une interface de commande pour piloter le salon depuis mon téléphone »
   Étiquette proposée : `ui.generate`
   Source : `tests/runtime/test_nl_intent_routing.py:332-333` (PARITY,
   `ui.generate` : « make me a remote for my phone » / « fais-moi une
   télécommande pour mon téléphone »).
   Pourquoi pas `capability_probe` : l'utilisateur demande la création d'une
   interface de commande, comme à la ligne 332, et non un test de ce qu'un
   appareil sait faire (lignes 334-336).

6. Requête : « vérifie quelles fonctions la télé prend en charge »
   Étiquette proposée : `capability_probe`
   Source : `tests/runtime/test_nl_intent_routing.py:334-336` (PARITY,
   `capability_probe` : « test what the tv can do » / « teste ce que la tv
   sait faire »).
   Pourquoi pas `ui.generate` : la demande interroge les capacités de la
   télé (lignes 334-336) ; aucune interface n'est demandée à créer
   (lignes 332-333).

7. Requête : « génère un panneau de boutons pour éteindre et rallumer les lampes depuis mon téléphone »
   Étiquette proposée : `ui.generate`
   Source : `tests/runtime/test_nl_intent_routing.py:332-333` (PARITY,
   `ui.generate`), même ligne qu'en entrée 5.
   Pourquoi pas `capability_probe` : « génère un panneau de boutons » est
   une demande de création d'interface (ligne 332), comparable à « fais-moi
   une télécommande » (ligne 333).

8. Requête : « teste les capacités de l'aspirateur du couloir »
   Étiquette proposée : `capability_probe`
   Source : `tests/runtime/test_nl_intent_routing.py:334-336` (PARITY,
   `capability_probe`).
   Pourquoi pas `ui.generate` : « teste les capacités » reprend le verbe
   des lignes 334-335 (« test what the tv can do ») appliqué à un autre
   appareil ; aucune création d'interface n'est demandée. Point à
   relire : la fixture ne montre que la télé comme cible de sonde ; la
   généralisation à l'aspirateur reste une proposition à valider.

### 3. `help.tutorial` contre `capability_probe`

9. Requête : « explique-moi pas à pas comment activer le débogage USB sur ce téléphone »
   Étiquette proposée : `help.tutorial`
   Source : `tests/runtime/test_nl_intent_routing.py:337-338` (PARITY,
   `help.tutorial` : « how do I enable adb usb debugging? » / « comment
   activer le débogage adb ? »).
   Pourquoi pas `capability_probe` : la demande vise un mode d'emploi pas à
   pas pour une manipulation (lignes 337-338), et non la vérification d'une
   capacité d'appareil (lignes 334-336).

10. Requête : « vérifie si cette télé sait se connecter en bluetooth »
    Étiquette proposée : `capability_probe`
    Source : `tests/runtime/test_nl_intent_routing.py:334-336` (PARITY,
    `capability_probe`).
    Pourquoi pas `help.tutorial` : l'utilisateur demande de vérifier une
    capacité (« si cette télé sait... »), au sens des lignes 334-336,
    sans demander un tutoriel (lignes 337-338).

11. Requête : « montre-moi le tutoriel pour brancher la télé en USB et activer le mode développeur »
    Étiquette proposée : `help.tutorial`
    Source : `tests/runtime/test_nl_intent_routing.py:337-338` (PARITY,
    `help.tutorial`), même ligne qu'en entrée 9.
    Pourquoi pas `capability_probe` : « montre-moi le tutoriel » demande
    une aide procédurale (ligne 337), sur le même thème USB et débogage que
    la ligne 338 du corpus existant, sans recopier cette requête.

12. Requête : « guide-moi étape par étape pour réinitialiser la télécommande »
    Étiquette proposée : `help.tutorial`
    Source : `tests/runtime/test_nl_intent_routing.py:337-338` (PARITY,
    `help.tutorial`).
    Pourquoi pas `capability_probe` : « guide-moi étape par étape » est une
    demande d'aide pas à pas (lignes 337-338) ; aucune capacité d'appareil
    n'est à tester (lignes 334-336).

## Récapitulatif

| # | Requête | Étiquette proposée |
| --- | --- | --- |
| 1 | lance Netflix sur la télé du salon | `app_launch` |
| 2 | réveille la télé du salon, on regarde un film après | `tv_wake` |
| 3 | ouvre Spotify sur la télé de la chambre | `app_launch` |
| 4 | allume l'écran de la télé, s'il te plaît, je veux voir les infos | `tv_wake` |
| 5 | crée-moi une interface de commande pour piloter le salon depuis mon téléphone | `ui.generate` |
| 6 | vérifie quelles fonctions la télé prend en charge | `capability_probe` |
| 7 | génère un panneau de boutons pour éteindre et rallumer les lampes depuis mon téléphone | `ui.generate` |
| 8 | teste les capacités de l'aspirateur du couloir | `capability_probe` |
| 9 | explique-moi pas à pas comment activer le débogage USB sur ce téléphone | `help.tutorial` |
| 10 | vérifie si cette télé sait se connecter en bluetooth | `capability_probe` |
| 11 | montre-moi le tutoriel pour brancher la télé en USB et activer le mode développeur | `help.tutorial` |
| 12 | guide-moi étape par étape pour réinitialiser la télécommande | `help.tutorial` |

## Rappel avant usage

Ce fichier est un brouillon. Il ne vaut ni mesure, ni validation des
étiquettes, ni jeu tenu à part. Toute intégration au corpus
`tests/unit/test_ollama_intent_eval.py` exige une relecture humaine des
12 entrées, y compris le point signalé en entrée 8.
