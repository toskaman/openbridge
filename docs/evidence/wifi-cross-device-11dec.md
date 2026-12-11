# Cross-device Wi-Fi bench: Shelly H&T Gen3, Heltec WiFi LoRa 32 V4R8, Android Companion and CrowPanel (2026-12-11)

This report records what was actually observed on the bench on 11 December 2026. It does not replace the
December 5–6 CrowPanel evidence, and it does not upgrade any device badge. Values marked **PASS** came from a
real device on this bench. Values marked **BLOCKED**, **UNVERIFIED** or **PENDING** are reported as such.

## Environment

| Item | Value |
|---|---|
| Host | Windows PC on the 2.4 GHz LAN, OpenBridge server on port 18765 |
| Bluetooth | USB Bluetooth antenna removed before the run; no BLE scan, no GATT read |
| LoRa RF | No LoRa transmit was requested; the 868 MHz antenna was not used |
| Shelly | H&T Gen3, model `S3SN-0U12A`, firmware `1.4.5`, USB-C power |
| Heltec | WiFi LoRa 32 V4R8, firmware `ob-heltec-0.1`, ESP32-S3, SX1262 + KCT8103L FEM |
| Companion | OpenBridge Companion `0.38.0` (versionCode 38), Android 12, SDK 32 |
| CrowPanel | Advance 4.3-inch ESP32-S3; COM7 present on the PC; no confirmed panel IP |

The private LAN addresses, the Shelly MAC, the Wi-Fi credentials and the relay keys are deliberately not
recorded here. The Shelly was woken with one short press on `SEt`; no device setting was changed.

## Verdict

| Test | Transport | Result |
|---|---|---|
| Shelly live HTTP RPC read | LAN HTTP RPC | **PASS**: 20.2 °C, 52.2 % RH, RSSI -46 dBm, USB, `fresh/awake` |
| Shelly mDNS discovery and fabric registration | mDNS `_shelly._tcp` | **PASS**: `_shelly._tcp` instance discovered and added to the graph |
| Shelly reading shown on the Companion | OpenBridge relay, AEAD1 | **PASS**: `VERIFIED`, `20.2°C · 52.2% · USB` on the Companion screen |
| Heltec sealed Wi-Fi session | TCP 9876, v5 sealed | **PASS**: 10 pings, p50 5.54 ms, max 22.19 ms |
| Heltec reversible control | OpenBridge RPC | **PASS**: LED and SF read-back, exact Undo |
| Companion install | ADB | **PASS** after a direct ADB install; the server install endpoint returned a wrong diagnosis (see below) |
| Companion CPace pairing | ADB-forwarded relay | **PASS**: `cpace`, BLE off, AEAD1 later used |
| Companion control round trip | AEAD1 relay | **PASS**: long-press receipt; sensor action `VERIFIED` after mDNS registration |
| Second LAN Companion | LAN TCP 47800 | **UNVERIFIED**: TCP port open, but the stored relay did not answer a signed scan and did not acknowledge a layout |
| CrowPanel link | native TCP / ESPHome bridge 18799 | **BLOCKED**: `crowpanel_ip:null`; scan timed out; push had no target |
| 60-minute Shelly cadence | HTTP poll | **PENDING**: collector started at 16:49 local; no PASS claimed in this report |

## Protocol coverage

| Protocol / path | Exercised on 11 Dec 2026 | Result |
|---|---|---|
| Shelly local HTTP RPC | Yes | Live read with exact values |
| Shelly mDNS (`_shelly._tcp`) | Yes | Instance found; sensor registered in the fabric graph |
| Shelly MQTT / BTHome v2 | No | No broker/BTHome advertisement on this run; not claimed |
| BLE GATT | No | Bluetooth antenna removed by the owner; deliberately not exercised |
| Heltec v5 sealed TCP | Yes | Sealed session, pings, diagnostics, reversible controls |
| LoRa 868 MHz RF | No TX | Radio read back; no transmission, antenna/RF claim |
| Companion AEAD1 relay | Yes | Pairing, control delivery, long-press receipt, screen |
| CPace code pairing | Yes | Code shown on the Companion and confirmed on the PC |
| ADB | Yes | APK install, input injection and screenshot on the test phone |
| CrowPanel native TCP | No | No panel session; `crowpanel_ip: null` |
| CrowPanel bridge HTTP + token | Partial | Hub/status read; scan timed out and push had no target |

