# ESP32-H2 on the Elecrow CrowPanel: Matter and Thread notes

> **Status: started. Test 1 ran once on 5 Dec 2026 and the module did not answer; nothing is verified yet.**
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

### Test 1, module detected: not passed yet (5 Dec 2026)

Setup: CrowPanel Advance 4.3 with the ESP32-H2 module on the wireless-module header, CrowPanel firmware
`ob-crowpanel-0.1` with the `wm.probe` diagnostic (BridgeWindows-v4 `agents/esp32-ob/crowpanel`), run from the PC
over USB.

Wiring used (Elecrow V1.3 schematic): with the function switch on `01`, a CH486F mux joins ESP32-S3 GPIO19 (S3
receives) and GPIO20 (S3 transmits) to the module header. No reset or boot line of the module reaches the S3.

The probe listened, then sent an OpenThread CLI line (`state`) and a Spinel `NCP_VERSION` request, on GPIO19/20 in
both orientations, at 115200 and 460800 baud. Result: no answer. One configuration (S3 receiving on GPIO20 at
460800) returned 4 stray bytes (`f4 f8 fd fe`), which do not look like a reply.

Possible causes, not yet told apart: the function switch is not on `01`; the module's current firmware does not use
this UART (or uses another baud rate); the module needs its own firmware first (OpenThread RCP for a Border Router,
per Elecrow's Thread tutorial). Next step: confirm the switch position and how the module is flashed (its own USB
port or a USB-serial adapter), flash an OpenThread RCP build, and run the probe again.

