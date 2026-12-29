# OpenBridge quickstart (first-time install)

> 🇫🇷 [Lire en français](QUICKSTART.fr.md)

Fastest: install the **demo edition** in one command (Windows, Linux, macOS or Docker), see
[Try it in 2 minutes](../README.md#try-it-in-2-minutes-no-hardware-needed). It uses public AI models only. This
guide is the **full edition**, from source.

Requirements: Windows, Linux, or macOS, and Python 3.12 or newer
(https://www.python.org/downloads/). Nothing else is needed to start:
OpenBridge itself uses only the Python standard library. On Windows
without Python, `Start OpenBridge.cmd` and `setup.ps1` tell you exactly
where to get it. Optional extras, installed only if you ask
(`pyproject.toml`): Android platform-tools (`adb`) for Android devices,
Ollama (https://ollama.com) for a local AI model, `bleak` for PC
Bluetooth, `tinytuya` for owner-linked Tuya devices.

## 1-click UI flow (recommended)

1. **Launch OpenBridge:** double-click `Start OpenBridge.cmd` (or open
   **OpenBridge** from the Start menu; from a Windows source clone, run
   `.\scripts\run\run.ps1`). OpenBridge checks whether
   `http://127.0.0.1:18765` is already running so it never spawns a duplicate
   server, starts it if needed, and opens your browser automatically.
2. **Connect a device:** open **Connect a device** in the web UI and pick your
   integration:
   - **Smart plug / bulb socket (Tuya):** enter your Smart Life / Tuya Smart
     User Code and scan the native SVG QR code shown directly in the browser
     (zero Tuya IoT Cloud developer account, zero keys to copy-paste; see
     [Tuya local guide](TUYA_LOCAL.md)). If you hit error `901` or `10054`,
     **force-close Smart Life / Tuya Smart** on your phone so it releases the
     single local TCP connection on port `6668`.
   - **Home Assistant / Zigbee2MQTT:** run the built-in local probe directly
     from the UI to detect an existing instance on your network.
   - **Windows Bridge (zero-CLI):** switch the Windows Bridge on or off from
     the UI toggle without running any terminal commands.

### Voice from a Companion (push-to-talk)

1. Run `.\scripts\setup\setup.ps1 -WithVoice` once to install local voice
   recognition (the `faster-whisper` package and the `tiny` model download,
   about 40 MB).
2. Start OpenBridge and open the **Voice** panel on the **Air quality** page.
3. Pair the Companion app from **Connect a device**, then hold to talk.

## Hardware partners

OpenBridge is tested on real devices, some of them provided by its hardware partners:

- **[Elecrow](https://www.elecrow.com)**: [CrowPanel Advance 4.3-inch HMI display (ESP32-S3)](https://www.elecrow.com/crowpanel-advance-4-3-hmi-esp32-800x480-ai-display-ips-touch-artificial-intelligent-screen.html)
  and ESP32-H2 module (panel verified; H2 tests blocked by a panel fault, [partner page](partners/ELECROW.md)).
- **[ENGO](https://www.engoeyewear.com)**: heads-up display smart glasses powered by ActiveLook ([partner page](partners/ENGO.md)).
- **[AirGradient](https://www.airgradient.com)**: [AirGradient ONE Indoor Monitor I-9PSL (Kit)](https://www.airgradient.com/shop/#!/AirGradient-ONE-Indoor-Monitor-I-9PSL-Kit/p/594725501)
  (local API verified on the real monitor, [partner page](partners/AIRGRADIENT.md)).
- **[ChinaPC](https://szboxking.com)**: W6 mini PC (Intel Celeron N3450) with a Sonoff ZBDongle-E and a Zigbee kit, in service
  as an OpenBridge and Zigbee2MQTT server on Windows 10 (Home Assistant tests planned, not run, [partner page](partners/CHINAPC.md)).

## First session

1. Press **Discover my environment** (bounded, read-only look at your network).
2. Or stay offline with the [demo edition](../README.md#demo-edition-one-command)
   (no device, no model needed) — or run `python -m src.cli demo` from a clone.
3. Open a device sheet to see sources, capabilities, and statuses.
4. To connect a real device, follow the on-screen pairing steps for that device
   kind (ADB Wi-Fi for Android, signed pairing for the Companion app).
5. Ask OpenBridge a request (*How many devices are online* — needs no
   paired hardware), review the preview, approve, and read the receipt.
   Bluetooth scans need a paired relay first (step 4).

## Advanced / CLI

**Windows (PowerShell):**

```sh
git clone https://github.com/toskaman/openbridge.git
cd openbridge
.\scripts\setup\setup.ps1                     # pure stdlib check (no downloads)
.\scripts\setup\setup.ps1 -WithVoice          # one time: faster-whisper package + tiny model download (~40 MB)
.\scripts\setup\setup.ps1 -WithTuya           # optional: pinned tinytuya + QR linking SDK
python -m unittest discover -s tests          # controlled tests; no hardware needed
.\scripts\run\run.ps1 -NoBrowser              # headless launch without auto-opening browser
python -m src.server                          # loopback-only server, default port 18765
```

**Linux / macOS:**

~~~sh
git clone https://github.com/toskaman/openbridge.git
cd openbridge
python3 -m unittest discover -s tests         # controlled tests; no hardware needed
python3 -m src.server                         # loopback-only server, default port 18765
~~~

- **Optional Tuya extra via pip:** `pip install -e ".[tuya]"` installs pinned
  `tinytuya==1.21.2` and `tuya-device-sharing-sdk==0.2.15` (no `qrcode[pil]`
  required thanks to native SVG QR).
- **CLI Tuya QR wizard:** `python -m dev.tuya_link --qr-login <USER_CODE>`
  (see [Tuya local guide](TUYA_LOCAL.md)).
- **Data directory (`OPENBRIDGE_DATA_DIR` / `systemprofile`):** owner links and
  runtime state are stored outside the repository under
  `%LOCALAPPDATA%\OpenBridge` by default (override with `OPENBRIDGE_DATA_DIR`).
  Avoid running OpenBridge or `dev.tuya_link` under the Windows `SYSTEM`
  account (which resolves profile paths to
  `C:\Windows\System32\config\systemprofile`), or set `OPENBRIDGE_DATA_DIR`
  explicitly so the UI and CLI share the same folder.

> **Headless Windows mini-PC (W6):** For an always-on headless Windows host
> (such as the ChinaPC W6), see [scripts_w6/README.md](../scripts_w6/README.md).
> On low-RAM machines, a local `llama-server` on `127.0.0.1:8081` can be
> registered as custom AI (`openbridge ai`) instead of Ollama.

## Diagnostics

```sh
python -m src.cli doctor                       # environment + model diagnostics
python -m src.cli models test --provider local # local Meta model reachability
python -m src.cli test smoke                   # fast offline smoke
```

Missing models and missing permissions are reported as explicit diagnostics,
never as silent failures.

## Local Meta models (optional, free)

```sh
python -m dev.start_local_meta --pull-model   # Llama 3.2 3B on :11437
python -m dev.start_glimmer --pull-model      # optional Muse Glimmer 30B on :11438 (~18 GB)
python -m src.server --local-meta --glimmer --agent
```

Hosted Meta calls are always consent-gated and budget-capped; nothing is spent
without your explicit approval.

## Shutdown

Stop the server with Ctrl+C. It releases its port and leaves no orphan
process; temporary journals live outside your working state.
