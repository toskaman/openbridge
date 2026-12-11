"""Keep every OpenBridge Companion up to date from the PC.

The PC knows which Companion APK it can install (artifacts/companion/openbridge-companion.json, written by
`python -m dev.build_companion`) and what each paired Companion runs (its signed status reports `app_version` and
`version_code`). This module says which screens are behind and installs the new APK over adb on request, with the
owner's consent, reusing the existing install path (`server.start_companion_install`: `adb install -r`, retries and
guidance). An update keeps the pairing: Android keeps the app's data on `install -r`, and the APK is signed with the
same owner key.

    GET  /api/v2/companion/updates                -> {available, screens: [{relay_id, installed, state, can_install}]}
    POST /api/v2/companion/update {relay_id, consent: true}

The real server also keeps paired Companions current: `start_auto_update` (called from `src.server.main`) checks
every minute, finds an outdated paired screen that is attached over adb, and installs the APK this PC built. The
manual API with explicit consent stays available. The automatic path only replaces a lower `version_code`; it keeps
the pairing and the app data, and it is the only install the PC starts without a new confirmation.
"""
import json
import re
import threading
import time
from pathlib import Path


class UpdateError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def available(server):
    """The Companion this PC can install, or None when no APK was built."""
    apk = Path(getattr(server, 'companion_apk', 'artifacts/companion/openbridge-companion.apk'))
    info = apk.with_suffix('.json')
    if not apk.exists() or not info.exists():
        return None
    try:
        doc = json.loads(info.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    if not isinstance(doc, dict) or not isinstance(doc.get('version_code'), int):
        return None
    return {k: doc.get(k) for k in ('version_name', 'version_code', 'bytes', 'sha256')}


def _attached(server, handle):
    android = getattr(server, 'android', None)
    return bool(handle) and handle in set((getattr(android, '_handles', None) or {}).values())


def screens(server):
    avail = available(server)
    relays = getattr(getattr(server, 'relays', None), 'relays', {}) or {}
    out = []
    for rid, r in sorted(relays.items()):
        code = r.get('version_code')
        if not isinstance(code, int):
            state = 'unknown'                         # an older Companion that does not report its version
        elif avail is None:
            state = 'no_apk'
        elif code < avail['version_code']:
            state = 'update_available'
        else:
            state = 'current'
        out.append({'relay_id': rid, 'installed': r.get('app_version') or None, 'version_code': code, 'state': state,
                    'online': bool(r.get('online')), 'can_install': _attached(server, r.get('device_key')) and avail is not None})
    return out


def api_state(server):
    return {'available': available(server), 'screens': screens(server),
            'install': dict(getattr(server, 'companion_install', None) or {'state': 'IDLE'})}


AUTO_RETRY_S = 900.0


def _refresh_adb(server):
    """Refresh the adb handles so a plugged phone is seen without a manual Discover."""
    android = getattr(server, 'android', None)
    discover = getattr(android, 'discover', None)
    if callable(discover):
        try:
            discover()
        except Exception:  # noqa: BLE001 - adb may be absent or unauthorized; the next tick retries
            pass


def installed_version_code(server, handle):
    """Read the installed Companion version over adb, for a Companion too old to report it."""
    android = getattr(server, 'android', None)
    serial = next((k for k, v in (getattr(android, '_handles', None) or {}).items() if v == handle), None)
    run = getattr(android, '_run', None)
    if not serial or not callable(run):
        return None
    try:
        output = run(['-s', serial, 'shell', 'dumpsys', 'package', 'fr.openbridge.companion'])
    except Exception:  # noqa: BLE001 - adb may be absent or unauthorized
        return None
    match = re.search(r'versionCode=(\d+)', output or '')
    return int(match.group(1)) if match else None


def auto_update(server):
    """Install the built Companion on one outdated, attached screen. Returns what was queued.

    One install at a time: the next tick handles the next screen. A Companion too old to report its version is
    read over adb. A target version already installed, or attempted less than AUTO_RETRY_S ago, is left alone, so
    a retry storm cannot start.
    """
    avail = available(server)
    if avail is None:
        return []
    relays = getattr(getattr(server, 'relays', None), 'relays', {}) or {}
    known = [(rid, r) for rid, r in sorted(relays.items())
             if isinstance(r, dict) and isinstance(r.get('version_code'), int)
             and r['version_code'] < avail['version_code']]
    unknown = [(rid, r) for rid, r in sorted(relays.items())
               if isinstance(r, dict) and not isinstance(r.get('version_code'), int)]
    if unknown or (known and not any(_attached(server, r.get('device_key')) for _, r in known)):
        _refresh_adb(server)
    outdated = list(known)
    for rid, relay in unknown:
        handle = relay.get('device_key')
        if not _attached(server, handle):
            continue
        code = installed_version_code(server, handle)
        if isinstance(code, int):
            relay['version_code'] = code       # read back over adb; the UI can now show the real state
            if code < avail['version_code']:
                outdated.append((rid, relay))
    # A paired Companion whose relay is offline is still updated when its phone is attached: the package and its
    # version are read over adb, and the install path is the same.
    android = getattr(server, 'android', None)
    handles = set((getattr(android, '_handles', None) or {}).values())
    if not handles:
        _refresh_adb(server)
        handles = set((getattr(android, '_handles', None) or {}).values())
    covered = {r.get('device_key') for r in relays.values() if isinstance(r, dict)}
    for handle in sorted(h for h in handles if h and h not in covered):
        code = installed_version_code(server, handle)
        if isinstance(code, int) and code < avail['version_code']:
            outdated.append(('adb:' + str(handle), {'device_key': handle, 'version_code': code}))
    if getattr(server, 'companion_install', {}).get('state') == 'RETRYING':
        return []
    tracks = getattr(server, 'companion_auto_update', None)
    if not isinstance(tracks, dict):
        tracks = {}
        setattr(server, 'companion_auto_update', tracks)
    now = time.monotonic()
    pending = getattr(server, '_companion_auto_pending', None)
    server_state = getattr(server, 'companion_install', {}).get('state')
    if isinstance(pending, dict) and server_state in ('INSTALLED', 'GAVE_UP', 'FAILED'):
        key = (pending.get('relay_id'), pending.get('target'))
        if key in tracks:
            tracks[key].update({'state': server_state, 'at': now})
        server._companion_auto_pending = None
    for rid, relay in outdated:
        handle = relay.get('device_key')
        if not _attached(server, handle):
            continue
        key = (rid, avail['version_code'])
        last = tracks.get(key)
        if isinstance(last, dict):
            if last.get('state') == 'INSTALLED':
                continue
            if now - last.get('at', 0) < AUTO_RETRY_S:
                continue
        try:
            status, doc = server.start_companion_install(handle)
        except Exception as exc:  # noqa: BLE001 - a failed auto-update must never stop the server
            status, doc = 500, {'error': type(exc).__name__}
        state = doc.get('state') if isinstance(doc, dict) else None
        if status == 202:
            server._companion_auto_pending = {'relay_id': rid, 'target': avail['version_code']}
        tracks[key] = {'at': now, 'status': status, 'state': state}
        return [{'relay_id': rid, 'status': status, 'state': state}]
    return []


def start_auto_update(server, interval=60.0):
    """Keep paired Companions current for the life of the real server (one daemon thread)."""
    if getattr(server, '_companion_auto_thread', None) is not None:
        return None
    stop = threading.Event()
    server._companion_auto_stop = stop

    def loop():
        while not stop.is_set():
            try:
                auto_update(server)
            except Exception:  # noqa: BLE001 - the next tick retries; never kill the server
                pass
            stop.wait(interval)

    thread = threading.Thread(target=loop, name='openbridge-companion-auto-update', daemon=True)
    server._companion_auto_thread = thread
    thread.start()
    return thread


def api_update(server, body):
    if not isinstance(body, dict) or set(body) - {'relay_id', 'consent'}:
        raise UpdateError('Expected {relay_id, consent: true}')
    if body.get('consent') is not True:
        raise UpdateError('Updating a Companion needs your consent (consent: true)', 403)
    relays = getattr(getattr(server, 'relays', None), 'relays', {}) or {}
    relay = relays.get(body.get('relay_id'))
    if relay is None:
        raise UpdateError('Unknown screen', 404)
    if available(server) is None:
        raise UpdateError('No Companion APK on this PC yet. Run: python -m dev.build_companion', 409)
    if not _attached(server, relay.get('device_key')):
        raise UpdateError('Connect this device to the PC with USB (or Wi-Fi debugging), run Discover, then try again', 409)
    status, doc = server.start_companion_install(relay['device_key'])
    if status >= 400:
        raise UpdateError(doc.get('error', 'Install refused'), status)
    return dict(doc, relay_id=body['relay_id'])
