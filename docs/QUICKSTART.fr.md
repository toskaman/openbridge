> **Français** · [English](QUICKSTART.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Démarrage rapide OpenBridge (première installation)

Le plus rapide : installez l’**édition démo** en une commande (Windows, Linux, macOS ou Docker), voir
[Essayer en 2 minutes](../README.fr.md#essayer-en-2-minutes-sans-matériel). Elle n’utilise que des modèles d’IA publics. Ce
guide décrit l’**édition complète**, depuis les sources.

Prérequis : Windows, Linux ou macOS (x64 + ARM64 installés en salle blanche :
les 8 contrôles du script de vérification passent en CI ; le premier lancement de l’interface graphique macOS est couvert par la CI,
pas testé manuellement), Python 3.14 (bibliothèque standard uniquement — aucun paquet
d’exécution tiers ; utilisez `python3` sous Linux/macOS là où ce guide écrit
`python`). Facultatif : Android platform-tools (`adb`, https://developer.android.com/tools/releases/platform-tools)
pour les appareils Android, Ollama (https://ollama.com) pour les modèles Meta locaux,
`bleak` pour le Bluetooth du PC, `tinytuya` pour les appareils Tuya liés par le propriétaire
(voir `[project.optional-dependencies]` dans `pyproject.toml`).

## Flux interface en 1 clic (recommandé)

1. **Lancez OpenBridge :** double-cliquez sur `Start OpenBridge.cmd` (ou ouvrez
   **OpenBridge** depuis le menu Démarrer ; depuis un clone source Windows,
   exécutez `.\scripts\run\run.ps1`). OpenBridge vérifie si
   `http://127.0.0.1:18765` tourne déjà afin d’éviter tout serveur en doublon,
   le démarre si nécessaire et ouvre automatiquement votre navigateur.
2. **Connectez un appareil :** ouvrez **Connecter un appareil** dans
   l’interface web et choisissez votre intégration :
   - **Prise connectée / douille d’ampoule (Tuya) :** saisissez votre Code
     utilisateur Smart Life / Tuya Smart et scannez le QR code SVG natif
     affiché directement dans le navigateur (zéro compte développeur Tuya IoT
     Cloud, zéro clé à copier-coller ; voir le
     [guide Tuya local](TUYA_LOCAL.fr.md)). En cas d’erreur `901` ou `10054`,
     **fermez complètement (forcer la fermeture) Smart Life / Tuya Smart** sur
     votre téléphone afin de libérer l’unique connexion TCP locale sur le port
     `6668`.
   - **Home Assistant / Zigbee2MQTT :** lancez la sonde locale intégrée
     directement depuis l’interface pour détecter une instance existante sur
     votre réseau.
   - **Pont Windows (zéro CLI) :** activez ou désactivez le Pont Windows
     directement depuis l’interrupteur de l’interface, sans aucune commande
     terminal.

## Partenaires matériels

OpenBridge est testé sur de vrais appareils, dont certains fournis par ses partenaires matériels :

- **[Elecrow](https://www.elecrow.com)** : [écran HMI CrowPanel Advance 4.3 pouces (ESP32-S3)](https://www.elecrow.com/crowpanel-advance-4-3-hmi-esp32-800x480-ai-display-ips-touch-artificial-intelligent-screen.html)
  et module ESP32-H2 (intégration en cours, [page partenaire](partners/ELECROW.fr.md)).
- **[ENGO](https://www.engoeyewear.com)** : lunettes connectées à affichage tête haute fonctionnant avec ActiveLook ([page partenaire](partners/ENGO.fr.md)).
- **[AirGradient](https://www.airgradient.com)** : [AirGradient ONE Indoor Monitor I-9PSL (Kit)](https://www.airgradient.com/shop/#!/AirGradient-ONE-Indoor-Monitor-I-9PSL-Kit/p/594725501)
  (intégration en cours, [page partenaire](partners/AIRGRADIENT.fr.md)).
- **[ChinaPC](https://szboxking.com)** : mini-PC W6 (Intel Celeron N3450) avec un Sonoff ZBDongle-E, comme hôte Home Assistant
  (W6 + ZBDongle-E vérifiés sur hôte Windows 10 ; banc HA OS en attente du capteur d’ouverture et de la prise, [page partenaire](partners/CHINAPC.fr.md)).

## Première session

1. Appuyez sur **Découvrir mon environnement** (analyse bornée et en lecture seule de votre réseau).
2. Ou restez hors ligne : exécutez `python -m src.cli demo` pour la démo étiquetée.
3. Ouvrez la fiche d’un appareil pour voir ses sources, ses capacités et ses états.
4. Pour connecter un vrai appareil, suivez les étapes d’appairage affichées pour ce type
   d’appareil (ADB Wi-Fi pour Android, appairage signé pour l’application Companion).
5. Demandez quelque chose à OpenBridge (*Combien d’appareils sont en ligne* — aucun
   matériel appairé n’est nécessaire), examinez l’aperçu, approuvez, puis lisez le reçu.
   Les scans Bluetooth nécessitent d’abord un relais appairé (étape 4).

## Avancé / CLI

```sh
git clone https://github.com/toskaman/openbridge.git
cd openbridge
.\scripts\setup\setup.ps1                     # pure stdlib check (no downloads)
.\scripts\setup\setup.ps1 -WithTuya           # optional: pinned tinytuya + QR linking SDK
python -m unittest discover -s tests          # controlled tests; no hardware needed
.\scripts\run\run.ps1 -NoBrowser              # headless launch without auto-opening browser
python -m src.server                          # loopback-only server, default port 18765
```

- **Option Tuya via pip :** `pip install -e ".[tuya]"` installe les versions
  épinglées `tinytuya==1.21.2` et `tuya-device-sharing-sdk==0.2.15` (aucun
  paquet `qrcode[pil]` requis grâce au QR SVG natif).
- **Assistant QR Tuya en CLI :** `python -m dev.tuya_link --qr-login <USER_CODE>`
  (voir le [guide Tuya local](TUYA_LOCAL.fr.md)).
- **Dossier de données (`OPENBRIDGE_DATA_DIR` / `systemprofile`) :** les liens
  propriétaire et l’état d’exécution sont stockés hors du dépôt dans
  `%LOCALAPPDATA%\OpenBridge` par défaut (modifiable via
  `OPENBRIDGE_DATA_DIR`). Évitez de lancer OpenBridge ou `dev.tuya_link` sous
  le compte Windows `SYSTEM` (qui résout le profil vers
  `C:\Windows\System32\config\systemprofile`), ou définissez explicitement
  `OPENBRIDGE_DATA_DIR` pour que l’interface et le CLI partagent le même
  dossier.

## Diagnostics

```sh
python -m src.cli doctor                       # environment + model diagnostics
python -m src.cli models test --provider local # local Meta model reachability
python -m src.cli test smoke                   # fast offline smoke
```

Les modèles manquants et les permissions manquantes sont signalés par des diagnostics explicites,
jamais par des échecs silencieux.

## Modèles Meta locaux (facultatifs, gratuits)

```sh
python -m dev.start_local_meta --pull-model   # Llama 3.2 3B on :11437
python -m dev.start_glimmer --pull-model      # optional Muse Glimmer 30B on :11438 (~18 GB)
python -m src.server --local-meta --glimmer --agent
```

Les appels Meta hébergés sont toujours soumis au consentement et plafonnés par budget ; rien n’est dépensé
sans votre approbation explicite.

## Arrêt

Arrêtez le serveur avec Ctrl+C. Il libère son port et ne laisse aucun processus
orphelin ; les journaux temporaires vivent en dehors de votre état de travail.
