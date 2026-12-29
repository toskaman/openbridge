# ESP32-H2 on the Elecrow CrowPanel: Matter and Thread notes

> **Status: blocked. On our CrowPanel, every function-switch position the module needs turns the board off. Elecrow
> shipped a replacement panel (receipt not confirmed). The module is flashed and the probe firmware is ready; no test
> on this page has passed.**
> This page is filled in as the tests run on the real module. Promised to [Elecrow](https://www.elecrow.com)
> (see [ELECROW.md](../ELECROW.md)); tracked in [partners.json](../partners.json).

Hardware: [Elecrow CrowPanel Advance 4.3-inch HMI (ESP32-S3)](https://www.elecrow.com/crowpanel-advance-4-3-hmi-esp32-800x480-ai-display-ips-touch-artificial-intelligent-screen.html)
with the ESP32-H2 wireless module (IEEE 802.15.4: Thread, Zigbee).

## What will be tested

| # | Test | Pass condition |
|---|---|---|
| 1 | Module detected by the CrowPanel firmware | H2 answers over the module interface; firmware version read back |
| 2 | Thread network | H2 joins or forms a Thread network; role and partition ID read back |
| 3 | Thread Border Router path | An IPv6 device on Thread is reachable from the OpenBridge PC |
| 4 | Matter commissioning over Thread | A Matter-over-Thread device is commissioned; its descriptor clusters are read |
| 5 | Matter control with read-back | On/Off (and Level where available) changed by OpenBridge, then read back from the device |
| 6 | Refusal path | A command on a stale or unreachable device is refused with a reason, never reported as done |
| 7 | Zigbee (if supported by the module firmware) | A Zigbee light joins; on/off with read-back |
| 8 | Stability | Repeated on/off cycles with success rate and latency recorded (p50, p95) |

## Report format (once run)

For each test: date, firmware versions (CrowPanel, H2, ESP-IDF / Matter SDK), setup, result
(VERIFIED / FAILED / NOT SUPPORTED), raw evidence file, and what Elecrow could improve (documentation,
firmware, examples). Every passed run is also recorded in
[DEVICE_EVIDENCE.json](../../DEVICE_EVIDENCE.json) and appears in the
[hardware compatibility report](../../HARDWARE_TEST_MATRIX.md).

## Results

### Test 1, module detected: blocked (5 Dec 2026)

Setup: CrowPanel Advance 4.3 with the ESP32-H2 module on the wireless-module header, CrowPanel firmware
`ob-crowpanel-0.1` with the `wm.probe` and `wm.passthrough` diagnostics (BridgeWindows-v4,
[`agents/esp32-ob/crowpanel`](https://github.com/toskaman/BridgeWindows-v4/tree/main/agents/esp32-ob/crowpanel)), run from the PC over USB.

Wiring (Elecrow schematics V1.0 to V1.3): the function switch K1 drives SEL0/SEL1 of two CH486F muxes. On `01`
(S1 off, S0 on), ESP32-S3 GPIO19 and GPIO20 go to the module header (UART1, 460800 baud in Elecrow's Thread
example, the module running `ot_rcp` on its default UART); on `00` they go to the on-board microphone.

What was found, in order:

1. The probe (OpenThread CLI `state` and a Spinel `NCP_VERSION` request, both orientations, 115200 and 460800 baud)
   got no answer. The 4 bytes `f4 f8 fd fe` seen in one configuration came back identically with two different
   module firmwares, so they are a measurement artefact, not a reply.
2. CrowPanel firmware fix: GPIO19/20 are also the ESP32-S3 native USB pins and the USB Serial/JTAG peripheral was
   left on (ESP-IDF default), which can keep UART1 off those pads. It is now turned off and the pads released.
3. The module's factory firmware, read back over its own USB-C and kept as a backup, is Espressif's `esp_ot_cli`
   example (ESP-IDF v5.4, built 22 May 2025) with its console on USB only, so it never talks on the header.
   It was replaced by Espressif's `ot_rcp` (UART0 default pins, 460800 baud, same settings as Elecrow's example),
   written and verified with esptool. The module must be off the CrowPanel while its USB-C is used: powered both
   ways, it dropped off the USB bus.
4. The function switch had been on `00` during every probe, so the module was never connected. Setting S0 or S1
   to ON, with or without the module fitted, turns the whole board off (screen and LEDs dark, ESP32-S3 silent,
   only the USB-serial chip still visible); back to `00` it works again. In the schematic K1 only pulls SEL0/SEL1
   up to 3.3 V against 10 kOhm pull-downs, so this points to a fault on this board (switch or mux), reported to
   Elecrow, not something firmware can fix.

### ESPHome Spinel probe, prepared and not run (8 Dec 2026)

- **Correction (2026-12-28):** this note used to say the board fault was resolved in the `S1=0, S0=1` position of
  `DIS01943A v1.1`. No recorded run supports that, a video of the fault was sent to Elecrow the next day (2026-12-09)
  and a replacement panel was shipped, so the fault is treated as open.
- **Expected routing on a healthy board:** `S1=0, S0=1` connects ESP32-S3 `GPIO19`/`GPIO20` to the wireless-module
  header through the CH486F muxes. It also disconnects the on-board MIC/SPK path, so I2S audio is disabled in this
  firmware.
- **ESP32-H2 firmware requirement (`ot_rcp` off-board):** The module must be detached from the CrowPanel header and
  flashed over its own USB-C port with Espressif's `ot_rcp` firmware configured on default `UART0` at `460800` baud
  (replacing the factory USB-only `esp_ot_cli` image).
- **CrowPanel ESPHome firmware (`crowpanel-43.yaml`):**
  - Enabled `CONFIG_ESP_CONSOLE_SECONDARY_NONE: "y"` under `esp32.framework.sdkconfig_options` to release
    `GPIO19`/`GPIO20` from the ESP32-S3 USB-Serial/JTAG secondary console while keeping `logger` on `UART0`.
  - Added `uart:` (`id: uart_h2`, `tx_pin: GPIO19`, `rx_pin: GPIO20`, `baud_rate: 460800`, `rx_buffer_size: 1024`)
    with a small RX buffer to preserve internal DRAM for the 800x480 RGB LVGL framebuffer.
  - Added the Spinel HDLC-Lite probe (`script: h2_probe_spinel`) sending `PROP_VALUE_GET(PROP_NCP_VERSION)`
    (`7E 81 02 02 5E 80 7E`), validating the HDLC FCS (`0xF0B8`), and publishing `h2_online`, `h2_fw_version`,
    `btn_h2_probe`, a post-boot check (`on_boot` priority `-100`), and a compact clickable H2 status pill in the
    LVGL telemetry card.

Next step, once the replacement panel is on the bench: flash `crowpanel-43.yaml` to it with `S1=0, S0=1` and the `ot_rcp` ESP32-H2 module seated,
then confirm a valid `OPENTHREAD/...` Spinel reply to mark Test 1 `VERIFIED` (swap `GPIO19`/`GPIO20` in `uart_h2` if
the carrier wiring is inverted).
