"""MQTT area audit: MQTT 3.1.1 client conformance for src/adapters/mqtt.py.

Everything here runs against a raw loopback broker double that speaks MQTT bytes on
127.0.0.1 (SIMULATED). No physical broker or device is involved.

Classes ending in SpecGap carry @unittest.expectedFailure decorators: each one asserts the
behaviour MQTT 3.1.1 requires and currently fails, so every expected failure maps to one
finding in AUDIT.md. If the defect is fixed the test turns into an unexpected success and
drops out of the expected-failure set, which is the signal to close the finding.
"""
import socket
import threading
import time
import unittest

from src.adapters import mqtt as M


# ----------------------------------------------------------------------------- broker double

class RawBroker:
    """Minimal scripted MQTT 3.1.1 broker over a loopback TCP socket.

    `mode`:
      'normal'      - CONNACK 0, SUBACK 0, PUBACK for QoS1, PINGRESP
      'connack:N'   - answer CONNACK return code N
      'silent'      - accept the connection and never send CONNACK
      'subrefuse'   - SUBACK 0x80
      'drop'        - close the socket right after CONNACK
      'nopuback'    - accept PUBLISH and never acknowledge it
    `push` is a list of raw byte chunks sent to the client after CONNACK, each with `gap`
    seconds between them (used to fragment frames across TCP reads).
    """

    def __init__(self, mode='normal', push=(), gap=0.0, hold=0.5):
        self.mode, self.push, self.gap, self.hold = mode, list(push), gap, hold
        self.frames = []          # (generation, packet_type, flags, body)
        self.generation = 0
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(('127.0.0.1', 0))
        self.sock.listen(8)
        self.port = self.sock.getsockname()[1]
        threading.Thread(target=self._accept, daemon=True).start()

    def close(self):
        self._stop.set()
        try:
            self.sock.close()
        except OSError:
            pass

    def _accept(self):
        while not self._stop.is_set():
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            with self._lock:
                self.generation += 1
                gen = self.generation
            threading.Thread(target=self._handle, args=(conn, gen), daemon=True).start()

    @staticmethod
    def _read_frame(fh):
        first = fh.read(1)
        if not first:
            return None
        ptype, flags = first[0] >> 4, first[0] & 0x0F
        n, mult = 0, 1
        while True:
            b = fh.read(1)
            if not b:
                return None
            n += (b[0] & 0x7F) * mult
            mult *= 128
            if not b[0] & 0x80:
                break
        return ptype, flags, fh.read(n)

    def _handle(self, conn, gen):
        fh = conn.makefile('rb')
        try:
            while True:
                frame = self._read_frame(fh)
                if frame is None:
                    return
                ptype, flags, body = frame
                with self._lock:
                    self.frames.append((gen, ptype, flags, body))
                if ptype == 1:                                  # CONNECT
                    if self.mode == 'silent':
                        time.sleep(self.hold)
                        return
                    code = int(self.mode.split(':')[1]) if self.mode.startswith('connack:') else 0
                    conn.sendall(b'\x20\x02\x00' + bytes([code]))
                    if code or self.mode == 'drop':
                        return
                    for chunk in self.push:
                        conn.sendall(chunk)
                        if self.gap:
                            time.sleep(self.gap)
                elif ptype == 8:                                # SUBSCRIBE
                    pid = body[:2]
                    conn.sendall(b'\x90\x03' + pid + (b'\x80' if self.mode == 'subrefuse' else b'\x00'))
                elif ptype == 3:                                # PUBLISH
                    qos = (flags & 0x06) >> 1
                    if qos and self.mode != 'nopuback':
                        ln = int.from_bytes(body[:2], 'big')
                        pid = body[2 + ln:4 + ln]
                        conn.sendall(M.encode_puback(int.from_bytes(pid, 'big')))
                elif ptype == 12:                               # PINGREQ
                    conn.sendall(M.PINGRESP)
                elif ptype == 14:                               # DISCONNECT
                    return
        except OSError:
            pass
        finally:
            try:
                conn.close()
            except OSError:
                pass

    def types(self):
        with self._lock:
            return [f[1] for f in self.frames]

    def of_type(self, ptype):
        with self._lock:
            return [(f[1], f[2], f[3]) for f in self.frames if f[1] == ptype]

    def wait_for(self, ptype, count, timeout=3.0):
        deadline = time.time() + timeout
        while time.time() < deadline:
            if len(self.of_type(ptype)) >= count:
                return True
            time.sleep(0.01)
        return False


