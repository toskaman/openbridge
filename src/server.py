"""Loopback-only demo server with explicit host/origin and CSRF boundaries."""
import argparse
import errno
import hmac
import http.client
import json
import logging
import re
import signal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import secrets
import threading
import time
import subprocess
import os
import sqlite3
import queue
from urllib.parse import urlsplit, parse_qs
from .adapters.android import AndroidAdapter
from .adapters.freebox import FreeboxAdapter
from .adapters.simulated import discover
from .core.policy import inspect_device
from .ai.broker import ModelBlocked
from .core.transactions import TransactionEngine, TransactionBlocked
from .adapters.simulated_setting import SimulatedSetting
from .adapters.android_events import AndroidEventMonitor
from .ai.local_meta import LocalMetaBroker
from .ai.glimmer import GlimmerBroker
from .core.agent import DeviceAgent, AgentBlocked
from .ai import registry
from .fabric import discovery as fabric_discovery
from .fabric import relay as fabric_relay
from .fabric import pairing_qr as relay_pairing_qr
from .runtime.http_guard import GuardedHandlerMixin, GuardedServerMixin

_log = logging.getLogger(__name__)

UI = Path(__file__).parent / 'ui'
ASSETS = {'/': ('index.html', 'text/html; charset=utf-8'), '/style.css': ('style.css', 'text/css'), '/app.js': ('app.js', 'text/javascript'), '/shell.js': ('shell.js', 'text/javascript'), '/command_center.js': ('command_center.js', 'text/javascript'), '/explorer.js': ('explorer.js', 'text/javascript'), '/replay.js': ('replay.js', 'text/javascript'),
          '/motion/orb_canvas.js': ('motion/orb_canvas.js', 'text/javascript'), '/motion/flow_canvas.js': ('motion/flow_canvas.js', 'text/javascript'),
          '/motion/motion_controller.js': ('motion/motion_controller.js', 'text/javascript'), '/motion/motion_state.js': ('motion/motion_state.js', 'text/javascript'),
          '/views/studio_view.js': ('views/studio_view.js', 'text/javascript'), '/views/settings_view.js': ('views/settings_view.js', 'text/javascript'),
          '/views/workflows_view.js': ('views/workflows_view.js', 'text/javascript'), '/views/controls_view.js': ('views/controls_view.js', 'text/javascript'),
          '/i18n.js': ('i18n.js', 'text/javascript'), '/airquality.js': ('airquality.js', 'text/javascript'),
          '/favicon.svg': ('favicon.svg', 'image/svg+xml'),
          '/i18n/fr.json': ('i18n/fr.json', 'application/json; charset=utf-8'),
          '/fonts/BricolageGrotesque.woff2': ('fonts/BricolageGrotesque.woff2', 'font/woff2'),
          '/fonts/InstrumentSans.woff2': ('fonts/InstrumentSans.woff2', 'font/woff2')}

# Campaign One §3.6 HTTP hardening: request size caps and client patience.
MAX_URL_BYTES = 8192            # request-target ceiling (stdlib guards the 64 KiB line; this is the app boundary)
MAX_QUERY_FIELDS = 100          # parse_qs field flood ceiling
MAX_BODY_BYTES = 8192           # default JSON body ceiling
MAX_BODY_MANIFEST_BYTES = 65_536      # manifests/workflows carry signed plans
MAX_BODY_TRANSCRIBE_BYTES = 700_000   # voice/transcribe carries base64 audio
HEADER_TIMEOUT_S = 5            # slow-client patience for request line + headers
BODY_TIMEOUT_S = 15             # total body patience: socket timeout is per-recv, so a 1-byte drip would otherwise hold a handler thread forever
HEADER_DEADLINE_S = 10         # total patience for request line + headers (HEADER_TIMEOUT_S is per recv)
MAX_CONNECTIONS = 128          # concurrent connections; more are closed before a thread starts


def _header_all(headers, name):
    """Case-insensitive multi-value header lookup that never raises.

    BaseHTTPRequestHandler normally supplies an EmailMessage (get_all), but the
    HTTP/0.9 path supplies a plain dict — fail closed there instead of raising
    AttributeError in the handler thread."""
    get_all = getattr(headers, 'get_all', None)
    if callable(get_all):
        try:
            return list(get_all(name, []))
        except (AttributeError, TypeError, ValueError):
            return []
    if isinstance(headers, dict):
        want = name.lower()
        return [value for key, value in headers.items() if isinstance(key, str) and key.lower() == want]
    return []


def _header_one(headers, name, default=None):
    values = _header_all(headers, name)
    return values[0] if values else default


def _query_params(path):
    """Bounded query parsing: None when the query floods the field cap."""
    try:
        return parse_qs(urlsplit(path).query, max_num_fields=MAX_QUERY_FIELDS)
    except ValueError:
        return None


def _push_air_alert(server, alerts):
    """Speak a due air-quality alert on this PC and on every paired, reachable Companion.

    The PC player lives in the OpenBridge process, so the alert still speaks when the browser page is closed.
    The phone keeps talking while the Companion runs; it applies its own on/off switch and its own volume, and
    never speaks a sentence it did not receive from a signed PC command.
    """
    voice = getattr(server, 'voice', None)
    if voice is not None:
        try:
            voice.speak_alerts(alerts)
        except Exception:  # noqa: BLE001 - a missing speaker never stops the phone push or the monitor
            pass
    config = getattr(getattr(server, 'airquality', None), 'config', None) or {}
    if not config.get('phone_alerts', True):
        return
    relays = getattr(getattr(server, 'relays', None), 'relays', None) or {}
    if not relays:
        return
    # Both languages travel: each phone reads the sentence in its own language setting. The PC language is not
    # sent, so there is no second language owner here; `text` stays French for an older Companion.
    texts = {code: ' '.join(a.get('say', {}).get(code) or a.get('text', {}).get(code) or '' for a in alerts)[:480]
             for code in ('fr', 'en')}
    if not texts['fr'].strip() and not texts['en'].strip():
        return
    params = {'text': texts['fr'], 'text_fr': texts['fr'], 'text_en': texts['en']}
    def push():
        for rid, relay in list(relays.items()):
            if not isinstance(relay, dict) or not relay.get('online'):
                continue
            try:
                relay['send'](relay, fabric_relay.command(relay['key'], rid, 'say', dict(params)))
            except (fabric_relay.RelayError, OSError, ValueError, KeyError):
                continue      # the next alert tries again; a failed push never marks the relay offline

    # A Companion that stopped answering must not hold the reader thread for its 25 s timeout.
    threading.Thread(target=push, name='openbridge-airquality-phone', daemon=True).start()


def _read_body(rfile, length):
    """Read exactly length bytes or raise. A monotonic total deadline bounds slow-drip bodies.

    Raises TimeoutError when the drip outlasts BODY_TIMEOUT_S (both POST paths map it to
    400 and free the handler thread) and ValueError when the client closes mid-body."""
    deadline = time.monotonic() + BODY_TIMEOUT_S
    chunks = []
    remaining = length
    read1 = getattr(rfile, 'read1', None)
    while remaining > 0:
        if time.monotonic() >= deadline:
            raise TimeoutError('Request body too slow')
        chunk = read1(min(remaining, 65536)) if read1 is not None else rfile.read(1)
        if not chunk:
            raise ValueError()
        chunks.append(chunk)
        remaining -= len(chunk)
    return b''.join(chunks)


class LocalServer(GuardedServerMixin, ThreadingHTTPServer):
    max_connections = MAX_CONNECTIONS
    header_deadline_s = HEADER_DEADLINE_S
    # On Windows SO_REUSEADDR lets a second server share a port that is in use; the owner would then reach either one.
    allow_reuse_address = os.name != 'nt'

    def server_close(self):
        startup_stop=getattr(self,'_startup_stop',None)
        if startup_stop is not None:
            try:startup_stop.set()
            except Exception:pass
        stop=getattr(self,'_companion_auto_stop',None)
        if stop is not None:
            try:stop.set()
            except Exception:pass
        apk=getattr(self,'_companion_apk_http',None)
        if apk is not None:
            try:
                apk.shutdown()
                apk.server_close()
            except Exception:pass
            self._companion_apk_http=None
        ab=getattr(self,'audio_bridge',None)
        if ab is not None:
            try:ab.stop()
            except Exception:pass
        cp=getattr(self,'crowpanel_bridge',None)
        if cp is not None:
            try:cp.stop()
            except Exception:pass
            self.crowpanel_bridge=None
        sg=getattr(self,'spatial_gateway',None)
        if sg is not None:
            try:sg.stop()
            except Exception:pass
            self.spatial_gateway=None
        air=getattr(self,'airquality',None)
        if air is not None:
            try:air.stop()
            except Exception:pass
        voice=getattr(self,'voice',None)
        if voice is not None:
            try:voice.close()
            except Exception:pass
        stop_windows_bridge(self)
        monitor=getattr(self,'android_events',None)
        if monitor is not None:monitor.close()
        ex=getattr(self,'runtime_executor',None)
        if ex is not None and getattr(ex,'_watchers',None) is not None:ex._watchers.stop_all()   # session-scoped watches
        super().server_close()


from contextlib import contextmanager


@contextmanager
def _crowpanel_lifecycle(srv, *, enabled=None, port=None, token=None):
    bridge = None
    stop_retry = threading.Event()
    retry_lock = threading.Lock()
    env_on = os.environ.get('OPENBRIDGE_CROWPANEL_BRIDGE', '1') != '0'
    is_enabled = env_on if enabled is None else (bool(enabled) and env_on)
    if is_enabled:
        from .runtime.crowpanel_bridge import start_crowpanel_bridge
        kwargs = {}
        if port is not None:
            kwargs['port'] = port
        if token is not None:
            kwargs['token'] = token
        try:
            bridge = start_crowpanel_bridge(srv, **kwargs)
            srv.crowpanel_bridge = bridge
        except OSError as exc:
            port_label = port if port is not None else 'default'
            print(
                f'[CrowPanelBridge] ERROR: initial bind on port {port_label} failed ({exc}); '
                'will retry in background every 10s until port is free.',
                flush=True,
            )

            def _rebind_loop():
                nonlocal bridge
                while not stop_retry.wait(10.0):
                    try:
                        started = start_crowpanel_bridge(srv, **kwargs)
                    except OSError as retry_exc:
                        print(f'[CrowPanelBridge] Rebind retry failed on port {port_label}: {retry_exc}', flush=True)
                        continue
                    with retry_lock:
                        if stop_retry.is_set():
                            started.stop()
                            return
                        bridge = started
                        srv.crowpanel_bridge = started
                    return

            threading.Thread(target=_rebind_loop, name='crowpanel-rebind', daemon=True).start()
    try:
        yield bridge
    finally:
        stop_retry.set()
        with retry_lock:
            active = bridge
        if active is not None:
            try:
                active.stop()
            except Exception:
                pass
            if getattr(srv, 'crowpanel_bridge', None) is active:
                srv.crowpanel_bridge = None


