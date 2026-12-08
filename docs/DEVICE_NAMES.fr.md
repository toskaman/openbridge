> **Français** · [English](DEVICE_NAMES.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Nommez vos appareils, puis dites-le

Donnez à n’importe quel appareil découvert votre propre nom et quelques autres noms, puis commandez-le à la voix ou par texte, en français ou en anglais, depuis le PC ou depuis un Companion : **« démarre le PC1 »**, **« allume le port USB lampe »**, **« éteins la TV du salon »**.

## Nommage

Page Appareils > un appareil > **Renommer…**

| Champ | Ce qu’il fait |
|---|---|
| Nom | Affiché partout à la place du libellé découvert (qui est conservé et toujours compris). Vide = retour au libellé découvert. |
| Autres noms | Séparés par des virgules, jusqu’à 8 : « PC 1, bureau », « lampe, port USB 1 ». |
| Exécuter les ordres on/off depuis mon Companion | Désactivé (par défaut) : le Companion dit seulement ce qu’il a compris. Activé : les ordres on/off prononcés ou saisis sur un Companion appairé s’exécutent immédiatement, via le pipeline normal (reçu, relecture, annulation). |
| Adresse MAC Wake-on-LAN (ordinateurs) | Permet à « démarre le PC1 » de démarrer cet ordinateur avec un paquet magique. Activez Wake-on-LAN dans son BIOS/UEFI et sa carte réseau. |

Deux appareils ne peuvent pas partager un nom. API : `GET /api/v2/device_names`, `POST /api/v2/device_names {device_key, name?,
aliases?, voice?, wol_mac?}`. Les noms sont stockés dans le fichier d’état du runtime (`device_names`).

## Ce qui est compris

- La casse, les accents, les articles et la politesse sont ignorés : « Démarre **le** PC1 **s’il te plaît** ».
- Les lettres et les chiffres peuvent être séparés ou joints : « PC 1 » = « PC1 » ; les nombres peuvent être écrits en mots : « PC **un** », « port USB **deux** ».
- Erreurs de reconnaissance vocale : une mauvaise lettre dans un nom de 5 caractères ou plus (« lamp » pour « lampe ») ; lettres épelées (« pé cé un » = « PC 1 », « u esse bé » = « USB »). Un **numéro** différent ne correspond jamais : « port USB 2 » n’est pas « port USB 1 ».
- Verbes : allume, active, démarre, lance, réveille, turn on, switch on, start, wake · éteins, coupe, arrête, désactive,
  turn off, switch off, stop, shut down · ouvre/ferme (stores) · open/close.
- Un ordre court (« <verbe> <nom> ») est compris immédiatement par des règles, sans modèle d’IA. Une phrase plus longue part vers l’analyseur IA, qui connaît aussi vos noms et alias.
- Deux noms également proches : OpenBridge demande « Lequel : … ? » au lieu de deviner.

| Appareil | Allumé | Éteint |
|---|---|---|
| Lumière, interrupteur (port USB d’une multiprise, prise), ventilateur, enceinte Home Assistant | `home.turn_on` | `home.turn_off` |
| Stores Home Assistant | ouvre/open `home.cover_open` | ferme/close `home.cover_close` |
| Android TV | `tv_wake` | `tv_sleep` |
| Ordinateur | `pc.wake` (Wake-on-LAN) | jamais à la voix : approbation sur le PC |

Code : [`src/runtime/device_names.py`](../src/runtime/device_names.py). Tests :
[`tests/runtime/test_device_names.py`](../tests/runtime/test_device_names.py).
