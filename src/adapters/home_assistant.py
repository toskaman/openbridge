"""Home Assistant bridge: one link gives OpenBridge the lights, plugs, thermostats, media players, covers, locks and
robots that the owner's Home Assistant already knows, including Matter, Zigbee and Thread devices paired there.

Transport: the official Home Assistant REST API (GET /api/states, POST /api/services/<domain>/<service>) with a
long-lived access token created by the owner in their Home Assistant profile. The token is read from the OS vault
(``openbridge ha connect --store-token``) or from an environment variable; it is never written to disk in clear,
never logged and never returned by any API.

Safety, on top of OpenBridge's consent gate:
- Only allowlisted actions per entity domain exist; there is no free-form service call.
- Some actions are refused by policy whatever the consent: unlocking a lock, opening a garage door or a gate,
  disarming an alarm. Cameras, people and device trackers are not even listed (privacy).
- After every call the entity is read back; a result is ``verified`` only when its state matches.
- Reversible changes (on/off, brightness, volume, target temperature) record the previous value for an exact Undo.
  For lights the Undo restores brightness and colour as well as on/off; for media players it restores
  playing / paused, not just "on".
- Slow devices get a longer read-back window (vacuums, locks, covers, media players), stretched further by the
  latency OpenBridge has learned for that device, so a slow but successful action is not reported as failed.

Status: verified on a real Home Assistant instance with its demo devices (docs/evidence/home-assistant-real-instance-22nov.md);
physical devices through Home Assistant not yet tested.
"""
import json
import os
import re
import ssl
import time
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit, quote
from urllib.request import HTTPRedirectHandler, HTTPSHandler, ProxyHandler, Request, build_opener

SECRET_NAME = 'home-assistant-token'
DEFAULT_TOKEN_ENV = 'OPENBRIDGE_HA_TOKEN'
MAX_BYTES = 4 * 1024 * 1024
MAX_ENTITIES = 300
TIMEOUT_S = 6
ENTITY_ID = re.compile(r'[a-z_]{2,32}\.[a-z0-9_]{1,96}')
_sleep = time.sleep

# domain -> OpenBridge device category (kept distinct from native adapters: Tuya uses 'vacuum', Android TVs 'tv').
CATEGORY = {'light': 'light', 'switch': 'plug', 'fan': 'fan', 'climate': 'thermostat', 'media_player': 'media_player',
            'cover': 'cover', 'lock': 'lock', 'vacuum': 'robot', 'sensor': 'sensor', 'binary_sensor': 'sensor',
            'alarm_control_panel': 'alarm'}
# Never listed: their state is personal data (images, whereabouts) and OpenBridge has no action for them.
EXCLUDED = ('camera', 'person', 'device_tracker', 'zone', 'image', 'calendar', 'conversation', 'tts', 'stt', 'notify')

# action -> (domain, service, kind). kind: 'onoff' (exact undo), 'value' (exact undo), 'momentary' (irreversible)
ACTIONS = {
    'light': {'turn_on': ('turn_on', 'onoff'), 'turn_off': ('turn_off', 'onoff'), 'set_brightness': ('turn_on', 'value'),
              'set_color_temp': ('turn_on', 'value'), 'set_color': ('turn_on', 'value')},
    'switch': {'turn_on': ('turn_on', 'onoff'), 'turn_off': ('turn_off', 'onoff')},
    'fan': {'turn_on': ('turn_on', 'onoff'), 'turn_off': ('turn_off', 'onoff'), 'set_speed': ('set_percentage', 'value')},
    'media_player': {'turn_on': ('turn_on', 'onoff'), 'turn_off': ('turn_off', 'onoff'), 'set_volume': ('volume_set', 'value'),
                     'play': ('media_play', 'momentary'), 'pause': ('media_pause', 'momentary'),
                     'next': ('media_next_track', 'momentary'), 'previous': ('media_previous_track', 'momentary'),
                     'set_mute': ('volume_mute', 'value')},
    'climate': {'set_temperature': ('set_temperature', 'value'), 'set_mode': ('set_hvac_mode', 'value')},
    'cover': {'open': ('open_cover', 'momentary'), 'close': ('close_cover', 'momentary'), 'stop': ('stop_cover', 'momentary')},
    'lock': {'lock': ('lock', 'momentary')},
    'vacuum': {'start': ('start', 'momentary'), 'pause': ('pause', 'momentary'), 'return_to_base': ('return_to_base', 'momentary')},
}
HVAC_MODES = ('off', 'heat', 'cool', 'auto', 'dry', 'fan_only')
ALL_ACTIONS = sorted({a for d in ACTIONS.values() for a in d})
# Refused by policy, with the reason shown to the owner.
POLICY = {('lock', 'unlock'): 'OpenBridge never unlocks a door.',
          ('lock', 'open'): 'OpenBridge never opens a lock.',
          ('alarm_control_panel', '*'): 'Alarm systems are read-only in OpenBridge.',
          ('cover', 'garage'): 'Garage doors and gates are never moved by OpenBridge.'}
