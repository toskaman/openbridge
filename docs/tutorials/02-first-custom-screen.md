# 2. Your first custom screen

> 🇫🇷 [Lire en français](02-first-custom-screen.fr.md)

You will put buttons, a switch and a volume slider on the phone, grouped by device, in one minute, then adjust them.

## Generate it

1. On the PC, open **Custom controls** in the left menu and pick your phone in the screen list.
2. Press **Generate from my devices**. OpenBridge proposes a screen with one section per device it found, using only
   actions that are ready right now (TV screen on/off, volume, apps; robot vacuum start/pause/dock...).
3. Check the list, then **Create the profile**.
4. Press **Send to the phone** and confirm.

<p align="center"><img src="../evidence/frames-28nov-layout-v3/01-home-tab.jpg" width="320" alt="A custom screen on the phone: Home and TV tabs, a Phone section with a volume slider, Vol + and Vol - buttons and a wide Open OpenBridge button"></p>

## Use it

- Every action needs a **long press**: a tap never sends anything (no accidental presses in a pocket).
- A **switch** turns something on or off; it moves only once the PC confirms the action ran.
- A **slider**: drag it (D-pad left/right on a TV), then hold **Set**.
- A button **marked red** asks for confirmation first.

The line under the buttons says what happened, in the phone's language: *Vol + : fait*, or why it did not run.

<p align="center"><img src="../evidence/frames-28nov-layout-v3/06-vol-plus-done.jpg" width="320" alt="After a long press on Vol +, the phone shows its volume panel and the line Vol +: done"></p>

## Adjust it on the PC

In the profile, each control has a type (button, asks first, switch, slider) and a look: page (tab), section, icon,
color, full width. **Screen look** sets the columns (1 to 3) and the theme. Developers can press **Edit as JSON** or
**Files** to work on the screen as a `*.obui.json` file ([format](../CUSTOM_CONTROLS.md#custom-ui-files)).

Next: [Change your screen from the phone](03-edit-on-the-phone.md).
