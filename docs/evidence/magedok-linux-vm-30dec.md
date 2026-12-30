# Magedok MageCube-160B: Linux checks, 30 Dec 2026

Two separate things were checked. Only the first one is data from the real monitor.

| Check | Where the data comes from | Label |
|---|---|---|
| EDID decoded and checked with Linux tools | 128 bytes read from the real monitor, attached to the ChinaPC W6 | Real monitor data |
| Display stack and OpenBridge dashboard at 2560×1600 | Debian VM with a **virtual** screen of the same size | Virtual machine, not the monitor |

**Not tested here:** the physical monitor driven by Linux, its touch panel, its 120 Hz mode, and its speakers. A
virtual machine cannot prove any of these. They need Linux started directly on a PC connected to the monitor.

## 1. EDID of the real monitor

Read on the W6 from the Windows registry (`DISPLAY\RTK0081`), then decoded in the VM with `edid-decode --check`.

| Item | Result |
|---|---|
| Header, checksum | Valid |
| Name | `MageCube-160B`, manufacturer code `RTK` |
| Preferred timing | 2560×1600 at 120.00 Hz, 565.32 MHz, horizontal 207.84 kHz |
| Second timing | 2560×1440 at 120.00 Hz, 497.76 MHz, horizontal 183.00 kHz |
| Verdict of `edid-decode` | `EDID conformity: FAIL` |

Findings to send to the manufacturer:

1. **Preferred timing outside the declared range.** The range descriptor allows 96 to 192 kHz horizontally, but the
   preferred 2560×1600 at 120 Hz needs 207.84 kHz. A system that filters modes by this range may hide 120 Hz.
2. **Three different physical sizes.** The base block says 42×26 cm, the first timing 345×215 mm, the second
   621×341 mm. The 345×215 mm value matches a 16-inch 16:10 panel. Software that uses the 42×26 cm value computes
   about 155 DPI instead of about 188 DPI, so automatic scaling can be too small.
3. **Production week 54** is not allowed by EDID 1.3.
4. **sRGB is declared**, but the listed colour coordinates are not the sRGB ones.
5. **No unique serial number** (`0x01010101`), so two identical monitors cannot be told apart.

`edid-decode` also reports a missing extension block. That one is a limit of this capture, not a finding: the block is
announced by the monitor, but Windows stored only the first 128 bytes.

## 2. Linux display stack in the VM

Debian 13 (kernel 6.12.122), Hyper-V, 4 vCPU, 3 GB RAM, software rendering, one 2560×1600 virtual screen. OpenBridge
from the public `main` branch (`349373a`).

| Check | Result |
|---|---|
| X.Org 21.1.16 starts at 2560×1600 | Pass |
| Switch to 1920×1200, 1920×1080, 1280×720 and back | Pass, 4 of 4 |
| Rotation: inverted, normal | Pass |
| Rotation: left, right | **Refused**: the virtual screen cannot be larger than 2560×1600. Limit of the VM, to repeat on real hardware |
| Screen off and on (DPMS) | Pass |
| 120 Hz timing taken from the monitor's EDID | Accepted by the virtual screen. This proves the timing is well formed, not that the monitor displays it |
| Wayland (Weston 14.0.2) at 2560×1600, scale 1 and 2 | Pass |
| OpenBridge dashboard in Chromium 156, X11 at 100%, 150%, 200% | Pass, readable and not cut off |
| OpenBridge dashboard, Wayland at scale 1 and 2 | Pass |
| `openbridge doctor` | `required_global: READY` |
| Home Assistant, MQTT and W6 runner tests (simulated devices) | 141 passed (72 + 38 + 31) |

At 100% the text is very small for a 16-inch panel. 150% or 200% is the comfortable setting.

## 3. Touch

On 30 December the W6 listed no touch digitizer over USB. The touch USB cable has to be connected before any touch test,
on Windows or on Linux.

## Next

Start Linux from a USB drive on a PC connected to the monitor, then follow the
[Linux setup guide](../partners/magedok/LINUX_SETUP.md): real EDID with its extension block, 60 and 120 Hz, portrait
rotation, touch, sleep and wake.
