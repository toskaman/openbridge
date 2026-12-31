> **Français** · [English](ANDROID_COMPANION.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Companion OpenBridge (téléphone Android / Android TV)

Application Android native en Java (companion/android), sans bibliothèque tierce, construite uniquement avec les outils officiels du SDK (`python -m dev.build_companion` : javac -> d8 -> aapt2 -> zipalign -> apksigner). Java a été choisi parce qu’il ne demande ni Gradle ni le téléchargement d’une chaîne d’outils Kotlin, ce qui garde la compilation reproductible hors ligne. minSdk 26, targetSdk 34, environ 0,5 Mo sans le moteur d’IA, 7,8 Mo avec lui (0.15.0).

- TV : entrée LEANBACK_LAUNCHER, grands boutons focusables, navigation à la croix directionnelle, aucun écran tactile requis.
- Bluetooth : `hasSystemFeature(FEATURE_BLUETOOTH_LE)` ; Android 12+ `BLUETOOTH_SCAN` avec `neverForLocation` ; Android 8–11 BLUETOOTH/ADMIN hérités. La localisation (0.15) n’est demandée que lorsque le propriétaire active les capteurs du téléphone (GPS pour les écrans sport des lunettes) ou définit une règle Wi-Fi pour un profil. Les permissions ne sont demandées que par la boîte de dialogue système ; elles ne sont jamais accordées en silence.
- Peut tourner en arrière-plan (0.32 et versions suivantes, maintien éveillé facultatif depuis 0.34) ; les scans ne se font que sur demande signée du PC, et seulement après que le propriétaire a activé les scans ; arrêt sur demande ; « Remove pairing » révoque l’appairage.
- Serveur : TCP 47800, `POST /ob`, limite de requête de 16 Ko. Le JSON canonique correspond à `json.dumps(sort_keys=True, separators=(',', ':'))` de Python.
Statut : REAL_HARDWARE_VERIFIED sur le Xiaomi du banc (Android 14) : installation, appairage, scan refusé avant le consentement du propriétaire, vrais scans BLE. Companion Android TV : REAL_HARDWARE_VERIFIED (relais BLE sur le LAN, 5 annonceurs, consommé par Forge ; EVIDENCE_LEDGER 27 Oct).

- **Les Companions appairés restent à jour.** Le serveur vérifie chaque minute ; quand un écran appairé signale un `version_code` plus ancien, ou qu’un téléphone branché a un Companion plus ancien installé (lu par adb), et qu’il est joignable en USB ou en débogage Wi-Fi, le PC installe l’APK signé qu’il a construit (`adb install -r`), en conservant l’appairage et les écrans. C’est la seule installation que le PC lance sans nouvelle confirmation. La page Controls garde **Update now** pour une reprise manuelle.


## 0.38.0 (10 décembre 2026) : alertes de qualité de l'air dites à voix haute

- **Le téléphone dit l'alerte de qualité de l'air.** Nouvelle opération signée `say {text, lang}` : le PC envoie la
  phrase qu'il utilise déjà pour sa propre voix (PM2.5 au-dessus de 500 µg/m³, CO2 au-dessus de 1500 ppm, CO2 à
  partir de 1800 ppm ; français ou anglais). Le téléphone la dit avec le moteur Android déjà installé. Rien n'est
  enregistré et rien n'est renvoyé.
- **Réglages → Voix de la qualité de l'air :** interrupteur (actif par défaut), volume 0–100 %
  (`KEY_PARAM_VOLUME`, sans toucher au mixeur système), langue Auto / Français / English, et un bouton de test.
  L'interrupteur et le volume restent sur le téléphone.
- Un Companion plus ancien répond `unknown op` ; le PC l'ignore et garde sa propre voix. [Guide qualité de l'air](AIR_QUALITY.fr.md)

## 0.17.0 (29 novembre 2026) : appairage par QR code

- **Appairer sans taper.** **Pair the Companion** sur le PC affiche désormais un QR code. Sur le téléphone, **Scan the QR code**
  (une application de scan de QR code si elle est installée, sinon l’application appareil photo, qui ouvre le lien `openbridge://pair` dans le
  Companion). Les TV et montres saisissent les 10 chiffres imprimés sous le QR code sur l’appareil (**Type the code**).
