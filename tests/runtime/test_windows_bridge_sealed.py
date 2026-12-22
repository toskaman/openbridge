import base64
import hashlib
import hmac
import json
import secrets
import socket
import struct
import threading
import time
import unittest

from src.adapters.windows_bridge import BridgeUnavailable, ROTATE_MAX_AGE_S, ROTATE_MAX_BYTES, WindowsBridge, frame
from src.fabric import sealed

TEST_PSK = 'test_psk_0123456789abcdef01234567'


def _free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


def _wait_until(pred, timeout=3.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if pred():
            return True
        time.sleep(0.01)
    return pred()


def _recv_exact(sock, n, stop=None):
    buf = b''
    while len(buf) < n:
        try:
            chunk = sock.recv(n - len(buf))
        except (socket.timeout, TimeoutError):
            if stop is not None and not buf:
                if stop.is_set():
                    raise ConnectionError('stopped')
                continue
            raise
        if not chunk:
            raise ConnectionError('closed')
        buf += chunk
    return buf


def _read_json_frame(sock, stop=None):
    (n,) = struct.unpack('!I', _recv_exact(sock, 4, stop))
    return json.loads(_recv_exact(sock, n).decode('utf-8'))


def _sealed_diag(bridge, agent):
    return f'bridge.last_error={bridge.last_error!r} agent.error={agent.error!r}'


class FakeAgent:
    """Loopback test agent speaking v4 mutual-HMAC + optional v5 sealed channel."""

    def __init__(self, port, psk=TEST_PSK, agent_id='win-test-1', offer_sealed=True,
                 enc_required=False, v5_psk=None, bad_hello_m=None, mode='normal'):
        self.port = port
        self.psk = psk
        self.agent_id = agent_id
        self.offer_sealed = offer_sealed
        self.enc_required = enc_required
        self.v5_psk = v5_psk
        self.bad_hello_m = bad_hello_m
        self.mode = mode
        self.channel = None
        self.error_frame = None
        self.error = None
        self._sock = None
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def start(self):
        self._thread.start()
        return self

    def stop(self):
        self._stop.set()
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
        self._thread.join(timeout=2.0)

    def join(self, timeout=3.0):
        self._thread.join(timeout=timeout)

    def _run(self):
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(3.0)
        self._sock = sock
        try:
            sock.connect(('127.0.0.1', self.port))
            agent_nonce = secrets.token_hex(16)
            hello_params = {
                'version': '4.2.0',
                'arch': 'x64',
                'agent_id': self.agent_id,
                'agent_nonce': agent_nonce,
            }
            if self.offer_sealed:
                hello_params['sealed'] = 'v5'
            if self.enc_required:
                hello_params['enc_required'] = True
            sock.sendall(frame({'jsonrpc': '2.0', 'method': 'agent.hello', 'params': hello_params}))

            first = _read_json_frame(sock)
            if 'error' in first:
                self.error_frame = first
                return
            if first.get('method') != 'auth.challenge':
                raise ValueError('expected auth.challenge')
            master_nonce = first['params']['master_nonce']
            resp_mac = hmac.new(
                self.psk.encode(), (agent_nonce + master_nonce + self.agent_id).encode(),
                hashlib.sha256,
            ).hexdigest()
            sock.sendall(frame({
                'jsonrpc': '2.0',
                'method': 'auth.response',
                'params': {'agent_id': self.agent_id, 'hmac': resp_mac},
            }))

            confirm = _read_json_frame(sock)
            if confirm.get('method') != 'auth.confirm':
                raise ValueError('expected auth.confirm')
            expect_confirm = hmac.new(
                self.psk.encode(), (master_nonce + agent_nonce + self.agent_id).encode(),
                hashlib.sha256,
            ).hexdigest()
            if not hmac.compare_digest(confirm['params']['hmac'], expect_confirm):
                raise ValueError('bad auth.confirm hmac')
            self.channel = confirm['params'].get('channel', 'plain')

            if self.channel == 'sealed':
                if self.bad_hello_m is not None:
                    sock.sendall(frame({'jsonrpc': '2.0', 'method': 'sealed.hello',
                                        'params': {'m': self.bad_hello_m}}))
                    _read_json_frame(sock)
                    return

                v5_token = self.v5_psk if self.v5_psk is not None else self.psk
                psk32 = sealed.psk_from_token(v5_token)
                aid_bytes = self.agent_id.encode('ascii')
                res1 = sealed.hello_a(psk32)
                msg1, st_a = res1 if isinstance(res1[0], (bytes, bytearray)) else (res1[1], res1[0])
                sock.sendall(frame({'jsonrpc': '2.0', 'method': 'sealed.hello',
                                    'params': {'m': msg1.hex()}}))

                ans = _read_json_frame(sock)
                if ans.get('method') != 'sealed.answer':
                    raise ValueError('expected sealed.answer')
                msg2 = bytes.fromhex(ans['params']['m'])
                res3 = sealed.finish_a(psk32, aid_bytes, st_a, msg2)
                msg3, sess = res3 if isinstance(res3[0], (bytes, bytearray)) else (res3[1], res3[0])
                sock.sendall(frame({'jsonrpc': '2.0', 'method': 'sealed.finish',
                                    'params': {'m': msg3.hex()}}))

                while not self._stop.is_set():
                    (n,) = struct.unpack('!I', _recv_exact(sock, 4, stop=self._stop))
                    rec = _recv_exact(sock, n)
                    req = json.loads(sess.open(rec).decode('utf-8'))
                    reply = {'jsonrpc': '2.0', 'id': req['id'],
                             'result': {'pong': True, 'method': req['method']}}
                    raw_reply = json.dumps(reply, separators=(',', ':')).encode('utf-8')
                    if self.mode == 'tamper':
                        out = bytearray(sess.seal(raw_reply))
                        out[-1] ^= 0x01
                        sock.sendall(struct.pack('!I', len(out)) + bytes(out))
                    elif self.mode == 'replay':
                        out = sess.seal(raw_reply)
                        wire = struct.pack('!I', len(out)) + out
                        sock.sendall(wire)
                        sock.sendall(wire)
                    elif self.mode == 'raw_bf':
                        sock.sendall(b'\xbf\x00\x00\x20' + b'\x00' * 32)
                    else:
                        out = sess.seal(raw_reply)
                        sock.sendall(struct.pack('!I', len(out)) + out)
            else:
                sesskey = hashlib.sha256(
                    self.psk.encode() + agent_nonce.encode() + master_nonce.encode()).digest()
                while not self._stop.is_set():
                    env = _read_json_frame(sock, stop=self._stop)
                    body_b64 = env['body_b64']
                    expect_mac = hmac.new(sesskey, body_b64.encode('ascii'), hashlib.sha256).hexdigest()
                    if not hmac.compare_digest(env['mac'], expect_mac):
                        raise ValueError('bad v4 mac')
                    req = json.loads(base64.b64decode(body_b64, validate=True).decode('utf-8'))
                    reply = {'jsonrpc': '2.0', 'id': req['id'],
                             'result': {'pong': True, 'method': req['method']}}
                    inner = json.dumps(reply, separators=(',', ':')).encode('utf-8')
                    r_b64 = base64.b64encode(inner).decode('ascii')
                    r_mac = hmac.new(sesskey, r_b64.encode('ascii'), hashlib.sha256).hexdigest()
                    sock.sendall(frame({'v': 4, 'body_b64': r_b64, 'mac': r_mac}))
        except Exception as e:
            self.error = f'{type(e).__name__}: {e}'
        finally:
            try:
                sock.close()
            except OSError:
                pass


class TestWindowsBridgeSealed(unittest.TestCase):
    def _make_bridge(self, require_sealed=False):
        port = _free_port()
        bridge = WindowsBridge(TEST_PSK, '127.0.0.1', port=port, require_sealed=require_sealed).start()
        self.addCleanup(bridge.close)
        return bridge, port

    def test_sealed_round_trip(self):
        bridge, port = self._make_bridge()
        agent = FakeAgent(port, offer_sealed=True).start()
        self.addCleanup(agent.stop)
        self.assertTrue(_wait_until(bridge.connected), _sealed_diag(bridge, agent))
        self.assertEqual(bridge.channel, 'sealed')
        self.assertEqual(bridge.hello['channel'], 'sealed')
        self.assertIsNotNone(bridge._sealed)
        res = bridge.call('sys.ping')
        self.assertEqual(res, {'pong': True, 'method': 'sys.ping'})
        self.assertEqual(agent.channel, 'sealed')

    def test_plain_v4_still_works_when_not_required(self):
        bridge, port = self._make_bridge(require_sealed=False)
        with self.assertLogs('openbridge.windows_bridge', level='WARNING') as logs:
            agent = FakeAgent(port, offer_sealed=False).start()
            self.addCleanup(agent.stop)
            self.assertTrue(_wait_until(bridge.connected))
            self.assertTrue(_wait_until(lambda: bridge.plain_links == 1))
        self.assertTrue(any('NOT encrypted' in line for line in logs.output), logs.output)
        self.assertEqual(bridge.channel, 'plain')
        self.assertEqual(bridge.hello['channel'], 'plain')
        self.assertIsNone(bridge._sealed)
        res = bridge.call('sys.ping')
        self.assertEqual(res, {'pong': True, 'method': 'sys.ping'})
        self.assertEqual(agent.channel, 'plain')

    def test_plain_agent_refused_when_require_sealed(self):
        bridge, port = self._make_bridge(require_sealed=True)
        agent = FakeAgent(port, offer_sealed=False).start()
        self.addCleanup(agent.stop)
        agent.join(timeout=3.0)
        self.assertFalse(bridge.connected())
        self.assertIsNone(bridge.channel)
        self.assertEqual(
            agent.error_frame,
            {'jsonrpc': '2.0', 'error': {'code': -32001, 'message': 'sealed channel required'}},
        )
        self.assertTrue(_wait_until(lambda: bridge.last_error is not None))
        self.assertIn('OPENBRIDGE_ALLOW_PLAIN=1', bridge.last_error)
        self.assertEqual(bridge.plain_links, 0)

    def test_sealed_agent_logs_no_plaintext_warning(self):
        bridge, port = self._make_bridge(require_sealed=True)
        agent = FakeAgent(port, offer_sealed=True).start()
        self.addCleanup(agent.stop)
        self.assertTrue(_wait_until(bridge.connected), _sealed_diag(bridge, agent))
        self.assertEqual(bridge.channel, 'sealed')
        self.assertEqual(bridge.plain_links, 0)

    def test_wrong_psk_fails(self):
        bridge, port = self._make_bridge()
        agent = FakeAgent(port, psk='wrong_psk_0123456789abcdef01234567', offer_sealed=True).start()
        self.addCleanup(agent.stop)
        agent.join(timeout=3.0)
        self.assertFalse(bridge.connected())
        self.assertIsNone(bridge.channel)
        self.assertIsNone(bridge._sealed)

    def test_wrong_v5_psk_fails(self):
        bridge, port = self._make_bridge()
        agent = FakeAgent(port, psk=TEST_PSK, v5_psk='wrong_psk_0123456789abcdef01234567',
                          offer_sealed=True).start()
        self.addCleanup(agent.stop)
        agent.join(timeout=3.0)
        self.assertTrue(_wait_until(lambda: not bridge.connected() and bridge.last_error is not None))
        self.assertFalse(bridge.connected())
        self.assertIsNone(bridge._sealed)

    def test_tampered_sealed_record_drops_link(self):
        bridge, port = self._make_bridge()
        agent = FakeAgent(port, offer_sealed=True, mode='tamper').start()
        self.addCleanup(agent.stop)
        self.assertTrue(_wait_until(bridge.connected), _sealed_diag(bridge, agent))
        with self.assertRaises(BridgeUnavailable):
            bridge.call('sys.ping', timeout=2.0)
        self.assertTrue(_wait_until(lambda: not bridge.connected()))
        self.assertIsNone(bridge._sealed)
        self.assertIsNone(bridge.channel)

    def test_replayed_sealed_record_drops_link(self):
        bridge, port = self._make_bridge()
        agent = FakeAgent(port, offer_sealed=True, mode='replay').start()
        self.addCleanup(agent.stop)
        self.assertTrue(_wait_until(bridge.connected), _sealed_diag(bridge, agent))
        res = bridge.call('sys.ping', timeout=2.0)
        self.assertEqual(res['pong'], True)
        self.assertTrue(_wait_until(lambda: not bridge.connected()))
        self.assertIsNone(bridge._sealed)
        self.assertIsNone(bridge.channel)

    def test_raw_binary_0xbf_frame_drops_link(self):
        bridge, port = self._make_bridge()
        agent = FakeAgent(port, offer_sealed=True, mode='raw_bf').start()
        self.addCleanup(agent.stop)
        self.assertTrue(_wait_until(bridge.connected), _sealed_diag(bridge, agent))
        with self.assertRaises(BridgeUnavailable):
            bridge.call('sys.ping', timeout=2.0)
        self.assertTrue(_wait_until(lambda: not bridge.connected()))
        self.assertIsNone(bridge._sealed)

    def test_garbage_sealed_hello_drops_link(self):
        for bad_m in ('ab' * 47, 'ab' * 49, 'zz' * 48, 'AB' * 48, ''):
            with self.subTest(bad_m=bad_m):
                bridge, port = self._make_bridge()
                agent = FakeAgent(port, offer_sealed=True, bad_hello_m=bad_m).start()
                self.addCleanup(agent.stop)
                agent.join(timeout=3.0)
                self.assertTrue(_wait_until(lambda: not bridge.connected() and bridge.last_error is not None))
                self.assertFalse(bridge.connected())
                self.assertIsNone(bridge._sealed)
                self.assertIsNone(bridge.channel)

    def test_rotation_on_age_and_bytes(self):
        bridge, port = self._make_bridge()
        agent = FakeAgent(port, offer_sealed=True).start()
        self.addCleanup(agent.stop)
        self.assertTrue(_wait_until(bridge.connected), _sealed_diag(bridge, agent))
        bridge._sealed_since = time.monotonic() - (ROTATE_MAX_AGE_S + 1)
        with self.assertRaises(BridgeUnavailable):
            bridge.call('sys.ping')
        self.assertEqual(bridge.last_error, 'rotation: re-handshake')
        self.assertFalse(bridge.connected())
        self.assertIsNone(bridge._sealed)
        self.assertIsNone(bridge.channel)

        bridge2, port2 = self._make_bridge()
        agent2 = FakeAgent(port2, offer_sealed=True).start()
        self.addCleanup(agent2.stop)
        self.assertTrue(_wait_until(bridge2.connected))
        bridge2._sealed_bytes = ROTATE_MAX_BYTES
        with self.assertRaises(BridgeUnavailable):
            bridge2.call('sys.ping')
        self.assertEqual(bridge2.last_error, 'rotation: re-handshake')
        self.assertFalse(bridge2.connected())
        self.assertIsNone(bridge2._sealed)

    def test_psk_from_token(self):
        psk1 = sealed.psk_from_token(TEST_PSK)
        psk1_again = sealed.psk_from_token(TEST_PSK)
        psk2 = sealed.psk_from_token('other_psk_0123456789abcdef0123456')
        expected = sealed.hkdf_sha256(TEST_PSK.encode('utf-8'), b'', b'ob-v5-psk-v1', 32)
        self.assertIsInstance(psk1, bytes)
        self.assertEqual(len(psk1), 32)
        self.assertEqual(psk1, psk1_again)
        self.assertEqual(psk1, expected)
        self.assertNotEqual(psk1, psk2)
        for invalid in ('', None, b'bytes', 123):
            with self.assertRaises(sealed.SealedError):
                sealed.psk_from_token(invalid)


class TestWindowsBridgeKeeperPriority(unittest.TestCase):
    """Keeper ping keeps idle ESP32 agents (60 s ob_serve timeout) connected;
    sessions are per agent_id: agents coexist, a reconnect replaces only its own session."""

    def _make_bridge(self, **kw):
        port = _free_port()
        bridge = WindowsBridge(TEST_PSK, '127.0.0.1', port=port, **kw).start()
        self.addCleanup(bridge.close)
        return bridge, port

    def test_keeper_pings_idle_agent(self):
        bridge, port = self._make_bridge(keepalive_s=0.1)
        agent = FakeAgent(port, offer_sealed=True).start()
        self.addCleanup(agent.stop)
        self.assertTrue(_wait_until(bridge.connected, 3.0))
        self.assertEqual(bridge.channel, 'sealed')
        claim_tx = bridge._last_tx
        time.sleep(0.65)
        self.assertGreater(bridge._last_tx, claim_tx + 0.05)

    def test_keeper_skips_ping_when_traffic_flowed(self):
        bridge, port = self._make_bridge(keepalive_s=0.5)
        agent = FakeAgent(port, offer_sealed=True).start()
        self.addCleanup(agent.stop)
        self.assertTrue(_wait_until(bridge.connected, 3.0))
        bridge.call('sys.diag')  # priming: fresh last_tx/last_rx before the spy starts
        pings = []
        orig_send = bridge._send

        def spy(method, params, timeout, **kw):
            if method == 'sys.ping':
                pings.append(time.monotonic())
            return orig_send(method, params, timeout, **kw)

        bridge._send = spy
        end = time.monotonic() + 1.2
        while time.monotonic() < end:
            bridge.call('sys.diag')
            time.sleep(0.02)
        self.assertEqual(pings, [])

    def test_keeper_stops_on_close(self):
        bridge, port = self._make_bridge(keepalive_s=0.1)
        agent = FakeAgent(port, offer_sealed=True).start()
        self.addCleanup(agent.stop)
        self.assertTrue(_wait_until(bridge.connected, 3.0))
        keeper = bridge._keeper_thread
        self.assertIsNotNone(keeper)
        bridge.close()
        keeper.join(timeout=2.0)
        self.assertFalse(keeper.is_alive())

    def test_agents_coexist_and_same_id_replaces(self):
        bridge, port = self._make_bridge(keepalive_s=0)
        heltec = FakeAgent(port, agent_id='HELTEC-1', offer_sealed=True).start()
        self.addCleanup(heltec.stop)
        self.assertTrue(_wait_until(lambda: bridge.connected('HELTEC-1'), 5.0))
        panel = FakeAgent(port, agent_id='CROWPANEL-43', offer_sealed=True).start()
        self.addCleanup(panel.stop)
        self.assertTrue(_wait_until(lambda: bridge.connected('CROWPANEL-43'), 5.0))
        # The panel session must not displace the Heltec session: both stay connected.
        self.assertTrue(bridge.connected('HELTEC-1'))
        self.assertIsNone(heltec.error)
        self.assertEqual(set(bridge.connected_agents()), {'HELTEC-1', 'CROWPANEL-43'})
        # Default routing prefers the priority agent; explicit agent_id reaches the Heltec.
        self.assertEqual((bridge.hello or {}).get('agent_id'), 'CROWPANEL-43')
        res = bridge.call('sys.ping', agent_id='HELTEC-1')
        self.assertEqual(res, {'pong': True, 'method': 'sys.ping'})
        # A second non-priority agent is admitted too (registry, not a single slot).
        heltec2 = FakeAgent(port, agent_id='HELTEC-2', offer_sealed=True).start()
        self.addCleanup(heltec2.stop)
        self.assertTrue(_wait_until(lambda: bridge.connected('HELTEC-2'), 5.0))
        # A fresh connection with the same agent_id replaces only its own previous session.
        hello1 = bridge.hello
        panel2 = FakeAgent(port, agent_id='CROWPANEL-43', offer_sealed=True).start()
        self.addCleanup(panel2.stop)
        self.assertTrue(_wait_until(lambda: bridge.hello is not hello1, 5.0))
        self.assertEqual((bridge.hello or {}).get('agent_id'), 'CROWPANEL-43')
        self.assertTrue(_wait_until(lambda: bool(panel.error), 3.0))
        panel_err = (panel.error or '').lower()
        self.assertFalse(panel_err.startswith('timeout'), panel.error)
        self.assertTrue(any(k in panel_err for k in ('closed', 'reset', 'broken pipe', '10054')), panel.error)
        self.assertTrue(bridge.connected('HELTEC-1'), f'heltec.error={heltec.error!r} bridge.last_error={bridge.last_error!r}')
        res2 = bridge.call('sys.ping', agent_id='HELTEC-1')
        self.assertEqual(res2, {'pong': True, 'method': 'sys.ping'})


if __name__ == '__main__':
    unittest.main()
