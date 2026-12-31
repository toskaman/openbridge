"""Tuya robot vacuum over the LOCAL protocol (3.4), owner-linked.

Credentials: the owner's device id + local key obtained from the owner's own Tuya IoT Cloud project (official
"link app account" flow, `python -m dev.tuya_link`). They are stored outside the repo in
%LOCALAPPDATA%/OpenBridge/tuya.json and never returned by any API. No key is ever extracted from the app, its
cache or network traffic.

Scope: read status DPs; reversible settings (suction, volume) with read-back and exact Undo; and, by owner
decision, full control of the robot (start/pause, mode, dock, manual moves, find-my-robot beep, dust emptying,
consumable resets, water level, work mode). Those commands are IRREVERSIBLE (a robot that moved cannot be put back):
each needs owner consent, is typed (no raw DP numbers from clients), read back when the device reports it, and manual
moves always end with an automatic `stop` after at most 3 s. Optional dependency: tinytuya (MIT).
"""
import ipaddress
import json
import os
import select
import socket
import threading
import time
from pathlib import Path

from ..runtime.paths import data_dir

LEGACY_PROFILE = 'tuya-vacuum-v1'
SWITCH_PROFILE = 'tuya-switch-v1'

READ_DPS = {'5': 'vacuum_status', '6': 'battery_level', '7': 'main_brush_life', '8': 'side_brush_life', '9': 'filter_life',
            '14': 'suction', '16': 'clean_time_min', '17': 'clean_area_m2', '18': 'fault_code', '20': 'water_level',
            '24': 'work_mode', '104': 'volume'}
UNITS = {'battery_level': '%', 'main_brush_life': '%', 'side_brush_life': '%', 'filter_life': '%', 'clean_time_min': 'min', 'clean_area_m2': 'm²'}
WRITABLE = {'suction': ('14', ('gentle', 'normal', 'strong')), 'volume': ('104', ('vol_mute', 'vol_normal', 'vol_max'))}
_sleep = time.sleep
BUSY = ('smart_clean', 'cleaning', 'mop_clean', 'wall_clean', 'spot_clean', 'goto_charge')

# Typed commands -> (dp, allowed values or None for bool True). Irreversible; owner consent per command.
COMMANDS = {
    'start': ('2', (True,)), 'pause': ('2', (False,)),
    'mode': ('3', ('smart', 'wall_follow', 'spiral', 'bow', 'partial_bow', 'mop', 'random', 'chargego')),
    'dock': ('3', ('chargego',)),
    'move': ('4', ('forward', 'backward', 'turn_left', 'turn_right', 'stop')),
    'seek': ('101', (True,)), 'empty_dust': ('102', (True,)),
    'reset_side_brush': ('11', (True,)), 'reset_main_brush': ('12', (True,)), 'reset_filter': ('13', (True,)),
    'water_level': ('20', ('closed', 'low', 'middle', 'high')), 'work_mode': ('24', ('both_work', 'only_sweep', 'only_mop')),
}
EXPECT_STATUS = {'start': None, 'pause': ('paused', 'standby'), 'dock': ('goto_charge', 'charging', 'charge_done')}
MAX_MOVE_S = 3.0

PROFILE_KEYS = ('read', 'units', 'writable', 'commands', 'expect_status', 'busy')
PROFILES = {
    LEGACY_PROFILE: {
        'read': READ_DPS,
        'units': UNITS,
        'writable': WRITABLE,
        'commands': COMMANDS,
        'expect_status': EXPECT_STATUS,
        'busy': BUSY,
    },
    SWITCH_PROFILE: {
        'read': {'1': 'switch_1', '9': 'countdown_s'},
        'units': {'countdown_s': 's'},
        'writable': {
            'switch_1': ('1', (True, False)),
            'countdown_s': ('9', ('range', 0, 86400)),
        },
        'commands': {
            'turn_on': ('1', (True,)),
            'turn_off': ('1', (False,)),
        },
        'expect_status': {},
        'busy': (),
    },
}
PROFILE_META = {
    LEGACY_PROFILE: {'category': 'vacuum', 'label': 'Robot vacuum (Tuya)'},
    SWITCH_PROFILE: {'category': 'switch', 'label': 'Smart socket / switch (Tuya)'},
}
SCAN_PORTS = (6666, 6667, 7000)


class TuyaBlocked(PermissionError):
    pass


