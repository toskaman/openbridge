# Magedok MageCube-160B: display and Linux checks, 30 Dec 2026

## In short

- **On the real monitor, driven by Windows:** changing the resolution and turning the picture to portrait both work by
  script, and the original setting comes back. The OpenBridge dashboard fills the screen, and Windows sees the touch
  panel with 10 touch points.
- **On the monitor's own identification data (EDID), read with Linux tools:** the data is complete and readable, but it
  contradicts itself in several places. The list for the manufacturer is in the
  [feedback file](../partners/magedok/TECHNICAL_FEEDBACK.md).
- **On Linux, in a virtual machine with a virtual screen:** the OpenBridge dashboard displays correctly at 2560×1600.
- **Not done yet:** Linux driving the real monitor. A virtual machine cannot prove that.

## What was agreed with Magedok, and where it stands

| Commitment | Status on 30 Dec 2026 | What is missing |
|---|---|---|
| Linux test results | **Partly done.** EDID analysis and virtual screen | Linux started directly on a PC connected to the monitor: 60 and 120 Hz, portrait, touch, sleep and wake |
| Linux setup guide | **Draft** ([guide](../partners/magedok/LINUX_SETUP.md)) | The steps marked "real monitor only" |
| Display automation on Windows and Linux | **Windows: resolution and rotation done.** Linux: virtual screen only | Sleep and wake, scaling, reconnection, real monitor on Linux |
| Dashboard on the monitor | **Windows: done**, full screen at 2560×1600. Linux: virtual screen only | The same on the real monitor with Linux, and status views coming from other devices |
| Long-running stability and telemetry | **Not run** | A run over several days |
| Engineering feedback | **Written** ([file](../partners/magedok/TECHNICAL_FEEDBACK.md)) | Sending it to Magedok |
| Demo video | **Not done.** Raw footage exists since 22 Dec | Editing, then the link to Magedok |

## 1. Real monitor, on Windows

Monitor connected by HDMI to the ChinaPC W6 (Intel HD Graphics 500, driver 31.0.101.2145). The starting mode was
2560×1600 at 59 Hz as Windows reports it, which means 59.94 Hz.

The test was run twice, the second time after waking the display.

| Check | Result |
|---|---|
| Modes offered by Windows that the driver accepts (test only, nothing displayed) | 64 of 64, twice |
| Switch to 1920×1080, 1280×720, 2560×1440 and 2560×1600 at 60 Hz | Pass, 4 of 4, twice |
| Rotation by 90°, 270° and 180° | Pass, 3 of 3, twice. Windows reports 1600×2560 in portrait |
| Back to the starting mode | Pass, twice |
| 2560×1600 at 120 Hz and 100 Hz, 1920×1200 at 120 Hz | **Not available on this PC**: the driver refuses them (`DISP_CHANGE_BADMODE`). The highest rates offered are 1280×720 at 100 and 120 Hz |
| OpenBridge dashboard full screen, 150% | Pass. A screen capture on the W6 shows the complete page, readable |
| Touch panel | Detected: `HID-compliant touch screen`, USB `056A:0001`, integrated touch and pen, 10 touch points. Nobody touched it during this test; touch was filmed on 22 Dec ([footage list](../media-proofs-2026-12-22.md)) |

Each result is the mode Windows read back about 3 s after the change. In the second run, a screen capture at each step
also contained a picture. Nobody was watching the panel, so picture quality is not covered. The touch device is
attributed to the monitor because no other touch screen is known on the W6; it was not unplugged to confirm. The refusal of 120 Hz concerns this W6, its driver and this HDMI link; it says nothing against the monitor.

## 2. EDID of the real monitor

The complete 256 bytes were read on the W6 through Windows (`WmiGetMonitorRawEEdidV1Block`, blocks 0 and 1), then
decoded on Debian with `edid-decode --check` and compared with a second decoder, `di-edid-decode`.

| Item | Value announced by the monitor |
|---|---|
| Header, checksums of both blocks | Valid |
| Name | `MageCube-160B`, manufacturer code `RTK`, EDID 1.3 with one CTA-861 extension |
| 2560×1600 | 120.00 Hz (preferred, 565.32 MHz, 207.84 kHz), 100.00 Hz (471.10 MHz, 173.20 kHz), 60.00 Hz (282.66 MHz, 103.92 kHz) |
| 2560×1440 | 120.00 Hz (497.76 MHz, 183.00 kHz), 60.00 Hz (248.88 MHz, 91.50 kHz) |
| 1920×1200 | 120.00 Hz (327.16 MHz, 154.32 kHz) |
| Variable refresh | 60 to 120 Hz (AMD FreeSync 1.1) |
| HDR | HDR10 transfer curve (SMPTE ST 2084), 486 cd/m² desired maximum luminance, BT.2020 colours, 10 and 12 bits |
| Audio | Stereo PCM up to 192 kHz, 24 bits |
| Verdict | `EDID conformity: FAIL` with both decoders |

