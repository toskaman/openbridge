"""Pure-Python CrowPanel Advance 4.3 emulator speaking the OpenBridge v4 wire protocol.

Dials an OpenBridge master over reverse TCP, performs the mutual HMAC-SHA256 handshake
(agent.hello -> auth.challenge -> auth.response -> auth.confirm), exchanges v4
session-MAC JSON-RPC envelopes, and implements the panel.* handlers in memory with the
same 32-event ring buffer and JSON payload shapes as the ESP32 firmware."""
import base64
import collections
import hashlib
import hmac
import json
import re
import secrets
import socket
import struct
import threading
import time

from src.adapters.windows_bridge import MAX_FRAME, _is_hex, frame

EMULATOR_MODEL = 'CrowPanel Advance 4.3 (emulator)'
EMULATOR_FW = 'ob-crowpanel-0.1-emulator'
PROTOCOL_VERSION = '4.0'
PANEL_WIDTH = 800
PANEL_HEIGHT = 480
PANEL_MAX_TILES = 8
PANEL_EVT_CAP = 32
PANEL_ID_MAX = 24
PANEL_LABEL_MAX = 24
PANEL_STATE_MAX = 16
PANEL_STATUS_MAX = 64
PANEL_TITLE_MAX = 64
TILE_ID_RE = re.compile(r'\A[a-z0-9_-]{1,24}\Z')