class TuyaInvalidKey(TuyaBlocked):
    """The robot rejected the owner-linked local key (or the protocol version).

    Re-linking with ``dev.tuya_link --no-cloud`` makes no cloud request; the
    16-character key still comes from the owner's Tuya IoT project.
    """


INVALID_KEY_CODES = frozenset(('904', '914'))          # tinytuya: payload / key-or-version
INVALID_KEY_MARKERS = ('invalidkey', 'checkdevicekeyorversion')
INVALID_KEY_MESSAGE = (
    'Tuya local key/version rejected (Err 904/914). Fix: python -m dev.tuya_link '
    '--config <config> --no-cloud, restart OpenBridge, rediscover. See TROUBLESHOOTING.'
)


def _normalise_signal(value):
    """Compare keys/messages regardless of spaces, underscores or hyphens."""
    return ''.join(str(value).lower().replace('_', ' ').replace('-', ' ').split())


def _invalid_key_code(status):
    """Return the tinytuya code when a status dict says the local key was rejected."""
    if not isinstance(status, dict):
        return None
    code = str(status.get('Err', '') or '').strip()
    if code in INVALID_KEY_CODES:
        return code
    text = _normalise_signal(' '.join(str(status.get(k, '') or '') for k in ('Error', 'Err')))
    if any(marker in text for marker in INVALID_KEY_MARKERS):
        return code or 'unknown'
    return None


def _is_invalid_key_exception(error):
    """tinytuya 1.20 exposes no InvalidKey class; recognise its name or message."""
    signal = _normalise_signal(f'{type(error).__name__} {error}')
    return any(marker in signal for marker in INVALID_KEY_MARKERS)


def _is_range_spec(allowed):
    return isinstance(allowed, (tuple, list)) and len(allowed) == 3 and allowed[0] == 'range'


def _exact_equal(a, b):
    return a == b and isinstance(a, bool) == isinstance(b, bool)


def _value_allowed(value, allowed):
    if _is_range_spec(allowed):
        _, lo, hi = allowed
        return isinstance(value, int) and not isinstance(value, bool) and lo <= value <= hi
    return any(_exact_equal(value, item) for item in allowed)


def _validate_profile(profile_id, profile):
    """Refuse malformed profile entries at selection time, before any action."""
    if not isinstance(profile, dict) or any(k not in profile for k in PROFILE_KEYS):
        raise TuyaBlocked(f'Tuya profile {profile_id!r} is incomplete')
    if any(not isinstance(profile[k], dict) for k in ('read', 'units', 'writable', 'commands', 'expect_status')):
        raise TuyaBlocked(f'Tuya profile {profile_id!r} is malformed')
    if not isinstance(profile['busy'], (tuple, list, set, frozenset)):
        raise TuyaBlocked(f'Tuya profile {profile_id!r} is malformed')
    for dp, name in profile['read'].items():
        if not isinstance(dp, str) or not dp.isdigit() or not isinstance(name, str) or not name:
            raise TuyaBlocked(f'Tuya profile {profile_id!r} is malformed')
    for name, unit in profile['units'].items():
        if not isinstance(name, str) or not name or not isinstance(unit, str) or not unit:
            raise TuyaBlocked(f'Tuya profile {profile_id!r} is malformed')
    for section in ('writable', 'commands'):
        for name, entry in profile[section].items():
            if (not isinstance(name, str) or not name or not isinstance(entry, (tuple, list)) or len(entry) != 2
                    or not isinstance(entry[0], str) or not entry[0].isdigit()
                    or not isinstance(entry[1], (tuple, list)) or not entry[1]):
                raise TuyaBlocked(f'Tuya profile {profile_id!r} is malformed')
            allowed = entry[1]
            if allowed[0] == 'range':
                if (len(allowed) != 3
                        or not isinstance(allowed[1], int) or isinstance(allowed[1], bool)
                        or not isinstance(allowed[2], int) or isinstance(allowed[2], bool)
                        or allowed[1] > allowed[2]):
                    raise TuyaBlocked(f'Tuya profile {profile_id!r} is malformed')
    if not all(isinstance(value, str) for value in profile['busy']):
        raise TuyaBlocked(f'Tuya profile {profile_id!r} is malformed')
    for name, statuses in profile['expect_status'].items():
        if not isinstance(name, str) or not name:
            raise TuyaBlocked(f'Tuya profile {profile_id!r} is malformed')
        if statuses is not None and (not isinstance(statuses, (tuple, list, set, frozenset))
                                     or not all(isinstance(status, str) for status in statuses)):
            raise TuyaBlocked(f'Tuya profile {profile_id!r} is malformed')


