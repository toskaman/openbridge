"""Google Cast (Chromecast, Google TV, Nest Audio): OpenBridge adapter over the local Cast v2 protocol.

Transport: one TLS connection to port 8009 of the device, with the official CASTV2 framing: a 4-byte
big-endian length and a CastMessage protobuf. OpenBridge sends CONNECT on the receiver, reads the
receiver status (volume, muted, running application) and talks to the media receiver the device
reports. No Google account, no cloud call, no internet lookup: the device must be on the local
private network.

Safety, on top of OpenBridge's consent gate:
- Only two typed settings exist: volume (0-100) and mute (on/off). Every write is read back from the
  device; an Undo restores the exact recorded value, and a second change of the same setting is
  refused while its Undo is pending.
- Only five typed transport commands exist (play, pause, stop, next, previous) plus load, which
  opens one http/https media URL on the device (LAUNCH of the Default Media Receiver when no
  session runs, then LOAD). Every command is momentary, so it is never reported as verified state;
  the device is asked to act once and no command is retried.
- Unknown settings and commands are refused before anything is sent. Power, launch, input selection,
  firmware and configuration are not exposed.

Status: verified against the wire emulator (src/adapters/cast_wire_emulator.py: TLS CASTV2 on a
loopback socket, with a protobuf codec written independently from this adapter) and through the
primitives stack; no real device run yet. The protocol shapes follow the public CASTV2
documentation; parsing stays tolerant and anything unrecognized fails closed with CastError, never
as a fake success. Record a real-hardware run in docs/DEVICE_EVIDENCE.json before claiming support.
"""
import json
import socket
import ssl
import time

READ = {'volume': '%', 'muted': '', 'app': '', 'player_state': '', 'title': '', 'artist': '',
        'position_s': 's', 'duration_s': 's'}
WRITABLE = {'volume': tuple(range(101)), 'mute': ('on', 'off')}
COMMANDS = {'play': 'PLAY', 'pause': 'PAUSE', 'stop': 'STOP', 'next': 'QUEUE_NEXT', 'previous': 'QUEUE_PREV'}

TIMEOUT_S = 5.0
SETTLE_S = 2.0
POLL_INTERVAL_S = 0.1
MAX_FRAME = 65536
MAX_FRAMES = 64
DEFAULT_PORT = 8009

CONNECTION_NS = 'urn:x-cast:com.google.cast.tp.connection'
RECEIVER_NS = 'urn:x-cast:com.google.cast.receiver'
MEDIA_NS = 'urn:x-cast:com.google.cast.media'
SENDER_ID = 'sender-0'
RECEIVER_ID = 'receiver-0'


class CastBlocked(PermissionError):
    """Refused before anything was sent."""


class CastError(OSError):
    """The device could not be reached or answered something unrecognized."""


def _host_allowed(host):
    from ..fabric import netguard
    return netguard.local_host(host, bare_names=True)


def _check_media_url(url):
    """A URL the device itself will fetch for load: http/https, bounded, no embedded credentials.
    The host need not be local (media usually comes from a CDN); the owner names the URL."""
    import urllib.parse
    if not isinstance(url, str) or not url or len(url) > 1000:
        raise CastBlocked('load needs one media URL (max 1000 characters)')
    parts = urllib.parse.urlsplit(url)
    if parts.scheme not in ('http', 'https') or not parts.hostname or parts.username or parts.password:
        raise CastBlocked('refusing load URL %r' % (url[:60],))
    return url


def _content_type(url):
    path = url.split('?', 1)[0].lower()
    if path.endswith('.m3u8'):
        return 'application/x-mpegURL'
    if path.endswith('.mpd'):
        return 'application/dash+xml'
    if path.endswith(('.mp3', '.aac', '.ogg', '.flac', '.wav')):
        return 'audio/mpeg'
    return 'video/mp4'


def _varint(value):
    if not isinstance(value, int) or value < 0:
        raise CastError('bad protobuf varint %r' % (value,))
    out = bytearray()
    while True:
        part = value & 0x7f
        value >>= 7
        if value:
            out.append(part | 0x80)
        else:
            out.append(part)
            return bytes(out)


