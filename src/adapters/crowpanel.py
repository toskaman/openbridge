"""OpenBridge adapter and tile-binding loop for the Elecrow CrowPanel Advance 4.3.

Subclasses WindowsBridge to reuse the v4 reverse-TCP listener, mutual HMAC handshake,
session-MAC envelopes, and fail-closed lifecycle while locking RPC methods down to the
panel allowlist (exec.run and host inspection methods are never reachable)."""
import base64
import hashlib
import hmac
import json
import re
import threading
import time

from src.adapters.windows_bridge import BridgeUnavailable, CALL_TIMEOUT, WindowsBridge, frame

PANEL_METHODS = (
    'sys.ping',
    'sys.diag',
    'panel.info',
    'panel.set_tiles',
    'panel.set_state',
    'panel.poll',
    'panel.status',
)

MAX_TILES = 8
MAX_ID_LEN = 24
MAX_LABEL_LEN = 24
MAX_STATE_LEN = 16
MAX_STATUS_LEN = 64
MAX_TITLE_LEN = 64
TILE_ID_RE = re.compile(r'\A[a-z0-9_-]{1,24}\Z')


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
        normalized.append({'id': tid, 'label': label, 'state': state})
    return normalized


class CrowPanel(WindowsBridge):
    """Master-side adapter for a CrowPanel agent over the OpenBridge v4 protocol."""

    def __init__(self, psk, bind_ip, port=9876, sock_factory=None):
        if sock_factory is None:
            super().__init__(psk, bind_ip, port=port)
        else:
            super().__init__(psk, bind_ip, port=port, sock_factory=sock_factory)
        self.last_dropped = False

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
        elif method == 'panel.status':
            if not isinstance(params, dict):
                raise BridgeUnavailable('panel.status requires a params dict')
            clean_params = {'text': _validate_status(params.get('text'))}
        return self._send(method, clean_params, timeout)

    def _send(self, method, params, timeout):
        """Send a v4 session-MAC JSON-RPC request without flattening params into the envelope.

        WindowsBridge._send() merges params into the top-level request dict, which causes
        panel.set_state's `id` parameter (tile ID) to overwrite the JSON-RPC request `id`
        and break response correlation."""
        conn = self._conn
        sesskey = self._sesskey
        if conn is None or self.hello is None or sesskey is None:
            raise BridgeUnavailable('no authenticated agent connected')
        with self._lock:
            rid = self._next
            self._next += 1
            ev = {'event': threading.Event()}
            self._pending[rid] = ev
        req = {'jsonrpc': '2.0', 'id': rid, 'method': method}
        if params:
            req['params'] = params
        inner = json.dumps(req, separators=(',', ':')).encode()
        body_b64 = base64.b64encode(inner).decode('ascii')
        env = {
            'v': 4,
            'body_b64': body_b64,
            'mac': hmac.new(sesskey, body_b64.encode('ascii'), hashlib.sha256).hexdigest(),
        }
        try:
            with self._send_lock:
                conn.sendall(frame(env))
            if not ev['event'].wait(timeout):
                raise BridgeUnavailable(f'{method}: no answer in {timeout:.0f}s')
        except OSError:
            self._drop(conn)
            raise BridgeUnavailable('agent link lost') from None
        finally:
            self._pending.pop(rid, None)
        if 'error' in ev and 'reply' not in ev:
            raise BridgeUnavailable(ev['error'])
        reply = ev['reply']
        if 'error' in reply:
            raise BridgeUnavailable(
                f"{method}: agent error {str(reply['error'].get('message', ''))[:80]}"
            )
        return reply.get('result') or {}

    def info(self):
        return self.call('panel.info')

    def set_tiles(self, title, tiles):
        return self.call('panel.set_tiles', {
            'title': _validate_title(title),
            'tiles': _validate_tiles(tiles),
        })

    def set_state(self, tile_id, state):
        return self.call('panel.set_state', {
            'id': _validate_tile_id(tile_id),
            'state': _validate_state(state),
        })

    def poll(self):
        res = self.call('panel.poll')
        self.last_dropped = bool(res.get('dropped', False))
        raw_events = res.get('events')
        if not isinstance(raw_events, list):
            return []
        events = []
        for ev in raw_events:
            if isinstance(ev, dict) and 'id' in ev and 'seq' in ev and 'ms' in ev:
                events.append({'id': ev['id'], 'seq': ev['seq'], 'ms': ev['ms']})
        return events

    def status(self, text):
        return self.call('panel.status', {'text': _validate_status(text)})


class PanelLoop:
    """Binds CrowPanel tiles to Python state getters and tap handlers."""

    def __init__(self, panel, title, bindings, refresh_s=5.0):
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
            validated.append({
                'id': tid,
                'label': label,
                'get_state': get_state,
                'on_tap': on_tap,
            })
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

    def push(self):
        tiles = []
        for binding in self._bindings:
            state, _ = self._read_binding_state(binding)
            tiles.append({
                'id': binding['id'],
                'label': binding['label'],
                'state': state,
            })
        res = self.panel.set_tiles(self.title, tiles)
        self._pushed = True
        return res

    def _refresh_states(self):
        for binding in self._bindings:
            state, exc = self._read_binding_state(binding)
            self.panel.set_state(binding['id'], state)
            if exc is not None:
                self.panel.status(self._format_error(binding['id'], exc))

    def step(self):
        events = self.panel.poll()
        handled = []
        for ev in events:
            tid = ev.get('id') if isinstance(ev, dict) else None
            binding = self._by_id.get(tid)
            if binding is None:
                continue
            handled.append(tid)
            try:
                returned = binding['on_tap']()
            except Exception as exc:
                self.panel.set_state(tid, 'error')
                self.panel.status(self._format_error(tid, exc))
                continue
            if returned is not None:
                self.panel.set_state(tid, self._coerce_state(returned))
            else:
                state, exc = self._read_binding_state(binding)
                self.panel.set_state(tid, state)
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