def _status_dp(profile, profile_id, required=True):
    """Return the selected profile's robot-status DP, or None when not required by the profile."""
    for dp, name in profile['read'].items():
        if name == 'vacuum_status':
            return dp
    if not required and not profile['busy'] and not profile['expect_status']:
        return None
    raise TuyaBlocked(f'Tuya profile {profile_id!r} has no vacuum_status DP')


def validate_profile(profile_id):
    """Return a validated profile, or refuse an unknown or malformed one."""
    profile = PROFILES.get(profile_id)
    if profile is None:
        raise TuyaBlocked(f'Unknown Tuya profile {profile_id!r}; relink with a supported profile')
    _validate_profile(profile_id, profile)
    return profile


def _select_profile(link):
    """Return (profile id, profile) or refuse an unsupported link before any device call."""
    schema = link.get('schema')
    if schema is None:
        profile_id = LEGACY_PROFILE                 # old links keep the current behaviour
    elif schema in (2, 3):
        profile_id = link.get('profile')
        if not isinstance(profile_id, str) or not profile_id.strip():
            raise TuyaBlocked(f'Tuya link schema {schema} has no profile; relink with a supported profile')
        profile_id = profile_id.strip()
    else:
        raise TuyaBlocked(f'Unsupported Tuya link schema {schema!r}; use schema 2 or relink')

    return profile_id, validate_profile(profile_id)


def _default_link_path(path=None):
    return Path(path) if path else data_dir() / 'tuya.json'


def _normalize_link_entry(d, forced_schema=None):
    if not isinstance(d, dict):
        return None
    if not all(isinstance(d.get(k), str) and d[k] for k in ('device_id', 'ip', 'local_key')) or len(d['local_key']) != 16:
        return None
    out = {'device_id': d['device_id'], 'ip': d['ip'], 'local_key': d['local_key'], 'version': str(d.get('version', '3.4'))}
    if isinstance(d.get('label'), str) and d['label'].strip():
        out['label'] = d['label'].strip()
    schema = forced_schema if forced_schema is not None else d.get('schema')
    if schema is None:
        out['profile'] = LEGACY_PROFILE             # explicit legacy path
    else:
        out['schema'] = schema
        out['profile'] = d.get('profile')
    return out