- **La même sécurité que le code saisi.** Le PC choisit le code ; l’échange est le même appairage CPace, donc rien sur
  le réseau ne permet de deviner le code. Le QR code contient l’identifiant du relais, les 16 premiers caractères hexadécimaux du nonce
  de cet appairage et le code : un QR code d’un appairage précédent, destiné à un autre appareil ou déjà utilisé est
  refusé sur le téléphone. Il est valable pendant la fenêtre d’appairage de 2 minutes ; 5 codes erronés verrouillent l’appairage de chaque côté.
- **Protocole** (`src/fabric/pairing_qr.py`) : `pair_request` reçoit `code_from: "pc"` ; un Companion 0.17 répond
  `awaiting: "scan"` sans part CPace ; le PC interroge `pair_poll {pc_nonce}` jusqu’à l’arrivée de la part, puis envoie
  la première commande signée habituelle. Un Companion antérieur à 0.17 ignore `code_from` et affiche son propre code à 6 chiffres,
  donc le PC revient au code saisi. API du PC : `POST /api/relay-pair-start {device_id, qr: true}` renvoie
  `SCAN_QR_ON_DEVICE` avec `qr_svg`, `code`, `expires_in` ; `POST /api/relay-pair-poll {device_id}` renvoie
  `WAITING_FOR_SCAN` ou `PAIRED`.
- Le QR code est dessiné par un petit encodeur de la bibliothèque standard (`src/runtime/qr.py`, mode octet, niveau M,
  versions 1-10), vérifié en le décodant avec OpenCV dans les tests.

## 0.16.0 (28 novembre 2026)

- **Écrans personnalisés (layout v3)** et l’**éditeur sur l’appareil** : voir le tableau ci-dessous et [CUSTOM_CONTROLS.md](CUSTOM_CONTROLS.fr.md).
- **Mises à jour depuis le PC.** Le Companion indique `app_version` et `version_code` dans son statut signé. Lorsque le PC
  dispose d’un APK plus récent (`python -m dev.build_companion` écrit aussi `openbridge-companion.json` avec sa version), la
  page Controls affiche « Companion 0.16.0 is ready » sur cet écran avec **Update now** : une confirmation, puis
  `adb install -r` par USB ou débogage Wi-Fi (même chemin d’installation, mêmes nouvelles tentatives et mêmes conseils que la première installation). L’
  appairage et les écrans sont conservés. API : `GET /api/v2/companion/updates`, `POST /api/v2/companion/update
  {relay_id, consent: true}`. Désormais, le serveur applique cette mise à jour tout seul quand l’écran est branché
  (voir la note en haut de page). Un Companion antérieur à 0.16 ne signale pas sa version : il est affiché comme « older version ».
- **Lignes de résultat dans la langue de l’écran** (français ou anglais), fournies par le PC.

### Installer, mettre à jour, appairer : les trois voies

| Situation | Que faire |
|---|---|
| Première installation, téléphone ou TV en USB | Page Devices, carte de l’appareil > **Install from this PC** (`adb install -r`, réessayé jusqu’à ce que le débogage USB soit autorisé) |
| Pas de câble (téléphone Android 11+, montre Wear OS) | Sur l’appareil : Options pour les développeurs > Débogage sans fil > Appairer avec un code ; sur le PC : Devices, carte de l’appareil > formulaire d’appairage avec `IP:port` et le code à 6 chiffres (`adb pair`) |
| Pas d’adb du tout | Devices, carte de l’appareil > **Open a 10-minute LAN download link** (portail APK), puis ouvrez le lien dans le navigateur du téléphone |
| Déjà installé, version plus ancienne | Page Controls > l’écran > **Update now** |

### Versions publiées

`.github/workflows/companion-release.yml` construit et signe l’APK, puis le joint, avec `openbridge-companion.json`
et un fichier SHA-256, à la version GitHub `companion-v<version>` (poussez ce tag ou lancez le workflow à la main). Il
a besoin de deux secrets de dépôt contenant **la clé avec laquelle vos Companions sont déjà signés** (un APK signé avec une autre
clé ne peut pas mettre à jour une application installée) :

