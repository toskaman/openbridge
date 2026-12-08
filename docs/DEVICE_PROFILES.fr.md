> **Français** · [English](DEVICE_PROFILES.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Profils d’appareils (ce que propose « Générer depuis mes appareils »)

Pour chaque type d’appareil, un petit fichier JSON indique quels contrôles ont du sens : une TV reçoit un interrupteur d’écran, un curseur de volume exact, des pas de volume et des applications ; un aspirateur robot reçoit démarrage, pause, dock et localisation. « Générer depuis mes appareils » (page Contrôles personnalisés, ou **Générer** sur le Companion) lit ces fichiers, ne garde que les actions prêtes à l’emploi sur vos appareils et construit l’écran.

## Ajouter les vôtres

Placez un fichier `*.obdev.json` dans le dossier `device-profiles` à côté de votre dossier d’interface personnalisée (la page Contrôles personnalisés, **Fichiers**, montre ce dossier), ou dans `OPENBRIDGE_DEVICE_PROFILES_DIR`. Aucun redémarrage n’est nécessaire.

```json
{
  "$schema": "https://raw.githubusercontent.com/toskaman/openbridge/main/docs/schemas/openbridge-device.schema.json",
  "openbridge_device": 1,
  "name": "NVIDIA Shield",
  "match": {"category": ["tv"], "model": "shield"},
  "controls": [
    {"label": "Screen", "action": "tv_wake", "type": "switch", "off": {"action": "tv_sleep"}, "icon": "power", "size": "wide"},
    {"label": "Plex", "action": "app_launch", "options": {"package": "com.plexapp.android"}, "icon": "app"}
  ]
}
```

- `match.category` : un ou plusieurs de `tv`, `phone`, `tablet`, `android`, `watch`, `vacuum`, `computer`, `light`, `plug`,
  `fan`, `media_player`, `thermostat`, `cover`, `lock`, `robot`, `appliance`, `media`, `router`, `glasses`, `iot`.
- `match.model`, `match.manufacturer` : motifs facultatifs (expressions régulières insensibles à la casse) sur ce que la découverte a lu.
- Le profil le plus spécifique gagne : modèle > fabricant > catégorie ; le vôtre l’emporte sur un profil intégré au même niveau.
- `controls` : les mêmes champs que le contrôle d’un [fichier d’interface personnalisée](CUSTOM_CONTROLS.fr.md#fichiers-dinterface-personnalisée). Un curseur de volume est redimensionné à la plage mesurée sur l’appareil.
- Un fichier contenant une erreur est ignoré et listé avec sa raison : `GET /api/v2/device_profiles`.

Rien dans un profil n’accorde de droit : chaque contrôle est vérifié contre le catalogue d’actions et doit disposer d’une route prête sur cet appareil. Profils intégrés : [`src/runtime/device_profiles/`](../src/runtime/device_profiles). JSON Schema :
[`docs/schemas/openbridge-device.schema.json`](schemas/openbridge-device.schema.json) (`python -m
src.runtime.device_profiles` le régénère). Les pull requests avec des profils pour vos appareils sont bienvenues.