def owner_links(path=None):
    """Return all valid owner-linked Tuya devices (supports legacy, schema 2, and schema 3)."""
    p = _default_link_path(path)
    try:
        d = json.loads(p.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return []
    if not isinstance(d, dict):
        return []
    if d.get('schema') == 3:
        raw_devices = d.get('devices')
        if not isinstance(raw_devices, list):
            return []
        links = []
        for entry in raw_devices:
            item = _normalize_link_entry(entry, forced_schema=2)
            if item is not None:
                links.append(item)
        return links
    item = _normalize_link_entry(d)
    return [item] if item is not None else []


def owner_link(path=None):
    links = owner_links(path)
    if not links:
        return None
    for link in links:
        if link.get('profile') == LEGACY_PROFILE:
            return link
    return links[0]


def validate_link(entry):
    """Validate and normalize a Tuya link entry before persisting it."""
    if not isinstance(entry, dict):
        raise TuyaBlocked('Tuya link entry must be a dict')
    device_id = entry.get('device_id')
    if not isinstance(device_id, str) or not device_id.strip():
        raise TuyaBlocked("Tuya link is missing 'device_id'")
    ip = entry.get('ip')
    if not isinstance(ip, str) or not ip.strip():
        raise TuyaBlocked("Tuya link is missing 'ip'")
    local_key = entry.get('local_key')
    if not isinstance(local_key, str) or len(local_key.strip()) != 16:
        raise TuyaBlocked('Tuya local_key must be exactly 16 characters')
    profile = entry.get('profile')
    if not isinstance(profile, str) or not profile.strip():
        raise TuyaBlocked('Tuya link is missing a profile')
    profile = profile.strip()
    validate_profile(profile)
    raw_version = entry.get('version')
    version = str(raw_version).strip() if raw_version not in (None, '') else '3.4'
    out = {
        'profile': profile,
        'device_id': device_id.strip(),
        'ip': ip.strip(),
        'local_key': local_key.strip(),
        'version': version,
    }
    if isinstance(entry.get('label'), str) and entry['label'].strip():
        out['label'] = entry['label'].strip()
    if isinstance(entry.get('source'), str) and entry['source'].strip():
        out['source'] = entry['source'].strip()
    return out


def _write_json_atomic(out, payload):
    import tempfile
    out.parent.mkdir(parents=True, exist_ok=True)
    fd = tempfile.NamedTemporaryFile('w', encoding='utf-8', dir=str(out.parent),
                                     prefix=out.name + '.', suffix='.tmp', delete=False)
    tmp = Path(fd.name)
    try:
        with fd:
            json.dump(payload, fd)
            fd.flush()
            os.fsync(fd.fileno())
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        os.replace(tmp, out)
    except Exception:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise


def save_links(links, path=None):
    """Atomically write validated Tuya links (schema 2 for 1 link, schema 3 for 0 or >=2 links)."""
    normalized = [validate_link(item) for item in links]
    if len(normalized) == 1:
        payload = {'schema': 2, **normalized[0]}
    else:
        payload = {'schema': 3, 'devices': normalized}
    out = _default_link_path(path)
    _write_json_atomic(out, payload)
    return out


def upsert_link(entry, path=None):
    """Validate and upsert a Tuya link entry by device_id, returning the updated link list."""
    item = validate_link(entry)
    links = owner_links(path)
    updated = False
    for idx, existing in enumerate(links):
        if existing.get('device_id') == item['device_id']:
            links[idx] = item
            updated = True
            break
    if not updated:
        links.append(item)
    save_links(links, path=path)
    return links


def remove_link(device_id, path=None):
    """Remove a linked Tuya device by device_id. Returns True if removed, False if not found."""
    existing = owner_links(path)
    remaining = [entry for entry in existing if entry.get('device_id') != device_id]
    if len(remaining) == len(existing):
        return False
    save_links(remaining, path=path)
    return True


def _local_ipv4_addrs():
    addrs = []
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET, socket.SOCK_DGRAM):
            ip = info[4][0]
            if ip and not ip.startswith('127.') and ip not in addrs:
                addrs.append(ip)
    except OSError:
        pass
    return addrs


def _decode_udp_payload(data, decrypt_fn):
    raw = None
    if decrypt_fn is not None:
        try:
            raw = decrypt_fn(data)
        except Exception:
            raw = None
    if raw is None and isinstance(data, (bytes, bytearray)):
        text = data.decode('utf-8', errors='ignore')
        start, end = text.find('{'), text.rfind('}')
        if start != -1 and end > start:
            raw = text[start:end + 1]
    if isinstance(raw, (bytes, bytearray)):
        raw = raw.decode('utf-8', errors='ignore')
    if isinstance(raw, str):
        start, end = raw.find('{'), raw.rfind('}')
        if start != -1 and end > start:
            try:
                raw = json.loads(raw[start:end + 1])
            except ValueError:
                return None
        else:
            return None
    return raw if isinstance(raw, dict) else None


