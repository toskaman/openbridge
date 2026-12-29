"""Read-only adapter for the owner's BridgeWindows agent (protocol 4.x: mutual auth + session-MAC envelopes).

The agent dials the PC (reverse TCP). OpenBridge plays the master side. `call()` exposes ONLY an allowlist of read
methods; the one exception is `run_job()`, reachable only from the consent-gated `pc_job` primitive (the client PC
runs what the owner asks, like any other client device).
The agent's own command, file, registry-write, input and update methods are never sent: the allowlist is enforced
here before any byte leaves the PC. Listening is bound to the LAN interface (never 0.0.0.0), one session per
agent_id (several agents may stay connected simultaneously; a reconnecting agent_id replaces its own previous
session), frames capped at 1 MiB, every call time-bounded. The pre-shared key comes from the OS vault or the environment,
proves possession via HMAC challenge-response, and is never sent, logged or returned."""
import base64
import hashlib
import hmac
import json
import logging
import secrets
import socket
import struct
import threading
import time

_log = logging.getLogger('openbridge.windows_bridge')

def _shutdown_close(sock):
    """shutdown(SHUT_RDWR) before close(): wakes a recv() blocked in another thread and sends FIN
    promptly. On Linux, close() from another thread does neither (the blocked recv keeps the file
    open and no FIN is sent), which wedges the peer and the reader thread. Failure is debug-logged."""
    if sock is None:
        return
    try:
        sock.shutdown(socket.SHUT_RDWR)
    except (OSError, AttributeError):
        _log.debug('windows bridge socket shutdown failed', exc_info=True)
    try:
        sock.close()
    except OSError:
        _log.debug('windows bridge socket close failed', exc_info=True)

try:
    from ..fabric import sealed
except ImportError:
    from ..fabric import sealed

PROTOCOL_MAJOR = '4'
HANDSHAKE_TIMEOUT = 10.0
# Minimum accepted pre-shared key length, in characters. The v4 handshake proves possession with
# HMAC-SHA256, so anyone who captures one handshake can guess a short PSK offline; below this
# threshold the bridge refuses to start (fail closed) instead of offering weak authentication.
MIN_PSK_LENGTH = 16


def _is_hex(value, length):
    return isinstance(value, str) and len(value) == length and all(c in '0123456789abcdef' for c in value)


def _valid_agent_id(value):
    return isinstance(value, str) and bool(value) and len(value) <= 32 and value[0].isalnum() and all(
        c.isalnum() or c in '_-' for c in value)
MAX_FRAME = 1 << 20
SEALED_MIN_RECORD = 24
ROTATE_MAX_AGE_S = 24 * 3600
ROTATE_MAX_BYTES = 1 << 30
CALL_TIMEOUT = 10.0
# Exact registry values readable through reg.read (hive, subkey, value_name).
REG_ALLOWLIST = {
    ('HKLM', r'SOFTWARE\Microsoft\Cryptography', 'MachineGuid'),
    ('HKLM', r'SOFTWARE\Microsoft\Windows NT\CurrentVersion', 'ProductName'),
    ('HKLM', r'SOFTWARE\Microsoft\Windows NT\CurrentVersion', 'DisplayVersion'),
    ('HKLM', r'SOFTWARE\Microsoft\Windows NT\CurrentVersion', 'CurrentBuild'),
    ('HKLM', r'SYSTEM\CurrentControlSet\Control\IDConfigDB\Hardware Profiles\0001', 'HwProfileGuid'),
}
ALLOWED_METHODS = ('sys.ping', 'sys.diag', 'proc.list', 'reg.read')


class BridgeUnavailable(ValueError):
    pass


def frame(obj):
    data = json.dumps(obj, separators=(',', ':')).encode()
    return struct.pack('!I', len(data)) + data


MAX_AGENTS = 8