SENSITIVE_COVERS = ('garage', 'gate', 'door')
TEMP_RANGE = (7.0, 30.0)
def _expect_color_temp(s, a, v):
    attrs = s.get('attributes') or {}
    return s.get('state') == 'on' and isinstance(attrs.get('color_temp_kelvin'), (int, float)) \
        and abs(attrs['color_temp_kelvin'] - v) <= 150


def _expect_color(s, a, v):
    attrs = s.get('attributes') or {}
    hs = attrs.get('hs_color')
    if s.get('state') != 'on' or not isinstance(hs, (list, tuple)) or len(hs) != 2:
        return False
    try:
        return min(abs(float(hs[0]) - v), 360 - abs(float(hs[0]) - v)) <= 5
    except (TypeError, ValueError):
        return False


def _expect_speed(s, a, v):
    try:
        return abs(float((s.get('attributes') or {}).get('percentage', -99)) - v) <= 2
    except (TypeError, ValueError):
        return False


def _expect_volume(s, a, v):
    try:
        return abs(float((s.get('attributes') or {}).get('volume_level', -1)) - v / 100.0) <= 0.02
    except (TypeError, ValueError):
        return False


def _num(attrs, name):
    raw = attrs.get(name)
    return raw if isinstance(raw, (int, float)) and not isinstance(raw, bool) else None


def _expect_brightness(s, a, v):
    if s.get('state') != 'on':
        return False
    raw = _num(s.get('attributes') or {}, 'brightness')
    if raw is None:
        return False
    return abs(round(raw * 100 / 255) - v) <= 2


def _expect_temperature(s, a, v):
    raw = _num(s.get('attributes') or {}, 'temperature')
    if raw is None:
        return False
    return abs(raw - v) < 0.05


def _expect_mute(s, a, v):
    raw = (s.get('attributes') or {}).get('is_volume_muted')
    if not isinstance(raw, bool):
        return False
    return raw == bool(v)


EXPECT = {'turn_on': lambda s, a, v: s.get('state') not in ('off', 'unavailable', 'unknown'),
          'turn_off': lambda s, a, v: s.get('state') == 'off',
          'set_brightness': _expect_brightness,
          'set_volume': _expect_volume,
          'set_temperature': _expect_temperature,
          'play': lambda s, a, v: s.get('state') == 'playing', 'pause': lambda s, a, v: s.get('state') == 'paused',
          'open': lambda s, a, v: s.get('state') == 'open', 'close': lambda s, a, v: s.get('state') == 'closed',
          'stop': lambda s, a, v: s.get('state') in ('open', 'closed', 'stopped'),
          'lock': lambda s, a, v: s.get('state') == 'locked',
          'start': lambda s, a, v: s.get('state') == 'cleaning', 'return_to_base': lambda s, a, v: s.get('state') in ('returning', 'docked'),
          'set_color_temp': _expect_color_temp, 'set_color': _expect_color,
          'set_speed': _expect_speed,
          'next': lambda s, a, v: s.get('state') in ('playing', 'paused'),
          'previous': lambda s, a, v: s.get('state') in ('playing', 'paused'),
          'set_mute': _expect_mute,
          'set_mode': lambda s, a, v: s.get('state') == v}
