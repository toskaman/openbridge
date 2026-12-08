# Custom controls

> 🇫🇷 [Lire en français](CUSTOM_CONTROLS.fr.md)

Build your own screen for each device paired with OpenBridge: a TV, a watch or a phone running the
OpenBridge Companion. Put buttons, switches and sliders on it, group them in sections and pages (tabs), give it a
theme, save it as profiles ("Movie night", "Cleaning") and switch from one to another in one click. Developers can
write the same screen as a JSON file.

<p align="center"><img src="assets/readme/custom-controls.webp" width="90%" alt="The Controls page: screens on the left, the profile's buttons in the middle, a live preview of the watch on the right"></p>
<p align="center"><sub>The Controls page (screenshot taken on test fixtures).</sub></p>

## In four steps

1. Open **Controls** in the left menu and pick the screen you want to customise.
2. Create a profile: start empty, start from a ready-made set (TV remote, robot vacuum), or copy what is on
   the screen now, for example buttons OpenBridge made for you from a request.
3. Add buttons. For each one: choose the device it controls, what it does, a few options if needed, and the
   text shown on the button (a suggestion is filled in for you). Then its type and look (below).
4. Press **Send to the watch** (or TV, or phone), check the list, confirm. The buttons appear on the screen.

Or press **Generate from my devices**: OpenBridge proposes a full screen with one section per device it found
(screen switch, volume slider and apps for a TV, start / pause / dock for a robot vacuum...), using only actions that
are ready right now. It becomes a new profile you can change before sending.

<p align="center"><img src="assets/readme/custom-controls-editor.webp" width="60%" alt="Adding a button: choose the device, the action, the options and the text"></p>

## Types and look

| Type | What a press does |
|---|---|
| **Button** | Runs its action once. |
| **Asks first** | The screen asks for confirmation before running it. |
| **Switch** | On runs the action, off runs a second action on the same device (for example screen on / screen off). |
| **Slider** | Moves one number option of the action (for example the TV volume) inside the range you choose, by steps. |

Each control can also have a **page** (a tab on the Companion), a **section** (a heading, usually the device name),
an **icon**, a **color** and a **size** (normal or full width). In **Screen look** you choose the number of columns
(1 to 3) and a theme: accent color, background (dark, glass, plain, light), corner radius and density (compact,
normal, large). A watch always uses one column.

Pages, sections, look, switches, sliders and more than 12 buttons (up to 32) need a Companion that supports
layout v3. An older Companion still receives plain buttons: the look is left out, and a profile with switches,
sliders or more than 12 buttons asks you to update the Companion before sending.

## Custom UI files

Every screen can also be written as one readable JSON file, `<name>.obui.json`:

```json
{
  "$schema": "https://raw.githubusercontent.com/toskaman/openbridge/main/docs/schemas/openbridge-ui.schema.json",
  "openbridge_ui": 1,
  "name": "Living room",
  "theme": { "accent": "violet", "background": "glass", "radius": 18, "density": "normal" },
  "columns": 2,
  "pages": [
    { "name": "TV", "sections": [
      { "name": "Living room TV", "controls": [
        { "label": "Screen", "type": "switch", "action": "tv_wake", "off": { "action": "tv_sleep" }, "device": "Android TV" },
        { "label": "Volume", "type": "slider", "action": "tv_volume_set", "slide": "value", "min": 0, "max": 60, "step": 5, "device": "Android TV", "icon": "volume" },
        { "label": "Vol +", "action": "tv_volume_step", "options": { "direction": "up" }, "device": "Android TV", "icon": "plus" }
      ]}
    ]}
  ]
}
```

- `pages` hold `sections`, which hold `controls`. A file with a single page can use `sections` (or even
  `controls`) at the top level instead.
- A control is `label`, `action` (an OpenBridge action, see `GET /api/v2/skills`), `device` (its name on the Devices
  page), `options`, and optionally `type` (`button`, `confirm`, `switch`, `slider`), `icon`, `color`, `size`.
  A switch adds `"off": {"action", "options"}`; a slider adds `slide` (the number option it moves), `min`, `max`, `step`.
- The [JSON Schema](schemas/openbridge-ui.schema.json) lists every allowed value. With the `$schema` line, VS Code
  completes and checks the file as you type. A full example: [living-room.obui.json](examples/custom-ui/living-room.obui.json).

Three ways to use a file:

1. **Edit as JSON** on the Controls page: the current profile as JSON, checked by the server as you type. Apply it,
   copy it, download it, or open a file from disk.
2. **Files**: the custom UI folder on this PC (`custom-ui` next to `runtime-state.json`, or the folder in
   `OPENBRIDGE_CUSTOM_UI_DIR`). Every `*.obui.json` file in it is listed; **Use on this screen** turns one into a
   profile linked to the file, and **Save it as a file** writes the current profile there.
3. **Live reload**: on a profile linked to a file, turn on *Live reload when the file is saved* (OpenBridge asks
   for your consent once). From then on, every save of the file updates the profile and, when that profile is the one
   on the screen, sends it again. A file with an error is ignored: the profile shows the error and the screen keeps
   the last good version.

A file is data, never a way around the checks: it can only use actions from the OpenBridge catalog (`pc_run` never),
and every control is checked exactly like one made in the editor.

## On the Companion

The phone, TV and watch apps show the layout as you built it: page tabs at the top, a heading per section, a grid of
1 to 3 columns (one on a watch), icons and colors, full-width controls and the theme. A switch shows its position and
a slider its value; both change only once the PC confirms the action ran. Every action still needs a **long press**
(a tap never sends): hold a button or a switch, or drag a slider (D-pad left / right on a TV) and hold **Set**.

