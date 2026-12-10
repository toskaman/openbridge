> **Français** · [English](AIR_QUALITY.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Alertes de qualité de l'air, dites à voix haute (AirGradient ONE)

OpenBridge lit l'AirGradient ONE sur votre propre réseau et dit une phrase quand l'air n'est pas sain. Le moniteur
est seulement lu, jamais modifié : pas de LED, pas de réglage, pas de firmware.

## Seuils

| Mesure | Niveau | Français (dit) | Anglais (dit) |
| :--- | :--- | :--- | :--- |
| PM2.5 **au-dessus de 500 µg/m³** | alerte | Quelqu'un vape ou fume. Les particules fines atteignent 721 microgrammes par mètre cube, au-dessus du seuil de 500. Il faut aérer. | Someone is vaping or smoking. Fine particles reached 721 micrograms per cubic metre, above the limit of 500. Open the windows. |
| CO2 **au-dessus de 1500 ppm** | alerte | Beaucoup de CO2 dans la pièce et pas assez d'aération. Le CO2 atteint 1683 parties par million, au-dessus du seuil de 1500. Il faut aérer. | There is a lot of CO2 in the room and not enough fresh air. Carbon dioxide reached 1683 parts per million, above the limit of 1500. Open the windows. |
| CO2 **à partir de 1800 ppm** | danger | C'est dangereux. Il y a beaucoup trop de CO2 dans la pièce. Le CO2 atteint 1925 parties par million. Ouvrez tout de suite. Des maux de tête et des confusions peuvent survenir. | This is dangerous. There is far too much CO2 in the room. Carbon dioxide reached 1925 parts per million. Open everything right now. Headaches and confusion can follow. |

Les nombres d'une phrase sont les valeurs mesurées. Le délai par défaut entre deux phrases pour la même alerte est
d'une minute ; l'alerte s'arrête 5 % sous son seuil, donc une valeur posée sur la limite ne se répète pas.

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
| Faut-il aérer ? · Should I open the windows? | L'action pour le niveau actuel. |
| Pourquoi l'air est mauvais ? · Why is the air bad? | La cause, sans chiffre. |
| Mon bébé peut rester ? · Is it safe for my baby? | Une réponse prudente pour une personne fragile. |
| Quel capteur ? · Which sensor? | L'AirGradient ONE, lu sur votre propre réseau. |
| Quels sont les seuils ? · What are the limits? | Les trois seuils (seule réponse avec des chiffres). |

Les accents, la ponctuation, les apostrophes manquantes et l'ordre des mots ne comptent pas. Les synonymes sont
acceptés (*particules*, *poussière*, *fumée*, *vapote* ; *CO2*, *dioxyde de carbone* ; *aérer*, *ouvrir*, *fenêtre*).
La langue est détectée dans la question, donc une question en anglais reçoit une réponse en anglais même sur une page
française. La compréhension est locale et déterministe : aucun modèle à télécharger, aucun appel à un cloud.
**62 formulations** sont vérifiées dans `tests/unit/test_airquality_qa.py`.

Si la voix est active, la réponse est dite avec la même voix Piper. Quand le moniteur ne peut pas être lu, la réponse
dit qu'elle ne voit pas le capteur au lieu d'affirmer que l'air est bon.

## Tester sur le PC

1. Lancer OpenBridge : `python -m src.cli serve`, puis ouvrir <http://127.0.0.1:18765>.
2. Ouvrir **Air quality** dans la barre latérale. La page montre le dernier PM2.5, le CO2, l'heure du relevé et
   l'adresse du moniteur. Laisser l'adresse vide pour le trouver par mDNS (`_airgradient._tcp`), ou taper son IP
   puis Enregistrer.
3. Activer **Speak the air quality alerts**, régler le volume avec le curseur, choisir **Français** ou **English**.
4. Appuyer sur **Test PM2.5**, **Test CO2 1 500** ou **Test CO2 1 800**. Chaque bouton joue la phrase exacte avec
   des valeurs d'exemple fixes. Le test est marqué TEST : il ne remplace jamais le relevé réel et ne touche pas
   l'appareil.
5. Dans **Demander à propos de l'air**, taper une question comme `Quelle est la qualité de l'air ?` ou appuyer
   sur un exemple. La réponse s'affiche en mots, sans chiffres, et est dite si la voix est active.
6. Laisser la page ouverte. Les alertes sont dites tant qu'OpenBridge tourne, quelle que soit la page affichée.

Pour un contrôle de bout en bout, lancer `python scripts/verify/airquality_ask_bench.py --port 18765` pendant
qu'OpenBridge tourne. Le [banc](../scripts/verify/airquality_ask_bench.py) pose 24 questions par l'API locale, en
français et en anglais, et affiche pour chacune l'intention, la langue, le niveau et la réponse. Il échoue quand
une réponse n'est pas dans la langue de la question, montre un chiffre que la question ne demandait pas, ou n'a
aucun relevé derrière elle (moniteur hors ligne ou relevé trop ancien) ; il sort en code 2 quand OpenBridge est
injoignable. Il lit seulement : rien n'est écrit sur le moniteur.

## Voix

Le PC utilise **Piper**, un petit modèle neuronal qui tourne sur le processeur, avec une voix par langue :
`fr_FR-siwis-medium` (61 Mo) et `en_US-amy-medium` (63 Mo). Elles sont dans
`%LOCALAPPDATA%/OpenBridge/tts/voices` (Linux : `~/.local/share/OpenBridge/tts/voices`). La voix anglaise
s'installe depuis la page avec un bouton ; rien n'est téléchargé sans cet appui.

Si Piper n'est pas installé, la voix Windows (SAPI : Hortense en français, Zira en anglais) dit la phrase, et la
voix du navigateur est le dernier recours. L'audio généré est mis en cache dans
`%LOCALAPPDATA%/OpenBridge/tts/cache`, donc une phrase répétée démarre tout de suite. Aucun service de voix n'est
appelé : la synthèse se fait sur ce PC.

## Sur Android

Le Companion appairé dit la phrase que le PC envoie, par le canal signé du relais (opération `say`). Sa carte
**Réglages → Voix de la qualité de l'air** contient l'interrupteur, le volume et la langue (Auto, Français,
English), plus un bouton de test. Le téléphone utilise le moteur vocal Android déjà installé : rien à télécharger.
Nécessite le Companion **0.38.0** ou plus récent ; un Companion plus ancien répond `unknown op` et le PC garde sa
propre voix.

## API

| Route | Rôle |
| :--- | :--- |
| `GET /api/airquality` | Dernier relevé, alertes, réglages et état des voix. |
| `POST /api/airquality/read` | Lire le moniteur maintenant (bloquant, limité à 5 s). |
| `POST /api/airquality/settings` | `host`, `enabled`, `poll_s`, `repeat_s`, `lang`, `phone_alerts`. |
| `POST /api/airquality/test` | `scenario: pm25 \| co2 \| co2_danger` : phrase d'exemple fixe, `simulated: true`. |
| `POST /api/airquality/ask` | `text` (1 à 300 caractères), `lang` facultatif : intention, réponse en mots, forme parlée et exemples. |
| `POST /api/tts` | `text` et `lang` : renvoie un fichier WAV (`audio/wav`) de la voix locale. |
| `GET /api/tts/status` | Voix installées, moteur par langue, taille du cache. |
| `POST /api/tts/install` | `lang: fr \| en` : télécharge cette voix Piper (appui explicite du propriétaire). |

Chaque POST exige le jeton CSRF de la page et l'origine exacte. Les réglages et les relevés restent sur ce PC.

## Limites

- Un seul moniteur par instance d'OpenBridge.
- La page du PC doit être ouverte pour que ce PC parle ; le téléphone parle tant que le Companion tourne.
- Piper est clair et léger, pas une voix de studio. Le curseur ne change que la voix des alertes, pas le mixeur
  Windows.
- Il n'y a pas encore de journal longue durée : la page affiche le dernier relevé.
