# ESP32-H2 on the Elecrow CrowPanel: Matter and Thread notes

> **Status: unblocked on replacement CrowPanel Advance 4.3" `V1.4` (received `2026-12-31`). Test 1 is VERIFIED on real
> hardware (`2027-01-01`, [evidence](../../evidence/elecrow-h2-v14-01jan.md)). Tests 2–6 are not run yet (require a
> host OpenThread Border Router and a physical Matter-over-Thread end device); Test 7 is not supported on `ot_rcp`;
> Test 8 has `20/20` Spinel RCP channel-toggle stability verified with Matter on/off cycles not run yet.**
> This page is filled in as the tests run on the real module. Promised to [Elecrow](https://www.elecrow.com)
> (see [ELECROW.md](../ELECROW.md)); tracked in [partners.json](../partners.json).

Hardware: [Elecrow CrowPanel Advance 4.3-inch HMI (ESP32-S3)](https://www.elecrow.com/crowpanel-advance-4-3-hmi-esp32-800x480-ai-display-ips-touch-artificial-intelligent-screen.html)
(`V1.4` replacement unit, MAC `98:c3:77:b1:e2:e8`) with the ESP32-H2 wireless module (IEEE 802.15.4: Thread, Zigbee).

## What will be tested

| # | Test | Pass condition | Status (`2027-01-01`) |
|---|---|---|---|
| 1 | Module detected by the CrowPanel firmware | H2 answers over the module interface; firmware version read back | **VERIFIED** (`2027-01-01`, [evidence](../../evidence/elecrow-h2-v14-01jan.md)) |
| 2 | Thread network | H2 joins or forms a Thread network; role and partition ID read back | Not run yet (`ot_rcp` delegates Thread MLE/IPv6 to a host `ot-cli` / `otbr-agent` stack) |
| 3 | Thread Border Router path | An IPv6 device on Thread is reachable from the OpenBridge PC | Not run yet (requires host `otbr-agent` on Linux/Docker) |
| 4 | Matter commissioning over Thread | A Matter-over-Thread device is commissioned; its descriptor clusters are read | Not run yet (requires a physical Matter-over-Thread end device on the bench) |
| 5 | Matter control with read-back | On/Off (and Level where available) changed by OpenBridge, then read back from the device | Not run yet (requires a physical Matter-over-Thread end device on the bench) |
| 6 | Refusal path | A command on a stale or unreachable device is refused with a reason, never reported as done | Not run yet on a Matter end device (Spinel `GET 0x7FFF` refusal verified in Test 1) |
| 7 | Zigbee (if supported by the module firmware) | A Zigbee light joins; on/off with read-back | **NOT SUPPORTED** on current `ot_rcp` image (`PROP_INTERFACE_TYPE = 3 = THREAD`) |
| 8 | Stability | Repeated on/off cycles with success rate and latency recorded (p50, p95) | **Partial**: Spinel RCP channel-toggle stability verified `20/20` (`p50 125.69 ms`, `p95 126.32 ms`, `max 127.67 ms`); Matter on/off cycles not run yet |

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

- **Historical note (2026-12-28):** this note used to say the first board's fault was resolved in the `S1=0, S0=1`
  position of `DIS01943A v1.1`. No recorded run supported that on the first unit, and a video of the fault was sent to
  Elecrow on `2026-12-09`. Elecrow sent a replacement `V1.4` panel (received `2026-12-31`), which resolved the
  hardware block (see Test 1 VERIFIED below).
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

### Test 1, module detected & RCP identity: VERIFIED (1 Jan 2027)

- **Date:** `2027-01-01` (`14:27:08Z` – `14:39:12Z`)
- **Result:** **VERIFIED** (`REAL_HARDWARE`)
- **Hardware:** Replacement Elecrow CrowPanel Advance 4.3" HMI **`V1.4`** (received `2026-12-31`, ESP32-S3 QFN56 rev
  v0.2, 16 MB flash, 8 MB PSRAM, MAC `98:c3:77:b1:e2:e8`) + Elecrow ESP32-H2 wireless module (`ot_rcp`). Official
  Elecrow `Eagle_SCH&PCB/1.4/ESP32 Display 4.3 inch V1.4.sch` is byte-for-byte identical to `V1.3.sch`. Factory 16 MB
  flash was backed up at `460800` baud before flashing
  (`SHA-256 FC733FC72E92538B408F94335E5A3451091D9D689B17A47E19A2BC3505FEF2C1`).
- **Switch & header verified from schematic:** Function switch `K1` (`DSHP02TS-S`) lever `1` = `SEL1` (`S1`),
  lever `2` = `SEL0` (`S0`); mode `0 1` (WM / ESP32-H2) = lever `1` OFF, lever `2` ON. Header `J12` pin 1 =
  `IO19_RX_IRQ`, pin 2 = `IO20_TX_CE`, pin 3 = `3V3_OUT` (switched by `Q8`), pin 4 = `GND`. Both `K1 = 0 0` and
  `K1 = 0 1` (with the H2 module seated) keep the display and PWR LED ON on `V1.4`.
- **Firmware:** CrowPanel `ob-crowpanel-0.2` (UI strings sanitized to pure ASCII for LVGL built-in Montserrat 20/28
  fonts); ESP32-H2 `openthread-esp32/-; esp32h2;  2026-12-08 13:01:36 UTC`.
- **Raw evidence:** [summary record](../../evidence/elecrow-h2-v14-01jan.md) ·
  [`wm_probe.json`](../../evidence/elecrow-h2-v14-01jan/wm_probe.json) ·
  [`spinel_t1_results.json`](../../evidence/elecrow-h2-v14-01jan/spinel_t1_results.json) ·
  [`spinel_v2_results.json`](../../evidence/elecrow-h2-v14-01jan/spinel_v2_results.json).

Measured results:

1. **`wm.probe` (`COM10`):** `rx=19, tx=20, baud=460800` -> `spinel=61`, `verdict="spinel"`, decoded prefix
   `openthread-esp32/-; esp32h2;` (all three other `(rx, tx, baud)` combinations returned `0`).
2. **Spinel HDLC-Lite identity over `wm.passthrough` (`baud=460800, swap=False`):** `100%` FCS-valid (`0xf0b8`) across
   every transaction (`26/26` in Run 1, `68/68` in Run 2, `94/94` total):
   - `PROP_PROTOCOL_VERSION (0x01)` = `4.3`
   - `PROP_NCP_VERSION (0x02)` = `openthread-esp32/-; esp32h2;  2026-12-08 13:01:36 UTC`
   - `PROP_INTERFACE_TYPE (0x03)` = `3` (`THREAD`)
   - `PROP_HWADDR (0x08)` = `74:4d:bd:ff:fe:6a:3f:7d`
   - `PROP_PHY_CHAN_SUPPORTED (0x22)` = `[11..26]` (16 channels)
3. **Radio read-back & state ordering:** `SET PROP_PHY_CHAN` / `SET PROP_MAC_15_4_PANID` before `PROP_PHY_ENABLED=1`
   returned `STATUS_INVALID_STATE (4)`. After setting `PROP_PHY_ENABLED=1`, read-back passed for
   `PROP_PHY_ENABLED=1` -> `True`, `PROP_PHY_CHAN=15` -> `15`, and `PROP_MAC_15_4_PANID=0x1234` -> `0x1234`.
4. **Refusal & firmware validation gap:**
   - `GET 0x7FFF` -> `PROP_LAST_STATUS=13 (STATUS_PROP_NOT_FOUND)` (refused cleanly).
   - **Real firmware finding:** With `PROP_PHY_ENABLED=1`, `SET PROP_PHY_CHAN=99` (outside IEEE 802.15.4 `11..26`) was
     accepted and echoed `channel: 99` instead of returning an error status (`firmware_validation_gap=True`). OpenBridge
     must validate channel bounds host-side.
5. **RCP Spinel stability (20 cycles, `chan 11 <-> 15` with read-back):** `20/20` OK (`min 123.02 ms`, `p50 125.69 ms`,
   `p95 126.32 ms`, `max 127.67 ms`, `100%` FCS-valid).
6. **Post-test cleanup:** Radio restored to legal channel `11` with `PROP_PHY_ENABLED=0`, and the panel was reset back
   to the OpenBridge UI.

### Tests 2–8 status (`2027-01-01`)

- **Tests 2–3 (Thread network & Border Router IPv6):** Not run yet. `ot_rcp` delegates the Thread MLE/IPv6 stack to a
  host OpenThread stack (`ot-cli` / `otbr-agent`), not yet run on a Linux/Docker host.
- **Tests 4–6 (Matter over Thread commissioning, control with read-back, device refusal):** Not run yet. Requires a
  physical Matter-over-Thread end device on the bench.
- **Test 7 (Zigbee):** **NOT SUPPORTED** by the current `ot_rcp` image (`PROP_INTERFACE_TYPE = 3 = THREAD`).
- **Test 8 (Stability):** Spinel RCP channel-toggle stability verified `20/20` (`p50 125.69 ms`, `p95 126.32 ms`,
  `max 127.67 ms`); Matter on/off cycles not run yet (requires a Matter end device).
