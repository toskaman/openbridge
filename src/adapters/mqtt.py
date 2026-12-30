"""MQTT gateway: Tasmota, Shelly Gen1 and Zigbee2MQTT devices over a local broker.

Transport: an MQTT 3.1.1 subset over TCP (CONNECT / SUBSCRIBE / PUBLISH QoS 0-1 / PING),
LAN-only broker with optional username/password. No TLS (documented LAN-only, like the
v4 BridgeWindows link), no QoS 2, no retained-store serving. The client is synchronous and
poll-based (no threads): typed devices poll-verify every write against the state topics.

Conventions (each covered by loopback tests against a fake broker):
- Tasmota: `tele/<t>/STATE` ({"POWER": "ON", "Dimmer": 80}), `stat/<t>/POWER`,
  `stat/<t>/RESULT`, writes to `cmnd/<t>/Power|Dimmer`. Update/Reset/Config have no
  transport path and are refused by policy.
- Shelly Gen1: `shellies/<id>/relay/<n>` with `<n>/command` for writes, `<n>/power` watts.
- Zigbee2MQTT: `zigbee2mqtt/<name>` JSON state, writes to `zigbee2mqtt/<name>/set`.

Discovery subscribes to `tele/+/STATE`, `shellies/+/relay/+` and `zigbee2mqtt/+` for a bounded
time; see `discover()` and `src/fabric/mqtt_ingest.py`. Status: emulator (fake-broker) only.
"""
import json
import math
import socket
import time

MAX_PACKET = 256 * 1024
MAX_TOPIC = 256
MAX_CACHE = 512
CONNECT_TIMEOUT = 5.0


class MqttError(OSError):
    pass


class MqttBlocked(PermissionError):
    """Refused before anything was sent (policy, bad host, bad topic)."""


def _encode_str(s):
    raw = s.encode('utf-8')
    if len(raw) > 0xFFFF:
        raise MqttBlocked('MQTT string too long')
    return len(raw).to_bytes(2, 'big') + raw


def _encode_remaining(n):
    if not 0 <= n <= 268435455:
        raise MqttBlocked('MQTT length out of range')
    out = bytearray()
    while True:
        b = n % 128
        n //= 128
        out.append(b | (0x80 if n else 0))
        if not n:
            return bytes(out)


def _decode_remaining(buf, pos=0):
    n, mult, i = 0, 1, pos
    for _ in range(4):
        if i >= len(buf):
            raise MqttError('truncated remaining length')
        b = buf[i]
        i += 1
        n += (b & 0x7F) * mult
        mult *= 128
        if not b & 0x80:
            return n, i
    raise MqttError('overlong remaining length')


def _encode_bytes(raw):
    if isinstance(raw, dict):
        raw = json.dumps(raw)
    if isinstance(raw, str):
        raw = raw.encode('utf-8')
    raw = bytes(raw or b'')
    if len(raw) > 0xFFFF:
        raise MqttBlocked('MQTT payload too long')
    return len(raw).to_bytes(2, 'big') + raw


def _packet(ptype, flags, body):
    return bytes([(ptype << 4) | flags]) + _encode_remaining(len(body)) + body


def encode_connect(client_id, keepalive=30, username=None, password=None, clean=True,
                   will_topic=None, will_payload=b'', will_qos=0, will_retain=False):
    flags = (0x80 if username is not None else 0) | (0x40 if password is not None else 0) \
        | (0x02 if clean else 0)
    if will_topic is not None:
        if will_qos not in (0, 1, 2):
            raise MqttBlocked('invalid MQTT will QoS %r' % (will_qos,))
        _check_topic(will_topic)
        flags |= 0x04 | ((will_qos & 3) << 3) | (0x20 if will_retain else 0)
    body = _encode_str('MQTT') + bytes([4, flags]) + int(keepalive).to_bytes(2, 'big') \
        + _encode_str(client_id)
    if will_topic is not None:
        body += _encode_str(will_topic) + _encode_bytes(will_payload)
    if username is not None:
        body += _encode_str(username)
    if password is not None:
        body += _encode_str(password)
    return _packet(1, 0, body)


def decode_connack(body):
    if len(body) != 2:
        raise MqttError('bad CONNACK')
    return body[1]


CONNACK_REASONS = {1: 'unacceptable protocol version', 2: 'client id rejected',
                   3: 'broker unavailable', 4: 'bad username or password', 5: 'not authorized'}


def encode_subscribe(pktid, topics):
    body = int(pktid).to_bytes(2, 'big')
    for filt, qos in topics:
        body += _encode_str(filt) + bytes([qos])
    return _packet(8, 0x02, body)


def encode_publish(topic, payload, qos=0, pktid=0, retain=False):
    if qos not in (0, 1):
        raise MqttBlocked('only QoS 0-1 supported')
    if isinstance(payload, dict):
        payload = json.dumps(payload)
    if isinstance(payload, str):
        payload = payload.encode('utf-8')
    body = _encode_str(topic)
    if qos:
        body += int(pktid or 1).to_bytes(2, 'big')
    return _packet(3, (qos << 1) | (1 if retain else 0), body + bytes(payload))


def encode_puback(pktid):
    return _packet(4, 0, int(pktid).to_bytes(2, 'big'))


PINGREQ, PINGRESP, DISCONNECT = b'\xc0\x00', b'\xd0\x00', b'\xe0\x00'


def decode_publish(body, flags):
    """(topic, payload bytes, qos, pktid). QoS 2 is refused (never negotiated)."""
    qos = (flags & 0x06) >> 1
    if qos == 2:
        raise MqttError('QoS 2 not supported')
    if len(body) < 2:
        raise MqttError('truncated PUBLISH')
    ln = int.from_bytes(body[:2], 'big')
    if len(body) < 2 + ln + (2 if qos else 0):
        raise MqttError('truncated PUBLISH')
    topic = body[2:2 + ln].decode('utf-8', 'replace')
    pos = 2 + ln
    pktid = 0
    if qos:
        pktid = int.from_bytes(body[pos:pos + 2], 'big')
        pos += 2
    return topic, bytes(body[pos:]), qos, pktid


def filter_match(filt, topic):
    """MQTT wildcard match (+ single level, # multi level, only as last level)."""
    fp, tp = filt.split('/'), topic.split('/')
    for i, f in enumerate(fp):
        if f == '#':
            return i == len(fp) - 1
        if i >= len(tp):
            return False
        if f != '+' and f != tp[i]:
            return False
    return len(fp) == len(tp)


def _check_topic(topic):
    if not isinstance(topic, str) or not topic or len(topic) > MAX_TOPIC or '+' in topic or '#' in topic \
            or any(ord(c) < 32 for c in topic):
        raise MqttBlocked('bad publish topic %r' % (topic,))
    return topic


