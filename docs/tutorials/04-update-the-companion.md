# 4. Keep the Companion up to date

> 🇫🇷 [Lire en français](04-update-the-companion.fr.md)

New OpenBridge features often need the new Companion app. The PC tells you when a screen is behind and installs the
update for you.

1. Connect the phone to the PC (USB, or Wi-Fi debugging) and press **Devices > Discover**.
2. On **Home**, **Update the Companion to 0.16.0** appears when a screen runs an older version. In **Custom
   controls**, the same screen shows **Companion 0.16.0 is ready** with **Update now**.
3. Press **Update now**, confirm. The app is installed over USB (`adb install -r`) and restarts once.

The pairing and your screens are kept. A Companion older than 0.16 does not report its version: it is shown as
"an older version" and can be updated the same way.

If you build OpenBridge yourself: `python -m dev.build_companion` builds the APK and writes its version next to it;
that is what the PC offers.
