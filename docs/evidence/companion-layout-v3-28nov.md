# Companion layout v3 and on-device editor: live run on a real phone (28-Nov-2026)

Branch `feat/custom-ui-companion` (PR #226, on top of #225). Phone: Blackview BV9300 Pro, Android 13, paired
Companion (`aead1`), reached over USB adb forward. PC: Windows, `python -m src.server`, owner state.
Screens: [`frames-28nov-layout-v3/`](frames-28nov-layout-v3/).

## Verified results (REAL_HARDWARE, phone only)

| # | What | Result | Oracle |
|---|------|--------|--------|
| 1 | APK with layout v3 installed over the paired 0.15 app (`adb install -r`) | pairing kept | `get_status` signed reply, `controls_v3` reported |
| 2 | Profile applied: 2 pages, 3 sections, 2 columns, violet/glass theme, slider, switch, confirm, wide button, colors | rendered as built | screenshots 01, 02 |
| 3 | Long press **Vol +** (`tv_volume_step` on the phone) | `Vol +: done` | Android volume panel appeared on the phone (screenshot 06) |
| 4 | Long press **Restart phone app** (confirm type) | dialog, then `done` | confirm dialog shown in French; result line on the screen |
| 5 | Slider set to 7, long press **Set** (`tv_volume_set`) | PC refused: `dependency unready` | honest refusal shown on the screen; the phone volume was not probed, so the slider route was not ready |
| 6 | Edit > Move up | PC profile reordered and sent back | `GET /api/v2/control_profiles` order changed |
| 7 | Edit > Add from palette on the TV tab (Netflix on the Android TV) | added on the TV tab | profile row `["Netflix", "TV", ...]` (screenshots 04, 05) |
| 8 | Edit > Remove (with confirmation) | removed | profile row gone |
| 9 | PC switch "Edit from the screen" off, then on | Edit button hidden, then shown | screenshots taken 4 s after each call |

## Findings (fixed in the same PR)

1. **An updated Companion stayed "old" until re-paired.** The PC kept the capabilities declared at pairing time, so
   the updated app was sent plain buttons. Fix: `src/server.py` refreshes capabilities from every signed `get_status`
   (restore and scan). Test: `tests/fabric/test_relay_store.py::test_capabilities_follow_the_companion_after_an_update`.
2. **Add from palette refused after a minute.** The palette was rebuilt at add time and USB routes have a 60 s lease,
   so a stale route removed the item. Fix: "Add" picks from the palette last sent to the screen (the layout is still
   checked when applied). Test in `tests/runtime/test_custom_ui.py`.
3. **An added control landed on a third, unnamed tab.** Fix: the screen sends the tab it shows; the PC puts the control
   there (or on the first tab).
4. **A button kept "Sending…" after the answer.** Fix in `MainActivity` (busy state recorded at press time).
5. **New strings were English only; the edit bar wrapped "Columns".** French strings added; the bar scrolls.

## Not covered

- Android TV and Wear OS rendering were not run on hardware (the TV switch was not pressed: it would power the
  owner's TV). Phone only, n=1 device, 1 session.
- The slider path was proven up to the PC's readiness check, not to a volume change.
