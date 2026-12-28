> **English** · [Français](07-heltec-wifi-lora-v4.fr.md)

# Use a Heltec WiFi LoRa 32 V4R8 with OpenBridge

**Time:** 15–25 minutes on first setup. **What you need:** a Heltec WiFi LoRa 32 V4R8 (`ESP32-S3R8` + `SX1262` + `KCT8103L` FEM, 868 MHz) with its 868 MHz stick antenna, a USB-C data cable, a Windows, Linux, or macOS PC running OpenBridge, Python 3 with `pyserial`, and ESP-IDF 5.5.6 if you are building the firmware from source.

With OpenBridge, the board acts as an end-to-end encrypted (`v5 sealed`) 868 MHz LoRa radio node and live OLED status display over USB or Wi-Fi—with automatic read-back verification, one-click Undo, EU868 radio guardrails, and a built-in `meshtastic_eu868_longfast` RF preset.

## Part 1 — Getting Started (No Soldering Required)

### 1. Unboxing and hardware safety

Open the kit and check the antenna connection **before** plugging the board into power:

1. **Attach the 868 MHz stick antenna to the IPEX connector next to the OLED screen.** That top-side IPEX port feeds the `SX1262` + `KCT8103L` sub-GHz LoRa radio.
2. **Never plug the 868 MHz antenna into the underside 2.4 GHz IPEX port** (used for Wi-Fi/BLE), and **never transmit LoRa packets without an 868 MHz antenna attached**—running the `KCT8103L` power amplifier into an open port risks damaging the RF front end.
3. **Leave the loose pin headers in the box.** The pin headers included in the kit do **not** need to be soldered to use the OLED display, onboard White LED, battery ADC, USB link, Wi-Fi link, or 868 MHz LoRa transceiver with OpenBridge.

### 2. USB and Wi-Fi power

The Heltec V4R8 supports two encrypted OpenBridge transports (`OpenBridge v5 sealed`, using `X25519` + `HKDF-SHA256` + `XChaCha20-Poly1305`):

- **USB-C to your PC (first setup, flashing, and USB bridge):** Plug the USB-C cable into your PC. This powers the board, exposes the built-in USB-Serial-JTAG port (for example `COM13` on Windows or `/dev/ttyACM0` on Linux) for flashing, and carries the encrypted OpenBridge link through `serial_gateway.py`.
- **Wireless Wi-Fi STA TCP (after one-time provisioning):** Once you save your Wi-Fi credentials and PC LAN address into the board's NVS via `heltec.set_wifi` (the password is stored only in NVS and is never echoed back), you can stop `serial_gateway.py` and keep the board plugged into **any 5 V USB-C power source**—or leave it plugged into your PC for power only—while OpenBridge talks to it directly over encrypted LAN Wi-Fi TCP (`port 9876`).

### 3. Safe controls from OpenBridge

Connect from Python using `HeltecLoraBridge` (`require_sealed=True` by default) and the safe `HeltecLora` wrapper:

```python
from src.adapters.heltec_lora import HeltecLora, HeltecLoraBridge, HeltecLoraTransport
from src.fabric.credential_vault import Vault

psk = Vault().get('windows-bridge-psk')
# Use '127.0.0.1' with serial_gateway.py (USB), or '<PC_LAN_IP>' for direct Wi-Fi STA TCP
bridge = HeltecLoraBridge(psk, '127.0.0.1', port=9876, require_sealed=True).start()
dev = HeltecLora(HeltecLoraTransport(bridge))
```

Every writable control reads the real hardware state back after applying a change and records the exact previous value for `undo()`:

- **OLED status display (`heltec.oled` / `oled_text`):** Push two lines of live status text (up to 21 characters on line 2) to the onboard SSD1306 screen, or run `dev.command('identify')` to flash `OPENBRIDGE / IDENTIFY` and turn on the LED.

```python
bridge.set_oled('OPENBRIDGE LIVE', 'v5 wifi 868MHz')
dev.command('oled_text', 'EU868 Ready')
```

- **Onboard White LED (`GPIO46`) with automatic read-back & Undo:**

```python
dev.set_reversible('led', 'on')   # writes GPIO46 and verifies read-back
dev.undo('led')                   # restores exact prior state
```

- **LoRa 868 MHz packet TX & reversible RF tuning:** OpenBridge enforces EU868 frequency bounds (`863–870 MHz`) and clamps SX1262 drive power to `-9..18 dBm` before any frame leaves your PC.

```python
dev.set_reversible('sf', 10)                       # verified SF change
dev.undo('sf')                                     # exact restore
dev.command('send_text', 'OpenBridge-868-Hello')   # 1..200 UTF-8 bytes
```