## 1. Shelly H&T Gen3

### 1.1 Live HTTP read

The sensor was asleep before the run: it did not answer ping or HTTP on its last known address. The owner pressed
`SEt` once. The OpenBridge adapter then read it over local HTTP RPC with no cloud account:

| Field | Value |
|---|---|
| Temperature | **20.2 °C** |
| Humidity | **52.2 %** |
| Wi-Fi RSSI | **-46 dBm** |
| External power | `true` (USB-C) |
| Battery | `0 %`, `0.01 V` — expected with external power on this unit; not an empty battery |
| Model / firmware | `S3SN-0U12A` / `1.4.5` |
| `reading_age_s` | `0` |
| `last_seen_utc` | `2026-12-11T16:14:41Z` |
| `freshness` / `sleep_state` | `fresh` / `awake` |
| `source_transport` | `http_rpc` |

The adapter returned the same values in its normalized facts. No value was fabricated during the earlier
timeouts; the sensor was simply asleep and unreachable.

### 1.2 mDNS and fabric registration

A bounded mDNS browse found the `_shelly._tcp` service while the sensor was awake. Discovery added it to the
fabric graph with the `shelly_ht_g3_status` capability and the `_shelly._tcp` endpoint. This step matters for the
Companion path: the `companion_show_sensors` skill resolves sensors from the **fabric graph**, not from a direct
adapter call.

At run time the graph label came from the mDNS host name and contained the device MAC in clear text. That
contradicted the privacy statement; it was fixed after the run: when a Shelly mDNS label would expose the host
or MAC, it is now replaced by `Shelly H&T Gen3`, including the `_http._tcp` / `_shelly._tcp` merge. The fix is
unit-tested, not re-run live. See finding **S1**.

### 1.3 Companion sensor screen

A control bound to `companion_show_sensors` was installed on the paired Companion. The first long-press, before
the mDNS registration, returned:

~~~text
state: BLOCKED
reason: Read sensors: blocked
~~~

That was correct at the protocol level but not useful to the owner: the sensor was live, yet the skill could not
see it because the graph had no Shelly entry. After the live mDNS discovery, the same control returned:

~~~text
state: VERIFIED
reason: shellyhtg3-<redacted>: 20.2°C · 52.2% · USB
~~~

The Companion screen showed:

~~~text
CAPTEURS
Rafraîchir capteurs
shellyhtg3-<redacted> · 20.2°C · 52.2% · USB
~~~

The layout was addressed to the Companion that was being pressed only after `relay_id` was added to the control
parameters. Without it, the skill selected the first eligible Companion and delivered the screen to that relay
instead. That behavior is fixed: a press now pins its own relay, and a direct call with several online
Companions refuses with `AMBIGUOUS_RELAY`. See finding **S2**.

### 1.4 60-minute cadence

The collector was started at 16:49 local with:

~~~sh
python scripts/verify/shelly_cadence.py --host <shelly-lan-ip> --duration 3600 --interval 30 \
  --out <receipt.json>
~~~

It polls once every 30 s, records only successful HTTP reports, and saves a JSON receipt at the end. At the time
of this report the run had not produced a receipt and the sensor had been asleep until the manual `SEt` press.
**No `PASS` is claimed.** The acceptance criteria remain those in the partner guide: at least 10 reports in
60 minutes, median 300 s ± 10 %, largest gap ≤ 600 s, and honest `reading_age_s` during timeouts.

## 2. Heltec WiFi LoRa 32 V4R8

