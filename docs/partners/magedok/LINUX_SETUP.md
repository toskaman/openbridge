# Magedok 16-inch monitor on Linux: setup guide

> **Status: draft.** The commands were run in a Debian 13 virtual machine with a virtual 2560×1600 screen, except the
> steps marked "real monitor only", which have not been run yet. See the
> [first test record](../../evidence/magedok-linux-vm-30dec.md) and the [second one](../../evidence/magedok-linux-vm-31dec.md), which adds
> portrait, suspend and the real touch panel.

Partner page: [Magedok](../MAGEDOK.md)

## 1. Connect

Connect the video cable. For touch, also connect the monitor's USB data cable to the PC.

2560×1600 at 120 Hz needs a 565 MHz signal. Over HDMI, the PC, the cable and the monitor input must all support
HDMI 2.0 or later. 2560×1600 at 60 Hz needs 283 MHz and works with older HDMI ports too.

## 2. Install the tools (Debian or Ubuntu)

```bash
sudo apt install edid-decode x11-xserver-utils xinput libinput-tools usbutils
```

## 3. Check that Linux recognises the monitor (real monitor only)

```bash
for c in /sys/class/drm/card*-*; do [ "$(cat $c/status)" = connected ] && echo "$c" && edid-decode "$c/edid"; done
```

Expected name: `MageCube-160B`. Expected preferred mode: 2560×1600 at 120 Hz. `edid-decode` should print two blocks,
"Block 0" and "Block 1"; if only the first appears, the adapter or cable is cutting the data. The verdict
`EDID conformity: FAIL` is expected with this monitor: the reasons are listed in the
[test record](../../evidence/magedok-linux-vm-30dec.md). To compare, the complete data of the unit on the bench is in
[magecube-160b-edid.hex](../../evidence/magedok-linux-vm-30dec/magecube-160b-edid.hex).

## 4. Choose the mode and the scale

On X11, replace `HDMI-1` with the name shown by `xrandr`:

```bash
xrandr
xrandr --output HDMI-1 --mode 2560x1600 --rate 60
```

If 120 Hz is not listed, add the timing announced by the monitor (real monitor only; go back with the 60 Hz command
above):

```bash
xrandr --newmode mg120 565.32 2560 2608 2640 2720 1600 1603 1609 1732 +hsync -vsync
xrandr --addmode HDMI-1 mg120
xrandr --output HDMI-1 --mode mg120
```

The monitor also announces 100 Hz, which needs less bandwidth (471 MHz):

```bash
xrandr --newmode mg100 471.10 2560 2608 2640 2720 1600 1603 1609 1732 +hsync -vsync
```

Set the scale to 150% or 200% in the display settings of your desktop. Automatic scaling may be wrong on some
systems, because the monitor announces several sizes. Debian 13 with X.Org uses the right one.

## 5. Rotate

```bash
xrandr --output HDMI-1 --rotate left     # portrait, real monitor only
xrandr --output HDMI-1 --rotate normal
```

## 6. Check touch (real monitor only)

The touch panel appears on USB as `ILITEK-2900`, number `056a:0001`. This number belongs to Wacom, so
Debian 13 uses its `wacom` driver and names the panel `Wacom ILITEK-2900 Finger`. Touch works with it, five fingers at
once ([test](../../evidence/magedok-linux-vm-31dec.md)).

Run the last command again after each rotation: without it, touches land in the wrong place in portrait.
If touch does not respond, note the output of the first command and report it.

```bash
lsusb -d 056a:
sudo libinput list-devices | grep -B2 -A8 -i touch
xinput map-to-output "Wacom ILITEK-2900 Finger" HDMI-1
```

## 7. Show the OpenBridge dashboard full screen

With [OpenBridge installed](../../START_HERE.md) and running:

```bash
chromium --kiosk --force-device-scale-factor=1.5 http://127.0.0.1:18765/
```
