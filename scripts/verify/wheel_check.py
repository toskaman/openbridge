"""Install OpenBridge like a user would (`pip install`), away from the checkout, and check that all of it works.

A checkout hides packaging mistakes: `src` is importable from the current folder, every file is there and CI adds
optional packages. This check builds the wheel (or takes one), installs it alone in a fresh virtual environment with
no optional dependency, changes to an empty folder and then runs what a user runs:

- every module of the package is imported, and the `src` package never appears;
- `openbridge version`, `demo`, `doctor`, `backup`, `restore`;
- `openbridge-server`: every page file, every GET route and every POST route answers (no cut connection, no HTTP 500);
- a port that is already used gives one sentence, and SIGTERM stops the server cleanly.

    python scripts/verify/wheel_check.py                 # build the wheel, then check it
    python scripts/verify/wheel_check.py --wheel dist/openbridge-0.8.0-py3-none-any.whl
    python scripts/verify/wheel_check.py --editable      # the same for `pip install -e .`

Needs pip and setuptools 77 or newer in the Python that runs it (or `uv`). No device, model or network is used by the check.
"""
import argparse
import http.client
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WINDOWS = os.name == 'nt'
OPTIONAL = {'bleak', 'tinytuya', 'tuya_sharing', 'PIL', 'piper', 'faster_whisper', 'cryptography', 'yaml', 'numpy',
            'soundcard', 'sounddevice', 'pyaudiowpatch', 'onnxruntime', 'torch', 'transformers', 'huggingface_hub', 'tkinter',
            '_tkinter'}

IMPORT_ALL = '''
import importlib, json, pkgutil, sys
import openbridge
optional = set(json.loads(sys.argv[1]))
failed = []
for info in pkgutil.walk_packages(openbridge.__path__, 'openbridge.'):
    if info.name.endswith('__main__'):
        continue
    try:
        importlib.import_module(info.name)
    except ImportError as exc:
        if (exc.name or '').split('.')[0] not in optional:
            failed.append('%s: %s' % (info.name, exc))
    except Exception as exc:
        failed.append('%s: %s: %s' % (info.name, type(exc).__name__, exc))
if any(name == 'src' or name.startswith('src.') for name in sys.modules):
    failed.append('the src package was imported next to openbridge')
from openbridge.runtime import tutorial_help, whats_new
from openbridge.spatial import gateway
from openbridge.sdk import adapter_contract
if not whats_new.entries('en') or not whats_new.entries('fr'):
    failed.append("What's new is empty")
for topic in tutorial_help.TOPICS:
    for lang in ('en', 'fr'):
        try:
            tutorial_help.answer(topic, lang)
        except tutorial_help.HelpError as exc:
            failed.append('help %s/%s: %s' % (topic, lang, exc))
print(json.dumps({'version': openbridge.__version__, 'failed': failed}))
'''


class Checks:
    def __init__(self):
        self.failed = []

    def __call__(self, name, ok, detail=''):
        print(('PASS ' if ok else 'FAIL ') + name + (' - %s' % str(detail)[:1500] if detail and not ok else ''), flush=True)
        if not ok:
            self.failed.append(name)
        return ok


def run(cmd, **kw):
    kw.setdefault('timeout', 300)
    return subprocess.run([str(c) for c in cmd], capture_output=True, text=True, encoding='utf-8', errors='replace', **kw)


def must(cmd, **kw):
    r = run(cmd, **kw)
    if r.returncode:
        raise SystemExit('%s failed:\n%s\n%s' % (' '.join(map(str, cmd)), r.stdout[-3000:], r.stderr[-3000:]))
    return r


def _has(module):
    return run([sys.executable, '-c', 'import ' + module]).returncode == 0


def build(out, uv):
    # Built from a copy: setuptools writes build/ and *.egg-info next to pyproject.toml, and an old build/ folder
    # would put its stale files into the wheel.
    copy = Path(out) / 'source'
    shutil.copytree(ROOT, copy, ignore=shutil.ignore_patterns('.git', 'build', '*.egg-info', '__pycache__', 'artifacts', 'captures',
                                                              '_site', 'companion', 'node_modules', '.venv', 'venv'))
    if uv:
        must([uv, 'build', '--wheel', '-o', out, copy])
    else:
        must([sys.executable, '-m', 'pip', 'wheel', '--no-deps', '-w', out, copy])
    return next(Path(out).glob('*.whl'))


