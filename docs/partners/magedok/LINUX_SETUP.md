# Magedok 16-inch monitor on Linux: setup guide

> **Status: draft.** The commands were run in a Debian 13 virtual machine with a virtual 2560×1600 screen, except the
> steps marked "real monitor only", which have not been run yet. See the
> [test record](../../evidence/magedok-linux-vm-30dec.md).

Partner page: [Magedok](../MAGEDOK.md)

## 1. Connect

Connect the video cable. For touch, also connect the monitor's USB data cable to the PC.

## 2. Install the tools (Debian or Ubuntu)

```bash
sudo apt install edid-decode x11-xserver-utils xinput libinput-tools
```

## 3. Check that Linux recognises the monitor (real monitor only)

```bash
for c in /sys/class/drm/card*-*; do [ "$(cat $c/status)" = connected ] && echo "$c" && edid-decode "$c/edid"; done
```

Expected name: `MageCube-160B`. Expected preferred mode: 2560×1600.

## 4. Choose the mode and the scale

On X11, replace `HDMI-1` with the name shown by `xrandr`:

```bash
xrandr
xrandr --output HDMI-1 --mode 2560x1600 --rate 60
```

If 120 Hz is not listed, add the timing announced by the monitor. The cable and the graphics port must support it (real
monitor only; go back with the 60 Hz command above):

```bash
xrandr --newmode mg120 565.32 2560 2608 2640 2720 1600 1603 1609 1732 +hsync -vsync
xrandr --addmode HDMI-1 mg120
xrandr --output HDMI-1 --mode mg120
```

Set the scale to 150% or 200% in the display settings of your desktop. Automatic scaling may be wrong because the
monitor announces a size of 42×26 cm.

## 5. Rotate

```bash
xrandr --output HDMI-1 --rotate left     # portrait, real monitor only
xrandr --output HDMI-1 --rotate normal
```

## 6. Check touch (real monitor only)

```bash
sudo libinput list-devices | grep -B2 -A8 -i touch
xinput map-to-output "<touch device name>" HDMI-1
```

## 7. Show the OpenBridge dashboard full screen

With [OpenBridge installed](../../START_HERE.md) and running:

```bash
chromium --kiosk --force-device-scale-factor=1.5 http://127.0.0.1:18765/
```