- `COMPANION_KEYSTORE_B64` : `base64` de `%LOCALAPPDATA%\OpenBridge\companion-signing\companion.jks`
  (PowerShell : `[Convert]::ToBase64String([IO.File]::ReadAllBytes("$env:LOCALAPPDATA\OpenBridge\companion-signing\companion.jks"))`) ;
- `COMPANION_KEYSTORE_PASS` : le contenu de `pass.txt` dans le même dossier.

En local, `OPENBRIDGE_KEYSTORE` et `OPENBRIDGE_KEYSTORE_PASS` font signer `python -m dev.build_companion` avec une clé donnée.
Après une mise à jour, le Companion montre une fois ce qui est nouveau dans cette version.

Le texte de la fiche de magasin (anglais et français) se trouve dans `fastlane/metadata/android/`. F-Droid n’accepte que les applications sous une licence
de logiciel libre ; depuis le 30 novembre 2026, OpenBridge est sous GNU AGPL-3.0, donc la licence ne bloque plus une
fiche F-Droid (les autres règles d’inclusion de F-Droid s’appliquent toujours).

## 0.15.0 (27 novembre 2026)

Nouvelles pages, accessibles depuis l’écran principal (Glasses, Devices, Sensors, Settings) :

| Page | Ce qu’elle fait |
|---|---|
| **Glasses** | Ce que les lunettes affichent en ce moment, redessiné sur le téléphone à partir des images qui leur sont envoyées (mêmes règles que HUD Studio) ; grands boutons Next / Open / Back / Home ; les touches de volume comme next / back ; luminosité ; reconnexion. Notification permanente facultative avec les mêmes boutons sur l’écran de verrouillage, où les touches de volume continuent de fonctionner écran éteint (session média avec volume à distance). Tuiles de réglages rapides « Glasses: next » et « Oracle », et widget d’écran d’accueil. Sur une montre : quatre boutons et la couronne, envoyés au PC. |
| **Devices** | Une carte par appareil avec ce qu’il fait, poussée par le hub de lunettes du PC (opération de relais `set_cards`, affichage uniquement). |
| **Sensors** | Le GPS et la boussole du téléphone, une alerte de chute, et les capteurs sport Bluetooth (fréquence cardiaque, vitesse de course, vitesse / cadence, puissance, home trainers intelligents), pour les écrans sport et navigation des lunettes (opération de relais `get_sensors`). Désactivé par défaut ; notification visible pendant l’activation. Oracle visuel : une photo et une question, auxquelles répond un modèle de vision local sur le PC, affichées sur les lunettes. |
| **Settings** | Six modules (Oracle, Messages, Sport, TV, Vacuum, Phone sensors) : le PC voit les mêmes interrupteurs et les lunettes masquent les menus désactivés. Profils de contexte (Home, Bike, Work) manuels ou automatiques (réseau Wi-Fi, capteur sport, plage horaire). Quelles applications peuvent envoyer leurs messages aux lunettes, expéditeur uniquement, heures silencieuses. Mode autonome. Diagnostics (temps de réponse du relais, lien, journal ; export en texte). |
| **AI on this phone** | llama.cpp et whisper.cpp intégrés à l’application (`libobai.so`, arm64), exécutés sur le processeur du téléphone sans PC ni réseau : un modèle général (Qwen3.5-2B, 4 bits), la reconnaissance vocale (whisper base) et le modèle de commandes propre au téléphone (Qwen3.5-0.8B fine-tuné sur le PC, `dev/ai_training/make_phone_dataset.py`). « Auto » ne répond sur le téléphone que lorsque le PC est absent depuis une minute. Mot-clé de réveil « OK Bridge » facultatif (désactivé par défaut, notification visible) et résumés des messages longs. |
| **Wear OS ENGO 3 controls** | `RelayServer.status()` signale `"watch"` (`android.hardware.type.watch`) et `"form_factor"`. Lorsqu’il tourne sur une montre Wear OS, `MainActivity` expose le bouton **ENGO 3 Controls** pour faire apparaître ou masquer à la demande les 4 pages de télécommande dynamiques ENGO 3 (**ENGO** / **ActiveLook by Microoled**) de `<= 12` boutons (jamais affichées sur les téléphones/TV). Activable aussi à tout moment par texte ou par voix. |
| **Custom controls (layout v3)** | Des pages en onglets, des sections, une grille de 1 à 3 colonnes (une seule sur Wear OS), des icônes, des couleurs, des contrôles pleine largeur, des interrupteurs, des curseurs et le thème du PC (accent, fond, rayon, densité), jusqu’à 32 contrôles ([docs/CUSTOM_CONTROLS.md](CUSTOM_CONTROLS.fr.md)). Chaque action se fait par appui long ; un curseur se déplace (croix directionnelle sur Android TV), puis s’envoie par un appui long sur **Set**. **Edit** sur l’écran déplace, restyle, retire, ajoute (depuis les appareils trouvés par le PC) ou régénère les contrôles ; chaque modification est vérifiée et enregistrée sur le PC. Le propriétaire peut désactiver l’édition pour chaque écran. Signalé comme capacité `controls_v3` (le PC la récupère au prochain statut signé, sans réappairage) ; les PC plus anciens continuent d’envoyer de simples boutons. Exécuté sur un Blackview BV9300 Pro ([preuve](evidence/companion-layout-v3-28nov.md)) ; Android TV et Wear OS pas encore exécutés sur du matériel réel. |

