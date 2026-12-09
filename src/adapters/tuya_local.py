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
import json
import os
import time
from pathlib import Path

LEGACY_PROFILE = 'tuya-vacuum-v1'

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
}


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
    if not all(isinstance(value, str) for value in profile['busy']):
        raise TuyaBlocked(f'Tuya profile {profile_id!r} is malformed')
    for name, statuses in profile['expect_status'].items():
        if not isinstance(name, str) or not name:
            raise TuyaBlocked(f'Tuya profile {profile_id!r} is malformed')
        if statuses is not None and (not isinstance(statuses, (tuple, list, set, frozenset))
                                     or not all(isinstance(status, str) for status in statuses)):
            raise TuyaBlocked(f'Tuya profile {profile_id!r} is malformed')


def _status_dp(profile, profile_id):
    """Return the selected profile's robot-status DP, or refuse before a device call."""
    for dp, name in profile['read'].items():
        if name == 'vacuum_status':
            return dp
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
    elif schema == 2:
        profile_id = link.get('profile')
        if not isinstance(profile_id, str) or not profile_id.strip():
            raise TuyaBlocked('Tuya link schema 2 has no profile; relink with a supported profile')
        profile_id = profile_id.strip()
    else:
        raise TuyaBlocked(f'Unsupported Tuya link schema {schema!r}; use schema 2 or relink')

    return profile_id, validate_profile(profile_id)


def owner_link(path=None):
    p = Path(path or Path(os.environ.get('LOCALAPPDATA', str(Path.home() / '.local/share'))) / 'OpenBridge' / 'tuya.json')
    try:
        d = json.loads(p.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    if not all(isinstance(d.get(k), str) and d[k] for k in ('device_id', 'ip', 'local_key')) or len(d['local_key']) != 16:
        return None
    out = {'device_id': d['device_id'], 'ip': d['ip'], 'local_key': d['local_key'], 'version': str(d.get('version', '3.4'))}
    if d.get('schema') is None:
        out['profile'] = LEGACY_PROFILE             # explicit legacy path
    else:
        out['schema'] = d['schema']
        out['profile'] = d.get('profile')
    return out


class TuyaVacuum:
    def __init__(self, link, device_factory=None):
        if not link:
            raise TuyaBlocked('Tuya device not linked: run python -m dev.tuya_link --config <config>.json with your Tuya IoT project')
        self.profile_id, self.profile = _select_profile(link)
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
        if value not in allowed:
            raise TuyaBlocked('value not allowed')
        if setting in self._before:
            raise TuyaBlocked('setting already has a pending restore; undo it before changing again')
        status_dp = _status_dp(self.profile, self.profile_id)
        before = self.dps()
        if before.get(status_dp) in self.profile['busy']:
            raise TuyaBlocked('robot is working; settings are changed only when idle or docked')
        if dp not in before:
            raise TuyaBlocked('setting not reported by this device')
        self._before[setting] = before[dp]
        self._dev().set_value(int(dp), value)
        _sleep(1.0)
        after = self.dps().get(dp)
        return {'setting': setting, 'before': before[dp], 'after': after, 'verified': after == value}

    def undo(self, setting):
        if setting not in self._before:
            raise TuyaBlocked('nothing to undo')
        dp, _ = self.profile['writable'][setting]
        target = self._before[setting]
        now = self.dps()                 # checks the local key before any write
        if now.get(dp) == target:
            self._before.pop(setting)
            return {'setting': setting, 'restored': target, 'exact': True}
        self._dev().set_value(int(dp), target)
        _sleep(1.0)
        now = self.dps().get(dp)
        if now == target:
            self._before.pop(setting)
        return {'setting': setting, 'restored': now, 'exact': now == target}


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
    v = allowed[0] if len(allowed) == 1 and value is None else value
    if v not in allowed:
        raise TuyaBlocked('value not allowed for this command')
    status_dp = _status_dp(profile, getattr(vac, 'profile_id', 'selected'))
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
        verified = after.get(dp) is True or after.get(status_dp) in busy
    elif dp in after and not isinstance(v, bool) and name != 'move':
        verified = after.get(dp) == v
    else:
        verified = None                                     # momentary command: device reports no lasting state
    return {'command': name, 'value': v, 'status_before': before.get(status_dp), 'status_after': after.get(status_dp),
            'auto_stopped': stopped, 'verified': verified, 'reversible': False}