class Client:
    """Synchronous poll-based MQTT client (no threads). Call poll()/spin() to receive."""

    def __init__(self, host, port=1883, username=None, password=None, client_id=None, keepalive=30,
                 timeout=CONNECT_TIMEOUT, clock=time.monotonic,
                 will_topic=None, will_payload=b'', will_qos=0, will_retain=False):
        from ..fabric import netguard
        if not netguard.local_host(host):
            raise MqttBlocked('refusing non-local MQTT broker %r' % (host,))
        self.host, self.port = host, int(port)
        self.username, self.password = username, password
        self.client_id = client_id or 'openbridge-%d' % (int(clock() * 1000) % 100000)
        self.keepalive, self.timeout, self.clock = keepalive, timeout, clock
        self.will_topic = will_topic
        self.will_payload = will_payload
        self.will_qos = will_qos
        self.will_retain = will_retain
        self.sock, self._buf = None, bytearray()
        self.subs = {}            # filter -> qos
        self.cache = {}           # topic -> (payload bytes, monotonic ts)
        self._pktid = 0
        self._puback = {}         # pktid -> Event-less flag set
        self._pending_subs = {}   # pktid -> filter (SUBACK tracking)
        self._last_sent = clock()

    def _next_id(self):
        self._pktid = (self._pktid % 0xFFFF) + 1
        return self._pktid

    def connect(self, will_topic=None, will_payload=None, will_qos=None, will_retain=None):
        wt = self.will_topic if will_topic is None else will_topic
        wp = self.will_payload if will_payload is None else will_payload
        wq = self.will_qos if will_qos is None else will_qos
        wr = self.will_retain if will_retain is None else will_retain
        try:
            self.sock = socket.create_connection((self.host, self.port), timeout=self.timeout)
            self.sock.settimeout(self.timeout)
            self._send(encode_connect(
                self.client_id, self.keepalive, self.username, self.password,
                will_topic=wt, will_payload=wp, will_qos=wq, will_retain=wr,
            ))
            ptype, _, body = self._read_packet()
        except (OSError, ValueError) as e:
            self.close()
            raise MqttError('MQTT connect to %s:%d failed: %s' % (self.host, self.port, e)) from None
        if ptype != 2:
            self.close()
            raise MqttError('expected CONNACK, got packet %d' % ptype)
        code = decode_connack(body)
        if code:
            self.close()
            raise MqttError('broker refused: %s' % CONNACK_REASONS.get(code, code))
        for filt, qos in self.subs.items():
            self._resub(filt, qos)
        return True

    def _resub(self, filt, qos):
        pid = self._next_id()
        self._pending_subs[pid] = filt
        self._send(encode_subscribe(pid, [(filt, qos)]))
        return pid

    def close(self):
        s, self.sock = self.sock, None
        if s is not None:
            try:
                s.sendall(DISCONNECT)
            except OSError:
                pass
            try:
                s.close()
            except OSError:
                pass

    def _send(self, data):
        if self.sock is None:
            raise MqttError('not connected')
        try:
            self.sock.sendall(data)
        except OSError as e:
            raise MqttError('send failed: %s' % e) from None
        self._last_sent = self.clock()

    def _fill(self, want, deadline):
        while len(self._buf) < want:
            if self.clock() >= deadline:
                raise MqttError('read timeout')
            try:
                chunk = self.sock.recv(65536)
            except socket.timeout:
                raise MqttError('read timeout') from None
            except OSError as e:
                raise MqttError('connection lost: %s' % e) from None
            if not chunk:
                raise MqttError('broker closed the connection')
            self._buf += chunk
            if len(self._buf) > MAX_PACKET + 5:
                raise MqttError('packet too large')

    def _read_packet(self, timeout=None):
        if self.sock is None:
            raise MqttError('not connected')
        deadline = self.clock() + (self.timeout if timeout is None else timeout)
        self._fill(2, deadline)
        ptype, flags = self._buf[0] >> 4, self._buf[0] & 0x0F
        # Remaining length may straddle reads: parse incrementally (at most 4 bytes).
        for _ in range(3):
            try:
                ln, hlen = _decode_remaining(bytes(self._buf[1:5]), 0)
                break
            except MqttError:
                self._fill(len(self._buf) + 1, deadline)
        else:
            raise MqttError('bad remaining length')
        self._fill(1 + hlen + ln, deadline)
        body = bytes(self._buf[1 + hlen:1 + hlen + ln])
        del self._buf[:1 + hlen + ln]
        return ptype, flags, body

    def subscribe(self, filt, qos=0):
        if not isinstance(filt, str) or not filt or '#' in filt[:-1] or len(filt) > MAX_TOPIC:
            raise MqttBlocked('bad subscribe filter %r' % (filt,))
        self.subs[filt] = qos
        if self.sock is not None:
            pid = self._resub(filt, qos)
            # Drain until this subscription's SUBACK lands (bounded at the previous 0.3 s
            # window): the broker applies the sub and starts delivering retained messages,
            # and poll() caches any publish that beats the SUBACK. Waiting the full window
            # unconditionally cost a fixed 0.3 s per filter even when the SUBACK (and any
            # retained messages) arrived within milliseconds.
            for _ in range(6):
                if pid not in self._pending_subs:
                    break
                self.poll(timeout=0.05)

    def publish(self, topic, payload, qos=0, timeout=5.0, retain=False):
        _check_topic(topic)
        pktid = self._next_id() if qos else 0
        self._send(encode_publish(topic, payload, qos, pktid, retain=retain))
        if qos:
            self._puback[pktid] = False
            end = self.clock() + timeout
            while not self._puback.get(pktid):
                if self.clock() >= end:
                    raise MqttError('PUBACK timeout')
                self.poll(timeout=0.2)

    def poll(self, timeout=0.2):
        """Process incoming packets for up to timeout seconds. Returns [(topic, payload)]."""
        if self.sock is None:
            raise MqttError('not connected')
        # Only what we send counts: the broker drops a client silent for 1.5 x keepalive, even while it
        # receives a steady stream of messages. Half the interval leaves room for a late poll.
        if self.keepalive and self.clock() - self._last_sent >= self.keepalive / 2:
            self._send(PINGREQ)
        end, out = self.clock() + timeout, []
        while True:
            self.sock.settimeout(max(0.05, end - self.clock()))
            try:
                ptype, flags, body = self._read_packet(timeout=max(0.05, end - self.clock()))
            except MqttError as e:
                if 'timeout' in str(e).lower():
                    return out
                raise
            if ptype == 3:
                topic, payload, qos, pktid = decode_publish(body, flags)
                if qos == 1:
                    self._send(encode_puback(pktid))
                self.cache[topic] = (payload, self.clock())
                while len(self.cache) > MAX_CACHE:
                    self.cache.pop(next(iter(self.cache)))
                out.append((topic, payload))
            elif ptype == 9:                            # SUBACK
                if len(body) >= 2:
                    pid = int.from_bytes(body[:2], 'big')
                    filt = self._pending_subs.pop(pid, None)
                    if any(c == 0x80 for c in body[2:]):
                        raise MqttError('broker refused subscription %r' % (filt,))
            elif ptype == 4 and len(body) == 2:
                self._puback[int.from_bytes(body, 'big')] = True
            elif ptype == 13:
                pass                                    # PINGRESP
            if self.clock() >= end:
                return out

    def spin(self, seconds):
        """Poll for a while (discovery). Returns [(topic, payload)] seen."""
        out, end = [], self.clock() + seconds
        while self.clock() < end:
            out += self.poll(timeout=max(0.1, end - self.clock()))
        return out

    def cached(self, topic, max_age=30.0):
        """Last payload for a topic, or None when absent or stale. Pass max_age=None for deep-sleeping sensors."""
        hit = self.cache.get(topic)
        if hit is None:
            return None
        if max_age is not None and self.clock() - hit[1] > max_age:
            return None
        return hit[0]


