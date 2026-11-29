"""Nightly hardware bench: run dev/companion_bench.py on the phone plugged into this PC, unattended, and keep a log.

    python -m dev.nightly_bench                       # auto: the only adb phone, its paired Companion, press "Open OpenBridge"
    python -m dev.nightly_bench --press "Vol +" --serial ... --relay ...

* Starts `python -m src.server` when no OpenBridge server answers on 127.0.0.1:18765, and stops it afterwards.
* Never changes the screen's layout (no --generate): it presses controls already on the phone's active profile.
  The default press, "Open OpenBridge", only brings the Companion to the front.
* Writes artifacts/bench/latest.json and appends one line to artifacts/bench/history.jsonl; exit code 0 = PASS.

Schedule it (Windows, every night at 03:17):
    schtasks /Create /SC DAILY /ST 03:17 /TN "OpenBridge nightly bench" /TR "cmd /c cd /d C:\\path\\to\\openbridge && python -m dev.nightly_bench"
"""
import argparse
import json
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

BASE = 'http://127.0.0.1:18765'
OUT = Path('artifacts/bench')


def up(base=BASE):
    try:
        urllib.request.urlopen(base + '/api/session', timeout=3)
        return True
    except OSError:
        return False


def start_server():
    flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
    p = subprocess.Popen([sys.executable, '-m', 'src.server'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags)
    for _ in range(60):
        if up():
            return p
        time.sleep(0.5)
    p.terminate()
    raise SystemExit('FAIL: OpenBridge server did not start')


def attached(adb='adb'):
    out = subprocess.run([adb, 'devices'], capture_output=True, text=True, timeout=20).stdout
    return [line.split()[0] for line in out.splitlines()[1:] if line.strip().endswith('\tdevice') and not line.startswith('emulator-')]


def pairings():
    """{adb serial: relay id} of the Companions paired with this PC (relay ids only, keys stay in the vault)."""
    import os
    from src.fabric.credential_vault import Vault
    from src.fabric.relay_store import RelayStore
    root = Path(os.environ.get('LOCALAPPDATA', str(Path.home() / '.local/share'))) / 'OpenBridge'
    return {ser: rid for rid, ser, *_ in RelayStore(root / 'relays.json', Vault()).load()}


def pick(serials, paired):
    """The attached device with a paired Companion (a TV or a phone without one is skipped)."""
    ready = [s for s in serials if s in paired]
    if len(ready) != 1:
        raise SystemExit(f'FAIL: {len(ready)} attached device(s) with a paired Companion ({len(serials)} on adb); '
                         'plug the bench phone in, or pass --serial and --relay')
    return ready[0], paired[ready[0]]


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('--serial')
    p.add_argument('--relay')
    p.add_argument('--press', action='append')
    a = p.parse_args(argv)
    from dev.companion_bench import Bench
    started = None if up() else start_server()
    try:
        if a.serial and a.relay:
            serial, relay = a.serial, a.relay
        else:
            serial, relay = pick([a.serial] if a.serial else attached(), pairings())
        bench = Bench(serial, BASE, str(OUT))
        ok = bench.run(relay, a.press or ['Open OpenBridge'])
    finally:
        if started is not None:
            started.terminate()
    summary = {'ok': bool(ok), 'at': time.strftime('%Y-%m-%dT%H:%M:%S%z'), 'report': str(bench.out / 'report.json'),
               'steps': [{'name': s['name'], 'ok': s['ok']} for s in bench.report['steps']],
               'companion_version': bench.report.get('companion_version')}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / 'latest.json').write_text(json.dumps(summary, indent=1), encoding='utf-8')
    with open(OUT / 'history.jsonl', 'a', encoding='utf-8') as f:
        f.write(json.dumps(summary) + '\n')
    print('NIGHTLY', 'PASS' if ok else 'FAIL', summary['at'])
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
