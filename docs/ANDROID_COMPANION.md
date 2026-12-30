# OpenBridge Companion (Android phone / Android TV)

> 🇫🇷 [Lire en français](ANDROID_COMPANION.fr.md)

Native Android app in Java (companion/android), no third-party libraries, built with the official SDK tools only (`python -m dev.build_companion`: javac -> d8 -> aapt2 -> zipalign -> apksigner). Java was chosen because it needs no Gradle/Kotlin toolchain download and keeps the build reproducible offline. minSdk 26, targetSdk 34, about 0.5 MB without the AI engine, 7.8 MB with it (0.15.0).

- TV: LEANBACK_LAUNCHER entry, large focusable buttons, D-pad navigation, no touchscreen requirement.
- Bluetooth: `hasSystemFeature(FEATURE_BLUETOOTH_LE)`; Android 12+ `BLUETOOTH_SCAN` with `neverForLocation`; Android 8–11 legacy BLUETOOTH/ADMIN. Location (0.15) is asked only when the owner turns the phone sensors on (GPS for the glasses' sport screens) or sets a Wi-Fi rule for a profile. Permissions are requested through the system dialog only; never granted silently.
- Can run in the background (0.32 and newer, keep-awake optional since 0.34); scans only on signed PC request, only after the owner enables scans; stop on request; "Remove pairing" revokes.
- Server: TCP 47800, `POST /ob`, 16 KB request cap. Canonical JSON matches Python `json.dumps(sort_keys=True, separators=(',', ':'))`.
Status: REAL_HARDWARE_VERIFIED on the bench Xiaomi (Android 14): install, pairing, refused scan before owner consent, real BLE scans. Android TV companion: REAL_HARDWARE_VERIFIED (BLE relay over the LAN, 5 advertisers, consumed by Forge; EVIDENCE_LEDGER 27 Oct).

- **Paired Companions stay current.** The server checks every minute; when a paired screen reports an older `version_code`, or an attached phone has an older Companion installed (read over adb), and it is reachable over USB or Wi-Fi debugging, the PC installs the signed APK it built (`adb install -r`), keeping the pairing and the screens. This is the only install the PC starts without a new confirmation. The Controls page keeps **Update now** for a manual retry.


## 0.38.0 (10 December 2026): spoken air quality alerts

- **The phone says the air quality alert.** New signed op `say {text, lang}`: the PC sends the sentence it already
  uses for its own voice (PM2.5 above 500 µg/m³, CO2 above 1500 ppm, CO2 at 1800 ppm or more; French or English).
  The phone speaks it with the Android engine already installed. Nothing is recorded and nothing is sent back.
- **Settings → Air quality voice:** on/off (on by default), volume 0–100 % (`KEY_PARAM_VOLUME`, no system mixer
  change), language Auto / Français / English, and a test button. The switch and the volume stay on the phone.
- Older Companions answer `unknown op`; the PC ignores it and keeps its own voice. [Air quality guide](AIR_QUALITY.md)

## 0.17.0 (29 November 2026): QR-code pairing

- **Pair without typing.** **Pair the Companion** on the PC now shows a QR code. On the phone, **Scan the QR code**
  (a QR scanner app if one is installed, otherwise the camera app, which opens the `openbridge://pair` link in the
  Companion). TVs and watches type the 10 digits printed under the QR code on the device (**Type the code**).
- **Same security as the typed code.** The PC picks the code; the exchange is the same CPace pairing, so nothing on
  the network allows a guess of the code. The QR code holds the relay id, the first 16 hex characters of this
  pairing's nonce and the code: a QR code from an earlier pairing, for another device or used once already is
  refused on the phone. It is valid for the 2-minute pairing window; 5 wrong codes lock the pairing on each side.
- **Protocol** (`src/fabric/pairing_qr.py`): `pair_request` gains `code_from: "pc"`; a 0.17 Companion answers
  `awaiting: "scan"` with no CPace share; the PC polls `pair_poll {pc_nonce}` until the share arrives, then sends
  the usual first signed command. A Companion older than 0.17 ignores `code_from` and shows its own 6-digit code,
  so the PC falls back to the typed code. PC API: `POST /api/relay-pair-start {device_id, qr: true}` returns
  `SCAN_QR_ON_DEVICE` with `qr_svg`, `code`, `expires_in`; `POST /api/relay-pair-poll {device_id}` returns
  `WAITING_FOR_SCAN` or `PAIRED`.
- The QR code is drawn by a small encoder in the standard library (`src/runtime/qr.py`, byte mode, level M,
  versions 1-10), checked by decoding it with OpenCV in the tests.

## 0.16.0 (28 November 2026)

- **Custom screens (layout v3)** and the **on-device editor**: see the table below and [CUSTOM_CONTROLS.md](CUSTOM_CONTROLS.md).
- **Updates from the PC.** The Companion reports `app_version` and `version_code` in its signed status. When the PC
  has a newer APK (`python -m dev.build_companion` also writes `openbridge-companion.json` with its version), the
  Controls page shows "Companion 0.16.0 is ready" on that screen with **Update now**: one confirmation, then
  `adb install -r` over USB or Wi-Fi debugging (same install path, retries and guidance as the first install). The
  server now applies this update by itself when the screen is attached (see the note above). The pairing and
  the screens are kept. API: `GET /api/v2/companion/updates`, `POST /api/v2/companion/update
  {relay_id, consent: true}`. A Companion older than 0.16 does not report its version: it is shown as "older version".
- **Result lines in the screen's language** (French or English), from the PC.

### Install, update, pair: the three ways in

| Situation | What to do |
|---|---|
| First install, phone or TV on USB | Devices page, the device's card > **Install from this PC** (`adb install -r`, retried until USB debugging is allowed) |
| No cable (Android 11+ phone, Wear OS watch) | On the device: Developer options > Wireless debugging > Pair with code; on the PC: Devices, the device's card > pairing form with `IP:port` and the 6-digit code (`adb pair`) |
| No adb at all | Devices, the device's card > **Open a 10-minute LAN download link** (APK portal), then open it in the phone's browser |
| Already installed, older version | Controls page > the screen > **Update now** |

### Releases

`.github/workflows/companion-release.yml` builds and signs the APK and attaches it, with `openbridge-companion.json`
and a SHA-256 file, to the GitHub release `companion-v<version>` (push that tag, or run the workflow by hand). It
needs two repository secrets holding **the key your Companions are already signed with** (an APK signed with another
key cannot update an installed app):

- `COMPANION_KEYSTORE_B64`: `base64` of `%LOCALAPPDATA%\OpenBridge\companion-signing\companion.jks`
  (PowerShell: `[Convert]::ToBase64String([IO.File]::ReadAllBytes("$env:LOCALAPPDATA\OpenBridge\companion-signing\companion.jks"))`);
- `COMPANION_KEYSTORE_PASS`: the content of `pass.txt` in the same folder.

Locally, `OPENBRIDGE_KEYSTORE` and `OPENBRIDGE_KEYSTORE_PASS` make `python -m dev.build_companion` sign with a given key.
After an update, the Companion shows once what is new in that version.

Store listing text (English and French) lives in `fastlane/metadata/android/`. F-Droid only accepts apps under a free
software licence; since 30 November 2026 OpenBridge is under the GNU AGPL-3.0, so the licence no longer blocks an
F-Droid listing (F-Droid's other inclusion rules still apply).

## 0.15.0 (27 November 2026)

New pages, reached from the main screen (Glasses, Devices, Sensors, Settings):

| Page | What it does |
|---|---|
| **Glasses** | What the glasses show right now, redrawn on the phone from the frames written to them (same rules as HUD Studio); big Next / Open / Back / Home; the volume keys as next / back; brightness; reconnect. Optional ongoing notification with the same buttons on the lock screen, where the volume keys keep working with the screen off (media session with remote volume). Quick settings tiles "Glasses: next" and "Oracle", and a home-screen widget. On a watch: four buttons and the crown, sent to the PC. |
| **Devices** | One card per device with what it is doing, pushed by the PC's glasses hub (relay op `set_cards`, display only). |
| **Sensors** | The phone's GPS, compass and a fall alert, and Bluetooth sport sensors (heart rate, running speed, speed / cadence, power, smart trainers), for the glasses' sport and navigation screens (relay op `get_sensors`). Off by default; a visible notification while on. Visual Oracle: a photo and a question, answered by a local vision model on the PC, shown on the glasses. |
| **Settings** | Six modules (Oracle, Messages, Sport, TV, Vacuum, Phone sensors): the PC sees the same switches and the glasses hide the menus that are off. Context profiles (Home, Bike, Work) by hand or automatic (Wi-Fi network, sport sensor, time window). Which apps' messages reach the glasses, sender only, quiet hours. Standalone mode. Diagnostics (relay answer times, link, log; export as text). |
| **AI on this phone** | llama.cpp and whisper.cpp built into the app (`libobai.so`, arm64), running on the phone's CPU with no PC and no network: a general model (Qwen3.5-2B, 4-bit), speech-to-text (whisper base) and the phone's own command model (Qwen3.5-0.8B fine-tuned on the PC, `dev/ai_training/make_phone_dataset.py`). "Auto" answers on the phone only when the PC has been away for a minute. Optional "OK Bridge" wake word (off by default, visible notification) and summaries of long messages. |
| **Wear OS ENGO 3 controls** | `RelayServer.status()` reports `"watch"` (`android.hardware.type.watch`) and `"form_factor"`. When running on a Wear OS watch, `MainActivity` exposes the **ENGO 3 Controls** button to summon/hide the 4 dynamic `<= 12`-button ENGO 3 (**ENGO** / **ActiveLook by Microoled**) remote pages on demand (never shown on phones/TVs). Also activatable anytime via text or voice. |
| **Custom controls (layout v3)** | Pages as tabs, sections, a grid of 1-3 columns (one on Wear OS), icons, colors, full-width controls, switches, sliders and the PC's theme (accent, background, radius, density), up to 32 controls ([docs/CUSTOM_CONTROLS.md](CUSTOM_CONTROLS.md)). Every action is a long press; a slider is dragged (D-pad on Android TV) then sent with a long press on **Set**. **Edit** on the screen moves, restyles, removes, adds (from the devices the PC found) or regenerates controls; each edit is checked and saved on the PC. The owner can turn editing off per screen. Reported as the `controls_v3` capability (the PC picks it up from the next signed status, no re-pairing); older PCs keep sending plain buttons. Run on a Blackview BV9300 Pro ([evidence](evidence/companion-layout-v3-28nov.md)); Android TV and Wear OS not yet run on hardware. |

**Wake word and permissions.** Update both ends before enabling “OK Bridge”. The phone sends only
the transcript as a `wake` order when the PC advertises `wake_transcripts`. Like the microphone button,
this requires `voice_orders` on the target. An older PC can still receive typed orders and microphone
clips. The new app drops wake orders for that PC and suggests the microphone button. Older apps send
wake orders exactly like typed input, so an updated PC alone cannot tell them apart. Leave wake
detection off on those apps.

**Standalone mode** (off by default): when the PC has not driven the glasses for 20 s, the phone draws a few screens
itself (clock, messages, sport, Oracle answers) with the same display rules as the PC, takes the taps and buttons,
and records sport sessions; when the PC comes back it takes over by itself (event `RESUMED`) and collects the
sessions (relay op `get_sessions`).

Build: `python -m dev.build_companion_ai` (Android NDK 27, llama.cpp and whisper.cpp sources under `OB_AI_SRC`),
then `python -m dev.build_companion` puts the library in the APK. Models: `openbridge companion ai push` (adb).
Without the library or the models, everything else works and the AI page says what is missing.

Measured on a Blackview BV9300 Pro (MediaTek Helio G99, 12 GB, Android 13), 26-27 Nov 2026: pages, translations and
the AI page checked on screen; Qwen3.5-2B (4-bit) answers short questions in 3 to 8 s including model load. The command
model (Qwen3.5-0.8B, LoRA, 32 min on an RTX 4060 Ti) gets 93.5 % of held-out sentences exactly right and 96.2 % in
effect after the phone's own checks, and never takes an order meant for another device. A model this
small gets some facts wrong (it answered that a spider has six legs), which is why Auto prefers the PC. Not yet
tested on hardware: the mirror and standalone mode with the glasses on, phone GPS and a real sport sensor outdoors,
the wake word and the visual Oracle end to end.