def client(broker, **kw):
    kw.setdefault('timeout', 1.0)
    return M.Client('127.0.0.1', port=broker.port, **kw)


class BrokerTest(unittest.TestCase):
    def broker(self, **kw):
        b = RawBroker(**kw)
        self.addCleanup(b.close)
        return b


# ----------------------------------------------------------------------------- codec

class RemainingLength(unittest.TestCase):
    def test_encode_all_four_widths(self):
        vectors = ((0, '00'), (127, '7f'), (128, '8001'), (16383, 'ff7f'), (16384, '808001'),
                   (2097151, 'ffff7f'), (2097152, '80808001'), (268435455, 'ffffff7f'))
        for value, hexed in vectors:
            with self.subTest(value=value):
                self.assertEqual(M._encode_remaining(value).hex(), hexed)
                self.assertEqual(M._decode_remaining(bytes.fromhex(hexed)), (value, len(hexed) // 2))

    def test_encode_above_maximum_refused(self):
        for bad in (268435456, -1):
            with self.subTest(bad=bad), self.assertRaises(M.MqttBlocked):
                M._encode_remaining(bad)

    def test_decode_truncated_buffer(self):
        for bad in (b'', b'\x80', b'\xff\xff\xff'):
            with self.subTest(buf=bad.hex()), self.assertRaises(M.MqttError):
                M._decode_remaining(bad)

    def test_decode_five_byte_encoding_is_malformed(self):
        for bad in ('ffffffff7f', 'ffffffff00', '8080808080'):
            with self.subTest(buf=bad), self.assertRaises(M.MqttError) as ctx:
                M._decode_remaining(bytes.fromhex(bad))
            self.assertIn('overlong', str(ctx.exception))

    def test_decode_non_minimal_encoding_tolerated(self):
        # 0x80 0x00 encodes 0 in two bytes; MQTT 3.1.1 leaves this to the receiver.
        self.assertEqual(M._decode_remaining(bytes.fromhex('8000')), (0, 2))


class ConnectCodec(unittest.TestCase):
    def test_protocol_name_and_level(self):
        raw = M.encode_connect('AB', 60)
        self.assertEqual(raw[:1], b'\x10')
        self.assertEqual(raw[2:4], b'\x00\x04')
        self.assertEqual(raw[4:10], b'MQTT\x04\x02')
        self.assertEqual(raw[10:12], b'\x00\x3c')

    def test_clean_session_flag(self):
        self.assertEqual(M.encode_connect('AB', 60, clean=True)[9], 0x02)
        self.assertEqual(M.encode_connect('AB', 60, clean=False)[9], 0x00)

    def test_username_and_password_flags(self):
        self.assertEqual(M.encode_connect('AB', 60, 'u')[9], 0x82)
        self.assertEqual(M.encode_connect('AB', 60, 'u', 'p')[9], 0xC2)
        self.assertEqual(M.encode_connect('AB', 60, None, 'p')[9], 0x42)

    def test_password_without_username_sets_an_invalid_flag_pair(self):
        # MQTT-3.1.2-22: if the username flag is 0 the password flag must also be 0.
        flags = M.encode_connect('AB', 60, None, 'p')[9]
        self.assertEqual(flags & 0x40, 0x40)
        self.assertEqual(flags & 0x80, 0x00)

    def test_connack_return_codes(self):
        for code in range(6):
            with self.subTest(code=code):
                self.assertEqual(M.decode_connack(bytes([0, code])), code)

    def test_connack_wrong_length_refused(self):
        for bad in (b'', b'\x00', b'\x00\x00\x00'):
            with self.subTest(bad=bad.hex()), self.assertRaises(M.MqttError):
                M.decode_connack(bad)


class PublishCodec(unittest.TestCase):
    def test_qos0_and_qos1_wire_format(self):
        self.assertEqual(M.encode_publish('a/b', b'hi', qos=0).hex(), '30070003612f626869')
        self.assertEqual(M.encode_publish('a/b', b'hi', qos=1, pktid=7).hex(), '32090003612f6200076869')

    def test_dup_and_retain_flags(self):
        self.assertEqual(M.encode_publish('a/b', b'hi', retain=True)[0], 0x31)
        self.assertEqual(M.encode_publish('a/b', b'hi', qos=1, pktid=1, retain=True)[0], 0x33)

    def test_qos2_refused_on_encode_and_decode(self):
        with self.assertRaises(M.MqttBlocked):
            M.encode_publish('a/b', b'hi', qos=2)
        with self.assertRaises(M.MqttError):
            M.decode_publish(b'\x00\x03a/b', 0x04)

    def test_decode_rejects_truncated_topic_and_body(self):
        for body, flags in ((b'\x00', 0x00), (b'\x00\x03a', 0x00), (b'\x00\x03a/b\x00', 0x02)):
            with self.subTest(body=body.hex(), flags=flags), self.assertRaises(M.MqttError):
                M.decode_publish(body, flags)

    def test_decode_returns_topic_payload_qos_pktid(self):
        self.assertEqual(M.decode_publish(bytes.fromhex('0003612f6200076869'), 0x02),
                         ('a/b', b'hi', 1, 7))
        self.assertEqual(M.decode_publish(bytes.fromhex('0003612f626869'), 0x00),
                         ('a/b', b'hi', 0, 0))

    def test_packet_id_never_zero_and_wraps(self):
        c = M.Client('127.0.0.1')
        self.assertEqual([c._next_id() for _ in range(3)], [1, 2, 3])
        c._pktid = 0xFFFE
        self.assertEqual([c._next_id() for _ in range(3)], [65535, 1, 2])


class SubscribeCodec(unittest.TestCase):
    def test_wire_format(self):
        self.assertEqual(M.encode_subscribe(1, [('a/b', 0)]).hex(), '820800010003612f6200')
        self.assertEqual(M.encode_subscribe(2, [('a/b', 1)]).hex(), '820800020003612f6201')

    def test_suback_refusal_raises(self):
        b = RawBroker(mode='subrefuse')
        self.addCleanup(b.close)
        c = client(b)
        c.connect()
        with self.assertRaises(M.MqttError) as ctx:
            c.subscribe('a/b')
        self.assertIn('refused subscription', str(ctx.exception))
        c.close()


# ----------------------------------------------------------------------------- topic semantics

class TopicFilters(unittest.TestCase):
    def test_single_level_wildcard(self):
        self.assertTrue(M.filter_match('a/+', 'a/b'))
        self.assertTrue(M.filter_match('+/+', 'a/b'))
        self.assertFalse(M.filter_match('a/+', 'a'))
        self.assertFalse(M.filter_match('a/+', 'a/b/c'))

    def test_multi_level_wildcard(self):
        self.assertTrue(M.filter_match('a/#', 'a/b'))
        self.assertTrue(M.filter_match('a/#', 'a/b/c'))
        self.assertTrue(M.filter_match('a/#', 'a'))          # MQTT-4.7.1-2
        self.assertTrue(M.filter_match('#', 'a/b'))
        self.assertFalse(M.filter_match('a/#/c', 'a/b/c'))   # '#' only as the last level

    def test_empty_levels(self):
        self.assertTrue(M.filter_match('a/+', 'a/'))         # '+' matches an empty level
        self.assertTrue(M.filter_match('+/+', '/a'))
        self.assertTrue(M.filter_match('a/#', 'a/'))

    def test_literal_levels_are_exact(self):
        self.assertFalse(M.filter_match('a/b+', 'a/bc'))
        self.assertFalse(M.filter_match('a/b', 'a/B'))

    def test_publish_topic_validation(self):
        for good in ('a', 'a/b', '/a', 'a//b', 'a' * 256):
            with self.subTest(good=good[:8]):
                self.assertEqual(M._check_topic(good), good)
        for bad in ('', 'a/+', 'a/#', '#', 'a\x01b', 'a' * 257, None, 7):
            with self.subTest(bad=repr(bad)[:12]), self.assertRaises(M.MqttBlocked):
                M._check_topic(bad)

    def test_subscribe_filter_rejects_empty_and_misplaced_multi_wildcard(self):
        c = M.Client('127.0.0.1')
        for bad in ('', 'a/#/b', 'a' * 300):
            with self.subTest(bad=bad[:10]), self.assertRaises(M.MqttBlocked):
                c.subscribe(bad)


class TopicFiltersSpecGap(unittest.TestCase):
    @unittest.expectedFailure
    def test_mqtt_4_7_2_1_sys_is_never_matched_by_a_leading_wildcard(self):
        # MQTT-4.7.2-1: a filter starting with '#' or '+' must not match a topic starting '$'.
        self.assertFalse(M.filter_match('#', '$SYS/broker/uptime'))
        self.assertFalse(M.filter_match('+/monitor', '$SYS/monitor'))
        self.assertTrue(M.filter_match('$SYS/#', '$SYS/broker'))   # explicit prefix still matches

    @unittest.expectedFailure
    def test_subscribe_rejects_multi_wildcard_not_at_a_level_boundary(self):
        # MQTT-4.7.1-2: '#' must be the last character and be preceded by '/'.
        c = M.Client('127.0.0.1')
        with self.assertRaises(M.MqttBlocked):
            c.subscribe('a/b#')

    @unittest.expectedFailure
    def test_subscribe_rejects_single_wildcard_inside_a_level(self):
        # MQTT-4.7.1-3: '+' must occupy an entire level.
        c = M.Client('127.0.0.1')
        with self.assertRaises(M.MqttBlocked):
            c.subscribe('a/+b')

    @unittest.expectedFailure
    def test_subscribe_rejects_nul_in_filter(self):
        c = M.Client('127.0.0.1')
        with self.assertRaises(M.MqttBlocked):
            c.subscribe('a\x00b')


class ConnackSpecGap(unittest.TestCase):
    @unittest.expectedFailure
    def test_connack_reserved_bits_must_be_zero(self):
        # MQTT-3.2.2-1: bits 7-1 of the acknowledge byte are reserved and must be 0.
        with self.assertRaises(M.MqttError):
            M.decode_connack(b'\x7f\x00')


# ----------------------------------------------------------------------------- live loopback

class Session(BrokerTest):
    def test_connect_subscribe_publish_qos1_round_trip(self):
        b = self.broker()
        c = client(b)
        c.connect()
        c.subscribe('a/b')
        c.publish('cmnd/x/Power', b'ON', qos=1)
        types = b.types()
        self.assertEqual(types[0], 1)                 # CONNECT
        self.assertEqual(types[1], 8)                 # SUBSCRIBE
        self.assertEqual(types[2], 3)                 # PUBLISH
        topic, payload, qos, pktid = M.decode_publish(b.of_type(3)[0][2], b.of_type(3)[0][1])
        self.assertEqual((topic, payload, qos), ('cmnd/x/Power', b'ON', 1))
        self.assertNotEqual(pktid, 0)
        c.close()
        self.assertIn(14, b.types())                  # DISCONNECT

    def test_publish_qos1_times_out_without_puback(self):
        b = self.broker(mode='nopuback')
        c = client(b)
        c.connect()
        with self.assertRaises(M.MqttError) as ctx:
            c.publish('a/b', b'x', qos=1, timeout=0.2)
        self.assertIn('PUBACK timeout', str(ctx.exception))
        c.close()

    def test_inbound_qos1_is_acknowledged(self):
        # broker pushes a QoS1 PUBLISH after CONNACK; the client must answer PUBACK
        frame = M.encode_publish('a/b', b'hello', qos=1, pktid=42)
        b = self.broker(push=[frame])
        c = client(b)
        c.connect()
        seen = c.poll(timeout=1.0)
        self.assertEqual(seen, [('a/b', b'hello')])
        pubacks = b.of_type(4)
        self.assertEqual([p[2].hex() for p in pubacks], ['002a'])
        c.close()

    def test_inbound_retained_qos0_is_cached(self):
        frame = M.encode_publish('a/b', b'v1', retain=True)
        b = self.broker(push=[frame])
        c = client(b)
        c.connect()
        c.poll(timeout=1.0)
        self.assertEqual(c.cached('a/b'), b'v1')
        c.close()

    def test_connack_return_codes_surface_as_errors(self):
        for code, text in ((1, 'protocol version'), (2, 'client id'), (3, 'broker unavailable'),
                           (4, 'username or password'), (5, 'not authorized')):
            with self.subTest(code=code):
                b = RawBroker(mode='connack:%d' % code)
                self.addCleanup(b.close)
                c = client(b)
                with self.assertRaises(M.MqttError) as ctx:
                    c.connect()
                self.assertIn(text, str(ctx.exception))
                self.assertIsNone(c.sock)

    def test_reconnect_resubscribes_tracked_filters(self):
        b = self.broker()
        c = client(b)
        c.connect()
        c.subscribe('a/b')
        c.subscribe('c/+')
        c.close()
        c.connect()
        self.assertTrue(b.wait_for(8, 4), 'second generation never subscribed')
        filters = []
        for _t, _f, body in b.of_type(8):
            ln = int.from_bytes(body[2:4], 'big')
            filters.append(body[4:4 + ln].decode())
        self.assertEqual(filters, ['a/b', 'c/+', 'a/b', 'c/+'])
        generations = [f[0] for f in b.frames if f[1] == 8]
        self.assertEqual(generations, [1, 1, 2, 2])
        c.close()

    def test_cached_max_age(self):
        clock = [100.0]
        c = M.Client('127.0.0.1', clock=lambda: clock[0])
        self.assertIsNone(c.cached('t'))
        c.cache['t'] = (b'v', 100.0)
        self.assertEqual(c.cached('t', max_age=5), b'v')
        clock[0] = 104.9
        self.assertEqual(c.cached('t', max_age=5), b'v')
        clock[0] = 105.1
        self.assertIsNone(c.cached('t', max_age=5))

    def test_keepalive_pingreq_after_idle(self):
        clock = [0.0]
        b = self.broker()
        c = M.Client('127.0.0.1', port=b.port, keepalive=10, timeout=1.0, clock=lambda: clock[0])
        c.connect()
        clock[0] = 5.0
        c.poll(timeout=0.05)
        self.assertNotIn(12, b.types())
        clock[0] = 11.0
        c.poll(timeout=0.05)
        self.assertIn(12, b.types())
        c.close()

    def test_non_local_broker_refused_before_any_socket(self):
        for host in ('broker.example.com', '8.8.8.8', 'mqtt://x@1.2.3.4', ''):
            with self.subTest(host=host), self.assertRaises(M.MqttBlocked):
                M.Client(host)

    def test_oversized_packet_refused(self):
        frame = b'\x30' + M._encode_remaining(M.MAX_PACKET + 8) + b'x' * (M.MAX_PACKET + 8)
        b = self.broker(push=[frame])
        c = client(b)
        c.connect()
        with self.assertRaises(M.MqttError) as ctx:
            c.poll(timeout=2.0)
        self.assertIn('packet too large', str(ctx.exception))
        c.close()


class SessionSpecGap(BrokerTest):
    @unittest.expectedFailure
    def test_five_byte_remaining_length_rejected_on_the_wire(self):
        b = self.broker(push=[bytes.fromhex('30ffffffff7f')])
        c = client(b)
        c.connect()
        with self.assertRaises(M.MqttError):
            c.poll(timeout=1.0)
        c.close()

    @unittest.expectedFailure
    def test_reconnect_does_not_reuse_a_stale_read_buffer(self):
        # A partial read on the previous connection must not be parsed as the next CONNACK.
        b = RawBroker(mode='silent', hold=0.6)
        self.addCleanup(b.close)
        c = client(b)
        c._buf += b'\x20\x02\x00\x00'          # left over from an earlier, failed session
        with self.assertRaises(M.MqttError):
            c.connect()                         # broker sent nothing at all
        c.close()

    @unittest.expectedFailure
    def test_four_byte_remaining_length_parses_when_fragmented(self):
        b = self.broker(push=[b'\x30', b'\xff', b'\xff', b'\xff', b'\x7f'], gap=0.03, hold=1.0)
        c = client(b)
        c.connect()
        with self.assertRaises(M.MqttError) as ctx:
            c.poll(timeout=1.0)                 # must fail with 'packet too large', not 'bad remaining length'
        self.assertIn('packet too large', str(ctx.exception))
        c.close()


if __name__ == '__main__':
    unittest.main()