class Handler(GuardedHandlerMixin, BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.0'

    def setup(self):
        super().setup()
        try:
            self.connection.settimeout(HEADER_TIMEOUT_S)   # slow-client patience starts before the request line
        except OSError:
            pass

    def handle_one_request(self):
        try:
            super().handle_one_request()
        except ConnectionError:
            self.close_connection = True   # client vanished mid-request: nothing to answer, stay quiet

    def log_message(self, *_):
        pass  # Avoid recording request paths or identifiers.

    def reply(self, status, value, content_type='application/json'):
        data = value if isinstance(value, bytes) else json.dumps(value).encode()
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        # media-src blob: keeps the local audio worklet and object URLs working; the air page no longer plays WAVs.
        self.send_header('Content-Security-Policy', "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; media-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(data)

    def v2_post(self):
        from .runtime import api_v2
        if self.path not in api_v2.POST_ROUTES:
            return self.reply(404, {'error': 'Operation unavailable'})
        if _header_one(self.headers, 'Content-Type') != 'application/json':
            return self.reply(415, {'error': 'JSON required'})
        try:
            lengths = _header_all(self.headers, 'Content-Length')
            cap = (MAX_BODY_TRANSCRIBE_BYTES if self.path in ('/api/v2/voice/transcribe', '/api/v2/voice/oracle', '/api/v2/crowpanel/ask')
                   else MAX_BODY_MANIFEST_BYTES if self.path.startswith(('/api/v2/manifests/', '/api/v2/workflows/'))
                   else MAX_BODY_BYTES)
            if len(lengths) != 1 or _header_one(self.headers, 'Transfer-Encoding'):
                raise ValueError()
            length = int(lengths[0])
            if length < 0:
                raise ValueError()
            if length > cap:
                return self.reply(413, {'error': 'Request too large'})
            self.connection.settimeout(5)
            body = json.loads(_read_body(self.rfile, length))
        except (ValueError, TypeError, OSError):
            return self.reply(400, {'error': 'Invalid request'})
        return self.reply(*self.answer_v2(api_v2.post, self.path, body))

    def answer_v2(self, call, path, value):
        """Every request gets an answer: a handler that fails unexpectedly is a logged 500, not a cut connection."""
        try:
            return call(self.server, path, value, headers=self.headers)
        except Exception as exc:
            _log.exception('unhandled error in %s', str(path).replace('\r', '').replace('\n', '')[:200])
            return 500, {'error': 'Internal error; the detail is in the server log', 'code': 'INTERNAL',
                         'type': type(exc).__name__}

    def air_quality(self, body):
        """Air quality settings, a forced local read, a labelled voice test, and the local speech engine."""
        from . import airquality, tts
        monitor = getattr(self.server, 'airquality', None)
        if monitor is None:
            return self.reply(503, {'error': 'Air quality monitor is not running'})
        if self.path == '/api/airquality/ask':
            # One question in words, one plain answer. The question is not logged and never leaves this PC.
            from . import airquality_qa
            text = body.get('text')
            if not isinstance(text, str) or not text.strip() or len(text) > 300:
                return self.reply(400, {'error': 'text must be 1 to 300 characters'})
            snap = monitor.snapshot()
            poll = max(15, int(snap.get('config', {}).get('poll_s', 15)))
            age = snap.get('age_s')
            # No reading at all is "I cannot see the sensor", not "my last reading is old".
            stale = age is not None and age > poll * airquality_qa.STALE_FACTOR
            answer = airquality_qa.answer(text, snap.get('metrics') or {}, lang=body.get('lang'),
                                          online=bool(snap.get('online')), stale=stale)
            return self.reply(200, answer)
        if self.path == '/api/airquality/read':
            result = monitor.poll(force=True)
            snap = monitor.snapshot()
            if not result.get('ok'):
                snap['error'] = result.get('error')
            return self.reply(200, snap)
        if self.path == '/api/airquality/settings':
            patch = {k: body[k] for k in ('host', 'enabled', 'poll_s', 'repeat_s', 'phone_alerts') if k in body}
            try:
                monitor.update_config(patch)
            except ValueError as error:
                return self.reply(400, {'error': str(error)})
            return self.reply(200, monitor.snapshot())
        if self.path == '/api/airquality/test':
            # Explicit owner press in the page: fixed sample values, never written to the device and never
            # counted as a measurement. The page labels this TEST and the response says simulated: true.
            scenario = body.get('scenario')
            try:
                alert = airquality.test_alert(scenario)
            except ValueError:
                return self.reply(400, {'error': 'scenario must be pm25, co2 or co2_danger'})
            if alert is None:
                return self.reply(409, {'error': 'No alert for this sample'})
            # Both fields start with "Test": a sample number can never sound like a live reading.
            return self.reply(200, {'simulated': True, 'test': scenario, 'alert': alert,
                                    'note': 'TEST sentence with fixed sample values; the device was not read.'})
        if self.path == '/api/tts/install':
            lang = body.get('lang', 'fr')
            if lang not in tts.LANGS:
                return self.reply(400, {'error': 'lang must be fr or en'})
            player = getattr(self.server, 'voice', None)
            if player is None:
                return self.reply(503, {'error': 'Voice player is not running'})
            try:
                status = player.install_voice(lang)   # background download; poll /api/voice for completion
            except ValueError as error:
                return self.reply(400, {'error': str(error)})
            return self.reply(202, dict(status, status=tts.status()))
        # /api/tts: text to a WAV file with a local voice. Nothing leaves this PC. The caller names the
        # language of the sentence it sends (the page uses the interface language).
        lang = body.get('lang', 'fr')
        if lang not in tts.LANGS:
            return self.reply(400, {'error': 'lang must be fr or en'})
        try:
            result = tts.synthesize(body.get('text'), lang)
        except tts.TTSError as error:
            return self.reply(409, {'error': str(error)})
        headers = {'X-Speech-Engine': result['engine'], 'X-Speech-Cached': '1' if result['cached'] else '0'}
        self.reply_audio(result['wav'], headers)

    def voice(self, body):
        """The PC player: settings, an explicit sentence, and the mute button. Playback never runs in the page."""
        player = getattr(self.server, 'voice', None)
        if player is None:
            return self.reply(503, {'error': 'Voice player is not running'})
        if self.path == '/api/voice/settings':
            patch = {k: body[k] for k in ('enabled', 'auto', 'volume', 'lang') if k in body}
            try:
                return self.reply(200, player.set_settings(patch))
            except ValueError as error:
                return self.reply(400, {'error': str(error)})
        if self.path == '/api/voice/stop':
            player.stop()
            return self.reply(200, player.status())
        if self.path == '/api/voice/test':
            # An explicit test is allowed while the main voice is off: it plays a fixed, labelled sample only.
            from . import airquality
            scenario = body.get('scenario')
            try:
                alert = airquality.test_alert(scenario)
            except ValueError:
                return self.reply(400, {'error': 'scenario must be pm25, co2 or co2_danger'})
            if alert is None:
                return self.reply(409, {'error': 'No alert for this sample'})
            lang = body.get('lang', player.config.get('lang', 'fr'))
            if lang not in ('fr', 'en'):
                return self.reply(400, {'error': 'lang must be fr or en'})
            queued = player.speak(alert['say'][lang], lang, kind='test')
            return self.reply(200, {'ok': queued, 'queued': queued, 'scenario': scenario,
                                    'alert': alert, 'voice': player.status()})
        text = body.get('text')
        if not isinstance(text, str) or not text.strip() or len(text) > 400:
            return self.reply(400, {'error': 'text must be 1 to 400 characters'})
        lang = body.get('lang', player.config.get('lang', 'fr'))
        if lang not in ('fr', 'en'):
            return self.reply(400, {'error': 'lang must be fr or en'})
        queued = player.speak(text, lang, kind='manual')
        status = player.status()
        if not queued:
            if not status['enabled']:
                error = 'Voice is off'
            elif status['volume'] <= 0:
                error = 'The volume is zero'
            elif not status['owner']:
                error = 'Another OpenBridge process controls the voice'
            else:
                error = 'The voice did not start'
            return self.reply(409, {'error': error, 'voice': status})
        return self.reply(200, {'queued': True, 'voice': status})

    def reply_audio(self, data, headers=None):
        self.send_response(200)
        self.send_header('Content-Type', 'audio/wav')
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(data)

    def host_allowed(self):
        hosts = _header_all(self.headers, 'Host')
        return len(hosts) == 1 and hosts[0] == f'127.0.0.1:{self.server.server_port}'

    def do_GET(self):
        if not self.host_allowed():
            return self.reply(403, {'error': 'Untrusted host'})
        if len(self.path) > MAX_URL_BYTES:
            return self.reply(414, {'error': 'Request-target too long'})
        path = urlsplit(self.path).path
        if path.startswith('/api/v2/'):
            from .runtime import api_v2
            return self.reply(*self.answer_v2(api_v2.get, path, urlsplit(self.path).query))
        if path == '/api/airquality':
            monitor = getattr(self.server, 'airquality', None)
            if monitor is None:
                return self.reply(503, {'error': 'Air quality monitor is not running'})
            if os.environ.get('OPENBRIDGE_AIRQUALITY', '1') != '0':
                monitor.start()      # the page may be the first thing that asks, whatever launched the server
            return self.reply(200, monitor.snapshot())
        if path == '/api/voice':
            voice = getattr(self.server, 'voice', None)
            if voice is None:
                return self.reply(503, {'error': 'Voice player is not running'})
            return self.reply(200, voice.status())
        if path == '/api/tts/status':
            from . import tts
            return self.reply(200, tts.status())
        if path == '/api/device-events':
            params = _query_params(self.path)
            if params is None or params.get('source') != ['android']:
                return self.reply(400,{'error':'Explicit Android event source required'})
            self.send_response(200)
            self.send_header('Content-Type','text/event-stream')
            self.send_header('Cache-Control','no-store')
            self.send_header('X-Content-Type-Options','nosniff')
            self.end_headers()
            self.connection.settimeout(10)
            try:
                with self.server.android_events.subscribe() as subscription:
                    while True:
                        try:event=subscription.get(timeout=5)
                        except queue.Empty:
                            self.wfile.write(b': heartbeat\n\n');self.wfile.flush()
                            continue
                        if event.get('type')=='closed':break
                        self.wfile.write(('data: '+json.dumps(event)+'\n\n').encode())
                        self.wfile.flush()
            except (ConnectionError,TimeoutError,ValueError):pass
            return
        if path == '/api/session':
            return self.reply(200, {'csrf_token': self.server.csrf_token})
        if path == '/api/devices':
            params = _query_params(self.path)
            if params is None:
                return self.reply(400, {'error': 'Invalid query'})
            source = params.get('source', ['demo'])
            if source == ['android']:
                return self.reply(200, self.server.android.discover())
            if source == ['freebox']:
                return self.reply(200, self.server.freebox.discover())
            if source != ['demo']:
                return self.reply(400, {'error': 'Unknown inventory source'})
            return self.reply(200, {'devices': discover(), 'status': 'SIMULATED'})
        if path == '/api/model-status':
            from .ai import custom_provider, oracle as Oracle
            broker=self.server.model_broker
            local=broker is not None and getattr(broker,'local_only',False) is True
            available=local and broker.ready()
            try:
                connected=custom_provider.public_view(custom_provider.active())
            except Exception:
                connected=None
            try:
                intent_model=Oracle.warmup_status()
            except Exception:
                intent_model={'state': 'IDLE', 'model_id': None, 'warmup_ms': None, 'last_error': None, 'updated_at': None}
            return self.reply(200, {'cloud_inference_enabled': False, 'paid_models_built_in': False,
                                   'inference_available':available,'inference_mode':'local' if local else 'blocked',
                                   'model_id':broker.model_id if local else None,
                                   'status': 'LOCAL_META_READY' if available else 'LOCAL_META_UNAVAILABLE' if local else 'LOCAL_MODEL_DISABLED',
                                   'detail': 'No paid model is built in. Local models run on this PC; '
                                             'you can connect your own AI by hand (Settings or `openbridge ai add`).',
                                   'agent_enabled': self.server.agent is not None,
                                   'connected_ai': connected,
                                   'intent_model': intent_model})
        if path == '/api/session-changes':
            from .fabric.session import SessionError
            try:
                return self.reply(200, {'changes': self.server.session_journal.open_changes()})
            except SessionError as error:
                return self.reply(503, {'error': str(error)})
        if path == '/api/companion-install':
            return self.reply(200, dict(self.server.companion_install))
        if path == '/api/relay-direct-sync':
            store = getattr(self.server, 'relay_store', None)
            known = store.known_history() if store is not None else {}
            enrolled = getattr(getattr(self.server, 'relays', None), 'relays', None) or {}
            android = getattr(self.server, 'android', None)
            all_rids = sorted(set(known.keys()) | set(enrolled.keys()))
            devices = []
            serials = set()
            for rid in all_rids:
                meta = known.get(rid) or {}
                relay = enrolled.get(rid)
                serial = meta.get('serial')
                if not serial and isinstance(relay, dict):
                    serial = relay.get('serial')
                    if not serial:
                        dev = relay.get('device') or relay.get('handle')
                        if isinstance(dev, str) and dev:
                            if android is not None and hasattr(android, 'serial_for'):
                                try:
                                    serial = android.serial_for(dev) or dev
                                except Exception:
                                    serial = dev
                            else:
                                serial = dev
                if isinstance(serial, str) and serial:
                    serials.add(serial)
                else:
                    serial = None
                direct_sync = None
                if isinstance(relay, dict):
                    if isinstance(relay.get('direct_sync'), bool):
                        direct_sync = relay['direct_sync']
                    else:
                        decl = relay.get('declared')
                        if isinstance(decl, dict) and isinstance(decl.get('direct_sync'), bool):
                            direct_sync = decl['direct_sync']
                devices.append({
                    'relay_id': rid,
                    'serial': serial,
                    'first_paired_at': meta.get('first_paired_at'),
                    'last_paired_at': meta.get('last_paired_at'),
                    'paired': rid in enrolled,
                    'direct_sync': direct_sync,
                })
            return self.reply(200, {
                'any_ever_paired': bool(known or enrolled),
                'known_devices': devices,
                'known_serials': sorted(serials),
                'known_relay_ids': all_rids,
            })
        if path == '/api/freebox-authorization':
            return self.reply(200, dict(self.server.freebox_auth))
        if path == '/api/fabric':
            snap=self.server.fabric_snapshot
            return self.reply(200, snap if snap else {'schema_version':1,'devices':[],'links':[],'possible_duplicates':[],'providers':{},'status':'NOT_RUN'})
        if path == '/api/demo-replay':
            from .runtime.demo_replay import serve_bundle
            return self.reply(*serve_bundle())
        if path == '/api/demo-setting':
            if self.server.demo_engine is None or self.server.demo_engine.adapter.source != 'SIMULATED':
                return self.reply(409, {'error':'Simulated transaction journal unavailable'})
            try:
                return self.reply(200,self.server.demo_engine.status())
            except (TransactionBlocked,OSError,sqlite3.Error):
                return self.reply(409,{'error':'Simulated transaction journal is busy or unavailable'})
        if path in ASSETS:
            filename, content_type = ASSETS[path]
            return self.reply(200, (UI / filename).read_bytes(), content_type)
        return self.reply(404, {'error': 'Not found'})

    def do_POST(self):
        origin = f'http://127.0.0.1:{self.server.server_port}'
        token = _header_one(self.headers, 'X-CSRF-Token', '')
        if not isinstance(token, str):
            token = ''
        if (not self.host_allowed() or _header_all(self.headers, 'Origin') != [origin]
                or not hmac.compare_digest(token.encode(), self.server.csrf_token.encode())):
            return self.reply(403, {'error': 'Origin or CSRF check failed'})
        if len(self.path) > MAX_URL_BYTES:
            return self.reply(414, {'error': 'Request-target too long'})
        if self.path.startswith('/api/v2/'):
            return self.v2_post()
        if self.path not in ('/api/inspect', '/api/recommend', '/api/demo-transaction', '/api/agent-plan', '/api/agent-execute', '/api/agent-undo', '/api/agent-recover', '/api/fabric-discover', '/api/freebox-authorize', '/api/relay-pair-start', '/api/relay-pair-confirm', '/api/relay-pair-poll', '/api/relay-scan', '/api/companion-install', '/api/fabric-advise', '/api/tv-adb-connect', '/api/session-restore', '/api/watch-pair',
                          '/api/airquality/read', '/api/airquality/settings', '/api/airquality/test',
                          '/api/airquality/ask', '/api/tts', '/api/tts/install',
                          '/api/voice/settings', '/api/voice/say', '/api/voice/stop', '/api/voice/test'):
            return self.reply(404, {'error': 'Operation unavailable'})
        if _header_one(self.headers, 'Content-Type') != 'application/json':
            return self.reply(415, {'error': 'JSON required'})
        try:
            lengths = _header_all(self.headers, 'Content-Length')
            if len(lengths) != 1 or _header_one(self.headers, 'Transfer-Encoding'):
                raise ValueError()
            length = int(lengths[0])
            if length < 0:
                raise ValueError()
            if length > MAX_BODY_BYTES:
                return self.reply(413, {'error': 'Request too large'})
            self.connection.settimeout(5)
            body = json.loads(_read_body(self.rfile, length))
            if not isinstance(body, dict) or not isinstance(body.get('device_id'), str):
                raise ValueError()
            if self.path in ('/api/airquality/read', '/api/airquality/settings', '/api/airquality/test',
                             '/api/airquality/ask', '/api/tts', '/api/tts/install'):
                return self.air_quality(body)
            if self.path in ('/api/voice/settings', '/api/voice/say', '/api/voice/stop', '/api/voice/test'):
                return self.voice(body)
            source = body.get('source', 'demo')
            if self.path == '/api/demo-transaction':
                if source != 'demo' or body['device_id'] != 'demo-android' or not isinstance(body.get('transaction_id'),str):
                    raise ValueError('Only the simulated sandbox supports transactions')
                if self.server.demo_engine is None or self.server.demo_engine.adapter.source != 'SIMULATED':
                    return self.reply(409,{'error':'Simulated transaction journal unavailable'})
                try:
                    if body.get('operation')=='apply':
                        self.server.demo_engine.prepare(body['transaction_id'],body.get('target'),consent=body.get('consent'))
                        result=self.server.demo_engine.apply(body['transaction_id'])
                    elif body.get('operation')=='undo':
                        result=self.server.demo_engine.revert(body['transaction_id'])
                    else:
                        raise ValueError('Unknown simulated operation')
                    return self.reply(200,result)
                except TransactionBlocked as error:
                    return self.reply(409,{'error':str(error)})
                except (OSError,sqlite3.Error):
                    return self.reply(409,{'error':'Simulated journal unavailable; operation stopped'})
            if self.path == '/api/freebox-authorize':
                if body['device_id'] != 'freebox-local':
                    raise ValueError()
                return self.reply(*self.server.start_freebox_authorization())
            if self.path == '/api/session-restore':
                from .fabric.session import SessionError, restore
                ids = body.get('restore')
                if body['device_id'] != 'session' or not isinstance(ids, list) or not all(isinstance(i, str) for i in ids):
                    raise ValueError()
                results = []
                try:
                    changes = self.server.session_journal.open_changes()
                except SessionError as error:
                    return self.reply(503, {'error': str(error)})
                for change in changes:
                    if change['id'] in ids:
                        try:
                            state, detail = restore(change, self.server.android._run)
                        except (ValueError, OSError) as error:
                            state, detail = 'FAILED', str(error)[:120]
                        if state == 'MANUAL' and change['kind'] == 'freebox_app_authorized':
                            from .fabric.credential_vault import Vault
                            Vault().delete('freebox-app-token')
                        if state != 'FAILED':
                            try:
                                self.server.session_journal.close(change['id'], state, detail)
                            except SessionError as error:
                                return self.reply(503, {'error': str(error), 'results': results})
                    else:
                        state, detail = 'KEPT', 'Kept by the owner'
                        try:
                            self.server.session_journal.close(change['id'], 'KEPT', detail)
                        except SessionError as error:
                            return self.reply(503, {'error': str(error), 'results': results})
                    results.append({'id': change['id'], 'title': change['title'], 'device': change['device'], 'state': state, 'detail': detail})
                return self.reply(200, {'results': results})
            if self.path == '/api/tv-adb-connect':
                from .fabric.guidance import guide
                from .fabric.session import SessionError
                reg = self.server.fabric_registry
                dev = reg.devices.get(body['device_id']) if reg else None
                if dev is None or dev['category'] not in ('tv', 'media'):
                    return self.reply(409, {'error': 'Select a TV from the current discovery first'})
                ips = sorted({v for k, v in dev['weak'] if k == 'ip' and '.' in v})
                if not ips:
                    return self.reply(409, {'error': 'No local IPv4 address known for this TV'})
                manufacturer = (reg.best_value(dev['key'], 'manufacturer') or type('o', (), {'value': None})).value
                was_connected = any(f'{ips[0]}:5555' == k for k in self.server.android._handles)
                state = self.server.android.connect_network(ips[0])
                journal_error = None
                if state == 'AUTHORIZED' and not was_connected:
                    try:
                        self.server.session_journal.record('adb_network_connected', dev['label'], {'address': f'{ips[0]}:5555'}, 'not connected', 'connected')
                    except SessionError as error:
                        journal_error = str(error)
                issue = {'PORT_CLOSED': 'tv_network_debugging', 'WAITING_FOR_TV_APPROVAL': 'tv_debug_prompt', 'CONNECT_FAILED': 'tv_network_debugging'}.get(state)
                tried = [f'adb connect {ips[0]}:5555 -> {state}']
                result = {'state': state, 'guide': guide(issue, manufacturer=manufacturer or dev['label'], television=True, tried=tried) if issue else None}
                if journal_error is not None:
                    result['journal_error'] = journal_error
                return self.reply(200, result)
            if self.path == '/api/watch-pair':
                from .fabric.guidance import guide
                from .fabric.session import SessionError
                if body['device_id'] not in ('watch', 'android'):
                    raise ValueError()
                addr, code = str(body.get('address', '')), str(body.get('code', ''))
                m = __import__('re').fullmatch(r'(\d{1,3}(?:\.\d{1,3}){3}):(\d{2,5})', addr.strip())
                if not m:
                    return self.reply(200, {'state': 'NEED_INPUT', 'guide': guide('watch_wireless_debugging', manufacturer=body.get('manufacturer'))})
                state, target = self.server.android.pair_wireless(m.group(1), int(m.group(2)), code.strip())
                journal_error = None
                if state == 'AUTHORIZED':
                    try:
                        self.server.session_journal.record('adb_network_connected', 'Smartwatch' if body['device_id'] == 'watch' else 'Android device', {'address': target}, 'not connected', 'connected')
                    except SessionError as error:
                        journal_error = str(error)
                issue = {'PAIR_FAILED': 'watch_pair_failed', 'PAIRED_NOT_ADVERTISED': 'watch_wireless_debugging', 'CONNECT_FAILED': 'watch_wireless_debugging'}.get(state)
                result = {'state': state, 'guide': guide(issue, manufacturer=body.get('manufacturer')) if issue else None}
                if journal_error is not None:
                    result['journal_error'] = journal_error
                return self.reply(200, result)
            if self.path == '/api/fabric-advise':
                from .fabric import advisor
                goal = body.get('goal')
                if body['device_id'] != 'fabric' or goal not in advisor.GOALS:
                    raise ValueError()
                snap = self.server.fabric_snapshot
                if not snap:
                    return self.reply(409, {'error': 'Run discovery first'})
                steps, _ = advisor.candidate_steps(snap)
                broker = self.server.model_broker
                rules = {'step': advisor.rule_choice(steps, goal) if steps else None, 'source': 'rules', 'candidates': [s['id'] for s in steps]}
                if broker is None or getattr(broker, 'local_only', False) is not True:
                    return self.reply(200, dict(rules, summary='Local Meta model not enabled; deterministic rule shown.'))
                if not broker.ready():
                    return self.reply(409, {'error': 'Pinned local Meta model unavailable; no cloud fallback'})
                try:
                    return self.reply(200, advisor.advise(broker, snap, goal))
                except ModelBlocked as error:
                    return self.reply(200, dict(rules, summary=f'Meta advice rejected by validation ({error}); deterministic rule shown.'))
            if self.path == '/api/companion-install':
                return self.reply(*self.server.start_companion_install(body['device_id']))
            if self.path.startswith('/api/relay-'):
                try:
                    return self.reply(200, self.server.relay_action(self.path, body))
                except (fabric_relay.RelayError, OSError, ValueError) as error:
                    return self.reply(409, {'error': str(error)[:160], 'guide': self.server.guide_for_error(str(error), body.get('device_id'))})
            if self.path == '/api/fabric-discover':
                if body['device_id'] != 'fabric':
                    raise ValueError()
                providers=body.get('providers', list(fabric_discovery.DEFAULT_PROVIDERS))
                if not isinstance(providers,list) or not set(providers) <= set(fabric_discovery.DEFAULT_PROVIDERS):
                    raise ValueError()
                snap = _run_fabric_discovery(self.server, tuple(providers))
                if snap is None:
                    return self.reply(409,{'error':'A discovery is already running'})
                return self.reply(200,snap)
            if self.path.startswith('/api/agent-'):
                agent=self.server.agent
                if agent is None:
                    return self.reply(409,{'error':'Physical agent disabled. Start with --local-meta --agent.'})
                if source!='android':
                    raise ValueError('Agent works on an authorized Android USB device only')
                try:
                    if self.path=='/api/agent-plan':
                        if not agent.broker.ready():
                            return self.reply(409,{'error':'Pinned local Meta model unavailable; no cloud fallback'})
                        goal=body.get('goal','review')
                        if goal not in ('review','declutter'):raise ValueError()
                        return self.reply(200,agent.plan(body['device_id'],goal))
                    if self.path=='/api/agent-recover':
                        return self.reply(200,{'recovered':agent.recover(body['device_id'])})
                    plan_id=body.get('plan_id')
                    if not isinstance(plan_id,str):raise ValueError()
                    if self.path=='/api/agent-execute':
                        return self.reply(200,agent.execute(plan_id,body.get('consent')))
                    return self.reply(200,agent.undo(plan_id))
                except (AgentBlocked,ModelBlocked,TransactionBlocked) as error:
                    return self.reply(409,{'error':str(error)})
            if self.path == '/api/recommend':
                broker=self.server.model_broker
                local=broker is not None and getattr(broker,'local_only',False) is True
                if source=='android' and local:
                    if not broker.ready():
                        return self.reply(409,{'error':'Pinned local Meta model unavailable; no cloud fallback'})
                    report=self.server.android.inspect(body['device_id'])
                    facts={item['key']:item['value'] for item in report['evidence'] if item['key'] in ('battery_percent','storage_free_gb','screen_timeout_seconds')}
                    evidence_source='ADB'
                elif source=='demo' and body['device_id']=='demo-android':
                    facts=discover()[0]['facts'];evidence_source='SIMULATED'
                else:
                    raise ValueError('Physical facts may only use the explicitly enabled local Meta provider')
                if not local:
                    return self.reply(409, {'error': 'Model reviews use the local model only: start with --local-meta'})
                if not broker.ready():
                    return self.reply(409,{'error':'Pinned local Meta model unavailable; no cloud fallback'})
                try:
                    result = broker.recommend(facts,source=evidence_source)
                    return self.reply(200, result)
                except ModelBlocked as error:
                    return self.reply(409, {'error': str(error)})
            if source == 'android':
                result = self.server.android.inspect(body['device_id'])
            elif source == 'freebox':
                result = self.server.freebox.inspect(body['device_id'])
            elif source == 'demo':
                result = inspect_device(body['device_id'])
            else:
                raise ValueError('Unknown source')
        except (ValueError, TypeError, UnicodeError, TimeoutError):
            return self.reply(400, {'error': 'Invalid request or unknown device'})
        return self.reply(200, result)


_TUYA_ERROR_RE = re.compile(r'(?<!\d)(?:901|904|914|10054|28841002)(?!\d)')
_SECRET_KV_RE = re.compile(
    r'(?i)\b(local_key|localkey|access_secret|api_secret|client_secret|secret_key|secret|token|password)\s*[:=]\s*[\'"]?[^\s\'",;}]+[\'"]?'
)


def _redact_secret(text):
    return _SECRET_KV_RE.sub(r'\1=<redacted>', text)


def _file_stamp(path):
    try:
        return (True, Path(path).stat().st_mtime_ns)
    except OSError:
        return (False, None)


def _ha_config_path():
    try:
        from .adapters import home_assistant as _ha_mod
        for attr in ('config_path', 'default_config_path', 'default_path', 'config_file'):
            fn = getattr(_ha_mod, attr, None)
            if callable(fn):
                return Path(fn())
        for attr in ('CONFIG_PATH', 'CONFIG_FILE', 'DEFAULT_PATH'):
            val = getattr(_ha_mod, attr, None)
            if val is not None:
                return Path(val)
    except Exception:
        pass
    env_path = os.environ.get('OPENBRIDGE_HA_CONFIG')
    if env_path:
        return Path(env_path)
    from .runtime.paths import data_dir
    return data_dir() / 'home_assistant.json'


def _run_fabric_discovery(server, providers=fabric_discovery.DEFAULT_PROVIDERS):
    """Run one bounded fabric discovery and update server state; returns None if already running."""
    providers = tuple(providers)
    if not server.fabric_lock.acquire(blocking=False):
        return None
    try:
        snap, reg = fabric_discovery.run(server.fabric_adapters(providers), server.fabric_salt, providers=providers)
    finally:
        server.fabric_lock.release()
    server.fabric_snapshot = snap
    server.fabric_registry = reg
    if 'android' in providers:
        server.restore_relays()
    snap = _finish_discovery(server, providers)
    if 'android' in providers:
        from .runtime import auto_probe
        auto_probe.start(server)        # read-only: what each Android device can do (volume range...)
    if ((snap.get('providers') or {}).get('tuya') or {}).get('errors'):
        from .adapters import tuya_local
        threading.Thread(target=tuya_local.relocate_links, name='tuya-relocate', daemon=True).start()
    return snap


def _finish_discovery(server, providers):
    """Complete a graph that was just replaced. Every discovery path needs it (startup, API, order, CLI): without it
    the owner's names, aliases and spoken-order choices are lost until the next full run. Returns the snapshot."""
    snap, reg = server.fabric_snapshot, server.fabric_registry
    if 'android' in providers:
        paired = [(rid, r.get('device_key')) for rid, r in (server.relays.relays or {}).items()]
        if fabric_discovery.merge_paired(reg, paired, server.fabric_salt):   # one entry per paired phone
            snap = dict(reg.snapshot(), **{k: snap[k] for k in ('providers', 'elapsed_ms', 'generated_at') if k in snap})
            server.fabric_snapshot = snap
    from .runtime import device_names
    device_names.apply(server)          # the owner's names on the fresh discovery
    return snap


def create_server(port=18765, model_broker=None, demo_engine=None, agent_dir=None, fabric_salt=None, session_journal=None,
                  relay_store=None, pc_consent=None, adb_remember=None, host='127.0.0.1'):
    # host: the interface to listen on. 127.0.0.1 by default. Requests are still only answered when their Host header
    # is exactly 127.0.0.1:<port> (anti DNS-rebinding), so binding 0.0.0.0 inside a container only serves a port the
    # owner published on the host's loopback (docker run -p 127.0.0.1:18765:18765).
    server = LocalServer((host, port), Handler)
    # Durable pairings are opt-in per launcher (main passes a vault-backed store); tests stay hermetic.
    server.relay_store = relay_store
    server.pc_consent = pc_consent
    server.csrf_token = secrets.token_urlsafe(32)
    server.android = AndroidAdapter(remember_path=adb_remember or os.environ.get('OPENBRIDGE_ADB_KNOWN_PATH'))
    server.android_events = AndroidEventMonitor(server.android)
    server.freebox = FreeboxAdapter()
    server.model_broker = model_broker
    server.demo_engine = demo_engine
    server.fabric_snapshot = None
    from .fabric.session import SessionJournal
    server.session_journal = session_journal or SessionJournal()
    server.fabric_lock = threading.Lock()
    server.fabric_salt = fabric_salt if fabric_salt is not None else fabric_discovery.install_salt()
    def fabric_adapters(providers=None):
        from .adapters.freebox_auth import FreeboxSession
        from .fabric.credential_vault import Vault
        from .runtime.paths import data_dir
        session=None
        tuya_stamp=_file_stamp(data_dir() / 'tuya.json')
        prev_tuya_stamp=getattr(server,'_tuya_config_stamp',None)
        if prev_tuya_stamp is not None and tuya_stamp != prev_tuya_stamp:
            server.tuya=None
            server.tuya_devices=None
        server._tuya_config_stamp=tuya_stamp
        tuya=getattr(server,'tuya',None)
        if tuya is None:
            tuya_devices=getattr(server,'tuya_devices',None)
            if tuya_devices is not None:
                tuya=tuya_devices
            else:
                try:
                    from .adapters.tuya_local import TuyaBlocked, TuyaVacuum, build_tuya_device, owner_links
                    devs=[]
                    for link in owner_links():
                        try:
                            devs.append(build_tuya_device(link))
                        except (TuyaBlocked,ValueError):
                            pass
                    if devs:
                        server.tuya_devices=devs
                        if len(devs)==1 and isinstance(devs[0],TuyaVacuum):
                            server.tuya=devs[0]
                            tuya=devs[0]
                        else:
                            tuya=devs
                except (ImportError,PermissionError,ValueError,OSError):
                    tuya=None
        ha_stamp=_file_stamp(_ha_config_path())
        prev_ha_stamp=getattr(server,'_ha_config_stamp',None)
        if prev_ha_stamp is not None and ha_stamp != prev_ha_stamp:
            server.home_assistant=None
        server._ha_config_stamp=ha_stamp
        ha=getattr(server,'home_assistant',None)
        if ha is None:
            try:
                from .adapters.home_assistant import HomeAssistant, load_config
                cfg=load_config()
                ha=HomeAssistant.from_config(cfg) if cfg else None
                server.home_assistant=ha
            except (ImportError,PermissionError,ValueError,OSError):
                ha=None
        ag=getattr(server,'airgradient_one',None)
        sh=getattr(server,'shelly_ht_g3',None)
        if providers is not None and 'freebox' not in providers:   # never probe the gateway unless asked
            adapters={'android':server.android,'freebox':None,'windows':server.windows_bridge,'tuya':tuya,'home_assistant':ha}
            if ag is not None:
                adapters['airgradient_one']=ag
            if sh is not None:
                adapters['shelly_ht_g3']=sh
            return adapters
        try:
            facts=server.freebox.discover()['devices'][0]['facts']
            session=FreeboxSession(Vault(),facts['api_version'].split('.')[0])
        except (IndexError,KeyError,ValueError):
            pass
        adapters={'android':server.android,'freebox':{'public':server.freebox,'session':session},'windows':server.windows_bridge,'tuya':tuya,'home_assistant':ha}
        if ag is not None:
            adapters['airgradient_one']=ag
        if sh is not None:
            adapters['shelly_ht_g3']=sh
        return adapters
    server.fabric_adapters = fabric_adapters
    server.finish_discovery = lambda providers: _finish_discovery(server, providers)
    server.windows_bridge = None
    server._windows_bridge_lock = threading.Lock()
    server.freebox_auth = {'state': 'IDLE'}
    def start_freebox_authorization(session_factory=None):
        from .fabric.session import SessionError
        if server.freebox_auth.get('state') == 'PENDING':
            return 409, {'error': 'Authorization already pending on the Freebox screen'}
        session = (session_factory or (lambda: fabric_adapters()['freebox']['session']))()
        if session is None:
            return 409, {'error': 'Freebox not reachable on this network'}
        if session.state() == 'AUTHORIZED':
            server.freebox_auth = {'state': 'GRANTED', 'detail': 'Already authorized'}
            return 200, server.freebox_auth
        try:
            session.request_authorization()
        except Exception as error:
            server.freebox_auth = {'state': 'FAILED', 'detail': str(error)[:120]}
            return 409, server.freebox_auth
        server.freebox_auth = {'state': 'PENDING', 'detail': 'Press the check mark on the Freebox front panel'}
        def poll():
            import time
            deadline = time.monotonic() + 300
            while time.monotonic() < deadline:
                try:
                    st = session.poll_authorization()
                except Exception as error:
                    server.freebox_auth = {'state': 'FAILED', 'detail': str(error)[:120]}; return
                if st in ('granted', 'denied', 'timeout'):
                    if st == 'granted':
                        try:
                            server.session_journal.record('freebox_app_authorized', 'Freebox', {'app_id': 'fr.openbridge.devicefabric'}, 'not authorized', 'authorized (read-only)')
                        except SessionError as error:
                            server.freebox_auth = {'state': 'GRANTED', 'journal_error': str(error)}; return
                    server.freebox_auth = {'state': st.upper()}; return
                time.sleep(2)
            server.freebox_auth = {'state': 'TIMEOUT'}
        threading.Thread(target=poll, daemon=True).start()
        return 202, server.freebox_auth
    server.start_freebox_authorization = start_freebox_authorization
    server.fabric_registry = None
    server.relays = fabric_relay.RelayManager(lambda relay, msg: relay['send'](relay, msg))
    # Air quality: the AirGradient ONE is read locally on a background thread. The OpenBridge process itself
    # speaks the alerts through the small local player in `src.voice`, so the voice works when the page is closed;
    # the same alert is pushed to paired Companions through the existing signed relay channel.
    # The polling thread is started by `owner_server` (the normal `openbridge serve`) or on the first page
    # request, so unit tests that build a throwaway server never touch the network.
    from .voice import VoicePlayer
    server.voice = VoicePlayer(prepare=False)      # `owner_server` prepares it: this may download 63 MB
    from .airquality import AirQualityMonitor
    server.airquality = AirQualityMonitor(on_alert=lambda due: _push_air_alert(server, due))
    from .runtime.relay_health import RelayLedger
    server.relay_ledger = RelayLedger()
    server.relay_pending = {}          # device handle -> pairing in progress (isolated per device)
    server.relay_pending_lock = threading.Lock()
    PAIRING_TTL = 120                  # mirrors the Companion 2-minute code expiry
    PAIRING_MAX_ATTEMPTS = 5         # online code guesses per pending pairing; then a fresh code is required
    def refresh_capabilities(relay, status):
        """A signed get_status lists what the Companion supports now: an updated app (layout v3, sensors...) is used
        at once instead of keeping the capabilities declared when it was first paired."""
        caps = status.get('capabilities')
        if isinstance(caps, list):
            relay['capabilities'] = {c for c in caps if isinstance(c, str)}
        lang = status.get('language')
        if isinstance(lang, str) and lang[:2].lower() in ('en', 'fr'):
            relay['language'] = lang[:2].lower()          # result lines on that screen use its language
        if isinstance(status.get('app_version'), str):
            relay['app_version'] = status['app_version'][:20]
        if isinstance(status.get('version_code'), int) and not isinstance(status.get('version_code'), bool):
            relay['version_code'] = status['version_code']   # compared with the APK this PC can install
        if status.get('form_factor') in ('phone', 'tv', 'watch'):
            relay['form_factor'] = status['form_factor']

    def refresh_presence(device_key):
        """Cheap re-proof that an ADB device is still attached (one `adb devices`), used when a press finds its route
        lease stale (USB/Wi-Fi leases last 60 s). Only a device adb lists as `device` is refreshed; anything else stays
        stale and the press is refused as before. Returns True when the device was refreshed."""
        from .fabric.contracts import now as fabric_now
        reg = server.fabric_registry
        dev = reg.devices.get(device_key) if reg else None
        handles = set((dev or {}).get('handles', {}).values())
        if not handles:
            return False
        try:
            attached = {d['id'] for d in server.android.discover().get('devices', []) if d.get('state') == 'device'}
        except Exception:  # noqa: BLE001 - a failed probe keeps the route stale, never raises into a press
            return False
        if not handles & attached:
            return False
        seen = fabric_now()
        dev['last_seen'] = seen
        for d in (server.fabric_snapshot or {}).get('devices', []):
            if d.get('key') == device_key:
                d['last_seen'] = seen
        return True
    server.refresh_presence = refresh_presence

    def restore_relays(transport_factory=fabric_relay.http_transport):
        """Re-enroll stored pairings whose device is attached again; each is proven with a signed get_status.
        Never raises into discovery: a relay that cannot be proven stays enrolled but offline (re-probed later)."""
        store = server.relay_store
        out = []
        if store is None:
            return out
        for rid, serial, key, declared, aead_v in store.load():
            if rid in server.relays.relays:
                relay = server.relays.relays[rid]       # already enrolled: re-read its status (version, language...)
                try:
                    status = fabric_relay.verify(relay['key'], relay['send'](relay, fabric_relay.command(relay['key'], rid, 'get_status')), relay['seen']).get('params', {})
                    relay['permissions'] = dict(status.get('permissions', {}))
                    if isinstance(status.get('direct_sync'), bool):
                        relay['direct_sync'] = status['direct_sync']
                    refresh_capabilities(relay, status)
                    relay['online'] = True
                    out.append((rid, 'REFRESHED'))
                except (fabric_relay.RelayError, OSError, ValueError, KeyError):
                    relay['online'] = False
                    out.append((rid, 'OFFLINE'))
                continue
            multi = transport_factory is fabric_relay.http_transport
            candidates = []          # (urls, device_key, primary) in preference order
            handle = server.android.handle_for(serial)
            if handle is not None:
                candidates.append((server.android.relay_urls(handle), handle, True))
            if handle is None or multi:
                direct = server.android.lan_url_for_relay(rid, timeout=2.0 if multi else 1.0)
                if direct:
                    candidates.append(([direct], serial, True))
            if multi:
                # The stored serial is an ephemeral adb-wireless port: after a reconnect it
                # no longer matches any current handle, and mDNS misses while the app is
                # closed, so the pairing stayed invisible forever (screens=[]). The stored
                # key identifies the phone by signed proof: probe every current adb handle
                # nobody has claimed, but enroll probe-only candidates ONLY on proof.
                claimed = {r.get('device_key') for r in server.relays.relays.values() if isinstance(r, dict)}
                seen_keys = {dk for _u, dk, _p in candidates}
                for h in list((getattr(server.android, '_handles', {}) or {}).values()):
                    if h is None or h == handle or h in claimed or h in seen_keys:
                        continue
                    try:
                        candidates.append((server.android.relay_urls(h), h, False))
                        seen_keys.add(h)
                    except Exception:
                        continue
            if not candidates:
                continue

            def _sender(urls):
                return fabric_relay.failover_transport(urls) if multi else transport_factory(urls[0])

            def _probe(urls):
                send = _sender(urls)
                if aead_v:
                    from .fabric import aead
                    send = aead.encrypting_send(send, rid)
                params = fabric_relay.verify(
                    key, send({'key': key}, fabric_relay.command(key, rid, 'get_status')), {}).get('params', {})
                seen_rid = params.get('relay_id')
                if seen_rid is not None and seen_rid != rid:
                    raise fabric_relay.RelayError('status from a different relay')
                return send, params

            chosen = None
            last_error = None
            for urls, device_key, _primary in candidates:
                if not urls:
                    continue
                try:
                    send, status = _probe(urls)
                    chosen = (urls, device_key, send, status)
                    break
                except (fabric_relay.RelayError, OSError, ValueError, KeyError) as e:
                    last_error = e
            if chosen is None:
                primary = next((c for c in candidates if c[2]), None)
                if primary is None or not primary[0]:
                    continue            # unproven probe-only candidate: never enroll
                urls, device_key, _p = primary
                server.relays.enroll(rid, key, device_key, declared)
                relay = server.relays.relays[rid]
                relay['url'] = urls[0]
                relay['urls'] = urls
                if aead_v:
                    from .fabric import aead
                    relay['send'], relay['aead'] = aead.encrypting_send(_sender(urls), rid), aead_v
                else:
                    relay['send'] = _sender(urls)
                relay['online'] = False
                out.append((rid, 'OFFLINE: %s' % type(last_error).__name__ if last_error is not None else 'OFFLINE'))
                continue
            urls, device_key, send, status = chosen
            server.relays.enroll(rid, key, device_key, declared)
            relay = server.relays.relays[rid]
            relay['url'] = urls[0]
            relay['urls'] = urls
            if aead_v:
                from .fabric import aead
                relay['send'], relay['aead'] = aead.encrypting_send(send, rid), aead_v
            else:
                relay['send'] = send
            relay['permissions'] = dict(status.get('permissions', {}))
            if isinstance(status.get('direct_sync'), bool):
                relay['direct_sync'] = status['direct_sync']
            refresh_capabilities(relay, status)
            relay['online'] = True
            server.relay_ledger.proved(rid)
            out.append((rid, 'RESTORED'))
        return out
    server.restore_relays = restore_relays
    def finish_pairing(handle, pending, code):
        """Prove the code to the Companion (CPace when offered), enroll the relay, save the pairing."""
        try:
            rid = pending['hello']['relay_id']
            share = fabric_relay.pake_offered(pending['hello'])
            if share is not None:   # CPace: nothing on the wire allows an offline guess of the code
                key, mine = fabric_relay.pake_key(code, rid, pending['hello']['relay_nonce'], pending['pc_nonce'], share)
                first = fabric_relay.command(key, rid, 'discover_capabilities', extra={'pake_share': mine})
            else:
                if pending.get('direct'):
                    raise fabric_relay.RelayError('Direct sync requires secure CPace pairing; update the Companion first')
                key = fabric_relay.derive_key(code, pending['hello']['relay_nonce'], pending['pc_nonce'])
                first = fabric_relay.command(key, rid, 'discover_capabilities')
            reply = pending['send'](None, first)
            declared = fabric_relay.verify(key, reply, None).get('params', {})
        except fabric_relay.RelayError:     # wrong code or refused proof: count it; transport errors (OSError/
            with server.relay_pending_lock:  # TimeoutError) propagate uncounted so a flaky link cannot burn a pairing
                pending['attempts'] = pending.get('attempts', 0) + 1
                if pending['attempts'] >= PAIRING_MAX_ATTEMPTS:
                    server.relay_pending.pop(handle, None)
                    raise fabric_relay.RelayError('Too many wrong codes; start pairing again') from None
            raise
        server.relays.enroll(rid, key, pending['handle'], declared)
        server.relays.relays[rid]['send'] = pending['send']
        direct_sync = declared.get('direct_sync')
        if not isinstance(direct_sync, bool):
            hello_ds = pending['hello'].get('direct_sync')
            direct_sync = hello_ds if isinstance(hello_ds, bool) else bool(pending.get('direct'))
        server.relays.relays[rid]['direct_sync'] = direct_sync
        if 'aead1' in (declared.get('capabilities') or []):
            from .fabric import aead
            # From here on every message to this relay is sealed and every reply must be sealed.
            server.relays.relays[rid]['send'] = aead.encrypting_send(pending['send'], rid)
            server.relays.relays[rid]['aead'] = aead.VERSION
        urls = list(pending.get('urls') or [pending.get('url')])
        if len(urls) == 1:  # USB serial: no direct URL pre-pair; match mDNS by relay id now
            direct = server.android.lan_url_for_relay(rid)
            if direct and direct not in urls:
                urls.insert(0, direct)
                server.relays.relays[rid]['url'] = urls[0]
                server.relays.relays[rid]['send'] = pending['send'] = fabric_relay.failover_transport(urls)
                if server.relays.relays[rid].get('aead'):
                    from .fabric import aead as _aead
                    server.relays.relays[rid]['send'] = _aead.encrypting_send(pending['send'], rid)
        server.relays.relays[rid]['urls'] = urls
        server.relays.relays[rid]['url'] = urls[0]
        server.relay_ledger.proved(rid)
        if server.relay_store is not None:
            server.relay_store.save(rid, server.android.serial_for(pending['handle']), key, declared,
                                    server.relays.relays[rid].get('aead'))
        with server.relay_pending_lock:
            server.relay_pending.pop(handle, None)
        pairing_mode = 'cpace-direct' if pending.get('direct') else ('cpace' if fabric_relay.pake_offered(pending['hello']) else 'legacy-v1')
        return {'state': 'PAIRED', 'relay_id': rid, 'declared': declared, 'eligible_for_ble': rid in server.relays.eligible('ble_scan'),
                'pairing': pairing_mode, 'direct_sync': direct_sync}

    def relay_action(path, body, transport_factory=fabric_relay.http_transport):
        import re
        import time
        if path == '/api/relay-pair-start':
            handle = body.get('device_id')
            if not isinstance(handle, str) or not handle:
                raise fabric_relay.RelayError('Unknown device handle')
            want_qr = body.get('qr') is True
            want_direct = body.get('direct') is True
            if want_direct and want_qr:
                raise fabric_relay.RelayError('Cannot combine QR and direct sync')
            urls = server.android.relay_urls(handle)
            url = urls[0]
            send = fabric_relay.failover_transport(urls) if transport_factory is fabric_relay.http_transport else transport_factory(url)
            pc_nonce = secrets.token_hex(16)
            ask = {'op': 'pair_request', 'pc_nonce': pc_nonce, 'pake': [fabric_relay.PAKE]}
            if want_qr:
                ask['code_from'] = 'pc'      # a Companion older than 0.17 ignores it and shows its own code
            elif want_direct:
                ask['direct'] = True
            hello = send(None, ask)
            if not isinstance(hello, dict):  # mirrors R.pair: every malformed hello is RelayError, never KeyError/AttributeError
                raise fabric_relay.RelayError('Not an OpenBridge Companion (pairing hello is not an object)')
            if hello.get('protocol') != fabric_relay.PROTOCOL or not isinstance(hello.get('relay_nonce'), str):
                raise fabric_relay.RelayError('Not an OpenBridge Companion')
            rid = hello.get('relay_id')
            if not isinstance(rid, str) or not fabric_relay.RELAY_ID.match(rid):
                raise fabric_relay.RelayError('Relay omitted a valid relay id')
            pake = fabric_relay.pake_offered(hello)
            if want_direct:
                if pake is None:
                    raise fabric_relay.RelayError('Direct sync requires secure CPace pairing; update the Companion first')
                if hello.get('direct_sync') is not True:
                    raise fabric_relay.RelayError('Direct sync is disabled or unsupported on this Companion; pair with a code or QR instead')
                raw_token = hello.get('direct_token')
                direct_token = raw_token if isinstance(raw_token, str) else ''
                if not re.fullmatch(r'[0-9a-fA-F]{32}', direct_token):
                    raise fabric_relay.RelayError('Companion omitted a valid direct sync token')
                pending = {
                    'send': send,
                    'url': url,
                    'urls': urls,
                    'handle': handle,
                    'rid': rid,
                    'pc_nonce': pc_nonce,
                    'hello': hello,
                    'direct': True,
                }
                return finish_pairing(handle, pending, direct_token)
            scan = want_qr and hello.get('awaiting') == 'scan' and hello.get('pake') == fabric_relay.PAKE
            if pake is None and not scan and fabric_relay.require_pake():
                raise fabric_relay.RelayError('This Companion is too old for secure pairing; update it, then pair again')
            with server.relay_pending_lock:
                now = time.monotonic()
                for h in [h for h, p in server.relay_pending.items() if now - p['started_at'] > PAIRING_TTL]:
                    del server.relay_pending[h]
                server.relay_pending[handle] = {'send': send, 'url': url, 'urls': urls, 'hello': hello, 'pc_nonce': pc_nonce, 'handle': handle, 'started_at': now}
                if scan:
                    code = relay_pairing_qr.new_code()
                    server.relay_pending[handle].update(qr=True, code=code)
            direct_sync = bool(hello.get('direct_sync'))
            if scan:
                return relay_pairing_qr.start_reply(rid, pc_nonce, code, hello.get('declared', {}), PAIRING_TTL, direct_sync=direct_sync)
            out = {'state': 'CODE_SHOWN_ON_DEVICE', 'relay_id': rid, 'declared': hello.get('declared', {}),
                   'pairing': 'cpace' if pake else 'legacy-v1', 'direct_sync': direct_sync}
            if not pake:
                out['warning'] = 'This Companion uses the old pairing; update it so the pairing cannot be attacked offline.'
            return out
        if path == '/api/relay-pair-poll':
            # QR pairing: has the owner scanned the code yet? Once the Companion sends its share, finish here.
            handle = body.get('device_id')
            with server.relay_pending_lock:
                pending = server.relay_pending.get(handle) if isinstance(handle, str) else None
                if pending is None or not pending.get('qr'):
                    raise fabric_relay.RelayError('No QR pairing in progress for this device')
                left = PAIRING_TTL - (time.monotonic() - pending['started_at'])
                if left <= 0:
                    del server.relay_pending[handle]
                    raise fabric_relay.RelayError('The QR code expired; start pairing again')
            reply = pending['send'](None, {'op': 'pair_poll', 'pc_nonce': pending['pc_nonce']})
            hello = relay_pairing_qr.scanned_hello(pending['hello'], reply)
            if hello is None:
                return {'state': 'WAITING_FOR_SCAN', 'expires_in': int(left)}
            pending['hello'] = hello
            try:
                return finish_pairing(handle, pending, pending['code'])
            except fabric_relay.RelayError as e:
                if handle not in server.relay_pending:
                    raise
                return {'state': 'WAITING_FOR_SCAN', 'expires_in': int(left), 'retry': str(e)[:120]}
        if path == '/api/relay-pair-confirm':
            handle = body.get('device_id')
            code = body.get('code')
            if not isinstance(handle, str) or not handle or not isinstance(code, str):
                raise fabric_relay.RelayError('No pairing in progress for this device')
            with server.relay_pending_lock:
                pending = server.relay_pending.get(handle)
                if pending is None:
                    raise fabric_relay.RelayError('No pairing in progress for this device')
                if time.monotonic() - pending['started_at'] > PAIRING_TTL:
                    del server.relay_pending[handle]
                    raise fabric_relay.RelayError('Pairing code expired; start pairing again')
                if pending.get('qr'):
                    raise fabric_relay.RelayError('This pairing uses the QR code: scan it with the device, or type its code on the device')
            return finish_pairing(handle, pending, code)
        if path == '/api/relay-scan':
            rid = body.get('relay_id')
            relay = server.relays.relays.get(rid)
            if relay is None:
                raise fabric_relay.RelayError('Unknown relay')
            try:
                status = fabric_relay.verify(relay['key'], relay['send'](relay, fabric_relay.command(relay['key'], rid, 'get_status')), relay['seen']).get('params', {})
            except (OSError, TimeoutError) as error:
                relay['online'] = False          # Companion stopped or unreachable: its routes go link_down until it answers again
                relay['failures'] = relay.get('failures', 0) + 1
                server.relay_ledger.failure(rid)
                raise fabric_relay.RelayError(f'Relay unreachable: {type(error).__name__}; open the Companion app on the device and retry') from None
            relay['online'] = True               # a signed status reply is the read-back that brings a relay back
            server.relay_ledger.proved(rid)
            relay['permissions'] = dict(status.get('permissions', {}))
            refresh_capabilities(relay, status)
            rid, observations = server.relays.scan(int(body.get('seconds', 8)), relay_id=rid)
            server.relay_ledger.record(rid, observations)
            registry = server.fabric_registry
            if registry is None:
                raise fabric_relay.RelayError('Run discovery first so the relay device is in the graph')
            observer = next((k for k, d in registry.devices.items() if relay['device_key'] in d.get('handles', {}).values()), None)
            if observer is None:
                raise fabric_relay.RelayError('Relay device not found in the current graph')
            fabric_discovery.ingest_ble(registry, {'devices': observations}, server.fabric_salt, observer=observer, source='RELAY:' + rid)
            caps = registry.devices[observer]['capabilities']
            for k in [k for k in caps if k[0] == 'ble_relay']:
                del caps[k]      # the proven relay replaces the earlier 'requires Companion' entry
            from .fabric.contracts import Capability
            registry.capability(observer, Capability('ble_relay', 'observe', 'REAL_HARDWARE_VERIFIED', 'RELAY:' + rid, f'{len(observations)} advertisers reported'))
            snap = registry.snapshot(); snap['providers'] = dict((server.fabric_snapshot or {}).get('providers', {}), relay={'status': 'OK', 'devices': len(observations)})
            server.fabric_snapshot = snap
            return snap
        raise ValueError()
    server.relay_action = relay_action
    def device_profile(handle):
        reg = server.fabric_registry
        if reg is None:
            return {}
        for key, dev in reg.devices.items():
            if handle in dev.get('handles', {}).values():
                val = lambda f: (reg.best_value(key, f).value if reg.best_value(key, f) else None)
                sdk = val('sdk')
                return {'manufacturer': val('manufacturer'), 'sdk': int(sdk) if str(sdk).isdigit() else None, 'television': bool(val('is_television'))}
        return {}
    def guide_for_error(error_text, device_id=None, *, handle=None):
        from .fabric import guidance
        text = str(error_text or '')
        m = text.lower()
        tuya_match = _TUYA_ERROR_RE.search(text)
        tuya_fn = getattr(guidance, 'tuya_error_guide', None)
        if callable(tuya_fn) and (tuya_match or 'tuya' in m):
            tg = tuya_fn(text)
            if isinstance(tg, dict):
                raw_steps = tg.get('steps') or ()
                if isinstance(raw_steps, str):
                    raw_steps = [raw_steps]
                code = tg.get('code')
                if code is None and tuya_match:
                    code = tuya_match.group(0)
                action = tg.get('action')
                return {
                    'title': _redact_secret(str(tg.get('title') or 'Tuya device error')),
                    'steps': [_redact_secret(str(step)) for step in raw_steps],
                    'code': str(code) if code is not None else None,
                    'action': _redact_secret(action) if isinstance(action, str) else action,
                }
        target = device_id if device_id is not None else handle
        issue = ('companion_not_running' if ('refused' in m and 'relay' not in m) or 'connection' in m or 'not an openbridge' in m or 'unreachable' in m else
                 'bluetooth_service_disabled' if 'system bluetooth app is disabled' in m else
                 'bluetooth_off' if 'bluetooth is off' in m else 'ble_permission' if 'permission not granted' in m else
                 'owner_scan_disabled' if 'owner has not enabled' in m or 'lacks permission' in m else None)
        return guidance.guide(issue, tried=[_redact_secret(text[:120])], **device_profile(target)) if issue else None
    server.guide_for_error = guide_for_error
    server.companion_install = {'state': 'IDLE'}
    server.companion_apk = Path(os.environ.get('OPENBRIDGE_COMPANION_APK', 'artifacts/companion/openbridge-companion.apk'))
    server.agent_dir = Path(os.environ.get('OPENBRIDGE_AGENT_DIR', 'artifacts/agent'))
    def resolve_companion_target(value):
        """Resolve an ADB serial, a fabric graph key or an existing ADB handle to an attached handle.

        Returns (handle, None), or (None, 'DEVICE_UNKNOWN'|'DEVICE_UNAVAILABLE') without guessing.
        """
        android = getattr(server, 'android', None)
        if not isinstance(value, str) or not 1 <= len(value) <= 256 or not value.strip():
            return None, 'DEVICE_UNKNOWN'
        target = value.strip()
        reg = getattr(server, 'fabric_registry', None)
        graph_dev = reg.devices.get(target) if reg is not None else None
        states = {}

        def refresh():
            nonlocal states
            discover = getattr(android, 'discover', None)
            if not callable(discover):
                return
            try:
                inventory = discover() or {}
            except (OSError, ValueError, subprocess.SubprocessError):
                return
            states = {d.get('id'): d.get('state') for d in inventory.get('devices', [])
                      if isinstance(d, dict) and isinstance(d.get('id'), str)}

        def lookup():
            handles = dict(getattr(android, '_handles', None) or {})
            if target in handles.values():
                return target
            handle = handles.get(target)
            if handle:
                return handle
            if graph_dev is None:
                return None
            known = graph_dev.get('handles') or {}
            candidates = []
            for transport in ('USB', 'WIFI', 'EMULATOR'):
                handle = known.get(transport)
                if handle and handle in handles.values() and handle not in candidates:
                    candidates.append(handle)
            if not candidates:
                return None
            if states:
                # Prefer the transport Android currently reports as usable. An unauthorized
                # handle can still carry the real trust prompt; an offline one cannot install.
                for wanted in ('device', 'unauthorized'):
                    for handle in candidates:
                        if states.get(handle) == wanted:
                            return handle
                return None
            return candidates[0]

        refreshed = False
        if graph_dev is not None:
            refresh()
            refreshed = True
        handle = lookup()
        if handle is None and not refreshed and re.fullmatch(r'[A-Za-z0-9_.:-]{1,128}', target):
            refresh()
            handle = lookup()
        if handle:
            return handle, None
        if graph_dev is not None:
            return None, 'DEVICE_UNAVAILABLE'
        return None, 'DEVICE_UNKNOWN'
    server.resolve_companion_target = resolve_companion_target
    def start_companion_install(target, attempts=40, delay=15):
        from .fabric.guidance import classify_install, guide
        from .fabric.session import SessionError
        lock = getattr(server, 'companion_install_lock', None)
        if lock is None:
            lock = threading.Lock()
            server.companion_install_lock = lock
        with lock:
            if server.companion_install.get('state') == 'RETRYING':
                return 409, {'error': 'Installation already in progress'}
            handle, resolution = resolve_companion_target(target)
            if resolution == 'DEVICE_UNKNOWN':
                return 404, {'error': 'Unknown Android device: pass an ADB serial, a graph key or a handle',
                             'code': resolution}
            if resolution == 'DEVICE_UNAVAILABLE':
                return 409, {'error': 'This Android device is not attached over ADB', 'code': resolution}
            if not server.companion_apk.exists():
                return 409, {'error': 'Companion APK not built. Run: python -m dev.build_companion'}
            serial0 = next((k for k, v in server.android._handles.items() if v == handle), None)
            try:
                was_installed = bool(serial0) and 'package:fr.openbridge.companion' in server.android._run(['-s', serial0, 'shell', 'pm', 'list', 'packages', 'fr.openbridge.companion']).split()
            except (ValueError, OSError, subprocess.SubprocessError):
                was_installed = False
            server.companion_install = {'state': 'RETRYING', 'attempts': 0}
        def worker():
            import time
            for attempt in range(attempts):
                try:
                    code, issue = classify_install(server.android.install_companion(handle, server.companion_apk))
                except (ValueError, OSError, subprocess.SubprocessError):
                    code, issue = 'DEVICE_UNAVAILABLE', None
                    # Only an actual unauthorized ADB state gets the USB trust guide. A missing adb,
                    # an offline device or a stale target must not tell the owner to approve USB debugging.
                    try:
                        inventory = server.android.discover()
                        current = next((d for d in (inventory or {}).get('devices', [])
                                        if d.get('id') == handle), None)
                        if current is not None and current.get('state') == 'unauthorized':
                            issue = 'usb_authorization_pending'
                    except (ValueError, OSError, subprocess.SubprocessError):
                        pass
                if code == 'SUCCESS':
                    serial = next((k for k, v in server.android._handles.items() if v == handle), None)
                    journal_error = None
                    if serial and not was_installed:
                        try:
                            server.session_journal.record('companion_installed', handle, {'serial': serial}, 'not installed', 'installed')
                        except SessionError as error:
                            journal_error = str(error)
                    server.companion_install = {'state': 'INSTALLED', 'attempts': attempt + 1}
                    if journal_error is not None:
                        server.companion_install['journal_error'] = journal_error
                    return
                g = guide(issue, tried=[f'adb install attempt {attempt + 1}: {code}'], **device_profile(handle)) if issue else None
                state = {'state': 'RETRYING' if issue else 'FAILED', 'code': code, 'attempts': attempt + 1}
                if g is not None:
                    state['guide'] = g
                server.companion_install = state
                if not issue:
                    return
                time.sleep(delay)
            server.companion_install = dict(server.companion_install, state='GAVE_UP')
        threading.Thread(target=worker, daemon=True).start()
        return 202, server.companion_install
    server.start_companion_install = start_companion_install
    server.agent = DeviceAgent(model_broker,server.android,agent_dir) if agent_dir is not None and getattr(model_broker,'local_only',False) is True else None
    return server


_WINDOWS_BRIDGE_LOCK = threading.Lock()


def _windows_bridge_alive(wb):
    if wb is None:
        return False
    running = getattr(wb, 'running', None)
    if callable(running):
        try:
            return bool(running())
        except Exception:
            return False
    if isinstance(running, bool):
        return running
    if getattr(wb, 'closed', False) is True:
        return False
    return True


def stop_windows_bridge(server=None):
    """Stop and detach the running WindowsBridge on `server` (idempotent, never raises)."""
    if server is None:
        return False
    driver = getattr(server, 'panel_driver', None)
    if driver is not None:
        server.panel_driver = None
        try:
            driver.stop()
        except Exception:
            pass
    lock = getattr(server, '_windows_bridge_lock', None) or _WINDOWS_BRIDGE_LOCK
    with lock:
        wb = getattr(server, 'windows_bridge', None)
        if wb is None:
            return False
        server.windows_bridge = None
    try:
        close = getattr(wb, 'close', None) or getattr(wb, 'stop', None)
        if callable(close):
            close()
    except Exception:
        pass
    return True


def start_windows_bridge(port=9876, *, server=None, psk=None, force_sealed=False):
    """Start the BridgeWindows master (idempotent when `server` is provided). v5 sealed (encrypted)
    links are required by default; set OPENBRIDGE_ALLOW_PLAIN=1 to also accept protocol v4 agents
    (authenticated, not encrypted). `force_sealed=True` (used by the API/UI toggle) always enforces
    `require_sealed=True` regardless of environment variables."""
    from .adapters.windows_bridge import WindowsBridge, BridgeUnavailable
    from .fabric.credential_vault import Vault
    from .fabric.mdns import lan_interface_ip, default_scope
    lock = (getattr(server, '_windows_bridge_lock', None) if server is not None else None) or _WINDOWS_BRIDGE_LOCK
    with lock:
        if server is not None:
            existing = getattr(server, 'windows_bridge', None)
            if _windows_bridge_alive(existing):
                return existing
        if psk is None:
            try:
                psk = Vault().get('windows-bridge-psk')
            except Exception:
                psk = None
            psk = psk or os.environ.get('OPENBRIDGE_WINDOWS_PSK')
        if force_sealed:
            require_sealed = True
        else:
            allow_plain = os.environ.get('OPENBRIDGE_ALLOW_PLAIN') == '1'
            if allow_plain and os.environ.get('OPENBRIDGE_REQUIRE_SEALED') == '1':
                raise BridgeUnavailable('OPENBRIDGE_ALLOW_PLAIN=1 and OPENBRIDGE_REQUIRE_SEALED=1 contradict each other; '
                                        'unset one of them')
            require_sealed = not allow_plain     # OPENBRIDGE_REQUIRE_SEALED=1 is still accepted: it is now the default
        bridge = WindowsBridge(psk, lan_interface_ip(default_scope()), port, require_sealed=require_sealed)
        if require_sealed:
            print('Windows bridge: v5 sealed channel required (encrypted); agents that cannot seal are refused. '
                  'Set OPENBRIDGE_ALLOW_PLAIN=1 to accept older protocol v4 agents (not encrypted).', flush=True)
        else:
            print('Windows bridge: OPENBRIDGE_ALLOW_PLAIN=1: agents that offer v5 get an encrypted sealed channel; older '
                  'agents fall back to protocol v4 (HMAC-authenticated, NOT encrypted, anyone on the LAN can read it), '
                  'with a warning at each such connection. A strong pre-shared key is required.', flush=True)
        started = bridge.start()
        if server is not None:
            server.windows_bridge = started
            try:
                from .runtime.panel_driver import PanelDriver
                driver = PanelDriver(server, started)
                driver.start()
                server.panel_driver = driver
            except Exception:
                _log.warning('Windows bridge: failed to start PanelDriver', exc_info=True)
        return started


def start_windows_bridge_at_boot(server, retry_s=5.0):
    """Start the Windows bridge, or keep serving and start it as soon as this PC has its LAN address.

    After a reboot OpenBridge can run before the network is up; without an address the bridge cannot listen, and
    that used to stop the whole server. Any other problem (no key, port taken) is still reported at once.
    Returns the waiting thread, or None when the bridge is already started."""
    from .fabric.mdns import lan_interface_ip, default_scope
    if lan_interface_ip(default_scope()):
        start_windows_bridge(server=server)
        return None
    stop = server._windows_bridge_wait_stop = threading.Event()
    print('Windows bridge: no LAN address yet; it starts as soon as the network is up.', flush=True)

    def wait_for_lan():
        while not stop.wait(retry_s):
            if not lan_interface_ip(default_scope()):
                continue
            try:
                start_windows_bridge(server=server)
            except Exception as exc:
                _log.warning('Windows bridge: not started after the network came up: %s: %s', type(exc).__name__, exc)
            return

    thread = threading.Thread(target=wait_for_lan, name='openbridge-windows-bridge-wait', daemon=True)
    thread.start()
    return thread


def owner_server(port=18765, broker=None, agent=False, host='127.0.0.1'):
    """The server as the owner runs it: saved Companion pairings, PC consent, remembered Wi-Fi adb devices and the
    simulated sandbox journal, all under %LOCALAPPDATA%/OpenBridge. `python -m src.server` and `openbridge serve`
    both start this, so a pairing made with one is there with the other."""
    from .runtime.paths import data_dir
    private_root = data_dir()
    try:
        from .runtime.rotating_log import install_rotating_log
        install_rotating_log(private_root)
    except Exception as exc:  # the server must still start; the console keeps the output
        print('Rotating log unavailable, console output only: %s: %s' % (type(exc).__name__, exc), flush=True)
    demo_engine = None
    try:
        demo_engine = TransactionEngine(private_root / 'simulated-transactions.sqlite', SimulatedSetting(private_root / 'simulated-setting.sqlite'))
    except (TransactionBlocked, OSError, sqlite3.Error):
        print('Simulated transaction journal unavailable; read-only inventory remains available.', flush=True)
    agent_dir = private_root / 'agent' if agent and broker is not None else None
    from .fabric.relay_store import default_owner_store
    # Same canonical store file as the owner tools (LOCALAPPDATA/OpenBridge/relays.json,
    # legacy data_dir() fallback inside default_owner_store): a pairing made anywhere
    # is visible here. The old data_dir()-only path made CLI pairings invisible to the
    # server forever (W6 banner read "0 paired Companion(s)" with a pairing on disk).
    relay_store = default_owner_store() if os.environ.get('OPENBRIDGE_RELAY_STORE', '1') != '0' else None
    if relay_store is not None and not relay_store.enabled:
        print('No OS vault: Companion pairings stay in memory (re-pair after a restart).', flush=True)
    from .fabric.pc_consent import PcConsentStore
    pc_consent = PcConsentStore(private_root / 'pc_full_control.json')
    server = create_server(port, model_broker=broker, demo_engine=demo_engine, agent_dir=agent_dir, relay_store=relay_store,
                           pc_consent=pc_consent, adb_remember=private_root / 'adb_known.json', host=host)
    if os.environ.get('OPENBRIDGE_VOICE_DOWNLOAD', '1') != '0':
        server.voice.prepare()
    # Air quality alerts start with the owner's server, so a threshold is spoken even when no page is open.
    if os.environ.get('OPENBRIDGE_AIRQUALITY', '1') != '0':
        server.airquality.start()
    return server


def port_in_use_message(port, error):
    """One plain sentence when `port` cannot be opened because something listens there; None for any other error."""
    if error.errno not in (errno.EADDRINUSE, errno.EACCES, 10048, 10013):   # 10048/10013: the Windows spellings
        return None
    if error.errno in (errno.EACCES, 10013):
        return (f'OpenBridge cannot open port {port}: the system refuses it (reserved, or used by another program). '
                f'Choose another one, for example --port {port + 1 if 1024 <= port < 65535 else 18765}.')
    probe = http.client.HTTPConnection('127.0.0.1', port, timeout=2)
    try:
        probe.request('GET', '/')
        ours = b'OpenBridge' in probe.getresponse().read(65536)
    except (OSError, http.client.HTTPException):
        ours = False
    finally:
        probe.close()
    if ours:
        return (f'OpenBridge is already running: open http://127.0.0.1:{port} (or stop it first, or start a second one '
                f'with --port {port + 1}).')
    return f'Port {port} is already used by another program. Stop it, or choose another port, for example --port {port + 1}.'


def _stop_on_sigterm():
    """`docker stop`, systemd and service managers send SIGTERM: leave through the normal clean-up, with exit code 0.
    As process 1 of a container Python would otherwise ignore the signal until it is killed."""
    def stop(signum, frame):
        signal.signal(signal.SIGTERM, signal.SIG_DFL)      # a second request stops at once
        raise SystemExit(0)
    try:
        signal.signal(signal.SIGTERM, stop)
    except (OSError, ValueError):       # not the main thread, or not supported here
        pass


def _model_state(server):
    """What the start line may claim about the model: on only when it really answers."""
    broker = getattr(server, 'model_broker', None)
    if broker is None:
        return 'no local model'
    try:
        ready = broker.ready() is True
    except Exception:
        ready = False
    return 'local model on' if ready else 'local model configured; not ready (fallback active)'


def banner(server):
    """One honest start line: real devices are controlled; the sandbox and the AI model are said as they are."""
    paired = len(server.relay_store.load()) if getattr(server, 'relay_store', None) is not None else 0
    model = _model_state(server)
    from .runtime import edition
    from .runtime.paths import data_dir, is_system_profile
    line = (f'OpenBridge: http://127.0.0.1:{server.server_port} ({edition.current()} edition; real devices, owner-approved actions; '
            f'{paired} paired Companion(s); {model}; demo sandbox SIMULATED)')
    root = data_dir()
    if is_system_profile(root):
        line += (f'\nWARNING: OpenBridge data directory ({root}) is inside a system profile; '
                 'set OPENBRIDGE_DATA_DIR to your user profile path so pairings and credentials stay accessible.')
    return line


def local_model_broker(glimmer=False):
    """The pinned private local Meta model; no cloud fallback."""
    broker = GlimmerBroker() if glimmer else LocalMetaBroker()
    registry.require(broker.model_id, broker.endpoint)
    return broker


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=18765)
    parser.add_argument('--host', default=os.environ.get('OB_HOST', '127.0.0.1'),
                        help='Interface to listen on (default 127.0.0.1). 0.0.0.0 is meant for a container whose port is '
                             'published on the host loopback only; requests must still use Host 127.0.0.1:<port>.')
    parser.add_argument('--glimmer',action='store_true',help='With --local-meta: use pinned Meta Muse Glimmer (open weights, local GPU/CPU) instead of Llama 3.2 3B')
    parser.add_argument('--agent',action='store_true',help='Enable the consent-gated physical agent (requires --local-meta)')
    parser.add_argument('--windows-bridge',action='store_true',help='Accept one BridgeWindows agent on the LAN interface (read-only allowlist). Key: vault entry windows-bridge-psk or OPENBRIDGE_WINDOWS_PSK')
    parser.add_argument('--crowpanel-bridge',action='store_true',default=True,help='Expose the authenticated LAN bridge for Elecrow CrowPanel Advance 4.3" (default: enabled; use --no-crowpanel-bridge to disable)')
    parser.add_argument('--no-crowpanel-bridge',dest='crowpanel_bridge',action='store_false',help='Disable the Elecrow CrowPanel LAN bridge')
    parser.add_argument('--crowpanel-port',type=int,default=18799,help='Port for --crowpanel-bridge (default: 18799)')
    parser.add_argument('--crowpanel-token',default=None,help='Shared token for --crowpanel-bridge (fallback: OPENBRIDGE_CROWPANEL_TOKEN, vault crowpanel-bridge-token, or random)')
    parser.add_argument('--spatial-bind',default=None,help='Opt-in LAN IP for the Spatial MR/AR gateway (Meta Quest / WebXR); refuses 0.0.0.0 and ::')
    parser.add_argument('--spatial-port',type=int,default=18766,help='Port for --spatial-bind gateway (default: 18766)')
    parser.add_argument('--spatial-pin',default=None,help='Optional 6-digit pairing PIN for --spatial-bind gateway (default: random 6 digits)')
    parser.add_argument('--spatial-tls',action='store_true',help='Enable HTTPS/WSS TLS on the Spatial gateway (auto self-signed cert for Meta Quest WebXR)')
    parser.add_argument('--spatial-cert',default=None,help='Optional custom PEM certificate file for --spatial-bind TLS')
    parser.add_argument('--spatial-key',default=None,help='Optional custom PEM private key file for --spatial-bind TLS')
    parser.add_argument('--local-meta',action='store_true',help='Use the pinned private CPU-local Meta model; never falls back to cloud')
    parser.add_argument('--auto-discover',dest='auto_discover',action='store_true',
                        default=os.environ.get('OPENBRIDGE_AUTO_DISCOVER', '1') != '0',
                        help='Run one non-blocking fabric discovery on startup (default: enabled unless OPENBRIDGE_AUTO_DISCOVER=0)')
    parser.add_argument('--no-auto-discover',dest='auto_discover',action='store_false',
                        help='Do not run automatic fabric discovery on startup')
    args = parser.parse_args()
    broker = None
    if args.local_meta:
        broker = local_model_broker(glimmer=args.glimmer)
    if args.host not in ('127.0.0.1', 'localhost'):
        print(f'Listening on {args.host}:{args.port}. Only requests addressed to 127.0.0.1:{args.port} are answered; '
              'publish the port on the host loopback only (docker run -p 127.0.0.1:18765:18765).', flush=True)
    host = '127.0.0.1' if args.host == 'localhost' else args.host
    _stop_on_sigterm()
    try:
        opened = owner_server(args.port, broker=broker, agent=args.agent, host=host)
    except OSError as error:
        message = port_in_use_message(args.port, error)
        if message is None:
            raise
        raise SystemExit(message) from None
    with opened as server, _crowpanel_lifecycle(server, enabled=args.crowpanel_bridge, port=args.crowpanel_port, token=args.crowpanel_token):
        if args.windows_bridge:
            start_windows_bridge_at_boot(server)
        if args.spatial_bind is not None:
            from .spatial.gateway import SpatialGateway
            from .runtime.paths import data_dir
            private_root = data_dir()
            server.spatial_gateway = SpatialGateway(
                bind_ip=args.spatial_bind,
                port=args.spatial_port,
                upstream_port=server.server_port,
                pin=args.spatial_pin,
                anchors_path=private_root / 'spatial_anchors.json',
                local_server=server,
                tls=args.spatial_tls,
                cert_file=args.spatial_cert,
                key_file=args.spatial_key,
                tls_dir=private_root / 'spatial_tls',
            ).start()
            print(
                f'[SpatialGateway] Listening on {server.spatial_gateway.url} '
                f'| WebXR: {server.spatial_gateway.url}/xr/ '
                f'(pairing PIN: {server.spatial_gateway.pin})',
                flush=True,
            )
            if server.spatial_gateway.tls and server.spatial_gateway.cert_sha256:
                print(
                    f'[SpatialGateway] TLS enabled (cert SHA-256: {server.spatial_gateway.cert_sha256})',
                    flush=True,
                )
        startup_stop = threading.Event()
        server._startup_stop = startup_stop

        def _background_startup():
            if startup_stop.is_set():
                return
            if args.auto_discover:
                _disc_t0 = time.monotonic()
                try:
                    _run_fabric_discovery(server, fabric_discovery.DEFAULT_PROVIDERS)
                    if not startup_stop.is_set():
                        print(f'[AutoDiscover] startup discovery done in {time.monotonic() - _disc_t0:.1f}s', flush=True)
                except Exception as exc:
                    if not startup_stop.is_set():
                        print(f'[AutoDiscover] startup discovery failed: {type(exc).__name__}; retrying in background', flush=True)

                        def _startup_discover_retry():
                            if startup_stop.is_set():
                                return
                            try:
                                _run_fabric_discovery(server, fabric_discovery.DEFAULT_PROVIDERS)
                            except Exception as exc2:
                                if not startup_stop.is_set():
                                    print(f'[AutoDiscover] Background discovery failed: {type(exc2).__name__}', flush=True)

                        threading.Thread(target=_startup_discover_retry, name='openbridge-auto-discover', daemon=True).start()
            if startup_stop.is_set():
                return
            try:
                from .runtime import command_drain
                command_drain.start(server)   # Companion typed/spoken orders -> parse -> report back
            except Exception as exc:
                if not startup_stop.is_set():
                    _log.warning('command_drain.start failed: %s', type(exc).__name__)
            if startup_stop.is_set():
                return
            try:
                from .ai import stt_local as _stt
                _stt.prewarm()   # warm local STT worker in background
            except Exception:
                pass
            if startup_stop.is_set():
                return
            try:
                from .runtime import command as _cmd
                _cmd.prewarm_low_tier(server)   # warm low-tier local intent model in background
            except Exception:
                pass
            if startup_stop.is_set():
                return
            try:
                from .runtime import companion_update
                # An outdated attached Companion is always updated; a paired phone can also fetch its update
                # over the LAN (signed manifest + APK). No paired phone: no LAN listener.
                companion_update.start_auto_update(server, serve_apk=True)
            except Exception as exc:
                if not startup_stop.is_set():
                    _log.warning('companion_update.start_auto_update failed: %s', type(exc).__name__)
            if startup_stop.is_set():
                return
            try:
                from .ai import oracle as Oracle
                threading.Thread(target=Oracle.warmup, name='oracle-warmup', daemon=True).start()
            except Exception:
                pass

        print(banner(server), flush=True)
        threading.Thread(target=_background_startup, name='openbridge-startup', daemon=True).start()
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            startup_stop.set()
            wait_stop = getattr(server, '_windows_bridge_wait_stop', None)
            if wait_stop is not None:
                wait_stop.set()
            sg = getattr(server, 'spatial_gateway', None)
            if sg is not None:
                sg.stop()


if __name__ == '__main__':
    main()
