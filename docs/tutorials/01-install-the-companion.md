# 1. Put the Companion on your phone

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
4. Open **OpenBridge Companion** on the phone. On the PC, in the phone's card, press **Pair the Companion** and type
   the 6-digit code the phone shows, then **Pair**. The phone says **Paired**.

After the pairing, OpenBridge measures what the phone can do (read-only: volume range, apps, screen). This takes a
few seconds and makes controls such as an exact volume slider ready.

Next: [Your first custom screen](02-first-custom-screen.md).
