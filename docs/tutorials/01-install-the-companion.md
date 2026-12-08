# 1. Put the Companion on your phone

> 🇫🇷 [Lire en français](01-install-the-companion.fr.md)

The OpenBridge Companion is the app that turns a phone, an Android TV or a Wear OS watch into a screen for your
devices. It talks only to the PC you pair it with.

## On the phone (once)

1. **Settings > About phone**, tap **Build number** seven times: developer options are on.
2. **Settings > Developer options**, turn on **USB debugging**.
3. Plug the phone into the PC. Accept **Allow USB debugging?** on the phone.

No cable? On Android 11 or later: **Developer options > Wireless debugging > Pair device with pairing code**, keep
that screen open.

## On the PC

1. Start OpenBridge: `python -m src.server` (or `openbridge serve`), open http://127.0.0.1:18765.
2. **Devices > Discover**. Your phone appears with its model name.
   - Wireless: in the phone's card, type the `IP:port` and the 6-digit code shown on the phone, press **Pair**.
3. In the phone's card, press **Install from this PC** (or **Install the OpenBridge Companion on this device**).
   Accept the install prompt on the phone if it asks.
   - No adb at all: **Open a 10-minute LAN download link** and open that link in the phone's browser.
4. Open **OpenBridge Companion** on the phone. On the PC, in the phone's card, press **Pair the Companion**: the PC
   shows a QR code. On the phone, tap **Scan the QR code** (or open the camera app and point it at the screen, then
   open the link it offers). Nothing to type: the phone says **Paired** and so does the PC.
   - TV or watch (no camera): type the 10 digits printed under the QR code on the device (**Type the code**).
   - Companion older than 0.17, or you prefer it: **Show a code on the device instead**, then type the 6-digit code
     the device shows on the PC and press **Pair**.
   - The QR code works for 2 minutes and for this pairing only; press **Pair the Companion** again for a new one.

After the pairing, OpenBridge measures what the phone can do (read-only: volume range, apps, screen). This takes a
few seconds and makes controls such as an exact volume slider ready.

Next: [Your first custom screen](02-first-custom-screen.md).