class PanelEmulator:
    """In-memory CrowPanel agent emulator for hardware-free OpenBridge testing."""

    def __init__(self, host, port, psk, agent_id='CROWPANEL-EMU', connect_timeout=5.0):
        self.host = host
        self.port = port
        self._psk = psk
        self.agent_id = agent_id
        self._connect_timeout = connect_timeout

        self._lock = threading.Lock()
        self._tiles = {}
        self._title = 'OpenBridge'
        self._status_text = ''
        self._events = collections.deque()
        self._dropped = False
        self._seq = 0
        self._started_at = time.monotonic()

        self._stop = threading.Event()
        self._sock = None
        self._thread = None
        self.last_error = None

    @property
    def tiles(self):
        with self._lock:
            return {tid: dict(tile) for tid, tile in self._tiles.items()}

    @property
    def title(self):
        with self._lock:
            return self._title

    @property
    def status_text(self):
        with self._lock:
            return self._status_text

    def start(self):
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        return self

    def close(self):
        self._stop.set()
        sock = self._sock
        if sock is not None:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                sock.close()
            except OSError:
                pass
        if self._thread is not None and self._thread is not threading.current_thread():
            self._thread.join(timeout=2.0)

    def tap(self, tile_id):
        with self._lock:
            self._seq += 1
            ev = {
                'id': str(tile_id),
                'seq': self._seq,
                'ms': int((time.monotonic() - self._started_at) * 1000),
            }
            if len(self._events) >= PANEL_EVT_CAP:
                self._events.popleft()
                self._dropped = True
            self._events.append(ev)
            return dict(ev)

    # ---------- wire framing & v4 protocol ----------
    def _recv_exact(self, sock, n, allow_idle_timeout=False):
        buf = b''
        while len(buf) < n:
            if self._stop.is_set():
                raise ConnectionError('stopped')
            try:
                chunk = sock.recv(n - len(buf))
            except (socket.timeout, TimeoutError):
                if allow_idle_timeout and not buf:
                    continue
                raise
            if not chunk:
                raise ConnectionError('closed')
            buf += chunk
        return buf

    def _read_frame(self, sock, allow_idle_timeout=False):
        (n,) = struct.unpack('!I', self._recv_exact(sock, 4, allow_idle_timeout=allow_idle_timeout))
        if n > MAX_FRAME:
            raise ValueError('frame too large')
        msg = json.loads(self._recv_exact(sock, n, allow_idle_timeout=False))
        if not isinstance(msg, dict):
            raise ValueError('bad frame')
        return msg

    def _handshake(self, sock):
        sock.settimeout(10.0)
        agent_nonce = secrets.token_hex(16)
        sock.sendall(frame({
            'jsonrpc': '2.0',
            'method': 'agent.hello',
            'params': {
                'agent_id': self.agent_id,
                'agent_nonce': agent_nonce,
                'version': PROTOCOL_VERSION,
                'arch': 'emu',
            },
        }))

        chal = self._read_frame(sock)
        cp = chal.get('params') if chal.get('method') == 'auth.challenge' else None
        master_nonce = cp.get('master_nonce') if isinstance(cp, dict) else None
        if not isinstance(cp, dict) or cp.get('agent_id') != self.agent_id or not _is_hex(master_nonce, 32):
            raise ValueError('bad auth.challenge')

        resp_hmac = hmac.new(
            self._psk.encode(),
            (agent_nonce + master_nonce + self.agent_id).encode(),
            hashlib.sha256,
        ).hexdigest()
        sock.sendall(frame({
            'jsonrpc': '2.0',
            'method': 'auth.response',
            'params': {
                'agent_id': self.agent_id,
                'hmac': resp_hmac,
            },
        }))

        conf = self._read_frame(sock)
        cfp = conf.get('params') if conf.get('method') == 'auth.confirm' else None
        peer_hmac = cfp.get('hmac') if isinstance(cfp, dict) else None
        expect_confirm = hmac.new(
            self._psk.encode(),
            (master_nonce + agent_nonce + self.agent_id).encode(),
            hashlib.sha256,
        ).hexdigest()
        if not isinstance(cfp, dict) or not _is_hex(peer_hmac, 64) \
                or not hmac.compare_digest(peer_hmac, expect_confirm):
            raise ValueError('master failed authentication')

        return hashlib.sha256(
            self._psk.encode() + agent_nonce.encode() + master_nonce.encode()
        ).digest()

    def _send_envelope(self, sock, sesskey, payload):
        inner = json.dumps(payload, separators=(',', ':')).encode()
        body_b64 = base64.b64encode(inner).decode('ascii')
        env = {
            'v': 4,
            'body_b64': body_b64,
            'mac': hmac.new(sesskey, body_b64.encode('ascii'), hashlib.sha256).hexdigest(),
        }
        sock.sendall(frame(env))

    def _run(self):
        sock = None
        try:
            sock = socket.create_connection((self.host, self.port), timeout=self._connect_timeout)
            self._sock = sock
            sesskey = self._handshake(sock)
            sock.settimeout(0.2)
            while not self._stop.is_set():
                env = self._read_frame(sock, allow_idle_timeout=True)
                body_b64, mac = env.get('body_b64'), env.get('mac')
                if env.get('v') != 4 or not isinstance(body_b64, str) or not _is_hex(mac, 64) \
                        or not hmac.compare_digest(
                            hmac.new(sesskey, body_b64.encode('ascii'), hashlib.sha256).hexdigest(),
                            mac,
                        ):
                    raise ValueError('bad session MAC')
                try:
                    msg = json.loads(base64.b64decode(body_b64, validate=True).decode('utf-8'))
                except (ValueError, UnicodeDecodeError):
                    raise ValueError('bad envelope body')
                if not isinstance(msg, dict):
                    raise ValueError('bad frame')
                reply = self._dispatch(msg)
                self._send_envelope(sock, sesskey, reply)
        except (OSError, ValueError, ConnectionError, struct.error) as exc:
            if not self._stop.is_set():
                self.last_error = f'{type(exc).__name__}: {str(exc)[:80]}'
        finally:
            if sock is not None:
                try:
                    sock.close()
                except OSError:
                    pass
            if self._sock is sock:
                self._sock = None

    # ---------- RPC handlers ----------
    def _dispatch(self, msg):
        rid = msg.get('id')
        method = msg.get('method')
        params = msg.get('params') if isinstance(msg.get('params'), dict) else {}
        try:
            if method == 'sys.ping':
                result = {'ok': True, 'emulator': True}
            elif method == 'sys.diag':
                with self._lock:
                    result = {
                        'agent_id': self.agent_id,
                        'emulator': True,
                        'uptime_ms': int((time.monotonic() - self._started_at) * 1000),
                        'tiles': len(self._tiles),
                        'queued_events': len(self._events),
                    }
            elif method == 'panel.info':
                result = self._handle_panel_info()
            elif method == 'panel.set_tiles':
                result = self._handle_panel_set_tiles(params)
            elif method == 'panel.set_state':
                result = self._handle_panel_set_state(params)
            elif method == 'panel.poll':
                result = self._handle_panel_poll()
            elif method == 'panel.status':
                result = self._handle_panel_status(params)
            else:
                return {
                    'jsonrpc': '2.0',
                    'id': rid,
                    'error': {'code': -32601, 'message': f'unknown method: {method}'},
                }
            return {'jsonrpc': '2.0', 'id': rid, 'result': result}
        except ValueError as exc:
            return {
                'jsonrpc': '2.0',
                'id': rid,
                'error': {'code': -32602, 'message': str(exc)},
            }

    def _handle_panel_info(self):
        return {
            'model': EMULATOR_MODEL,
            'width': PANEL_WIDTH,
            'height': PANEL_HEIGHT,
            'touch': True,
            'max_tiles': PANEL_MAX_TILES,
            'fw': EMULATOR_FW,
            'emulator': True,
        }

    def _handle_panel_set_tiles(self, params):
        has_title = 'title' in params
        new_title = None
        if has_title:
            tv = params.get('title')
            if not isinstance(tv, str) or len(tv) > PANEL_TITLE_MAX or '\x00' in tv:
                raise ValueError('invalid title')
            new_title = tv if tv else 'OpenBridge'

        raw_tiles = params.get('tiles')
        if not isinstance(raw_tiles, list) or not 1 <= len(raw_tiles) <= PANEL_MAX_TILES:
            raise ValueError('invalid tiles')

        parsed = {}
        for item in raw_tiles:
            if not isinstance(item, dict):
                raise ValueError('invalid tile object')
            tid = item.get('id')
            if not isinstance(tid, str) or not TILE_ID_RE.match(tid) or tid in parsed:
                raise ValueError('invalid or duplicate tile id')
            lbl = item.get('label')
            if not isinstance(lbl, str) or not 1 <= len(lbl) <= PANEL_LABEL_MAX or '\x00' in lbl:
                raise ValueError('invalid tile label')
            st = item.get('state', '')
            if not isinstance(st, str) or len(st) > PANEL_STATE_MAX or '\x00' in st:
                raise ValueError('invalid tile state')
            parsed[tid] = {'id': tid, 'label': lbl, 'state': st}

        with self._lock:
            if has_title:
                self._title = new_title
            self._tiles = parsed
        return {'ok': True, 'tiles': len(parsed)}

    def _handle_panel_set_state(self, params):
        tid = params.get('id')
        if not isinstance(tid, str) or not TILE_ID_RE.match(tid):
            raise ValueError('invalid tile id')
        st = params.get('state')
        if not isinstance(st, str) or len(st) > PANEL_STATE_MAX or '\x00' in st:
            raise ValueError('invalid tile state')

        with self._lock:
            if tid not in self._tiles:
                raise ValueError('unknown tile id')
            self._tiles[tid]['state'] = st
        return {'ok': True}

    def _handle_panel_poll(self):
        with self._lock:
            events = [dict(ev) for ev in self._events]
            dropped = self._dropped
            self._events.clear()
            self._dropped = False
        result = {'events': events}
        if dropped:
            result['dropped'] = True
        return result

    def _handle_panel_status(self, params):
        text = params.get('text')
        if not isinstance(text, str) or len(text) > PANEL_STATUS_MAX or '\x00' in text:
            raise ValueError('invalid status text')
        with self._lock:
            self._status_text = text
        return {'ok': True}
