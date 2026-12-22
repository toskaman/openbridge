"""Site feeds for the industrial glasses screens: MQTT, an HTTP webhook and a Modbus TCP poller.

All three turn what the site already has into openbridge.hud/1 messages (src/glasses/industrial.py) and send the
wearer's answers back (acknowledgements, procedure steps, reports):

    MQTT     subscribe  openbridge/hud/in/#        any JSON message (or a batch) published there is shown
             publish    openbridge/hud/out/<event>/<id>   acked, seen, step_done, procedure_finished, ...
    Webhook  POST /hud  (JSON, Bearer token)       same messages over HTTP; GET /hud/state, GET /hud/events?after=N
             optional callback URL: every record is POSTed there as JSON
    Modbus   polls holding registers (function 3) and raises / clears alarms from thresholds, with hysteresis

Standard library only, like the rest of the runtime. LAN use: the MQTT client refuses public brokers, the webhook
binds to 127.0.0.1 unless told otherwise and then requires a token.
"""
from __future__ import annotations

import hashlib
import logging
import hmac
import json
import socket
import ssl
import struct
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from ..glasses.industrial import HudMessageError, MAX_MESSAGE_BYTES

_log = logging.getLogger(__name__)

IN_TOPIC = 'openbridge/hud/in/#'
OUT_PREFIX = 'openbridge/hud/out'
SIGNATURE_HEADER = 'X-OpenBridge-Signature'


def _build_server_ssl_context(ca_cert=None, client_cert=None, client_key=None):
    """Server-side context only: PROTOCOL_TLS_SERVER floored at TLS 1.2.

    Kept separate from _build_ssl_context so a server wrap_socket can never inherit a
    create_default_context flow through a merged return.
    """
    if client_key and not client_cert:
        raise ValueError('client_key requires client_cert')
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    if client_cert:
        ctx.load_cert_chain(certfile=client_cert, keyfile=client_key)
    if ca_cert:
        ctx.load_verify_locations(cafile=ca_cert)
        ctx.verify_mode = ssl.CERT_REQUIRED
    return ctx


def _build_ssl_context(ssl_context=None, ca_cert=None, client_cert=None, client_key=None,
                       tls=False, server_side=False):
    if ssl_context is not None:
        try:
            if ssl_context.minimum_version < ssl.TLSVersion.TLSv1_2:
                ssl_context.minimum_version = ssl.TLSVersion.TLSv1_2
        except Exception:
            _log.debug('could not enforce the TLS 1.2 floor on the caller SSL context', exc_info=True)
        return ssl_context
    if client_key and not client_cert:
        raise ValueError('client_key requires client_cert')
    if not (tls or ca_cert or client_cert):
        return None
    if server_side:
        return _build_server_ssl_context(ca_cert=ca_cert, client_cert=client_cert, client_key=client_key)
    ctx = ssl.create_default_context(cafile=ca_cert)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    if client_cert:
        ctx.load_cert_chain(certfile=client_cert, keyfile=client_key)
    return ctx


def sign_payload(secret, body: bytes) -> str:
    """Return an HMAC-SHA256 signature header value ('sha256=<hex>') for a raw payload."""
    key = secret.encode('utf-8') if isinstance(secret, str) else bytes(secret)
    return 'sha256=' + hmac.new(key, body, hashlib.sha256).hexdigest()


def verify_signature(secret, body: bytes, signature: str) -> bool:
    """Verify an HMAC-SHA256 signature ('sha256=<hex>' or raw hex) in constant time."""
    if not secret or not signature:
        return False
    expected = sign_payload(secret, body)
    got = signature.strip()
    if not got.startswith('sha256='):
        got = 'sha256=' + got
    return hmac.compare_digest(got.encode('ascii', 'ignore'), expected.encode('ascii'))


class _TokenBucket:
    """Thread-safe token bucket rate limiter."""

    def __init__(self, rate, burst=None, clock=None):
        rate = float(rate)
        if rate <= 0:
            raise ValueError('max_requests_per_second must be > 0')
        self.rate = rate
        self.capacity = float(burst if burst is not None else max(1.0, rate))
        if self.capacity <= 0:
            raise ValueError('rate_limit_burst must be > 0')
        self._clock = clock or time.monotonic
        self.tokens = self.capacity
        self.updated = self._clock()
        self._lock = threading.Lock()

    def allow(self, cost=1.0) -> bool:
        with self._lock:
            now = self._clock()
            elapsed = max(0.0, now - self.updated)
            self.updated = now
            self.tokens = min(self.capacity, self.tokens + elapsed * self.rate)
            if self.tokens >= cost:
                self.tokens -= cost
                return True
            return False

    def retry_after(self, cost=1.0) -> float:
        with self._lock:
            deficit = max(0.0, cost - self.tokens)
            return deficit / self.rate if deficit > 0 else 0.0


