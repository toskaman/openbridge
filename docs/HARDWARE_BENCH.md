# Hardware bench (Companion on a real phone)

`dev/companion_bench.py` runs the same checks a person would, on a real phone attached to the PC, and says PASS or
FAIL for each step. Use it before a release, after a Companion change, or every night on a bench PC.

```
python -m src.server                                   # in another terminal
python -m dev.companion_bench --serial <adb serial> --relay <relay id> --generate --press "Vol +" --out artifacts/bench
```

| Option | Effect |
|---|---|
| `--install path.apk` | `adb install -r` first (pairing kept) |
| `--generate` | Generate from my devices, save, send to the phone |
| `--profile p-xxxx` | send an existing profile instead |
| `--press "Label"` | find the control by its text, hold it 1.2 s, then check the phone's result line **and** the PC's record (repeatable) |

Output: `artifacts/bench/<time>/report.json` and screenshots. Exit code 0 only when every step passed.

The bench turns Android animations off during the run (the screen reader it uses needs a still screen; the
Companion honours "Remove animations") and restores the owner's setting afterwards. Only the phone's own volume,
apps and the Companion are touched by the default presses; pressing a TV control acts on the real TV.

A run counts as REAL_HARDWARE evidence only for that phone and the actions pressed. First run:
[evidence](evidence/companion-bench-28nov.md).

Every night on a Windows bench PC (Task Scheduler), with the phone plugged in:

```
schtasks /Create /SC DAILY /ST 03:15 /TN "OpenBridge bench" /TR "cmd /c cd /d C:\path\to\openbridge && python -m dev.companion_bench --serial <serial> --relay <relay id> --press \"Open OpenBridge\" --out artifacts\bench"
```
