> **Français** · [English](TUYA_LOCAL.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Aspirateur robot Tuya local : profil DP et modèles inconnus

OpenBridge joint un aspirateur robot Tuya lié au propriétaire sur le réseau
local avec `tinytuya==1.21.2`. L’adaptateur est
[`src/adapters/tuya_local.py`](../src/adapters/tuya_local.py). Ce n’est pas une
intégration Tuya Cloud générique et il ne prend pas en charge tous les robots
Tuya.

Cette page documente le profil actuel des points de données (DP), une méthode
sûre pour capturer un dump `status()`, les étapes pour ajouter un nouveau
modèle et les limites de compatibilité. Le code source et les tests restent la
source de vérité ; cette page décrit le profil actuel. Pour une clé locale
refusée, voir [Dépannage](TROUBLESHOOTING.fr.md). Pour les limites plus générales
des appareils, voir [Limites connues](KNOWN_LIMITATIONS.fr.md).

## Démarrage rapide débutant : douilles et prises Wi-Fi (100 % local)

Vous débutez avec des douilles ou prises Wi-Fi Tuya / Livoo (par exemple
**Livoo TEA232**) ? Vous n’avez besoin d’**aucun compte développeur Tuya IoT
Cloud**, vous n’avez aucune clé à copier-coller, et tout le parcours se fait
dans l’interface navigateur.

1. **Appairez sur votre téléphone :** installez **Smart Life** ou **Tuya Smart**
   (n’utilisez pas « Livoo Connect »), connectez votre téléphone en **Wi-Fi
   2,4 GHz**, puis ajoutez votre douille ou prise dans l’application.
2. **Récupérez votre Code utilisateur :** dans Smart Life / Tuya Smart, ouvrez
   **Moi → Paramètres → Compte et sécurité → Code utilisateur** (*Me → Settings
   → Account and Security → User Code*) et notez ce code (ne le partagez jamais
   publiquement).
3. **Lancez OpenBridge en 1 clic :** double-cliquez sur `Start OpenBridge.cmd`
   (ou ouvrez **OpenBridge** depuis le menu Démarrer ; depuis un clone source
   Windows, exécutez `.\scripts\run\run.ps1`). OpenBridge vérifie si
   `http://127.0.0.1:18765` tourne déjà et ouvre automatiquement votre
   navigateur.
4. **Liez dans l’interface (assistant QR SVG natif) :** cliquez sur
   **Connecter un appareil → Prise connectée / douille d’ampoule (Tuya)**,
   saisissez votre Code utilisateur, puis scannez le QR code SVG natif affiché
   dans le navigateur avec **Moi → Scanner QR** (*Me → QR scanner*, icône en
   haut à droite) dans Smart Life / Tuya Smart. OpenBridge enregistre
   automatiquement la liaison locale hors du dépôt : zéro compte développeur
   Tuya IoT Cloud, zéro clé à copier-coller et aucune dépendance `qrcode[pil]`
   requise.
5. **Astuce cruciale en cas d’erreur `901` ou `10054` :** **fermez complètement
   l’application Smart Life / Tuya Smart** sur votre téléphone (forcer la
   fermeture). Vérifié sur matériel réel le 2026-12-20 avec 2 douilles Livoo
   Wi-Fi (protocole `v3.1`, DP `1`) : un module Tuya `v3.1` n’accepte qu’**une
   seule** connexion TCP locale sur le port `6668` à la fois ; laisser l’app
   mobile ouverte bloque OpenBridge.
6. **Pilotez en 100 % local (et autres connecteurs UI) :** une fois liés, vos
   appareils sont pilotés directement depuis l’interface sur votre réseau local
   via OpenBridge et `openbridge-intent:latest`, sans passer par le cloud.
   Depuis le même panneau **Connecter un appareil**, vous pouvez aussi lancer la
   sonde locale **Home Assistant / Zigbee2MQTT** ou basculer l’interrupteur
   **Pont Windows** sans aucune commande CLI.

> **Confidentialité :** ne publiez, ne copiez et ne partagez jamais votre
> `local_key`, votre `access_token`, votre vrai `<USER_CODE>`, un secret client
> ou une adresse MAC complète dans un journal, une capture ou un ticket.

### Avancé / CLI

Vous préférez le terminal ou un clone depuis les sources ?

1. **Installez les paquets Tuya facultatifs épinglés** (désactivés par défaut —
   zéro téléchargement automatique) :

   ~~~sh
   .\scripts\setup\setup.ps1 -WithTuya
   # ou via pip :
   pip install -e ".[tuya]"
   ~~~

   Ceci installe les versions épinglées `tinytuya==1.21.2` et
   `tuya-device-sharing-sdk==0.2.15` (sans `qrcode[pil]`).
2. **Lancez l’assistant QR en CLI et pilotez depuis le terminal :**

   ~~~sh
   python -m dev.tuya_link --qr-login <USER_CODE>
   openbridge ask "Éteins Lumière Salon"
   openbridge ask "Allume les deux lumières"
   ~~~

3. **Dossier de données (`OPENBRIDGE_DATA_DIR` / `systemprofile`) :** les liens
   propriétaire (`tuya.json`) sont enregistrés hors du dépôt dans
   `%LOCALAPPDATA%\OpenBridge` par défaut (modifiable via
   `OPENBRIDGE_DATA_DIR`). Ne lancez pas `dev.tuya_link` ni le serveur sous le
   compte Windows `SYSTEM` (qui pointe vers
   `C:\Windows\System32\config\systemprofile`), ou définissez explicitement
   `OPENBRIDGE_DATA_DIR` afin que l’interface et le CLI lisent le même fichier
   de liaison.

## Ce qu’est un DP

Un DP est un point de données numéroté dans l’état d’un appareil. Le numéro de
DP et le type de valeur viennent du firmware de l’appareil. Ce n’est pas un
standard Tuya global : le DP 14 peut désigner l’aspiration sur un robot et autre
chose sur un autre modèle. Ne mappez jamais un DP d’après son seul numéro.

L’adaptateur utilise `device_id`, `ip`, `local_key` et `version` du fichier de
liaison du propriétaire. Un lien `schema: 2` contient aussi un identifiant
`profile` obligatoire, et l’adaptateur sélectionne ce profil. Il ne découvre ni
modèle ni identifiant produit. Le fichier de liaison peut aussi contenir une
chaîne `source`, mais l’adaptateur l’ignore.

Les anciens liens sans `schema` utilisent `tuya-vacuum-v1`. Un lien `schema: 2`
dont le profil est absent, inconnu ou incomplet est refusé avant tout appel à
l’appareil. Un réglage ou une commande absent du profil choisi est aussi refusé.

## Profil DP actuel

Le profil fourni est `tuya-vacuum-v1` ; un lien `schema: 2` peut le choisir par
son identifiant.

`facts()` renvoie uniquement les DP que le robot déclare. Un DP absent est omis
du résultat ; ce n’est pas une erreur de lecture. Les unités ci-dessous sont
celles qu’OpenBridge associe aux valeurs.

### Points de données renvoyés par `facts()`

| DP | Champ | Unité | Remarques |
|---:|---|---|---|
| 5 | `vacuum_status` | — | État du robot sous forme de chaîne, par exemple `charging`, `charge_done` ou `cleaning` |
| 6 | `battery_level` | `%` | Niveau de batterie |
| 7 | `main_brush_life` | `%` | Durée de vie de la brosse principale |
| 8 | `side_brush_life` | `%` | Durée de vie de la brosse latérale |
| 9 | `filter_life` | `%` | Durée de vie du filtre |
| 14 | `suction` | — | Niveau d’aspiration ; aussi un réglage réversible |
| 16 | `clean_time_min` | `min` | Durée de nettoyage |
| 17 | `clean_area_m2` | `m²` | Surface nettoyée |
| 18 | `fault_code` | — | Code de défaut numérique ; OpenBridge ne traduit pas sa signification |
| 20 | `water_level` | — | Niveau d’eau ; aussi une commande typée |
| 24 | `work_mode` | — | Mode de travail ; aussi une commande typée |
| 104 | `volume` | — | Niveau de volume ; aussi un réglage réversible |

Le profil ne suppose pas que chaque DP listé existe sur chaque modèle. Par
exemple, un robot sans réservoir d’eau peut omettre le DP 20.

### Réglages réversibles

Seuls deux réglages ont un chemin d’annulation exacte :

| Réglage | DP | Valeurs autorisées | Comportement |
|---|---:|---|---|
| `suction` | 14 | `gentle`, `normal`, `strong` | Lit l’ancienne valeur, écrit, attend 1 s, relit et signale `verified` |
| `volume` | 104 | `vol_mute`, `vol_normal`, `vol_max` | Lit l’ancienne valeur, écrit, attend 1 s, relit et signale `verified` |

Un réglage est refusé avant toute écriture s’il n’est pas dans la liste
autorisée, si sa valeur est invalide, si une restauration est déjà en attente,
si le robot est occupé ou si l’ancien DP manque. Les états occupés sont
`smart_clean`, `cleaning`, `mop_clean`, `wall_clean`, `spot_clean` et
`goto_charge`.

Une seule restauration peut être en attente par réglage. Un second changement
est refusé jusqu’à l’annulation du premier. L’annulation relit la valeur
actuelle avant d’envoyer une écriture. Si la relecture ne correspond pas, la
restauration reste en attente et le runtime signale `RESTORE_NOT_EXACT`.
L’annulation exacte n’est pas une annulation physique : elle restaure l’ancienne
valeur du DP, et la valeur en attente ne survit pas au redémarrage du processus.

### Commandes typées

Les clients n’envoient jamais de numéros de DP bruts. Ces commandes typées sont
la seule surface de commande :

| Commande | DP | Valeur autorisée | Relecture et effet |
|---|---:|---|---|
| `start` | 2 | `true` | Vérifiée si le DP 2 vaut `true` ou si l’état est occupé |
| `pause` | 2 | `false` | Vérifiée si l’état est `paused` ou `standby` |
| `mode` | 3 | `smart`, `wall_follow`, `spiral`, `bow`, `partial_bow`, `mop`, `random`, `chargego` | Vérifiée seulement si l’appareil renvoie la même valeur de DP |
| `dock` | 3 | `chargego` | Vérifiée si l’état est `goto_charge`, `charging` ou `charge_done` |
| `move` | 4 | `forward`, `backward`, `turn_left`, `turn_right`, `stop` | Momentanée ; une direction envoie un `stop` automatique après 3 s au maximum |
| `seek` | 101 | `true` | Momentanée ; non vérifiée |
| `empty_dust` | 102 | `true` | Momentanée ; non vérifiée |
| `reset_side_brush` | 11 | `true` | Momentanée ; non vérifiée |
| `reset_main_brush` | 12 | `true` | Momentanée ; non vérifiée |
| `reset_filter` | 13 | `true` | Momentanée ; non vérifiée |
| `water_level` | 20 | `closed`, `low`, `middle`, `high` | Vérifiée seulement si l’appareil renvoie la même valeur de DP |
| `work_mode` | 24 | `both_work`, `only_sweep`, `only_mop` | Vérifiée seulement si l’appareil renvoie la même valeur de DP |

L’adaptateur lit l’état avant chaque commande. Toutes les commandes typées sont
irréversibles et renvoient `reversible: false`. L’exécuteur OpenBridge exige le
consentement du propriétaire pour `tuya_command` ; l’aide bas niveau
`command()` ne vérifie pas le consentement, donc utilisez-la uniquement via le
runtime pour une action du propriétaire.

`move` est limité à `MAX_MOVE_S` (3 s), même si l’appelant demande un
déplacement plus long. Une relecture absente ou indisponible est signalée comme
non vérifiée, jamais comme une action physique réussie.

### Ce que le profil ne couvre pas

- Il ne découvre ni modèle ni identifiant produit. Le lien doit nommer un
  profil.
- Il fournit un seul profil, `tuya-vacuum-v1` ; il ne fournit pas de carte
  séparée pour un autre modèle.
- Il ne prend pas en charge les appareils Tuya génériques, le contrôle Cloud,
  les écritures de DP brutes ou les DP inconnus.
- `facts()` masque les DP hors du `read` du profil choisi ; un DP inconnu n’est
  visible que dans un dump `status()` brut.
- Il couvre uniquement la catégorie `vacuum`.

## Compatibilité et preuves

La dépendance facultative est épinglée à `tinytuya==1.21.2`. `dev.tuya_link`
écrit une `version` de protocole, par défaut `3.4`. La page de dépannage
mentionne aussi `3.3` et `3.5`, mais ces versions ne sont pas prouvées par les
tests actuels du profil.

| Opération | Statut et preuve |
|---|---|
| Lire les faits listés | Matériel réel : état, batterie, durée de vie des brosses et du filtre, aspiration, durée, surface, défaut, niveau d’eau, mode de travail et volume. Voir le [reçu matériel](evidence/receipts/tuya-hardware-receipt.json) et le [registre de preuves](DEVICE_EVIDENCE.json). |
| Changer l’aspiration et la restaurer exactement | Matériel réel : changement d’aspiration et annulation exacte sur le même robot, dans le reçu. |
| Envoyer `seek` | Une commande a été envoyée sur matériel réel ; elle est enregistrée comme `EXECUTED_UNVERIFIED`, pas comme un bip prouvé. |
| Démarrer, mettre en pause et amarrer | Mention du README ; le [dossier de forensique vidéo](evidence/02nov-vacuum-forensics.md) prouve l’envoi depuis l’interface et la présence de l’appareil pour le démarrage et l’amarrage, mais pas le déplacement ni l’arrivée à la base, et il ne couvre pas la pause. |
| Mode, niveau d’eau, mode de travail et réinitialisations | Testés unitairement uniquement ; non envoyés au matériel. Le [registre de preuves](DEVICE_EVIDENCE.json) enregistre cette limite. |
| Tout autre modèle | Non prouvé. |

Le registre de preuves ne contient ni marque ni nom de modèle, et le fichier de
liaison n’en stocke pas. Les tests de
[`tests/fabric/test_tuya_local.py`](../tests/fabric/test_tuya_local.py) sont
étiquetés `SIMULATED_VERIFIED` : ils utilisent de faux appareils et aucun vrai
robot ne tourne en CI. Ne les traitez pas comme une preuve matérielle.

Les principales limites de compatibilité sont :

- Les numéros de DP, les types de valeur et les valeurs d’énumération peuvent
  varier selon le modèle et le firmware.
- Un modèle avec une carte de DP différente n’est pas pris en charge
  automatiquement.
- Une version de protocole ou une clé locale incorrecte échoue avant une
  lecture utile ; voir [Dépannage](TROUBLESHOOTING.fr.md).
- L’adaptateur exige un appareil joignable sur le réseau local et une clé liée
  au propriétaire. Il n’extrait jamais de clé depuis l’application, un cache ou
  le trafic réseau.
- Les DP absents sont ignorés en lecture, mais ils bloquent les réglages
  réversibles. Une commande typée ne vérifie pas que son DP existe avant de
  l’envoyer.
- L’annulation exacte n’existe que pour deux réglages, elle est limitée à une
  session et à un emplacement, et ce n’est pas une annulation physique.
- Une commande peut être envoyée sans être confirmée. Le résultat est alors non
  vérifié.

## Capturer un dump `status()` sans exposer la clé

Prérequis :

1. Installez la dépendance facultative : `pip install -e ".[tuya]"`
   (ou installez `tinytuya==1.21.2`).
2. Liez d’abord le robot avec
   `python -m dev.tuya_link --config "<config>.json" --no-cloud`. La config doit
   contenir un identifiant `profile` pris en charge, par exemple
   `"profile": "tuya-vacuum-v1"`. Le fichier de liaison est hors du dépôt et
   contient la clé locale. Si vous utilisez le cloud Tuya, retirez `--no-cloud`.
   Pour une erreur de clé ou de protocole, voir
   [Dépannage](TROUBLESHOOTING.fr.md).

Lancez ceci depuis la racine du dépôt. Le code lit seulement l’état ; il
n’appelle jamais `set_value()` :

```python
from src.adapters.tuya_local import owner_link
import json
import tinytuya

link = owner_link()
if not link:
    raise SystemExit("No linked Tuya device; run python -m dev.tuya_link --config <config>.json --no-cloud first")

dev = tinytuya.Device(
    link["device_id"],
    link["ip"],
    link["local_key"],
    version=float(link["version"]),
)
dev.set_socketTimeout(4)
try:
    status = dev.status()
except Exception as exc:
    raise SystemExit(f"status() failed: {type(exc).__name__}") from None
if not isinstance(status, dict):
    raise SystemExit("status() did not return a dict")

print(json.dumps({
    "dps": status.get("dps", {}),
    "Err": status.get("Err"),
    "Error": status.get("Error"),
}, indent=2, sort_keys=True, default=str))
```

La sortie affiche seulement la carte des DP et les champs d’erreur. Elle
n’affiche ni la clé locale, ni l’identifiant de l’appareil, ni une charge utile
chiffrée. L’objet de liaison garde toutefois la clé en mémoire ; n’affichez
jamais l’objet complet ni le fichier `tuya.json` entier.

Si `Err` vaut `904` ou `914`, arrêtez-vous et suivez la procédure de re-liaison
dans [Dépannage](TROUBLESHOOTING.fr.md). Ne partagez pas un dump brut avant
d’avoir retiré les identifiants ou les charges utiles inutiles à l’analyse des
DP. Ne collez jamais la clé locale dans un journal ou un ticket.

Utilisez le dump brut, et non `facts()`, pour inspecter un modèle inconnu :
`facts()` masque tous les DP hors de la carte actuelle.

## Ajouter un modèle inconnu

Un dump réussi est une preuve pour un appareil. Ce n’est pas la preuve qu’un
modèle est pris en charge. L’adaptateur choisit un profil dans le lien, et seul
`tuya-vacuum-v1` est fourni. Une seconde carte de DP doit être ajoutée comme
nouveau profil, sans être fusionnée dans les tables existantes.

### Décider si le profil actuel suffit

| Résultat du dump | Action |
|---|---|
| Chaque DP utilisé par OpenBridge a le même numéro, type, orthographe d’énumération et sens, et les faits en lecture fonctionnent | Testez d’abord la lecture. Le profil choisi peut fonctionner pour ce modèle. |
| Un DP diffère, ou le modèle a besoin d’un DP hors de la carte | Arrêtez. Ne l’ajoutez pas à la carte globale. Ajoutez un nouveau profil. |
| Deux modèles utilisent le même numéro de DP pour des fonctions différentes | Arrêtez. Une modification globale corromprait un modèle. Ajoutez un nouveau profil. |
| Le propriétaire remplace le seul modèle pris en charge | Traitez-le comme un changement de profil, avec tests et preuves. N’écrasez pas `tuya-vacuum-v1`. |

### Sélection du profil

Le sélecteur est en place :

- Les nouveaux liens écrivent `schema: 2` et un identifiant `profile`
  obligatoire. `dev.tuya_link` refuse d’écrire un lien dont le profil est absent
  ou inconnu. Les anciens liens n’ont pas de `schema` ; `owner_link()` les mappe
  vers `tuya-vacuum-v1` comme chemin `legacy` explicite.
- `PROFILES` associe chaque identifiant de profil à `read`, `units`, `writable`,
  `commands`, `expect_status` et `busy`. Les constantes actuelles sont sous
  `tuya-vacuum-v1` sans changement.
- `TuyaVacuum.__init__` sélectionne `PROFILES[link["profile"]]` et lève
  `TuyaBlocked` si le profil d’un lien `schema: 2` est absent, inconnu ou
  incomplet. `facts`, `set_reversible`, `undo` et `command` utilisent
  `self.profile` ; `command(vac, ...)` ne lit pas les globales du module.
- Un réglage ou une commande absent du profil choisi est refusé avec
  `TuyaBlocked` avant toute écriture.
- Les tests couvrent un lien legacy, un profil connu, un profil absent, un
  profil inconnu, un profil incomplet et un réglage ou une commande absent du
  profil choisi. Un lien legacy conserve le comportement actuel.

Un lien `schema: 2` est fermé par défaut : l’adaptateur ne revient jamais à
`tuya-vacuum-v1` quand son profil est absent ou inconnu. Le lien ne stocke que
l’identifiant du profil ; l’adaptateur ne peut donc pas prouver qu’un profil
connu correspond au modèle physique. Le propriétaire doit choisir le profil
mesuré pour ce modèle. Un profil dont la carte n’a pas le réglage, la commande
ou le DP d’état requis est refusé avant toute écriture. Pour ajouter un autre
modèle, ajoutez un nouveau profil ; ne fusionnez pas sa carte dans v1.

### Étendre un profil

Après l’ajout du sélecteur, étendez le nouveau profil :

1. ajoutez les DP en lecture à son `read` et les unités à son `units` ;
2. ajoutez un réglage réversible seulement si la relecture est exacte et les
   valeurs autorisées connues ; ajoutez-le à son `writable` ;
3. ajoutez une commande typée seulement après avoir établi son sens ; ajoutez-la
   à son `commands` et une attente à son `expect_status` si l’appareil renvoie un
   état durable ;
4. n’ajoutez aucun chemin d’écriture de DP brute.

Ajoutez des tests avec de faux états pour un DP réversible présent et absent, un
refus quand le robot est occupé, une annulation exacte et inexacte, des valeurs
invalides et la relecture des commandes. Utilisez
[`tests/fabric/test_tuya_local.py`](../tests/fabric/test_tuya_local.py) comme
point de départ.

Si le modèle actuel fonctionne et que le dump correspond exactement à sa carte,
aucune modification de code n’est peut-être nécessaire ; vérifiez-le en lecture
seule et enregistrez le résultat. Sinon, ajouter le modèle est un changement de
code et de profil, pas un changement de configuration.

Enregistrez les preuves réelles séparément. Mettez à jour la mention du README
et le [registre de preuves](DEVICE_EVIDENCE.json) seulement après une exécution
mesurée sur le vrai modèle, avec les opérations, une vérification indépendante
et les limites. Suivez le [guide d’intégration](INTEGRATE_YOUR_DEVICE.fr.md) ;
les faux tests ne sont pas une preuve matérielle. Documentez le nouveau profil
dans cette page et gardez les limites visibles.

## Vérifier

Lancez les tests ciblés et les contrôles de documentation :

```sh
python -m unittest tests.fabric.test_tuya_local -v
python -m unittest tests.unit.test_tuya_link -v
python -m unittest tests.unit.test_tuya_local_docs -v
python -m dev.check_docs
python -m unittest tests.unit.test_docs_bilingual -v
```

Pour une exécution sur matériel réel, conservez le reçu et les limites mesurées.
Ne modifiez pas la matrice matérielle générée à la main.
