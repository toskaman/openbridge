> **Français** · [English](AIR_QUALITY.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Alertes de qualité de l'air, dites à voix haute (AirGradient ONE)

OpenBridge lit l'AirGradient ONE sur votre propre réseau et dit une phrase quand l'air n'est pas sain. La voix
est jouée sur le PC par le processus OpenBridge lui-même, avec un petit lecteur local : les alertes continuent
quand la page est fermée. Le moniteur est seulement lu, jamais modifié : pas de LED, pas de réglage, pas de firmware.

## Seuils

| Mesure | Niveau | Ce que dit la voix |
| :--- | :--- | :--- |
| PM2.5 **au-dessus de 500 µg/m³** | alerte | Que quelqu'un vape ou fume, et qu'il faut aérer. |
| CO2 **au-dessus de 1500 ppm** | alerte | Qu'il y a beaucoup de CO2 et pas assez d'air neuf, et qu'il faut aérer. |
| CO2 **à partir de 1800 ppm** | danger | Que c'est dangereux, qu'il faut tout ouvrir tout de suite, et que des maux de tête et des confusions sont possibles. |

Les phrases exactes ont un seul propriétaire : `src/airquality.py`. `GET /api/airquality` renvoie les trois phrases
d'exemple dans `examples`, et la page construit son tableau à partir de cette réponse. Ce guide les décrit en mots
au lieu de les copier, donc la page, la voix, le téléphone et les tests ne peuvent pas diverger.

Les nombres d'une phrase sont les valeurs mesurées. Une alerte qui dure est redite au plus une fois toutes les
cinq minutes, donc elle ne se répète pas à chaque lecture ; l'alerte s'arrête 5 % sous son seuil, donc une valeur
posée sur la limite ne se répète pas.

## Demander avec ses mots

La même page a un champ **Demander à propos de l'air**. Tapez une question, ou appuyez sur un des quatre exemples.
La réponse dit si l'air est **bon**, **moyen** ou **mauvais** et quoi faire. Elle ne donne pas de mesure : seule une
question qui demande explicitement les seuils donne des chiffres.

| Vous demandez (français ou anglais) | Ce que vous obtenez |
| :--- | :--- |
| Quelle est la qualité de l'air ? · How is the air? | Le niveau, la cause et l'action. |
| Y a-t-il des particules ? · Are there particles? | Oui ou non, puis quoi faire. |
| Quelqu'un fume ? · Is there smoke? | La réponse particules, avec la cause fumée ou vapotage. |
| Y a-t-il trop de CO2 ? · Is there too much CO2? | Oui ou non, avec la phrase de danger quand elle s'applique. |
| Ça sent le renfermé ? · Is the room stuffy? | Le niveau mesuré et le conseil d'aérer ; le capteur ne mesure pas les odeurs ni le confort de la pièce. |
| Ça sent le gaz ? · I smell gas? | Une consigne de sécurité : sortez, ne touchez pas aux interrupteurs ni aux flammes, appelez les secours depuis dehors ; le capteur ne mesure pas le gaz. |
| Faut-il aérer ? · Should I open the windows? | L'action pour le niveau actuel. |
| Pourquoi l'air est mauvais ? · Why is the air bad? | La cause, sans chiffre. |
| Mon bébé peut rester ? · Is it safe for my baby? | Une réponse prudente pour une personne fragile. |
| Quel capteur ? · Which sensor? | L'AirGradient ONE, lu sur votre propre réseau. |
| Quels sont les seuils ? · What are the limits? | Les trois seuils (les seuls chiffres de mesure). |

Les accents, la ponctuation, les apostrophes manquantes et l'ordre des mots ne comptent pas. Les synonymes sont
acceptés (*particules*, *poussière*, *fumée*, *vapote* ; *CO2*, *dioxyde de carbone* ; *aérer*, *ouvrir*, *fenêtre*, *confiné*, *manque d'air*, *damp*, *needs air*).
La langue est détectée dans la question, donc une question en anglais reçoit une réponse en anglais même sur une page
française. La compréhension est locale et déterministe : aucun modèle à télécharger, aucun appel à un cloud.
**100 formulations**, listées une seule fois dans `src/airquality_phrases.py`, sont vérifiées dans
`tests/unit/test_airquality_qa.py` et posées par le banc en direct.

Si la voix et les annonces automatiques sont actives, la réponse est dite avec la même voix Piper ; **Écouter**
la redit. Quand le moniteur ne peut pas être lu, la réponse dit qu'elle ne voit pas le capteur au lieu d'affirmer
que l'air est bon.

## Tester sur le PC

1. Lancer OpenBridge : `python -m src.cli serve`, puis ouvrir <http://127.0.0.1:18765>.
2. Ouvrir **Air quality** dans la barre latérale. La page montre le dernier PM2.5, le CO2, l'heure du relevé et
   l'adresse du moniteur. Laisser l'adresse vide pour le trouver par mDNS (`_airgradient._tcp`), ou taper son IP
   puis Enregistrer.
3. La voix du PC est active par défaut à 80 %. Utilisez **Speak the air quality alerts** pour la couper ou la
   rallumer, et le curseur pour le volume. Le processus OpenBridge parle sur ce PC, pas l'onglet du navigateur :
   vous pouvez fermer la page et les alertes continuent. La voix du PC suit
   la langue de l'interface (FR / EN en haut), et le PC retient la dernière langue pour les alertes quand la page
   est fermée ; il n'y a pas de deuxième réglage de langue pour la voix. Le bouton **Couper la voix** en haut de la
   page coupe la voix à tout moment et arrête la phrase en cours ; appuyez de nouveau dessus pour la rallumer. Tant
   que la voix est active, le même bouton est dans la barre du haut, donc une alerte peut être coupée depuis
   n'importe quelle page. Un seul processus OpenBridge parle sur un PC : un second serveur indique qu'un autre
   processus a la voix au lieu de parler par-dessus, chaque serveur relit les réglages enregistrés avant la
   phrase suivante, et un serveur coupé dans la page libère le haut-parleur pour qu'un autre puisse le prendre.
   Le fichier de réglages a son propre verrou : une coupure et un changement de volume envoyés à deux serveurs en
   même temps ne peuvent pas s'effacer. La ligne d'état nomme le moteur : **Piper**, une voix neuronale locale, ou
   **voix Windows** seulement en secours quand Piper n'est pas disponible.
4. Appuyer sur **Test PM2.5**, **Test CO2 1500** ou **Test CO2 1800**. Chaque bouton joue la phrase exacte avec
   des valeurs d'exemple fixes, par le lecteur du PC. Le test est marqué TEST : il ne remplace jamais le relevé
   réel et ne touche pas l'appareil. La voix commence par le mot « Test », et les valeurs sont les mêmes
   échantillons fixes que le tableau de la page : un chiffre de test ne peut pas être pris pour une mesure.
5. Dans **Demander à propos de l'air**, taper une question comme `Quelle est la qualité de l'air ?` ou appuyer
   sur un exemple. La réponse s'affiche en mots, sans chiffres, et est dite si la voix et les annonces automatiques
   sont actives ; **Écouter** la redit.
6. Fermez la page quand vous voulez. Les alertes sont toujours dites par le processus OpenBridge tant qu'il
   tourne, sans navigateur ouvert ; le téléphone parle aussi tant que le Companion tourne.

Pour un contrôle de bout en bout, lancer `python scripts/verify/airquality_ask_bench.py --port 18765` pendant
qu'OpenBridge tourne. Le [banc](../scripts/verify/airquality_ask_bench.py) pose les mêmes 100 questions que le test
unitaire, par l'API locale, en français et en anglais, et affiche pour chacune l'intention, la langue, le niveau et
la réponse. Les deux lisent une seule liste, `src/airquality_phrases.py`, donc les deux corpus ne peuvent plus
diverger. Il échoue quand une réponse n'a pas l'intention attendue ou n'est pas dans la langue de la question,
montre un chiffre que la question ne demandait pas, ou n'a aucun relevé derrière elle (moniteur hors ligne ou relevé
trop ancien) ; il sort en code 2 quand OpenBridge est injoignable. Il lit seulement : rien n'est écrit sur le
moniteur.

## Voix

Le PC utilise **Piper**, un petit modèle neuronal qui tourne sur le processeur, avec une voix par langue :
`fr_FR-siwis-medium` (61 Mo) et `en_US-amy-medium` (63 Mo). Elles sont dans
`%LOCALAPPDATA%/OpenBridge/tts/voices` (Linux : `~/.local/share/OpenBridge/tts/voices`). La voix anglaise
s'installe depuis la page avec un bouton ; rien n'est téléchargé sans cet appui.

Le lecteur du PC utilise l'enceinte du PC, pas le navigateur : Windows joue avec `winsound`, macOS avec `afplay`,
Linux avec `paplay`, `aplay` ou `ffplay`. Si aucune sortie n'est trouvée, la page le dit et les alertes du téléphone
continuent. Le volume est un volume logiciel sur le WAV généré, pas le mixeur du système.

Le PC parle dans la langue de l'interface : changez FR / EN dans la barre du haut. Le dernier choix est enregistré
sur le PC (`voice.json`), donc une alerte avec la page fermée utilise la même langue. Le téléphone appairé garde sa
propre langue, indépendamment du PC. Si Piper n'est pas installé, la voix Windows (SAPI : Hortense en français,
Zira en anglais) dit la phrase. L'audio généré est mis en cache dans `%LOCALAPPDATA%/OpenBridge/tts/cache`, donc une
phrase répétée démarre tout de suite. Aucun service de voix n'est appelé : la synthèse se fait sur ce PC.

## Sur Android

Le Companion appairé dit la phrase que le PC envoie, par le canal signé du relais (opération `say`). Sa carte
**Réglages → Voix de la qualité de l'air** contient l'interrupteur, le volume et la langue (Auto, Français,
English), plus un bouton de test. Le téléphone utilise le moteur vocal Android déjà installé : rien à télécharger.
Nécessite le Companion **0.38.0** ou plus récent ; un Companion plus ancien répond `unknown op` et le PC garde sa
propre voix.

## API

| Route | Rôle |
| :--- | :--- |
| `GET /api/airquality` | Dernier relevé, alertes, exemples de seuils, réglages et état des voix. |
| `POST /api/airquality/read` | Lire le moniteur maintenant (bloquant, limité à 5 s). |
| `POST /api/airquality/settings` | `host`, `enabled`, `poll_s`, `repeat_s` (300 à 3600 s), `phone_alerts`. |
| `POST /api/airquality/test` | `scenario: pm25 \| co2 \| co2_danger` : phrase d'exemple fixe, `simulated: true`. |
| `POST /api/airquality/ask` | `text` (1 à 300 caractères), indication de langue facultative : intention, réponse en mots et forme parlée. |
| `GET /api/voice` | Lecteur du PC : marche/arrêt, alertes automatiques, volume, langue, sortie audio, dernière phrase. |
| `POST /api/voice/settings` | `enabled`, `auto`, `volume` (0 à 100), `lang: fr \| en` : enregistrés sur le PC. |
| `POST /api/voice/say` | `text` et `lang` : le lecteur du PC dit la phrase maintenant (test, réponse, confirmation). |
| `POST /api/voice/stop` | Arrête la phrase en cours et vide la file d'attente (le bouton couper). |
| `POST /api/tts` | `text` et `lang` : renvoie un fichier WAV (`audio/wav`) de la voix locale. |
| `GET /api/tts/status` | Voix installées, moteur par langue, taille du cache. |
| `POST /api/tts/install` | `lang: fr \| en` : télécharge cette voix Piper (appui explicite du propriétaire). La voix de la langue configurée s'installe aussi toute seule au démarrage (langue détectée depuis le PC, avec réessais) : un PC neuf parle sa propre langue sans rien à cliquer. |

Chaque POST exige le jeton CSRF de la page et l'origine exacte. Les réglages et les relevés restent sur ce PC.

## Limites

- Un seul moniteur par instance d'OpenBridge.
- OpenBridge doit tourner sur le PC, avec une sortie audio ; la page du navigateur peut être fermée. Le téléphone
  parle tant que le Companion tourne.
- Piper est clair et léger, pas une voix de studio. Le curseur est un volume logiciel sur la phrase générée,
  pas le mixeur du système.
- Il n'y a pas encore de journal longue durée : la page affiche le dernier relevé.