# ---------- typed devices (kit-shaped: READ / WRITABLE / COMMANDS / POLICY) ----------

POLICY = {('firmware', '*'): 'Firmware is never changed by OpenBridge.',
          ('update', '*'): 'OTA updates are never triggered by OpenBridge.',
          ('reset', '*'): 'OpenBridge never resets a device.',
          ('configuration', '*'): 'Device configuration is never changed by OpenBridge.'}

VERIFY_S = 6.0


def _json(payload):
    try:
        doc = json.loads(bytes(payload).decode('utf-8'))
    except (ValueError, UnicodeDecodeError):
        return None
    return doc if isinstance(doc, dict) else None


def _onoff(text):
    s = (text or '').strip().lower()
    if s in ('on', 'true', '1'):
        return 'on'
    if s in ('off', 'false', '0'):
        return 'off'
    return None


class _Device:
    READ, WRITABLE, COMMANDS = {}, {}, {}

    def __init__(self, client):
        self.client = client
        self._before = {}
        self._subbed = False

    def _ensure_subs(self):
        raise NotImplementedError

    def _read_state(self):
        raise NotImplementedError

    def _write(self, name, value):
        raise NotImplementedError

    def _run_command(self, name, value):
        raise NotImplementedError

    def facts(self):
        self._ensure_subs()
        state = self._read_state()
        return [{'name': k, 'value': state[k], 'unit': unit} for k, unit in self.READ.items() if k in state]

    def _refusal(self, name, value):
        reason = POLICY.get((name, '*'))
        if reason:
            return reason
        if isinstance(value, (str, int, float, bool, type(None))):
            return POLICY.get((name, value))
        return None

    def set_reversible(self, name, value):
        reason = self._refusal(name, value)
        if reason:
            raise MqttBlocked(reason)
        if name not in self.WRITABLE or value not in self.WRITABLE[name]:
            raise MqttBlocked('%s=%r is not an allowed setting' % (name, value))
        if name in self._before:
            raise MqttBlocked('this setting has a pending Undo; undo it before changing it again')
        self._ensure_subs()
        before = self._read_state()
        if name not in before:
            raise MqttBlocked('the device does not report %s' % name)
        self._write(name, value)
        after = self._await(name, value)
        verified = after == value
        if verified:
            self._before[name] = before[name]
        return {'setting': name, 'before': before[name], 'after': after, 'verified': verified, 'reversible': True}

    def _await(self, name, value, timeout=None):
        end = self.client.clock() + (VERIFY_S if timeout is None else timeout)
        while self.client.clock() < end:
            self.client.poll(timeout=0.2)
            if self._read_state().get(name) == value:
                return value
        return self._read_state().get(name)

    def undo(self, name):
        if name not in self._before:
            raise MqttBlocked('nothing to undo for %s' % name)
        target = self._before[name]
        self._write(name, target)
        now = self._await(name, target)
        if now == target:
            self._before.pop(name)
        return {'setting': name, 'restored': now, 'exact': now == target}

    def command(self, name, value=None):
        reason = self._refusal(name, value)
        if reason:
            raise MqttBlocked(reason)
        if name not in self.COMMANDS or (self.COMMANDS[name] is None and value is not None) \
                or (self.COMMANDS[name] is not None and value not in self.COMMANDS[name]):
            raise MqttBlocked('%s is not an allowed command' % name)
        self._ensure_subs()
        self._run_command(name, value)
        return {'command': name, 'value': value, 'verified': None, 'reversible': False}


class TasmotaDevice(_Device):
    """Tasmota plug or dimmer: tele/<t>/STATE + stat/<t>/# reads, cmnd/<t>/# writes."""

    READ = {'power': '', 'brightness': '%'}
    WRITABLE = {'power': ('on', 'off'), 'brightness': tuple(range(0, 101))}
    COMMANDS = {'toggle': None}

    def __init__(self, client, topic):
        super().__init__(client)
        if not topic or '/' in topic or '+' in topic or '#' in topic or len(topic) > 64:
            raise MqttBlocked('bad Tasmota topic %r' % (topic,))
        self.topic = topic

    def _ensure_subs(self):
        if not self._subbed:
            self.client.subscribe('tele/%s/STATE' % self.topic)
            self.client.subscribe('stat/%s/POWER' % self.topic)
            self.client.subscribe('stat/%s/RESULT' % self.topic)
            self._subbed = True

    def _read_state(self):
        self.client.poll(timeout=0.3)
        state = {}
        power = self.client.cached('stat/%s/POWER' % self.topic)
        if power is not None:
            onoff = _onoff(power.decode('utf-8', 'replace'))
            if onoff:
                state['power'] = onoff
        result = self.client.cached('stat/%s/RESULT' % self.topic)
        doc = _json(result) if result is not None else None
        if doc:
            onoff = _onoff(str(doc.get('POWER', '')))
            if onoff:
                state['power'] = onoff
            if 'Dimmer' in doc:
                try:
                    state['brightness'] = max(0, min(100, int(doc['Dimmer'])))
                except (TypeError, ValueError):
                    pass
        tele = self.client.cached('tele/%s/STATE' % self.topic)
        doc = _json(tele) if tele is not None else None
        if doc:
            state.setdefault('power', _onoff(str(doc.get('POWER', ''))) or state.get('power'))
            if 'Dimmer' in doc and 'brightness' not in state:
                try:
                    state['brightness'] = max(0, min(100, int(doc['Dimmer'])))
                except (TypeError, ValueError):
                    pass
            state = {k: v for k, v in state.items() if v is not None}
        return state

    def _write(self, name, value):
        if name == 'power':
            self.client.publish('cmnd/%s/Power' % self.topic, 'ON' if value == 'on' else 'OFF', qos=1)
        elif name == 'brightness':
            self.client.publish('cmnd/%s/Dimmer' % self.topic, str(value), qos=1)

    def _run_command(self, name, value):
        self.client.publish('cmnd/%s/Power' % self.topic, 'TOGGLE', qos=1)


class ShellyRelay(_Device):
    """Shelly Gen1 relay (+ watts on plugs/meters): shellies/<id>/..."""

    READ = {'power': '', 'watts': 'W'}
    WRITABLE = {'power': ('on', 'off')}
    COMMANDS = {'toggle': None}

    def __init__(self, client, shelly_id, index=0):
        super().__init__(client)
        if not shelly_id or '/' in shelly_id or len(shelly_id) > 64:
            raise MqttBlocked('bad Shelly id %r' % (shelly_id,))
        self.sid, self.index = shelly_id, int(index)

    def _ensure_subs(self):
        if not self._subbed:
            self.client.subscribe('shellies/%s/relay/%d' % (self.sid, self.index))
            self.client.subscribe('shellies/%s/relay/%d/power' % (self.sid, self.index))
            self._subbed = True

    def _read_state(self):
        self.client.poll(timeout=0.3)
        state = {}
        power = self.client.cached('shellies/%s/relay/%d' % (self.sid, self.index))
        if power is not None:
            onoff = _onoff(power.decode('utf-8', 'replace'))
            if onoff:
                state['power'] = onoff
        watts = self.client.cached('shellies/%s/relay/%d/power' % (self.sid, self.index))
        if watts is not None:
            try:
                state['watts'] = round(float(watts.decode('utf-8', 'replace')), 1)
            except ValueError:
                pass
        return state

    def _write(self, name, value):
        self.client.publish('shellies/%s/relay/%d/command' % (self.sid, self.index),
                            'on' if value == 'on' else 'off', qos=1)

    def _run_command(self, name, value):
        self.client.publish('shellies/%s/relay/%d/command' % (self.sid, self.index), 'toggle', qos=1)