# Read-back window per action (seconds). Slow mechanical or networked devices need more than the 6 s default;
# the effective window is max(default, this, 2 x learned p95 latency + 1), capped at MAX_VERIFY_S.
VERIFY_WINDOWS = {('vacuum', 'start'): 20.0, ('vacuum', 'pause'): 15.0, ('vacuum', 'return_to_base'): 30.0,
                  ('lock', 'lock'): 20.0, ('cover', 'open'): 60.0, ('cover', 'close'): 60.0, ('cover', 'stop'): 10.0,
                  ('media_player', 'turn_on'): 15.0, ('media_player', 'turn_off'): 15.0, ('media_player', 'play'): 10.0,
                  ('media_player', 'pause'): 10.0, ('media_player', 'set_volume'): 10.0, ('climate', 'set_temperature'): 10.0}
MAX_VERIFY_S = 90.0
# States that mean "the device acted but has not finished": reported as executed, not verified.
MOVING = {'open': ('opening',), 'close': ('closing',), 'lock': ('locking',), 'start': ('cleaning',)}


class HABlocked(PermissionError):
    """Refused before anything was sent (policy, allowlist, configuration)."""


class HAError(OSError):
    """Home Assistant could not be reached or answered unexpectedly."""


def config_path():
    return Path(os.environ.get('LOCALAPPDATA', str(Path.home() / '.local/share'))) / 'OpenBridge' / 'home_assistant.json'


def _host_is_private(host):
    """Local network, or a WireGuard mesh (Tailscale): plain http is acceptable there, the mesh already encrypts."""
    from src.fabric import netguard
    return netguard.local_host(host)


def validate_url(url):
    """http only on this PC or the local network; anything else must be https. No credentials in the URL."""
    if not isinstance(url, str) or len(url) > 200:
        raise HABlocked('Home Assistant URL missing or too long')
    u = urlsplit(url.strip())
    if u.scheme not in ('http', 'https') or not u.hostname or u.username or u.password or u.query or u.fragment:
        raise HABlocked('Home Assistant URL must look like http://homeassistant.local:8123')
    if u.scheme == 'http' and not _host_is_private(u.hostname):
        raise HABlocked('plain http is only allowed on the local network; use https')
    return '%s://%s' % (u.scheme, u.netloc)


def load_config(path=None):
    p = Path(path or config_path())
    try:
        doc = json.loads(p.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    try:
        url = validate_url(doc.get('url', ''))
    except HABlocked:
        return None
    env = doc.get('token_env') or DEFAULT_TOKEN_ENV
    if not re.fullmatch(r'[A-Z_][A-Z0-9_]{0,63}', env):
        env = DEFAULT_TOKEN_ENV
    return {'url': url, 'token_env': env}


def save_config(url, token_env=None, path=None):
    clean = {'url': validate_url(url), 'token_env': token_env or DEFAULT_TOKEN_ENV}
    if not re.fullmatch(r'[A-Z_][A-Z0-9_]{0,63}', clean['token_env']):
        raise HABlocked('token variable name must be like OPENBRIDGE_HA_TOKEN')
    p = Path(path or config_path())
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(clean, indent=1), encoding='utf-8')
    return clean


def resolve_token(config, vault=None):
    if vault is None:
        from src.fabric.credential_vault import Vault
        vault = Vault()
    token = None
    try:
        token = vault.get(SECRET_NAME)
    except Exception:
        token = None
    return token or os.environ.get(config.get('token_env') or DEFAULT_TOKEN_ENV) or None


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise HAError('Home Assistant answered with a redirect; refused')


_SSL_CONTEXT = None


