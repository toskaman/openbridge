"""Google Cast: wire emulator. A real CASTV2 peer on loopback: TLS on a TCP socket, the official
4-byte big-endian length framing and CastMessage protobuf, the receiver and media namespaces, the
same payload shapes a Chromecast or Google TV receiver answers with (RECEIVER_STATUS with volume
and the running application, MEDIA_STATUS with playerState, currentTime and the track metadata).

The protobuf codec below is written independently from src/adapters/cast.py on purpose: the adapter
and the emulator share no framing code, so a loopback run that agrees on the wire proves both
implementations against the published CASTV2 shapes instead of against each other.

TLS uses a self-signed certificate generated for the run (cryptography >= 42), mirroring real Cast
devices, which present self-signed certificates the adapter accepts without verification. Pass
certfile/keyfile to reuse an existing pair instead.
"""
import json
import os
import socket
import ssl
import tempfile
import threading
import time

CONNECTION_NS = 'urn:x-cast:com.google.cast.tp.connection'
RECEIVER_NS = 'urn:x-cast:com.google.cast.receiver'
MEDIA_NS = 'urn:x-cast:com.google.cast.media'
APP_ID = 'CC1AD845'                      # Default Media Receiver
APP_NAME = 'Default Media Receiver'
SESSION_ID = '9D3B1855-0000-4000-8000-000000000001'
TRANSPORT_ID = 'emulator-transport-1'
MAX_FRAME = 65536

DEFAULT_TRACKS = ({'title': 'Song one', 'artist': 'Emulated artist', 'duration_s': 180,
                   'content_id': 'https://emulator.local/media/song-one.mp3'},
                  {'title': 'Song two', 'artist': 'Emulated artist', 'duration_s': 200,
                   'content_id': 'https://emulator.local/media/song-two.mp3'})


def _enc_varint(value):
    out = bytearray()
    while True:
        part = value & 0x7f
        value >>= 7
        if value:
            out.append(part | 0x80)
        else:
            out.append(part)
            return bytes(out)


def _enc_field(number, wire, payload):
    return _enc_varint((number << 3) | wire) + payload


def _enc_string(number, text):
    raw = text.encode('utf-8')
    return _enc_field(number, 2, _enc_varint(len(raw)) + raw)


def _enc_varfield(number, value):
    return _enc_field(number, 0, _enc_varint(value))


def encode_message(source_id, destination_id, namespace, payload_obj):
    """CastMessage bytes with the length prefix, encoded from scratch (see module docstring)."""
    body = (_enc_varfield(1, 0) + _enc_string(2, source_id) + _enc_string(3, destination_id)
            + _enc_string(4, namespace) + _enc_varfield(5, 0)
            + _enc_string(6, json.dumps(payload_obj, separators=(',', ':'))))
    return len(body).to_bytes(4, 'big') + body


def _dec_varint(buf, pos):
    value = shift = 0
    while True:
        if pos >= len(buf) or shift > 63:
            raise ValueError('bad varint')
        byte = buf[pos]
        pos += 1
        value |= (byte & 0x7f) << shift
        if not byte & 0x80:
            return value, pos
        shift += 7


def decode_message(body):
    """CastMessage body (no length prefix) -> dict with the six known fields."""
    out = {1: 0, 2: '', 3: '', 4: '', 5: 0, 6: ''}
    pos = 0
    while pos < len(body):
        tag, pos = _dec_varint(body, pos)
        field, wire = tag >> 3, tag & 7
        if wire == 0:
            value, pos = _dec_varint(body, pos)
            if field in (1, 5):
                out[field] = value
        elif wire == 2:
            size, pos = _dec_varint(body, pos)
            if size > len(body) - pos:
                raise ValueError('truncated field')
            raw = body[pos:pos + size]
            pos += size
            if field in (2, 3, 4, 6):
                out[field] = raw.decode('utf-8')
        elif wire == 1:
            pos += 8
        elif wire == 5:
            pos += 4
        else:
            raise ValueError('unknown wire type %d' % wire)
        if pos > len(body):
            raise ValueError('truncated field')
    return {'protocol_version': out[1], 'source_id': out[2], 'destination_id': out[3],
            'namespace': out[4], 'payload_type': out[5], 'payload_utf8': out[6]}