def scan_lan(timeout=4.0):
    """Listen for Tuya local UDP broadcasts on ports 6666/6667/7000 across all local IPv4 NICs."""
    try:
        import tinytuya
        decrypt_fn = getattr(tinytuya, 'decrypt_udp', None)
    except Exception:
        decrypt_fn = None

    bind_addrs = _local_ipv4_addrs()
    sockets = []
    try:
        for port in SCAN_PORTS:
            bound_for_port = False
            for ip in (*bind_addrs, '0.0.0.0'):
                s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                try:
                    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                    try:
                        s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
                    except OSError:
                        pass
                    s.setblocking(False)
                    # Receive-only UDP discovery: Tuya devices broadcast to every interface.
                    # codeql[py/bind-socket-all-network-interfaces]
                    s.bind((ip, port))
                    sockets.append(s)
                    bound_for_port = True
                except OSError:
                    s.close()
            if not bound_for_port:
                s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                try:
                    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                    s.setblocking(False)
                    # Receive-only UDP discovery fallback, same reason as above.
                    # codeql[py/bind-socket-all-network-interfaces]
                    s.bind(('', port))
                    sockets.append(s)
                except OSError:
                    s.close()

        if not sockets:
            return []

        found = {}
        deadline = time.monotonic() + max(0.05, float(timeout))
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            try:
                readable, _, _ = select.select(sockets, [], [], min(remaining, 0.25))
            except OSError:
                break
            for sock in readable:
                try:
                    data, addr = sock.recvfrom(4096)
                except OSError:
                    continue
                payload = _decode_udp_payload(data, decrypt_fn)
                if not payload:
                    continue
                gw_id = payload.get('gwId') or payload.get('id')
                if not isinstance(gw_id, str) or not gw_id.strip():
                    continue
                gw_id = gw_id.strip()
                if gw_id in found:
                    continue
                ip = payload.get('ip') or (addr[0] if isinstance(addr, tuple) and addr else '')
                found[gw_id] = {
                    'device_id': gw_id,
                    'ip': str(ip) if ip is not None else '',
                    'version': str(payload.get('version', '') or ''),
                    'product_key': str(payload.get('productKey', '') or ''),
                    'active': payload.get('active'),
                    'encrypt': payload.get('encrypt'),
                }
        return list(found.values())
    finally:
        for s in sockets:
            try:
                s.close()
            except OSError:
                pass


_relocate_lock = threading.Lock()


def relocate_links(path=None, timeout=8.0, scan=None, device_factory=None):
    """Follow linked devices whose address changed; returns the labels or profiles of those that moved.

    A router hands out addresses again, so a stored one can end up on another appliance. Every Tuya device announces
    its id on the LAN: when that id speaks from a new private address and the device answers there, the link is updated.
    Nothing is written to the device. Concurrent calls do not add up.
    """
    if not _relocate_lock.acquire(blocking=False):
        return []
    try:
        if not owner_links(path):
            return []
        heard = {d['device_id']: d['ip'] for d in (scan or scan_lan)(timeout=timeout)}
        moved = []
        for link in owner_links(path):
            ip = heard.get(link['device_id'])
            try:
                if not ip or ip == link['ip'] or not ipaddress.IPv4Address(ip).is_private:
                    continue
                fresh = {**link, 'ip': ip}
                build_tuya_device(fresh, device_factory=device_factory and (lambda: device_factory(fresh))).dps()
                upsert_link(fresh, path)
            except Exception:  # noqa: BLE001 - no answer there: the stored address stays, and the next call tries again
                continue
            moved.append(link.get('label') or link['profile'])
        return moved
    finally:
        _relocate_lock.release()


class TuyaDevice:
    def __init__(self, link, device_factory=None):
        if not link:
            raise TuyaBlocked('Tuya device not linked: run python -m dev.tuya_link --config <config>.json with your Tuya IoT project')
        self.profile_id, self.profile = _select_profile(link)
        meta = PROFILE_META.get(self.profile_id, {})
        self.category = meta.get('category', 'iot')
        raw_label = link.get('label')
        self.label = raw_label.strip() if isinstance(raw_label, str) and raw_label.strip() else meta.get('label', f'Tuya device ({self.profile_id})')
        self.device_id, self.ip = link['device_id'], link['ip']
        if device_factory is None:
            import tinytuya
            device_factory = lambda: tinytuya.Device(link['device_id'], link['ip'], link['local_key'], version=float(link['version']))
        self._factory = device_factory
        self._before = {}

    def _dev(self):
        d = self._factory()
        try:
            d.set_socketTimeout(3); d.set_socketRetryLimit(1)
        except AttributeError:
            pass
        return d

    def dps(self):
        try:
            r = self._dev().status()
        except Exception as e:
            if _is_invalid_key_exception(e):
                raise TuyaInvalidKey(INVALID_KEY_MESSAGE) from None
            raise
        if isinstance(r, dict) and 'dps' in r:
            return {str(k): v for k, v in r['dps'].items()}
        if _invalid_key_code(r):
            raise TuyaInvalidKey(INVALID_KEY_MESSAGE)
        raise OSError('Tuya device did not answer: ' + str((r or {}).get('Error', 'no status'))[:60])

    def facts(self):
        d = self.dps()
        read, units = self.profile['read'], self.profile['units']
        return [{'name': n, 'value': d[k], 'unit': units.get(n, '')} for k, n in read.items() if k in d]

    def set_reversible(self, setting, value):
        writable = self.profile['writable']
        if setting not in writable:
            raise TuyaBlocked(f'{setting} is not an allowlisted reversible setting')
        dp, allowed = writable[setting]
        if not _value_allowed(value, allowed):
            raise TuyaBlocked('value not allowed')
        if setting in self._before:
            raise TuyaBlocked('setting already has a pending restore; undo it before changing again')
        status_dp = _status_dp(self.profile, self.profile_id) if self.profile['busy'] else None
        before = self.dps()
        if status_dp is not None and before.get(status_dp) in self.profile['busy']:
            raise TuyaBlocked('robot is working; settings are changed only when idle or docked')
        if dp not in before:
            raise TuyaBlocked('setting not reported by this device')
        self._before[setting] = before[dp]
        self._dev().set_value(int(dp), value)
        _sleep(1.0)
        after = self.dps().get(dp)
        return {'setting': setting, 'before': before[dp], 'after': after, 'verified': _exact_equal(after, value)}

    def undo(self, setting):
        if setting not in self._before:
            raise TuyaBlocked('nothing to undo')
        dp, _ = self.profile['writable'][setting]
        target = self._before[setting]
        now = self.dps()                 # checks the local key before any write
        if dp in now and _exact_equal(now.get(dp), target):
            self._before.pop(setting)
            return {'setting': setting, 'restored': target, 'exact': True}
        self._dev().set_value(int(dp), target)
        _sleep(1.0)
        after = self.dps().get(dp)
        exact = _exact_equal(after, target)
        if exact:
            self._before.pop(setting)
        return {'setting': setting, 'restored': after, 'exact': exact}


