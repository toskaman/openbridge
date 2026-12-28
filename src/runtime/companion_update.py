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
import hashlib
import hmac
import ipaddress
import json
import logging
import os
import re
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from ..fabric import relay as _R
from .http_guard import GuardedHandlerMixin, GuardedServerMixin

_log = logging.getLogger(__name__)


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
    return {k: doc.get(k) for k in ('version_name', 'version_code', 'bytes', 'sha256', 'cert_sha256')}


APK_PORT_ENV = 'OPENBRIDGE_COMPANION_APK_PORT'
APK_DEFAULT_PORT = 18871
APK_MAX_BYTES = 50 * 1024 * 1024
APK_SOCKET_TIMEOUT_S = 15.0      # per read or write; the APK is sent in chunks, so a slow Wi-Fi still completes
APK_MAX_CONNECTIONS = 8
SIG_WINDOW_S = 120
MAX_NONCES = 4096
_nonce_lock = threading.Lock()
_LAN_NETS = tuple(ipaddress.ip_network(n) for n in ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16'))


def _key_bytes(relay):
    k = (relay or {}).get('key')
    if isinstance(k, bytes):
        return k
    if isinstance(k, str) and k:
        return k.encode()
    return None


def _hmac_hex(key, text):
    return hmac.new(key, text.encode(), hashlib.sha256).hexdigest()


def manifest_doc(server, relay):
    """Signed update manifest for one relay (phone verifies with the paired key)."""
    avail = available(server)
    key = _key_bytes(relay)
    if avail is None or not key or not avail.get('cert_sha256'):
        return None
    ts = int(time.time())
    doc = {'version_name': avail['version_name'], 'version_code': avail['version_code'],
           'bytes': avail['bytes'], 'sha256': avail['sha256'],
           'cert_sha256': avail['cert_sha256'], 'ts': ts}
    doc['sig'] = _hmac_hex(key, 'update-v1|%s|%s|%s|%s|%s' % (
        doc['version_code'], doc['sha256'], doc['bytes'], doc['cert_sha256'], ts))
    return doc


def _lan_ip(toward='8.8.8.8'):
    """This PC's address on the route to `toward` (a UDP connect sends no packet)."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect((toward, 80))
            return s.getsockname()[0]
    except OSError:
        return '127.0.0.1'


def _is_lan(host):
    try:
        ip = ipaddress.IPv4Address(host)
    except ValueError:
        return False
    return any(ip in net for net in _LAN_NETS)


def _listen_host(server):
    """The PC address facing a paired phone (a phone on Wi-Fi first, then the default route)."""
    for relay in list((getattr(getattr(server, 'relays', None), 'relays', None) or {}).values()):
        phone = urlparse(str(relay.get('url') or '')).hostname if isinstance(relay, dict) else None
        if _is_lan(phone):
            return _lan_ip(phone)
    return _lan_ip()


def pc_base_url(server):
    port = getattr(server, '_companion_apk_port', None) or int(os.environ.get(APK_PORT_ENV, APK_DEFAULT_PORT))
    return 'http://%s:%d' % (_listen_host(server), port)


def _first_use(server, rid, nonce):
    """Record an authenticated nonce. False when it was already used: a captured URL cannot be replayed."""
    now = time.time()
    with _nonce_lock:
        seen = getattr(server, '_companion_apk_nonces', None)
        if seen is None:
            seen = server._companion_apk_nonces = {}
        for old in [k for k, expires in seen.items() if expires < now]:
            del seen[old]
        if (rid, nonce) in seen or len(seen) >= MAX_NONCES:
            return False
        seen[(rid, nonce)] = now + 2 * SIG_WINDOW_S   # a timestamp may be up to one window ahead
        return True


class _ApkServer(GuardedServerMixin, ThreadingHTTPServer):
    daemon_threads = True
    max_connections = APK_MAX_CONNECTIONS


class _ApkHandler(GuardedHandlerMixin, BaseHTTPRequestHandler):
    """LAN listener for phone-initiated self-update: GET /manifest and /apk, HMAC-authenticated
    per paired relay (same 120 s window + nonce shape as the voice fetch). Loopback bind of the
    main server cannot serve the phone, hence this dedicated listener (paths only, no UI)."""

    timeout = APK_SOCKET_TIMEOUT_S

    def log_message(self, fmt, *args):
        _log.debug('companion-apk %s', fmt % args)

    def _json(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _auth(self, prefix):
        server = self.server.openbridge_server
        q = parse_qs(urlparse(self.path).query)
        rid = (q.get('relay') or [''])[0]
        ts_s = (q.get('ts') or [''])[0]
        nonce = (q.get('nonce') or [''])[0]
        sig = (q.get('sig') or [''])[0]
        relays = getattr(getattr(server, 'relays', None), 'relays', None) or {}
        relay = relays.get(rid) or {}
        key = _key_bytes(relay)
        try:
            ts = int(ts_s)
        except ValueError:
            ts = 0
        ok = bool(key) and bool(rid) and abs(int(time.time()) - ts) <= SIG_WINDOW_S             and re.fullmatch(r'[0-9a-f]{16}', nonce or '') and bool(sig)
        if ok:
            # Phone formulas (SelfUpdater.java): the manifest binds the relay id
            # (manifest-v1|rid|ts|nonce) like the voice fetch binds its clip id;
            # the apk fetch does not (apk-v1|ts|nonce). Omitting rid here made
            # every real phone's manifest fetch fail 403 (W6 live, 2026-12-22).
            text = ('%s|%s|%s|%s' % (prefix, rid, ts_s, nonce)) if prefix == 'manifest-v1' \
                else ('%s|%s|%s' % (prefix, ts_s, nonce))
            ok = hmac.compare_digest(sig.encode(), _hmac_hex(key, text).encode()) and _first_use(server, rid, nonce)
        return relay if ok else None

    def do_GET(self):
        path = urlparse(self.path).path
        server = self.server.openbridge_server
        if path == '/manifest':
            relay = self._auth('manifest-v1')
            if relay is None:
                return self._json(403, {'error': 'forbidden'})
            doc = manifest_doc(server, relay)
            if doc is None:
                return self._json(404, {'error': 'no apk'})
            return self._json(200, doc)
        if path == '/apk':
            relay = self._auth('apk-v1')
            if relay is None:
                return self._json(403, {'error': 'forbidden'})
            avail = available(server)
            apk = Path(getattr(server, 'companion_apk', 'artifacts/companion/openbridge-companion.apk'))
            if avail is None or not apk.exists():
                return self._json(404, {'error': 'no apk'})
            if apk.stat().st_size > APK_MAX_BYTES:
                return self._json(500, {'error': 'apk too large'})
            data = apk.read_bytes()
            self.send_response(200)
            self.send_header('Content-Type', 'application/vnd.android.package-archive')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            for start in range(0, len(data), 65536):
                self.wfile.write(data[start:start + 65536])
            return
        return self._json(404, {'error': 'not found'})


def start_apk_server(server, port=None, host='127.0.0.1'):
    """Start the companion self-update listener once (daemon thread). Returns the HTTP server."""
    existing = getattr(server, '_companion_apk_http', None)
    if existing is not None:
        return existing
    if port is None:
        port = int(os.environ.get(APK_PORT_ENV, APK_DEFAULT_PORT))
    srv = _ApkServer((host, port), _ApkHandler)
    srv.openbridge_server = server
    server._companion_apk_http = srv
    server._companion_apk_port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, name='openbridge-companion-apk', daemon=True).start()
    _log.info('companion apk server on http://%s:%d', *srv.server_address[:2])
    return srv


def stop_apk_server(server):
    srv = getattr(server, '_companion_apk_http', None)
    if srv is not None:
        server._companion_apk_http = server._companion_apk_port = None
        srv.shutdown()
        srv.server_close()


def sync_apk_server(server, port=None):
    """Listen only while a Companion is paired and an APK is ready, on the private LAN address only.

    Called by the update loop, so it follows pairing, forgetting and a changed address within one tick.
    """
    stop = getattr(server, '_companion_auto_stop', None)
    paired = bool(getattr(getattr(server, 'relays', None), 'relays', None))
    host = _listen_host(server) if paired and available(server) is not None else None
    if not _is_lan(host) or (stop is not None and stop.is_set()):
        host = None
    current = getattr(server, '_companion_apk_http', None)
    if current is not None and current.server_address[0] != host:
        stop_apk_server(server)
        current = None
    if host is None or current is not None:
        return current
    try:
        srv = start_apk_server(server, port=port, host=host)
    except OSError as exc:
        _log.warning('companion apk server cannot listen on %s: %s', host, type(exc).__name__)
        return None
    if stop is not None and stop.is_set():     # the server closed while this was starting
        stop_apk_server(server)
        return None
    return srv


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
    serve_apk = getattr(server, '_companion_apk_managed', False)
    avail = available(server)
    if avail is None:
        if serve_apk:
            sync_apk_server(server)
        return []
    # A stored pairing that never enrolled (phone opened after boot, ephemeral adb-wireless
    # serial churn, mDNS missed at boot) stays invisible forever: restore_relays only ran
    # at discovery, so update_info never reached the phone ("PC unreachable" on manual
    # check). Re-probe whenever a stored pairing is missing or offline; enrollment still
    # requires a signed get_status proof with the stored key, so nothing is re-paired.
    restore = getattr(server, 'restore_relays', None)
    store = getattr(server, 'relay_store', None)
    if callable(restore) and store is not None:
        try:
            relays_now = getattr(getattr(server, 'relays', None), 'relays', {}) or {}
            if len(store.load() or []) > sum(1 for r in relays_now.values()
                                             if isinstance(r, dict) and r.get('online')):
                restore()
        except Exception as exc:  # noqa: BLE001 - re-probe is best-effort; the next tick retries
            _log.debug('companion relay re-probe failed: %s', exc)
    if serve_apk:
        sync_apk_server(server)      # before update_info: the phone checks as soon as it learns the address
    relays = getattr(getattr(server, 'relays', None), 'relays', {}) or {}
    known = [(rid, r) for rid, r in sorted(relays.items())
             if isinstance(r, dict) and isinstance(r.get('version_code'), int)
             and r['version_code'] < avail['version_code']]
    current = [(rid, r) for rid, r in sorted(relays.items())
               if isinstance(r, dict) and isinstance(r.get('version_code'), int)
               and r['version_code'] >= avail['version_code']]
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
    notified = getattr(server, '_companion_update_notified', None)
    if not isinstance(notified, dict):
        notified = {}
        server._companion_update_notified = notified
    _now_n = time.monotonic()
    base_now = pc_base_url(server)   # in the dedup key: a changed LAN IP re-notifies at once

    def _notify(rid, relay):
        if not relay.get('online'):
            return
        nkey = (rid, avail['version_code'], base_now)
        last_n = notified.get(nkey)
        if last_n is not None and _now_n - last_n < AUTO_RETRY_S:
            return
        key = _key_bytes(relay)
        if not key or not callable(relay.get('send')):
            return
        try:
            msg = _R.command(key, rid, 'update_info', {
                'pc_base_url': base_now, 'version_name': avail['version_name'],
                'version_code': avail['version_code'], 'bytes': avail['bytes'],
                'sha256': avail['sha256'], 'cert_sha256': avail.get('cert_sha256') or ''})
            rep = relay['send'](relay, msg)
            _R.verify(key, rep, relay.setdefault('seen', {}))
            notified[nkey] = _now_n
        except Exception as exc:  # noqa: BLE001 - notification is best-effort
            _log.debug('companion update_info to %s failed: %s', rid, exc)

    # Notify current online relays too: adb-forwarded links hide the PC's LAN IP (loopback
    # ignored by the phone), so up-to-date phones still need update_info to learn pc_base_url.
    for rid, relay in known + current:
        _notify(rid, relay)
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


def start_auto_update(server, interval=60.0, serve_apk=False):
    """Keep paired Companions current for the life of the real server (one daemon thread).

    With `serve_apk`, the loop also opens the LAN listener a paired phone downloads its update from."""
    if getattr(server, '_companion_auto_thread', None) is not None:
        return None
    server._companion_apk_managed = serve_apk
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
