# Magedok MageCube-160B: technical feedback for the product team

Last update: 31 December 2026. One unit tested, connected by HDMI. Partner page: [Magedok](../MAGEDOK.md).

**In short:** the monitor works and is recognised, but the identification data it sends to the PC (the EDID) contains
contradictions. They can hide the 120 Hz mode or make text the wrong size on some systems. These points are data,
so a firmware update should be able to correct them.

Except for the touch panel, read from Windows and Linux, everything below comes from the [complete EDID of the unit](../../evidence/magedok-linux-vm-30dec/magecube-160b-edid.hex),
checked with `edid-decode` ([full output](../../evidence/magedok-linux-vm-30dec/edid-decode.txt),
[test record](../../evidence/magedok-linux-vm-30dec.md)).

## Findings

| Priority | Finding | Measured | Why it matters | Smallest fix |
|---|---|---|---|---|
| P1 | The main mode is outside the range the monitor declares | 2560×1600 at 120 Hz needs 207.84 kHz; the range descriptor stops at 192 kHz | A system that filters modes by this range can hide 120 Hz. Debian 13 with X.Org does not: it keeps 120 Hz ([test](../../evidence/magedok-linux-vm-31dec.md)) | Raise the maximum horizontal frequency to at least 208 kHz |
| P1 | Three different screen sizes | 420×260 mm in the base block, 621×341 mm in the second timing, 345×215 mm in the five others | Only 345×215 mm matches a 16-inch 16:10 panel. With 420×260 mm, software computes 155 DPI instead of 188 DPI and can choose text that is too small. Debian 13 with X.Org uses 345×215 mm | Use 345×215 mm everywhere (35×22 cm in the base block) |
| P2 | HDMI bandwidth above the HDMI 2.0 limit | 680 MHz declared in both HDMI blocks; the HDMI 2.0 maximum is 600 MHz | A strict source may ignore the value or the whole block | Declare at most 340 MHz in the HDMI 1.4 block and 600 MHz in the HDMI Forum block |
| P2 | HDMI blocks in the wrong order | The HDMI Forum block does not directly follow the HDMI block | The standard requires it; a strict source may miss the high-speed modes | Move the block |
| P2 | No unique serial number | `0x01010101` | Two identical monitors cannot be told apart, so their layout can be swapped after a restart | Write a serial number per unit |
| P2 | The touch panel names itself ILITEK but uses the USB vendor number of Wacom | Maker `ILITEK`, product `ILITEK-2900`, number `056A:0001` ([Linux log](../../evidence/magedok-linux-vm-30dec/touch-linux-31dec.txt)) | Debian 13 replaces the standard touch driver with the Wacom one. Touch still works with it: four corners and five fingers received ([test](../../evidence/magedok-linux-vm-31dec.md)) | Use the vendor number of ILITEK |
| P3 | The touch panel announces the wrong size | 218×135 mm instead of 345×215 mm | Software that uses real distances, such as gestures, can misjudge them | Correct the physical size in the touch descriptor |
| P3 | Overscan contradiction | Computer modes are flagged both "underscanned" and "always overscanned" | Some sources may crop or shrink the picture | Declare underscan in both places |
| P3 | Colour contradiction | sRGB is declared, but the listed colour coordinates are not the sRGB ones | Colour management may start from the wrong profile | Remove the sRGB flag or correct the coordinates |
| P3 | Invalid production week | Week 54 of 2024 | Not allowed by EDID 1.3 | Write the real week |
| P3 | Duplicate video mode | 1280×720 at 60 Hz (VIC 4) listed twice | Harmless, but reported as an error | Remove one |

The effects in the "Why it matters" column are what each contradiction can cause. Only the choice of the Wacom driver
was observed.

## Questions for Magedok

1. Is a firmware update possible for this model, and can it be installed by the user?
2. Which inputs support 2560×1600 at 120 Hz, and with which cable?
3. Is the Wacom vendor number on the ILITEK touch controller intended?

## Not tested yet

On the real panel: a picture sent by Linux, 120 Hz, HDR, variable refresh, sound, sleep and wake, and long-running stability.

## Done

Nothing yet.
