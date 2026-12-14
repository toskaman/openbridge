# REGISTRY_GAPS — adaptateurs sans ligne, lignes sans adaptateur, doublons d'identifiants

- Date : 2026-12-14
- Périmètre : `src/adapters/` croisé avec le registre d'appareils `docs/DEVICE_EVIDENCE.json`.
- Lecture seule : aucun adaptateur ni le registre n'ont été modifiés pour ce rapport.

## Méthode

1. Inventaire des adaptateurs réels : tous les `src/adapters/*.py` sauf `__init__.py` et les
   émulateurs `*_emulator.py` (13 fichiers, listés plus bas). Résultat : 30 modules réels.
2. Source du registre : `dev/device_registry.py:28` définit
   `REGISTRY = ROOT / 'docs' / 'DEVICE_EVIDENCE.json'` ; chaque ligne est un objet JSON
   avec les champs requis de `dev/device_registry.py:38` (`public_device_id`,
   `device_alias`, `environment`, `integration`, `platform`, `status`, `test_id`,
   `test_utc`, `commit_sha`, `operations`, `evidence`).
3. Commande de référence exécutée dans `OpenBridge/` :

   ```text
   $ python -m dev.device_registry --check
   registry OK (59 rows), matrix in sync
   ```

   Code retour 0. Le registre contient donc 59 lignes et 32 `public_device_id` distincts.
4. Règle de correspondance (ligne dédiée) : une ligne du registre couvre un adaptateur si
   son `public_device_id`, `device_alias`, `platform` ou `test_id` nomme l'appareil ou le
   protocole de l'adaptateur. Les mentions incidentes dans `operations`/`evidence` et les
   sous-chaînes (ex. `cast` dans `broadcast`) ne comptent pas comme ligne dédiée ; elles
   sont notées comme mentions indirectes. Recherche en frontières de mot sur tout
   `docs/DEVICE_EVIDENCE.json` pour les absences.

## Inventaire

Modules réels (30) : `activelook.py`, `airgradient_one.py`, `alook_layouts.py`,
`android.py`, `android_events.py`, `android_package.py`, `android_timeout.py`, `cast.py`,
`crowpanel.py`, `dlna.py`, `engo_ai_bridge.py`, `esphome_light.py`, `freebox.py`,
`freebox_auth.py`, `fritzbox_router.py`, `heltec_lora.py`, `home_assistant.py`,
`hud_features.py`, `hud_studio.py`, `mqtt.py`, `openwrt_router.py`, `retroarch.py`,
`shelly_ht_g3.py`, `shelly_ht_g3_commission.py`, `simulated.py`, `simulated_setting.py`,
`sim_fleet.py`, `tuya_local.py`, `upnp_igd.py`, `windows_bridge.py`.

Émulateurs exclus (13) : `activelook_emulator.py`, `airgradient_one_emulator.py`,
`cast_emulator.py`, `cast_wire_emulator.py`, `crowpanel_emulator.py`, `dlna_emulator.py`,
`dlna_wire_emulator.py`, `esphome_light_emulator.py`, `fritzbox_router_emulator.py`,
`heltec_lora_emulator.py`, `openwrt_router_emulator.py`, `shelly_ht_g3_emulator.py`,
`sonoff_zigbee_emulator.py`. Aucun fichier de test dans `src/adapters/`.

Adaptateurs avec ligne dédiée (14) : `activelook.py:1` → lignes ENGO 3
(`docs/DEVICE_EVIDENCE.json:1265`, `:1330`) ; `android.py:60` → lignes téléphone/TV/montre
Companion (ex. `docs/DEVICE_EVIDENCE.json:32`, `:63`, `:94`) ; `crowpanel.py:1` → lignes
CrowPanel (`docs/DEVICE_EVIDENCE.json:1453`, `:1509`) ; `engo_ai_bridge.py:1` → mêmes
lignes ENGO 3 (`docs/DEVICE_EVIDENCE.json:1265`, `:1330`, passerelle côté téléphone) ;
`esphome_light.py:44` → `docs/DEVICE_EVIDENCE.json:1509`, `:1537` ; `freebox.py:30` et
`freebox_auth.py` → `docs/DEVICE_EVIDENCE.json:242` ; `heltec_lora.py` →
`docs/DEVICE_EVIDENCE.json:1594` à `:1717` ; `airgradient_one.py` →
`docs/DEVICE_EVIDENCE.json:1747` ; `retroarch.py:26` → `docs/DEVICE_EVIDENCE.json:572` ;
`shelly_ht_g3.py` et `shelly_ht_g3_commission.py` → `docs/DEVICE_EVIDENCE.json:1775`,
`:1807` ; `tuya_local.py:55` → `docs/DEVICE_EVIDENCE.json:213` ; `windows_bridge.py:1`
(agent BridgeWindows v4) → ligne PC2 `docs/DEVICE_EVIDENCE.json:185`.

