# ChinaPC / SZBOX W6 — Permanent Windows 10 Pro OpenBridge Host Guide

- **Role:** Always-on Local Smart-Home Gateway (Mode A — Windows 10 Pro Native Host)
- **Validated Date:** 2026-12-18
- **Target Hardware:** ChinaPC / SZBOX W6 (`DESKTOP-MO9NGSS`, BIOS `HL0201` / `2026-09-14`, `5993 MB` OS-visible RAM, 128 GB eMMC, Sonoff ZBDongle-E on `COM3`)
- **Related Documentation:**
  - Partner Overview: [CHINAPC.md](../CHINAPC.md)
  - OEM / R&D Technical Feedback: [TECHNICAL_FEEDBACK.md](TECHNICAL_FEEDBACK.md)
  - Windows 10 Bring-Up Report: [windows10/W6_WINDOWS10_REPORT.md](windows10/W6_WINDOWS10_REPORT.md)
  - Verified Hardware Evidence Record: [chinapc-w6-18dec.md](../../evidence/chinapc-w6-18dec.md)

![ChinaPC W6 Dual-Mode Architecture](../../assets/partners/chinapc-w6-architecture.svg)

---

## 1. Architecture Overview (Mode A — Permanent Windows 10 Pro Host)

In **Mode A**, the ChinaPC / SZBOX W6 runs directly on **Windows 10 Pro `22H2` (`19045.6466`)** as a dedicated local automation appliance without virtualization overhead. All core control-plane services bind strictly to **loopback (`127.0.0.1`)** by default, isolating the MQTT broker, Zigbee2MQTT UI, and OpenBridge API from unsolicited LAN traffic while a dedicated LAN bridge client manages controlled upstream connectivity.

### Key Architectural Constraints