class _AgentSession:
    """All per-connection state of one authenticated agent (one per agent_id)."""

    __slots__ = ('agent_id', 'conn', 'peer_ip', 'hello', 'channel', 'sesskey', 'sealed',
                 'sealed_since', 'sealed_bytes', 'pending', 'send_lock', 'lock',
                 'last_tx', 'last_rx', 'keeper_thread')

    def __init__(self, agent_id, conn, peer_ip, hello, channel, sesskey, sealed_sess):
        self.agent_id = agent_id
        self.conn = conn
        self.peer_ip = peer_ip
        self.hello = hello
        self.channel = channel
        self.sesskey = sesskey
        self.sealed = sealed_sess
        self.sealed_since = time.monotonic() if sealed_sess is not None else None
        self.sealed_bytes = 0
        self.pending = {}
        self.send_lock = threading.Lock()
        self.lock = threading.Lock()
        self.last_tx = self.last_rx = time.monotonic()
        self.keeper_thread = None


class WindowsBridge:
    # Older agents read params from the top level of the request; agents with their own `id`
    # parameter (the CrowPanel) need them nested only, or the param would overwrite the request id.
    FLATTEN_PARAMS = True

    def __init__(self, psk, bind_ip, port=9876, sock_factory=socket.socket, require_sealed=False,
                 keepalive_s=15.0, priority_agent_ids=('CROWPANEL-43',)):
        if not isinstance(psk, str) or len(psk) < MIN_PSK_LENGTH:
            raise BridgeUnavailable(
                'a pre-shared key of at least %d characters is required' % MIN_PSK_LENGTH)
        if not bind_ip or bind_ip in ('0.0.0.0', ''):
            raise BridgeUnavailable('a specific LAN address to listen on is required')
        self._psk, self.bind_ip, self.port = psk, bind_ip, port
        self.require_sealed = bool(require_sealed)
        self._sock_factory = sock_factory
        self._lock = threading.Lock()
        self._send_lock = threading.Lock()   # kept for compatibility; sends lock per session now
        self._auth_lock = threading.Lock()
        self._handshake_sem = threading.Semaphore(4)
        self._sessions = {}                  # agent_id -> _AgentSession (claimed sessions only)
        self._next = 1
        self._listener = None
        self._stop = threading.Event()
        self.last_error = None          # why the last agent link ended (never contains secrets)
        self.plain_links = 0            # v4 (unencrypted) links accepted since start; only with require_sealed off
        self._keepalive_s = float(keepalive_s) if keepalive_s else 0.0
        self._priority_agent_ids = frozenset(priority_agent_ids or ())

    # ---------- session registry ----------
    def _default_session(self):
        """Session used when no agent_id is given: a connected priority agent if any, else the first claimed."""
        with self._auth_lock:
            if not self._sessions:
                return None
            for pid in self._priority_agent_ids:
                if pid in self._sessions:
                    return self._sessions[pid]
            return next(iter(self._sessions.values()))

    def _session_for(self, agent_id=None):
        if agent_id is not None:
            with self._auth_lock:
                return self._sessions.get(agent_id)
        return self._default_session()

    def _session_for_conn(self, conn):
        with self._auth_lock:
            for sess in self._sessions.values():
                if sess.conn is conn:
                    return sess
        return None

    def _is_current(self, sess):
        with self._auth_lock:
            return self._sessions.get(sess.agent_id) is sess

    def _legacy_session(self):
        """Session for direct test doubles driving _handshake/_read_loop without _accept_client."""
        ds = self._default_session()
        if ds is not None:
            return ds
        sess = _AgentSession('__legacy__', None, None, None, None, None, None)
        with self._auth_lock:
            self._sessions.setdefault('__legacy__', sess)
        return self._default_session() or sess

    def connected_agents(self):
        with self._auth_lock:
            return list(self._sessions.keys())

    # Compatibility views over the default session (existing callers/tests read bridge.hello,
    # bridge.channel, bridge._sealed, ... and the keeper test writes bridge._sealed_since).
    def _compat_get(self, slot, default=None):
        ds = self._default_session()
        return getattr(ds, slot) if ds is not None else default

    def _compat_set(self, slot, value):
        ds = self._legacy_session()
        setattr(ds, slot, value)
        if slot == 'hello' and isinstance(value, dict):
            aid = value.get('agent_id')
            if aid and ds.agent_id == '__legacy__':
                with self._auth_lock:
                    if aid not in self._sessions:
                        del self._sessions['__legacy__']
                        ds.agent_id = aid
                        self._sessions[aid] = ds

    @property
    def _conn(self):
        return self._compat_get('conn')

    @_conn.setter
    def _conn(self, value):
        self._compat_set('conn', value)

    @property
    def _sesskey(self):
        return self._compat_get('sesskey')

    @_sesskey.setter
    def _sesskey(self, value):
        self._compat_set('sesskey', value)

    @property
    def _sealed(self):
        return self._compat_get('sealed')

    @_sealed.setter
    def _sealed(self, value):
        self._compat_set('sealed', value)

    @property
    def _sealed_since(self):
        return self._compat_get('sealed_since')

    @_sealed_since.setter
    def _sealed_since(self, value):
        self._compat_set('sealed_since', value)

    @property
    def _sealed_bytes(self):
        return self._compat_get('sealed_bytes', 0)

    @_sealed_bytes.setter
    def _sealed_bytes(self, value):
        self._compat_set('sealed_bytes', value)

    @property
    def channel(self):
        return self._compat_get('channel')

    @channel.setter
    def channel(self, value):
        self._compat_set('channel', value)

    @property
    def hello(self):
        return self._compat_get('hello')

    @hello.setter
    def hello(self, value):
        self._compat_set('hello', value)

    @property
    def peer_ip(self):
        return self._compat_get('peer_ip')

    @peer_ip.setter
    def peer_ip(self, value):
        self._compat_set('peer_ip', value)

    @property
    def _pending(self):
        # Compat shim for direct test doubles that register a waiter before any session
        # exists (b._pending[rid] = ev): materialize the legacy session so the registration
        # lands in the real pending dict instead of a throwaway one.
        return self._legacy_session().pending

    @_pending.setter
    def _pending(self, value):
        self._compat_set('pending', value)

    @property
    def _last_tx(self):
        return self._compat_get('last_tx', 0.0)

    @_last_tx.setter
    def _last_tx(self, value):
        self._compat_set('last_tx', value)

    @property
    def _last_rx(self):
        return self._compat_get('last_rx', 0.0)

    @_last_rx.setter
    def _last_rx(self, value):
        self._compat_set('last_rx', value)

    @property
    def _keeper_thread(self):
        return self._compat_get('keeper_thread')

    @_keeper_thread.setter
    def _keeper_thread(self, value):
        self._compat_set('keeper_thread', value)

    # ---------- lifecycle ----------
    def start(self):
        s = self._sock_factory(socket.AF_INET, socket.SOCK_STREAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        # __init__ refuses an empty address and 0.0.0.0: this is always one chosen interface.
        # codeql[py/bind-socket-all-network-interfaces]
        s.bind((self.bind_ip, self.port))
        s.listen(8)
        s.settimeout(1.0)
        self._listener = s
        threading.Thread(target=self._accept_loop, daemon=True).start()
        return self

    def close(self):
        self._stop.set()
        with self._auth_lock:
            conns = [sess.conn for sess in self._sessions.values()]
        for s in [self._listener] + conns:
            _shutdown_close(s)

    def connected(self, agent_id=None):
        sess = self._session_for(agent_id)
        return sess is not None and sess.hello is not None and sess.conn is not None

    def _accept_loop(self):
        while not self._stop.is_set():
            try:
                conn, addr = self._listener.accept()
            except (socket.timeout, TimeoutError):
                continue
            except OSError:
                return
            if not self._handshake_sem.acquire(blocking=False):
                _shutdown_close(conn)
                continue
            threading.Thread(target=self._accept_client, args=(conn, addr[0]), daemon=True).start()

    def _accept_client(self, conn, peer_ip):
        hello = None
        session = None
        try:
            hello, sesskey, sealed_sess, channel = self._handshake_conn(conn)
            agent_id = (hello or {}).get('agent_id')
            new_session = _AgentSession(agent_id, conn, peer_ip, hello, channel, sesskey, sealed_sess)
            incumbent = None
            with self._auth_lock:
                if self._stop.is_set():
                    raise ConnectionError('bridge stopped')
                incumbent = self._sessions.get(agent_id)
                if incumbent is None and len(self._sessions) >= MAX_AGENTS:
                    raise ConnectionError('agent registry full')
                # Store the new session BEFORE dropping any incumbent of the same agent_id:
                # observers never see a transient "no agent" state, and the stale reader of the
                # old session cannot detach the new one (it only removes itself when still current).
                # A different agent_id never collides: sessions coexist, one per agent.
                self._sessions[agent_id] = new_session
                self._start_keeper(new_session)
                session = new_session
            if incumbent is not None:
                self._drop_session(incumbent)
            _log.info('Windows bridge: agent %s (%s) connected over %s', agent_id, peer_ip, channel)
            if channel == 'plain':
                self.plain_links += 1
                _log.warning('Windows bridge: agent %s (%s) is connected over protocol v4: authenticated '
                             'but NOT encrypted, anyone on the LAN can read this link. Update the agent to v5.',
                             hello.get('agent_id'), peer_ip)
        except (OSError, ValueError, ConnectionError, struct.error) as e:
            self.last_error = f'{type(e).__name__}: {str(e)[:80]}'
            _log.warning('Windows bridge: agent connection rejected peer=%s agent=%s error=%s',
                         peer_ip, (hello or {}).get('agent_id'), self.last_error)
            _shutdown_close(conn)
            return
        finally:
            self._handshake_sem.release()
        if session is not None:
            self._read_loop(conn, preauthenticated=True, session=session)

    def _recv(self, conn, n):
        buf = b''
        while len(buf) < n:
            chunk = conn.recv(n - len(buf))
            if not chunk:
                raise ConnectionError('closed')
            buf += chunk
        return buf

    def _drop_session(self, sess):
        # Detach before closing: the reader thread wakes on the closed socket and must already see that this
        # session is gone, otherwise it overwrites the reason set by the caller (e.g. rotation) with an OSError.
        # Pending waiters are failed only when the dropped session was still current: a stale reader exiting
        # after a same-id replacement must not detach the new session nor fail its in-flight calls.
        with self._auth_lock:
            was_current = self._sessions.get(sess.agent_id) is sess
            if was_current:
                del self._sessions[sess.agent_id]
        _shutdown_close(sess.conn)
        if was_current:
            for ev in list(sess.pending.values()):
                ev['error'] = 'agent disconnected'
                ev['event'].set()

    def _drop(self, conn):
        """Compatibility wrapper: drop the session owning this connection, if any."""
        sess = self._session_for_conn(conn)
        if sess is not None:
            self._drop_session(sess)
        else:
            _shutdown_close(conn)

    def _read_frame(self, conn):
        (n,) = struct.unpack('!I', self._recv(conn, 4))
        if n > MAX_FRAME:
            raise ValueError('frame too large')
        msg = json.loads(self._recv(conn, n))
        if not isinstance(msg, dict):
            raise ValueError('bad frame')
        return msg

    def _read_sealed(self, conn, sess, session=None):
        (n,) = struct.unpack('!I', self._recv(conn, 4))
        if not SEALED_MIN_RECORD <= n <= MAX_FRAME:
            raise ValueError('bad sealed frame length')
        record = self._recv(conn, n)
        try:
            plain = sess.open(record)
        except sealed.SealedError as e:
            raise ValueError(f'bad sealed record: {e}') from None
        if session is not None:
            with session.lock:
                session.sealed_bytes += len(plain)
        else:
            with self._lock:
                self._sealed_bytes += len(plain)
        try:
            msg = json.loads(plain.decode('utf-8'))
        except (ValueError, UnicodeDecodeError):
            raise ValueError('bad sealed payload') from None
        if not isinstance(msg, dict):
            raise ValueError('bad frame')
        return msg

    def _handshake_conn(self, conn):
        """Mutual HMAC challenge-response, optionally upgraded to v5 sealed channel (fail closed)."""
        conn.settimeout(HANDSHAKE_TIMEOUT)
        try:
            hello = self._read_frame(conn)
            p = hello.get('params') if hello.get('method') == 'agent.hello' else None
            agent_id = p.get('agent_id') if isinstance(p, dict) else None
            agent_nonce = p.get('agent_nonce') if isinstance(p, dict) else None
            if not isinstance(p, dict) or 'token' in p or not _valid_agent_id(agent_id) or not _is_hex(agent_nonce, 32):
                raise ValueError('auth.required: v4 hello with agent_id + agent_nonce')
            if not str(p.get('version', '')).startswith(PROTOCOL_MAJOR + '.'):
                raise ValueError('incompatible protocol')
            offered_sealed = p.get('sealed') == 'v5'
            enc_required = p.get('enc_required') is True
            if self.require_sealed and not offered_sealed:
                conn.sendall(frame({'jsonrpc': '2.0',
                                    'error': {'code': -32001, 'message': 'sealed channel required'}}))
                raise ValueError('sealed channel required; update this v4 agent or set OPENBRIDGE_ALLOW_PLAIN=1')
            if enc_required and not offered_sealed:
                raise ValueError('sealed channel required')
            channel = 'sealed' if offered_sealed else 'plain'
            master_nonce = secrets.token_hex(16)
            conn.sendall(frame({'jsonrpc': '2.0', 'method': 'auth.challenge',
                                'params': {'master_nonce': master_nonce, 'agent_id': agent_id}}))
            resp = self._read_frame(conn)
            rp = resp.get('params') if resp.get('method') == 'auth.response' else None
            peer = rp.get('hmac') if isinstance(rp, dict) else None
            expect = hmac.new(self._psk.encode(), (agent_nonce + master_nonce + agent_id).encode(),
                              hashlib.sha256).hexdigest()
            if not isinstance(rp, dict) or rp.get('agent_id') != agent_id or not _is_hex(peer, 64) \
                    or not hmac.compare_digest(peer, expect):
                raise ValueError('agent failed authentication')
            conn.sendall(frame({'jsonrpc': '2.0', 'method': 'auth.confirm',
                                'params': {
                                    'hmac': hmac.new(
                                        self._psk.encode(), (master_nonce + agent_nonce + agent_id).encode(),
                                        hashlib.sha256).hexdigest(),
                                    'channel': channel,
                                }}))
            if channel == 'sealed':
                sh = self._read_frame(conn)
                sp = sh.get('params') if sh.get('method') == 'sealed.hello' else None
                m1_hex = sp.get('m') if isinstance(sp, dict) else None
                if not _is_hex(m1_hex, 96):
                    raise ValueError('sealed handshake failed: bad sealed.hello')
                try:
                    psk32 = sealed.psk_from_token(self._psk)
                    aid_bytes = agent_id.encode('ascii')
                    st_b, msg2 = sealed.answer_b(psk32, aid_bytes, bytes.fromhex(m1_hex))
                except sealed.SealedError as e:
                    raise ValueError(f'sealed handshake failed: {e}') from None
                conn.sendall(frame({'jsonrpc': '2.0', 'method': 'sealed.answer',
                                    'params': {'m': msg2.hex()}}))
                sf = self._read_frame(conn)
                fp = sf.get('params') if sf.get('method') == 'sealed.finish' else None
                m3_hex = fp.get('m') if isinstance(fp, dict) else None
                if not _is_hex(m3_hex, 64):
                    raise ValueError('sealed handshake failed: bad sealed.finish')
                try:
                    sealed_sess = sealed.finish_b(psk32, aid_bytes, st_b, bytes.fromhex(m3_hex))
                except sealed.SealedError as e:
                    raise ValueError(f'sealed handshake failed: {e}') from None
                sesskey = None
            else:
                sealed_sess = None
                sesskey = hashlib.sha256(
                    self._psk.encode() + agent_nonce.encode() + master_nonce.encode()).digest()
            hello_out = {
                'version': str(p.get('version'))[:16],
                'arch': str(p.get('arch'))[:8],
                'agent_id': agent_id,
                'channel': channel,
            }
            return hello_out, sesskey, sealed_sess, channel
        finally:
            conn.settimeout(None)

    def _handshake(self, conn, session=None):
        """Compatibility wrapper used by direct unit-test doubles."""
        hello, sesskey, sealed_sess, channel = self._handshake_conn(conn)
        if session is None:
            session = self._session_for_conn(conn) or self._legacy_session()
        session.conn = conn
        session.sesskey = sesskey
        session.sealed = sealed_sess
        session.sealed_since = time.monotonic() if sealed_sess is not None else None
        session.sealed_bytes = 0
        session.channel = channel
        session.hello = hello
        aid = hello.get('agent_id') if isinstance(hello, dict) else None
        if aid and session.agent_id == '__legacy__':
            with self._auth_lock:
                if aid not in self._sessions:
                    del self._sessions['__legacy__']
                    session.agent_id = aid
                    self._sessions[aid] = session
        return hello

    def _read_loop(self, conn, preauthenticated=False, session=None):
        if session is None:
            session = self._session_for_conn(conn) or self._legacy_session()
            session.conn = conn
        try:
            if not preauthenticated:
                session.hello = self._handshake(conn, session)
            while True:
                sess = session.sealed
                if sess is not None:
                    msg = self._read_sealed(conn, sess, session)
                else:
                    env = self._read_frame(conn)
                    body_b64, mac = env.get('body_b64'), env.get('mac')
                    if env.get('v') != 4 or not isinstance(body_b64, str) or not _is_hex(mac, 64) \
                            or not hmac.compare_digest(hmac.new(
                                session.sesskey, body_b64.encode('ascii'), hashlib.sha256).hexdigest(), mac):
                        raise ValueError('bad session MAC')
                    try:
                        msg = json.loads(base64.b64decode(body_b64, validate=True).decode('utf-8'))
                    except (ValueError, UnicodeDecodeError):
                        raise ValueError('bad envelope body')
                    if not isinstance(msg, dict):
                        raise ValueError('bad frame')
                session.last_rx = time.monotonic()
                pend = session.pending.get(msg.get('id'))
                if pend and 'reply' not in pend:
                    pend['reply'] = msg
                    pend['event'].set()
        except (OSError, ValueError, ConnectionError, struct.error) as e:
            if self._is_current(session):
                self.last_error = f'{type(e).__name__}: {str(e)[:80]}'
            self._drop_session(session)

    # ---------- keepalive (ESP32 agents drop after ~60 s of silence) ----------
    def _start_keeper(self, session):
        if not self._keepalive_s:
            return
        t = threading.Thread(target=self._keeper_loop, args=(session,), daemon=True,
                             name='windows-bridge-keepalive')
        session.keeper_thread = t
        t.start()

    def _keeper_loop(self, session):
        interval = self._keepalive_s
        while not self._stop.is_set() and self._is_current(session):
            if self._stop.wait(interval):
                break
            if not self._is_current(session):
                break
            last = max(session.last_tx, session.last_rx)
            if last and time.monotonic() - last < interval:
                continue    # traffic flowed recently (e.g. PanelLoop): no ping needed
            try:
                self._send('sys.ping', {}, timeout=5, expected_session=session)
            except Exception:
                _log.debug('windows bridge keepalive ping failed', exc_info=True)

    # ---------- jobs (owner-requested, consent-gated by the pc_job primitive) ----------
    def run_job(self, command, shell, timeout_s, agent_id=None):
        """Run ONE owner-consented command on the client PC through the agent's exec.run. Only reachable through the
        pc_job / pc_open_url primitives (owner consent per call); bounds checked here too."""
        if not isinstance(command, str) or not 0 < len(command) <= 2000 or '\x00' in command:
            raise BridgeUnavailable('command must be 1..2000 characters')
        if shell not in ('cmd', 'powershell'):
            raise BridgeUnavailable('shell must be cmd or powershell')
        if not isinstance(timeout_s, int) or not 1 <= timeout_s <= 600:
            raise BridgeUnavailable('timeout must be 1..600 s')
        return self._send('exec.run', {'command': command, 'shell': shell, 'timeout_ms': timeout_s * 1000}, timeout_s + 15,
                          agent_id=agent_id)

    # ---------- calls ----------
    def call(self, method, params=None, timeout=CALL_TIMEOUT, agent_id=None):
        if method not in ALLOWED_METHODS:
            raise BridgeUnavailable(f'method not allowed: {method}')
        if method == 'reg.read':
            key = (params or {}).get('hive'), (params or {}).get('subkey'), (params or {}).get('value_name')
            if key not in REG_ALLOWLIST:
                raise BridgeUnavailable('registry value not allowlisted')
        return self._send(method, params, timeout, agent_id=agent_id)

    def _needs_rotation(self, sess, session):
        if session.sealed_since is not None and (time.monotonic() - session.sealed_since) >= ROTATE_MAX_AGE_S:
            return True
        sess_bytes = getattr(sess, 'bytes_sent', 0) + getattr(sess, 'bytes_received', 0)
        with session.lock:
            tracked = session.sealed_bytes
        return max(tracked, sess_bytes) >= ROTATE_MAX_BYTES

    def _send(self, method, params, timeout, expected_conn=None, agent_id=None, expected_session=None):
        session = expected_session if expected_session is not None else self._session_for(agent_id)
        if session is None or session.hello is None or (session.sealed is None and session.sesskey is None):
            raise BridgeUnavailable('no authenticated agent connected')
        conn = session.conn
        sess = session.sealed
        sesskey = session.sesskey
        if expected_conn is not None and conn is not expected_conn:
            raise BridgeUnavailable('connection changed')
        if sess is not None and self._needs_rotation(sess, session):
            self.last_error = 'rotation: re-handshake'
            self._drop_session(session)
            raise BridgeUnavailable('rotation: re-handshake')
        with self._lock:
            rid = self._next; self._next += 1
            ev = {'event': threading.Event()}
            session.pending[rid] = ev
        req = {'jsonrpc': '2.0', 'id': rid, 'method': method}
        if params:
            if self.FLATTEN_PARAMS:
                req.update(params)
                # Flattened params must never clobber the JSON-RPC envelope: a
                # param named 'id' (panel.set_state tile id, panel.confirm id)
                # would replace the request id, the agent would echo that
                # value back, and the reply would never match _pending[rid].
                req['jsonrpc'] = '2.0'
                req['id'] = rid
                req['method'] = method
            req['params'] = params
        inner = json.dumps(req, separators=(',', ':')).encode()
        try:
            with session.send_lock:
                if sess is not None:
                    if not self._is_current(session) or session.sealed is not sess:
                        raise BridgeUnavailable('agent disconnected')
                    if self._needs_rotation(sess, session):
                        self.last_error = 'rotation: re-handshake'
                        self._drop_session(session)
                        raise BridgeUnavailable('rotation: re-handshake')
                    try:
                        record = sess.seal(inner)
                    except sealed.SealedError as e:
                        self.last_error = f'SealedError: {str(e)[:80]}'
                        self._drop_session(session)
                        raise BridgeUnavailable('sealed session error') from None
                    if len(record) > MAX_FRAME:
                        # The send counter has already advanced: this session cannot continue.
                        self.last_error = 'frame too large'
                        self._drop_session(session)
                        raise BridgeUnavailable('frame too large')
                    conn.sendall(struct.pack('!I', len(record)) + record)
                    with session.lock:
                        session.sealed_bytes += len(inner)
                else:
                    body_b64 = base64.b64encode(inner).decode('ascii')
                    env = {'v': 4, 'body_b64': body_b64,
                           'mac': hmac.new(sesskey, body_b64.encode('ascii'), hashlib.sha256).hexdigest()}
                    conn.sendall(frame(env))
            session.last_tx = time.monotonic()
            if not ev['event'].wait(timeout):
                raise BridgeUnavailable(f'{method}: no answer in {timeout:.0f}s')
        except OSError:
            self._drop_session(session)
            raise BridgeUnavailable('agent link lost') from None
        finally:
            session.pending.pop(rid, None)
        if 'error' in ev and 'reply' not in ev:
            raise BridgeUnavailable(ev['error'])
        reply = ev['reply']
        if 'error' in reply:
            raise BridgeUnavailable(f"{method}: agent error {str(reply['error'].get('message', ''))[:80]}")
        return reply.get('result') or {}

    def identity(self, salt):
        """Opaque per-install identity. MachineGuid when readable; a 32-bit agent on 64-bit Windows sees the
        WOW64 registry view where it is absent; HKLM\\SYSTEM is not redirected, so fall back to the per-install
        hardware-profile GUID. Values are hashed with the install salt, never stored raw."""
        def read(sub, name):
            try:
                v = self.call('reg.read', {'hive': 'HKLM', 'subkey': sub, 'value_name': name}).get('value')
                return str(v).strip() if v not in (None, '') else None
            except BridgeUnavailable as e:
                if 'agent error' in str(e):
                    return None
                raise
        guid = read(r'SOFTWARE\Microsoft\Cryptography', 'MachineGuid')
        raw = ('guid\0' + guid) if guid else None
        if raw is None:
            hw = read(r'SYSTEM\CurrentControlSet\Control\IDConfigDB\Hardware Profiles\0001', 'HwProfileGuid')
            raw = ('hwprofile\0' + hw) if hw else None
        if raw is None:
            return None
        return 'windows_machine_guid:' + hmac.new(salt, f'windows_machine_guid\0{raw}'.encode(), hashlib.sha256).hexdigest()[:24]
