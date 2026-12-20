# OpenBridge quickstart (first-time install)

> 🇫🇷 [Lire en français](QUICKSTART.fr.md)

Fastest: install the **demo edition** in one command (Windows, Linux, macOS or Docker), see
[Try it in 2 minutes](../README.md#try-it-in-2-minutes-no-hardware-needed). It uses public AI models only. This
guide is the **full edition**, from source.

Requirements: Windows, Linux, or macOS (x64 + ARM64 install clean-room:
the check script's 8 checks pass in CI; macOS GUI first-run is CI-covered,
not hand-tested), Python 3.14 (standard library only — no third-party
runtime packages; use `python3` on Linux/macOS where this guide writes
`python`). Optional: Android platform-tools (`adb`, https://developer.android.com/tools/releases/platform-tools)
for Android devices, Ollama (https://ollama.com) for local Meta models,
`bleak` for PC Bluetooth, `tinytuya` for owner-linked Tuya devices
(see `[project.optional-dependencies]` in `pyproject.toml`).

```sh
git clone https://github.com/toskaman/openbridge.git
cd openbridge
python -m unittest discover -s tests          # controlled tests; no hardware needed
python -m src.server                          # loopback-only server, default port 18765
```

Then open `http://127.0.0.1:18765` in a browser.

## Hardware partners

OpenBridge is tested on real devices, some of them provided by its hardware partners:

- **[Elecrow](https://www.elecrow.com)**: [CrowPanel Advance 4.3-inch HMI display (ESP32-S3)](https://www.elecrow.com/crowpanel-advance-4-3-hmi-esp32-800x480-ai-display-ips-touch-artificial-intelligent-screen.html)
  and ESP32-H2 module (integration in progress, [partner page](partners/ELECROW.md)).
- **[ENGO](https://www.engoeyewear.com)**: heads-up display smart glasses powered by ActiveLook ([partner page](partners/ENGO.md)).
- **[AirGradient](https://www.airgradient.com)**: [AirGradient ONE Indoor Monitor I-9PSL (Kit)](https://www.airgradient.com/shop/#!/AirGradient-ONE-Indoor-Monitor-I-9PSL-Kit/p/594725501)
  (integration in progress, [partner page](partners/AIRGRADIENT.md)).
- **[ChinaPC](https://szboxking.com)**: W6 mini PC (Intel Celeron N3450) with a Sonoff ZBDongle-E, as a Home Assistant host
  (W6 + ZBDongle-E verified on Windows 10 host; HA OS bench pending door sensor & plug, [partner page](partners/CHINAPC.md)).

## First session

1. Press **Discover my environment** (bounded, read-only look at your network).
2. Or stay offline: run `python -m src.cli demo` for the labeled demo.
3. Open a device sheet to see sources, capabilities, and statuses.
4. To connect a real device, follow the on-screen pairing steps for that device
   kind (ADB Wi-Fi for Android, signed pairing for the Companion app).
5. Ask OpenBridge a request (*How many devices are online* — needs no
   paired hardware), review the preview, approve, and read the receipt.
   Bluetooth scans need a paired relay first (step 4).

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