class _FloatRange:
    """Closed numeric interval for WRITABLE membership checks (rejects booleans/non-finite)."""

    def __init__(self, low, high):
        self.low = float(low)
        self.high = float(high)

    def __contains__(self, value):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return False
        fval = float(value)
        return math.isfinite(fval) and self.low <= fval <= self.high


Z2M_EXPOSE_TYPES = ('light', 'switch', 'sensor', 'climate', 'cover')
_Z2M_ACTUATOR_EXPOSES = frozenset(('light', 'switch', 'climate', 'cover'))
_Z2M_SENSOR_PROPERTIES = frozenset((
    'temperature', 'humidity', 'occupancy', 'presence', 'contact',
    'illuminance', 'illuminance_lux', 'illumination', 'battery',
    'voltage', 'pressure', 'power', 'energy', 'current', 'co2',
    'pm25', 'pm10', 'voc', 'water_leak', 'smoke', 'gas', 'vibration',
    'soil_moisture', 'local_temperature', 'lux', 'noise',
))
_Z2M_SET_STATES = frozenset(('ON', 'OFF', 'TOGGLE', 'OPEN', 'CLOSE', 'STOP'))
_Z2M_SYSTEM_MODES = ('off', 'heat', 'cool', 'auto', 'dry', 'fan_only')
_Z2M_SET_ALLOWLIST = frozenset((
    'state', 'brightness', 'color_temp', 'color', 'position', 'tilt',
    'occupied_heating_setpoint', 'occupied_cooling_setpoint',
    'system_mode', 'preset', 'fan_mode', 'transition',
))
_Z2M_COLOR_KEYS = frozenset(('x', 'y', 'r', 'g', 'b', 'h', 's', 'hue', 'saturation', 'hex'))


def _valid_z2m_name(name):
    return isinstance(name, str) and bool(name) and name != 'bridge' and '/' not in name \
        and '+' not in name and '#' not in name and len(name) <= 64 \
        and not any(ord(c) < 32 for c in name)


def _z2m_value_matches(actual, expected):
    if actual is None:
        return False
    if isinstance(expected, str):
        return isinstance(actual, str) and actual.strip().upper() == expected.strip().upper()
    if isinstance(expected, bool):
        return isinstance(actual, bool) and actual is expected
    if isinstance(expected, (int, float)):
        if isinstance(actual, bool) or not isinstance(actual, (int, float)):
            return False
        return abs(float(actual) - float(expected)) <= 0.05
    if isinstance(expected, dict):
        if not isinstance(actual, dict):
            return False
        return all(k in actual and _z2m_value_matches(actual[k], v) for k, v in expected.items())
    return actual == expected


def _feature_access(feat, default_access):
    if isinstance(feat.get('access'), int) and not isinstance(feat.get('access'), bool):
        return feat['access']
    sub = feat.get('features')
    if isinstance(sub, list) and sub:
        mask = 0
        for item in sub:
            if isinstance(item, dict) and isinstance(item.get('access'), int) and not isinstance(item.get('access'), bool):
                mask |= item['access']
        if mask:
            return mask
    return default_access


def _extract_feature_meta(feat, expose_kind, access):
    meta = {
        'type': str(feat.get('type') or '').strip().lower(),
        'expose': expose_kind,
        'access': access,
    }
    for key in ('unit', 'value_min', 'value_max', 'value_step', 'values', 'value_on', 'value_off', 'value_toggle'):
        if key in feat and feat[key] is not None:
            meta[key] = feat[key]
    return meta


def parse_z2m_bridge_devices(payload):
    """Parse a `zigbee2mqtt/bridge/devices` JSON payload into normalized real device records.

    Skips coordinators, disabled/unsupported entries, and invalid names. Extracts
    `friendly_name`, `ieee_address`, `exposes` (`light`, `switch`, `sensor`, `climate`, `cover`),
    `capabilities`, `readable`, `writable`, `features`, and `family` (`z2m` or `z2m_sensor`).
    """
    if isinstance(payload, list):
        raw_list = payload
    else:
        try:
            text = payload if isinstance(payload, str) else bytes(payload).decode('utf-8')
            raw_list = json.loads(text)
        except (TypeError, ValueError, UnicodeDecodeError):
            return []
    if not isinstance(raw_list, list):
        return []

    devices = []
    seen_names = set()
    for item in raw_list:
        if not isinstance(item, dict):
            continue
        dev_type = str(item.get('type') or '').strip()
        if dev_type.lower() == 'coordinator':
            continue
        if item.get('disabled') is True or item.get('supported') is False:
            continue
        friendly_name = item.get('friendly_name')
        if not _valid_z2m_name(friendly_name) or friendly_name.lower() == 'coordinator' or friendly_name in seen_names:
            continue
        ieee_raw = item.get('ieee_address')
        ieee_address = ieee_raw.strip() if isinstance(ieee_raw, str) else ''

        definition = item.get('definition') if isinstance(item.get('definition'), dict) else {}
        raw_exposes = definition.get('exposes')
        if not isinstance(raw_exposes, list):
            raw_exposes = item.get('exposes') if isinstance(item.get('exposes'), list) else []

        exposes = []
        capabilities = []
        readable = []
        writable = []
        features = {}

        def _add_unique(lst, val):
            if val and val not in lst:
                lst.append(val)

        def _record_feature(feat, expose_kind, default_access):
            prop = feat.get('property') or feat.get('name')
            if not isinstance(prop, str) or not prop.strip() or len(prop) > 64:
                return
            prop = prop.strip()
            access = _feature_access(feat, default_access)
            features[prop] = _extract_feature_meta(feat, expose_kind, access)
            _add_unique(capabilities, prop)
            if access & 1:
                _add_unique(readable, prop)
            if access & 2:
                _add_unique(writable, prop)

        for exp in raw_exposes:
            if not isinstance(exp, dict):
                continue
            etype = str(exp.get('type') or '').strip().lower()
            if etype in _Z2M_ACTUATOR_EXPOSES:
                _add_unique(exposes, etype)
                sub_features = exp.get('features')
                if isinstance(sub_features, list):
                    for feat in sub_features:
                        if isinstance(feat, dict):
                            prop_hint = feat.get('property') or feat.get('name')
                            default_acc = 7 if prop_hint in _Z2M_SET_ALLOWLIST else 1
                            _record_feature(feat, etype, default_acc)
            elif etype == 'sensor':
                _add_unique(exposes, 'sensor')
                sub_features = exp.get('features')
                if isinstance(sub_features, list) and sub_features:
                    for feat in sub_features:
                        if isinstance(feat, dict):
                            _record_feature(feat, 'sensor', 1)
                else:
                    _record_feature(exp, 'sensor', 1)
            elif etype in ('numeric', 'binary', 'enum', 'text', 'composite'):
                prop = exp.get('property') or exp.get('name')
                if not isinstance(prop, str) or not prop.strip():
                    continue
                prop = prop.strip()
                access = _feature_access(exp, 1)
                if (access & 2) == 0 and prop in _Z2M_SENSOR_PROPERTIES:
                    _add_unique(exposes, 'sensor')
                    _record_feature(exp, 'sensor', access)
                else:
                    _record_feature(exp, 'diagnostic' if prop == 'linkquality' else etype, access)

        if not exposes and readable and not writable:
            _add_unique(exposes, 'sensor')

        has_actuator = any(e in _Z2M_ACTUATOR_EXPOSES for e in exposes) \
            or any(p in _Z2M_SET_ALLOWLIST for p in writable)
        family = 'z2m' if has_actuator else 'z2m_sensor'

        seen_names.add(friendly_name)
        devices.append({
            'friendly_name': friendly_name,
            'ieee_address': ieee_address,
            'device_type': dev_type,
            'model': str(definition.get('model') or item.get('model_id') or ''),
            'vendor': str(definition.get('vendor') or item.get('manufacturer') or ''),
            'description': str(definition.get('description') or ''),
            'exposes': exposes,
            'capabilities': capabilities,
            'readable': readable,
            'writable': writable,
            'features': features,
            'family': family,
        })

    return sorted(devices, key=lambda d: d['friendly_name'])