These are announcements, not measurements: brightness, HDR, variable refresh and sound were not tested. The second
decoder checks fewer rules and reports only one of the failures. The findings themselves are explained in the
[feedback file](../partners/magedok/TECHNICAL_FEEDBACK.md).

## 3. Linux display stack, virtual screen

Debian 13, kernel 6.12.122, Hyper-V, 4 vCPU, 3 GB RAM, software rendering, one virtual 2560×1600 screen. OpenBridge
from the public `main` branch (`349373a`).

| Check | Runs | Result |
|---|---|---|
| X.Org 21.1.16: switch between 1920×1200, 1920×1080, 1280×720, 2560×1600, and the monitor's 60, 100 and 120 Hz timings | 3 | Pass, 7 of 7 each time |
| Rotation: inverted, normal | 3 | Pass |
| Rotation: left, right | 3 | **Refused** each time: the virtual screen cannot be larger than 2560×1600. Limit of the virtual machine |
| Screen off and on (DPMS) | 3 | Pass |
| Wayland (Weston 14.0.2) at 2560×1600, scale 1 and 2 | 2 | Pass, the scale was read back from Weston in the second run |
| Dashboard in Chromium 156: X11 at 100%, 150% and 200%, Wayland at scale 1 and 2 | 1 to 2 | Pass, screenshots checked by eye: readable, nothing cut off |
| `openbridge doctor` | 2 | Required checks `READY` |
| Home Assistant, MQTT and W6 runner tests (simulated devices) | 2 | 141 passed (72 + 38 + 31) each time |

The virtual screen accepting the 120 Hz timing shows that the timing is well formed, not that the monitor displays it.
At 100% the text is very small for a 16-inch panel; 150% or 200% is the comfortable setting.

## Added on 31 December: the touch panel seen by Linux

Home Assistant OS 18.4 was started directly on the W6 for [another test](chinapc-phase3-31dec.md), with the touch panel
connected. Its system log shows:

- maker `ILITEK`, product `ILITEK-2900`, USB number `056A:0001`, the vendor number of Wacom;
- a touch screen, a stylus and a mouse, all handled by the standard `hid-generic` driver.

This shows detection only. Nobody checked the touch, and the picture was not measured. As on Windows, the device is
attributed to the monitor because no other touch screen is known on the W6.

## Raw data and method

In [magedok-linux-vm-30dec/](magedok-linux-vm-30dec/):

| File | Content |
|---|---|
| [magecube-160b-edid.hex](magedok-linux-vm-30dec/magecube-160b-edid.hex) | The 256 EDID bytes. `xxd -r -p` gives the binary file, SHA-256 `ced5cc70…d3f6f0e4` |
| [edid-decode.txt](magedok-linux-vm-30dec/edid-decode.txt) | Complete decoder output |
| [windows-display.jsonl](magedok-linux-vm-30dec/windows-display.jsonl) | Real monitor on Windows, first run: mode list, switches, rotations |
| [windows-display-awake.jsonl](magedok-linux-vm-30dec/windows-display-awake.jsonl) | Second run, after waking the display, with touch detection |
| [windows-display.ps1](magedok-linux-vm-30dec/windows-display.ps1) | The script of the second run. Changes are temporary and are not saved in Windows |
| [touch-linux-31dec.txt](magedok-linux-vm-30dec/touch-linux-31dec.txt) | Added on 31 December: how Linux detected the touch panel |
| [x11-three-runs.txt](magedok-linux-vm-30dec/x11-three-runs.txt) | The three X11 runs |

## What went wrong

- The first version of this page said that Windows stored only the first 128 bytes of the EDID. That is true of the
  registry copy that was read, but the complete data is available through WMI and is now used.
- The first version of this page also said that no touch panel was connected. That was wrong: the search had missed it.
- A first run on the real monitor failed on every mode, including the current one. The cause was the script (a wrong
  parameter), not the monitor. It was corrected and run again.
- A first repetition of the X11 checks lost the added modes: X.Org resets itself when its last client closes. It was
  repeated with `-noreset`.
- The first captures of the dashboard were empty: the W6 had been idle for 20 hours and its display was asleep. After
  waking it, the capture was complete.

## Next

Done since, on 31 December, in a virtual machine: portrait, suspend, reconnection and the real touch panel
([record](magedok-linux-vm-31dec.md)).

Start Linux from a USB drive on a PC connected to the monitor, with its USB cable, and follow the
[Linux setup guide](../partners/magedok/LINUX_SETUP.md).