def _locked(lock):
    return lock if lock is not None else threading.RLock()


def _deliver(engine, hub, lock, payload):
    """Hand one message to the engine (through the hub when there is one, so the screen updates at once)."""
    with _locked(lock):
        if hub is not None:
            return hub.hud(payload)
        return engine.ingest(payload)


# ====================================================================== MQTT

class MqttFeed:
    """Subscribe to the site's HUD topic on a LAN broker; publish the wearer's answers back."""

    def __init__(self, engine, host, port=None, topic=IN_TOPIC, out_prefix=OUT_PREFIX, username=None, password=None,
                 hub=None, lock=None, client_factory=None, tls=False, ssl_context=None, ca_cert=None,
                 client_cert=None, client_key=None):
        self.engine, self.hub, self.lock = engine, hub, lock
        self.ssl_context = _build_ssl_context(ssl_context=ssl_context, ca_cert=ca_cert,
                                              client_cert=client_cert, client_key=client_key, tls=tls)
        default_port = 8883 if self.ssl_context is not None else 1883
        self.host = host
        self.port = int(default_port if port is None else port)
        self.topic, self.out_prefix = topic, out_prefix.rstrip('/')
        self.username, self.password = username, password
        self._factory = client_factory
        self.client = None
        self.stats = {'messages': 0, 'refused': 0, 'published': 0, 'reconnects': 0, 'last_error': ''}
        self._out = []
        self._out_lock = threading.Lock()
        self._stop = threading.Event()
        engine.listeners.append(self._queue_out)

    @property
    def tls(self):
        return self.ssl_context is not None

    def wrap_socket(self, sock, server_hostname=None):
        if self.ssl_context is None:
            return sock
        return self.ssl_context.wrap_socket(sock, server_hostname=server_hostname or self.host)

    def _new_client(self):
        if self._factory:
            return self._factory()
        from ..adapters.mqtt import Client
        if self.ssl_context is not None:
            try:
                return Client(self.host, self.port, self.username, self.password,
                              client_id='openbridge-hud', ssl_context=self.ssl_context)
            except TypeError:
                client = Client(self.host, self.port, self.username, self.password, client_id='openbridge-hud')
                client.ssl_context = self.ssl_context
                return client
        return Client(self.host, self.port, self.username, self.password, client_id='openbridge-hud')

    def _queue_out(self, rec):
        with self._out_lock:
            self._out.append(rec)
            del self._out[:-200]

    def start(self):
        threading.Thread(target=self._run, name='hud-mqtt', daemon=True).start()
        return self

    def stop(self):
        self._stop.set()
        if self.client is not None:
            self.client.close()

    def step(self, timeout=0.2):
        """One round: receive, then publish what the wearer did. Used by the thread and by tests."""
        for topic, payload in self.client.poll(timeout=timeout):
            if topic.startswith(self.out_prefix + '/'):
                continue                                  # our own answers, if the filter overlaps
            try:
                _deliver(self.engine, self.hub, self.lock, payload)
                self.stats['messages'] += 1
            except HudMessageError as e:
                self.stats['refused'] += 1
                self.stats['last_error'] = str(e)[:120]
        with self._out_lock:
            out, self._out = self._out, []
        for rec in out:
            topic = '%s/%s/%s' % (self.out_prefix, rec['event'], rec['id'].replace('#', '_').replace('+', '_'))
            self.client.publish(topic[:250], json.dumps(rec, default=str).encode('utf-8'))
            self.stats['published'] += 1

    def connect(self):
        self.client = self._new_client()
        self.client.connect()
        self.client.subscribe(self.topic)
        return self

    def _run(self):
        delay = 1.0
        while not self._stop.is_set():
            try:
                if self.client is None or self.client.sock is None:
                    self.connect()
                    delay = 1.0
                self.step()
            except OSError as e:                           # MqttError is an OSError: reconnect with back-off
                self.stats['last_error'] = str(e)[:120]
                self.stats['reconnects'] += 1
                if self.client is not None:
                    self.client.close()
                self._stop.wait(delay)
                delay = min(delay * 2, 30.0)