- **One-step `meshtastic_eu868_longfast` RF preset:** Switch the SX1262 to the Meshtastic EU868 LongFast physical layer (`869.525 MHz`, `SF11`, `BW250`, `CR 4/5`, sync word `0x24B4` for 8-bit `0x2B`), transmit, and restore `eu868_default` (`868.0 MHz`, `SF7`, `BW125`, `CR 4/5`, `private` `0x1424`) when done:

```python
bridge.lora_config(preset='meshtastic_eu868_longfast')
bridge.lora_send_text('Meshtastic-EU868-LongFast-Test')
bridge.lora_config(
    preset='eu868_default',
    freq_hz=868_000_000,
    sf=7,
    bw_khz=125,
    cr=5,
    sync_mode='private',
)
```

- **Least-privilege refusal:** Both the host adapter and firmware enforce a strict 12-method allowlist (`HELTEC_METHODS`). Arbitrary execution (`exec.run` / `run_job`) and remote firmware changes are refused immediately (`BridgeUnavailable` / `HeltecLoraBlocked`) before anything is sent over the link.

## Part 2 — Engineering and Developer Workflow

### 4. Build and flash the firmware

The native ESP-IDF agent (`ob-heltec-0.1`) lives in [`BridgeWindows-v4/agents/esp32-ob/heltec_v4/`](https://github.com/toskaman/BridgeWindows-v4/tree/main/agents/esp32-ob/heltec_v4) and targets **ESP-IDF 5.5.6** (`esp32s3`, 16 MB QIO Flash, 8 MB OPI PSRAM).

1. **Retrieve or set your Pre-Shared Key (`OB_PSK`):** OpenBridge reads the shared secret from the `windows-bridge-psk` entry in its local `Vault` (or the `OPENBRIDGE_WINDOWS_PSK` environment variable). Export that exact same value as `OB_PSK` before building—it is compiled into the firmware image and never committed to Git.
2. **Board revision flag (V4.2 only):** Leave `OB_HELTEC_GC1109` unset on V4R8 boards (`KCT8103L` FEM). Set `OB_HELTEC_GC1109=1` **only** when building for Heltec V4.2 boards using the `GC1109` FEM (which repurposes `GPIO46`).
3. **Windows UNC workspace note:** If your `BridgeWindows-v4` checkout sits on a network share (`\\server\share\...`), CMake and Ninja can fail on UNC build paths. Always pass a local temp build directory with `-B %LOCALAPPDATA%\Temp\heltec_v4_build`.

**Windows (`cmd.exe` inside an ESP-IDF 5.5.6 shell):**

```bat
cd /d <path-to-BridgeWindows-v4>\agents\esp32-ob\heltec_v4
set OB_PSK=<value-from-windows-bridge-psk-vault>
rem Optional for V4.2 GC1109 hardware only:
rem set OB_HELTEC_GC1109=1
idf.py -B %LOCALAPPDATA%\Temp\heltec_v4_build set-target esp32s3
idf.py -B %LOCALAPPDATA%\Temp\heltec_v4_build build
idf.py -B %LOCALAPPDATA%\Temp\heltec_v4_build -p COM13 flash
```

**Linux / macOS:**

```bash
cd <path-to-BridgeWindows-v4>/agents/esp32-ob/heltec_v4
export OB_PSK='<value-from-windows-bridge-psk-vault>'
# Optional for V4.2 GC1109 hardware only:
# export OB_HELTEC_GC1109=1
idf.py set-target esp32s3
idf.py build
idf.py -p /dev/ttyACM0 flash
```

### 5. USB serial gateway vs. direct Wi-Fi STA TCP

| Transport | Gateway process needed? | Bind IP on PC | Typical use case |
|---|---|---|---|
| **USB-Serial-JTAG (`COM13`)** | Yes (`serial_gateway.py`) | `127.0.0.1:9876` | Initial bring-up, NVS Wi-Fi provisioning, lowest ping jitter (`p50 ~2.0 ms`) |
| **Wi-Fi STA TCP** | No | `<LAN_IP>:9876` | Untethered placement near a window/antenna using any 5 V USB-C supply (`p50 ~4.9 ms`) |

**Option A — USB transport (`COM13`) + optional Wi-Fi provisioning:**

Start the serial gateway in terminal 1:

```bash
python agents/esp32-ob/serial_gateway.py --serial-port COM13 --forever - 127.0.0.1:9876
```

Run the live hardware smoke test in terminal 2 (add `--wifi-ssid`, `--wifi-pass`, and `--wifi-host <LAN_IP>` once to store Wi-Fi credentials in NVS over the sealed USB link):

```bash
python -m dev.heltec_live_smoke --bind-ip 127.0.0.1 --port 9876 \
  --wifi-ssid "YourSSID" --wifi-pass "YourWiFiPassword" --wifi-host <LAN_IP>
```

**Option B — Direct Wi-Fi STA TCP (with Meshtastic EU868 LongFast RF test):**

Stop `serial_gateway.py`, reset or power-cycle the board (powered from any 5 V USB-C adapter or PC USB port), and listen directly on your PC's LAN IP:

```bash
python -m dev.heltec_live_smoke --bind-ip <LAN_IP> --port 9876 --meshtastic-test
```

The smoke test verifies the `v5 sealed` handshake, 10 `sys.ping` round-trips, `sys.diag`, `heltec.info`, `lora.status`, reversible LED and `SF9 -> SF10 -> SF9` Undo, OLED output, 868 MHz default TX, the `meshtastic_eu868_longfast` RF preset + TX + clean restore to `eu868_default`, `lora.poll`, and client-side refusal of `exec.run`.

### 6. Troubleshooting and hardware notes

- **`Vext_Ctrl = GPIO40` OPI PSRAM pin shift (V4R8 vs. earlier boards):** On the Heltec V4R8, `GPIO33–GPIO37` are reserved for the 8 MB Octal (OPI) PSRAM. Consequently, `Vext_Ctrl` is moved to **`GPIO40` (active LOW)**, `VGNSS_Ctrl` to `GPIO42`, the White LED to `GPIO46`, `VBAT ADC` to `GPIO1`, SSD1306 I2C/reset to `GPIO17 / GPIO18 / GPIO21`, and SX1262 SPI/control to `GPIO8–GPIO14`. On V4.2 boards, `GPIO46` is shared with the `GC1109` FEM—build with `OB_HELTEC_GC1109=1` on V4.2 so LED toggles do not disrupt FEM control.
- **`KCT8103L` FEM bring-up sequence:** The `KCT8103L` front-end module must be powered and enabled in order: drive **`VFEM_Ctrl = GPIO7` HIGH** and **`FEM_CSD = GPIO2` HIGH** *before* initializing the `SX1262` (`PA_CTX = GPIO5`). Skipping this order causes radio init failures (`sx1262_ok=False` or non-zero `device_errors`); proper sequencing yields `sx1262_ok=True`, `device_errors=0`, and `chip_status=82`.
- **EU868 ERP and duty-cycle limits:** ETSI EN 300 220 sets different limits by sub-band—for example **14 dBm ERP / 1% duty cycle** in `868.0–868.6 MHz` (`eu868_default`) and **27 dBm ERP / 10% duty cycle** in `869.4–869.65 MHz` (`meshtastic_eu868_longfast` at `869.525 MHz`). Because the `KCT8103L` PA adds gain after the SX1262, OpenBridge clamps `sx_power_dbm` to `-9..18 dBm` and blocks out-of-band frequencies (`863–870 MHz`). Choose `sx_power_dbm` conservatively for your sub-band and antenna gain, and respect duty-cycle limits.

| Symptom | Likely cause and fix |
|---|---|
| `Timed out waiting for Heltec agent` over USB | Confirm the COM port (e.g. `COM13`) and ensure `serial_gateway.py` is running and no serial monitor or `idf.py monitor` holds the port. |
| `Timed out waiting for Heltec agent` over Wi-Fi | Verify `--bind-ip` matches the `host` stored via `heltec.set_wifi`, allow inbound TCP `9876` on your LAN firewall, and ensure `serial_gateway.py` is stopped so the board falls back to Wi-Fi STA. |
| `No PSK in Vault("windows-bridge-psk")` or sealed handshake failure | Ensure `OB_PSK` used at compile time matches `Vault().get('windows-bridge-psk')` (or `OPENBRIDGE_WINDOWS_PSK`). |
| CMake/Ninja path errors on Windows | Pass `-B %LOCALAPPDATA%\Temp\heltec_v4_build` to `idf.py` when building from a UNC network path. |
| OLED stays dark or `sx1262_ok=False` | Check that the V4R8 pin map (`Vext=GPIO40` active LOW, `GPIO7`/`GPIO2` FEM init before SX1262) is active and that the 868 MHz antenna is seated on the top IPEX connector next to the OLED. |
| `BridgeUnavailable` on `exec.run` | Expected behavior—arbitrary shell execution is intentionally blocked by `HELTEC_METHODS`. |

## Evidence and references

- Day 1 real-hardware verification log (`2026-12-09`, USB `COM13` + Wi-Fi STA TCP + Meshtastic EU868 LongFast): [heltec-v4r8-09dec.md](../evidence/heltec-v4r8-09dec.md)
- Partner overview & capability matrix: [Heltec Automation × OpenBridge](../partners/HELTEC.md)
- Hardware & RF engineering notes: [Engineering & R&D Technical Feedback](../partners/heltec/TECHNICAL_FEEDBACK.md)