def discover_z2m_bridge_devices(client, seconds=1.0):
    """Subscribe to `zigbee2mqtt/bridge/devices` and return parsed real Zigbee2MQTT devices."""
    t0 = client.clock()
    client.subscribe('zigbee2mqtt/bridge/devices')
    end = t0 + seconds
    while True:
        hit = client.cache.get('zigbee2mqtt/bridge/devices')
        if hit is not None and hit[1] >= t0:
            return parse_z2m_bridge_devices(hit[0])
        if client.clock() >= end:
            break
        client.poll(timeout=min(0.2, max(0.05, end - client.clock())))
    hit = client.cache.get('zigbee2mqtt/bridge/devices')
    if hit is not None and hit[1] >= t0:
        return parse_z2m_bridge_devices(hit[0])
    return []


class Zigbee2MqttDevice(_Device):
    """Zigbee2MQTT actuator (light/switch/climate/cover): zigbee2mqtt/<name> state + .../set writes."""

    READ = {
        'power': '',
        'brightness': '%',
        'color_temp': 'mired',
        'position': '%',
        'occupied_heating_setpoint': 'C',
        'local_temperature': 'C',
        'system_mode': '',
    }
    WRITABLE = {
        'power': ('on', 'off'),
        'brightness': tuple(range(0, 101)),
        'color_temp': tuple(range(50, 1001)),
        'position': tuple(range(0, 101)),
        'occupied_heating_setpoint': _FloatRange(5.0, 35.0),
        'system_mode': _Z2M_SYSTEM_MODES,
    }
    COMMANDS = {'toggle': None, 'open': None, 'close': None, 'stop': None}

    def __init__(self, client, name, ieee_address=None, exposes=None, features=None):
        super().__init__(client)
        if not _valid_z2m_name(name):
            raise MqttBlocked('bad Zigbee2MQTT name %r' % (name,))
        self.name = name
        self.friendly_name = name
        self.ieee_address = ieee_address
        self.exposes = tuple(exposes) if exposes else ()
        self.features = dict(features) if isinstance(features, dict) else {}

    def _ensure_subs(self):
        if not self._subbed:
            self.client.subscribe('zigbee2mqtt/%s' % self.name)
            self._subbed = True

    def _read_raw_state(self, poll_timeout=0.3):
        if poll_timeout and poll_timeout > 0:
            self.client.poll(timeout=poll_timeout)
        raw = self.client.cached('zigbee2mqtt/%s' % self.name)
        doc = _json(raw) if raw is not None else None
        return doc if doc is not None else {}

    def _read_state(self):
        doc = self._read_raw_state(poll_timeout=0.3)
        if not doc:
            return {}
        state = {}
        onoff = _onoff(str(doc.get('state', '')))
        if onoff:
            state['power'] = onoff
        if 'brightness' in doc:
            try:
                state['brightness'] = max(0, min(100, int(round(float(doc['brightness']) * 100 / 254))))
            except (TypeError, ValueError):
                pass
        if 'color_temp' in doc:
            val = _bounded_int(doc['color_temp'], 50, 1000)
            if val is not None:
                state['color_temp'] = val
        if 'position' in doc:
            val = _bounded_int(doc['position'], 0, 100)
            if val is not None:
                state['position'] = val
        if 'occupied_heating_setpoint' in doc:
            val = _bounded_float(doc['occupied_heating_setpoint'], 5.0, 35.0, digits=2)
            if val is not None:
                state['occupied_heating_setpoint'] = val
        if 'local_temperature' in doc:
            val = _bounded_float(doc['local_temperature'], -40.0, 115.0, digits=2)
            if val is not None:
                state['local_temperature'] = val
        if isinstance(doc.get('system_mode'), str):
            mode = doc['system_mode'].strip().lower()
            if mode in _Z2M_SYSTEM_MODES:
                state['system_mode'] = mode
        return state

    def _write(self, name, value):
        if name == 'power':
            self.client.publish('zigbee2mqtt/%s/set' % self.name,
                                {'state': 'ON' if value == 'on' else 'OFF'}, qos=1)
        elif name == 'brightness':
            self.client.publish('zigbee2mqtt/%s/set' % self.name,
                                {'state': 'ON', 'brightness': max(0, min(254, int(round(value * 254 / 100))))}, qos=1)
        elif name == 'color_temp':
            self.client.publish('zigbee2mqtt/%s/set' % self.name, {'color_temp': int(value)}, qos=1)
        elif name == 'position':
            self.client.publish('zigbee2mqtt/%s/set' % self.name, {'position': int(value)}, qos=1)
        elif name == 'occupied_heating_setpoint':
            self.client.publish('zigbee2mqtt/%s/set' % self.name,
                                {'occupied_heating_setpoint': round(float(value), 2)}, qos=1)
        elif name == 'system_mode':
            self.client.publish('zigbee2mqtt/%s/set' % self.name, {'system_mode': str(value)}, qos=1)

    def _run_command(self, name, value):
        cmd_map = {'toggle': 'TOGGLE', 'open': 'OPEN', 'close': 'CLOSE', 'stop': 'STOP'}
        self.client.publish('zigbee2mqtt/%s/set' % self.name, {'state': cmd_map[name]}, qos=1)

    def _validate_z2m_item(self, key, value):
        if not isinstance(key, str) or not key or len(key) > 64:
            raise MqttBlocked('invalid Zigbee2MQTT property %r' % (key,))
        reason = self._refusal(key, value)
        if reason:
            raise MqttBlocked(reason)
        feat = self.features.get(key)
        if feat is not None:
            access = feat.get('access')
            if isinstance(access, int) and not (access & 2):
                raise MqttBlocked('Zigbee2MQTT property %r is read-only' % (key,))
        if key not in _Z2M_SET_ALLOWLIST:
            if feat is None:
                raise MqttBlocked('unsupported Zigbee2MQTT set property %r' % (key,))
            if not isinstance(value, (str, int, float, bool)):
                raise MqttBlocked('invalid value for Zigbee2MQTT property %r' % (key,))
            return value

        fmin = feat.get('value_min') if isinstance(feat, dict) else None
        fmax = feat.get('value_max') if isinstance(feat, dict) else None
        fvals = feat.get('values') if isinstance(feat, dict) else None

        if key == 'state':
            if not isinstance(value, str):
                raise MqttBlocked('state must be a string')
            norm = value.strip().upper()
            if norm not in _Z2M_SET_STATES:
                raise MqttBlocked('unsupported Zigbee2MQTT state %r' % (value,))
            return norm
        if key == 'brightness':
            low = 0 if fmin is None else fmin
            high = 254 if fmax is None else fmax
            val = _bounded_int(value, low, high)
            if val is None:
                raise MqttBlocked('brightness %r out of range [%s, %s]' % (value, low, high))
            return val
        if key == 'color_temp':
            low = 50 if fmin is None else fmin
            high = 1000 if fmax is None else fmax
            val = _bounded_int(value, low, high)
            if val is None:
                raise MqttBlocked('color_temp %r out of range [%s, %s]' % (value, low, high))
            return val
        if key in ('position', 'tilt'):
            low = 0 if fmin is None else fmin
            high = 100 if fmax is None else fmax
            val = _bounded_int(value, low, high)
            if val is None:
                raise MqttBlocked('%s %r out of range [%s, %s]' % (key, value, low, high))
            return val
        if key in ('occupied_heating_setpoint', 'occupied_cooling_setpoint'):
            low = 5.0 if fmin is None else float(fmin)
            high = 35.0 if fmax is None else float(fmax)
            val = _bounded_float(value, low, high, digits=2)
            if val is None:
                raise MqttBlocked('%s %r out of range [%s, %s]' % (key, value, low, high))
            return val
        if key == 'system_mode':
            if not isinstance(value, str):
                raise MqttBlocked('system_mode must be a string')
            norm = value.strip().lower()
            allowed = tuple(str(v).lower() for v in fvals) if isinstance(fvals, list) and fvals else _Z2M_SYSTEM_MODES
            if norm not in allowed:
                raise MqttBlocked('system_mode %r not in %r' % (value, allowed))
            return norm
        if key in ('preset', 'fan_mode'):
            if not isinstance(value, str) or not value.strip() or len(value) > 32:
                raise MqttBlocked('invalid %s %r' % (key, value))
            norm = value.strip()
            if isinstance(fvals, list) and fvals and norm not in fvals:
                raise MqttBlocked('%s %r not in %r' % (key, value, fvals))
            return norm
        if key == 'transition':
            val = _bounded_float(value, 0.0, 300.0, digits=2)
            if val is None:
                raise MqttBlocked('transition %r out of range' % (value,))
            return val
        if key == 'color':
            if isinstance(value, str) and len(value) == 7 and value.startswith('#') \
                    and all(c in '0123456789abcdefABCDEF' for c in value[1:]):
                return value.upper()
            if isinstance(value, dict) and value:
                out = {}
                for ck, cv in value.items():
                    if ck not in _Z2M_COLOR_KEYS:
                        raise MqttBlocked('unsupported color key %r' % (ck,))
                    if ck == 'hex':
                        if not isinstance(cv, str) or len(cv) != 7 or not cv.startswith('#'):
                            raise MqttBlocked('invalid color hex %r' % (cv,))
                        out[ck] = cv.upper()
                    else:
                        if isinstance(cv, bool) or not isinstance(cv, (int, float)) or not math.isfinite(float(cv)):
                            raise MqttBlocked('invalid color component %r=%r' % (ck, cv))
                        out[ck] = round(float(cv), 4)
                return out
            raise MqttBlocked('invalid color payload %r' % (value,))
        return value

    def set_z2m(self, payload, timeout=VERIFY_S):
        """Publish a native Zigbee2MQTT payload to `<friendly_name>/set` and verify via state read-back."""
        if not isinstance(payload, dict) or not payload:
            raise MqttBlocked('Zigbee2MQTT set payload must be a non-empty dict')
        normalized = {k: self._validate_z2m_item(k, v) for k, v in payload.items()}

        self._ensure_subs()
        state_topic = 'zigbee2mqtt/%s' % self.name
        set_topic = 'zigbee2mqtt/%s/set' % self.name
        before_doc = self._read_raw_state(poll_timeout=0.1)
        prev_hit = self.client.cache.get(state_topic)
        prev_ts = prev_hit[1] if prev_hit is not None else None

        expected = {}
        toggle_unknown = False
        for k, v in normalized.items():
            if k == 'transition':
                continue
            if k == 'state' and v == 'TOGGLE':
                prev_state = str(before_doc.get('state', '')).strip().upper()
                if prev_state == 'ON':
                    expected['state'] = 'OFF'
                elif prev_state == 'OFF':
                    expected['state'] = 'ON'
                else:
                    toggle_unknown = True
            else:
                expected[k] = v

        self.client.publish(set_topic, normalized, qos=1)

        end = self.client.clock() + (VERIFY_S if timeout is None else timeout)
        verified = False
        after_doc = before_doc
        while True:
            self.client.poll(timeout=min(0.2, max(0.05, end - self.client.clock())))
            hit = self.client.cache.get(state_topic)
            doc = _json(hit[0]) if hit is not None else None
            if doc is not None:
                after_doc = doc
                if toggle_unknown:
                    fresh = prev_ts is None or hit[1] > prev_ts
                    if fresh and str(doc.get('state', '')).strip().upper() in ('ON', 'OFF') \
                            and all(_z2m_value_matches(doc.get(k), v) for k, v in expected.items()):
                        verified = True
                        break
                elif all(_z2m_value_matches(doc.get(k), v) for k, v in expected.items()):
                    verified = True
                    break
            if self.client.clock() >= end:
                break

        tracked_keys = [k for k in normalized if k != 'transition']
        return {
            'topic': set_topic,
            'state_topic': state_topic,
            'payload': normalized,
            'before': {k: before_doc[k] for k in tracked_keys if k in before_doc},
            'after': {k: after_doc[k] for k in tracked_keys if k in after_doc},
            'state': after_doc,
            'verified': verified,
        }


