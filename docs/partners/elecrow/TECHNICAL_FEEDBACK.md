# Technical feedback for Elecrow: CrowPanel Advance 4.3 and ESP32-H2 module

> Written for the [Elecrow](https://www.elecrow.com) engineering and documentation teams, from the OpenBridge
> integration work in December 2026 (see [ELECROW.md](../ELECROW.md)). Everything below was seen on one
> CrowPanel Advance 4.3 unit and one ESP32-H2 module; nothing is generalised to other units unless stated.

## The board we tested

- CrowPanel Advance 4.3-inch HMI, ESP32-S3 (QFN56) rev v0.2, 16 MB flash, 8 MB PSRAM, USB through a CH340.
- No hardware version is printed on the board. The STC8 helper MCU answers at I2C 0x30, so it is a V1.1 or later
  design (V1.0 used a PCA9557 instead).
- The acrylic back plate lists the function switch positions: `0 0` MIC&SPK, `0 1` WM, `1 1` MIC&TF CARD.

## What worked well

- Display and touch came up from the published pins and timings: 800x480 RGB565 at a 16 MHz pixel clock, GT911
  touch at 0x5D, backlight through STC8 commands. LVGL 9.1 runs smoothly with the framebuffer in PSRAM.
- USB-serial link: 20 `sys.ping` round trips at 115200 baud gave p50 93 ms, p95 98 ms, max 106 ms
  ([evidence](../../evidence/crowpanel-43-05dec.md)). Tile loops of 3 and 4 minutes ran without a single error.
- The open schematics (Eagle files for V1.0 to V1.3) and the example code made it possible to trace every signal
  we needed.

## Problems and suggestions

| # | What we saw | Impact | Suggestion |
|---|---|---|---|
| 1 | On our unit, any function-switch position other than `0 0` powers the whole board off (no screen, no LED, ESP32-S3 silent; only the CH340 stays visible). Same with or without the module, on two USB ports. In the schematics K1 only pulls SEL0/SEL1 up against 10 kOhm pull-downs, so we cannot explain it. | Wireless-module, TF card and `1 1` modes unusable. | Questions for Elecrow: is it known, how to identify the board revision, and what to measure. Their answer will be recorded here. |
| 2 | GPIO19/20 (the wireless-module UART in mode `0 1`) are also the ESP32-S3 native USB D-/D+. ESP-IDF enables the USB Serial/JTAG secondary console by default, which keeps those pads attached to the USB PHY. | A UART on GPIO19/20 can stay silent in a default ESP-IDF project. | Mention it in the wiki and the examples: set `CONFIG_ESP_CONSOLE_SECONDARY_NONE=y` and `CONFIG_USJ_ENABLE_USB_SERIAL_JTAG=n` when using the wireless module. |
| 3 | The ESP32-H2 module shipped with Espressif's `esp_ot_cli` example (ESP-IDF v5.4, built 22 May 2025), whose console is on its USB only. It never answers on the header UART. | A user plugging the module into the panel sees no response and cannot tell why. | Say in the module's wiki that it must first be flashed (for example with `ot_rcp`) over its own USB-C before it can be used from the panel. |
| 4 | With the module seated on the CrowPanel and its USB-C plugged into a PC, it enumerated once and then dropped off the USB bus. Off the panel, it enumerated, was backed up and flashed without trouble. | Flashing the module in place fails in a confusing way. | Recommend removing the module from the panel (or explain the supported way) when using its USB-C. |
| 5 | The module datasheet names the header pins U1TXD / U1RXD without GPIO numbers, while Elecrow's own `ot_rcp` example uses the H2's default UART0 pins. Its button table also looks swapped (BOOT listed on CHIP_EN, RST on GPIO9). | Confusing when writing custom firmware. | Add the H2 GPIO numbers of the header UART and check the button table. |
| 6 | No version number is printed on the board, and the wiki shows different switch tables per version (`1 0` = TF Card on V1.0, `1 1` = MIC&TF on later ones). | Hard to know which schematic applies. | Print the revision on the PCB or the back plate. |
| 7 | The STC8 helper MCU protocol is undocumented: only commands 0 (backlight max), 245 (backlight off), 248 (speaker on) and 250 (touch recovery) appear in examples. | No way to dim the backlight in steps, turn the speaker off or read the charging state. | Publish the STC8 command table. |
| 8 | Opening the USB serial port with DTR/RTS asserted (the default of many host libraries) resets the board through the auto-download circuit. | Host software that opens the port resets the panel. | Mention it next to the USB port description; OpenBridge's gateway now releases DTR/RTS before opening. |
| 9 | Reading the full flash back at 921600 baud failed with a serial error; 460800 baud works. | Backups of the factory image fail at the highest speed. | Recommend 460800 baud in the flashing guide. |

## Status of the ESP32-H2 tests

Blocked by item 1 (a video of the fault was sent to Elecrow on 2026-12-09; a replacement panel was shipped, receipt not
confirmed): see [ESP32-H2 notes](ESP32-H2_MATTER_THREAD.md). The module itself is ready (`ot_rcp`
flashed and verified, factory firmware backed up).
