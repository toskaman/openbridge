"""Pure-Python CrowPanel Advance 4.3 emulator speaking the OpenBridge v4 wire protocol.

Dials an OpenBridge master over reverse TCP, performs the mutual HMAC-SHA256 handshake
(agent.hello -> auth.challenge -> auth.response -> auth.confirm), exchanges v4
session-MAC JSON-RPC envelopes, and implements the panel.* handlers in memory with the
same 32-event ring buffer and JSON payload shapes as the ESP32 firmware."""
import base64
import math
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
from src.fabric import sealed

EMULATOR_MODEL = 'CrowPanel Advance 4.3 (emulator)'
EMULATOR_FW = 'ob-crowpanel-0.2-emulator'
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
PANEL_MAX_DEVICES = 12
PANEL_CONFIRM_TITLE_MAX = 40
PANEL_CONFIRM_TEXT_MAX = 160
DEVICE_STATES = ('online', 'offline', 'busy', 'error', 'unknown')


class PanelEmulator:
    """In-memory CrowPanel agent emulator for hardware-free OpenBridge testing."""

    def __init__(self, host, port, psk, agent_id='CROWPANEL-EMU', connect_timeout=5.0, sealed_v5=False):
        self.sealed_v5 = bool(sealed_v5)
        self.channel = None
        self._sess = None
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
        self._devices = []
        self._view = 'tiles'
        self._wifi = {'ssid': '', 'password': '', 'host': '', 'port': 9876}
        self._confirm = None  # {'id', 'title', 'text', 'deadline'}
        self.tones = []          # (freq, ms, volume) played, for tests
        self.mic_signal = None   # callable(t_seconds) -> sample in -1..1, None = silence
        self._recording = b''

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

    @property
    def devices(self):
        with self._lock:
            return [dict(d) for d in self._devices]

    @property
    def view(self):
        with self._lock:
            return self._view

    @property
    def pending_confirm(self):
        with self._lock:
            self._expire_confirm_locked()
            return dict(self._confirm) if self._confirm else None

    def _push_event_locked(self, ev_id, **extra):
        self._seq += 1
        ev = {
            'id': str(ev_id),
            'seq': self._seq,
            'ms': int((time.monotonic() - self._started_at) * 1000),
        }
        ev.update(extra)
        if len(self._events) >= PANEL_EVT_CAP:
            self._events.popleft()
            self._dropped = True
        self._events.append(ev)
        return dict(ev)

    def tap(self, tile_id):
        with self._lock:
            return self._push_event_locked(tile_id)

    def tap_device(self, device_id):
        with self._lock:
            return self._push_event_locked(device_id, device=True)

    def press(self, button):
        """Simulate a tap on the confirmation dialog: 'approve' or 'reject'."""
        if button not in ('approve', 'reject'):
            raise ValueError('button must be approve or reject')
        with self._lock:
            self._expire_confirm_locked()
            if self._confirm is None:
                return None
            cid = self._confirm['id']
            self._confirm = None
            return self._push_event_locked(cid, decision=button)

    def _expire_confirm_locked(self):
        if self._confirm is not None and time.monotonic() >= self._confirm['deadline']:
            cid = self._confirm['id']
            self._confirm = None
            self._push_event_locked(cid, decision='timeout')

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
                **({'sealed': 'v5'} if self.sealed_v5 else {}),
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

        if self.sealed_v5 and cfp.get('channel') == 'sealed':
            psk32 = sealed.psk_from_token(self._psk)
            aid = self.agent_id.encode('ascii')
            state, msg1 = sealed.hello_a(psk32)
            sock.sendall(frame({'jsonrpc': '2.0', 'method': 'sealed.hello', 'params': {'m': msg1.hex()}}))
            ans = self._read_frame(sock)
            ap = ans.get('params') if ans.get('method') == 'sealed.answer' else None
            m2 = ap.get('m') if isinstance(ap, dict) else None
            if not _is_hex(m2, 160):
                raise ValueError('bad sealed.answer')
            self._sess, msg3 = sealed.finish_a(psk32, aid, state, bytes.fromhex(m2))
            sock.sendall(frame({'jsonrpc': '2.0', 'method': 'sealed.finish', 'params': {'m': msg3.hex()}}))
            self.channel = 'sealed'
            return None
        self.channel = 'plain'
        return hashlib.sha256(
            self._psk.encode() + agent_nonce.encode() + master_nonce.encode()
        ).digest()

    def _send_envelope(self, sock, sesskey, payload):
        inner = json.dumps(payload, separators=(',', ':')).encode()
        if self._sess is not None:
            record = self._sess.seal(inner)
            sock.sendall(struct.pack('!I', len(record)) + record)
            return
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
                if self._sess is not None:
                    (n,) = struct.unpack('!I', self._recv_exact(sock, 4, allow_idle_timeout=True))
                    if not 24 <= n <= MAX_FRAME:
                        raise ValueError('bad sealed record length')
                    try:
                        plain = self._sess.open(self._recv_exact(sock, n))
                        msg = json.loads(plain.decode('utf-8'))
                    except (sealed.SealedError, UnicodeDecodeError):
                        raise ValueError('bad sealed record')
                    if not isinstance(msg, dict):
                        raise ValueError('bad frame')
                    self._send_envelope(sock, None, self._dispatch(msg))
                    continue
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
            elif method == 'panel.confirm':
                result = self._handle_panel_confirm(params)
            elif method == 'panel.confirm_cancel':
                result = self._handle_panel_confirm_cancel(params)
            elif method == 'panel.set_devices':
                result = self._handle_panel_set_devices(params)
            elif method == 'panel.set_view':
                result = self._handle_panel_set_view(params)
            elif method == 'panel.set_wifi':
                result = self._handle_panel_set_wifi(params)
            elif isinstance(method, str) and method.startswith('audio.'):
                result = self._handle_audio(method, params)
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
        with self._lock:
            wifi_ssid = self._wifi['ssid']
            wifi_host = self._wifi['host']
            wifi_port = self._wifi['port']
        wifi_cfg = bool(wifi_ssid and wifi_host and wifi_port)
        return {
            'model': EMULATOR_MODEL,
            'width': PANEL_WIDTH,
            'height': PANEL_HEIGHT,
            'touch': True,
            'max_tiles': PANEL_MAX_TILES,
            'fw': EMULATOR_FW,
            'features': ['tiles', 'status', 'confirm', 'devices', 'audio', 'wifi'],
            'transport': 'wifi',
            'wifi_configured': wifi_cfg,
            'wifi_ready': wifi_cfg,
            'wifi_ssid': wifi_ssid,
            'wifi_ip': self.host if wifi_cfg else '',
            'wifi_host': wifi_host,
            'wifi_port': wifi_port,
            'max_devices': PANEL_MAX_DEVICES,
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
            self._expire_confirm_locked()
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

    def _handle_panel_confirm(self, params):
        cid = params.get('id')
        if not isinstance(cid, str) or not TILE_ID_RE.match(cid):
            raise ValueError('invalid confirm id')
        title = params.get('title', '')
        text = params.get('text', '')
        if not isinstance(title, str) or len(title) > PANEL_CONFIRM_TITLE_MAX or '\x00' in title:
            raise ValueError('invalid confirm title')
        if not isinstance(text, str) or len(text) > PANEL_CONFIRM_TEXT_MAX or '\x00' in text:
            raise ValueError('invalid confirm text')
        timeout_s = params.get('timeout_s', 60)
        if not isinstance(timeout_s, int) or isinstance(timeout_s, bool) or not 5 <= timeout_s <= 300:
            raise ValueError('invalid timeout_s')
        with self._lock:
            self._expire_confirm_locked()
            if self._confirm is not None:
                return {'ok': False, 'busy': True, 'pending': self._confirm['id']}
            self._confirm = {'id': cid, 'title': title, 'text': text,
                             'deadline': time.monotonic() + timeout_s}
        return {'ok': True, 'id': cid, 'timeout_s': timeout_s}

    def _handle_panel_confirm_cancel(self, params):
        cid = params.get('id')
        if not isinstance(cid, str) or not TILE_ID_RE.match(cid):
            raise ValueError('invalid confirm id')
        with self._lock:
            if self._confirm is not None and self._confirm['id'] == cid:
                self._confirm = None
                self._push_event_locked(cid, decision='cancelled')
                return {'ok': True, 'cancelled': True}
        return {'ok': True, 'cancelled': False}

    def _handle_panel_set_devices(self, params):
        title = params.get('title')
        if title is not None and (not isinstance(title, str) or len(title) > PANEL_CONFIRM_TITLE_MAX
                                  or '\x00' in title):
            raise ValueError('invalid title')
        raw = params.get('devices')
        if not isinstance(raw, list) or len(raw) > PANEL_MAX_DEVICES:
            raise ValueError('invalid devices')
        parsed, seen = [], set()
        for item in raw:
            if not isinstance(item, dict):
                raise ValueError('invalid device object')
            did = item.get('id')
            if not isinstance(did, str) or not TILE_ID_RE.match(did) or did in seen:
                raise ValueError('invalid or duplicate device id')
            seen.add(did)
            name = item.get('name')
            if not isinstance(name, str) or not 1 <= len(name) <= 24 or '\x00' in name:
                raise ValueError('invalid device name')
            kind = item.get('kind', '')
            detail = item.get('detail', '')
            if not isinstance(kind, str) or len(kind) > 12 or '\x00' in kind:
                raise ValueError('invalid device kind')
            if not isinstance(detail, str) or len(detail) > 40 or '\x00' in detail:
                raise ValueError('invalid device detail')
            state = item.get('state')
            if state not in DEVICE_STATES:
                raise ValueError('invalid device state')
            parsed.append({'id': did, 'name': name, 'kind': kind, 'state': state, 'detail': detail})
        with self._lock:
            self._devices = parsed
        return {'ok': True, 'devices': len(parsed)}

    def _handle_panel_set_view(self, params):
        view = params.get('view')
        if view not in ('tiles', 'devices'):
            raise ValueError('invalid view')
        with self._lock:
            self._view = view
        return {'ok': True, 'view': view}

    def _handle_panel_set_wifi(self, params):
        ssid = params.get('ssid')
        if not isinstance(ssid, str) or not 1 <= len(ssid) <= 32 or '\x00' in ssid:
            raise ValueError('invalid ssid')
        has_pass = 'password' in params and params['password'] is not None
        pw = params.get('password', '')
        if has_pass and (not isinstance(pw, str) or len(pw) > 64 or '\x00' in pw):
            raise ValueError('invalid password')
        host = params.get('host')
        if host is not None and (not isinstance(host, str) or not 1 <= len(host) <= 64 or '\x00' in host):
            raise ValueError('invalid host')
        port = params.get('port')
        if port is not None and (not isinstance(port, int) or isinstance(port, bool) or not 1 <= port <= 65535):
            raise ValueError('invalid port')
        with self._lock:
            next_host = host if host is not None else self._wifi['host']
            next_port = port if port is not None else self._wifi['port']
            if not next_host:
                raise ValueError('host required')
            self._wifi['ssid'] = ssid
            if has_pass:
                self._wifi['password'] = pw
            self._wifi['host'] = next_host
            self._wifi['port'] = next_port
            cfg = bool(self._wifi['ssid'] and self._wifi['host'] and self._wifi['port'])
            return {
                'ok': True,
                'ssid': self._wifi['ssid'],
                'host': self._wifi['host'],
                'port': self._wifi['port'],
                'configured': cfg,
                'wifi_ready': cfg,
                'ip': self.host if cfg else '',
            }

    def _audio_int(self, params, key, lo, hi, default):
        value = params.get(key, default)
        if not isinstance(value, int) or isinstance(value, bool) or not lo <= value <= hi:
            raise ValueError(f'invalid {key}')
        return value

    def _mic_samples(self, ms):
        n = 16 * ms
        if self.mic_signal is None:
            return [0] * n
        return [max(-32768, min(32767, int(self.mic_signal(i / 16000.0) * 32767))) for i in range(n)]

    def _handle_audio(self, method, params):
        if method == 'audio.tone':
            freq = self._audio_int(params, 'freq', 100, 8000, 1000)
            ms = self._audio_int(params, 'ms', 20, 3000, 300)
            volume = self._audio_int(params, 'volume', 1, 100, 50)
            with self._lock:
                self.tones.append((freq, ms, volume))
            return {'ok': True, 'freq': freq, 'ms': ms, 'volume': volume}
        if method == 'audio.level':
            ms = self._audio_int(params, 'ms', 100, 3000, 1000)
            self._audio_int(params, 'slot', 0, 1, 0)
            samples = self._mic_samples(ms)
            rms = int(math.sqrt(sum(s * s for s in samples) / len(samples)))
            peak = max(abs(s) for s in samples)
            dbfs = round(20 * math.log10(rms / 32768), 1) if rms else -120.0
            return {'ok': True, 'ms': ms, 'samples': len(samples), 'rms': rms, 'peak': peak, 'dbfs': dbfs}
        if method == 'audio.record':
            ms = self._audio_int(params, 'ms', 100, 5000, 2000)
            self._audio_int(params, 'slot', 0, 1, 0)
            pcm = b''.join(int(s).to_bytes(2, 'little', signed=True) for s in self._mic_samples(ms))
            with self._lock:
                self._recording = pcm
            return {'ok': True, 'bytes': len(pcm), 'rate': 16000, 'format': 's16le', 'channels': 1}
        if method == 'audio.read':
            with self._lock:
                rec = self._recording
            if not rec:
                raise ValueError('no recording')
            offset = self._audio_int(params, 'offset', 0, len(rec), 0)
            length = min(self._audio_int(params, 'len', 1, 2048, 2048), len(rec) - offset)
            return {'offset': offset, 'len': length, 'total': len(rec),
                    'b64': base64.b64encode(rec[offset:offset + length]).decode('ascii')}
        raise ValueError(f'unknown audio method {method}')
