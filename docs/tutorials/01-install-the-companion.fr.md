> **Français** · [English](01-install-the-companion.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# 1. Installer le Companion sur votre téléphone

Le Companion OpenBridge est l’application qui transforme un téléphone, une TV Android ou une montre Wear OS en
écran pour vos appareils. Il ne parle qu’au PC avec lequel vous l’appairez.

## Sur le téléphone (une fois)

1. **Settings > About phone**, appuyez sept fois sur **Build number** : les options développeur sont activées.
2. **Settings > Developer options**, activez **USB debugging**.
3. Branchez le téléphone au PC. Acceptez **Allow USB debugging?** sur le téléphone.

Pas de câble ? Sous Android 11 ou plus récent : **Developer options > Wireless debugging > Pair device with pairing code**,
gardez cet écran ouvert.

## Sur le PC

1. Démarrez OpenBridge : `python -m src.server` (ou `openbridge serve`), ouvrez http://127.0.0.1:18765.
2. **Devices > Discover**. Votre téléphone apparaît avec le nom de son modèle.
   - Sans fil : dans la fiche du téléphone, saisissez l’`IP:port` et le code à 6 chiffres affiché sur le téléphone, puis appuyez sur **Pair**.
3. Dans la fiche du téléphone, appuyez sur **Install from this PC** (ou **Install the OpenBridge Companion on this device**).
   Acceptez l’invite d’installation sur le téléphone si elle s’affiche.
   - Sans adb du tout : **Open a 10-minute LAN download link**, puis ouvrez ce lien dans le navigateur du téléphone.
4. Ouvrez **OpenBridge Companion** sur le téléphone. Sur le PC, dans la fiche du téléphone, appuyez sur **Pair the Companion** : le PC
   affiche un QR code. Sur le téléphone, appuyez sur **Scan the QR code** (ou ouvrez l’appareil photo, visez l’écran, puis
   ouvrez le lien proposé). Rien à saisir : le téléphone affiche **Paired** et le PC aussi.
   - TV ou montre (sans appareil photo) : saisissez les 10 chiffres imprimés sous le QR code sur l’appareil (**Type the code**).
   - Companion antérieur à 0.17, ou si vous préférez : **Show a code on the device instead**, puis saisissez sur le PC le code à 6 chiffres
     affiché par l’appareil et appuyez sur **Pair**.
   - Le QR code fonctionne pendant 2 minutes et pour cet appairage uniquement ; appuyez de nouveau sur **Pair the Companion** pour en obtenir un nouveau.

Après l’appairage, OpenBridge mesure ce que le téléphone sait faire (en lecture seule : plage de volume, applications, écran). Cela prend
quelques secondes et rend immédiatement disponibles des contrôles comme un curseur de volume exact.

Suite : [Your first custom screen](02-first-custom-screen.fr.md).
