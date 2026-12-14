"""Weekly real-instance smoke: a real Home Assistant in Docker, driven through the real adapter and Executor.

Boots ghcr.io/home-assistant/home-assistant:<OPENBRIDGE_HA_TAG> (default stable) with a fresh /config seeded
with default_config + demo before first start, onboards a throwaway user over the HTTP API, mints a long-lived
token over the websocket API (`websockets` is the only non-stdlib dependency, used for that mint alone; the
short-lived token is the fallback), then checks the public adapter with its DEFAULT timings (no tuned poll or
verify windows, no sleep patching) and the Executor consent path against the demo entities. Passwords and
tokens are never printed; only step names and HTTP statuses are logged.

    OPENBRIDGE_HA_TAG=stable OPENBRIDGE_HA_EVIDENCE=/tmp/ha-evidence python scripts/verify/home_assistant_smoke.py

Exit 0 only when every check passes. On any failure the container log tail is saved to the evidence dir.
"""
import asyncio
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.adapters.home_assistant import HABlocked, HomeAssistant, actions_for, domain_of
from src.fabric.home_assistant_ingest import ingest_home_assistant
from src.fabric.registry import Registry
from src.runtime.primitives import Executor

IMAGE = 'ghcr.io/home-assistant/home-assistant'
CONFIG_YAML = 'default_config:\ndemo:\n'
ONBOARD_TIMEOUT_S = 180
DEMO_TIMEOUT_S = 120


class _Abort(Exception):
    """Setup failed in a way that makes the remaining checks meaningless; the failure is already recorded."""


def _docker(args, timeout=60):
    try:
        return subprocess.run(['docker'] + args, capture_output=True, text=True, timeout=timeout)
    except Exception:
        return None


def _http(method, url, body=None, token=None, form=None, timeout=15):
    """(status, parsed JSON or None); status 0 means unreachable. Callers log statuses only, never bodies."""
    headers = {'Accept': 'application/json'}
    data = None
    if form is not None:
        data = urllib.parse.urlencode(form).encode()
        headers['Content-Type'] = 'application/x-www-form-urlencoded'
    elif body is not None:
        data = json.dumps(body).encode()
        headers['Content-Type'] = 'application/json'
    if token:
        headers['Authorization'] = 'Bearer ' + token
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=timeout) as resp:
            raw, status = resp.read(1024 * 1024), resp.status
    except urllib.error.HTTPError as e:
        status = e.code
        try:
            raw = e.read(1024 * 1024)
        except Exception:
            raw = b''
        e.close()
    except (urllib.error.URLError, OSError, TimeoutError):
        return 0, None
    try:
        return status, json.loads(raw.decode('utf-8')) if raw else None
    except ValueError:
        return status, None


def _onboard(base):
    """HTTP onboarding: create the throwaway user, exchange the code, finish steps. Short-lived token or None."""
    deadline = time.monotonic() + ONBOARD_TIMEOUT_S
    status = 0
    while time.monotonic() < deadline:
        status, _ = _http('GET', base + '/api/onboarding')
        if status == 200:
            break
        time.sleep(2)
    print('onboarding: GET /api/onboarding ->', status)
    if status != 200:
        return None
    client_id = base + '/'
    password = 'Ob' + secrets.token_urlsafe(14)      # >= 12 chars; never printed
    status, doc = _http('POST', base + '/api/onboarding/users', {
        'name': 'OpenBridge Smoke', 'username': 'openbridgesmoke', 'password': password,
        'client_id': client_id, 'language': 'en'})
    print('onboarding: POST /api/onboarding/users ->', status)
    code = (doc or {}).get('auth_code')
    if status not in (200, 201) or not isinstance(code, str) or not code:
        return None
    status, doc = _http('POST', base + '/auth/token', form={
        'grant_type': 'authorization_code', 'code': code, 'client_id': client_id})
    print('onboarding: POST /auth/token ->', status)
    token = (doc or {}).get('access_token')
    if status != 200 or not isinstance(token, str) or not token:
        return None
    steps = (('core_config', {}), ('analytics', {}),
             ('integration', {'client_id': client_id, 'redirect_uri': base + '/auth/external/callback'}))
    for step, payload in steps:
        s, _ = _http('POST', base + '/api/onboarding/' + step, payload, token=token)
        print('onboarding: POST /api/onboarding/%s -> %d' % (step, s))
        if not 200 <= s < 300:
            print('WARN: onboarding step %s answered %d; continuing (user and token already work)' % (step, s))
    return token


