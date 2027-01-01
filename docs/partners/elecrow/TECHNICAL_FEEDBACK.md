# Technical feedback for Elecrow: CrowPanel Advance 4.3 and ESP32-H2 module

> Written for the [Elecrow](https://www.elecrow.com) engineering and documentation teams, from the OpenBridge
> integration work in December 2026 – January 2027 (see [ELECROW.md](../ELECROW.md)). Findings come from two
> CrowPanel Advance 4.3 units (the first unit and the healthy `V1.4` replacement received `2026-12-31`) and one
> ESP32-H2 module; nothing is generalised to other units unless stated.

## The boards we tested

- **First unit (December 2026):** CrowPanel Advance 4.3-inch HMI, ESP32-S3 (QFN56) rev v0.2, 16 MB flash, 8 MB PSRAM,
  USB through a CH340. No hardware version printed on the board; STC8 helper MCU answers at I2C `0x30` (V1.1 or later).
- **Replacement unit (`V1.4`, received `2026-12-31`):** CrowPanel Advance 4.3-inch HMI `V1.4`, ESP32-S3 (QFN56) rev
  v0.2, 16 MB flash, 8 MB PSRAM, MAC `[REDACTED]`. Factory 16 MB flash backed up at `460800` baud before flashing
  (`SHA-256 FC733FC72E92538B408F94335E5A3451091D9D689B17A47E19A2BC3505FEF2C1`).
- **Schematics & switch mapping:** Official Elecrow `Eagle_SCH&PCB/1.4/ESP32 Display 4.3 inch V1.4.sch` is byte-for-byte
  identical to `V1.3.sch`. Function switch `K1` (`DSHP02TS-S`) verified from schematic: lever `1` = `SEL1` (`S1`),
  lever `2` = `SEL0` (`S0`); mode `0 1` (WM / ESP32-H2) = lever `1` OFF, lever `2` ON. Wireless-module header `J12`:
  pin 1 = `IO19_RX_IRQ`, pin 2 = `IO20_TX_CE`, pin 3 = `3V3_OUT` (switched by `Q8`), pin 4 = `GND`.
- The acrylic back plate lists the function switch positions: `0 0` MIC&SPK, `0 1` WM, `1 1` MIC&TF CARD.

## What worked well

- Display and touch came up from the published pins and timings: 800x480 RGB565 at a 16 MHz pixel clock, GT911
  touch at 0x5D, backlight through STC8 commands. LVGL 9.1 runs smoothly with the framebuffer in PSRAM.
- USB-serial link: 20 `sys.ping` round trips at 115200 baud gave p50 93 ms, p95 98 ms, max 106 ms
  ([evidence](../../evidence/crowpanel-43-05dec.md)). Tile loops of 3 and 4 minutes ran without a single error.
- On the replacement `V1.4` board, both `K1 = 0 0` and `K1 = 0 1` (including with the ESP32-H2 seated) keep the
  display and PWR LED ON. Spinel HDLC-Lite over `GPIO19`/`GPIO20` at `460800` baud passed `94/94` FCS-valid
  transactions (`26/26` Run 1 + `68/68` Run 2), including `20/20` channel-toggle cycles (`p50 125.69 ms`,
  `p95 126.32 ms`, `max 127.67 ms`, [evidence](../../evidence/elecrow-h2-v14-01jan.md)).
- The open schematics (Eagle files for V1.0 to V1.4) and the example code made it possible to trace every signal
  we needed.

## Problems and suggestions

| # | What we saw | Impact | Suggestion |
|---|---|---|---|
| 1 | On our **first unit**, any function-switch position other than `0 0` powered the whole board off (no screen, no LED, ESP32-S3 silent; only the CH340 stayed visible), with or without the module. **Resolved on the replacement `V1.4` unit (received `2026-12-31`):** both `0 0` and `0 1` (with the ESP32-H2 seated) stay powered and pass Spinel tests. | First unit's wireless-module and TF card modes were unusable; `V1.4` replacement is healthy. | Closed by hardware replacement; keep switch/mux power-rail checks in QA for `K1` positions other than `0 0`. |
| 2 | GPIO19/20 (the wireless-module UART in mode `0 1`) are also the ESP32-S3 native USB D-/D+. ESP-IDF enables the USB Serial/JTAG secondary console by default, which keeps those pads attached to the USB PHY. | A UART on GPIO19/20 can stay silent in a default ESP-IDF project. | Mention it in the wiki and the examples: set `CONFIG_ESP_CONSOLE_SECONDARY_NONE=y` and `CONFIG_USJ_ENABLE_USB_SERIAL_JTAG=n` when using the wireless module. |
| 3 | The ESP32-H2 module shipped with Espressif's `esp_ot_cli` example (ESP-IDF v5.4, built 22 May 2025), whose console is on its USB only. It never answers on the header UART. | A user plugging the module into the panel sees no response and cannot tell why. | Say in the module's wiki that it must first be flashed (for example with `ot_rcp`) over its own USB-C before it can be used from the panel. |
| 4 | With the module seated on the CrowPanel and its USB-C plugged into a PC, it enumerated once and then dropped off the USB bus. Off the panel, it enumerated, was backed up and flashed without trouble. | Flashing the module in place fails in a confusing way. | Recommend removing the module from the panel (or explain the supported way) when using its USB-C. |
| 5 | The module datasheet names the header pins U1TXD / U1RXD without GPIO numbers, while Elecrow's own `ot_rcp` example uses the H2's default UART0 pins. Its button table also looks swapped (BOOT listed on CHIP_EN, RST on GPIO9). | Confusing when writing custom firmware. | Add the H2 GPIO numbers of the header UART (`J12`: pin 1 `IO19_RX_IRQ`, pin 2 `IO20_TX_CE`, pin 3 `3V3_OUT`, pin 4 `GND`) and check the button table. |
| 6 | No version number was printed on the first board, and the wiki shows different switch tables per version (`1 0` = TF Card on V1.0, `1 1` = MIC&TF on later ones). Also note `V1.4.sch` is byte-for-byte identical to `V1.3.sch`, and `K1` lever `1` = `SEL1` (`S1`), lever `2` = `SEL0` (`S0`). | Hard to know which schematic and lever order apply. | Print the revision on the PCB/back plate and state explicitly that lever `1` = `S1` and lever `2` = `S0` (so `0 1` = lever `1` OFF, lever `2` ON). |
| 7 | The STC8 helper MCU protocol is undocumented: only commands 0 (backlight max), 245 (backlight off), 248 (speaker on) and 250 (touch recovery) appear in examples. | No way to dim the backlight in steps, turn the speaker off or read the charging state. | Publish the STC8 command table. |
| 8 | Opening the USB serial port with DTR/RTS asserted (the default of many host libraries) resets the board through the auto-download circuit. | Host software that opens the port resets the panel. | Mention it next to the USB port description; OpenBridge's gateway now releases DTR/RTS before opening. |
| 9 | Reading the full flash back at 921600 baud failed with a serial error; 460800 baud works (confirmed again on `V1.4`). | Backups of the factory image fail at the highest speed. | Recommend 460800 baud in the flashing guide. |
| 10 | **OpenThread `ot_rcp` channel bounds (`SET PROP_PHY_CHAN=99`):** On `openthread-esp32/-; esp32h2;  2026-12-08 13:01:36 UTC` with `PROP_PHY_ENABLED=1`, `SET PROP_PHY_CHAN=99` (outside IEEE 802.15.4 `11..26`) was accepted and echoed `channel: 99` instead of returning an error status ([evidence](../../evidence/elecrow-h2-v14-01jan.md)). Also, `SET PROP_PHY_CHAN` / `PANID` before `PROP_PHY_ENABLED=1` returns `STATUS_INVALID_STATE (4)`. | Out-of-range channel values are silently echoed by the RCP if the host does not guard them. | Validate channel bounds (`11..26`) in RCP firmware or document that host stacks must enforce bounds; OpenBridge does not drive this radio yet; when it does, it must enforce `11..26` host-side and enable PHY before setting channel/PAN ID. |
| 11 | **OpenBridge / CrowPanel diagnostic tooling notes (`wm.passthrough` & `wm.probe`):** `wm.probe` ignores caller-supplied `baud` and `timeout_ms` parameters (it always sweeps its fixed internal `(19,20)` / `(20,19)` × `115200`/`460800` table), and `wm.passthrough` is a firmware diagnostic method not exposed on `src/adapters/crowpanel.py`'s restricted panel allowlist. | Diagnostic scripts expecting `crowpanel.py` to expose `wm.passthrough` or expecting `wm.probe` to honor custom `baud`/`timeout_ms` hit mismatches. | Keep `crowpanel.py` restricted for normal operation, document the direct serial-gateway diagnostic path for `wm.passthrough`, and either wire or remove unused `baud`/`timeout_ms` arguments in `wm.probe`. |
| 12 | **LVGL built-in Montserrat 20/28 fonts are ASCII-only:** UTF-8 accented characters or typographic punctuation render as missing glyphs with LVGL's default `montserrat_20` / `montserrat_28` fonts. | Non-ASCII UI strings degrade on-screen readability unless a custom glyph range is compiled in. | Note the ASCII-only glyph range in CrowPanel LVGL examples; OpenBridge firmware UI strings (`ob-crowpanel-0.2`) were sanitized to pure ASCII. |

## Status of the ESP32-H2 tests

Unblocked on `2026-12-31` by the healthy `V1.4` replacement panel. **Test 1 (detection, Spinel identity, radio
read-back, refusal, and `20/20` RCP channel-toggle stability) is VERIFIED as of `2027-01-01`**
([evidence](../../evidence/elecrow-h2-v14-01jan.md), [ESP32-H2 notes](ESP32-H2_MATTER_THREAD.md)). Tests 2–6 are not
run yet (require a host OpenThread stack and a physical Matter-over-Thread end device); Test 7 (Zigbee) is not
supported by the current `ot_rcp` image; Test 8 Matter on/off cycles are not run yet.
