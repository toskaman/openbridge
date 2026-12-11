# Heltec WiFi LoRa 32 V4R8: second UTC-day Wi-Fi sealed session (2026-12-11)

Board: Heltec WiFi LoRa 32 V4R8 (`ESP32-S3R8`, 16 MB QIO flash, 8 MB OPI PSRAM, `SX1262` + `KCT8103L` FEM).
Firmware: `ob-heltec-0.1` (ESP-IDF 5.5.6), OpenBridge v5 sealed.
Host: Windows PC on the same LAN, TCP listener on port `9876`.
Run time: `2026-12-11T16:04:01Z` (17:04 local, UTC+1).
Prerequisite: the Bluetooth antenna was removed; no BLE scan was made. No LoRa transmission was requested.

## What was tested

The board was already associated to Wi-Fi and connected as a TCP client. The PET RIFT bridge of another
project held port `9876`; it was stopped temporarily with owner approval, the OpenBridge smoke test bound the
PC LAN address on `9876`, and the PET RIFT bridge was restarted afterwards. The Heltec reconnected to it. This
is a bench procedure, not a Heltec defect.

~~~sh
python -m dev.heltec_live_smoke --bind-ip <pc-lan-ip> --port 9876 --timeout 45 --send-text ''
~~~

`--send-text ''` suppresses the optional LoRa TX. This run therefore tests the sealed control plane, device
telemetry and reversible settings, not RF range.

## Observed results

| Check | Result |
|---|---|
| Transport | Wi-Fi STA TCP, `channel: sealed`, `require_sealed=True` |
| Agent hello | `version=4.0.0`, `arch=xtensa-e`, `agent_id=HELTEC-V4R8` |
| `sys.ping` (n=10) | `p50=5.54 ms`, `max=22.19 ms` |
| `sys.diag` | ESP32-S3, 2 cores, 327680 B RAM, 200000 B available |
| `heltec.info` | `board=heltec_wifi_lora_32_v4_r8`, `chip=esp32s3`, `fw=ob-heltec-0.1`, `transport=wifi`, `v5_selftest=0`, `sx1262_ok=true`, `fem_chip=KCT8103L`, `vbat_mv=3660`, `flash=16MB`, `psram=8MB_OPI`, `uptime_ms=2512924` |
| LED | off → on, `verified=true`, `reversible=true`; Undo restored `off`, `exact=true` |
| OLED | `set_oled` returned `ok=true` (set, not visually observed) |
| LoRa spreading factor | 9 → 10, `verified=true`; Undo restored 9, `exact=true` |
| `lora.status` | 868.000 MHz, SF9, BW125, CR5, 10 dBm, private sync `0x1424`, `tx_count=0`, `rx_count=0`, `crc_err_count=0`, `device_errors=0`, `chip_status=82` |
| `lora.poll` | Empty queue |
| `exec.run` | Refused before the wire: `BridgeUnavailable method not allowed: exec.run` |

The redacted console output is in [heltec-v4r8-wifi-11dec-output.txt](heltec-v4r8-wifi-11dec-output.txt).

## Does it count as Day 2?

**No, not as a badge-qualifying Day 2 run.** It is a real session on a second UTC date (`2026-12-11`, distinct
from `2026-12-09`), but `VERIFIED.md` requires each counted run to name an **independent oracle**: a check made
without trusting OpenBridge, such as a photo or screen dump, a vendor app, a serial-console transcript, a second
node/RF receipt, or a power measurement.

This session has only the same PC-side OpenBridge Wi-Fi listener and the board's own `heltec.info` /
`lora.status` read-back. The OLED was set but not visually observed; there is no serial-console transcript,
second board, RF transmission, photo or power measurement. The `exec.run` refusal is a client-side policy check.
The same-channel read-back proves the sealed session and reports device state, but it is not an independent
observation of the physical result.

The registry therefore keeps this session as `UNVERIFIED`, not `VERIFIED`. `verified_label.py` still sees:

- **4 qualifying real-hardware runs**
- **1 UTC day** (`2026-12-09`)
- **17 distinct operations**

The badge remains pending because the second-day run is not qualifying. The absence of LoRa TX is **not** the
blocker: the 9 December runs cover RF, and the rule does not require every run to repeat it. The blocker is the
missing independent oracle.

To change the outcome, record a new qualifying run on a second UTC day with a genuine independent observation.
Do not change this run to `VERIFIED` or grant the badge by hand.

## Cross-device context

This session was part of the same bench as the Shelly H&T Gen3 → OpenBridge → Android Companion test and the
CrowPanel attempt. The full receipt is in
[wifi-cross-device-11dec.md](wifi-cross-device-11dec.md).

## Limitations

- No independent oracle; the same OpenBridge Wi-Fi channel provides both control and read-back.
- No LoRa RF transmission, antenna test or range measurement in this run.
- One board; the dual-node OTA and stock-Meshtastic interop were not repeated.
- The serial USB path was not used; the board was powered over USB and carried data over Wi-Fi.
- The OLED was set but not visually observed.
- The run used a temporary release of port `9876` from another project's bridge; the bridge was restored.
