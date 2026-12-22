"""OpenBridge adapter and tile-binding loop for the Elecrow CrowPanel Advance 4.3.

Subclasses WindowsBridge to reuse the v4 reverse-TCP listener, mutual HMAC handshake,
session-MAC envelopes, and fail-closed lifecycle while locking RPC methods down to the
panel allowlist (exec.run and host inspection methods are never reachable)."""
import base64
import re
import threading
import time

from ..adapters.windows_bridge import BridgeUnavailable, CALL_TIMEOUT, WindowsBridge

PANEL_METHODS = (
    'sys.ping',
    'sys.diag',
    'panel.info',
    'panel.set_tiles',
    'panel.set_state',
    'panel.poll',
    'panel.status',
    'panel.confirm',
    'panel.confirm_cancel',
    'panel.set_devices',
    'panel.set_view',
    'panel.set_wifi',
    'audio.tone',
    'audio.level',
    'audio.record',
    'audio.read',
    'wm.probe',
    'wm.passthrough',
)

MAX_TILES = 8
MAX_ID_LEN = 24
MAX_LABEL_LEN = 36
MAX_STATE_LEN = 20
MAX_STATUS_LEN = 64
MAX_TITLE_LEN = 48
MAX_KIND_LEN = 16
MAX_META_LEN = 20
TILE_ID_RE = re.compile(r'\A[a-z0-9_-]{1,24}\Z')
MAX_DEVICES = 24
MAX_CONFIRM_TITLE_LEN = 40
MAX_CONFIRM_TEXT_LEN = 160
MAX_WIFI_SSID_LEN = 32
MAX_WIFI_PASS_LEN = 64
MAX_WIFI_HOST_LEN = 64
DEVICE_STATES = ('online', 'offline', 'busy', 'error', 'unknown', 'on', 'off', 'info')
TILE_STATES = ('on', 'off', 'busy', 'error', 'unknown', 'info')
DECISIONS = ('approve', 'reject', 'timeout', 'cancelled')
AUDIO_LIMITS = {
    'audio.tone': {'freq': (100, 8000), 'ms': (20, 3000), 'volume': (1, 100)},
    'audio.level': {'ms': (100, 3000), 'slot': (0, 1)},
    'audio.record': {'ms': (100, 5000), 'slot': (0, 1)},
    'audio.read': {'offset': (0, 5 * 16000 * 2), 'len': (1, 2048)},
}
AUDIO_READ_CHUNK = 2048
WM_BAUD_RATES = (115200, 460800)
WM_TIMEOUT_MS_RANGE = (100, 5000)
WM_MAX_PAYLOAD_BYTES = 512
WM_MAX_RX_BYTES = 1024


def _validate_tile_id(tile_id):
    if not isinstance(tile_id, str) or not TILE_ID_RE.match(tile_id):
        raise BridgeUnavailable('tile id must match ^[a-z0-9_-]{1,24}$')
    return tile_id


def _validate_label(label):
    if not isinstance(label, str) or not 1 <= len(label) <= MAX_LABEL_LEN or '\x00' in label:
        raise BridgeUnavailable(f'tile label must be 1..{MAX_LABEL_LEN} characters')
    return label


def _validate_state(state):
    if not isinstance(state, str) or len(state) > MAX_STATE_LEN or '\x00' in state:
        raise BridgeUnavailable(f'tile state must be 0..{MAX_STATE_LEN} characters')
    return state


def _validate_status(text):
    if not isinstance(text, str) or len(text) > MAX_STATUS_LEN or '\x00' in text:
        raise BridgeUnavailable(f'status text must be 0..{MAX_STATUS_LEN} characters')
    return text