The Heltec was already associated over Wi-Fi and connected as a TCP client. Its TCP port 9876 was held by the
PET RIFT bridge of another project. That process was stopped temporarily with owner approval; the OpenBridge
smoke test bound the PC LAN address on port 9876; then the PET RIFT bridge was restarted and the Heltec
reconnected. This is a bench procedure, not a Heltec defect.

### 2.1 Sealed session

~~~text
CONNECTED: channel=sealed
hello: version=4.0.0, arch=xtensa-e, agent_id=HELTEC-V4R8
PING: n=10, p50=5.54 ms, max=22.19 ms
DIAG: ESP32-S3, 2 cores, 327680 B RAM, 200000 B available
INFO: board=heltec_wifi_lora_32_v4_r8, fw=ob-heltec-0.1, transport=wifi,
      v5_selftest=0, sx1262_ok=true, fem=KCT8103L, vbat=3660 mV,
      flash=16 MB, psram=8 MB OPI, uptime=2512924 ms
~~~

The session was v5 sealed. `exec.run` was refused before the wire:

~~~text
DISALLOWED_REFUSED: BridgeUnavailable method not allowed: exec.run
~~~

This run is also recorded in [heltec-v4r8-wifi-11dec.md](heltec-v4r8-wifi-11dec.md) as a real second UTC-day
session. It is **not** badge-qualifying: its oracle is the same OpenBridge Wi-Fi read-back, with no independent
observation. The Heltec badge stays pending (4 qualifying runs on one UTC day); no LoRa TX is not the blocker.

### 2.2 Reversible controls and LoRa state

| Check | Result |
|---|---|
| LED | off → on, `verified: true`, `reversible: true`; Undo restored `off`, `exact: true` |
| OLED | `set_oled` returned `ok: true` |
| Spreading factor | 9 → 10, `verified: true`; Undo restored 9, `exact: true` |
| LoRa status | 868.000 MHz, SF9, BW125, CR5, 10 dBm, private sync, `tx_count: 0`, `rx_count: 0` |
| Radio errors | `device_errors: 0`, `crc_err_count: 0`, `chip_status: 82` |
| RF transmit | **None**. `--send-text ''` suppressed the optional TX; no antenna/RF claim is made |

## 3. Android Companion

### 3.1 Install and transport

The Companion APK (`artifacts/companion/openbridge-companion.apk`, version 0.38.0) was installed successfully
with ADB on the test Android device (ALT-AL10, Android 12, SDK 32). The server install endpoint was also tried
with the ADB serial; it returned `DEVICE_UNAVAILABLE` and an `usb_authorization_pending` guide even though the
device was authorized. The endpoint expects the internal handle (`android-…`), which is discoverable in the
fabric graph's `handles` map. The direct install succeeded and the package reported `versionName=0.38.0`,
`versionCode=38`.

The Companion was reachable at the ADB-forwarded relay endpoint and reported:

| Field | Value |
|---|---|
| Relay | `relay-36a177851eb0` |
| Pairing | `cpace`, code shown on the phone and typed on the PC |
| BLE | `bluetooth_on: false`; Bluetooth scan/connect permissions `false` |
| Wi-Fi (declared) | connected through the test NAT address |
| mDNS | `false` |
| Direct sync | `false` |
| Capabilities | `remote_controls`, `controls_v3`, `cards`, `aead1`, `command_submit`, `bt_audio`, `audio_sink` |
| Modules | `sensors: false`, `full_control: false` |

**This is not evidence of a phone reachable directly over the LAN.** The relay was reached through ADB
forwarding; the app reported a NAT address and did not advertise mDNS. The separate LAN advertiser (`Phh-Treble
vanilla`, relay `relay-4429529b231c`, version 38) accepted a TCP connection on port 47800, but the server's stored
pairing did not answer a signed relay scan (`400 Invalid request or unknown device`) and its layout stayed
`acked: 0`. No LAN control of that second Companion is claimed.

### 3.2 Pairing and control receipt

The pairing used CPace; the six-digit code was shown on the Companion, entered on the PC, and never written to
this report. After pairing, the Companion showed `Appairé`, `Pas de BLE`, `relay-36a17785`, `relais :47800`,
the test NAT address, and the activity line `Paired with OpenBridge`.

