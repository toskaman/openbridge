"""Hardware bench for the OpenBridge Companion: one real phone, end to end, repeatable.

What it does, on a phone attached over adb and a running OpenBridge server (python -m src.server):
  1. optionally installs the APK (adb install -r) and opens the Companion;
  2. runs Discover on the PC, then sends a custom screen (a saved profile, or one generated from the devices);
  3. finds each requested control on the phone's screen (uiautomator), long-presses it like a person would,
     reads the result line the phone shows, and checks the PC's own record of the press;
  4. writes a JSON report and screenshots. Exit code 0 only when every press reached the expected outcome.

    python -m dev.companion_bench --serial BV9300PEEA0004883 --relay relay-f46bb37d5c74 --press "Vol +" --out artifacts/bench
    python -m dev.companion_bench --serial ... --relay ... --install --generate --press "Vol +" --press "Vol −"

Animations are turned off during the run (uiautomator needs an idle screen) and restored after. Nothing else on the
phone is changed. Results are REAL_HARDWARE only for the phone and the actions pressed; never count a run without
the phone attached.
"""
import argparse
import json
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

BASE = 'http://127.0.0.1:18765'
PKG = 'fr.openbridge.companion'
DONE = ('done', 'fait')


class Bench:
    def __init__(self, serial, base=BASE, out='artifacts/bench', adb='adb'):
        self.serial, self.base, self.adb = serial, base, adb
        self.out = Path(out) / time.strftime('%Y%m%d-%H%M%S')
        self.out.mkdir(parents=True, exist_ok=True)
        self.report = {'serial_suffix': serial[-4:], 'started': time.strftime('%Y-%m-%dT%H:%M:%S%z'), 'steps': []}

    # ---------- adb ----------
    def sh(self, *args, timeout=60):
        r = subprocess.run([self.adb, '-s', self.serial, *args], capture_output=True, text=True, encoding='utf-8',
                           errors='replace', timeout=timeout)
        return (r.stdout or '') + (r.stderr or '')

    def shot(self, name):
        path = self.out / f'{name}.png'
        with open(path, 'wb') as f:
            subprocess.run([self.adb, '-s', self.serial, 'exec-out', 'screencap', '-p'], stdout=f, timeout=30)
        return str(path)

    def nodes(self):
        """(text, bounds center) of every visible node with text, from a uiautomator dump."""
        self.sh('shell', 'uiautomator', 'dump', '/sdcard/ob-bench.xml')
        xml = self.sh('exec-out', 'cat', '/sdcard/ob-bench.xml')
        out = []
        for node in re.findall(r'<node [^>]*>', xml):
            text = re.search(r' text="([^"]*)"', node)
            box = re.search(r'bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', node)
            if text and text.group(1) and box:
                x1, y1, x2, y2 = map(int, box.groups())
                out.append((_unescape(text.group(1)), ((x1 + x2) // 2, (y1 + y2) // 2), (x1, y1, x2, y2)))
        return out

    def find(self, label, scrolls=6):
        for _ in range(scrolls + 1):
            hit = next((n for n in self.nodes() if n[0] == label and n[2][3] - n[2][1] > 20), None)
            if hit:
                return hit[1]
            self.sh('shell', 'input', 'swipe', '540', '1700', '540', '900', '300')
            time.sleep(0.6)
        return None

    # ---------- PC ----------
    def api(self, method, path, body=None, timeout=120):
        tok = json.loads(urllib.request.urlopen(self.base + '/api/session', timeout=10).read())['csrf_token']
        req = urllib.request.Request(self.base + path, data=None if body is None else json.dumps(body).encode(), method=method,
                                     headers={'Content-Type': 'application/json', 'X-CSRF-Token': tok, 'Origin': self.base})
        try:
            r = urllib.request.urlopen(req, timeout=timeout)
            return r.status, json.loads(r.read() or b'null')
        except urllib.error.HTTPError as e:
            return e.code, {'error': e.read().decode('utf-8', 'replace')[:300]}

    def step(self, name, ok, **detail):
        self.report['steps'].append(dict(name=name, ok=bool(ok), **detail))
        print(('PASS ' if ok else 'FAIL ') + name.encode('ascii', 'backslashreplace').decode(), json.dumps(detail)[:300], flush=True)   # any console
        return ok

    # ---------- run ----------
    def run(self, relay, presses, install=None, profile=None, generate=False):
        anim = self.sh('shell', 'settings', 'get', 'global', 'animator_duration_scale').strip() or '1'
        try:
            self.sh('shell', 'settings', 'put', 'global', 'animator_duration_scale', '0')
            self.sh('shell', 'svc', 'power', 'stayon', 'true')
            self.sh('shell', 'input', 'keyevent', 'KEYCODE_WAKEUP')
            self.sh('shell', 'wm', 'dismiss-keyguard')
            if install:
                out = self.sh('install', '-r', install, timeout=180)
                self.step('install', 'Success' in out, output=out.strip().splitlines()[-1:])
            ver = re.search(r'versionName=(\S+)', self.sh('shell', 'dumpsys', 'package', PKG))
            self.report['companion_version'] = ver.group(1) if ver else None
            self.sh('shell', 'am', 'start', '-n', f'{PKG}/.MainActivity')
            time.sleep(3)
            code, _ = self.api('POST', '/api/fabric-discover', {'device_id': 'fabric'}, timeout=240)
            self.step('discover', code == 200, status=code)
            if generate:
                code, body = self.api('POST', '/api/v2/control_profiles/generate',
                                      {'relay_id': relay, 'save': True, 'name': 'Bench ' + time.strftime('%H%M%S')})
                profile = (body.get('profile') or {}).get('id') if code == 200 else None
                self.step('generate', profile is not None, status=code, controls=[b['label'] for b in body.get('buttons', [])] if code == 200 else body)
            if profile:
                code, body = self.api('POST', '/api/v2/control_profiles/apply', {'relay_id': relay, 'profile_id': profile, 'consent': True})
                self.step('apply', code == 200, status=code, buttons=body.get('buttons') if code == 200 else body)
                time.sleep(3)
            self.report['screens'] = [self.shot('screen-before')]
            ok_all = True
            for i, label in enumerate(presses):
                ok_all &= self.press(relay, label, i)
            self.report['screens'].append(self.shot('screen-after'))
            return ok_all
        finally:
            self.sh('shell', 'settings', 'put', 'global', 'animator_duration_scale', anim)
            self.sh('shell', 'svc', 'power', 'stayon', 'false')
            self.report['finished'] = time.strftime('%Y-%m-%dT%H:%M:%S%z')
            (self.out / 'report.json').write_text(json.dumps(self.report, indent=1, ensure_ascii=False), encoding='utf-8')
            print('Report', self.out / 'report.json')

    def press(self, relay, label, i):
        at = self.find(label)
        if not self.step(f'find "{label}"', at is not None):
            return False
        _, before = self.api('GET', '/api/v2/remote_controls')
        n_before = len((before or {}).get('history') or [])
        self.sh('shell', 'input', 'swipe', str(at[0]), str(at[1]), str(at[0]), str(at[1]), '1200')   # hold to send
        line, pc = None, None
        for _ in range(20):
            time.sleep(1)
            line = next((t for t, _, _ in self.nodes() if t.startswith(label + ':') or t.startswith(label + ' :')), None)
            _, after = self.api('GET', '/api/v2/remote_controls')
            hist = (after or {}).get('history') or []
            pc = next((h for h in reversed(hist[n_before:]) if h.get('relay_id') == relay), None)
            if line and pc:
                break
        self.shot(f'press-{i + 1}')
        ok = bool(line) and any(w in line.lower() for w in DONE) and bool(pc) and pc.get('state') in ('EXECUTED', 'VERIFIED')
        return self.step(f'press "{label}"', ok, phone_line=line, pc_state=(pc or {}).get('state'), pc_reason=(pc or {}).get('reason'))


def _unescape(s):
    return s.replace('&amp;', '&').replace('&quot;', '"').replace('&#39;', "'").replace('&lt;', '<').replace('&gt;', '>')


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('--serial', required=True, help='adb serial of the phone')
    p.add_argument('--relay', required=True, help='relay id of its paired Companion (see the Controls page)')
    p.add_argument('--press', action='append', default=[], help='label of a control to long-press (repeatable)')
    p.add_argument('--install', help='APK to install first (adb install -r)')
    p.add_argument('--profile', help='profile id to send before pressing')
    p.add_argument('--generate', action='store_true', help='generate a profile from the devices and send it')
    p.add_argument('--base', default=BASE)
    p.add_argument('--out', default='artifacts/bench')
    a = p.parse_args(argv)
    ok = Bench(a.serial, a.base, a.out).run(a.relay, a.press, install=a.install, profile=a.profile, generate=a.generate)
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