def _validate_wifi(params):
    if not isinstance(params, dict):
        raise BridgeUnavailable('panel.set_wifi requires a params dict')
    ssid = params.get('ssid')
    if not isinstance(ssid, str) or not 1 <= len(ssid) <= MAX_WIFI_SSID_LEN or '\x00' in ssid or '\n' in ssid or '\r' in ssid:
        raise BridgeUnavailable(f'ssid must be 1..{MAX_WIFI_SSID_LEN} characters')
    clean = {'ssid': ssid}
    if 'password' in params and params['password'] is not None:
        pw = params['password']
        if not isinstance(pw, str) or len(pw) > MAX_WIFI_PASS_LEN or '\x00' in pw:
            raise BridgeUnavailable(f'password must be 0..{MAX_WIFI_PASS_LEN} characters')
        clean['password'] = pw
    if 'host' in params and params['host'] is not None:
        host = params['host']
        if not isinstance(host, str) or not 1 <= len(host) <= MAX_WIFI_HOST_LEN \
                or any(c in host for c in ('\x00', ' ', '\t', '\r', '\n')):
            raise BridgeUnavailable(f'host must be 1..{MAX_WIFI_HOST_LEN} non-whitespace characters')
        clean['host'] = host
    if 'port' in params and params['port'] is not None:
        port = params['port']
        if not isinstance(port, int) or isinstance(port, bool) or not 1 <= port <= 65535:
            raise BridgeUnavailable('port must be an integer 1..65535')
        clean['port'] = port
    return clean


def _validate_title(title):
    if not isinstance(title, str) or len(title) > MAX_TITLE_LEN or '\x00' in title:
        raise BridgeUnavailable(f'panel title must be 0..{MAX_TITLE_LEN} characters')
    return title


def _validate_tiles(tiles):
    if not isinstance(tiles, (list, tuple)) or not 1 <= len(tiles) <= MAX_TILES:
        raise BridgeUnavailable(f'tiles must contain 1..{MAX_TILES} items')
    seen = set()
    normalized = []
    for item in tiles:
        if not isinstance(item, dict):
            raise BridgeUnavailable('each tile must be a dict')
        tid = _validate_tile_id(item.get('id'))
        if tid in seen:
            raise BridgeUnavailable(f'duplicate tile id: {tid}')
        seen.add(tid)
        label = _validate_label(item.get('label'))
        state = _validate_state(item.get('state', ''))
        clean = {'id': tid, 'label': label, 'state': state}
        if 'kind' in item and item.get('kind') is not None:
            clean['kind'] = _validate_text(item.get('kind'), MAX_KIND_LEN, 'tile kind')
        if 'meta' in item and item.get('meta') is not None:
            clean['meta'] = _validate_text(item.get('meta'), MAX_META_LEN, 'tile meta')
        if 'state_class' in item and item.get('state_class') is not None:
            if item.get('state_class') not in TILE_STATES:
                raise BridgeUnavailable(f'tile state_class must be one of {", ".join(TILE_STATES)}')
            clean['state_class'] = item['state_class']
        if 'controllable' in item and item.get('controllable') is not None:
            if not isinstance(item.get('controllable'), bool):
                raise BridgeUnavailable('tile controllable must be a boolean')
            clean['controllable'] = item['controllable']
        normalized.append(clean)
    return normalized


def _validate_text(value, limit, what, allow_empty=True):
    if not isinstance(value, str) or len(value) > limit or '\x00' in value or (not allow_empty and not value):
        raise BridgeUnavailable(f'{what} must be {0 if allow_empty else 1}..{limit} characters')
    return value


def _validate_confirm(params):
    if not isinstance(params, dict):
        raise BridgeUnavailable('panel.confirm requires a params dict')
    timeout_s = params.get('timeout_s', 60)
    if not isinstance(timeout_s, int) or isinstance(timeout_s, bool) or not 5 <= timeout_s <= 300:
        raise BridgeUnavailable('timeout_s must be an integer 5..300')
    return {
        'id': _validate_tile_id(params.get('id')),
        'title': _validate_text(params.get('title', ''), MAX_CONFIRM_TITLE_LEN, 'confirm title'),
        'text': _validate_text(params.get('text', ''), MAX_CONFIRM_TEXT_LEN, 'confirm text'),
        'timeout_s': timeout_s,
    }


def _validate_audio(method, params):
    limits = AUDIO_LIMITS[method]
    params = params or {}
    if not isinstance(params, dict) or set(params) - set(limits):
        raise BridgeUnavailable(f'{method}: allowed params are {", ".join(sorted(limits))}')
    clean = {}
    for key, (lo, hi) in limits.items():
        if key not in params:
            continue
        value = params[key]
        if not isinstance(value, int) or isinstance(value, bool) or not lo <= value <= hi:
            raise BridgeUnavailable(f'{method}: {key} must be an integer {lo}..{hi}')
        clean[key] = value
    return clean


