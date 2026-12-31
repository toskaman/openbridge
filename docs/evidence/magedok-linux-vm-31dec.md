# Magedok MageCube-160B: Linux display and touch in a virtual machine, 31 Dec 2026

## In short

- **Touch works on Linux.** The real touch panel was connected to a Debian 13 virtual machine: the four corners, five
  fingers at once and three swipes were all received.
- **Linux handles the monitor's identification data (EDID) correctly.** It keeps 2560×1600 at 120 Hz and uses the right
  size, 345×215 mm, although this data contradicts itself.
- **Portrait, sleep and wake, and reconnection work** on a virtual screen that carries the data of the real monitor.
- **Not proven:** the picture on the real panel. It has not been tested under Linux yet.

## What was real and what was virtual

| Part | In this test |
|---|---|
| Touch panel | **Real**, passed over USB from the ChinaPC W6 to the virtual machine, touched by the owner |
| Identification data (EDID) | **Real**, the 256 bytes read from the monitor on 30 December |
| Screen, video cable, graphics card | **Virtual** |

## Display results

| Check | Result |
|---|---|
| Modes listed by Linux | 2560×1600 at 120 (preferred), 100 and 60 Hz, 2560×1440 at 120 and 60 Hz, 1920×1200 at 120 Hz, and the smaller ones ([list](magedok-linux-vm-31dec/xrandr.txt)) |
| 2560×1600 at 60, 100 and 120 Hz | Pass, 3 of 3. Frame rate counted in the kernel: 60.00, 100.00 and 120.00 Hz |
| 1920×1200 and 1920×1080 at 60 Hz | Pass, 3 of 3 |
| Portrait left and right, upside down, back to normal, at 60 and 120 Hz | Pass, 3 of 3 |
| Screen off and on (DPMS) | Pass, 3 of 3 |
| Suspend and resume, in portrait at 120 Hz | Pass, 3 of 3. The mode, the rotation and 120.00 Hz came back |
| Monitor unplugged and plugged in again (simulated) | Pass, 3 of 3. The 120 Hz mode and the size came back |

This also completes the 30 December record, where the virtual screen refused portrait.

## Touch results

| Check | Result |
|---|---|
| Driver chosen by Debian | **`wacom`**, because of the USB number `056A:0001`. The standard driver took the panel first and lost it 0.2 s later ([log](magedok-linux-vm-31dec/touch-dmesg.txt)) |
| Four corners | 4 of 4, within 2% of the edges |
| Five fingers held for 4.6 s | 5 of 5, none lost |
| Swipes across the screen | 3 received, up to 91% of the width |
| Fingers the driver can report | 10 |
| Touch in portrait, without setting | **Wrong place**: the touch does not follow the rotation |
| Touch in portrait, after `xinput map-to-output` | Pass, 3 of 3 in both directions, at most 1 pixel from the expected place |
| Size announced by the touch panel | 218×135 mm, while the panel measures 345×215 mm |

The portrait checks replayed the four real corner touches into the same Linux input device; nobody touched the panel
again. The corners were recorded in the order top left, top right, bottom left, bottom right.

## For R&D: setup and method

- Virtual machine on the ChinaPC W6: VirtualBox 7.2.24, 2 cores, 768 MB, Debian 13, kernel 6.12.122, X.Org 21.1.16,
  libinput 1.28.1 ([versions](magedok-linux-vm-31dec/versions.txt)).
- Virtual screen: the kernel's `vkms` driver with a small [change](magedok-linux-vm-31dec/vkms-edid.patch) so that it reads
  an EDID given through `edid_override`. The kernel and X.Org then parse the EDID as they do for a real monitor.
- The frame rate is the number of vertical blanks counted over 1.5 s. It shows the timing Linux uses, not what a panel
  displays.
- Suspend uses `s2idle`, the only state this virtual machine offers. It was woken by a virtual key press.

Raw data: [display](magedok-linux-vm-31dec/display.txt), [suspend and reconnection](magedok-linux-vm-31dec/sleep.txt),
[touch summary](magedok-linux-vm-31dec/touch-summary.txt), [touch events](magedok-linux-vm-31dec/touch-events.jsonl.gz),
[touch in portrait](magedok-linux-vm-31dec/touch-rotation.txt).

## What went wrong

- The first gestures were lost. After the suspend tests, the virtual USB controller refused the touch panel
  (`Error while assigning device slot ID`). Restarting the controller fixed it. The cause is the virtual machine or its
  Linux driver, not the monitor.
- A first suspend series overlapped with another script and was discarded, then repeated.
- The timed wake-up (`rtcwake`) did not wake the virtual machine, so a key press was used.

## Not tested

- The picture of the real panel under Linux: 120 Hz over HDMI, portrait, sleep and wake of the panel itself.
- The pen, more than five fingers, touch under Wayland, HDR, sound, and a run over several days.
