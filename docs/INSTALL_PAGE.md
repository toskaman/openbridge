# Install page: one address for any new device

> 🇫🇷 [Lire en français](INSTALL_PAGE.fr.md)

To bring a new laptop, PC, Raspberry Pi, phone, tablet or TV into OpenBridge, open the **install page** on it. The
page recognises the device from its browser and offers the matching OpenBridge client. Nothing to look up, nothing to
copy by USB stick.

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

## Connecting a computer: nothing to type

1. On the new computer, open the address and click **Download** (the right build is already chosen).
2. Click **Connect this computer**. A 4-digit code appears.
3. On the OpenBridge PC (or in the terminal running `openbridge install-page`), the request appears with the same
   code: press **Approve**.
4. Back on the new computer, click **Download the connection file**, then open the agent from the Downloads folder
   and click **Yes**. It connects by itself.

The connection file (`agent.provision`: this PC's address, port and agent key) is offered only after your approval,
once, to that device only, within 10 minutes; the agent reads it from the same folder. Typing the key by hand stays
available on the page under *Other way*. Linux gets the same flow as one command to paste.

Phones, tablets and TVs install the Companion from the page and pair with the code shown on their own screen.

## What the page offers

| The browser reports | Offered build |
|---|---|
| Windows 10 / 11, 64-bit | Windows agent 64-bit (`agent_x64.exe`) |
| Windows on ARM (Snapdragon laptops: told apart by the graphics chip, the User-Agent hides it) | Windows agent ARM64 (`agent_arm64.exe`) |
| Windows XP / Vista / 7, or 32-bit Windows | Windows agent 32-bit legacy (`agent-win-x86-legacy.exe`) |
| Linux x86-64 / ARM64 (Raspberry Pi 4/5) | Linux agent (`agent-linux-x64` / `agent-linux-arm64`) |
| Android phone, tablet or TV | OpenBridge Companion (`openbridge-companion.apk`) |
| iPhone, iPad, Mac, ChromeOS | Nothing yet, and the page says so |

The page shows the file, its size, its SHA-256 and whether that build is **verified on real hardware** or still
**experimental**, then the next steps with the command to run (this PC's address already filled in, a placeholder for
the agent key). Every other build stays one tap away under **Other builds**, for when the browser gets it wrong. It
works without JavaScript (Internet Explorer on Windows XP included); with JavaScript, a few extra hints refine the
choice. The page is in English or French, following the browser's language.

## In OpenBridge

In **Connect a device**, the install page sits at the top with its address and QR code, and every computer, phone,
tablet or TV discovered on the network without an OpenBridge client offers it as its first method. A device that
opens the page shows what its browser reported (matched by IP address) and what it downloaded. A device that
discovery has not seen yet still appears, as soon as it opens the page.

API (local UI, CSRF-protected): `POST /api/v2/onboarding/install-portal {"minutes": 30}` or `{"stop": true}`,
`{"approve": "<request id>"}` / `{"refuse": "<request id>"}`, `GET /api/v2/onboarding/install-portal` (state, QR code,
visits, pending connection requests). The connect-a-device payload
(`GET /api/v2/onboarding`) carries the same state as `install_portal`.

## Security

- Started by the owner only, closes by itself (30 minutes by default, 2 hours at most).
- Listens on this PC's private LAN address only, never `0.0.0.0`; answers private IPv4 clients only; the `Host`
  header must be this PC's address (no DNS rebinding); requests and downloads are rate-limited per address;
  request bodies are capped at 4 KiB; strict Content-Security-Policy with a per-page nonce, `X-Frame-Options: DENY`,
  `no-store`, `nosniff`.
- Serves only the builds of the hardware matrix (`src/fabric/agent_matrix.py`) by entry id, never a path. Each
  download carries `Repr-Digest: sha-256`; if a file changed on disk since the page was shown, the download is refused.
- The agent key leaves this PC only in a connection file, after the owner approved that device (a 4-digit code on
  both screens), once, to that device's address, within 10 minutes. The agent protocol is authenticated but not
  encrypted (see `src/adapters/windows_bridge.py`), so use it on a network you trust (your home or office Wi-Fi).
- Installs nothing by itself: the visitor runs the file, or Android asks before installing.
- Visits are kept in memory only (address, detected platform, recommended build, downloads), for the owner's view.

Builds are read from `artifacts/agent` (`OPENBRIDGE_AGENT_DIR`) and `artifacts/companion/openbridge-companion.apk`
(`OPENBRIDGE_COMPANION_APK`). A build that is not staged is shown as unavailable, never as a broken link.

## Version française

Pour ajouter un nouvel ordinateur, un Raspberry Pi, un téléphone, une tablette ou une TV, ouvrez la **page
d'installation** sur l'appareil : `openbridge install-page`, ou dans l'app **Connecter un appareil → Ouvrir la page
d'installation**. La page reconnaît l'appareil grâce à son navigateur (Windows 64 bits, Windows ARM, Windows XP/7,
Linux, Android…) et propose le bon client OpenBridge, avec sa taille, son SHA-256, son statut (vérifié sur du vrai
matériel ou expérimental) et la commande à lancer, l'adresse de ce PC déjà remplie. Les autres versions restent
accessibles en un clic. La page s'affiche en français si le navigateur est en français.

Pour un ordinateur, rien à taper : cliquez sur **Connecter cet ordinateur**, acceptez sur le PC OpenBridge (le même
code à 4 chiffres s'affiche des deux côtés), téléchargez le fichier de connexion puis ouvrez l'agent et cliquez sur
**Oui** : il se connecte tout seul.

Dans OpenBridge, chaque ordinateur ou téléphone découvert sur le réseau sans client OpenBridge propose cette page en
premier, et un appareil qui l'ouvre apparaît dans la liste avec ce que son navigateur a indiqué et ce qu'il a
téléchargé. La clé de l'agent n'est envoyée qu'après votre accord, une seule fois et à cet appareil
seulement ; la page n'installe rien toute seule, ne répond qu'au réseau local et se ferme d'elle-même.