## A. Adaptateurs sans ligne dédiée (16)

Preuve côté registre pour les absences : recherche sur tout `docs/DEVICE_EVIDENCE.json`
(registre désigné par `dev/device_registry.py:28`, validé par `--check` ci-dessus : 59 lignes).

Appareils/protocoles réels sans aucune ligne (6) :

- `cast.py:1` (Cast v2), classe `cast.py:50`. Mot `cast` en frontières de mot : 0 occurrence
  dans le registre (4 sous-chaînes dans `broadcast`, ligne Heltec `docs/DEVICE_EVIDENCE.json:1683`).
- `dlna.py:1` (DLNA/UPnP AV), classe `dlna.py:55`. Token `dlna` : absent du registre.
- `fritzbox_router.py:6`, classe `fritzbox_router.py:37`. Token `fritzbox` : absent.
- `home_assistant.py:1`, classe `home_assistant.py:185`. Tokens `home_assistant` / `home assistant` : absents.
- `openwrt_router.py:6`, classe `openwrt_router.py:30`. Token `openwrt` : absent.
- `upnp_igd.py:1`, classe `upnp_igd.py:33`. Tokens `upnp` / `igd` : absents.

Passerelle sans ligne dédiée, mention indirecte seulement (1) :

- `mqtt.py:1` (MQTT Tasmota/Shelly/Zigbee2MQTT). Aucune ligne d'appareil MQTT ; seule
  mention : limitation de la ligne Shelly `docs/DEVICE_EVIDENCE.json:1764`
  (« MQTT and passive BTHome v2 remain emulator-validated »).

Sous-modules/helpers sans ligne propre (4), couverts au mieux par le parent :

- `alook_layouts.py:22` (layouts ActiveLook) : aucun token `alook` au registre.
- `android_events.py:9`, `android_package.py:14`, `android_timeout.py:6` : sous-modules/
  réglages de `android.py:60`, aucune ligne dédiée (le « timeout » de la ligne 46,
  `docs/DEVICE_EVIDENCE.json:1482`, est le délai d'approbation à l'écran, pas le réglage
  d'extinction écran de `android_timeout.py:1`).

UI/studio, pas des adaptateurs d'appareils (2) :

- `hud_features.py:23` (`Feature`), `hud_studio.py:250` (`PhoneLink`) : tokens `hud` absents du registre.

Simulés par conception, aucune ligne matérielle attendue (3) :

- `simulated.py:1` (« Synthetic fixture only »), `simulated_setting.py:7`, `sim_fleet.py:1`
  (flotte simulée, classe `sim_fleet.py:84`). Token `simulated` : absent du registre.

## B. Lignes sans adaptateur dédié (12 lignes, 11 identifiants)

Preuve côté adaptateurs : aucun des 30 modules réels inventoriés ci-dessus ne cible ces
appareils/environnements (répertoire `src/adapters/`, registre `dev/device_registry.py:28`).

- Invitées VM par protocole agent, aucun module VM dans `src/adapters/` (7 lignes) :
  `vm-deb1-01` (`docs/DEVICE_EVIDENCE.json:271`), `vm-deb2-01`
  (`docs/DEVICE_EVIDENCE.json:299`), `vm-deb12-01` (`docs/DEVICE_EVIDENCE.json:327`),
  `vm-ub22-01` (`docs/DEVICE_EVIDENCE.json:355`), `vm-arm64-01`
  (`docs/DEVICE_EVIDENCE.json:384`), `vm-winxp-01` (`docs/DEVICE_EVIDENCE.json:414`),
  `vm-win7-01` (`docs/DEVICE_EVIDENCE.json:446`). Ces lignes prouvent le protocole agent
  en invitée (`dev/device_registry.py:11`), pas un adaptateur `src/adapters/` ;
  `windows_bridge.py:1` couvre l'agent PC réel (ligne `pc2-windows-agent`,
  `docs/DEVICE_EVIDENCE.json:185`), pas les invitées.
- Émulateur officiel sans module dédié (1 ligne) : `esp32-idf-qemu-01`
  (`docs/DEVICE_EVIDENCE.json:480`, environnement émulateur QEMU-ESP32).
- Émulateurs officiels pilotables via ADB générique seulement (2 lignes) :
  `avd-ob-pixel-01` (`docs/DEVICE_EVIDENCE.json:541`) et `pico-os6-emu-01`
  (`docs/DEVICE_EVIDENCE.json:1231`). `android.py:60` (`AndroidAdapter`, ADB) peut les
  découvrir, mais aucun module AVD/PICO dédié n'existe dans `src/adapters/`.
  La ligne combinée `phone-bv9300-01-avd-ob-pixel` (`docs/DEVICE_EVIDENCE.json:631`)
  est dans le même cas pour sa partie AVD (non comptée ici).
