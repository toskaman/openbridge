# 4. Keep the Companion up to date

> 🇫🇷 [Lire en français](04-update-the-companion.fr.md)

New OpenBridge features often need the new Companion app. OpenBridge keeps every paired Companion current by itself.

1. Connect the phone to the PC (USB, or Wi-Fi debugging). The server checks every minute; **Devices > Discover** is
   only needed if you want to see the device now.
2. When a screen runs an older version and is attached, the PC installs the signed APK automatically over USB
   (`adb install -r`). The app restarts once.
3. **Controls** still shows **Update now** if you want to retry by hand.

The pairing and your screens are kept. This maintenance update is the only install the PC starts without a new
confirmation. A Companion older than 0.16 does not report its version: it is shown as "an older version" and is
not updated automatically, because the PC cannot tell whether it is behind; use **Update now**.

If you build OpenBridge yourself: `python -m dev.build_companion` builds the APK and writes its version next to it;
that is what the PC offers.