def _https_context():
    # Same reasoning as the DLNA adapter: share one default SSL context instead of letting
    # every build_opener reload the OS certificate store into a fresh HTTPSHandler context.
    global _SSL_CONTEXT
    if _SSL_CONTEXT is None:
        _SSL_CONTEXT = ssl._create_default_https_context()
    return _SSL_CONTEXT


def _http(method, url, token, body=None, timeout=TIMEOUT_S):
    data = json.dumps(body).encode() if body is not None else None
    req = Request(url, data=data, method=method, headers={'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json',
                                                           'Accept': 'application/json'})
    try:
        with build_opener(ProxyHandler({}), _NoRedirect(), HTTPSHandler(context=_https_context())).open(req, timeout=timeout) as resp:
            raw = resp.read(MAX_BYTES + 1)
    except HTTPError as e:
        e.close()
        if e.code in (401, 403):
            raise HABlocked('Home Assistant refused the token (create a long-lived access token in your HA profile)') from None
        if e.code == 404:
            raise HAError('not found on Home Assistant') from None
        raise HAError('Home Assistant answered HTTP %d' % e.code) from None
    except URLError as e:
        raise HAError('Home Assistant unreachable: %s' % str(e.reason)[:80]) from None
    except (HAError, HABlocked):
        raise                                   # e.g. the redirect refusal: already the right error
    except (OSError, HTTPException) as e:
        # Truncated bodies, reset links and other wire failures: fail closed as unreachable,
        # never as a half-read state.
        raise HAError('Home Assistant gave a broken response: %s' % str(e)[:80]) from None
    if len(raw) > MAX_BYTES:
        raise HAError('Home Assistant response too large')
    try:
        return json.loads(raw.decode('utf-8')) if raw else None
    except ValueError:
        raise HAError('Home Assistant answered something that is not JSON') from None


def domain_of(entity_id):
    return entity_id.split('.', 1)[0]


FEATURE_BITS = {
    'media_player': {'set_volume': 4, 'turn_on': 128, 'turn_off': 256, 'play': 16384, 'pause': 1, 'next': 32,
                     'previous': 16, 'set_mute': 8},
    'climate': {'set_temperature': 1},
    'vacuum': {'start': 8192, 'pause': 4, 'return_to_base': 16},
    'fan': {'set_speed': 1},
}


def actions_for(state):
    """Allowlisted actions for one entity, after policy (sensitive covers have none)."""
    domain = domain_of(state['entity_id'])
    acts = dict(ACTIONS.get(domain, {}))
    attrs = state.get('attributes') or {}
    if domain == 'cover' and attrs.get('device_class') in SENSITIVE_COVERS:
        return {}
    if domain == 'light':
        modes = attrs.get('supported_color_modes') or ['brightness']
        if not any(m in modes for m in
                   ('brightness', 'color_temp', 'hs', 'xy', 'rgb', 'rgbw', 'rgbww', 'white')):
            acts.pop('set_brightness', None)
        if 'color_temp' not in modes:
            acts.pop('set_color_temp', None)
        if not any(m in modes for m in ('hs', 'xy', 'rgb', 'rgbw', 'rgbww')):
            acts.pop('set_color', None)
    feats = attrs.get('supported_features')
    if isinstance(feats, int):
        # Home Assistant feature bits: offer only what the entity says it supports (avoids HTTP 400).
        need = FEATURE_BITS.get(domain, {})
        for act, bit in need.items():
            if act in acts and not feats & bit:
                acts.pop(act, None)
    return acts


def policy_refusal(domain, action, state=None):
    if (domain, action) in POLICY:
        return POLICY[(domain, action)]
    if (domain, '*') in POLICY:
        return POLICY[(domain, '*')]
    if domain == 'cover' and ((state or {}).get('attributes') or {}).get('device_class') in SENSITIVE_COVERS:
        return POLICY[('cover', 'garage')]
    return None


