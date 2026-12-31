# ChinaPC / SZBOX W6 — Permanent Windows 10 Pro OpenBridge Host Guide

- **Role:** Always-on Local Smart-Home Gateway (Mode A — Windows 10 Pro Native Host)
- **Validated Date:** 2026-12-18 (`21:05` benchmark & test campaign)
- **Target Hardware:** ChinaPC / SZBOX W6 (`DESKTOP-MO9NGSS`, `Intel Celeron N3450 @ 1.10GHz`, BIOS `HL0201` / `2026-09-14`, `5993.4 MB` OS-visible RAM, `ShiJi 128GB SATA SSD`, Sonoff ZBDongle-E on `COM3`)
- **Related Documentation:**
  - Partner Overview: [CHINAPC.md](../CHINAPC.md)
  - OEM / R&D Technical Feedback: [TECHNICAL_FEEDBACK.md](TECHNICAL_FEEDBACK.md)
  - Windows 10 Bring-Up Report: [windows10/W6_WINDOWS10_REPORT.md](windows10/W6_WINDOWS10_REPORT.md)
  - R&D Hardware Benchmark JSON: [w6_rd_benchmark_2026-12-18.json](windows10/logs/w6_rd_benchmark_2026-12-18.json)
  - Verified Hardware Evidence Record: [chinapc-w6-18dec.md](../../evidence/chinapc-w6-18dec.md)

![ChinaPC W6 Dual-Mode Architecture](../../assets/partners/chinapc-w6-architecture.svg)

---

## 1. Architecture Overview (Mode A — Permanent Windows 10 Pro Host)

In **Mode A**, the ChinaPC / SZBOX W6 runs directly on **Windows 10 Pro `22H2` (`19045.6466`)** as a dedicated local automation appliance without virtualization overhead. All core control-plane services bind strictly to **loopback (`127.0.0.1`)** by default, isolating the MQTT broker, Zigbee2MQTT UI, and OpenBridge API from unsolicited LAN traffic while a dedicated LAN bridge client manages controlled upstream connectivity.

### Key Architectural Constraints

