> **Français** · [English](TROUBLESHOOTING.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Dépannage OpenBridge

Commencez chaque diagnostic par les contrôles en lecture seule ; ils ne touchent jamais à un appareil :

```sh
python -m src.cli doctor                       # environment + model diagnostics
python -m src.cli models test --provider local # local Meta model reachability
python -m src.cli test smoke                   # fast offline smoke
python -m src.runtime.preflight                # pinned packages, adb, models, storage
```

Utilisez `python3` à la place de `python` sous Linux/macOS lorsque c’est nécessaire.

## Le serveur ne démarre pas : port déjà utilisé

Par défaut, le serveur n’écoute que sur l’interface de bouclage, sur le port 18765. Si le port est déjà pris :

```sh
python -m src.server --port 18799
```

Ouvrez ensuite `http://127.0.0.1:18799`. Arrêtez le serveur avec Ctrl+C ; il libère
son port et ne laisse aucun processus orphelin.

## Mauvaise version de Python

OpenBridge exige Python 3.14 (version 3.14.4 épinglée en CI ; les versions
antérieures ne sont ni testées ni prises en charge), avec uniquement la bibliothèque standard. Si `doctor` signale
une incompatibilité, installez une version de Python prise en charge et relancez la commande. Le contrôle en
environnement isolé (clean-room) (`scripts/verify/clean_install_check.py`)
s’exécute dans un venv isolé, sans paquet tiers ; tout import tiers au
moment de l’exécution est un bug — indiquez quel module a échoué.

## Démo hors ligne bloquée

```sh
python -m src.cli judge demo
```

`DEMO_COMPLETE` signifie que tous les contrôles requis ont réussi. `DEMO_BLOCKED` indique les
contrôles en échec dans ses compteurs de préparation (`n/m required checks passed`) ; corrigez
ces contrôles et relancez la commande. La démo ne nécessite ni matériel, ni modèle, ni
réseau. Voir [OFFLINE_DEMO.md](OFFLINE_DEMO.fr.md).

## Modèles locaux inaccessibles

- Llama 3.2 3B doit être servi sur `http://127.0.0.1:11437`, Glimmer 30B sur
  `http://127.0.0.1:11438`. Démarrez-les avec `python -m dev.start_local_meta`
  et `python -m dev.start_glimmer` (ajoutez `--pull-model` au premier lancement).
- Une empreinte différente signifie que le modèle installé n’est pas celui qui est épinglé ; le
  broker refuse de le traiter comme le modèle épinglé. Récupérez à nouveau le tag épinglé
  exact depuis `config/runtime_models.json`.
- Glimmer 30B nécessite environ 14 Go de VRAM et un réglage propre à la machine : le déport complet des couches
  sur GPU peut échouer lors de l’allocation sur un hôte dont la version de CUDA est épinglée (épinglez moins de couches, par exemple
  `num_gpu=28`) et les traces de raisonnement peuvent épuiser le budget de jetons (désactivez
  la réflexion pour les prompts courts). Voir [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.fr.md).
- Les modèles manquants sont toujours signalés par des diagnostics explicites, jamais par
  des échecs silencieux.

## IA connectée non utilisée

Aucun modèle payant n’est intégré. Pro / `CUSTOM` nécessite une IA que vous avez connectée manuellement
(`openbridge ai add …` ou Réglages → IA connectée). Vérifiez-la avec
`openbridge ai list` et `openbridge ai test NAME` (ajoutez
`--consent ALLOW-REMOTE` lorsqu’elle n’est pas sur ce PC). `http://` est refusé pour les
hôtes publics (utilisez https), la clé doit se trouver dans le coffre de secrets de l’OS ou dans la
variable nommée par `--api-key-env`, et les redirections sont refusées par conception. Voir
[AI_PROVIDERS.md](AI_PROVIDERS.fr.md).

## Problèmes Android / adb

- `adb` doit être dans le PATH (Android platform-tools). Sans lui, les fonctionnalités Android/TV
  sont désactivées avec un diagnostic explicite.
- Les codes d’appairage sont à usage unique et expirent ; `relay-pair-confirm` autorise 5
  essais par appairage en attente, puis l’invalide — démarrez un nouvel appairage
  et lisez le nouveau code affiché à l’écran. L’application Companion doit être ouverte à l’écran.
- Une Galaxy Watch qui se met en veille perd adb sans fil ; l’envoi de la commande lève alors
  `Relay unreachable` avec le relais marqué hors ligne (jamais un faux reçu de réussite).
  Réveillez la montre et relancez la commande une fois qu’elle est réveillée.
- Les demandes d’appairage sont limitées à 1 toutes les 5 s — attendez et réessayez.

## Ce que l’écran du Companion affiche après un appui

La ligne de résultat est écrite dans la langue de l’écran (français ou anglais, selon le réglage du Companion).

| Message | Ce qui s’est passé | Que faire |
|---|---|---|
| device not reachable; is it on and connected? | aucun lien avec l’appareil (adb, Wi-Fi, relais) | allumez-le, branchez-le ou lancez Découvrir sur la page Appareils |
| device did not answer just now; press again | l’appareil est resté inactif au-delà de son bail de 60 s et `adb devices` ne l’a pas listé | vérifiez le câble ou le débogage Wi-Fi, puis appuyez à nouveau |
| OpenBridge has not measured this setting yet | une sonde en lecture seule (plage de volume) a échoué ou n’est pas disponible sur cette route | lancez Découvrir sur la page Appareils, puis appuyez à nouveau |
| not allowed on this device yet (Devices page) | le lien n’accorde pas le contrôle | autorisez le contrôle de cet appareil sur la page Appareils |
| turned off by your settings on the PC | une règle du PC le bloque | modifiez le réglage sur le PC |
| last try unclear; check the device, then press again | l’exécution précédente s’est terminée sans relecture | regardez l’appareil, puis appuyez à nouveau |

Un appareil inactif depuis plus d’une minute est revérifié avec un `adb devices` avant qu’un appui soit refusé, et un
curseur de volume mesure la plage de volume une fois (sonde en lecture seule) la première fois qu’il est utilisé.

## Compilation de l’application Companion

```sh
python -m dev.build_companion
```

Nécessite Android SDK build-tools 34 (`javac` → `d8` → `aapt2` → `zipalign` →
`apksigner`). L’APK est un artefact de compilation local (`artifacts/`, ignoré par git)
et n’est jamais inclus dans les archives de version ; voir le fichier
`COMPANION_STATUS.md` de la version. Aucune bibliothèque tierce n’est utilisée.

## Modules optionnels Bluetooth / Tuya manquants

- Le Bluetooth du PC nécessite `bleak==3.0.2` (`pip install -r requirements-optional.txt`),
  ou utilisez plutôt un relais Companion Android — aucun adaptateur PC n’est nécessaire.
- Les appareils Tuya nécessitent `tinytuya==1.20.0` ainsi qu’une liaison propriétaire préalable
  (`python -m dev.tuya_link`). Les appareils non liés sont refusés.

## Clé locale Tuya refusée (InvalidKey, Err 904/914)

Le robot a répondu mais a refusé la clé locale liée au propriétaire. La commande
de mise à jour ci-dessous n’effectue aucune requête vers Tuya Cloud ; la clé de
16 caractères doit toujours provenir de votre propre projet Tuya IoT. Pour la
carte complète des DP et la procédure pour un modèle inconnu, voir
[TUYA_LOCAL.fr.md](TUYA_LOCAL.fr.md).

1. Retrouvez la clé locale de 16 caractères de l’appareil dans votre propre
   projet Tuya IoT. Gardez le fichier de configuration privé et hors de Git :
   il contiendra la clé locale.
2. Mettez le lien à jour sans le cloud :
   - préférez ajouter `local_key` et un identifiant `profile` pris en charge
     (par exemple `tuya-vacuum-v1`) au fichier de configuration, puis lancez
     `python -m dev.tuya_link --config "<config>.json" --no-cloud` ;
   - ou passez-la directement :
     `python -m dev.tuya_link --config "<config>.json" --local-key "<clé de 16 caractères>"`
     (la clé reste dans l’historique du shell et la liste des processus).
   Ajoutez `--no-verify` uniquement si vous ne pouvez pas lancer la vérification
   locale maintenant ; l’option écrit le fichier sans contacter le robot. Si la
   clé est correcte, vérifiez `protocol_version` dans la configuration
   (généralement 3.3, 3.4 ou 3.5).

   Vérifiez que la commande affiche `local handshake: OK` avant de redémarrer.
   Si vous avez utilisé `--no-verify`, la première découverte effectue cette
   vérification. Si le code 2 indique que `tinytuya` manque, installez
   `tinytuya==1.20.0`. Pour tout autre code 2, vérifiez d’abord `ip_address` et
   le réseau local. Si le robot est joignable, ou si la découverte signale
   encore InvalidKey, la clé ou la version du protocole est incorrecte.
3. Arrêtez le serveur ou l’application de bureau OpenBridge en cours (Ctrl+C, ou
   quittez-la), relancez-le (`python -m src.server` ou `openbridge serve`), puis
   relancez la découverte pour que l’adaptateur relise le lien. Le fichier est
   `%LOCALAPPDATA%\OpenBridge\tuya.json` sous Windows, ou
   `~/.local/share/OpenBridge/tuya.json` ailleurs.
4. Si l’échec persiste, lancez `python -m src.cli doctor`. Ne collez jamais la
   clé locale ni le contenu complet de `tuya.json` dans des journaux ou des
   tickets.

## Où réside l’état

L’état propre à l’utilisateur (journaux, réservations) réside sous `%LOCALAPPDATA%\OpenBridge`
sous Windows, ou `~/.local/share/OpenBridge` ailleurs. Les journaux temporaires se trouvent
en dehors de l’état de travail. Rien n’est écrit en dehors de ces répertoires sans
une action explicite du propriétaire.

## Toujours bloqué

Relancez `python -m src.cli doctor`, copiez sa sortie et notez la
commande exacte, l’OS, la version de Python (`python --version`) et l’étape de
[QUICKSTART.md](QUICKSTART.fr.md) qui a échoué. Une sortie d’échec honnête (refus,
`UNCERTAIN`, `DEMO_BLOCKED`) est une preuve, pas un plantage — incluez-la telle quelle.