**Edit from the screen.** Press **Edit** on the Companion, then tap a control to move it, change its icon, color,
size, section or page, or remove it. **Add** lists the controls OpenBridge can make from the devices it found (the control goes on the tab you are on),
**Generate** rebuilds the screen from them, and **Columns** changes the grid. Each edit is sent to the PC, checked
like any other change and saved in the screen's active profile, which is then sent back: the Controls page on the PC
always shows what the screen shows. Turn **Edit from the screen** off on the Controls page to stop a screen from
changing its own layout. The Companion never receives an action, a target or an option, only labels and ids.

## Good to know

- **Saving never changes the screen.** Every edit is saved at once on this PC; the screen only changes when you
  press Send and confirm.
- **Each press runs its action once,** through the same checks as the rest of OpenBridge: the server checks every
  button again when you send a profile (known action, valid options, device found), and a press goes through the
  usual approval rails and receipts.
- **Up to 32 controls per screen (12 on an older Companion), 8 pages, 16 profiles per screen.** Reorder
  controls by dragging them, or with the arrows.
- **Devices are remembered by name.** If a device is not found when you send a profile, OpenBridge tells you which
  one; run Discover on the Devices page and send again.
- **After a restart** of the PC or of the Companion, the last profile you sent comes back on the screen by itself.
- **Remove from screen** clears the buttons from the device; your profiles are kept.
- Buttons from an approved plan or a saved skill can be seen in "On the watch now" but not copied into a profile:
  build one with the same actions instead.
- Running a command on a PC (`pc_run`) is never available as a one-tap button; it keeps its own approval step.

## No screen paired yet?

The page offers **Try the editor with a demo watch**. The demo is SIMULATED: nothing is saved or sent to a device.

## For developers

| Route | What it does |
|---|---|
| `GET /api/v2/control_profiles` | Profiles per screen, what each screen shows now, limits |
| `POST /api/v2/control_profiles/save` | `{relay_id, profile_id?, name, buttons}`: create or update, installs nothing |
| `POST /api/v2/control_profiles/delete` | `{relay_id, profile_id}` |
| `POST /api/v2/control_profiles/apply` | `{relay_id, profile_id, consent: true}`: send to the screen |
| `POST /api/v2/control_profiles/capture` | `{relay_id, name}`: copy the screen's current buttons into a new profile |
| `POST /api/v2/control_profiles/clear` | `{relay_id, consent: true}`: remove every button from the screen |
| `POST /api/v2/control_profiles/generate` | `{relay_id, form_factor?, devices?, name?, save?}`: a full screen from the devices found (saved only with `save: true`) |
| `POST /api/v2/control_profiles/device_edit` | `{relay_id, allowed}`: let (or stop) a layout v3 screen edit its own layout |
| `POST /api/v2/control_profiles/live` | `{relay_id, profile_id, live, consent: true}`: live reload from the linked file |
| `GET /api/v2/custom_ui` | The custom UI folder and its files (valid or not, with the error) |
| `GET /api/v2/custom_ui/schema` | The JSON Schema of a UI file |
| `POST /api/v2/custom_ui/validate` | `{doc}`: full check of a UI document, returns the controls or the first error |
| `POST /api/v2/custom_ui/import` | `{relay_id, file \| doc, profile_id?}`: a profile from a file (linked) or a pasted document |
| `POST /api/v2/custom_ui/export` | `{relay_id, profile_id, file?}`: write the profile as a file in the folder |

A button is `{label, skill_id, device, device_key, params}`, plus optionally `kind` (`confirm`, `toggle`, `slider`),
`page`, `section`, `icon`, `color`, `size`, `slider: {param, min, max, step}` and `off: {skill_id, params}`; a profile
can carry `layout: {columns, theme}`. Profiles are stored in `runtime-state.json` under `control_profiles`.

On the relay protocol, a Companion that reports the `controls_v3` capability receives `set_controls` with a `layout`
object (`columns`, `theme`) and controls that may carry `page`, `section`, `icon`, `color`, `size`, `min`, `max`,
`step` and `state` (kinds `toggle` and `slider` added). It never receives a skill, a target or a parameter. A press on
a switch or slider adds `value` (1/0, or the slider position); the PC runs the "on" or "off" action, or puts the
position (inside the owner's range, on a step) in the slider's option, and refuses anything else. The PC also sends `set_palette`
(`{items: [{palette_id, label, section?, icon?, kind?}], editable}`, up to 48 items, no action): what the screen may
add in its own editor ("Add" picks from the last palette sent, plus the tab shown as `page`). An edit made on the screen comes back as the typed command `__layout_edit__:{json}` (480 bytes
at most; ops `move`, `remove`, `look`, `add`, `generate`, `columns`) and is answered with `report_command`. Code: [`src/runtime/control_profiles.py`](../src/runtime/control_profiles.py), [`src/runtime/custom_ui.py`](../src/runtime/custom_ui.py),
[`src/ui/views/controls_view.js`](../src/ui/views/controls_view.js). Tests:
[`tests/runtime/test_control_profiles.py`](../tests/runtime/test_control_profiles.py),
[`tests/runtime/test_control_layout_v3.py`](../tests/runtime/test_control_layout_v3.py),
[`tests/runtime/test_custom_ui.py`](../tests/runtime/test_custom_ui.py). After changing the protocol constants, run
`python -m src.runtime.custom_ui` to refresh the JSON Schema (a test checks it).
