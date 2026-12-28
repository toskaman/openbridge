> **Français** · [English](START_HERE.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Commencez ici (guide 5 minutes)

OpenBridge est un hub local open source (AGPL-3.0) qui découvre vos appareils sur le réseau local et en Bluetooth, crée à la volée les commandes manquantes sur l’écran de votre choix à partir d’une phrase, et vérifie chaque action par relecture avec annulation exacte des changements de réglage. Rien ne quitte votre machine par défaut, et des règles codées en dur refusent les actions dangereuses comme les serrures et les alarmes.

> 🇫🇷 **En français :** cette page est la traduction française du parcours de démarrage, et l’[index français de la documentation](README.fr.md) rassemble les pages traduites. L’anglais reste la langue canonique et par défaut ; les pages historiques et les preuves détaillées restent en anglais.

## Options d’installation les plus simples

| Option | Idéal pour | Comment démarrer |
|---|---|---|
| **Simulation navigateur** | Zéro installation (2 min) | Ouvrir [try.html](https://toskaman.github.io/openbridge/try.html) (simulation clairement indiquée, aucun appareil requis) |
| **Édition démo** (zip Windows / 1 commande / Docker) | Installation locale la plus rapide (modèles publics uniquement) | Télécharger le [zip Windows](https://github.com/toskaman/openbridge/releases/latest) (Python inclus), lancer l’installeur en une commande du [README](../README.fr.md#édition-démo-une-commande), ou exécuter `docker compose up -d` |
| **Édition complète** (depuis les sources) | Développeurs et toutes les capacités locales | Requiert **Python 3.12+** (bibliothèque standard uniquement à l’exécution) : `git clone https://github.com/toskaman/openbridge.git`, puis `python -m src.server` (ou double-cliquer sur `Start OpenBridge.cmd` sous Windows) |

## Vos 5 premières minutes

1. **Lancer la vérification hors ligne :** `python -m src.cli demo` — teste toute la boucle demande → accord → relecture → annulation sans aucun matériel.
2. **Ouvrir l’interface locale :** lancez `python -m src.server` (ou *OpenBridge* depuis le menu Démarrer) puis ouvrez `http://127.0.0.1:18765`.
3. **Exécuter `openbridge doctor` (ou `python -m src.cli doctor`) :** voyez ce qui est détecté sur votre machine et votre réseau.
4. **Connecter un premier vrai appareil :** appairez le Companion Android (téléphone, Android TV, Wear OS) ou reliez [Home Assistant](HOME_ASSISTANT.fr.md), puis validez votre première action et testez la relecture/annulation.

## Ce qui fonctionne aujourd’hui vs limites actuelles

- **Vérifié aujourd’hui (62 entrées dans [DEVICE_EVIDENCE.json](DEVICE_EVIDENCE.json) : 52 sur vrai matériel, 7 en VM invité complet, 3 sur émulateurs officiels) :** panneaux et voix Android TV, voix et boutons en direct Samsung Galaxy Watch7, Companion Android + relais BLE (Xiaomi/Blackview), aspirateur robot Tuya local, Freebox Delta (lecture seule), PC Windows (BridgeWindows v5 scellé), lunettes ENGO 3, Elecrow CrowPanel Advance 4.3, Heltec WiFi LoRa 32 V4 (badge vérifié) et API locale AirGradient ONE.
- **Limites actuelles (voir [KNOWN_LIMITATIONS.fr.md](KNOWN_LIMITATIONS.fr.md)) :** pas encore de contrôleur Matter natif (passer par Home Assistant), passerelle MQTT testée en bouclage uniquement (vrai broker en attente), configuration des routeurs en lecture seule par politique, les actions physiques ponctuelles ne sont pas annulables, et serrures/alarmes/firmware sont refusés par politique dure.

## Aller plus loin selon votre profil

| Vous êtes… | Vous voulez savoir… | Temps |
|---|---|---|
| 🧭 [**Un décideur**](#decision-makers) | Ce que fait OpenBridge, pourquoi c’est important pour vos produits, ce qu’implique un partenariat | 10 min |
| 🛠️ [**Un ingénieur**](#engineers) | Comment cela fonctionne à l’intérieur, comment un appareil est intégré, à quel point c’est sûr | 1 heure |
| 🧪 [**En assurance qualité ou en test**](#qa) | Ce qui a été testé, comment cela a été vérifié, comment refaire les tests vous-même | 30 min |

---

<a id="decision-makers"></a>

## 🧭 Décideurs

1. **Voyez-le fonctionner.** [Téléchargez-le pour Windows](https://github.com/toskaman/openbridge/releases/latest) (rien à installer), [essayez-le dans votre navigateur](https://toskaman.github.io/openbridge/try.html) (une simulation clairement identifiée, 2 minutes),
   puis regardez la [démo de 3 minutes sur de vrais appareils](https://youtu.be/TZaxCcRmrLQ).
2. **Comprenez ce qu’un partenaire y gagne.** [Programme partenaire](partners/README.fr.md) : de nouvelles fonctions sans nouveau firmware,
   l’interopérabilité, des tests et des mesures de performance, un émulateur de votre appareil, un rapport de compatibilité vérifié.
3. **Examinez les preuves.** [Étude de cas ENGO](partners/ENGO.fr.md) : ce qui a été livré avant même l’arrivée du matériel.
   [Compatibilité](https://toskaman.github.io/openbridge/compatibility.html) et
   [mesures de performance](https://toskaman.github.io/openbridge/benchmarks.html), résultats défavorables inclus.
4. **Vérifiez les conditions.** [Licence commerciale](LICENSING.fr.md#licence-commerciale) : votre code et
   vos données restent les vôtres, NDA sur demande. [Confidentialité](PRIVACY.fr.md) : rien ne quitte la machine par défaut.
   [Politique de sécurité](../.github/SECURITY.fr.md).
5. **Voyez où le projet va.** [Feuille de route](ROADMAP.fr.md) et [résumé des nouveautés](../CHANGELOG.fr.md). Ce qui ne fonctionne pas encore est
   aussi documenté : [limites connues](KNOWN_LIMITATIONS.fr.md).

Quelque chose à transmettre en interne : la [note de présentation partenaire d’une page (PDF)](../site/OpenBridge-Partner-Brief.pdf).
Contact : **[info@lepcpro.fr](mailto:info@lepcpro.fr?subject=OpenBridge)**.

---

<a id="engineers"></a>

## 🛠️ Ingénieurs

**Commencez par l’exécuter** (Windows, Linux ou macOS, Python 3.12+, bibliothèque standard uniquement à l’exécution) :

```sh
git clone https://github.com/toskaman/openbridge.git
cd openbridge
python -m src.cli demo        # offline demo, no devices required
python -m src.server          # local interface on http://127.0.0.1:18765
```

Lisez ensuite, dans cet ordre :

| Sujet | Document |
|---|---|
| La vue d’ensemble | [Architecture universelle des appareils](UNIVERSAL_DEVICE_ARCHITECTURE.fr.md) |
| Comment les appareils sont trouvés | [Protocoles de découverte](DISCOVERY_PROTOCOLS.fr.md) · [Bluetooth, local et distant](BLUETOOTH_LOCAL_AND_REMOTE.fr.md) · [Identité des appareils](DEVICE_IDENTITY_AND_DEDUPLICATION.fr.md) |
| Ce qu’un appareil peut faire | [Capacités des appareils](DEVICE_CAPABILITIES.fr.md) · [Schéma des capacités](DEVICE_CAPABILITY_SCHEMA.fr.md) |
| Ajouter un appareil | [Intégrez votre appareil](INTEGRATE_YOUR_DEVICE.fr.md) : `python -m src.cli partner new "Your Device"` · [Pont Home Assistant](HOME_ASSISTANT.fr.md) |
| Exemples d’intégration | [Adaptateur Android TV](ANDROID_TV_ADAPTER.fr.md) · [Freebox](FREEBOX_INTEGRATION.fr.md) · [Routeurs](ROUTER_ADAPTERS.fr.md) · [Compagnon Android](ANDROID_COMPANION.fr.md) |
| Une intégration partenaire complète | [Résumé du hub ENGO](partners/engo/README.fr.md) : protocole, opcodes, dispositions, émulateur ; [dossiers techniques complets](partners/engo/README.md) (anglais) |
| Sécurité | [Sécurité du relais](RELAY_SECURITY.fr.md) (appairage, signature, protection contre le rejeu) · [Transactions et annulation](TRANSACTION_AND_UNDO.fr.md) |
| IA | [Connectez votre propre IA ou API](AI_PROVIDERS.fr.md) · [Utilisation et évaluation des modèles](MODEL_USAGE_AND_EVALUATION.fr.md) |
| Usage quotidien | [Démarrage rapide](QUICKSTART.fr.md) · [Référence CLI](CLI_REFERENCE.fr.md) · [Déploiement sans interface](HEADLESS_DEPLOYMENT.fr.md) · [Plateformes](PLATFORMS.fr.md) · [Dépannage](TROUBLESHOOTING.fr.md) |

---

<a id="qa"></a>

## 🧪 Assurance qualité et test

| Question | Où chercher |
|---|---|
| Quels appareils ont été vérifiés, et comment ? | [guide de lecture de la matrice](HARDWARE_TEST_MATRIX_GUIDE.fr.md) et [matrice de tests matériels](HARDWARE_TEST_MATRIX.md), générée à partir du [registre de preuves](DEVICE_EVIDENCE.json), ou la [page Compatibilité](https://toskaman.github.io/openbridge/compatibility.html) filtrable |
| Qu’est-ce qui compte comme preuve ? | Le matériel réel, les machines virtuelles et les émulateurs sont étiquetés séparément ; chaque exécution nomme son contrôle indépendant. Les résultats émulés ne comptent jamais comme preuve matérielle. |
| Mesures de performance et leur méthode | [État des mesures](benchmark/STATUS.md) · [Référence d’endurance](benchmark/F90_ENDURANCE_BASELINE.md) · [Évaluation sur 1 000 tours](benchmark/EVAL_1000_RULES_BASELINE.md) · [Manifeste de réexécution](benchmark/RERUN_MANIFEST.md) · [Graphiques](https://toskaman.github.io/openbridge/benchmarks.html) |
| Preuves de version | [Preuves de version](archive/RELEASE_EVIDENCE.md) · [Rapport de stress](internal/STRESS_14_REPORT.md) |
| Ce qui ne fonctionne pas encore | [Limites connues](KNOWN_LIMITATIONS.fr.md) |

Réexécutez tout vous-même, sans matériel (les tests nécessitent `PyYAML>=6`, ainsi que `tzdata` sous Windows) :

```sh
python -m unittest discover -s tests   # 2,400+ tests
python -m src.cli demo                 # offline end-to-end check
python -m src.cli test smoke           # fast smoke test
```

La même suite tourne en CI sous Linux, Windows et macOS à chaque changement.