# ====================================================================== Webhook

class WebhookFeed:
    """POST /hud with a JSON message (or a list). GET /hud/state for what the wearer sees, /hud/events for answers."""

    def __init__(self, engine, port=8795, host='127.0.0.1', token=None, callback=None, hub=None, lock=None,
                 callback_token=None, hmac_secret=None, max_requests_per_second=None, rate_limit_burst=None,
                 rate_clock=None, ssl_context=None, ca_cert=None, client_cert=None, client_key=None,
                 server_cert=None, server_key=None):
        if host not in ('127.0.0.1', 'localhost', '::1') and not (token or callback_token or hmac_secret):
            raise ValueError('a webhook reachable from the network needs a token (--webhook-token)')
        self.engine, self.hub, self.lock = engine, hub, lock
        self.token, self.callback = token, _check_callback(callback)
        self.callback_token = callback_token
        self.hmac_secret = hmac_secret
        self._limiter = (None if max_requests_per_second is None
                         else _TokenBucket(max_requests_per_second, burst=rate_limit_burst, clock=rate_clock))
        self._server_ssl_context = None
        self._callback_ssl_context = None
        if ssl_context is not None:
            # Floor every accepted context at TLS 1.2, even a caller-built one.
            try:
                if ssl_context.minimum_version < ssl.TLSVersion.TLSv1_2:
                    ssl_context.minimum_version = ssl.TLSVersion.TLSv1_2
            except Exception:
                _log.debug('could not enforce the TLS 1.2 floor on the caller SSL context', exc_info=True)
            if getattr(ssl_context, 'protocol', None) == ssl.PROTOCOL_TLS_SERVER:
                raise ValueError('WebhookFeed ssl_context must be a client context; '
                                 'build the server context with server_cert/server_key')
            self._callback_ssl_context = ssl_context
        if server_cert or server_key:
            self._server_ssl_context = _build_server_ssl_context(
                ca_cert=ca_cert, client_cert=server_cert, client_key=server_key)
        elif self._callback_ssl_context is None and (ca_cert or client_cert or client_key):
            self._callback_ssl_context = _build_ssl_context(ca_cert=ca_cert, client_cert=client_cert,
                                                            client_key=client_key, server_side=False)
        self.ssl_context = self._server_ssl_context or self._callback_ssl_context
        self._callback_opener = (
            urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect,
                                        urllib.request.HTTPSHandler(context=self._callback_ssl_context))
            if self._callback_ssl_context is not None else None
        )
        self.events = []                                   # (seq, record) answers, for GET /hud/events
        self.seq = 0
        self.stats = {'accepted': 0, 'refused': 0, 'unauthorised': 0, 'rate_limited': 0,
                      'callbacks': 0, 'callback_errors': 0}
        engine.listeners.append(self._on_record)
        feed = self

        class Handler(BaseHTTPRequestHandler):
            server_version = 'OpenBridgeHUD/1'

            def log_message(self, *a):                     # quiet
                pass

            def _send(self, code, doc, extra_headers=None):
                body = json.dumps(doc, default=str).encode('utf-8')
                self.send_response(code)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(body)))
                self.send_header('Cache-Control', 'no-store')
                self.send_header('X-Content-Type-Options', 'nosniff')
                if extra_headers:
                    for k, v in extra_headers.items():
                        self.send_header(k, v)
                self.end_headers()
                self.wfile.write(body)

            def _drain_body(self):
                # Consume a small request body before closing on 401/429: an unread
                # body can make Windows reset the connection instead of
                # delivering the error response.
                try:
                    n = int(self.headers.get('Content-Length') or 0)
                except ValueError:
                    n = 0
                if 0 < n <= MAX_MESSAGE_BYTES:
                    self.rfile.read(n)

            def _check_rate_limit(self):
                if feed._limiter is None or feed._limiter.allow():
                    return True
                feed.stats['rate_limited'] += 1
                return False

            def _match_token(self, expected):
                got = self.headers.get('Authorization', '')
                if hmac.compare_digest(got.encode(), ('Bearer ' + expected).encode()):
                    return True
                alt = self.headers.get('X-OpenBridge-Token', '')
                return bool(alt) and hmac.compare_digest(alt.encode(), expected.encode())

            def _authorised_get(self):
                if feed.token:
                    ok = hmac.compare_digest(self.headers.get('Authorization', '').encode(),
                                             ('Bearer ' + feed.token).encode())
                elif feed.callback_token:
                    ok = self._match_token(feed.callback_token)
                elif feed.hmac_secret:
                    ok = self._match_token(feed.hmac_secret)
                else:
                    return True
                if not ok:
                    feed.stats['unauthorised'] += 1
                return ok

            def _authorised_post_headers(self):
                if feed.token:
                    ok = hmac.compare_digest(self.headers.get('Authorization', '').encode(),
                                             ('Bearer ' + feed.token).encode())
                    if not ok:
                        feed.stats['unauthorised'] += 1
                        return False
                elif feed.callback_token:
                    if not self._match_token(feed.callback_token) and not self.headers.get(SIGNATURE_HEADER):
                        feed.stats['unauthorised'] += 1
                        return False
                if feed.hmac_secret and not self.headers.get(SIGNATURE_HEADER):
                    feed.stats['unauthorised'] += 1
                    return False
                return True

            def _authorised_post_body(self, raw):
                sig = self.headers.get(SIGNATURE_HEADER, '')
                if feed.hmac_secret:
                    if not verify_signature(feed.hmac_secret, raw, sig):
                        feed.stats['unauthorised'] += 1
                        return False
                elif sig:
                    secret = feed.callback_token or feed.token
                    if secret and not verify_signature(secret, raw, sig):
                        feed.stats['unauthorised'] += 1
                        return False
                return True

            def do_GET(self):
                if not self._check_rate_limit():
                    retry = max(1, int(round(feed._limiter.retry_after() + 0.499)))
                    return self._send(429, {'error': 'rate limit exceeded'}, {'Retry-After': str(retry)})
                if not self._authorised_get():
                    return self._send(401, {'error': 'unauthorised'})
                path, _, query = self.path.partition('?')
                if path == '/hud/state':
                    with _locked(feed.lock):
                        return self._send(200, feed.engine.summary())
                if path == '/hud/events':
                    after = 0
                    for part in query.split('&'):
                        if part.startswith('after='):
                            try:
                                after = int(part[6:])
                            except ValueError:
                                pass
                    return self._send(200, {'events': [dict(r, seq=s) for s, r in feed.events if s > after],
                                            'last': feed.seq})
                if path in ('/', '/hud'):
                    return self._send(200, {'service': 'OpenBridge industrial HUD', 'post': '/hud',
                                            'schema': 'openbridge.hud/1', 'state': '/hud/state',
                                            'events': '/hud/events?after=0'})
                return self._send(404, {'error': 'not found'})

            def do_POST(self):
                if self.path.partition('?')[0] != '/hud':
                    return self._send(404, {'error': 'not found'})
                if not self._check_rate_limit():
                    self._drain_body()
                    retry = max(1, int(round(feed._limiter.retry_after() + 0.499)))
                    return self._send(429, {'error': 'rate limit exceeded'}, {'Retry-After': str(retry)})
                if not self._authorised_post_headers():
                    self._drain_body()
                    return self._send(401, {'error': 'unauthorised'})
                try:
                    n = int(self.headers.get('Content-Length') or 0)
                except ValueError:
                    n = -1
                if n <= 0 or n > MAX_MESSAGE_BYTES:
                    feed.stats['refused'] += 1
                    return self._send(413 if n > 0 else 400, {'error': 'body must be 1..%d bytes' % MAX_MESSAGE_BYTES})
                raw = self.rfile.read(n)
                if not self._authorised_post_body(raw):
                    return self._send(401, {'error': 'unauthorised'})
                try:
                    out = _deliver(feed.engine, feed.hub, feed.lock, raw)
                except HudMessageError as e:
                    feed.stats['refused'] += 1
                    return self._send(400, {'error': str(e)})
                feed.stats['accepted'] += out.get('accepted', 0)
                return self._send(202, dict(out, last_event=feed.seq))

        self.server = ThreadingHTTPServer((host, int(port)), Handler)
        self.server.daemon_threads = True
        if self._server_ssl_context is not None:
            # _server_ssl_context is built only by _build_server_ssl_context
            # (PROTOCOL_TLS_SERVER, floored at TLS 1.2); caller contexts never reach this wrap.
            self.server.socket = self._server_ssl_context.wrap_socket(self.server.socket, server_side=True)
        self.port = self.server.server_address[1]
        self._started = False

    def _on_record(self, rec):
        self.seq += 1
        self.events.append((self.seq, rec))
        del self.events[:-500]
        if self.callback:
            threading.Thread(target=self._post_callback, args=(rec,), daemon=True).start()

    def _post_callback(self, rec):
        try:
            body = json.dumps(rec, default=str).encode('utf-8')
            headers = {'Content-Type': 'application/json'}
            if self.callback_token:
                headers['Authorization'] = 'Bearer ' + self.callback_token
            sig_key = self.hmac_secret or self.callback_token
            if sig_key:
                headers[SIGNATURE_HEADER] = sign_payload(sig_key, body)
            req = urllib.request.Request(self.callback, data=body, headers=headers, method='POST')
            opener = self._callback_opener or _CALLBACK_OPENER
            opener.open(req, timeout=5).close()
            self.stats['callbacks'] += 1
        except OSError:
            self.stats['callback_errors'] += 1

    def start(self):
        if not self._started:
            self._started = True
            threading.Thread(target=self.server.serve_forever, name='hud-webhook', daemon=True).start()
        return self

    def stop(self):
        if self._started:
            self._started = False
            self.server.shutdown()
        self.server.server_close()