def z2m_set(client, friendly_name, payload, timeout=VERIFY_S):
    """Convenience helper: publish to `zigbee2mqtt/<friendly_name>/set` with read-back verification."""
    return Zigbee2MqttDevice(client, friendly_name).set_z2m(payload, timeout=timeout)


def _bounded_float(value, low, high, digits=2):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    fval = float(value)
    if not math.isfinite(fval) or not (low <= fval <= high):
        return None
    return round(fval, digits)


def _bounded_int(value, low, high):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    fval = float(value)
    if not math.isfinite(fval) or not (low <= fval <= high):
        return None
    return int(round(fval))


class Zigbee2MqttSensor(_Device):
    """Read-only Zigbee2MQTT telemetry sensor (e.g. SNZB-02LD, SNZB-06P): zigbee2mqtt/<name>."""

    READ = {
        'temperature_c': 'C',
        'humidity_pct': '%',
        'occupancy': '',
        'contact': '',
        'battery_low': '',
        'battery_pct': '%',
        'linkquality': 'lqi',
        'voltage_mv': 'mV',
        'illumination': '',
    }
    WRITABLE = {}
    COMMANDS = {}

    def __init__(self, client, name, max_age=None):
        super().__init__(client)
        if not isinstance(name, str) or not name or name == 'bridge' or '/' in name \
                or '+' in name or '#' in name or len(name) > 64:
            raise MqttBlocked('bad Zigbee2MQTT sensor name %r' % (name,))
        self.name = name
        self.max_age = max_age

    def _ensure_subs(self):
        if not self._subbed:
            self.client.subscribe('zigbee2mqtt/%s' % self.name)
            self._subbed = True

    def _read_state(self):
        self.client.poll(timeout=0.3)
        raw = self.client.cached('zigbee2mqtt/%s' % self.name, max_age=self.max_age)
        doc = _json(raw) if raw is not None else None
        if not doc:
            return {}
        state = {}
        if 'temperature' in doc:
            val = _bounded_float(doc['temperature'], -40.0, 115.0, digits=2)
            if val is not None:
                state['temperature_c'] = val
        if 'humidity' in doc:
            val = _bounded_float(doc['humidity'], 0.0, 100.0, digits=2)
            if val is not None:
                state['humidity_pct'] = val
        for occ_key in ('occupancy', 'presence'):
            if occ_key in doc and isinstance(doc[occ_key], bool):
                state['occupancy'] = doc[occ_key]
                break
        if 'contact' in doc and isinstance(doc['contact'], bool):
            state['contact'] = doc['contact']
        if 'battery_low' in doc and isinstance(doc['battery_low'], bool):
            state['battery_low'] = doc['battery_low']
        if 'battery' in doc:
            val = _bounded_int(doc['battery'], 0, 100)
            if val is not None:
                state['battery_pct'] = val
        if 'linkquality' in doc:
            val = _bounded_int(doc['linkquality'], 0, 255)
            if val is not None:
                state['linkquality'] = val
        if 'voltage' in doc:
            val = _bounded_int(doc['voltage'], 0, 10000)
            if val is not None:
                state['voltage_mv'] = val
        if 'illumination' in doc and isinstance(doc['illumination'], str):
            text = doc['illumination'].strip()
            if text and len(text) <= 32 and not any(ord(c) < 32 for c in text):
                state['illumination'] = text
        return state

    def _write(self, name, value):
        raise MqttBlocked('Zigbee2MQTT sensor is read-only')

    def _run_command(self, name, value):
        raise MqttBlocked('Zigbee2MQTT sensor is read-only')