def _mint_long_lived(port, short_token):
    """Long-lived token over the websocket API, or None (caller falls back to the short-lived token)."""
    async def go():
        import websockets
        async with websockets.connect('ws://127.0.0.1:%d/api/websocket' % port) as sock:
            hello = json.loads(await asyncio.wait_for(sock.recv(), 10))
            if hello.get('type') != 'auth_required':
                raise RuntimeError('no auth_required')
            await sock.send(json.dumps({'type': 'auth', 'access_token': short_token}))
            auth = json.loads(await asyncio.wait_for(sock.recv(), 10))
            if auth.get('type') != 'auth_ok':
                raise RuntimeError('websocket auth refused')
            await sock.send(json.dumps({'id': 1, 'type': 'auth/long_lived_access_token',
                                        'client_name': 'OpenBridge HA smoke', 'client_icon': 'mdi:bridge'}))
            result = json.loads(await asyncio.wait_for(sock.recv(), 15))
            if result.get('success') is not True or not isinstance(result.get('result'), str) or not result['result']:
                raise RuntimeError('long-lived token mint refused')
            return result['result']

    try:
        token = asyncio.run(go())
    except Exception as e:
        print('NOTE: long-lived token mint failed (%s); using the short-lived access token' % type(e).__name__)
        return None
    print('token: long-lived access token minted over websocket')
    return token


