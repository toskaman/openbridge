# Turn an Elecrow CrowPanel into an OpenBridge control panel

> 🇫🇷 [Lire en français](06-crowpanel-control-panel.fr.md)

**Time:** 20 min the first time. **You need:** an
[Elecrow CrowPanel Advance 4.3-inch HMI](https://www.elecrow.com/crowpanel-advance-4-3-hmi-esp32-800x480-ai-display-ips-touch-artificial-intelligent-screen.html)
(ESP32-S3), its USB-C cable, a Windows, Linux or macOS PC with OpenBridge, Python 3 with `pyserial`, and
ESP-IDF 5.5.6 to build the firmware.

The panel shows up to 8 tiles, a list of up to 12 devices, and an Approve / Reject dialog. OpenBridge on the PC decides
what every tile does; the panel only draws and reports taps. It talks to the PC over its USB cable, nothing goes over
Wi-Fi.

## 1. Set the function switch

On the back of the panel, the two-position switch must be on **`0 0`** (both off, MIC&SPK). That is also the mode the
speaker and microphone use.

## 2. Build the firmware

The firmware is in [BridgeWindows-v4](https://github.com/toskaman/BridgeWindows-v4/tree/main/agents/esp32-ob/crowpanel).
Pick a long random pre-shared key (PSK); the same value goes into OpenBridge in step 5. It is compiled into the
firmware, never stored in the repository.

```bash
cd agents/esp32-ob/crowpanel
export OB_PSK='<your PSK>'
idf.py set-target esp32s3
idf.py build
```

On Windows `cmd.exe`, use `set OB_PSK=...`.

The firmware keeps `CONFIG_ESP_CONSOLE_NONE=y`, so the boot is quiet. With that setting, ESP-IDF does
not route UART0 to its pins: the ROM log still appears, then every application write is dropped.
`board_uart_init()` calls `uart_set_pin(UART_NUM_0, 43, 44, UART_PIN_NO_CHANGE, UART_PIN_NO_CHANGE)`
to put TX on GPIO43 and RX on GPIO44 (the CH340 USB-serial bridge). Keep that call. Without it, the
panel runs but stays silent and never connects.

## 3. Flash it

Plug the panel into the PC. It appears as a USB-serial port (CH340): `COM8` or similar on Windows, `/dev/ttyUSB0` on
Linux. Then:

```bash
idf.py -p COM8 flash
```

This replaces Elecrow's factory demo. Elecrow publishes the factory image in its
[CrowPanel Advance 4.3 repository](https://github.com/Elecrow-RD/CrowPanel-Advance-4.3-HMI-ESP32-S3-AI-Powered-IPS-Touch-Screen-800x480)
(`factory_firmware/`) if you want it back.

The panel reboots and shows **waiting for bridge** in the top bar.

## 4. Start the serial gateway

The gateway relays the panel's USB-serial bytes to OpenBridge:

```bash
python agents/esp32-ob/serial_gateway.py --serial-port COM8 --forever - 127.0.0.1:9876
```

It can be started before or after the panel. `--forever` keeps it waiting after a cable or reset.

## 5. Connect it from OpenBridge

```python
from src.adapters.crowpanel import CrowPanel, PanelLoop

panel = CrowPanel('<your PSK>', '127.0.0.1', port=9876).start()
```

The top bar turns green (**connected**). The link is encrypted (v5 sealed channel, keyed from the PSK) since
firmware built after 6 Dec 2026; `panel.channel` says `sealed`. Pass `require_sealed=True` to refuse an older panel
that only offers the authenticated v4 link. Building the firmware with `OB_REQUIRE_SEALED=1` makes the panel refuse a
master that does not take v5.

### Tiles

Bind each tile to a function that reads a state and a function that runs on a tap:

```python
loop = PanelLoop(panel, 'Living room', [
    {'id': 'lamp', 'label': 'Lamp', 'get_state': lamp_state, 'on_tap': toggle_lamp},
    {'id': 'pc', 'label': 'PC', 'get_state': pc_state, 'on_tap': wake_pc},
])
loop.run(stop_event)
```

### Devices list

Tap **Devices** in the top bar, or switch from OpenBridge:

```python
panel.set_devices([
    {'id': 'nas', 'name': 'NAS', 'kind': 'storage', 'state': 'online', 'detail': '42 ms'},
    {'id': 'tv', 'name': 'Living room TV', 'kind': 'tv', 'state': 'offline'},
], title='Home')
panel.set_view('devices')
```

States are `online`, `offline`, `busy`, `error` and `unknown`, each with its own colour.

### Approve on the screen

```python
if panel.approve('backup-1', 'Run the NAS backup?', 'Copies 120 GB to the USB disk', timeout_s=60):
    run_backup()
```

The panel shows the question with **Approve** and **Reject** and a countdown. Only a tap on Approve returns `True`;
Reject, the countdown, a lost link or a busy panel all return `False`. To use the panel as the approver of a workflow
step, call `approve_workflow_step(panel, workflow_id, step_id, router, store, title, text)`.

### Speaker and microphone

```python
panel.tone(880, ms=200)          # beep
panel.mic_level(ms=1000)         # {'rms': ..., 'peak': ..., 'dbfs': ...}
pcm = panel.record(ms=3000)      # 16 kHz mono 16-bit PCM bytes, for speech-to-text on the PC
```

### Wi-Fi mode (unplugged from PC USB)

Firmware `ob-crowpanel-0.2` supports dual transport (USB UART0 + Wi-Fi STA TCP). Provision Wi-Fi credentials in NVS once over the v5-sealed USB link (`password` is stored in NVS only and never echoed back):

```python
panel.set_wifi('YourSSID', 'YourWiFiPassword', host='<pc-lan-ip>', port=9876)
```

Then unplug USB from the PC (power the panel from any USB-C charger) and start `CrowPanel(psk, bind_ip='<pc-lan-ip>', port=9876, require_sealed=True)` directly on the PC's LAN IP (no `serial_gateway.py` needed). When USB serial is silent at boot or reconnect, the panel automatically connects to `<host>:<port>` over Wi-Fi using the same v5 X25519 + XChaCha20-Poly1305 channel.

## Troubleshooting

| What you see | What to do |
|---|---|
| Top bar says **PSK not set** | The firmware was built without `OB_PSK`. Build again with it set. |
| **waiting for bridge** never changes | Check the gateway is running on the right port: the COM number can change when you use another USB socket. |
| The port shows only the ROM boot log, then nothing | UART0 is not routed. With `CONFIG_ESP_CONSOLE_NONE=y`, keep the `uart_set_pin(UART_NUM_0, 43, 44, ...)` call in `board_uart_init()`. |
| **Link lost** | The gateway or OpenBridge stopped. With `--forever`, the gateway picks the panel up again by itself. |
| ESPHome version of the panel: it stopped reaching OpenBridge (port 18799), and the console says `No LAN listener: no token configured` | Since 6 Dec 2026 the PC needs the same token as the panel: put the value of `ob_hub_token` in `OPENBRIDGE_CROWPANEL_TOKEN` or the vault entry `crowpanel-bridge-token`, then restart OpenBridge ([how](../partners/ELECROW.md#esphome-panel-set-the-token-on-the-pc-required-since-6-dec-2026)). |
| Screen and LEDs stay dark | Put the function switch back to `0 0`. On our test unit any other position kept the board off ([details](../partners/elecrow/TECHNICAL_FEEDBACK.md)). |

What was checked on the real board is in the [evidence](../evidence/crowpanel-43-05dec.md). Thanks to
[Elecrow](https://www.elecrow.com) for the hardware ([partner page](../partners/ELECROW.md)).