def self_signed_cert():
    """(certfile, keyfile) for a throwaway self-signed certificate. Needs cryptography >= 42."""
    import datetime

    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, 'emulator.local')])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder()
            .subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - datetime.timedelta(days=1))
            .not_valid_after(now + datetime.timedelta(days=1))
            .add_extension(x509.SubjectAlternativeName(
                [x509.DNSName('emulator.local'), x509.IPAddress(__import__('ipaddress').IPv4Address('127.0.0.1'))]),
                critical=False)
            .sign(key, hashes.SHA256()))
    cert_fd, cert_path = tempfile.mkstemp(suffix='.pem', prefix='cast-emu-cert-')
    key_fd, key_path = tempfile.mkstemp(suffix='.pem', prefix='cast-emu-key-')
    with os.fdopen(cert_fd, 'wb') as f:
        f.write(cert.public_bytes(serialization.Encoding.PEM))
    with os.fdopen(key_fd, 'wb') as f:
        f.write(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                  serialization.NoEncryption()))
    return cert_path, key_path


class CastWireEmulator:
    """A Cast receiver on loopback. State mirrors the device: a volume level, a mute flag, one
    running media session over a playlist, and a playback position that advances in real time
    while playing, like the hardware. `history` records every decoded message for assertions."""

    def __init__(self, host='127.0.0.1', port=0, certfile=None, keyfile=None, tracks=None,
                 volume_level=0.4, muted=False):
        self.host = host
        self._requested_port = int(port)
        self.port = None
        self.tracks = [dict(t) for t in (tracks if tracks is not None else DEFAULT_TRACKS)]
        self.track = 0
        self.volume_level = float(volume_level)
        self.muted = bool(muted)
        self.player_state = 'PLAYING' if self.tracks else 'IDLE'
        self.has_session = bool(self.tracks)
        self.no_app = False          # receiver reports no running application
        self.drop_writes = False     # SET_VOLUME is acknowledged but not applied
        self.history = []            # (namespace, payload dict) per received message
        self._generated = []
        if certfile and keyfile:
            self.certfile, self.keyfile = certfile, keyfile
        else:
            self.certfile, self.keyfile = self_signed_cert()
            self._generated = [self.certfile, self.keyfile]
        self._position_base = 12.0 if self.tracks else 0.0
        self._position_since = time.monotonic()
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._listener = None
        self._thread = None
        self._clients = []

    # -- lifecycle ---------------------------------------------------------
    def start(self):
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(self.certfile, self.keyfile)
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind((self.host, self._requested_port))
        listener.listen(8)
        listener.settimeout(0.2)
        self.port = listener.getsockname()[1]
        self._listener = listener
        self._context = context
        self._thread = threading.Thread(target=self._accept_loop, daemon=True)
        self._thread.start()
        return self

    def stop(self):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=3)
        if self._listener is not None:
            try:
                self._listener.close()
            except OSError:
                pass
        for client in self._clients:
            try:
                client.close()
            except OSError:
                pass
        for path in self._generated:
            try:
                os.unlink(path)
            except OSError:
                pass

    def __enter__(self):
        return self.start()

    def __exit__(self, *exc):
        self.stop()

    # -- state -------------------------------------------------------------
    def _position(self):
        if not self.has_session or not self.tracks:
            return 0.0
        pos = self._position_base
        if self.player_state == 'PLAYING':
            pos += time.monotonic() - self._position_since
        duration = float(self.tracks[self.track].get('duration_s') or 0)
        if duration > 0 and pos >= duration:
            self.player_state = 'STOPPED'
            pos = duration
        return pos

    def _freeze_position(self):
        self._position_base = self._position()
        self._position_since = time.monotonic()

    def _receiver_status(self):
        status = {'volume': {'level': self.volume_level, 'muted': self.muted,
                             'controlType': 'attenuation'}}
        if self.has_session and not self.no_app:
            title = self.tracks[self.track]['title'] if self.tracks else ''
            status['applications'] = [{'appId': APP_ID, 'displayName': APP_NAME, 'sessionId': SESSION_ID,
                                       'transportId': TRANSPORT_ID, 'launchedFromCloud': False,
                                       'statusText': title, 'isIdleScreenOn': False}]
        return status

    def _media_status(self):
        track = self.tracks[self.track] if self.tracks else {'title': '', 'artist': '', 'duration_s': 0,
                                                             'content_id': ''}
        entry = {'mediaSessionId': 1, 'playerState': self.player_state, 'currentTime': round(self._position(), 3),
                 'supportedMediaCommands': 4359,
                 'media': {'contentId': track.get('content_id', ''), 'streamType': 'BUFFERED',
                           'duration': track.get('duration_s', 0),
                           'metadata': {'metadataType': 3, 'title': track.get('title', ''),
                                        'artist': track.get('artist', ''), 'images': []}}}
        return [entry]

    # -- wire loop -----------------------------------------------------------
    def _accept_loop(self):
        while not self._stop.is_set():
            try:
                raw, _ = self._listener.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            client_thread = threading.Thread(target=self._serve, args=(raw,), daemon=True)
            client_thread.start()

    def _read_exact(self, sock, size):
        buf = bytearray()
        while len(buf) < size:
            chunk = sock.recv(size - len(buf))
            if not chunk:
                raise ConnectionError('peer closed')
            buf += chunk
        return bytes(buf)

    def _serve(self, raw):
        try:
            sock = self._context.wrap_socket(raw, server_side=True)
        except (OSError, ssl.SSLError):
            return
        self._clients.append(sock)
        try:
            while not self._stop.is_set():
                size = int.from_bytes(self._read_exact(sock, 4), 'big')
                if size <= 0 or size > MAX_FRAME:
                    return
                body = self._read_exact(sock, size)
                try:
                    message = decode_message(body)
                    payload = json.loads(message['payload_utf8'] or '{}')
                except (ValueError, UnicodeDecodeError):
                    return
                with self._lock:
                    self.history.append((message['namespace'], payload))
                    answer = self._dispatch(message['namespace'], payload)
                if answer is not None:
                    dest_ns, dest_payload = answer
                    frame = encode_message('receiver-0', message['source_id'] or 'sender-0',
                                           dest_ns, dest_payload)
                    sock.sendall(frame)
        except (OSError, ssl.SSLError, ConnectionError):
            return
        finally:
            try:
                sock.close()
            except OSError:
                pass

    def _dispatch(self, namespace, payload):
        kind = payload.get('type')
        request_id = payload.get('requestId')
        if namespace == CONNECTION_NS:
            return None                                    # CONNECT is not answered, like the receiver
        if namespace == RECEIVER_NS and kind == 'GET_STATUS':
            return RECEIVER_NS, {'type': 'RECEIVER_STATUS', 'requestId': request_id,
                                 'status': self._receiver_status()}
        if namespace == RECEIVER_NS and kind == 'LAUNCH':
            self.has_session = True
            if self.player_state == 'IDLE':
                self.player_state = 'STOPPED'
            return RECEIVER_NS, {'type': 'RECEIVER_STATUS', 'requestId': request_id,
                                 'status': self._receiver_status()}
        if namespace == RECEIVER_NS and kind == 'SET_VOLUME':
            if not self.drop_writes:
                volume = payload.get('volume') or {}
                if isinstance(volume.get('level'), (int, float)):
                    self.volume_level = max(0.0, min(1.0, float(volume['level'])))
                if isinstance(volume.get('muted'), bool):
                    self.muted = volume['muted']
            return RECEIVER_NS, {'type': 'RECEIVER_STATUS', 'status': self._receiver_status()}
        if namespace == MEDIA_NS:
            if not self.has_session or self.player_state == 'IDLE':
                return MEDIA_NS, {'type': 'INVALID_REQUEST', 'requestId': request_id,
                                  'reason': 'no media session'}
            if kind == 'GET_STATUS':
                return MEDIA_NS, {'type': 'MEDIA_STATUS', 'requestId': request_id,
                                  'status': self._media_status()}
            if kind == 'LOAD':
                self._freeze_position()
                url = str(payload.get('contentId') or '')
                stem = url.rsplit('/', 1)[-1].rsplit('.', 1)[0].replace('%20', ' ') or 'Loaded media'
                self.tracks = [{'title': stem[:80], 'artist': 'Emulated stream', 'duration_s': 0,
                                'content_id': url}]
                self.track = 0
                self._position_base = float(payload.get('currentTime') or 0)
                self._position_since = time.monotonic()
                self.player_state = 'PLAYING' if payload.get('autoplay', True) else 'PAUSED'
                return MEDIA_NS, {'type': 'MEDIA_STATUS', 'requestId': request_id,
                                  'status': self._media_status()}
            if kind in ('PLAY', 'PAUSE', 'STOP'):
                self._freeze_position()
                self.player_state = {'PLAY': 'PLAYING', 'PAUSE': 'PAUSED', 'STOP': 'STOPPED'}[kind]
                if kind == 'STOP':
                    self._position_base = 0.0
                return MEDIA_NS, {'type': 'MEDIA_STATUS', 'requestId': request_id,
                                  'status': self._media_status()}
            if kind in ('QUEUE_NEXT', 'QUEUE_PREV'):
                self.track = (self.track + (1 if kind == 'QUEUE_NEXT' else -1)) % len(self.tracks)
                self._position_base = 0.0
                self._position_since = time.monotonic()
                return MEDIA_NS, {'type': 'MEDIA_STATUS', 'requestId': request_id,
                                  'status': self._media_status()}
        return namespace, {'type': 'INVALID_REQUEST', 'requestId': request_id,
                           'reason': 'unsupported message'}