A remote control was installed with `controls_v3` and triggered by a **long press** (the app explicitly ignores a
brief tap). The receipt recorded:

~~~text
gesture: long_press
skill_id: companion_show_sensors
state: VERIFIED
reason: shellyhtg3-<redacted>: 20.2°C · 52.2% · USB
~~~

A separate `device_facts` control targeting the graph key returned `BLOCKED` with
`no way to reach this device right now`; that route was not live over the Companion path. It is recorded as a
negative result, not hidden.

## 4. CrowPanel Advance 4.3

No new panel verification was obtained today.

| Check | Result |
|---|---|
| COM7 serial port | Present on the PC (CH340) |
| Bridge listener | Port 18799 listening; token configured; `crowpanel_ip: null` |
| Hub on the 18765 API | `device_count: 2` (the Companion and an offline emulator) |
| Direct `/crowpanel/hub` on 18799 | `device_count: 0`; no panel session |
| `/crowpanel/scan` | Timed out after 30 s |
| `/crowpanel/push_message` | `400` because no panel IP was known |
| Panel IP | Not confirmed. A host seen in ARP did not answer ping or HTTP and was not identified as the panel |

The 5–6 December USB/Wi-Fi panel results remain the last real CrowPanel evidence. This run neither confirms nor
invalidates them; the panel simply was not reachable from this session. The two listeners on 18799 and the
different hub counts (2 on 18765, 0 on 18799) also show that the bridge state is not consistent across server
instances; see finding **E1**.

## 5. Cross-device chain that did work

The verified chain was:

~~~text
Shelly H&T Gen3 (HTTP RPC + mDNS)
        │  live 20.2 °C / 52.2 % / USB
        ▼
OpenBridge fabric graph (shelly_ht_g3_status)
        │  companion_show_sensors, relay_id pinned
        ▼
Android Companion (AEAD1 relay)
        │  long-press receipt: VERIFIED
        ▼
Screen: shellyhtg3-<redacted> · 20.2°C · 52.2% · USB
~~~

This is the concrete multi-vendor result: a Shelly sensor, discovered by mDNS, read by OpenBridge, and displayed
on an Android Companion through an authenticated relay, with BLE disabled.

## 6. Findings and optimizations

