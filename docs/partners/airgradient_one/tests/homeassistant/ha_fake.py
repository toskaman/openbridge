"""Stateful loopback fake of the Home Assistant REST API surface OpenBridge uses.

SIMULATED: this is an in-process ThreadingHTTPServer on 127.0.0.1, not a Home Assistant
instance. Every test that uses it is evidence about OpenBridge's HTTP behaviour only.

`tests/partners/httpfake.py` in the repository already provides `serve()`/`json_handler()`
for static (method, path) -> (code, doc) routes; it cannot model a stateful service call,
an HA restart, or an auth/token rotation, which is what this module adds. The static-route
helper is reused in the transport tests for the plain 401/404/500 cases.
"""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TOKEN = 'good-token'


def entity(entity_id, state, **attrs):
    return {'entity_id': entity_id, 'state': state, 'attributes': attrs,
            'last_changed': '2026-12-10T10:00:00+00:00', 'last_updated': '2026-12-10T10:00:00+00:00',
            'context': {'id': '01', 'parent_id': None, 'user_id': None}}


def default_states():
    """The entity set used across the audit tests: one entity per audited domain."""
    return [
        entity('light.ceiling', 'on', brightness=128, supported_color_modes=['brightness'],
               friendly_name='Ceiling'),
        entity('light.desk', 'on', brightness=102, color_mode='color_temp', color_temp_kelvin=2700,
               supported_color_modes=['color_temp', 'hs'], min_color_temp_kelvin=2200,
               max_color_temp_kelvin=6500, friendly_name='Desk'),
        entity('light.strip', 'on', brightness=255, color_mode='hs', hs_color=[240.0, 80.0],
               supported_color_modes=['hs'], friendly_name='Strip'),
        entity('switch.coffee', 'off', friendly_name='Coffee'),
        entity('fan.ceiling', 'on', percentage=50, supported_features=1, friendly_name='Fan'),
        entity('climate.hall', 'heat', temperature=19.0, min_temp=7, max_temp=30,
               hvac_modes=['off', 'heat', 'cool', 'auto'], supported_features=1, friendly_name='Hall'),
        entity('media_player.tv', 'playing', volume_level=0.2, is_volume_muted=False,
               supported_features=16829, friendly_name='TV'),
        entity('cover.blinds', 'closed', device_class='blind', current_position=0,
               friendly_name='Blinds'),
        entity('cover.garage', 'closed', device_class='garage', friendly_name='Garage'),
        entity('cover.gate', 'closed', device_class='gate', friendly_name='Gate'),
        entity('cover.porch_door', 'closed', device_class='door', friendly_name='Porch door'),
        entity('lock.front_door', 'unlocked', friendly_name='Front door'),
        entity('vacuum.robot', 'docked', supported_features=8192 | 4 | 16, friendly_name='Robot'),
        entity('alarm_control_panel.home', 'armed_away', friendly_name='Alarm'),
        entity('sensor.outside', '21.5', unit_of_measurement='°C', device_class='temperature',
               state_class='measurement', friendly_name='Outside'),
        entity('binary_sensor.window', 'off', device_class='window', friendly_name='Window'),
        entity('camera.door', 'idle', friendly_name='Door camera'),
        entity('person.owner', 'home', friendly_name='Owner'),
        entity('device_tracker.phone', 'home', friendly_name='Phone'),
        entity('scene.movie', 'unknown', friendly_name='Movie'),
        entity('script.goodnight', 'off', friendly_name='Goodnight'),
        entity('input_boolean.guest', 'off', friendly_name='Guest'),
    ]