- **No Local 30B LLM / Ollama Workload:** Because the W6 exposes **`5993 MB` of OS-visible RAM** (`4 × 1.5 GB` physical), running local multi-billion-parameter LLMs (such as 30B Ollama models) is out of scope on this host. Keep local compute dedicated to deterministic automation, MQTT routing, Zigbee coordination, and lightweight local TTS (`piper-tts` / `onnxruntime`), offloading heavy LLM inference to a remote workstation or cloud endpoint.
- **No Hyper-V / VM Layer:** Verified Windows 10 feature state on W6 is `HYPER_V=Disabled`, `WSL_FEATURE=Disabled`, `docker=MISSING`. For permanent use, do not wrap OpenBridge or Home Assistant inside Hyper-V or VirtualBox on this unit; memory and low-power x86 SoC budgets are best served by native Mode A (Windows 10 Pro) or dedicated bare-metal Mode B (see Section 5). **Exception since 2026-12-30:** a Home Assistant OS virtual machine (VirtualBox, started on demand) is used for the first functional tests, as agreed with ChinaPC. Its cost for OpenBridge is measured in the [record](../../evidence/chinapc-haos-vm-30dec.md).
- **Standardized System Paths:** Keep operational repositories, runtime configs, and logs in machine-wide directories (`C:\OpenBridge\`, `C:\ProgramData\OpenBridge\`, `C:\Zigbee2MQTT\`) rather than user-profile folders so `SYSTEM` boot tasks run reliably with zero interactive login.

---

## 2. Verified Installed Software Stack (2026-12-18)

Every component below was installed, executed, and verified live on `DESKTOP-MO9NGSS` on `2026-12-18` (see [chinapc-w6-18dec.md](../../evidence/chinapc-w6-18dec.md) for raw telemetry):

| Layer | Component | Verified Version / Build | Install Path / Service Binding | Key Runtime Parameters & Status |
| :--- | :--- | :--- | :--- | :--- |
| **OS** | Windows 10 Pro | `22H2` (`19045.6466`) | `ShiJi 128GB SATA SSD` (`119.24 GB`) | Upgraded from `21H2 (19044.1415)`; `0` PnP errors; `156.19 MB/s` `fsync` write / `740.51 MB/s` OS-cached read |
| **USB Driver** | Silicon Labs CP210x | `11.5.0.417` (`oem40.inf`) | `COM3` (`10C4:EA60`, `Port_#0002.Hub_#0001` on `USB\ROOT_HUB30`) | `ProblemCode=0`; drives Sonoff ZBDongle-E (`EmberZNet 7.4.4.0` / `EZSP v13`); USB 2.0 extension recommended |
| **Toolchain** | Git | `2.56.1.2` | System `PATH` | Repository management for `C:\OpenBridge\` |
| **Toolchain** | Python (x64) | `3.14.11` | System `PATH` | Hosts OpenBridge editable install & runtime |
| **Toolchain** | Node.js / pnpm | `v24.24.0` / `11.26.0` | System `PATH` | Hosts Zigbee2MQTT runtime & dependency tree |
| **MQTT Broker** | Eclipse Mosquitto | `2.1.4` | Windows Service `mosquitto` (`Automatic`) | As validated 2026-12-18: strict loopback `127.0.0.1:1883`, `allow_anonymous true` on loopback only. Since 2026-12-22 the bench W6 also has a LAN listener on `1883` with per-user login and an access list |
| **Zigbee Bridge** | Zigbee2MQTT | `2.14.4` (`zigbee-herdsman 11.3.0`, `zigbee-herdsman-converters 26.139.0`) | `C:\Zigbee2MQTT\` / UI `127.0.0.1:8080` | `COM3`, `adapter: ember`, `baudrate: 115200`, `rtscts: false`, `channel: 25`, `panId: 55072`, `permit_join: false` |
| **Gateway Core** | OpenBridge | `0.7.0` (`main` commit `4b634e2`) | `C:\OpenBridge\` / `http://127.0.0.1:18765` | `pip install -e ".[all]"` (`bleak`, `tinytuya`, `pillow`, `cryptography`, `piper-tts`, `onnxruntime`); strict loopback |

### Verified Runtime Health, Latencies & Test Campaign (`2026-12-18 21:05`)

- **R&D Benchmark Artifact (`REAL_HARDWARE`):** [w6_rd_benchmark_2026-12-18.json](windows10/logs/w6_rd_benchmark_2026-12-18.json) (`chinapc-w6-rd-benchmark-v1`, `measured_at_utc: 2026-12-18T20:03:28Z`).
- **Platform Envelope (Live Stack Running):**
  - **CPU & Thermal:** `Intel Celeron N3450 @ 1.10GHz` (`4C/4T`, `1101 MHz`), idle `0% / 1.21% / 0.14%`, `ACPI\ThermalZone\TZ01_0 = 47.1 °C`, `Balanced`, `hiberfil_present: false`, `battery_present: false`.
  - **RAM Footprint:** **`2662.3 MB` used (`44.4%`) / `3331 MB` free** (of `5993.4 MB` OS-visible RAM; `pagefile: 960 MB` allocated / `363 MB` used; earlier `20:25` check measured `2884 MB` used / `3110 MB` free).
  - **Storage (`ShiJi 128GB SATA SSD`, not eMMC):** `C:` NTFS `118.35 GB` (**`32.89 GB` used / `85.46 GB` free**); 16 MB sequential bench **`156.19 MB/s`** `fsync` write / **`740.51 MB/s`** OS-cached read.
  - **System Health & Security:** `0` PnP errors; `Defender=True / RealTime=True`, firewall `1/1/1`; `Secure Boot: False`, `TPM: present=false` (`4/4` System Log errors in 24h = `Microsoft-Windows-TPM-WMI 1801`).
- **Live Service Footprint & Latency (`n=20` probes each, `20/20 OK`, `REAL_HARDWARE`):**
  - `openbridge-server` (`python.exe`): `5.99 MB` WS / `27.79 MB` private | HTTP `127.0.0.1:18765` (`200`, `46697 B`): `min=75.79 ms`, **`p50=76.72 ms`**, `p95=118.59 ms`, `max=152.28 ms`.
  - `zigbee2mqtt` (`node.exe`): `14.3 MB` RSS (`0.2385%`, `uptime=605s`, MQTT `connected=true`, `queued=0`) | HTTP `127.0.0.1:8080` (`200`, `886 B`): `min=31.34 ms`, **`p50=32.05 ms`**, `p95=35.2 ms`, `max=38.01 ms`.
  - `mosquitto.exe`: `9.37 MB` WS / `2.97 MB` private | TCP `127.0.0.1:1883`: `min=1.39 ms`, **`p50=1.43 ms`**, `p95=1.55 ms`, `max=16.37 ms`.
  - MQTT pub/sub RTT (OpenBridge `mqtt.Client`, includes `poll(timeout=0.05)`): `min=50.08 ms`, **`p50=62.5 ms`**, `p95=62.71 ms`, `max=64.59 ms`.
- **Live OpenBridge CLI Checks on W6 (`REAL_HARDWARE`):**
  - `openbridge doctor` -> `RC=0` (`required_global: READY`); `openbridge test smoke` -> `RC=0`.
  - `openbridge ha status` -> `RC=0` (`connected: False`, no live HA OS host attached yet).
  - `openbridge mqtt discover` -> `RC=0` (`count: 0`, awaiting next retained message on `snzb03p_motion`).
  - `openbridge mqtt read --family z2m_sensor --id snzb03p_motion` -> `RC=0` (`read_only: True`); `openbridge mqtt do --family z2m_sensor ... --consent ALLOW` -> `RC=2` (`MQTT_REFUSED`).
- **Automated Test Suites (`LOOPBACK / EMULATED` HA & MQTT):**
  - **Directly on W6 (`263/263 PASS`, `0` fail, `0` error):** 10 core suites (`test_mqtt`, `test_mqtt_z2m_sensors`, `test_sonoff_door_plug`, `test_mqtt_cli`, `test_home_assistant`, `test_ha_ingest_interop`, `test_ha_say`, `test_ha_soak`, `test_w6_eval`, `test_w6_eval_emulated`) `150/150` (`61.988s`), Sawatell E2E `10/10` (`16.033s`), AirGradient HA `91/91` (`40.713s`), `test_flagship_chain` + `test_chaos_network` + `test_no_local_leaks` `12/12` (`45.857s`).
  - **Dev Workstation Parity (`291/291 PASS`):** `150/150` (`56.391s`), `10/10` (`15.292s`), `91/91` (`35.215s`), plus `40/40` (`8.703s`: `test_flagship_chain`, `test_chaos_network`, `test_watch_vacuum_chain`, `test_hardware_api`, `test_f90_http_harden`, `test_refusal_channel`).
  - **Still `not run`:** real bare-metal Home Assistant OS (`issue #243`, Zigbee door sensor + smart plug, mains outages, Day 14 / Day 30; done from a USB drive on `2026-12-31`, [record](../../evidence/chinapc-phase3-31dec.md), not on the internal disk) and capture of a new retained message on `zigbee2mqtt/snzb03p_motion`.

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
| **`mosquitto`** | Windows Service | `LocalSystem` / Service Account | `Running` / `Automatic` | Starts loopback MQTT broker (`127.0.0.1:1883`) before downstream bridges |
| **`OpenBridge_Zigbee2MQTT_Boot`** | Scheduled Task | `NT AUTHORITY\SYSTEM` | `AtStartup` (`Running`) | Launches Zigbee2MQTT `2.14.4` bound to `COM3` and `127.0.0.1:8080` |
| **`OpenBridgeServer_Boot`** | Scheduled Task | `NT AUTHORITY\SYSTEM` | `AtStartup` (`Running`) | Launches OpenBridge `0.7.0` API server on `http://127.0.0.1:18765` |
| **`OpenBridgeAgentSupervisor`** | Scheduled Task | `NT AUTHORITY\SYSTEM` | `AtStartup` (`Running`) | Keeps exactly one LAN bridge agent. Since 2026-12-30 it replaces `BridgeClientLAN_Boot` (disabled), which started a second agent with the same name |

### Re-running the installers

- `w6_install_openbridge_host.ps1` keeps an existing `mosquitto.conf` byte for byte (for example an authenticated LAN listener). It writes the loopback policy below only when the file has no active line.
- One server task only: this installer registers `OpenBridgeServer_Boot`, `harden-openbridge-host.ps1` registers `OpenBridge-Server`. Each stops before any change if the other task exists. To switch, pass `-ReplaceServerTask` with the data folder to use (`-DataDir`, or `-UserDataDir` for the second script).
- One data folder: the choice is stored in the machine variable `OPENBRIDGE_DATA_DIR` and used by the server, the motion light and the device monitor.

### Reference Configuration Snippets

**Mosquitto Loopback Policy (`mosquitto.conf`):**
```ini
listener 1883 127.0.0.1
allow_anonymous true