def free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


def request(port, method, path, body=None, headers=None):
    conn = http.client.HTTPConnection('127.0.0.1', port, timeout=60)
    try:
        conn.request(method, path, body, headers or {})
        reply = conn.getresponse()
        return reply.status, reply.read()
    except (OSError, http.client.HTTPException) as exc:
        return None, type(exc).__name__.encode()
    finally:
        conn.close()


def check_server(check, commands, work, env, python):
    port = free_port()
    log_path = work / 'server.log'
    with open(log_path, 'wb') as log:
        flags = {'creationflags': subprocess.CREATE_NEW_PROCESS_GROUP} if WINDOWS else {}
        server = subprocess.Popen([str(commands['openbridge-server']), '--port', str(port), '--no-auto-discover'],
                                  cwd=work, env=env, stdout=log, stderr=subprocess.STDOUT, **flags)
    try:
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline and server.poll() is None and request(port, 'GET', '/')[0] != 200:
            time.sleep(0.25)
        if not check('server answers', request(port, 'GET', '/')[0] == 200,
                     log_path.read_text(encoding='utf-8', errors='replace')[-3000:]):
            return
        code = ('import json; from openbridge import server as s; from openbridge.runtime import api_v2 as a; '
                'print(json.dumps([list(s.ASSETS), list(a.GET_ROUTES), list(a.POST_ROUTES)]))')
        assets, gets, posts = json.loads(must([python, '-c', code], cwd=work, env=env).stdout)
        bad = [(p, s) for p in assets for s in [request(port, 'GET', p)[0]] if s != 200]
        check('%d page files' % len(assets), not bad, bad)
        gets += ['/api/session', '/api/devices', '/api/model-status', '/api/fabric', '/api/demo-replay', '/api/demo-setting',
                 '/api/airquality', '/api/voice', '/api/tts/status', '/api/session-changes', '/api/relay-direct-sync']
        answers = [(p, *request(port, 'GET', p)) for p in gets]
        bad = [(p, s, b[:200]) for p, s, b in answers if s is None or s >= 500]
        check('%d GET routes answer' % len(gets), not bad, bad)
        check('recorded demo replay is included', dict((p, s) for p, s, _ in answers)['/api/demo-replay'] == 200)

        token = json.loads(request(port, 'GET', '/api/session')[1])['csrf_token']
        origin = {'Origin': 'http://127.0.0.1:%d' % port, 'X-CSRF-Token': token, 'Content-Type': 'application/json'}
        bad = []
        for path in posts:
            for body in (b'{}', b'[]', b'null', b'"text"'):
                status, reply = request(port, 'POST', path, body, origin)
                # 502 and 503 are honest answers here: there is no MQTT broker and no phone.
                if status is None or status == 500 or (body != b'{}' and status >= 500):
                    bad.append((path, body, status, reply[:200]))
        check('%d POST routes answer' % len(posts), not bad, bad)

        script = {'metadata': {'name': 'Evening'}, 'starters': [{'type': 'time', 'at': '20:00'}],
                  'actions': [{'type': 'delay', 'for': '5 s'}]}
        status, reply = request(port, 'POST', '/api/v2/automations/script/parse',
                                json.dumps({'script': json.dumps(script)}).encode(), origin)
        check('a JSON script is read without PyYAML', status == 200, (status, reply))
        status, reply = request(port, 'POST', '/api/v2/automations/script/parse',
                                json.dumps({'script': 'metadata:\n  name: Evening\n'}).encode(), origin)
        has_yaml = run([python, '-c', 'import yaml']).returncode == 0
        check('a YAML script names the missing package', status == (200 if has_yaml else 409)
              and (has_yaml or b'MISSING_DEPENDENCY' in reply), (status, reply))

        second = run([commands['openbridge-server'], '--port', port], cwd=work, env=env, timeout=60)
        check('a used port is explained', second.returncode != 0 and 'already running' in second.stderr
              and 'Traceback' not in second.stderr, second.stderr[-800:])
    finally:
        if server.poll() is None:
            server.send_signal(signal.CTRL_BREAK_EVENT if WINDOWS else signal.SIGTERM)
        try:
            code = server.wait(timeout=20)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait()
            code = 'killed'
    log = log_path.read_text(encoding='utf-8', errors='replace')
    if not WINDOWS:
        check('SIGTERM stops the server cleanly', code == 0, code)
    check('no traceback in the server log', 'Traceback' not in log, log[-3000:])


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--wheel', type=Path, help='check this wheel instead of building one')
    ap.add_argument('--editable', action='store_true', help='check `pip install -e` of this checkout instead')
    args = ap.parse_args()
    check = Checks()
    uv = None if _has('pip, venv, ensurepip') else shutil.which('uv')
    with tempfile.TemporaryDirectory(prefix='openbridge-wheel-', ignore_cleanup_errors=True) as tmp:
        tmp = Path(tmp).resolve()
        work, home, dist, venv = tmp / 'elsewhere', tmp / 'home', tmp / 'dist', tmp / 'venv'
        for folder in (work, home, dist):
            folder.mkdir()
        what = ['-e', ROOT] if args.editable else [args.wheel.resolve() if args.wheel else build(dist, uv)]
        if uv:
            must([uv, 'venv', '-q', '--python', sys.executable, venv])
        else:
            must([sys.executable, '-m', 'venv', venv])
        scripts = venv / ('Scripts' if WINDOWS else 'bin')
        python = scripts / ('python.exe' if WINDOWS else 'python')
        must(([uv, 'pip', 'install', '-q', '--python', python] if uv else [python, '-m', 'pip', 'install', '-q']) + ['--no-deps'] + what)
        if not args.editable:
            print('wheel: %s (%d files)' % (what[0].name, len(zipfile.ZipFile(what[0]).namelist())))
        env = {k: v for k, v in os.environ.items() if not k.startswith(('PYTHON', 'OB_', 'OPENBRIDGE_'))}
        env.update(HOME=str(home), USERPROFILE=str(home), LOCALAPPDATA=str(home / 'AppData' / 'Local'),
                   APPDATA=str(home / 'AppData' / 'Roaming'), PYTHONIOENCODING='utf-8', PYTHONUNBUFFERED='1')
        commands = {n: scripts / (n + ('.exe' if WINDOWS else '')) for n in ('openbridge', 'openbridge-server')}

        r = run([python, '-c', IMPORT_ALL, json.dumps(sorted(OPTIONAL))], cwd=work, env=env)
        out = json.loads(r.stdout.splitlines()[-1]) if r.returncode == 0 and r.stdout.strip() else {'failed': [r.stderr[-2000:]]}
        check('every module, tutorial and What\'s new entry loads', not out['failed'], out['failed'])
        cli = commands['openbridge']
        for name, cmd, expected in (
                ('version', ['version'], out.get('version', '?')), ('demo', ['demo'], 'DEMO_COMPLETE'), ('doctor', ['doctor'], 'core: READY'),
                ('backup', ['backup', '--out', work / 'backup.zip'], 'backup.zip'),
                ('restore asks first', ['restore', work / 'backup.zip'], 'CONSENT_REQUIRED')):
            r = run([cli, *cmd], cwd=work, env=env)
            text = r.stdout + r.stderr
            check('openbridge ' + name, expected in text and 'Traceback' not in text and 'INTERNAL' not in text, text[-1500:])
        for name, cmd in (('openbridge', [cli]), ('python -m openbridge.cli', [python, '-m', 'openbridge.cli'])):
            r = run([*cmd, 'ha', 'devices'], cwd=work, env=env)
            check(name + ' ha devices says it is not connected', 'HA_NOT_CONNECTED' in r.stderr + r.stdout, r.stderr[-800:])
        check_server(check, commands, work, env, python)
    print('wheel check: %s' % ('OK' if not check.failed else '%d failed: %s' % (len(check.failed), ', '.join(check.failed))))
    return 1 if check.failed else 0


if __name__ == '__main__':
    sys.exit(main())