class FakeHA:
    """One loopback Home Assistant. `start()`/`stop()` model an HA restart."""

    # (domain, service) -> state after the call, when `intermediate` has no entry for it.
    TARGET = {
        ('switch', 'turn_on'): 'on', ('switch', 'turn_off'): 'off',
        ('fan', 'turn_on'): 'on', ('fan', 'turn_off'): 'off',
        ('cover', 'open_cover'): 'open', ('cover', 'close_cover'): 'closed',
        ('cover', 'stop_cover'): 'stopped',
        ('lock', 'lock'): 'locked', ('lock', 'unlock'): 'unlocked',
        ('vacuum', 'start'): 'cleaning', ('vacuum', 'pause'): 'paused',
        ('vacuum', 'return_to_base'): 'returning',
        ('media_player', 'turn_on'): 'idle', ('media_player', 'turn_off'): 'off',
        ('media_player', 'media_play'): 'playing', ('media_player', 'media_pause'): 'paused',
    }

    def __init__(self, states=None, token=TOKEN):
        self.states = {s['entity_id']: s for s in (states if states is not None else default_states())}
        self.token = token
        self.calls = []                 # (method, path, body) in arrival order
        self.mode = 'ok'                # ok | 401 | 403 | 500 | redirect | bad-json | huge | truncated | empty
        self.intermediate = {}          # (domain, service) -> state that never completes ("opening" ...)
        self.device_rows = []           # what POST /api/template answers
        self.ignore_calls = False       # accept the POST but change no state
        self.lock = threading.Lock()
        self._srv = None
        self._thread = None
        self._port = 0                # reused across a restart, so an adapter's URL keeps working
        self.url = None

    # ---- lifecycle ----
    def start(self):
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _read_body(self):
                n = int(self.headers.get('Content-Length') or 0)
                return self.rfile.read(n) if n else b''

            def _send(self, code, doc=None, raw=None, headers=()):
                body = raw if raw is not None else (json.dumps(doc).encode() if doc is not None else b'')
                self.send_response(code)
                for k, v in headers:
                    self.send_header(k, v)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _mode(self):
                m = fake.mode
                if m == '401':
                    self._send(401, {'message': 'unauthorized'})
                elif m == '403':
                    self._send(403, {'message': 'forbidden'})
                elif m == '500':
                    self._send(500, {'message': 'boom'})
                elif m == 'redirect':
                    self._send(302, {}, headers=(('Location', 'http://example.com/'),))
                elif m == 'bad-json':
                    self._send(200, raw=b'<html>not json</html>')
                elif m == 'huge':
                    self._send(200, raw=b'"' + b'x' * (4 * 1024 * 1024 + 64) + b'"')
                elif m == 'empty':
                    self._send(200, raw=b'')
                elif m == 'badstatus':
                    self.wfile.write(b'HTTP/9.9 200 OK\r\nContent-Length: 2\r\n\r\n{}')
                    self.wfile.flush()
                    self.close_connection = True
                elif m == 'truncated':
                    self.send_response(200)
                    self.send_header('Content-Type', 'application/json')
                    self.send_header('Content-Length', '200')
                    self.end_headers()
                    self.wfile.write(b'{"message": "tru')
                    self.wfile.flush()
                    self.close_connection = True
                return m != 'ok'

            def _auth(self):
                if self.headers.get('Authorization') != 'Bearer ' + fake.token:
                    self._send(401, {'message': 'unauthorized'})
                    return False
                return True

            def do_GET(self):
                if self._mode() or not self._auth():
                    return
                with fake.lock:
                    if self.path == '/api/':
                        return self._send(200, {'message': 'API running.'})
                    if self.path == '/api/config':
                        return self._send(200, {'version': '2026.12.1', 'location_name': 'Home',
                                                'components': ['mqtt', 'zha', 'airgradient', 'x' * 200, 7]})
                    if self.path == '/api/states':
                        return self._send(200, list(fake.states.values()))
                    if self.path.startswith('/api/states/'):
                        s = fake.states.get(self.path[len('/api/states/'):])
                        return self._send(200, s) if s else self._send(404, {'message': 'Entity not found.'})
                self._send(404, {'message': 'not found'})

            def do_POST(self):
                body = self._read_body()
                try:
                    doc = json.loads(body) if body else {}
                except ValueError:
                    doc = {}
                if self._mode() or not self._auth():
                    return
                with fake.lock:
                    fake.calls.append(('POST', self.path, doc))
                    if self.path == '/api/template':
                        return self._send(200, fake.device_rows)
                    parts = self.path.split('/')
                    if len(parts) == 5 and parts[1] == 'api' and parts[2] == 'services':
                        return self._service(parts[3], parts[4], doc)
                self._send(404, {'message': 'not found'})

            def _service(self, domain, service, body):
                eid = body.get('entity_id')
                s = fake.states.get(eid)
                if s is None:
                    return self._send(400, {'message': 'bad entity'})
                if not fake.ignore_calls:
                    fake.apply(s, domain, service, body)
                self._send(200, [s])

        self._srv = ThreadingHTTPServer(('127.0.0.1', self._port), Handler)
        self._port = self._srv.server_address[1]
        self._thread = threading.Thread(target=self._srv.serve_forever, daemon=True)
        self._thread.start()
        self.url = 'http://127.0.0.1:%d' % self._srv.server_address[1]
        return self

    def stop(self):
        if self._srv is not None:
            self._srv.shutdown()
            self._srv.server_close()
            self._srv = None
            self.url = None

    def restart(self, states=None):
        """Stop and start again, optionally with a fresh state set (an HA restart loses in-memory edits)."""
        self.stop()
        if states is not None:
            self.states = {s['entity_id']: s for s in states}
        return self.start()

    # ---- service semantics (a small subset of Home Assistant's own) ----
    def apply(self, s, domain, service, body):
        a = s.setdefault('attributes', {})
        inter = self.intermediate.get((domain, service))
        if inter:
            s['state'] = inter
            return
        if domain == 'light' and service == 'turn_on':
            s['state'] = 'on'
            if 'brightness_pct' in body:
                a['brightness'] = round(body['brightness_pct'] * 255 / 100)
            elif not a.get('brightness'):
                a['brightness'] = 255
            if 'color_temp_kelvin' in body:
                a['color_mode'], a['color_temp_kelvin'] = 'color_temp', body['color_temp_kelvin']
            if 'hs_color' in body:
                a['color_mode'], a['hs_color'] = 'hs', list(body['hs_color'])
            return
        if domain == 'light' and service == 'turn_off':
            s['state'], a['brightness'] = 'off', None
            return
        if service == 'set_temperature':
            a['temperature'] = body['temperature']
            return
        if service == 'set_hvac_mode':
            s['state'] = body['hvac_mode']
            return
        if service == 'volume_set':
            a['volume_level'] = body['volume_level']
            return
        if service == 'volume_mute':
            a['is_volume_muted'] = body['is_volume_muted']
            return
        if service == 'set_percentage':
            a['percentage'] = body['percentage']
            return
        if service in ('media_next_track', 'media_previous_track'):
            return
        target = self.TARGET.get((domain, service))
        if target is not None:
            s['state'] = target

    # ---- convenience ----
    def state_of(self, entity_id):
        return self.states[entity_id]

    def services_called(self):
        return [(p.split('/')[3], p.split('/')[4], b) for (m, p, b) in self.calls
                if p.startswith('/api/services/')]
