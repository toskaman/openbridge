"""Keep every OpenBridge Companion up to date from the PC.

The PC knows which Companion APK it can install (artifacts/companion/openbridge-companion.json, written by
`python -m dev.build_companion`) and what each paired Companion runs (its signed status reports `app_version` and
`version_code`). This module says which screens are behind and installs the new APK over adb on request, with the
owner's consent, reusing the existing install path (`server.start_companion_install`: `adb install -r`, retries and
guidance). An update keeps the pairing: Android keeps the app's data on `install -r`, and the APK is signed with the
same owner key.

    GET  /api/v2/companion/updates                -> {available, screens: [{relay_id, installed, state, can_install}]}
    POST /api/v2/companion/update {relay_id, consent: true}
"""
import json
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