- Hub USB d'infrastructure sans adaptateur propre (2 lignes) : `kalea-vl822-hub-01`
  (`docs/DEVICE_EVIDENCE.json:1840`, `:1869`). Les appareils en aval (AirGradient,
  CrowPanel) ont leurs adaptateurs ; le hub lui-même n'en a aucun.

## C. Doublons d'identifiants

### C1. Répétitions par conception (pas une anomalie)

Même `public_device_id`, `test_id` tous distincts (aucun `test_id` dupliqué dans les
59 lignes) : le rendu gère explicitement plusieurs lignes par appareil
(`dev/device_registry.py:122`, clé `public_device_id` + environnement + opération).

| Identifiant | Lignes | `public_device_id` dans `docs/DEVICE_EVIDENCE.json` |
|---|---|---|
| `watch-sm-l310-01` | 6 | `:94`, `:125`, `:153`, `:666`, `:761`, `:1130` |
| `phone-companion-01` | 5 | `:32`, `:727`, `:905`, `:982`, `:1017` |
| `heltec-v4r8-01` | 5 | `:1594`, `:1624`, `:1654`, `:1683`, `:1717` |
| `tv-companion-01` | 4 | `:63`, `:696`, `:1056`, `:1196` |
| `phone-bv9300-01` | 4 | `:601`, `:1364`, `:1395`, `:1427` |
| `elecrow-crowpanel43-01` | 3 | `:1453`, `:1482`, `:1565` |
| `vacuum-tuya-01` | 2 | `:213`, `:790` |
| `tv-vacuum-s5-01` | 2 | `:861`, `:1163` |
| `engo3-glasses-01` | 2 | `:1265`, `:1330` |
| `crowpanel-advance-43-01` | 2 | `:1509`, `:1537` |
| `shelly-htg3-01` | 2 | `:1775`, `:1807` |
| `kalea-vl822-hub-01` | 2 | `:1840`, `:1869` |

Total : 12 identifiants répétés, 39 lignes. Dérive d'alias mineure sous le même
identifiant : `tv-companion-01` passe d'« Android 10 » (`docs/DEVICE_EVIDENCE.json:63`)
à « Android 11 » (`docs/DEVICE_EVIDENCE.json:696`).

### C2. Même appareil, deux identifiants (anomalie)

Panneau CrowPanel Advance 4.3 sous deux identifiants :

- `elecrow-crowpanel43-01` (`docs/DEVICE_EVIDENCE.json:1453`, test `crowpanel-43-05dec`
  en `:1455`) — 3 lignes ;
- `crowpanel-advance-43-01` (`docs/DEVICE_EVIDENCE.json:1509`, test
  `crowpanel-43-bidirectional-hub-day1` en `:1511`) — 2 lignes.

Alias quasi identiques (« Elecrow CrowPanel Advance 4.3 (ESP32-S3) » contre
« Elecrow CrowPanel Advance 4.3-inch HMI (ESP32-S3) », `docs/DEVICE_EVIDENCE.json:1516`).
Côté adaptateur, un seul module : `crowpanel.py:1`. Les 5 lignes devraient partager
un seul identifiant.

### C3. Même alias, identifiants différents (à confirmer)

L'alias « Owner phone (rugged model, Android 13) » apparaît sous trois identifiants :
`phone-companion-01` (`docs/DEVICE_EVIDENCE.json:32`), `phone-s7-media-01`
(`docs/DEVICE_EVIDENCE.json:510`), `phone-bv9300-companion`
(`docs/DEVICE_EVIDENCE.json:1298`). S'y ajoutent 4 lignes « BV9300 Pro (USB) » sous
`phone-bv9300-01` (`docs/DEVICE_EVIDENCE.json:601`). Sans affirmer qu'il s'agit de la
même unité physique (non prouvé par les seuls fichiers), le rapprochement alias/modèle
suggère un même téléphone éclaté en jusqu'à 4 identifiants, contre un seul adaptateur
ADB `android.py:60`.

## Comptes

- Adaptateurs réels inventoriés : 30 (hors 13 émulateurs `*_emulator.py` et `__init__.py`).
- Adaptateurs avec ligne dédiée : 14. Adaptateurs sans ligne dédiée : 16
  (6 appareils/protocoles réels + 1 passerelle MQTT indirecte + 4 sous-modules +
  2 UI/studio + 3 simulés).
- Lignes du registre : 59, identifiants distincts : 32.
- Lignes sans adaptateur dédié : 12 lignes, 11 identifiants (section B).
- Identifiants répétés (C1, par conception) : 12 identifiants, 39 lignes ;
  identifiant éclaté avéré (C2) : 1 appareil sous 2 identifiants ; éclatement
  probable téléphone (C3) : 1 alias sous 3 identifiants (+ 1 identifiant modèle BV9300).
- Aucun `test_id` dupliqué.