def main() -> int:
    results = []

    def record(name, ok, detail=''):
        results.append((name, bool(ok)))
        print(('OK: ' if ok else 'FAIL: ') + name + ((' -- ' + detail) if detail else ''))

    def attempt(name, fn):
        """One independent check: fn() -> (ok, detail). An exception is a FAIL for this check only."""
        try:
            ok, detail = fn()
        except Exception as e:
            record(name, False, '%s: %s' % (type(e).__name__, str(e)[:160]))
            return None
        record(name, ok, detail)
        return ok

    tag = (os.environ.get('OPENBRIDGE_HA_TAG') or 'stable').strip()
    evidence_env = (os.environ.get('OPENBRIDGE_HA_EVIDENCE') or '').strip()
    evidence_dir = Path(evidence_env) if evidence_env else Path(tempfile.gettempdir()) / 'openbridge-ha-evidence'
    try:
        evidence_dir.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        record('evidence dir', False, '%s: %s' % (type(e).__name__, str(e)[:120]))
    version = {'value': 'unknown'}
    container = cfg_dir = None
    try:
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,127}', tag):
            record('image tag', False, 'OPENBRIDGE_HA_TAG is not a valid image tag')
            raise _Abort
        print('home-assistant smoke: image %s:%s' % (IMAGE, tag))
        if not shutil.which('docker'):
            record('docker', False, 'docker is not on PATH')
            raise _Abort
        info = _docker(['info'], timeout=30)
        if info is None or info.returncode != 0:
            detail = ''
            if info is not None:
                lines = (info.stderr or info.stdout or '').strip().splitlines()
                detail = lines[-1][:160] if lines else 'exit %d' % info.returncode
            record('docker daemon', False, detail or 'docker info failed')
            raise _Abort
        # Fresh /config seeded BEFORE first start: demo entities exist from the first boot.
        cfg_dir = Path(tempfile.mkdtemp(prefix='openbridge-ha-config-'))
        (cfg_dir / 'configuration.yaml').write_text(CONFIG_YAML, encoding='utf-8')
        container = 'openbridge-ha-smoke-%d-%s' % (os.getpid(), secrets.token_hex(3))
        run = _docker(['run', '-d', '--name', container, '-p', '127.0.0.1::8123',
                       '-v', '%s:/config' % cfg_dir, '-e', 'TZ=UTC', '%s:%s' % (IMAGE, tag)], timeout=900)
        if run is None or run.returncode != 0:
            detail = ''
            if run is not None:
                detail = (run.stderr or run.stdout or '').strip().splitlines()
                detail = detail[-1][:160] if detail else 'exit %d' % run.returncode
            record('container start', False, detail or 'docker run failed')
            raise _Abort
        print('container: %s started' % container)
        port = None
        deadline = time.monotonic() + 30
        while port is None and time.monotonic() < deadline:
            out = _docker(['port', container, '8123'], timeout=15)
            if out is not None and out.returncode == 0 and (out.stdout or '').strip():
                try:
                    port = int(out.stdout.strip().splitlines()[0].rsplit(':', 1)[1])
                except (ValueError, IndexError):
                    port = None
            if port is None:
                time.sleep(1)
        if port is None:
            record('container port', False, 'docker port returned nothing for 8123')
            raise _Abort
        base = 'http://127.0.0.1:%d' % port
        print('container: %s' % base)
        short_token = _onboard(base)
        if not short_token:
            record('onboarding', False, 'throwaway user or token exchange failed (see statuses above)')
            raise _Abort
        token = _mint_long_lived(port, short_token) or short_token
        # Default adapter timings on purpose: real read-back windows, no tuning, no sleep patching.
        ha = HomeAssistant(base, token)

        def _ping():
            r = ha.ping()
            return r.get('ok') is True, str(r.get('message', ''))

        attempt('ping', _ping)
        try:
            HomeAssistant(base, 'openbridge-wrong-token').ping()
        except HABlocked:
            record('wrong token refused', True)
        except Exception as e:
            record('wrong token refused', False, 'raised %s instead of HABlocked' % type(e).__name__)
        else:
            record('wrong token refused', False, 'wrong token was accepted')

        def _config():
            c = ha.config()
            version['value'] = c.get('version') or 'unknown'
            return bool(c.get('version')), 'version %s, %d components' % (version['value'], len(c.get('components') or []))

        attempt('config version', _config)

        demo_ok, listed = False, 0
        deadline = time.monotonic() + DEMO_TIMEOUT_S
        while time.monotonic() < deadline:
            try:
                rows = ha.states()
            except Exception:
                rows = []
            listed = len(rows)
            if {'light', 'cover', 'lock'} <= {domain_of(s['entity_id']) for s in rows}:
                demo_ok = True
                break
            time.sleep(2)
        record('demo entities appear', demo_ok, '%d entities listed' % listed)
        if not demo_ok:
            raise _Abort

        def _listing():
            listed_rows = ha.states()
            raw = ha._http('GET', base + '/api/states', token)
            raw_ids = [s.get('entity_id', '') for s in raw if isinstance(s, dict)] if isinstance(raw, list) else []
            leaked = [s['entity_id'] for s in listed_rows if domain_of(s['entity_id']) in ('camera', 'person')]
            has_camera = any(i.startswith('camera.') for i in raw_ids)
            has_person = any(i.startswith('person.') for i in raw_ids)
            ok = not leaked and has_camera and has_person and len(listed_rows) > 0
            return ok, 'listed %d, raw camera=%s person=%s, leaked %d' % (
                len(listed_rows), has_camera, has_person, len(leaked))

        attempt('listing excludes camera/person', _listing)

        rows = ha.states()

        def _by_domain(dom):
            return sorted((s for s in rows if domain_of(s['entity_id']) == dom), key=lambda s: s['entity_id'])

        def _device_class(s):
            return (s.get('attributes') or {}).get('device_class')

        lights = [s for s in _by_domain('light') if 'set_brightness' in actions_for(s) and s.get('state') != 'unavailable']
        covers = _by_domain('cover')
        operable = [s for s in covers if _device_class(s) not in ('garage', 'gate')
                    and actions_for(s) and s.get('state') != 'unavailable']
        garage = ([s for s in covers if _device_class(s) == 'garage']
                  or [s for s in covers if _device_class(s) in ('gate', 'door')])
        locks = [s for s in _by_domain('lock') if s.get('state') != 'unavailable']
        alarms = _by_domain('alarm_control_panel')
        light_id = lights[0]['entity_id'] if lights else None
        cover_id = operable[0]['entity_id'] if operable else None
        garage_id = garage[0]['entity_id'] if garage else None
        lock_id = locks[0]['entity_id'] if locks else None
        alarm_id = alarms[0]['entity_id'] if alarms else None
        record('discover light with set_brightness', light_id is not None, light_id or 'none in demo listing')
        record('discover cover (not garage/gate)', cover_id is not None, cover_id or 'none in demo listing')
        record('discover lock', lock_id is not None, lock_id or 'none in demo listing')

        def _act_check(eid, action, value=None):
            def fn():
                r = ha.act(eid, action, value)
                return r.get('verified') is True, '%s %s: %s -> %s' % (eid, action, r.get('before'), r.get('after'))
            return fn

        light_act_ok = False
        if light_id:
            def _light_act():
                attrs = ha.state(light_id).get('attributes') or {}
                cur = attrs.get('brightness')
                cur_pct = round(cur * 100 / 255) if isinstance(cur, (int, float)) and not isinstance(cur, bool) else None
                target = 70 if cur_pct == 30 else 30
                r = ha.act(light_id, 'set_brightness', target)
                return r.get('verified') is True, '%s set_brightness %d: %s -> %s' % (
                    light_id, target, r.get('before'), r.get('after'))

            light_act_ok = attempt('light set_brightness read-back', _light_act) is True
        else:
            record('light set_brightness read-back', False, 'not run: no light discovered')
        if light_id and light_act_ok:
            def _light_undo():
                u = ha.undo(light_id)
                return u.get('exact') is True, '%s restored %s' % (light_id, u.get('restored'))

            attempt('light undo exact', _light_undo)
        else:
            record('light undo exact', False, 'not run: brightness act was not verified')
        for action in ('close', 'open'):
            if cover_id:
                attempt('cover %s read-back' % action, _act_check(cover_id, action))
            else:
                record('cover %s read-back' % action, False, 'not run: no cover discovered')
        if lock_id:
            attempt('lock read-back', _act_check(lock_id, 'lock'))
        else:
            record('lock read-back', False, 'not run: no lock discovered')

        def _policy(name, eid, action, value=None):
            if not eid:
                record(name, False, 'not run: no entity discovered')
                return
            try:
                before = ha.state(eid)
                b_state = before.get('state')
                b_bright = (before.get('attributes') or {}).get('brightness')
            except Exception as e:
                record(name, False, 'state read failed: %s' % type(e).__name__)
                return
            try:
                ha.act(eid, action, value)
            except HABlocked:
                pass
            except Exception as e:
                record(name, False, 'raised %s instead of HABlocked' % type(e).__name__)
                return
            else:
                record(name, False, 'action was not refused')
                return
            after = ha.state(eid)
            unchanged = (after.get('state') == b_state
                         and (after.get('attributes') or {}).get('brightness') == b_bright)
            record(name, unchanged, 'refused; state %r unchanged=%s' % (b_state, unchanged))

        _policy('policy: lock unlock refused', lock_id, 'unlock')
        _policy('policy: garage cover open refused', garage_id, 'open')
        _policy('policy: alarm disarm refused', alarm_id, 'disarm')
        _policy('policy: brightness 0 refused', light_id, 'set_brightness', 0)

        reg = Registry()
        try:
            ingest = ingest_home_assistant(reg, ha, b'openbridge-ha-smoke')
            raw_ids = [s['entity_id'] for s in ha.states()]
            leaked_ids = [eid for eid in raw_ids if eid in json.dumps(reg.snapshot())]
            record('ingest snapshot hides entity ids',
                   ingest.get('status') == 'OK' and not leaked_ids,
                   'status %s, %d devices, %d raw ids leaked' % (ingest.get('status'), ingest.get('devices', 0), len(leaked_ids)))
        except Exception as e:
            record('ingest snapshot hides entity ids', False, '%s: %s' % (type(e).__name__, str(e)[:160]))

        keys = {d.get('ha_entity'): k for k, d in reg.devices.items() if d.get('ha_entity')}
        ctx = SimpleNamespace(fabric_registry=reg, fabric_snapshot=reg.snapshot(),
                              fabric_adapters=lambda p=None: {'home_assistant': ha})
        ex = Executor(ctx)
        light_key = keys.get(light_id) if light_id else None
        if light_id and light_key:
            before_state = ha.state(light_id).get('state')
            r = ex.execute('ha_set', light_key, {'action': 'turn_off'})
            after_state = ha.state(light_id).get('state')
            record('executor no-consent BLOCKED', r.get('state') == 'BLOCKED' and after_state == before_state,
                   'receipt %s, state unchanged=%s' % (r.get('state'), after_state == before_state))
            r = ex.execute('ha_set', light_key, {'action': 'turn_off'}, consent=True)
            record('executor consent VERIFIED', r.get('state') == 'VERIFIED', 'receipt %s' % r.get('state'))
            r = ex.execute('ha_undo', light_key, {}, consent=True)
            record('executor ha undo REVERTED', r.get('state') == 'REVERTED', 'receipt %s' % r.get('state'))
        else:
            record('executor no-consent BLOCKED', False, 'not run: no light key in registry')
            record('executor consent VERIFIED', False, 'not run: no light key in registry')
            record('executor ha undo REVERTED', False, 'not run: no light key in registry')
    except _Abort:
        pass
    except Exception as e:
        record('unexpected error', False, '%s: %s' % (type(e).__name__, str(e)[:160]))
    finally:
        if container and any(not ok for _, ok in results):
            logs = _docker(['logs', '--tail', '200', container], timeout=60)
            if logs is not None and logs.stdout:
                try:
                    (evidence_dir / 'home-assistant-docker-logs.txt').write_text(logs.stdout, encoding='utf-8')
                    print('evidence: docker log tail saved to %s' % (evidence_dir / 'home-assistant-docker-logs.txt'))
                except OSError:
                    pass
        if container:
            _docker(['rm', '-f', container], timeout=60)
        if cfg_dir:
            shutil.rmtree(cfg_dir, ignore_errors=True)
    passed = sum(1 for _, ok in results if ok)
    print('home-assistant smoke: HA %s -- %d/%d checks passed' % (version['value'], passed, len(results)))
    try:
        lines = ['Home Assistant smoke evidence', 'image: %s:%s' % (IMAGE, tag), 'HA version: %s' % version['value'],
                 'checks: %d/%d passed' % (passed, len(results))]
        lines += [('OK: ' if ok else 'FAIL: ') + name for name, ok in results]
        (evidence_dir / 'home-assistant-smoke.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    except OSError:
        pass
    return 0 if results and passed == len(results) else 1


if __name__ == '__main__':
    sys.exit(main())