class AirgradientMqttDevice(_Device):
    """AirGradient ONE / Open Air publishing to `airgradient/readings/<serialno>` every 60 s.

    Read-only: the monitor's own configuration is changed over its local HTTP API, never over MQTT.
    The payload is documented to be generated by the same JSON writer as `GET /measures/current`,
    so it is parsed by the adapter's own `parse_mqtt_payload`, which also strips `serialno`.
    """

    READ = {
        'pm01': 'ug/m3', 'pm02': 'ug/m3', 'pm10': 'ug/m3', 'pm02Compensated': 'ug/m3',
        'rco2': 'ppm', 'tvocIndex': '', 'noxIndex': '', 'atmp': 'C', 'rhum': '%',
        'wifi': 'dBm', 'boot': '', 'firmware': '', 'model': '', 'ledMode': '',
    }
    WRITABLE = {}
    COMMANDS = {}

    def __init__(self, client, serial, max_age=180.0):
        super().__init__(client)
        if not isinstance(serial, str) or not serial or '/' in serial or '+' in serial \
                or '#' in serial or len(serial) > 64:
            raise MqttBlocked('bad AirGradient serial %r' % (serial,))
        self.serial = serial
        self.topic = 'airgradient/readings/%s' % serial
        self.max_age = max_age

    def _ensure_subs(self):
        if not self._subbed:
            self.client.subscribe(self.topic)
            self._subbed = True

    def _read_state(self):
        from ..adapters.airgradient_one import AirgradientOneError, parse_mqtt_payload
        raw = self.client.cached(self.topic, max_age=self.max_age)
        if raw is None:
            raise MqttError('no reading for %s' % self.topic)
        try:
            return parse_mqtt_payload(raw)
        except AirgradientOneError as error:
            raise MqttError(str(error)) from None


class ShellyGen3Sensor(_Device):
    """Shelly Gen2+/Gen3 sleeping sensor (e.g. H&T Gen3): <prefix>/status/* and <prefix>/events/rpc."""

    READ = {
        'temperature_c': 'C',
        'humidity_pct': '%',
        'battery_pct': '%',
        'battery_v': 'V',
        'external_power': '',
        'wifi_rssi_dbm': 'dBm',
    }
    WRITABLE = {}
    COMMANDS = {}

    def __init__(self, client, prefix, max_age=None):
        super().__init__(client)
        if not isinstance(prefix, str) or not prefix or '/' in prefix or '+' in prefix or '#' in prefix or len(prefix) > 64:
            raise MqttBlocked('bad Shelly Gen3 prefix %r' % (prefix,))
        self.prefix = prefix
        self.max_age = max_age

    def _ensure_subs(self):
        if not self._subbed:
            self.client.subscribe('%s/status/temperature:0' % self.prefix)
            self.client.subscribe('%s/status/humidity:0' % self.prefix)
            self.client.subscribe('%s/status/devicepower:0' % self.prefix)
            self.client.subscribe('%s/status/wifi' % self.prefix)
            self.client.subscribe('%s/events/rpc' % self.prefix)
            self._subbed = True

    def _read_state(self):
        from ..adapters.shelly_ht_g3 import ShellyHtG3Error, parse_mqtt_gen3
        self.client.poll(timeout=0.3)
        topics = (
            '%s/events/rpc' % self.prefix,
            '%s/status/temperature:0' % self.prefix,
            '%s/status/humidity:0' % self.prefix,
            '%s/status/devicepower:0' % self.prefix,
            '%s/status/wifi' % self.prefix,
        )
        cache = getattr(self.client, 'cache', {})
        ordered = sorted(topics, key=lambda tp: (cache.get(tp) or (None, -1.0))[1])
        state = {}
        for tp in ordered:
            raw = self.client.cached(tp, max_age=self.max_age)
            if raw is None:
                continue
            try:
                parsed = parse_mqtt_gen3(tp, raw)
            except ShellyHtG3Error:
                continue
            state.update(parsed)
        return state

    def _write(self, name, value):
        raise MqttBlocked('Shelly Gen3 sensor is read-only over MQTT')

    def _run_command(self, name, value):
        raise MqttBlocked('Shelly Gen3 sensor is read-only over MQTT')


# ---------- discovery ----------

PATTERNS = ('tele/+/STATE', 'shellies/+/relay/+', 'zigbee2mqtt/+',
            'zigbee2mqtt/bridge/devices',
            '+/status/temperature:0', '+/status/humidity:0', '+/events/rpc',
            'airgradient/readings/+')


_Z2M_SENSOR_KEYS = frozenset((
    'temperature', 'occupancy', 'presence', 'humidity',
    'contact', 'battery_low', 'water_leak', 'smoke', 'gas', 'vibration',
))
_Z2M_ACTUATOR_KEYS = frozenset((
    'state', 'brightness', 'color', 'color_temp', 'position',
    'occupied_heating_setpoint', 'system_mode',
))


