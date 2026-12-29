> **Français** · [English](QUICKSTART.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Démarrage rapide OpenBridge (première installation)

Le plus rapide : installez l’**édition démo** en une commande (Windows, Linux, macOS ou Docker), voir
[Essayer en 2 minutes](../README.fr.md#essayer-en-2-minutes-sans-matériel). Elle n’utilise que des modèles d’IA publics. Ce
guide décrit l’**édition complète**, depuis les sources.

Prérequis : Windows, Linux ou macOS, et Python 3.12 ou plus récent
(https://www.python.org/downloads/). Rien d’autre n’est nécessaire pour
démarrer : OpenBridge n’utilise que la bibliothèque standard de Python.
Sous Windows sans Python, `Start OpenBridge.cmd` et `setup.ps1` indiquent
exactement où le télécharger. Facultatif, uniquement à la demande
(`pyproject.toml`) : Android platform-tools (`adb`) pour les appareils
Android, Ollama (https://ollama.com) pour un modèle d’IA local, `bleak`
pour le Bluetooth du PC, `tinytuya` pour les appareils Tuya liés par le
propriétaire.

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

### Voix depuis un Companion (appui pour parler)

1. Exécutez `.\scripts\setup\setup.ps1 -WithVoice` une fois pour installer la
   reconnaissance vocale locale (le paquet `faster-whisper` et le téléchargement
   du modèle `tiny`, environ 40 Mo).
2. Démarrez OpenBridge et ouvrez le panneau **Voix** sur la page **Qualité de
   l’air**.
3. Appairez l’application Companion depuis **Connecter un appareil**, puis
   maintenez pour parler.

## Partenaires matériels

OpenBridge est testé sur de vrais appareils, dont certains fournis par ses partenaires matériels :

- **[Elecrow](https://www.elecrow.com)** : [écran HMI CrowPanel Advance 4.3 pouces (ESP32-S3)](https://www.elecrow.com/crowpanel-advance-4-3-hmi-esp32-800x480-ai-display-ips-touch-artificial-intelligent-screen.html)
  et module ESP32-H2 (écran vérifié ; tests H2 bloqués par un défaut de l’écran, [page partenaire](partners/ELECROW.fr.md)).
- **[ENGO](https://www.engoeyewear.com)** : lunettes connectées à affichage tête haute fonctionnant avec ActiveLook ([page partenaire](partners/ENGO.fr.md)).
- **[AirGradient](https://www.airgradient.com)** : [AirGradient ONE Indoor Monitor I-9PSL (Kit)](https://www.airgradient.com/shop/#!/AirGradient-ONE-Indoor-Monitor-I-9PSL-Kit/p/594725501)
  (API locale vérifiée sur le vrai moniteur, [page partenaire](partners/AIRGRADIENT.fr.md)).
- **[ChinaPC](https://szboxking.com)** : mini-PC W6 (Intel Celeron N3450) avec un Sonoff ZBDongle-E et un kit Zigbee, en service
  comme serveur OpenBridge et Zigbee2MQTT sous Windows 10 (tests Home Assistant prévus, non exécutés, [page partenaire](partners/CHINAPC.fr.md)).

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

**Windows (PowerShell) :**

```sh
git clone https://github.com/toskaman/openbridge.git
cd openbridge
.\scripts\setup\setup.ps1                     # contrôle stdlib pur (sans téléchargement)
.\scripts\setup\setup.ps1 -WithVoice          # une fois : paquet faster-whisper + modèle tiny (~40 Mo)
.\scripts\setup\setup.ps1 -WithTuya           # facultatif : tinytuya épinglé + SDK de liaison QR
python -m unittest discover -s tests          # tests contrôlés ; aucun matériel requis
.\scripts\run\run.ps1 -NoBrowser              # lancement sans ouvrir le navigateur
python -m src.server                          # serveur en boucle locale uniquement, port par défaut 18765
```

**Linux / macOS :**

~~~sh
git clone https://github.com/toskaman/openbridge.git
cd openbridge
python3 -m unittest discover -s tests         # tests contrôlés ; aucun matériel requis
python3 -m src.server                         # serveur en boucle locale uniquement, port par défaut 18765
~~~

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

> **Mini-PC Windows sans écran (W6) :** Pour un hôte Windows sans écran
> toujours actif (tel que le ChinaPC W6), voir [scripts_w6/README.md](../scripts_w6/README.md).
> Sur les machines à faible RAM, un `llama-server` local sur `127.0.0.1:8081`
> peut être enregistré comme IA personnalisée (`openbridge ai`) à la place
> d’Ollama.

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