class TuyaVacuum(TuyaDevice):
    pass


class TuyaSwitch(TuyaDevice):
    pass


def build_tuya_device(link, device_factory=None):
    """Instantiate the typed TuyaDevice subclass matching the link's validated profile."""
    if not link:
        raise TuyaBlocked('Tuya device not linked: run python -m dev.tuya_link --config <config>.json with your Tuya IoT project')
    profile_id, _ = _select_profile(link)
    cls = {LEGACY_PROFILE: TuyaVacuum, SWITCH_PROFILE: TuyaSwitch}.get(profile_id, TuyaDevice)
    return cls(link, device_factory=device_factory)


def refuse_dp(dp):
    """Raw DP numbers are never accepted from clients: only the typed COMMANDS / WRITABLE names."""
    raise TuyaBlocked('raw DP writes are not accepted; use a typed command')


def command(vac, name, value=None, move_s=1.0):
    profile = getattr(vac, 'profile', None)
    if not isinstance(profile, dict):
        raise TuyaBlocked('selected device has no Tuya profile')
    commands = profile['commands']
    if name not in commands:
        raise TuyaBlocked(f'{name} is not available in this profile')
    dp, allowed = commands[name]
    v = allowed[0] if (not _is_range_spec(allowed) and len(allowed) == 1 and value is None) else value
    if not _value_allowed(v, allowed):
        raise TuyaBlocked('value not allowed for this command')
    status_dp = _status_dp(profile, getattr(vac, 'profile_id', 'selected'), required=False)
    before = vac.dps()
    dev = vac._dev()
    dev.set_value(int(dp), v)
    stopped = None
    if name == 'move' and v != 'stop':
        _sleep(max(0.2, min(float(move_s), MAX_MOVE_S)))
        dev.set_value(int(commands['move'][0]), 'stop'); stopped = True   # always end a manual move
    _sleep(1.5)
    after = vac.dps()
    expect_status = profile['expect_status']
    busy = profile['busy']
    if name in expect_status and expect_status[name]:
        verified = after.get(status_dp) in expect_status[name]
    elif name == 'start':
        verified = after.get(dp) is True or (status_dp is not None and after.get(status_dp) in busy)
    elif status_dp is None and dp in after:
        verified = _exact_equal(after.get(dp), v)
    elif dp in after and not isinstance(v, bool) and name != 'move':
        verified = _exact_equal(after.get(dp), v)
    else:
        verified = None                                     # momentary command: device reports no lasting state
    return {'command': name, 'value': v,
            'status_before': before.get(status_dp) if status_dp is not None else None,
            'status_after': after.get(status_dp) if status_dp is not None else None,
            'auto_stopped': stopped, 'verified': verified, 'reversible': False}