| ID | Finding | Impact | Suggested change | Owner |
|---|---|---|---|---|
| **S1** | The Shelly graph label was built from the mDNS host name and exposed the MAC (`shellyhtg3-<mac>`) at run time | Contradicted the documented privacy guarantee | **Fixed after the run, unit-tested:** when a label would expose the host or MAC (prefixed, bare 12-hex, colon or hyphen forms), it is replaced by `Shelly H&T Gen3`, including the `_http._tcp` / `_shelly._tcp` merge; the host is hashed and the raw id/MAC is not stored. Not re-run live. Regression: `tests/unit/test_discovery.py` | OpenBridge |
| **S2** | `companion_show_sensors` without `relay_id` picked the first eligible Companion | A screen can be delivered to the wrong phone; the visible phone stayed unchanged | **Fixed after the run, unit-tested:** a press pins its own Companion `relay_id`; direct calls with several online Companions refuse with `AMBIGUOUS_RELAY` instead of guessing. Not re-run on two physical phones. Regression: `tests/unit/test_companion_show_sensors.py` | OpenBridge |
| **S3** | The sensor skill reads only the fabric graph, not a direct/linked sensor | A live reading was `BLOCKED` until mDNS discovery added the device | Let a successful direct read register/link the sensor; add a one-command `shelly link`; show "registered / not registered" in the UI | OpenBridge |
| **S4** | Server `companion-install` expects the internal `android-…` handle | Passing the ADB serial returns `DEVICE_UNAVAILABLE` and a misleading "approve USB debugging" guide | **Fixed after the run, unit-tested:** `/api/companion-install` accepts an ADB serial, a graph key or an existing handle and resolves it to the attached handle. Unknown targets return 404 `DEVICE_UNKNOWN`, unattached graph keys return 409 `DEVICE_UNAVAILABLE`, and only a real `unauthorized` ADB state gets the USB trust guide. Not re-run on a physical phone. Regression: `tests/unit/test_companion_install_target.py` | OpenBridge |
| **S5** | A stored LAN Companion pairing can be stale while mDNS still advertises it | `/api/relay-scan` returns `400`; a layout stays unacknowledged | Add a "stale pairing" state, a reachability probe with a clear error, and a one-click re-pair | OpenBridge |
| **S6** | The Companion's relay path was ADB-forwarded but the app declared Wi-Fi connected | "Wi-Fi phone" can be overclaimed | Report `transport: adb-forward / LAN / Wi-Fi` explicitly in the pairing result and UI | OpenBridge |
| **E1** | The CrowPanel bridge has no panel IP, while `/crowpanel/hub` and the 18765 API disagree | Operators cannot tell "no panel" from "panel ok" | **Fixed after the run, unit-tested:** `/api/v2/crowpanel/status` and `/crowpanel/hub` share one `health` object (`crowpanel_ip`, `last_scan`, `last_scan_at`, `state`, `reason`). A no-panel push returns 409 `NO_PANEL`, and a second listener cannot bind the bridge port. Not re-run on the physical panel. Regression: `tests/runtime/test_crowpanel_bridge.py` | OpenBridge / Elecrow |
| **E2** | The native panel path depends on `serial_gateway.py`, which lives outside this repository | A partner cannot reproduce the USB path from OpenBridge alone | Package a supported `python -m ... serial-gateway --port COM7` command, or document the exact external path and version | OpenBridge / Elecrow |
| **H1** | TCP 9876 is a single-consumer port with no ownership handshake | Another project silently holds the Heltec; an OpenBridge test cannot bind | Preflight the port, show the owning process, and offer a `--port`/lease workflow; document the temporary swap | OpenBridge |
| **C1** | The 5-minute USB cadence cannot be observed by HTTP polling alone | The sensor sleeps; a clean 60-minute run needs a wake or MQTT | Prefer MQTT with retained status for the Sawatell bench; keep HTTP as an on-demand read; document `SEt` and USB mode | Sawatell / OpenBridge |
| **C2** | The Companion sensor action blocks instead of showing a last-known value with age | Owner sees a red error while a cached value exists | Display cached data with `reading_age_s` and a clear `stale` label; never invent a value | OpenBridge |

## 7. Reproduction notes

- Shelly live read: wake with `SEt`, then use `ShellyHtG3(ShellyHtG3HttpTransport('<LAN address>')).facts()`.
- Shelly discovery: run a bounded mDNS browse for `_shelly._tcp` while the sensor is awake, then confirm the
  fabric graph contains `shelly_ht_g3_status`.
- Companion: install `artifacts/companion/openbridge-companion.apk`, pair with a code over the ADB-forwarded relay,
  install a `companion_show_sensors` control with an explicit `relay_id`, and **long-press** it.
- Heltec: stop the process holding 9876, run
  `python -m dev.heltec_live_smoke --bind-ip <PC LAN address> --port 9876 --timeout 45 --send-text ''`,
  then restore the original bridge. Do not transmit LoRa without a confirmed 868 MHz antenna.
- CrowPanel: connect the native panel and its serial gateway first; verify `crowpanel_ip` is not `null` before
  sending a message.

## 8. Limitations

- The 60-minute Shelly cadence run was still pending at the time of writing. The live read is a point measurement,
  not proof of the 5-minute schedule.
- The Companion run is an ADB-forwarded test, not a direct-LAN phone verification. The second LAN advertiser did
  not answer a signed scan.
- No CrowPanel panel session was established today; the last panel evidence remains 5–6 December 2026.
- No LoRa RF transmission was performed, so this report does not test range, antenna performance or Meshtastic.
- The Shelly battery values are the external-power artefact already documented: `0 %` and `0.01 V` while USB-C is
  connected.
