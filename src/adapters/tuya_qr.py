"""Native SVG QR-code pairing for Tuya Smart / Smart Life (no Pillow / qrcode required).

Uses ``tuya-device-sharing-sdk`` lazily via importlib (bypassing ``tuya_sharing/__init__.py``
to avoid the Python 3.14 pyOpenSSL ``GEN_EMAIL`` import failure) and renders the QR code as
pure-stdlib SVG via :mod:`src.runtime.qr`.
"""
import importlib.util
from pathlib import Path
import secrets
import sys
import threading
import time
import types

HA_CLIENT_ID = 'HA_3y9q4ak7g4ephrvke'
HA_SCHEMA = 'haauthorize'
HA_ENDPOINT = 'https://apigw.iotbing.com'

_TUYA_SHARING_SUBMODULES = (
    'const',
    'customerlogging',
    'exceptions',
    'customerapi',
    'user',
    'home',
)

PAIRING_TIP = (
    "Fermez complètement l'application Tuya Smart / Smart Life sur votre téléphone après "
    "appairage si vous voyez une erreur 901/10054 (une prise Tuya v3.1 n'accepte qu'une "
    "connexion TCP 6668 à la fois)."
)

SWITCH_CATEGORIES = frozenset({
    'cz', 'kg', 'pc', 'dj', 'dd', 'fwd', 'xdd', 'dc', 'cl', 'switch', 'socket', 'light',
})

_SESSIONS_LOCK = threading.Lock()
_SESSIONS = {}


class MissingDependencyError(RuntimeError):
    """Raised when the optional ``tuya-device-sharing-sdk`` package is not installed."""

    code = 'MISSING_DEPENDENCY'


def _valid_local_key(value):
    return isinstance(value, str) and len(value.strip()) == 16


def _is_switch_category(category):
    return isinstance(category, str) and category.strip().lower() in SWITCH_CATEGORIES


def _redact(text, *secrets_to_hide):
    out = str(text or '')
    for sec in secrets_to_hide:
        if isinstance(sec, str) and sec:
            out = out.replace(sec, '[REDACTED]')
    return out


def _load_tuya_sharing_modules():
    """Load tuya_sharing REST/QR submodules without executing tuya_sharing/__init__.py.

    Avoids the Python 3.14 import chain (__init__ -> manager -> mq -> paho.mqtt ->
    dnspython -> aioquic -> pyOpenSSL GEN_EMAIL failure).
    """
    spec = importlib.util.find_spec('tuya_sharing')
    if spec is None or not spec.submodule_search_locations:
        raise MissingDependencyError(
            'tuya-device-sharing-sdk is not installed. '
            'Install it with: pip install tuya-device-sharing-sdk'
        )
    pkg_dir = Path(next(iter(spec.submodule_search_locations)))
    pkg = sys.modules.get('tuya_sharing')
    if pkg is None:
        pkg = types.ModuleType('tuya_sharing')
        pkg.__path__ = list(spec.submodule_search_locations)
        pkg.__package__ = 'tuya_sharing'
        pkg.__spec__ = spec
        sys.modules['tuya_sharing'] = pkg

    loaded = {}
    for name in _TUYA_SHARING_SUBMODULES:
        full_name = f'tuya_sharing.{name}'
        mod = sys.modules.get(full_name)
        if mod is None:
            mod_file = pkg_dir / f'{name}.py'
            if not mod_file.is_file():
                raise RuntimeError(f'tuya_sharing submodule missing: {mod_file}')
            sub_spec = importlib.util.spec_from_file_location(full_name, str(mod_file))
            if sub_spec is None or sub_spec.loader is None:
                raise RuntimeError(f'Cannot load tuya_sharing submodule: {full_name}')
            mod = importlib.util.module_from_spec(sub_spec)
            mod.__package__ = 'tuya_sharing'
            sys.modules[full_name] = mod
            setattr(pkg, name, mod)
            try:
                sub_spec.loader.exec_module(mod)
            except Exception:
                sys.modules.pop(full_name, None)
                raise
        loaded[name] = mod
    return loaded


def _purge_expired_locked(now):
    expired_ids = [sid for sid, sess in _SESSIONS.items() if now >= sess['expires_at']]
    for sid in expired_ids:
        _SESSIONS.pop(sid, None)


