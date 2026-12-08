> **Français** · [English](INSTALL_PAGE.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Page d’installation : une adresse pour tout nouvel appareil

Pour ajouter un nouvel ordinateur portable, un PC, un Raspberry Pi, un téléphone, une tablette ou une TV à
OpenBridge, ouvrez la **page d’installation** sur cet appareil. La page reconnaît l’appareil à partir de son
navigateur et propose le client OpenBridge correspondant. Rien à chercher, rien à copier sur une clé USB.

```
openbridge install-page            # or, in the app: Connect a device → Open the install page
```

```
OpenBridge install page: http://192.168.1.10:8790/
(QR code)
Open it on the new device (same network). It closes in 30 min; Ctrl+C closes it now.
  17:05:51  192.168.1.42    Windows 10 / 11 · 64-bit (x64) · Edge: opened the page
  17:06:03  192.168.1.42    Windows 10 / 11 · 64-bit (x64) · Edge: downloaded windows-x64
```

## Connecter un ordinateur : rien à saisir

1. Sur le nouvel ordinateur, ouvrez l’adresse et cliquez sur **Télécharger** (la bonne version est déjà choisie).
2. Cliquez sur **Connecter cet ordinateur**. Un code à 4 chiffres apparaît.
3. Sur le PC OpenBridge (ou dans le terminal qui exécute `openbridge install-page`), la demande apparaît avec le
   même code : appuyez sur **Approuver**.
4. De retour sur le nouvel ordinateur, cliquez sur **Télécharger le fichier de connexion**, puis ouvrez l’agent
   depuis le dossier Téléchargements et cliquez sur **Oui**. Il se connecte tout seul.

Le fichier de connexion (`agent.provision` : l’adresse de ce PC, le port et la clé de l’agent) n’est proposé
qu’après votre approbation, une seule fois, à cet appareil uniquement et dans les 10 minutes ; l’agent le lit dans
le même dossier. La saisie manuelle de la clé reste disponible sur la page, sous *Autre méthode*. Linux obtient le
même parcours sous forme d’une commande à coller.

Les téléphones, tablettes et TV installent le Companion depuis la page et s’appairent avec le code affiché sur leur
propre écran.

## Ce que propose la page

| Ce que le navigateur indique | Version proposée |
|---|---|
| Windows 10 / 11, 64 bits | Agent Windows 64 bits (`agent_x64.exe`) |
| Windows sur ARM (portables Snapdragon : distinction faite grâce à la puce graphique, que le User-Agent masque) | Agent Windows ARM64 (`agent_arm64.exe`) |
| Windows XP / Vista / 7, ou Windows 32 bits | Agent Windows 32 bits hérité (`agent-win-x86-legacy.exe`) |
| Linux x86-64 / ARM64 (Raspberry Pi 4/5) | Agent Linux (`agent-linux-x64` / `agent-linux-arm64`) |
| Téléphone, tablette ou TV Android | OpenBridge Companion (`openbridge-companion.apk`) |
| iPhone, iPad, Mac, ChromeOS | Rien pour l’instant, et la page l’indique |

La page affiche le fichier, sa taille, son SHA-256 et indique si cette version est **vérifiée sur du vrai
matériel** ou encore **expérimentale**, puis les étapes suivantes avec la commande à exécuter (l’adresse de ce PC
déjà remplie, un emplacement réservé pour la clé de l’agent). Toutes les autres versions restent accessibles en un
clic sous **Autres versions**, au cas où le navigateur se trompe. La page fonctionne sans JavaScript (y compris
Internet Explorer sous Windows XP) ; avec JavaScript, quelques indications supplémentaires affinent le choix. La
page est en anglais ou en français, selon la langue du navigateur.

## Dans OpenBridge

Dans **Connecter un appareil**, la page d’installation apparaît en haut avec son adresse et son QR code, et chaque
ordinateur, téléphone, tablette ou TV découvert sur le réseau sans client OpenBridge la propose comme première
méthode. Un appareil qui ouvre la page affiche ce que son navigateur a indiqué (rapproché par adresse IP) et ce
qu’il a téléchargé. Un appareil que la découverte n’a pas encore vu apparaît quand même, dès qu’il ouvre la page.

API (interface locale, protégée contre les attaques CSRF) : `POST /api/v2/onboarding/install-portal {"minutes": 30}` ou `{"stop": true}`,
`{"approve": "<request id>"}` / `{"refuse": "<request id>"}`, `GET /api/v2/onboarding/install-portal` (état, QR code,
visites, demandes de connexion en attente). La charge utile de connexion d’un appareil
(`GET /api/v2/onboarding`) contient le même état que `install_portal`.

## Sécurité

- Lancée uniquement par le propriétaire, la page se ferme d’elle-même (30 minutes par défaut, 2 heures au maximum).
- Elle écoute uniquement sur l’adresse privée du réseau local de ce PC, jamais sur `0.0.0.0` ; elle ne répond
  qu’aux clients IPv4 privés ; l’en-tête `Host` doit correspondre à l’adresse de ce PC (protection contre le DNS
  rebinding) ; les requêtes et les téléchargements sont limités en débit par adresse ; les corps de requête sont
  limités à 4 Kio ; politique de sécurité du contenu stricte avec un nonce par page, `X-Frame-Options: DENY`,
  `no-store`, `nosniff`.
- Elle ne sert que les versions de la matrice matérielle (`src/fabric/agent_matrix.py`), par identifiant d’entrée,
  jamais par chemin. Chaque téléchargement porte `Repr-Digest: sha-256` ; si un fichier a changé sur le disque
  depuis l’affichage de la page, le téléchargement est refusé.
- La clé de l’agent ne quitte ce PC que dans un fichier de connexion, après que le propriétaire a approuvé cet
  appareil (un code à 4 chiffres sur les deux écrans), une seule fois, vers l’adresse de cet appareil et dans les
  10 minutes. Le protocole de l’agent est authentifié mais non chiffré (voir `src/adapters/windows_bridge.py`) :
  utilisez-le sur un réseau de confiance (votre Wi-Fi domestique ou de bureau).
- La page n’installe rien d’elle-même : le visiteur exécute le fichier, ou Android demande confirmation avant
  l’installation.
- Les visites sont conservées uniquement en mémoire (adresse, plateforme détectée, version recommandée,
  téléchargements), pour la vue du propriétaire.

Les versions sont lues dans `artifacts/agent` (`OPENBRIDGE_AGENT_DIR`) et
`artifacts/companion/openbridge-companion.apk` (`OPENBRIDGE_COMPANION_APK`). Une version qui n’est pas préparée est
affichée comme indisponible, jamais comme un lien cassé.

## Version française

Cette page est la version française de la page d’installation. La version anglaise reste la référence en cas
d’écart ; les commandes, chemins, adresses et noms de fichiers ci-dessus doivent être utilisés tels quels.