def _tag(field, wire):
    return _varint((field << 3) | wire)


def _field_varint(field, value):
    return _tag(field, 0) + _varint(value)


def _field_string(field, text):
    if not isinstance(text, str):
        raise CastError('protobuf string field %d is not text' % (field,))
    raw = text.encode('utf-8')
    return _tag(field, 2) + _varint(len(raw)) + raw


def pack_message(source_id, destination_id, namespace, payload_utf8, protocol_version=0):
    """CastMessage -> bytes, with the CASTV2 4-byte big-endian length prefix.

    Fields: 1 protocol_version (0 = CASTV2_1_0), 2 source_id, 3 destination_id, 4 namespace,
    5 payload_type (0 = STRING), 6 payload_utf8. Payloads are capped at MAX_FRAME bytes.
    """
    if not isinstance(namespace, str) or not namespace or len(namespace) > 256:
        raise CastError('bad Cast namespace')
    if not isinstance(source_id, str) or not source_id or not isinstance(destination_id, str) or not destination_id:
        raise CastError('Cast source and destination must be non-empty text')
    if not isinstance(payload_utf8, str) or len(payload_utf8.encode('utf-8')) > MAX_FRAME:
        raise CastError('Cast payload is empty or too large')
    body = (_field_varint(1, int(protocol_version))
            + _field_string(2, source_id)
            + _field_string(3, destination_id)
            + _field_string(4, namespace)
            + _field_varint(5, 0)
            + _field_string(6, payload_utf8))
    if len(body) > MAX_FRAME:
        raise CastError('Cast message is too large')
    return len(body).to_bytes(4, 'big') + body


def _read_varint(buf, pos):
    value = shift = 0
    for _ in range(10):
        if pos >= len(buf):
            raise CastError('truncated Cast message')
        byte = buf[pos]
        pos += 1
        value |= (byte & 0x7f) << shift
        if not byte & 0x80:
            return value, pos
        shift += 7
    raise CastError('bad Cast varint')


def unpack_message(frame):
    """CastMessage bytes -> dict. Accepts the bytes with or without the 4-byte length prefix.

    Known fields are decoded; unknown fields are skipped when their wire type is known, and any
    malformed or oversized frame raises CastError.
    """
    if not isinstance(frame, (bytes, bytearray)):
        raise CastError('Cast frame is not bytes')
    frame = bytes(frame)
    if len(frame) >= 4 and int.from_bytes(frame[:4], 'big') == len(frame) - 4:
        frame = frame[4:]
    if not frame or len(frame) > MAX_FRAME:
        raise CastError('Cast frame is empty or too large')
    out = {'protocol_version': 0, 'source_id': '', 'destination_id': '', 'namespace': '',
           'payload_type': 0, 'payload_utf8': ''}
    strings = {2: 'source_id', 3: 'destination_id', 4: 'namespace', 6: 'payload_utf8'}
    pos = 0
    while pos < len(frame):
        tag_value, pos = _read_varint(frame, pos)
        field, wire = tag_value >> 3, tag_value & 7
        if field == 0:
            raise CastError('bad Cast field number 0')
        if wire == 0:
            value, pos = _read_varint(frame, pos)
            if field == 1:
                out['protocol_version'] = value
            elif field == 5:
                out['payload_type'] = value
        elif wire == 2:
            size, pos = _read_varint(frame, pos)
            if size > len(frame) - pos:
                raise CastError('truncated Cast message')
            raw = frame[pos:pos + size]
            pos += size
            if field in strings:
                try:
                    out[strings[field]] = raw.decode('utf-8')
                except UnicodeDecodeError:
                    raise CastError('Cast string is not UTF-8') from None
        elif wire == 1:
            if len(frame) - pos < 8:
                raise CastError('truncated Cast message')
            pos += 8
        elif wire == 5:
            if len(frame) - pos < 4:
                raise CastError('truncated Cast message')
            pos += 4
        else:
            raise CastError('unsupported Cast wire type %d' % wire)
    if not out['namespace']:
        raise CastError('Cast message has no namespace')
    return out


