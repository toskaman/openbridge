# Companion hardware bench, first run (28-Nov-2026)

Script: [`dev/companion_bench.py`](../../dev/companion_bench.py). Phone: Blackview BV9300 Pro (Android 13), USB adb,
paired Companion. PC: Windows, `python -m src.server` from branch `feat/discover-features-onboarding` (stacked on #226).
Report: [`frames-28nov-bench/report.json`](frames-28nov-bench/report.json).

## What ran (REAL_HARDWARE, phone only)

| Step | Result | Oracle |
|---|---|---|
| Update from the PC: `GET /api/v2/companion/updates` showed the screen as `unknown` (pre-0.16 app), `POST /api/v2/companion/update` installed 0.16.0 | `INSTALLED` in 1 attempt; then `current`, version 0.16.0 / 16 | `dumpsys package` versionName=0.16.0; signed status read back by the PC |
| Discover, then the automatic read-only probe | the phone's volume range was measured with no manual step | "Volume" slider for the phone offered by Generate (it needs the measured range) |
| Generate from my devices + apply | 9 controls (TV section, phone section with the slider) | screenshot |
| Long press "Vol + (BV9300 Pro)", found by uiautomator | phone line `Vol + (BV9300 Pro): fait`, PC `EXECUTED` | both read independently by the bench |
| Long press "Open OpenBridge" | phone line `Open OpenBridge: fait`, PC `EXECUTED` | both read independently |

The result lines are in French because the phone is set to French: the plain-message change is visible end to end.

<p align="center"><img src="frames-28nov-bench/generated-screen-after-press.jpg" width="320" alt="Generated screen on the phone after the bench pressed Vol +: TV and phone sections, a volume slider, and the line Vol + (BV9300 Pro): fait"></p>

## Finding (fixed in the same branch)

`uiautomator dump` could not read the screen ("could not get idle state"): the voice orb redrew every frame even with
animations off. The orb and the flow overlay now honour Android's "Remove animations" setting
(`ValueAnimator.areAnimatorsEnabled()`): the orb is drawn still and redrawn on changes only, and no comets are shown.
That is an accessibility fix as much as a test fix. The bench turns animations off for its run and restores the
owner's value afterwards (0.5 on this phone, restored).

## Not covered

Android TV and Wear OS; the TV controls were generated but not pressed (they act on the owner's TV). n=1 phone.
