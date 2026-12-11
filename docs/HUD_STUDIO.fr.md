> **Français** · [English](HUD_STUDIO.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# OpenBridge HUD Studio

Émulateur au pixel près pour les lunettes ActiveLook® / ENGO MicroOLED (304 × 256), conçu pour deux publics :

* **Développeurs** : décoder chaque image, rejouer des sessions de débogage, piloter le HUD depuis les tests, itérer sans lunettes.
* **Équipes démonstration et commerciales** : piloter les 38 fonctionnalités OpenBridge (F01–F38) depuis le PC *ou depuis
  l’application téléphone officielle ActiveLook*, les montrer à travers une lentille réaliste, exporter un PNG / GIF en une touche.

![Vue d’ensemble de HUD Studio](img/hud_studio_overview.png)

## Démarrage rapide

```powershell
cd E:\Hackatons\OpenBridge\OpenBridge
powershell -NoProfile -ExecutionPolicy Bypass -File dev\launch_hud_studio.ps1      # detached, adb reverse included
# or, attached to the console:
python -m src.adapters.hud_studio --model "ENGO 2"
python -m src.adapters.activelook_emulator          # same Studio (use --classic for the legacy window)
```

| Touche | Action | Touche | Action |
|---|---|---|---|
| `G` | geste optique → téléphone | `S` | PNG (vue actuelle + brut 304×256) |
| `C` | effacer le panneau | `F` | démarrer / arrêter le GIF animé |
| `R` | démarrer / arrêter l’enregistrement de session | `Space` | Showcase (visite automatique des fonctionnalités visibles) |

## Ce qui est affiché

* **Bibliothèque de fonctionnalités** : F01–F38 avec recherche et filtres par catégorie (Maison et IoT, Sport et bio,
  Pro et industrie, Sécurité critique, Neuronal et IA). Cliquez pour afficher, appuyez sur Space pour la visite.
* **Fenêtre de rendu** : trois modèles optiques.
  * *Pixels* : tampon d’image brut, grille de sous-pixels facultative.
  * *OLED* : halo d’émission et espaces entre les pixels du panneau.
  * *Lentille* : rendu additif transparent sur une lentille de sport teintée, la vue la plus proche de ce que voit le porteur.

  ENGO 1/2 s’affichent dans le jaune monochrome du panneau, ENGO 3 dans la palette couleur. Survolez un pixel pour
  `x, y, #RRGGBB, grey level`.
* **Inspecteur** : chaque image avec sa source (`phone`, `studio`, `control`, `replay`), le nom de la commande, les
  paramètres décodés et le vidage hexadécimal complet. Vous pouvez le filtrer, le mettre en pause et l’exporter en CSV.
* **Métriques** : images/s, octets/s (historique de 90 s), remplissage de pixels, puissance du panneau (mW) et
  autonomie estimée en heures, plus la répartition des commandes.
* **Dispositions** : la banque de dispositions téléchargée avec `layoutSave` (0x60).
* **Session** : enregistrer/rejouer des fichiers `.obsession` à 0,5×–4×, et la galerie de captures (`captures/`).
* **Appareil** : luminosité, téléphones connectés, commandes de configuration à copier-coller, aide-mémoire du protocole.

![Vue lentille et métriques](img/hud_studio_lens.png)

## L’application officielle ActiveLook comme client (sans lunettes, sans Bluetooth)

L’application patchée (`ActiveLook-OpenBridge-NoSplit-v6.apk`, construite par `dev/repatch_nosplit_bridge.py`)
voit un **ENGO 2 000001** virtuel pendant son scan. Elle parle les trames ActiveLook brutes sur
`127.0.0.1:7789`, que `adb reverse` transmet au Studio.

* Les écrans de l’application s’affichent fidèlement. Horloge, batterie, READY, pause, fin de session, compte à rebours et
  chaque métrique sportive (ids 10–78) viennent de la **banque de dispositions ALooK** intégrée (`src/adapters/alook_layouts.py`),
  y compris les coordonnées natives de l’application (origine en bas à droite, calculées par `computeLayoutXY`).
* Un bouton flottant **OB** (déplaçable) ouvre un panneau natif. Vous pouvez y déclencher F01–F38 sur le HUD
  (trame `0xF0 <n>`), envoyer un geste à l’application, effacer le panneau ou lancer une visite.
* **Lien persistant** : si le Studio redémarre, l’application reste « connectée » et le pont se reconnecte en
  1,5 s. Il rejoue ensuite la connexion pour que l’application redessine.
* La version de développement est hors ligne vis-à-vis de Sentry. L’icône de notification perdue par le dé-split est restaurée par un mécanisme de secours.

Construire et installer (Windows, téléphone en débogage USB) :

```powershell
python dev\repatch_nosplit_bridge.py                       # -> ..\ActiveLook-OpenBridge-NoSplit-v6.apk
adb push ..\ActiveLook-OpenBridge-NoSplit-v6.apk /sdcard/Download/
adb push dev\ob_install.sh /data/local/tmp/ && adb shell sh /data/local/tmp/ob_install.sh ActiveLook-OpenBridge-NoSplit-v6.apk
```

Sur MIUI / HyperOS, `adb install` est bloqué (« Install via USB »). `ob_install.sh` ouvre l’installateur
du système depuis le magasin de médias à la place.

## API de contrôle (automatisation, CI, démonstrations)

JSON délimité par des lignes sur `127.0.0.1:7790`. Aucun focus de fenêtre n’est nécessaire.

```powershell
python -m src.adapters.hud_studio --send '{"cmd":"feature","id":"F07"}'
python -m src.adapters.hud_studio --send '{"cmd":"gesture"}'
python -m src.adapters.hud_studio --send '{"cmd":"screenshot","mode":"lens"}'
```

| cmd | paramètres | effet |
|---|---|---|
| `ping`, `status`, `features` | | état, compteurs en direct, catalogue F01–F38 |
| `feature` | `id` (`F07`, `7`, `compass_wayfinder`) | afficher une fonctionnalité |
| `gesture` | `code` (1 par défaut) | geste optique vers chaque téléphone connecté |
| `clear`, `luma` | `value` 0–15 | contrôle du panneau |
| `model` | `model` | ENGO 1 / 2 / 3 / 3 Titanium |
| `inject` | `hex` | injecter des octets ActiveLook bruts |
| `screenshot` | `mode` raw/pixels/oled/lens, `path`, `scale` | enregistrer un PNG |
| `record` | `action` start/stop, `path` | capture `.obsession` |
| `replay` | `path`, `speed` | rejeu chronométré |
| `view`, `zoom`, `tab`, `showcase` | automatisation de l’interface | piloter la fenêtre pour les démonstrations |

`--headless` exécute le lien téléphone et l’API sans fenêtre (CI / serveurs).

## Protocole

| Direction | Trame | Signification |
|---|---|---|
| téléphone → PC | `FF CMD FMT LEN [QID] DATA AA` | commande ActiveLook (LEN = trame entière ; bit 5 de FMT = LEN sur 2 octets) |
| PC → téléphone | `FF 0A 01 <code> AA` | geste optique |
| téléphone → PC | `FF F0 00 06 <n> AA` | exécuter la fonctionnalité OpenBridge F*n* |

## Fichiers

| Chemin | Rôle |
|---|---|
| `src/adapters/hud_studio.py` | interface du Studio, moteur (pompe mono-thread), lien téléphone, API de contrôle, moteur de rendu |
| `src/adapters/hud_features.py` | catalogue F01–F38 (partagé avec le benchmark sans interface) |
| `src/adapters/alook_layouts.py` | banque de dispositions ALooK intégrée utilisée par l’application officielle |
| `src/adapters/activelook_emulator.py` | moteur de trames `HUDCanvas` (analyse, dessin, dispositions) |
| `dev/build_activelook_openbridge.py` | pont JS (`PATCH_JS`) + points d’intégration du bundle |
| `dev/repatch_nosplit_bridge.py` | reconstruire + signer l’APK dé-splittée |
| `dev/launch_hud_studio.ps1` | lanceur détaché (redémarre toute instance en cours) |
| `tests/unit/test_hud_studio.py` | codec, catalogue, ALooK, moteur, API de contrôle, enregistrement/rejeu |