def _is_z2m_sensor_msg(payload):
    """Return True when a zigbee2mqtt/<name> payload carries sensor telemetry and no actuator keys."""
    if isinstance(payload, dict):
        doc = payload
    elif isinstance(payload, str):
        doc = _json(payload.encode('utf-8'))
    else:
        doc = _json(payload)
    if not doc:
        return False
    if any(k in doc for k in _Z2M_ACTUATOR_KEYS):
        return False
    return any(k in doc for k in _Z2M_SENSOR_KEYS)


def _is_shelly_gen3_sensor_msg(parts, payload):
    doc = _json(payload)
    if not doc:
        return False
    if parts[1] == 'status' and parts[2] in ('temperature:0', 'humidity:0'):
        return 'tC' in doc or 'rh' in doc or parts[0].lower().startswith('shelly')
    if parts[1] == 'events' and parts[2] == 'rpc':
        method = doc.get('method')
        params = doc.get('params')
        if method in ('NotifyFullStatus', 'NotifyStatus') and isinstance(params, dict):
            return any(k in params for k in ('temperature:0', 'humidity:0', 'devicepower:0'))
    return False


def discover(client, seconds=5.0):
    """Bounded discovery: subscribes to the supported conventions, returns device descriptors.

    Each: {family: 'tasmota' | 'shelly' | 'z2m' | 'z2m_sensor' | 'shelly_gen3_sensor' | 'airgradient', label, ...ids}.
    Bridge/availability/set topics are ignored; nothing is published. Only topics observed
    during this call are reported (older cache entries are ignored).
    """
    t0 = client.clock()
    for p in PATTERNS:
        client.subscribe(p)
    client.spin(seconds)
    seen = {}
    z2m_seen = {}
    bridge_payload = None
    for topic, (payload, ts) in client.cache.items():
        if ts < t0:
            continue
        if not any(filter_match(p, topic) for p in PATTERNS):
            continue
        if topic == 'zigbee2mqtt/bridge/devices':
            bridge_payload = payload
            continue
        parts = topic.split('/')
        if topic.startswith('tele/') and topic.endswith('/STATE') and len(parts) == 3:
            seen.setdefault(('tasmota', parts[1]), {'family': 'tasmota', 'topic': parts[1],
                                                   'label': 'Tasmota %s' % parts[1]})
        elif topic.startswith('shellies/') and len(parts) == 4 and parts[2] == 'relay' and parts[3].isdigit():
            seen.setdefault(('shelly', parts[1], parts[3]),
                            {'family': 'shelly', 'shelly_id': parts[1], 'index': int(parts[3]),
                             'label': 'Shelly %s relay %s' % (parts[1], parts[3])})
        elif topic.startswith('zigbee2mqtt/') and len(parts) == 2 and parts[1] not in ('bridge',):
            if _is_z2m_sensor_msg(payload):
                key = ('z2m_sensor', parts[1])
                seen.setdefault(key, {'family': 'z2m_sensor', 'name': parts[1], 'label': parts[1]})
                z2m_seen[parts[1]] = key
            else:
                key = ('z2m', parts[1])
                seen.setdefault(key, {'family': 'z2m', 'name': parts[1], 'label': parts[1]})
                z2m_seen[parts[1]] = key
        elif len(parts) == 3 and ((parts[1] == 'status' and parts[2] in ('temperature:0', 'humidity:0'))
                                  or (parts[1] == 'events' and parts[2] == 'rpc')):
            if _is_shelly_gen3_sensor_msg(parts, payload):
                seen.setdefault(('shelly_gen3_sensor', parts[0]),
                                {'family': 'shelly_gen3_sensor', 'prefix': parts[0], 'shelly_id': parts[0],
                                 'label': 'Shelly Gen3 sensor %s' % parts[0]})
        elif len(parts) == 3 and parts[0] == 'airgradient' and parts[1] == 'readings' and parts[2]:
            # The serial is the device id in the topic; the payload carries the same value and is
            # parsed later, never stored: ingest hashes the serial into an opaque identifier.
            # The label never carries the serial: ingest hashes it into an opaque identifier, and the
            # snapshot is the surface that must stay free of it.
            seen.setdefault(('airgradient', parts[2]),
                            {'family': 'airgradient', 'serial': parts[2], 'topic': topic,
                             'label': 'AirGradient ONE'})

    if bridge_payload is not None:
        safe_props = _Z2M_SET_ALLOWLIST | _Z2M_SENSOR_PROPERTIES | {'linkquality'}
        for bdev in parse_z2m_bridge_devices(bridge_payload):
            fname = bdev['friendly_name']
            exposes = bdev['exposes']
            if not exposes:
                continue
            if fname in z2m_seen:
                key = z2m_seen[fname]
                desc = seen[key]
                if desc['family'] == 'z2m_sensor' and any(e in _Z2M_ACTUATOR_EXPOSES for e in exposes):
                    seen.pop(key, None)
                    key = ('z2m', fname)
                    desc = {'family': 'z2m', 'name': fname, 'label': fname}
                    seen[key] = desc
                    z2m_seen[fname] = key
                desc['exposes'] = list(exposes)
                if desc['family'] == 'z2m':
                    desc['capabilities'] = [p for p in bdev['capabilities'] if p in safe_props]
                    desc['writable'] = [p for p in bdev['writable'] if p in safe_props]
                    desc['features'] = {k: v for k, v in bdev['features'].items() if k in safe_props}
            elif bdev['family'] == 'z2m_sensor':
                seen[('z2m_sensor', fname)] = {
                    'family': 'z2m_sensor',
                    'name': fname,
                    'label': fname,
                    'exposes': list(exposes),
                }
            else:
                seen[('z2m', fname)] = {
                    'family': 'z2m',
                    'name': fname,
                    'label': fname,
                    'exposes': list(exposes),
                    'capabilities': [p for p in bdev['capabilities'] if p in safe_props],
                    'writable': [p for p in bdev['writable'] if p in safe_props],
                    'features': {k: v for k, v in bdev['features'].items() if k in safe_props},
                }

    return sorted(seen.values(), key=lambda d: (d['family'], d['label']))


def open_device(client, descriptor):
    """A typed device from a discover() descriptor."""
    fam = descriptor.get('family')
    if fam == 'tasmota':
        return TasmotaDevice(client, descriptor['topic'])
    if fam == 'shelly':
        return ShellyRelay(client, descriptor['shelly_id'], descriptor.get('index', 0))
    if fam == 'z2m':
        name = descriptor.get('name') or descriptor['friendly_name']
        return Zigbee2MqttDevice(
            client,
            name,
            ieee_address=descriptor.get('ieee_address'),
            exposes=descriptor.get('exposes'),
            features=descriptor.get('features'),
        )
    if fam == 'z2m_sensor':
        name = descriptor.get('name') or descriptor['friendly_name']
        return Zigbee2MqttSensor(client, name)
    if fam == 'shelly_gen3_sensor':
        return ShellyGen3Sensor(client, descriptor.get('prefix') or descriptor['shelly_id'])
    if fam == 'airgradient':
        return AirgradientMqttDevice(client, descriptor['serial'])
    raise MqttBlocked('unknown MQTT family %r' % (fam,))