def _json_payload(frame):
    try:
        doc = json.loads(frame.get('payload_utf8') or '{}')
    except ValueError:
        raise CastError('Cast payload is not JSON') from None
    if not isinstance(doc, dict):
        raise CastError('Cast payload is not an object')
    return doc


class CastTransport:
    """CASTV2 client: CONNECT, GET_STATUS, SET_VOLUME and the five media commands.

    One TLS socket per transport. Reads are bounded by MAX_FRAME and by a per-request timeout;
    writes are sent once and never retried, then the adapter reads the device back itself.
    """

    def __init__(self, host, port=DEFAULT_PORT, timeout=TIMEOUT_S):
        if not _host_allowed(host):
            raise CastBlocked('refusing non-local Cast host %r' % (host,))
        self.host = host.strip()
        self.port = int(port)
        if not 1 <= self.port <= 65535:
            raise CastBlocked('refusing Cast port %r' % (port,))
        self.timeout = min(max(float(timeout), 0.5), 15.0)
        self._sock = None
        self._request_id = 0

    def close(self):
        sock, self._sock = self._sock, None
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    # ---------- framing ----------
    def _read_exact(self, size, deadline):
        chunks, got = [], 0
        while got < size:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise CastError('Cast device did not answer in time')
            self._sock.settimeout(max(0.05, remaining))
            try:
                chunk = self._sock.recv(size - got)
            except (OSError, ssl.SSLError) as error:
                raise CastError('Cast read failed: %s' % type(error).__name__) from None
            if not chunk:
                raise CastError('Cast device closed the connection')
            chunks.append(chunk)
            got += len(chunk)
        return b''.join(chunks)

    def _recv(self, timeout):
        deadline = time.monotonic() + max(0.1, timeout)
        size = int.from_bytes(self._read_exact(4, deadline), 'big')
        if size <= 0 or size > MAX_FRAME:
            raise CastError('bad Cast frame size %d' % size)
        return unpack_message(self._read_exact(size, deadline))

    def _send(self, destination, namespace, payload):
        raw = json.dumps(payload, separators=(',', ':')).encode('utf-8')
        frame = pack_message(SENDER_ID, destination, namespace, raw.decode('utf-8'))
        try:
            self._sock.sendall(frame)
        except (OSError, ssl.SSLError) as error:
            raise CastError('Cast write failed: %s' % type(error).__name__) from None

    def _ensure(self):
        if self._sock is not None:
            return
        try:
            raw = socket.create_connection((self.host, self.port), timeout=self.timeout)
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            context.minimum_version = ssl.TLSVersion.TLSv1_2
            context.check_hostname = False          # Cast devices use self-signed certificates
            # codeql[py/insecure-protocol] Self-signed receiver certs; the dialled host is
            # already restricted to private/LAN addresses by _host_allowed.
            context.verify_mode = ssl.CERT_NONE
            self._sock = context.wrap_socket(raw, server_hostname=self.host)
        except (OSError, ssl.SSLError) as error:
            raise CastError('cannot reach the Cast device: %s' % type(error).__name__) from None
        self._send(RECEIVER_ID, CONNECTION_NS, {'type': 'CONNECT', 'origin': {}})

    def _next_id(self):
        self._request_id += 1
        return self._request_id

    def _request(self, destination, namespace, payload, timeout=None):
        self._ensure()
        body = dict(payload)
        body['requestId'] = self._next_id()
        self._send(destination, namespace, body)
        deadline = time.monotonic() + (timeout or self.timeout)
        for _ in range(MAX_FRAMES):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            frame = self._recv(remaining)
            if frame.get('namespace') != namespace:
                continue
            answer = _json_payload(frame)
            if answer.get('requestId') != body['requestId']:
                continue
            if answer.get('type') in ('INVALID_REQUEST', 'LOAD_FAILED', 'LAUNCH_ERROR'):
                raise CastError('%s refused by the device' % answer.get('type'))
            return answer
        raise CastError('%s did not answer' % namespace.rsplit('.', 1)[-1])

    def _receiver(self):
        status = self._request(RECEIVER_ID, RECEIVER_NS, {'type': 'GET_STATUS'}).get('status') or {}
        volume = status.get('volume') if isinstance(status.get('volume'), dict) else {}
        try:
            level = float(volume.get('level'))
        except (TypeError, ValueError):
            level = 0.0
        apps = status.get('applications') if isinstance(status.get('applications'), list) else []
        app = apps[0] if apps and isinstance(apps[0], dict) else {}
        return {'volume': max(0, min(100, int(round(level * 100)))),
                'muted': 'on' if volume.get('muted') else 'off',
                'app': str(app.get('displayName') or app.get('appId') or '')[:80],
                'app_id': str(app.get('appId') or '')[:80],
                'transport_id': str(app.get('transportId') or '')[:80]}

    def _media_status(self, transport_id):
        answer = self._request(transport_id, MEDIA_NS, {'type': 'GET_STATUS'})
        status = answer.get('status')
        first = status[0] if isinstance(status, list) and status and isinstance(status[0], dict) else {}
        return first

    def read(self):
        receiver = self._receiver()
        state = {'app': receiver['app'], 'volume': receiver['volume'], 'muted': receiver['muted'],
                 'player_state': 'IDLE', 'title': '', 'artist': '', 'position_s': 0, 'duration_s': 0}
        if not receiver['transport_id'] or not receiver['app_id']:
            return state
        media = self._media_status(receiver['transport_id'])
        track = media.get('media') if isinstance(media.get('media'), dict) else {}
        metadata = track.get('metadata') if isinstance(track.get('metadata'), dict) else {}
        try:
            duration = round(float(track.get('duration') or 0))
            position = round(float(media.get('currentTime') or 0))
        except (TypeError, ValueError):
            raise CastError('unrecognized Cast playback position') from None
        state.update(player_state=str(media.get('playerState') or 'IDLE')[:20].upper(),
                     title=str(metadata.get('title') or '')[:80],
                     artist=str(metadata.get('artist') or metadata.get('subtitle') or '')[:80],
                     position_s=max(0, position), duration_s=max(0, duration))
        return state

    def write(self, name, value):
        if name == 'volume':
            if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 100:
                raise CastBlocked('Cast volume must be an integer 0..100')
            receiver = self._receiver()
            self._send(RECEIVER_ID, RECEIVER_NS,
                       {'type': 'SET_VOLUME', 'volume': {'level': value / 100.0, 'muted': receiver['muted'] == 'on'}})
        elif name == 'mute':
            if value not in ('on', 'off'):
                raise CastBlocked('Cast mute must be on or off')
            receiver = self._receiver()
            self._send(RECEIVER_ID, RECEIVER_NS,
                       {'type': 'SET_VOLUME', 'volume': {'level': receiver['volume'] / 100.0, 'muted': value == 'on'}})
        else:
            raise CastBlocked('%s is not a Cast setting' % (name,))

    def command(self, name):
        if name not in COMMANDS:
            raise CastBlocked('%s is not a Cast command' % (name,))
        receiver = self._receiver()
        if not receiver['transport_id']:
            raise CastError('nothing is playing on this Cast device')
        media = self._media_status(receiver['transport_id'])
        session = media.get('mediaSessionId')
        if session is None:
            raise CastError('nothing is playing on this Cast device')
        self._request(receiver['transport_id'], MEDIA_NS,
                      {'type': COMMANDS[name], 'mediaSessionId': session})

    def load(self, url):
        """Open one media URL: LAUNCH the Default Media Receiver first when no session runs."""
        url = _check_media_url(url)
        receiver = self._receiver()
        transport_id = receiver['transport_id']
        if not transport_id:
            self._request(RECEIVER_ID, RECEIVER_NS, {'type': 'LAUNCH', 'appId': 'CC1AD845'})
            transport_id = self._receiver()['transport_id']
        if not transport_id:
            raise CastError('the Cast device did not start a media session')
        self._request(transport_id, MEDIA_NS,
                      {'type': 'LOAD', 'contentId': url, 'contentType': _content_type(url),
                       'autoplay': True, 'currentTime': 0})