def _validate_wm_probe(params):
    params = {} if params is None else params
    if not isinstance(params, dict) or set(params) - {'baud', 'timeout_ms'}:
        raise BridgeUnavailable('wm.probe: allowed params are baud, timeout_ms')
    clean = {}
    if 'baud' in params and params['baud'] is not None:
        baud = params['baud']
        if not isinstance(baud, int) or isinstance(baud, bool) or baud not in WM_BAUD_RATES:
            raise BridgeUnavailable(f'wm.probe: baud must be one of {WM_BAUD_RATES}')
        clean['baud'] = baud
    if 'timeout_ms' in params and params['timeout_ms'] is not None:
        t_ms = params['timeout_ms']
        lo, hi = WM_TIMEOUT_MS_RANGE
        if not isinstance(t_ms, int) or isinstance(t_ms, bool) or not lo <= t_ms <= hi:
            raise BridgeUnavailable(f'wm.probe: timeout_ms must be an integer {lo}..{hi}')
        clean['timeout_ms'] = t_ms
    return clean


def _validate_wm_passthrough(params):
    if not isinstance(params, dict) or set(params) - {'tx_b64', 'baud', 'timeout_ms', 'max_rx'}:
        raise BridgeUnavailable('wm.passthrough: allowed params are tx_b64, baud, timeout_ms, max_rx')
    tx_b64 = params.get('tx_b64')
    max_b64_len = ((WM_MAX_PAYLOAD_BYTES + 2) // 3) * 4
    if not isinstance(tx_b64, str) or not tx_b64 or len(tx_b64) > max_b64_len:
        raise BridgeUnavailable(f'wm.passthrough: tx_b64 must encode 1..{WM_MAX_PAYLOAD_BYTES} bytes')
    try:
        raw = base64.b64decode(tx_b64, validate=True)
    except ValueError:
        raise BridgeUnavailable('wm.passthrough: invalid base64 in tx_b64') from None
    if not 1 <= len(raw) <= WM_MAX_PAYLOAD_BYTES:
        raise BridgeUnavailable(f'wm.passthrough: payload must be 1..{WM_MAX_PAYLOAD_BYTES} bytes')
    clean = {'tx_b64': tx_b64}
    if 'baud' in params and params['baud'] is not None:
        baud = params['baud']
        if not isinstance(baud, int) or isinstance(baud, bool) or baud not in WM_BAUD_RATES:
            raise BridgeUnavailable(f'wm.passthrough: baud must be one of {WM_BAUD_RATES}')
        clean['baud'] = baud
    if 'timeout_ms' in params and params['timeout_ms'] is not None:
        t_ms = params['timeout_ms']
        lo, hi = WM_TIMEOUT_MS_RANGE
        if not isinstance(t_ms, int) or isinstance(t_ms, bool) or not lo <= t_ms <= hi:
            raise BridgeUnavailable(f'wm.passthrough: timeout_ms must be an integer {lo}..{hi}')
        clean['timeout_ms'] = t_ms
    if 'max_rx' in params and params['max_rx'] is not None:
        max_rx = params['max_rx']
        if not isinstance(max_rx, int) or isinstance(max_rx, bool) or not 1 <= max_rx <= WM_MAX_RX_BYTES:
            raise BridgeUnavailable(f'wm.passthrough: max_rx must be an integer 1..{WM_MAX_RX_BYTES}')
        clean['max_rx'] = max_rx
    return clean


def _validate_devices(devices):
    if not isinstance(devices, (list, tuple)) or len(devices) > MAX_DEVICES:
        raise BridgeUnavailable(f'devices must contain 0..{MAX_DEVICES} items')
    seen = set()
    normalized = []
    for item in devices:
        if not isinstance(item, dict):
            raise BridgeUnavailable('each device must be a dict')
        did = _validate_tile_id(item.get('id'))
        if did in seen:
            raise BridgeUnavailable(f'duplicate device id: {did}')
        seen.add(did)
        state = item.get('state', 'unknown')
        if state not in DEVICE_STATES:
            raise BridgeUnavailable(f'device state must be one of {", ".join(DEVICE_STATES)}')
        clean = {
            'id': did,
            'name': _validate_text(item.get('name'), 36, 'device name', allow_empty=False),
            'kind': _validate_text(item.get('kind', ''), 40, 'device kind'),
            'state': state,
            'detail': _validate_text(item.get('detail', ''), 48, 'device detail'),
        }
        if 'meta' in item and item.get('meta') is not None:
            clean['meta'] = _validate_text(item.get('meta'), 24, 'device meta')
        if 'controllable' in item and item.get('controllable') is not None:
            if not isinstance(item.get('controllable'), bool):
                raise BridgeUnavailable('device controllable must be a boolean')
            clean['controllable'] = item['controllable']
        normalized.append(clean)
    return normalized


class CrowPanel(WindowsBridge):
    """Master-side adapter for a CrowPanel agent over the OpenBridge v4 protocol (v5 sealed when the panel offers it)."""

    # Params stay nested: a tile or confirm `id` must never overwrite the JSON-RPC request id.
    FLATTEN_PARAMS = False

    def __init__(self, psk, bind_ip, port=9876, sock_factory=None, require_sealed=False):
        kwargs = {'port': port, 'require_sealed': require_sealed}
        if sock_factory is not None:
            kwargs['sock_factory'] = sock_factory
        super().__init__(psk, bind_ip, **kwargs)
        self.last_dropped = False
        self._evt_lock = threading.Lock()
        self._backlog = []
        self._decisions = {}

    def run_job(self, *args, **kwargs):
        raise BridgeUnavailable('not available on a panel')

    def call(self, method, params=None, timeout=CALL_TIMEOUT):
        if method not in PANEL_METHODS:
            raise BridgeUnavailable(f'method not allowed: {method}')
        clean_params = params
        if method == 'panel.set_tiles':
            if not isinstance(params, dict):
                raise BridgeUnavailable('panel.set_tiles requires a params dict')
            clean_params = {'tiles': _validate_tiles(params.get('tiles'))}
            if 'title' in params:
                clean_params['title'] = _validate_title(params['title'])
        elif method == 'panel.set_state':
            if not isinstance(params, dict):
                raise BridgeUnavailable('panel.set_state requires a params dict')
            clean_params = {
                'id': _validate_tile_id(params.get('id')),
                'state': _validate_state(params.get('state')),
            }
            if params.get('state_class') is not None:
                if params['state_class'] not in TILE_STATES:
                    raise BridgeUnavailable(f'tile state_class must be one of {", ".join(TILE_STATES)}')
                clean_params['state_class'] = params['state_class']
            if params.get('meta') is not None:
                clean_params['meta'] = _validate_text(params['meta'], MAX_META_LEN, 'tile meta')
        elif method == 'panel.status':
            if not isinstance(params, dict):
                raise BridgeUnavailable('panel.status requires a params dict')
            clean_params = {'text': _validate_status(params.get('text'))}
        elif method == 'panel.confirm':
            clean_params = _validate_confirm(params)
        elif method == 'panel.confirm_cancel':
            if not isinstance(params, dict):
                raise BridgeUnavailable('panel.confirm_cancel requires a params dict')
            clean_params = {'id': _validate_tile_id(params.get('id'))}
        elif method == 'panel.set_devices':
            if not isinstance(params, dict):
                raise BridgeUnavailable('panel.set_devices requires a params dict')
            clean_params = {'devices': _validate_devices(params.get('devices'))}
            if params.get('title') is not None:
                clean_params['title'] = _validate_text(params['title'], MAX_CONFIRM_TITLE_LEN, 'devices title')
        elif method in AUDIO_LIMITS:
            clean_params = _validate_audio(method, params)
        elif method == 'panel.set_view':
            if not isinstance(params, dict) or params.get('view') not in ('tiles', 'devices'):
                raise BridgeUnavailable('view must be tiles or devices')
            clean_params = {'view': params['view']}
        elif method == 'panel.set_wifi':
            clean_params = _validate_wifi(params)
        elif method == 'wm.probe':
            clean_params = _validate_wm_probe(params)
        elif method == 'wm.passthrough':
            clean_params = _validate_wm_passthrough(params)
        return self._send(method, clean_params, timeout)

    def info(self):
        return self.call('panel.info')

    def set_tiles(self, title, tiles):
        return self.call('panel.set_tiles', {
            'title': _validate_title(title),
            'tiles': _validate_tiles(tiles),
        })

    def set_state(self, tile_id, state, state_class=None, meta=None):
        params = {
            'id': _validate_tile_id(tile_id),
            'state': _validate_state(state),
        }
        if state_class is not None:
            params['state_class'] = state_class
        if meta is not None:
            params['meta'] = meta
        return self.call('panel.set_state', params)

    def _drain(self):
        """Fetch queued panel events once; keep tap events for poll() and decisions for confirm()."""
        res = self.call('panel.poll')
        dropped = bool(res.get('dropped', False))
        raw_events = res.get('events')
        with self._evt_lock:
            if dropped:
                self.last_dropped = True
            if not isinstance(raw_events, list):
                return
            for ev in raw_events:
                if not (isinstance(ev, dict) and 'id' in ev and 'seq' in ev and 'ms' in ev):
                    continue
                decision = ev.get('decision')
                if decision is not None:
                    if decision in DECISIONS:
                        self._decisions[ev['id']] = decision
                    continue
                clean = {'id': ev['id'], 'seq': ev['seq'], 'ms': ev['ms']}
                if ev.get('device') is True:
                    clean['device'] = True
                self._backlog.append(clean)

    def poll(self):
        """Tile taps (and device-row taps, marked "device": True) since the last call."""
        with self._evt_lock:
            self.last_dropped = False
        self._drain()
        with self._evt_lock:
            events, self._backlog = self._backlog, []
        return events

    def confirm(self, confirm_id, title, text, timeout_s=60, poll_s=0.25):
        """Ask the person at the panel to approve. Returns 'approve', 'reject', 'timeout' or 'cancelled'.

        Fail-closed: only a real tap on Approve returns 'approve'. A busy panel raises; if the panel does not
        answer within timeout_s plus a margin, the request is cancelled and 'timeout' is returned. A lost link
        raises BridgeUnavailable, which callers must treat as "not approved"."""
        params = _validate_confirm({'id': confirm_id, 'title': title, 'text': text, 'timeout_s': timeout_s})
        with self._evt_lock:
            self._decisions.pop(params['id'], None)
        res = self.call('panel.confirm', params)
        if not res.get('ok'):
            raise BridgeUnavailable(f"panel busy with confirmation {str(res.get('pending', ''))[:24]}")
        deadline = time.monotonic() + params['timeout_s'] + 5
        while True:
            self._drain()
            with self._evt_lock:
                decision = self._decisions.pop(params['id'], None)
            if decision is not None:
                return decision
            if time.monotonic() >= deadline:
                try:
                    self.call('panel.confirm_cancel', {'id': params['id']})
                except BridgeUnavailable:
                    pass
                return 'timeout'
            time.sleep(poll_s)

    def approve(self, confirm_id, title, text, timeout_s=60):
        """True only if the person tapped Approve; False on reject, timeout, cancel or any link error."""
        try:
            return self.confirm(confirm_id, title, text, timeout_s=timeout_s) == 'approve'
        except BridgeUnavailable:
            return False

    def set_devices(self, devices, title=None):
        params = {'devices': _validate_devices(devices)}
        if title is not None:
            params['title'] = title
        return self.call('panel.set_devices', params)

    def set_view(self, view):
        return self.call('panel.set_view', {'view': view})

    def set_wifi(self, ssid, password=None, host=None, port=None):
        """Provision Wi-Fi STA + OpenBridge master endpoint in panel NVS (password never logged/echoed)."""
        params = {'ssid': ssid}
        if password is not None:
            params['password'] = password
        if host is not None:
            params['host'] = host
        if port is not None:
            params['port'] = port
        return self.call('panel.set_wifi', params)

    def _require_audio(self):
        info = self.info()
        features = info.get('features') if isinstance(info, dict) else None
        feature_set = set(features) if isinstance(features, (list, tuple, set)) else set()
        if (isinstance(info, dict) and info.get('wm')) or 'wm' in feature_set:
            raise BridgeUnavailable('audio unavailable while wireless module (wm, S1=0/S0=1) is active')
        if 'audio' not in feature_set:
            raise BridgeUnavailable('audio feature not available on this panel')

    def wm_probe(self, baud=460800, timeout_ms=1000):
        """Probe the ESP32-H2 wireless module over the shared UART (DIS01943A v1.1, S1=0, S0=1)."""
        params = _validate_wm_probe({'baud': baud, 'timeout_ms': timeout_ms})
        return self.call('wm.probe', params, timeout=params['timeout_ms'] / 1000 + 5)

    def wm_passthrough(self, payload, baud=460800, timeout_ms=1000, max_rx=None):
        """Send a bounded payload to the ESP32-H2 wireless module and return its response."""
        if isinstance(payload, (bytes, bytearray)):
            raw = bytes(payload)
        elif isinstance(payload, str):
            raw = payload.encode('utf-8')
        else:
            raise BridgeUnavailable('wm.passthrough: payload must be bytes or str')
        if not 1 <= len(raw) <= WM_MAX_PAYLOAD_BYTES:
            raise BridgeUnavailable(f'wm.passthrough: payload must be 1..{WM_MAX_PAYLOAD_BYTES} bytes')
        raw_params = {
            'tx_b64': base64.b64encode(raw).decode('ascii'),
            'baud': baud,
            'timeout_ms': timeout_ms,
        }
        if max_rx is not None:
            raw_params['max_rx'] = max_rx
        params = _validate_wm_passthrough(raw_params)
        return self.call('wm.passthrough', params, timeout=params['timeout_ms'] / 1000 + 5)

    def tone(self, freq=1000, ms=300, volume=50):
        params = _validate_audio('audio.tone', {'freq': freq, 'ms': ms, 'volume': volume})
        self._require_audio()
        return self.call('audio.tone', params, timeout=params['ms'] / 1000 + 10)

    def mic_level(self, ms=1000):
        params = _validate_audio('audio.level', {'ms': ms})
        self._require_audio()
        return self.call('audio.level', params, timeout=params['ms'] / 1000 + 10)

    def record(self, ms=2000):
        """Record ms of 16 kHz mono s16le audio on the panel microphone and return the raw PCM bytes."""
        params = _validate_audio('audio.record', {'ms': ms})
        self._require_audio()
        res = self.call('audio.record', params, timeout=params['ms'] / 1000 + 10)
        if not res.get('ok'):
            raise BridgeUnavailable(f"audio.record failed: {str(res.get('error', ''))[:60]}")
        total = res.get('bytes')
        if not isinstance(total, int) or total < 0 or total > AUDIO_LIMITS['audio.read']['offset'][1]:
            raise BridgeUnavailable('audio.record: bad size')
        pcm = bytearray()
        while len(pcm) < total:
            chunk = self.call('audio.read', {'offset': len(pcm), 'len': min(AUDIO_READ_CHUNK, total - len(pcm))})
            try:
                data = base64.b64decode(chunk.get('b64', ''), validate=True)
            except ValueError:
                raise BridgeUnavailable('audio.read: bad base64') from None
            if chunk.get('offset') != len(pcm) or not data:
                raise BridgeUnavailable('audio.read: unexpected chunk')
            pcm += data
        return bytes(pcm[:total])

    def status(self, text):
        return self.call('panel.status', {'text': _validate_status(text)})


class PanelLoop:
    """Binds CrowPanel tiles to Python state getters and tap handlers."""

    def __init__(self, panel, title, bindings, refresh_s=5.0, device_handler=None):
        if device_handler is not None and not callable(device_handler):
            raise BridgeUnavailable('device_handler must be callable or None')
        self.device_handler = device_handler
        _validate_title(title)
        if not isinstance(bindings, (list, tuple)) or not 1 <= len(bindings) <= MAX_TILES:
            raise BridgeUnavailable(f'bindings must contain 1..{MAX_TILES} items')
        seen = set()
        validated = []
        for item in bindings:
            if not isinstance(item, dict):
                raise BridgeUnavailable('each binding must be a dict')
            tid = _validate_tile_id(item.get('id'))
            if tid in seen:
                raise BridgeUnavailable(f'duplicate tile id: {tid}')
            seen.add(tid)
            label = _validate_label(item.get('label'))
            get_state = item.get('get_state')
            on_tap = item.get('on_tap')
            if not callable(get_state) or not callable(on_tap):
                raise BridgeUnavailable(f'binding {tid} requires callable get_state and on_tap')
            entry = {
                'id': tid,
                'label': label,
                'get_state': get_state,
                'on_tap': on_tap,
            }
            for field in ('kind', 'meta', 'controllable', 'get_state_class'):
                if item.get(field) is not None:
                    entry[field] = item[field]
            validated.append(entry)
        self.panel = panel
        self.title = title
        self.refresh_s = float(refresh_s)
        self.last_error = None
        self._bindings = validated
        self._by_id = {b['id']: b for b in validated}
        self._pushed = False

    @staticmethod
    def _coerce_state(value):
        if value is None:
            return ''
        return str(value).replace('\x00', '')[:MAX_STATE_LEN]

    @staticmethod
    def _format_error(tile_id, exc):
        raw = str(exc).strip()
        detail = raw.splitlines()[0] if raw else type(exc).__name__
        return f'{tile_id}: {detail}'.replace('\x00', '')[:MAX_STATUS_LEN]

    def _read_binding_state(self, binding):
        try:
            return self._coerce_state(binding['get_state']()), None
        except Exception as exc:
            return 'error', exc

    def _binding_state_class(self, binding):
        getter = binding.get('get_state_class')
        if not callable(getter):
            return None
        try:
            cls = getter()
        except Exception:
            return None
        return cls if cls in TILE_STATES else None

    def push(self):
        tiles = []
        for binding in self._bindings:
            state, _ = self._read_binding_state(binding)
            tile = {
                'id': binding['id'],
                'label': binding['label'],
                'state': state,
            }
            for field in ('kind', 'meta', 'controllable'):
                if binding.get(field) is not None:
                    tile[field] = binding[field]
            cls = self._binding_state_class(binding)
            if cls is not None:
                tile['state_class'] = cls
            tiles.append(tile)
        res = self.panel.set_tiles(self.title, tiles)
        self._pushed = True
        return res

    def _send_state(self, binding, state):
        cls = self._binding_state_class(binding)
        try:
            if cls is not None:
                return self.panel.set_state(binding['id'], state, state_class=cls)
            return self.panel.set_state(binding['id'], state)
        except TypeError:
            return self.panel.set_state(binding['id'], state)

    def _refresh_states(self):
        for binding in self._bindings:
            state, exc = self._read_binding_state(binding)
            self._send_state(binding, state)
            if exc is not None:
                self.panel.status(self._format_error(binding['id'], exc))

    def step(self):
        events = self.panel.poll()
        handled = []
        for ev in events:
            if not isinstance(ev, dict):
                continue
            if ev.get('device'):
                if self.device_handler is not None and ev.get('id'):
                    handled.append(ev['id'])
                    try:
                        self.device_handler(ev['id'])
                    except Exception as exc:
                        try:
                            self.panel.status(self._format_error(ev['id'], exc))
                        except Exception:
                            pass
                continue
            tid = ev.get('id')
            binding = self._by_id.get(tid)
            if binding is None:
                continue
            handled.append(tid)
            try:
                returned = binding['on_tap']()
            except Exception as exc:
                self.panel.set_state(tid, 'error', state_class='error')
                self.panel.status(self._format_error(tid, exc))
                continue
            if returned is not None:
                self.panel.set_state(tid, self._coerce_state(returned), state_class=self._binding_state_class(binding))
            else:
                state, exc = self._read_binding_state(binding)
                self.panel.set_state(tid, state, state_class=self._binding_state_class(binding))
                if exc is not None:
                    self.panel.status(self._format_error(tid, exc))
        return handled

    def run(self, stop_event, period_s=0.25):
        self.last_error = None
        last_refresh = time.monotonic()
        try:
            if not self._pushed:
                self.push()
                last_refresh = time.monotonic()
            while not stop_event.is_set():
                self.step()
                now = time.monotonic()
                if now - last_refresh >= self.refresh_s:
                    self._refresh_states()
                    last_refresh = now
                if stop_event.wait(period_s):
                    break
        except BridgeUnavailable as exc:
            self.last_error = str(exc)


def approve_workflow_step(panel, workflow_id, step_id, router, store, title, text, timeout_s=60):
    """Ask the CrowPanel to approve a workflow step waiting for approval, then record the answer.

    Approve -> workflows.approve(allow=True); Reject or the on-screen timeout -> allow=False (the step is
    denied, as the panel shows "Auto-reject"). If the panel cannot be reached, or the request is cancelled,
    nothing is recorded and the step stays waiting for another approver. Returns the decision string."""
    from ..runtime import workflows
    confirm_id = re.sub(r'[^a-z0-9_-]', '-', f'wf-{step_id}'.lower())[:MAX_ID_LEN]
    decision = panel.confirm(confirm_id, title, text, timeout_s=timeout_s)
    if decision in ('approve', 'reject', 'timeout'):
        workflows.approve(workflow_id, step_id, decision == 'approve', router, store, actor='crowpanel')
    return decision