def clear_qr_sessions():
    """Clear all in-memory QR pairing sessions (intended for tests)."""
    with _SESSIONS_LOCK:
        _SESSIONS.clear()


def start_qr_session(user_code, ttl_s=180, scan_fn=None, *, sharing_loader=None):
    """Start a Tuya Smart / Smart Life QR pairing session and return a native SVG QR code."""
    if not isinstance(user_code, str) or not user_code.strip():
        raise ValueError('user_code is required')
    clean_user_code = user_code.strip()

    ttl = max(1.0, float(ttl_s))
    mods = (sharing_loader or _load_tuya_sharing_modules)()
    login_control = mods['user'].LoginControl()

    qr_resp = login_control.qr_code(HA_CLIENT_ID, HA_SCHEMA, clean_user_code)
    if not isinstance(qr_resp, dict) or not qr_resp.get('success'):
        msg = qr_resp.get('msg') if isinstance(qr_resp, dict) else 'invalid response'
        raise RuntimeError(f'Tuya QR code request failed: {_redact(msg, clean_user_code)}')

    qr_token = str((qr_resp.get('result') or {}).get('qrcode') or '').strip()
    if not qr_token:
        raise RuntimeError('Tuya QR code request returned no token')

    from src.runtime import qr as native_qr
    qr_url = f'tuyaSmart--qrLogin?token={qr_token}'
    qr_svg = native_qr.svg(qr_url, label='Tuya Smart / Smart Life QR login')

    session_id = secrets.token_urlsafe(12)
    now = time.monotonic()
    with _SESSIONS_LOCK:
        _purge_expired_locked(now)
        _SESSIONS[session_id] = {
            'qr_token': qr_token,
            'user_code': clean_user_code,
            'login_control': login_control,
            'mods': mods,
            'expires_at': now + ttl,
            'scan_fn': scan_fn,
        }

    return {
        'session_id': session_id,
        'qr_svg': qr_svg,
        'expires_in_s': int(ttl),
        'pairing_tip': PAIRING_TIP,
    }