class Cast:
    """Typed Cast control: two reversible settings with exact Undo, five momentary commands plus load."""

    def __init__(self, transport, settle_s=None, poll_interval=POLL_INTERVAL_S):
        self.transport = transport
        self.settle_s = max(0.0, float(getattr(transport, 'settle_s', 0.0) if settle_s is None else settle_s))
        self.poll_interval = max(0.0, float(poll_interval))
        self._before = {}
        self._order = []

    def _key(self, name):
        return 'muted' if name == 'mute' else name

    def _read(self):
        try:
            return self.transport.read()
        except (CastBlocked, CastError):
            raise
        except (OSError, ValueError) as error:
            raise CastError(str(error) or type(error).__name__) from None

    def _read_settled(self, name, target):
        key = self._key(name)
        value = self._read().get(key)
        if value == target or self.settle_s <= 0:
            return value
        deadline = time.monotonic() + self.settle_s
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return value
            sleep_s = min(self.poll_interval, remaining)
            if sleep_s > 0:
                time.sleep(sleep_s)
            value = self._read().get(key)
            if value == target:
                return value

    def facts(self):
        state = self._read()
        return [{'name': name, 'value': state[name], 'unit': unit}
                for name, unit in READ.items() if name in state]

    def set_reversible(self, name, value):
        if isinstance(value, bool) or name not in WRITABLE or value not in WRITABLE[name]:
            raise CastBlocked('%s=%r is not an allowed Cast setting' % (name, value))
        if name in self._before:
            raise CastBlocked('this setting has a pending Undo; undo it before changing it again')
        before = self._read()
        key = self._key(name)
        if key not in before:
            raise CastBlocked('the device does not report %s' % name)
        try:
            self.transport.write(name, value)
        except (CastBlocked, CastError):
            raise
        except (OSError, ValueError) as error:
            raise CastError(str(error) or type(error).__name__) from None
        after = self._read_settled(name, value)
        verified = after == value
        if verified:
            self._before[name] = before[key]
            if name not in self._order:
                self._order.append(name)
        return {'setting': name, 'before': before[key], 'after': after, 'verified': verified, 'reversible': True}

    def undo(self, name=None):
        if name is None:
            if not self._order:
                raise CastBlocked('nothing to undo on this Cast device')
            name = self._order[-1]
        if name not in self._before:
            raise CastBlocked('nothing to undo for %s' % name)
        target = self._before[name]
        try:
            self.transport.write(name, target)
        except (CastBlocked, CastError):
            raise
        except (OSError, ValueError) as error:
            raise CastError(str(error) or type(error).__name__) from None
        now = self._read_settled(name, target)
        exact = now == target
        if exact:
            self._before.pop(name, None)
            if name in self._order:
                self._order.remove(name)
        return {'setting': name, 'restored': now, 'exact': exact}

    def command(self, name, value=None):
        if name == 'load':
            _check_media_url(value)
            loader = getattr(self.transport, 'load', None)
            try:
                if loader is not None:
                    loader(value)
                else:
                    self.transport.command('load', value)
            except (CastBlocked, CastError):
                raise
            except (OSError, ValueError) as error:
                raise CastError(str(error) or type(error).__name__) from None
            return {'command': 'load', 'value': None, 'verified': None, 'reversible': False}
        if value is not None:
            raise CastBlocked('%s takes no value' % (name,))
        if name not in COMMANDS:
            raise CastBlocked('%s is not an allowed Cast command' % (name,))
        try:
            self.transport.command(name)
        except (CastBlocked, CastError):
            raise
        except (OSError, ValueError) as error:
            raise CastError(str(error) or type(error).__name__) from None
        # Momentary commands leave no lasting state to read back: reported as executed, never as verified.
        return {'command': name, 'value': None, 'verified': None, 'reversible': False}