class HomeAssistant:
    def __init__(self, url, token, http=_http, poll_s=0.5, verify_s=6.0, windows=None, latency_hint=None):
        """verify_s: default read-back window. windows: per (domain, action) windows (default VERIFY_WINDOWS).
        latency_hint(entity_id, action) -> learned p95 latency in seconds, or None."""
        if not token:
            raise HABlocked('No Home Assistant token: run `openbridge ha connect --url ... --store-token`')
        self.url, self._token, self._http = validate_url(url), token, http
        self.poll_s, self.verify_s = poll_s, verify_s
        self.windows = VERIFY_WINDOWS if windows is None else windows
        self.latency_hint = latency_hint
        self._before = {}

    @classmethod
    def from_config(cls, config=None, vault=None, **kw):
        config = config or load_config()
        if not config:
            raise HABlocked('Home Assistant not connected: run `openbridge ha connect --url ...`')
        return cls(config['url'], resolve_token(config, vault), **kw)

    def _get(self, path):
        return self._http('GET', self.url + path, self._token)

    def ping(self):
        r = self._get('/api/')
        if not isinstance(r, dict) or 'message' not in r:
            raise HAError('this does not look like a Home Assistant API')
        return {'ok': True, 'message': str(r['message'])[:80]}

    def config(self):
        """Home Assistant version and loaded integrations (/api/config), e.g. to tell ZHA from Zigbee2MQTT."""
        c = self._get('/api/config')
        if not isinstance(c, dict):
            raise HAError('unexpected /api/config answer')
        comps = c.get('components') if isinstance(c.get('components'), list) else []
        return {'version': str(c.get('version', ''))[:32],
                'components': sorted({x for x in comps if isinstance(x, str) and len(x) <= 64})[:1000]}

    def states(self):
        rows = self._get('/api/states')
        if not isinstance(rows, list):
            raise HAError('unexpected /api/states answer')
        out = []
        for s in rows:
            eid = s.get('entity_id') if isinstance(s, dict) else None
            if not isinstance(eid, str) or not ENTITY_ID.fullmatch(eid):
                continue
            if domain_of(eid) in EXCLUDED or domain_of(eid) not in CATEGORY:
                continue
            out.append(s)
            if len(out) >= MAX_ENTITIES:
                break
        return out

    def state(self, entity_id):
        if not ENTITY_ID.fullmatch(entity_id or ''):
            raise HABlocked('invalid entity id')
        s = self._get('/api/states/' + quote(entity_id, safe='._'))
        if not isinstance(s, dict) or s.get('entity_id') != entity_id:
            raise HAError('unexpected state answer')
        return s

    def device_info(self, entity_ids):
        """{entity_id: {manufacturer, model, firmware}} from Home Assistant's device registry (template API).

        Used only for quality reports the owner turned on. Entity ids are validated, so the template holds no
        free text. Returns {} if Home Assistant refuses templates."""
        ids = [e for e in entity_ids if ENTITY_ID.fullmatch(e or '')][:MAX_ENTITIES]
        if not ids:
            return {}
        tpl = ('[{%- for e in ' + json.dumps(ids) + ' -%}'
               '[{{ e | tojson }},{{ device_attr(e, "manufacturer") | tojson }},{{ device_attr(e, "model") | tojson }},'
               '{{ device_attr(e, "sw_version") | tojson }}]{{ "," if not loop.last }}{%- endfor -%}]')
        try:
            rows = self._http('POST', self.url + '/api/template', self._token, {'template': tpl})
        except (HAError, HABlocked):
            return {}
        out = {}
        for r in rows if isinstance(rows, list) else []:
            if isinstance(r, list) and len(r) == 4 and r[0] in ids:
                out[r[0]] = {'manufacturer': r[1], 'model': r[2], 'firmware': r[3]}
        return out

    def facts(self, entity_id):
        s = self.state(entity_id)
        attrs = s.get('attributes') or {}
        out = [{'name': 'state', 'value': s.get('state'), 'unit': ''}]
        for k, unit in (('brightness', '/255'), ('volume_level', ''), ('temperature', '°'), ('current_temperature', '°'),
                        ('current_position', '%'), ('battery_level', '%'), ('unit_of_measurement', ''), ('device_class', '')):
            if k in attrs and isinstance(attrs[k], (int, float, str)) and not isinstance(attrs[k], bool):
                out.append({'name': k, 'value': attrs[k], 'unit': unit})
        return out

    def _service_data(self, domain, action, value, state):
        data = {'entity_id': state['entity_id']}
        if action == 'set_brightness':
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not 1 <= value <= 100:
                raise HABlocked('brightness must be between 1 and 100 %')
            data['brightness_pct'] = int(value)
        elif action == 'set_volume':
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 100:
                raise HABlocked('volume must be between 0 and 100')
            data['volume_level'] = round(value / 100.0, 2)
        elif action == 'set_temperature':
            lo = max(TEMP_RANGE[0], float((state.get('attributes') or {}).get('min_temp', TEMP_RANGE[0])))
            hi = min(TEMP_RANGE[1], float((state.get('attributes') or {}).get('max_temp', TEMP_RANGE[1])))
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not lo <= value <= hi:
                raise HABlocked('temperature must be between %g and %g' % (lo, hi))
            data['temperature'] = round(float(value), 1)
        elif action == 'set_color_temp':
            attrs = state.get('attributes') or {}
            lo = float(attrs.get('min_color_temp_kelvin', 2000) or 2000)
            hi = float(attrs.get('max_color_temp_kelvin', 6500) or 6500)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not lo <= value <= hi:
                raise HABlocked('colour temperature must be between %g and %g K' % (lo, hi))
            data['color_temp_kelvin'] = int(value)
        elif action == 'set_color':
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 360:
                raise HABlocked('hue must be between 0 and 360 degrees')
            data['hs_color'] = [round(float(value)) % 360, 100]
        elif action == 'set_speed':
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 100:
                raise HABlocked('fan speed must be between 0 and 100 %')
            data['percentage'] = int(value)
        elif action == 'set_mute':
            if value not in (0, 1, True, False):
                raise HABlocked('mute must be 0 or 1')
            data['is_volume_muted'] = bool(value)
        elif action == 'set_mode':
            modes = (state.get('attributes') or {}).get('hvac_modes') or []
            if value not in HVAC_MODES or (modes and value not in modes):
                raise HABlocked('mode must be one of %s' % ', '.join(m for m in HVAC_MODES if not modes or m in modes))
            data['hvac_mode'] = value
        elif value is not None:
            raise HABlocked('this action takes no value')
        return data

    def window(self, entity_id, action):
        """Read-back window for one action on one entity, in seconds."""
        w = max(self.verify_s, float(self.windows.get((domain_of(entity_id), action), 0.0)))
        hint = None
        if self.latency_hint is not None:
            try:
                hint = self.latency_hint(entity_id, action)
            except Exception:
                hint = None
        if isinstance(hint, (int, float)) and not isinstance(hint, bool) and hint > 0:
            w = max(w, 2 * float(hint) + 1.0)
        return min(w, MAX_VERIFY_S)

    @staticmethod
    def _light_look(state):
        """What a person sees: on/off, brightness % and colour (colour temperature or hue/saturation)."""
        attrs = state.get('attributes') or {}
        look = {'state': state.get('state')}
        if look['state'] == 'on':
            if isinstance(attrs.get('brightness'), (int, float)):
                look['pct'] = round(attrs['brightness'] * 100 / 255)
            mode = attrs.get('color_mode')
            if mode == 'color_temp' and isinstance(attrs.get('color_temp_kelvin'), (int, float)):
                look['kelvin'] = int(attrs['color_temp_kelvin'])
            elif mode in ('hs', 'xy', 'rgb', 'rgbw', 'rgbww') and isinstance(attrs.get('hs_color'), (list, tuple)) \
                    and len(attrs['hs_color']) == 2:
                look['hs'] = [round(float(attrs['hs_color'][0]), 1), round(float(attrs['hs_color'][1]), 1)]
        return look

    @staticmethod
    def _same_light(look, state):
        now = HomeAssistant._light_look(state)
        if now.get('state') != look.get('state'):
            return False
        if 'pct' in look and abs(now.get('pct', -99) - look['pct']) > 2:
            return False
        if 'kelvin' in look and abs(now.get('kelvin', -9999) - look['kelvin']) > 100:
            return False
        if 'hs' in look:
            hs = now.get('hs')
            if not hs or min(abs(hs[0] - look['hs'][0]), 360 - abs(hs[0] - look['hs'][0])) > 3 \
                    or abs(hs[1] - look['hs'][1]) > 3:
                return False
        return True

    def _snapshot(self, action, state):
        attrs = state.get('attributes') or {}
        domain = domain_of(state['entity_id'])
        if domain == 'light' and action in ('turn_on', 'turn_off', 'set_brightness', 'set_color_temp', 'set_color'):
            return {'kind': 'light', 'look': self._light_look(state)}
        if domain == 'media_player' and action in ('turn_on', 'turn_off'):
            return {'kind': 'media', 'state': state.get('state'),
                    'features': attrs.get('supported_features') if isinstance(attrs.get('supported_features'), int) else None}
        if action in ('turn_on', 'turn_off'):
            return {'kind': 'onoff', 'state': state.get('state')}
        if action == 'set_volume':
            return {'kind': 'volume', 'pct': round(float(attrs.get('volume_level') or 0) * 100)}
        if action == 'set_temperature' and isinstance(attrs.get('temperature'), (int, float)):
            return {'kind': 'temperature', 'value': attrs.get('temperature')}
        if action == 'set_speed' and isinstance(attrs.get('percentage'), (int, float)):
            return {'kind': 'speed', 'value': attrs['percentage']}
        if action == 'set_mute':
            return {'kind': 'mute', 'muted': bool(attrs.get('is_volume_muted'))}
        if action == 'set_mode':
            return {'kind': 'mode', 'mode': state.get('state')}
        return None

    def _wait(self, entity_id, ok, moving=(), window=None):
        deadline = time.monotonic() + (self.verify_s if window is None else window)
        last = None
        while True:
            last = self.state(entity_id)
            if ok(last):
                return last, True
            if time.monotonic() >= deadline:
                return last, (None if last.get('state') in moving else False)
            _sleep(self.poll_s)

    def act(self, entity_id, action, value=None):
        """One allowlisted action, then an independent read-back. Raises HABlocked before sending if not allowed."""
        domain = domain_of(entity_id or '')
        refusal = policy_refusal(domain, action)
        if refusal:
            raise HABlocked(refusal)
        before = self.state(entity_id)
        refusal = policy_refusal(domain, action, before)
        if refusal:
            raise HABlocked(refusal)
        allowed = actions_for(before)
        if action not in allowed:
            raise HABlocked('%s is not an allowed action for %s' % (action, domain))
        if before.get('state') == 'unavailable':
            raise HABlocked('the device is unavailable in Home Assistant')
        service, kind = allowed[action]
        if kind != 'momentary' and entity_id in self._before:
            raise HABlocked('this device has a pending Undo; undo it before changing it again')
        data = self._service_data(domain, action, value, before)
        snap = self._snapshot(action, before)
        self._http('POST', '%s/api/services/%s/%s' % (self.url, domain, service), self._token, data)
        window = self.window(entity_id, action)
        t0 = time.monotonic()
        after, verified = self._wait(entity_id, lambda s: EXPECT[action](s, action, value), MOVING.get(action, ()), window)
        if verified and snap is not None:
            self._before[entity_id] = (domain, snap)
        return {'entity': entity_id, 'action': action, 'value': value, 'before': before.get('state'), 'after': after.get('state'),
                'verified': verified, 'reversible': snap is not None, 'window_s': round(window, 1),
                'readback_s': round(time.monotonic() - t0, 2)}

    def confirm(self, entity_id, action, value=None):
        """Read the device again after an unverified action (slow devices): True once the expected state is there."""
        if action not in EXPECT:
            raise HABlocked('unknown action')
        s = self.state(entity_id)
        return {'entity': entity_id, 'action': action, 'state': s.get('state'), 'verified': bool(EXPECT[action](s, action, value))}

    def _post(self, domain, service, data):
        self._http('POST', '%s/api/services/%s/%s' % (self.url, domain, service), self._token, data)

    def undo(self, entity_id):
        if entity_id not in self._before:
            raise HABlocked('nothing to undo for this device')
        domain, snap = self._before[entity_id]
        k = snap['kind']
        window = None
        if k == 'light':
            look = snap['look']
            if look['state'] != 'on':
                self._post('light', 'turn_off', {'entity_id': entity_id})
            else:
                data = {'entity_id': entity_id}
                if 'pct' in look:
                    data['brightness_pct'] = max(1, int(look['pct']))
                if 'kelvin' in look:
                    data['color_temp_kelvin'] = look['kelvin']
                elif 'hs' in look:
                    data['hs_color'] = look['hs']
                self._post('light', 'turn_on', data)
            ok = lambda s: self._same_light(look, s)
        elif k == 'media':
            target, feats = snap['state'], snap.get('features')
            window = self.window(entity_id, 'turn_on')
            if target in ('off', 'standby'):
                self._post('media_player', 'turn_off', {'entity_id': entity_id})
                ok = lambda s: s.get('state') in ('off', 'standby')
            else:
                self._post('media_player', 'turn_on', {'entity_id': entity_id})
                follow = {'playing': ('media_play', FEATURE_BITS['media_player']['play']),
                          'paused': ('media_pause', FEATURE_BITS['media_player']['pause'])}.get(target)
                if follow and (feats is None or feats & follow[1]):
                    self._wait(entity_id, lambda s: s.get('state') not in ('off', 'standby'), (), window)
                    self._post('media_player', follow[0], {'entity_id': entity_id})
                same = ('on', 'idle') if target in ('on', 'idle') else (target,)
                ok = lambda s: s.get('state') in same
        elif k == 'onoff':
            target = snap['state']
            service = 'turn_on' if target == 'on' else 'turn_off'
            self._post(domain, service, {'entity_id': entity_id})
            ok = lambda s: s.get('state') == target
        elif k == 'volume':
            self._post('media_player', 'volume_set', {'entity_id': entity_id, 'volume_level': round(snap['pct'] / 100.0, 2)})
            ok = lambda s: EXPECT['set_volume'](s, None, snap['pct'])
            window = self.window(entity_id, 'set_volume')
        elif k == 'speed':
            self._post('fan', 'set_percentage', {'entity_id': entity_id, 'percentage': int(snap['value'])})
            ok = lambda s: EXPECT['set_speed'](s, None, snap['value'])
            window = self.window(entity_id, 'set_speed')
        elif k == 'mute':
            self._post('media_player', 'volume_mute', {'entity_id': entity_id, 'is_volume_muted': snap['muted']})
            ok = lambda s: EXPECT['set_mute'](s, None, 1 if snap['muted'] else 0)
            window = self.window(entity_id, 'set_mute')
        elif k == 'mode':
            self._post('climate', 'set_hvac_mode', {'entity_id': entity_id, 'hvac_mode': snap['mode']})
            ok = lambda s: EXPECT['set_mode'](s, None, snap['mode'])
            window = self.window(entity_id, 'set_mode')
        else:
            self._post('climate', 'set_temperature', {'entity_id': entity_id, 'temperature': snap['value']})
            ok = lambda s: EXPECT['set_temperature'](s, None, float(snap['value']))
            window = self.window(entity_id, 'set_temperature')
        after, exact = self._wait(entity_id, ok, (), window)
        # One-shot: the Undo is spent either way; `exact` tells whether the old state came back.
        self._before.pop(entity_id, None)
        return {'entity': entity_id, 'restored': after.get('state'), 'exact': bool(exact)}
