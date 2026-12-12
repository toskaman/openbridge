"""CI: real adb on the runner, and OpenBridge handles it with no device attached.

The unit tests run without adb. This check runs where adb exists and no phone is
connected, so it covers the branch between the two: `adb devices` answers an empty
list, discovery says so instead of crashing, and a capture on a serial that is not
there fails as a refused call.

    python scripts/verify/adb_smoke.py
"""
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.adapters.android import AndroidAdapter


def main() -> int:
    executable = shutil.which('adb')
    if not executable:
        print('FAIL: adb is not installed on this runner')
        return 1
    version = subprocess.run([executable, 'version'], capture_output=True, text=True, timeout=30)
    first = (version.stdout or version.stderr).splitlines()[:1]
    print('adb:', first[0] if first else '(no version line)', 'at', executable)
    if version.returncode != 0:
        print('FAIL: adb version returned', version.returncode)
        return 1

    adapter = AndroidAdapter()
    inventory = adapter.discover()
    print('discovery status:', inventory['status'], 'devices:', len(inventory['devices']))
    if inventory['status'] not in ('WAITING_FOR_DEVICE', 'READY'):
        print('FAIL: discovery should wait for a device, not report', inventory['status'])
        return 1

    listing = adapter._run(['devices', '-l'])
    if 'List of devices attached' not in listing:
        print('FAIL: adb devices output is not the expected listing')
        return 1

    try:
        adapter.screencap('emulator-5554')
    except ValueError as error:
        print('absent serial refused as:', error)
    else:
        print('FAIL: a capture on an absent serial must raise ValueError')
        return 1

    print('adb smoke OK: adb runs, discovery waits, an absent serial is refused')
    return 0


if __name__ == '__main__':
    sys.exit(main())