# ====================================================================== Modbus TCP

class ModbusError(OSError):
    pass


def read_holding_registers(sock, unit, address, count, tid=1):
    """Modbus TCP function 3. Returns a list of unsigned 16-bit values."""
    if not 1 <= count <= 125:
        raise ValueError('count must be 1..125')
    pdu = struct.pack('>BHH', 3, address, count)
    sock.sendall(struct.pack('>HHHB', tid & 0xFFFF, 0, len(pdu) + 1, unit) + pdu)
    head = _recv_exact(sock, 7)
    _, proto, length, _unit = struct.unpack('>HHHB', head)
    if proto != 0 or not 2 <= length <= 260:
        raise ModbusError('bad Modbus header')
    body = _recv_exact(sock, length - 1)
    if body[0] & 0x80:
        raise ModbusError('Modbus exception %d' % body[1])
    if body[0] != 3 or body[1] != 2 * count:
        raise ModbusError('unexpected Modbus answer')
    return list(struct.unpack('>%dH' % count, body[2:2 + 2 * count]))


def _recv_exact(sock, n):
    buf = b''
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise ModbusError('connection closed')
        buf += chunk
    return buf


class ModbusRule:
    """One register watched for thresholds. Above `critical` (or `warning`) -> alarm; back under `clear` -> cleared.

    {"id": "press-7/oil-temp", "register": 0, "scale": 0.1, "signed": false, "title": "Press 7 overheating",
     "unit": "°C", "warning": 80, "critical": 85, "clear": 78, "location": "Line B - Station 3", "below": false}
    `below: true` watches for low values instead (pressure, level).
    """

    def __init__(self, d):
        self.id, self.register = str(d['id']), int(d['register'])
        self.scale, self.signed = float(d.get('scale', 1.0)), bool(d.get('signed', False))
        self.title, self.unit = str(d.get('title') or self.id), str(d.get('unit', ''))
        self.warning = d.get('warning')
        self.critical = d.get('critical')
        self.below = bool(d.get('below', False))
        default_clear = self.warning if self.warning is not None else self.critical
        self.clear = float(d.get('clear', default_clear))
        self.location, self.detail = str(d.get('location', '')), str(d.get('detail', ''))
        self.state = 'normal'

    def value(self, raw):
        if self.signed and raw >= 0x8000:
            raw -= 0x10000
        return round(raw * self.scale, 3)

    def _past(self, v, limit):
        return limit is not None and (v <= float(limit) if self.below else v >= float(limit))

    def evaluate(self, v, source):
        """Returns a HUD message when the state changes, else None."""
        if self._past(v, self.critical):
            new, limit = 'critical', self.critical
        elif self._past(v, self.warning):
            new, limit = 'warning', self.warning
        elif self.state != 'normal' and not (v < self.clear if not self.below else v > self.clear):
            return None                                   # hysteresis: stay in alarm until past the clear level
        else:
            new, limit = 'normal', None
        if new == self.state:
            return None if new == 'normal' else {'type': 'alarm', 'id': self.id, 'severity': new, 'title': self.title,
                                                  'value': v, 'unit': self.unit, 'limit': limit,
                                                  'location': self.location, 'detail': self.detail, 'source': source,
                                                  '_refresh': True}
        self.state = new
        if new == 'normal':
            return {'type': 'clear', 'id': self.id, 'source': source}
        return {'type': 'alarm', 'id': self.id, 'severity': new, 'title': self.title, 'value': v, 'unit': self.unit,
                'limit': limit, 'location': self.location, 'detail': self.detail, 'source': source}


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None   # a redirect could send the operator's answers to another host: refused