**Mot de réveil et autorisations.** Mettez à jour le téléphone et le PC avant d’activer « OK Bridge ».
Le téléphone envoie uniquement la transcription sous le type `wake` si le PC annonce `wake_transcripts`.
Comme avec le bouton micro, la cible doit autoriser `voice_orders`. Un ancien PC accepte toujours le
texte et les clips du bouton micro. La nouvelle application abandonne alors l’ordre de réveil et
suggère le bouton micro. Les anciennes applications envoient les ordres de réveil comme du texte
tapé. Même à jour, le PC ne peut pas les distinguer. Laissez le réveil désactivé sur ces applications.

**Mode autonome** (désactivé par défaut) : lorsque le PC ne pilote pas les lunettes depuis 20 s, le téléphone dessine lui-même
quelques écrans (horloge, messages, sport, réponses Oracle) avec les mêmes règles d’affichage que le PC, prend les appuis et les boutons,
et enregistre les sessions sport ; lorsque le PC revient, il reprend la main tout seul (événement `RESUMED`) et récupère les
sessions (opération de relais `get_sessions`).

Compilation : `python -m dev.build_companion_ai` (Android NDK 27, sources de llama.cpp et whisper.cpp sous `OB_AI_SRC`),
puis `python -m dev.build_companion` place la bibliothèque dans l’APK. Modèles : `openbridge companion ai push` (adb).
Sans la bibliothèque ou les modèles, tout le reste fonctionne et la page AI indique ce qui manque.

Mesuré sur un Blackview BV9300 Pro (MediaTek Helio G99, 12 Go, Android 13), les 26 et 27 novembre 2026 : pages, traductions et
page AI vérifiées à l’écran ; Qwen3.5-2B (4 bits) répond à des questions courtes en 3 à 8 s, chargement du modèle inclus. Le modèle de commandes
(Qwen3.5-0.8B, LoRA, 32 min sur une RTX 4060 Ti) obtient 93,5 % des phrases tenues à l’écart exactement justes et 96,2 % en
effet après les propres vérifications du téléphone, et ne prend jamais un ordre destiné à un autre appareil. Un modèle de cette
taille se trompe sur certains faits (il a répondu qu’une araignée a six pattes), c’est pourquoi Auto préfère le PC. Pas encore
testés sur du matériel réel : le miroir et le mode autonome avec les lunettes allumées, le GPS du téléphone et un vrai capteur sport en extérieur,
le mot-clé de réveil et l’Oracle visuel de bout en bout.