def poll_qr_session(session_id, *, link_path=None, scan_fn=None):
    """Poll an active Tuya QR pairing session and persist compatible switches on success."""
    if not isinstance(session_id, str) or not session_id.strip():
        return {'status': 'not_found', 'error': 'session_id is required'}
    sid = session_id.strip()

    now = time.monotonic()
    with _SESSIONS_LOCK:
        session = _SESSIONS.get(sid)
        if session is None:
            _purge_expired_locked(now)
            return {'status': 'not_found', 'error': 'QR session not found'}
        if now >= session['expires_at']:
            _SESSIONS.pop(sid, None)
            _purge_expired_locked(now)
            return {'status': 'expired', 'error': 'QR session expired'}
        _purge_expired_locked(now)

    login_control = session['login_control']
    qr_token = session['qr_token']
    user_code = session['user_code']
    mods = session['mods']

    try:
        res = login_control.login_result(qr_token, HA_CLIENT_ID, user_code)
    except Exception as e:
        return {'status': 'error', 'error': _redact(str(e), user_code)}

    ok, info = res if isinstance(res, tuple) and len(res) == 2 else (False, res)
    if not (ok and isinstance(info, dict)):
        remaining = max(0, int(session['expires_at'] - time.monotonic()))
        return {'status': 'pending', 'expires_in_s': remaining}

    with _SESSIONS_LOCK:
        _SESSIONS.pop(sid, None)

    access_token = str(info.get('access_token') or '')
    try:
        CustomerApi = mods['customerapi'].CustomerApi
        CustomerTokenInfo = mods['customerapi'].CustomerTokenInfo
        HomeRepository = getattr(mods['home'], 'HomeRepository', None)

        token_dict = dict(info)
        token_dict.setdefault('t', int(time.time() * 1000))
        token_info = CustomerTokenInfo(token_dict)
        default_ep = getattr(mods['const'], 'URL_PATH', HA_ENDPOINT)
        endpoint = str(info.get('endpoint') or default_ep or HA_ENDPOINT).strip()
        api = CustomerApi(token_info, HA_CLIENT_ID, user_code, endpoint)

        from src.adapters.tuya_local import TuyaBlocked, owner_links, scan_lan, upsert_link
        from src.runtime.paths import data_dir

        effective_scan_fn = scan_fn or session.get('scan_fn') or scan_lan
        lan_devices = effective_scan_fn() or []
        lan_by_id = {}
        for lan in lan_devices:
            if isinstance(lan, dict) and lan.get('device_id'):
                lan_by_id[str(lan['device_id']).strip()] = lan

        target_ids = list(lan_by_id.keys())
        if not target_ids and HomeRepository is not None:
            try:
                for home in (HomeRepository(api).query_homes() or []):
                    hid = getattr(home, 'id', None) or (home.get('home_id') if isinstance(home, dict) else None)
                    if not hid:
                        continue
                    h_resp = api.get('/v1.0/m/life/ha/home/devices', {'homeId': str(hid)})
                    if isinstance(h_resp, dict) and h_resp.get('success') and isinstance(h_resp.get('result'), list):
                        for item in h_resp['result']:
                            did = (
                                (item.get('id') or item.get('devId') or item.get('device_id'))
                                if isinstance(item, dict)
                                else None
                            )
                            if isinstance(did, str) and did.strip() and did.strip() not in target_ids:
                                target_ids.append(did.strip())
            except Exception:
                pass

        raw_devices = []
        for idx in range(0, len(target_ids), 20):
            batch = target_ids[idx:idx + 20]
            detail_resp = api.get('/v1.0/m/life/ha/devices/detail', {'devIds': ','.join(batch)})
            if not isinstance(detail_resp, dict) or not detail_resp.get('success'):
                msg = detail_resp.get('msg') if isinstance(detail_resp, dict) else 'invalid response'
                return {
                    'status': 'error',
                    'error': f'Tuya device detail lookup failed: {_redact(msg, user_code, access_token)}',
                }
            result = detail_resp.get('result')
            if isinstance(result, list):
                raw_devices.extend(result)
            elif isinstance(result, dict):
                raw_devices.append(result)

        out_path = Path(link_path) if link_path is not None else (data_dir() / 'tuya.json')
        existing_vacuum_ids = {
            d.get('device_id')
            for d in (owner_links(out_path) or [])
            if isinstance(d, dict) and d.get('profile') == 'tuya-vacuum-v1'
        }

        linked_devices = []
        for raw in raw_devices:
            if not isinstance(raw, dict):
                continue
            dev_id = raw.get('id') or raw.get('devId') or raw.get('device_id')
            if not isinstance(dev_id, str) or not dev_id.strip():
                continue
            dev_id = dev_id.strip()
            if dev_id in existing_vacuum_ids:
                continue

            category = str(raw.get('category') or '').strip()
            if not _is_switch_category(category):
                continue

            raw_key = raw.get('local_key') or raw.get('localKey')
            if not _valid_local_key(raw_key):
                continue
            local_key = raw_key.strip()

            lan = lan_by_id.get(dev_id)
            lan_ip = lan.get('ip') if isinstance(lan, dict) and isinstance(lan.get('ip'), str) else ''
            cloud_ip = raw.get('ip') if isinstance(raw.get('ip'), str) else ''
            ip = (lan_ip or cloud_ip).strip()
            if not ip:
                continue

            lan_ver = lan.get('version') if isinstance(lan, dict) and lan.get('version') else None
            raw_ver = raw.get('version') if raw.get('version') else None
            version = str(lan_ver or raw_ver or '3.4').strip()

            name = str(raw.get('name') or '').strip()
            product_name = str(raw.get('product_name') or raw.get('productName') or '').strip()
            label = name or product_name or dev_id

            entry = {
                'profile': 'tuya-switch-v1',
                'device_id': dev_id,
                'ip': ip,
                'local_key': local_key,
                'version': version,
                'label': label,
                'source': 'Tuya QR login (tuya-device-sharing-sdk)',
            }
            try:
                upsert_link(entry, path=out_path)
            except TuyaBlocked:
                continue

            linked_devices.append({
                'device_id': dev_id,
                'label': label,
                'profile': 'tuya-switch-v1',
                'ip': ip,
                'version': version,
            })

        return {
            'status': 'linked',
            'count': len(linked_devices),
            'devices': linked_devices,
            'pairing_tip': PAIRING_TIP,
        }
    except Exception as e:
        return {'status': 'error', 'error': _redact(str(e), user_code, access_token)}