# Callbacks go straight to the declared host: no proxy, no redirect.
_CALLBACK_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect)


def _check_callback(url):
    """The answer callback must be an http(s) URL on the local network (same rule as the MQTT broker and the
    Modbus device), so operator answers cannot be sent to the internet by mistake."""
    if not url:
        return None
    from urllib.parse import urlsplit
    from ..fabric import netguard
    parts = urlsplit(url)
    if parts.scheme not in ('http', 'https') or not parts.hostname or not netguard.local_host(parts.hostname):
        raise PermissionError('refusing a callback outside the local network: %r' % (url,))
    return url


class ModbusPoller:
    """Poll a PLC (or the demo simulator) and turn register thresholds into alarms."""

    def __init__(self, engine, host, port=502, unit=1, rules=(), interval=0.5, hub=None, lock=None, source=None):
        from ..fabric import netguard
        if not netguard.local_host(host):
            raise PermissionError('refusing a non-local Modbus device %r' % (host,))
        self.engine, self.hub, self.lock = engine, hub, lock
        self.host, self.port, self.unit, self.interval = host, int(port), int(unit), float(interval)
        self.rules = [r if isinstance(r, ModbusRule) else ModbusRule(r) for r in rules]
        if not self.rules:
            raise ValueError('at least one Modbus rule')
        self.source = source or 'modbus://%s:%d/%d' % (host, self.port, self.unit)
        self.values = {}
        self.stats = {'polls': 0, 'errors': 0, 'last_error': ''}
        self._stop = threading.Event()
        self.sock = None
        self._tid = 0
        self._last_sent = {}

    def poll_once(self):
        if self.sock is None:
            self.sock = socket.create_connection((self.host, self.port), timeout=3)
        lo = min(r.register for r in self.rules)
        hi = max(r.register for r in self.rules)
        self._tid += 1
        regs = read_holding_registers(self.sock, self.unit, lo, hi - lo + 1, self._tid)
        self.stats['polls'] += 1
        out = []
        for r in self.rules:
            v = r.value(regs[r.register - lo])
            self.values[r.id] = v
            msg = r.evaluate(v, self.source)
            if msg is None:
                continue
            refresh = msg.pop('_refresh', False)
            if refresh and abs(self._last_sent.get(r.id, v) - v) < max(abs(v) * 0.01, 0.1):
                continue                                   # same alarm, value barely moved: do not re-send
            self._last_sent[r.id] = v
            _deliver(self.engine, self.hub, self.lock, msg)
            out.append(msg)
        return out

    def start(self):
        threading.Thread(target=self._run, name='hud-modbus', daemon=True).start()
        return self

    def stop(self):
        self._stop.set()
        if self.sock is not None:
            self.sock.close()

    def _run(self):
        while not self._stop.is_set():
            try:
                self.poll_once()
            except (OSError, ValueError) as e:
                self.stats['errors'] += 1
                self.stats['last_error'] = str(e)[:120]
                if self.sock is not None:
                    try:
                        self.sock.close()
                    except OSError:
                        pass
                    self.sock = None
                self._stop.wait(2.0)
                continue
            self._stop.wait(self.interval)


def load_rules(path):
    """Modbus rules file: {"unit": 1, "interval": 0.5, "rules": [...]} or a bare list of rules."""
    with open(path, encoding='utf-8') as f:
        doc = json.load(f)
    if isinstance(doc, list):
        return {'rules': doc}
    return doc