- **No Local 30B LLM / Ollama Workload:** Because the W6 exposes **`5993 MB` of OS-visible RAM** (`4 × 1.5 GB` physical), running local multi-billion-parameter LLMs (such as 30B Ollama models) is out of scope on this host. Keep local compute dedicated to deterministic automation, MQTT routing, Zigbee coordination, and lightweight local TTS (`piper-tts` / `onnxruntime`), offloading heavy LLM inference to a remote workstation or cloud endpoint.
- **No Hyper-V / VM Layer:** Do not wrap OpenBridge or Home Assistant inside Hyper-V or VirtualBox on this unit; memory and low-power x86 SoC budgets are best served by native Mode A (Windows 10 Pro) or dedicated bare-metal Mode B (see Section 5).
- **Standardized System Paths:** Keep operational repositories, runtime configs, and logs in machine-wide directories (`C:\OpenBridge\`, `C:\ProgramData\OpenBridge\`, `C:\Zigbee2MQTT\`) rather than user-profile folders so `SYSTEM` boot tasks run reliably with zero interactive login.

---

## 2. Verified Installed Software Stack (2026-12-18)

Every component below was installed, executed, and verified live on `DESKTOP-MO9NGSS` on `2026-12-18` (see [chinapc-w6-18dec.md](../../evidence/chinapc-w6-18dec.md) for raw telemetry):

| Layer | Component | Verified Version / Build | Install Path / Service Binding | Key Runtime Parameters & Status |
| :--- | :--- | :--- | :--- | :--- |
| **OS** | Windows 10 Pro | `22H2` (`19045.6466`) | Local 128 GB eMMC | Upgraded from `21H2 (19044.1415)`; zero PnP errors after `w6_driver_pack/` |
| **USB Driver** | Silicon Labs CP210x | `11.5.0.417` (`oem40.inf`) | `COM3` (`10C4:EA60`) | Drives bundled Sonoff ZBDongle-E (`EmberZNet 7.4.4.0` / `EZSP v13`) |
| **Toolchain** | Git | `2.56.1.2` | System `PATH` | Repository management for `C:\OpenBridge\` |
| **Toolchain** | Python (x64) | `3.14.11` | System `PATH` | Hosts OpenBridge editable install & runtime |
| **Toolchain** | Node.js / pnpm | `v24.24.0` / `11.26.0` | System `PATH` | Hosts Zigbee2MQTT runtime & dependency tree |
| **MQTT Broker** | Eclipse Mosquitto | `2.1.4` | Windows Service `mosquitto` (`Automatic`) | Strict loopback `127.0.0.1:1883`; `allow_anonymous true` restricted strictly to loopback |
| **Zigbee Bridge** | Zigbee2MQTT | `2.14.4` (`zigbee-herdsman 11.3.0`, `zigbee-herdsman-converters 26.139.0`) | `C:\Zigbee2MQTT\` / UI `127.0.0.1:8080` | `COM3`, `adapter: ember`, `baudrate: 115200`, `rtscts: false`, `channel: 25`, `panId: 55072`, `permit_join: false` |
| **Gateway Core** | OpenBridge | `0.7.0` (`main` commit `4b634e2`) | `C:\OpenBridge\` / `http://127.0.0.1:18765` | `pip install -e ".[all]"` (`bleak`, `tinytuya`, `pillow`, `cryptography`, `piper-tts`, `onnxruntime`); strict loopback |

### Verified Runtime Health & Resource Envelope (Live Stack Running)

- **Self-Diagnostics:** `openbridge doctor` -> `required_global: READY`
- **Smoke Suite:** `openbridge test smoke` -> `SMOKE_RC=0`
- **Live HTTP Probes:** OpenBridge (`http://127.0.0.1:18765`) -> `HTTP 200`; Zigbee2MQTT (`http://127.0.0.1:8080`) -> `HTTP 200`
- **RAM Footprint:** **`2884 MB` used / `3110 MB` free** (of `5993 MB` OS-visible RAM)
- **Disk Footprint:** **`32.89 GB` used / `85.47 GB` free**

### Verified App-Less End-Device Pairing (`SONOFF SNZB-03P`) & CLI `z2m_sensor` (`2026-12-18 20:52`)

- **Real Hardware Pairing (No Android App):** `permit_join` opened at `20:49:32` (`254s`) on `ZBDongle-E` (`COM3`, `Zigbee2MQTT 2.14.4`, channel `25`), joined at `20:49:35`, interviewed and configured `20:49:40` to `20:49:43`, renamed to `snzb03p_motion` (`retain: true`), and closed at `20:50:21` (`[STACK STATUS] Network closed.`). Persisted across Zigbee2MQTT restart at `20:51:00` (`Currently 1 devices are joined.`, `availability: online`).
- **Detected Device Metadata:** `vendor: SONOFF`, `model: SNZB-03P`, `manufacturer: eWeLink`, `date_code: 20231018`, `software_build_id: 2.2.1`, `type: EndDevice`, `supported: true` (IEEE EUI-64 redacted).
- **Verified MQTT Telemetry:** `occupancy: true`, `motion_timeout: 60`, `battery: 100` (%), `voltage: 2900` (mV), `linkquality: 204` to `220` (LQI).
- **OpenBridge CLI `z2m_sensor` Fix (`src/cli.py`):** Exposed `'z2m_sensor'` (`Zigbee2MqttSensor`, already implemented in `src/adapters/mqtt.py`) in `choices` / `cmd_mqtt_read` / `cmd_mqtt_do` and deployed on W6:
  - `openbridge mqtt read --host 127.0.0.1 --port 1883 --family z2m_sensor --id snzb03p_motion` -> `read_only: True`, `READ_RC=0`
  - `openbridge mqtt do` (`--family z2m_sensor`, `--consent ALLOW`) -> refused `MQTT_REFUSED` (`DO_RC=2`)
  - Convenience helper deployed on W6: `C:\ProgramData\OpenBridge\read_snzb03p.cmd`
- **Retained-State Note:** `retain: true` was enabled right after the last `occupancy: true` payload; the next motion event (or timeout expiration) will publish the retained state for `openbridge mqtt discover` / `read`.

---

## 3. Boot Persistence & Service Operations

Unattended operation relies on one native Windows service plus three `SYSTEM`-level Scheduled Tasks triggered `AtStartup`. No interactive desktop session is required after reboot.

| Component | Mechanism | Identity | Trigger / Startup Type | Purpose |
| :--- | :--- | :--- | :--- | :--- |
| **`mosquitto`** | Windows Service | `LocalSystem` / Service Account | `Automatic` | Starts loopback MQTT broker (`127.0.0.1:1883`) before downstream bridges |
| **`OpenBridge_Zigbee2MQTT_Boot`** | Scheduled Task | `NT AUTHORITY\SYSTEM` | `AtStartup` | Launches Zigbee2MQTT `2.14.4` bound to `COM3` and `127.0.0.1:8080` |
| **`OpenBridgeServer_Boot`** | Scheduled Task | `NT AUTHORITY\SYSTEM` | `AtStartup` | Launches OpenBridge `0.7.0` API server on `http://127.0.0.1:18765` |
| **`BridgeClientLAN_Boot`** | Scheduled Task | `NT AUTHORITY\SYSTEM` | `AtStartup` | Maintains the LAN bridge client session for remote/peer orchestration |

### Reference Configuration Snippets

**Mosquitto Loopback Policy (`mosquitto.conf`):**
```ini
listener 127.0.0.1 1883
allow_anonymous true
