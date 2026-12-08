# Device profiles (what "Generate from my devices" proposes)

> 🇫🇷 [Lire en français](DEVICE_PROFILES.fr.md)

For each kind of device, a small JSON file says which controls make sense: a TV gets a screen switch, an exact volume
slider, volume steps and apps; a robot vacuum gets start, pause, dock and find. "Generate from my devices" (Custom
controls page, or **Generate** on the Companion) reads these files, keeps only the actions that are ready right now
on your devices, and builds the screen.

## Add your own

Put a `*.obdev.json` file in the `device-profiles` folder next to your custom UI folder (the Custom controls page,
**Files**, shows that folder), or in `OPENBRIDGE_DEVICE_PROFILES_DIR`. No restart needed.

```json
{
  "$schema": "https://raw.githubusercontent.com/toskaman/openbridge/main/docs/schemas/openbridge-device.schema.json",
  "openbridge_device": 1,
  "name": "NVIDIA Shield",
  "match": {"category": ["tv"], "model": "shield"},
  "controls": [
    {"label": "Screen", "action": "tv_wake", "type": "switch", "off": {"action": "tv_sleep"}, "icon": "power", "size": "wide"},
    {"label": "Plex", "action": "app_launch", "options": {"package": "com.plexapp.android"}, "icon": "app"}
  ]
}
```

- `match.category`: one or more of `tv`, `phone`, `tablet`, `android`, `watch`, `vacuum`, `computer`, `light`, `plug`,
  `fan`, `media_player`, `thermostat`, `cover`, `lock`, `robot`, `appliance`, `media`, `router`, `glasses`, `iot`.
- `match.model`, `match.manufacturer`: optional patterns (case-insensitive regular expressions) on what discovery read.
- The most specific profile wins: model > manufacturer > category; yours beats a built-in at the same level.
- `controls`: the same fields as a [custom UI file](CUSTOM_CONTROLS.md#custom-ui-files) control. A volume slider is
  resized to the range measured on the device.
- A file with an error is skipped and listed with the reason: `GET /api/v2/device_profiles`.

Nothing in a profile grants anything: every control is checked against the action catalog and needs a ready route on
that device. Built-in profiles: [`src/runtime/device_profiles/`](../src/runtime/device_profiles). JSON Schema:
[`docs/schemas/openbridge-device.schema.json`](schemas/openbridge-device.schema.json) (`python -m
src.runtime.device_profiles` regenerates it). Pull requests with profiles for your devices are welcome.
