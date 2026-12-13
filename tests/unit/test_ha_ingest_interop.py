"""Home Assistant interop end to end on loopback: a fake HA REST API over real HTTP feeds
home_assistant_ingest into the fabric registry; the Executor then drives ha_set/ha_command/
ha_undo through the real HomeAssistant adapter (urllib path, no injected fake) against the
ingested devices. Also pins the privacy contract: entity ids and the instance URL stay off
the snapshot, and an unreachable HA reports UNAVAILABLE instead of raising."""
import json
import socket
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace

from src.adapters.home_assistant import HomeAssistant
from src.fabric.home_assistant_ingest import ingest_home_assistant
from src.fabric.registry import Registry
from src.fabric.session import SessionJournal
from src.runtime.primitives import Executor

FEATURES = 16829


class _FakeHA:
    def __init__(self):
        self.states = {
            'media_player.tv': {'entity_id': 'media_player.tv', 'state': 'playing',
                                'attributes': {'volume_level': 0.2, 'is_volume_muted': False,
                                               'supported_features': FEATURES, 'media_title': 'Cast movie',
                                               'friendly_name': 'TV'}},
            'light.living_room': {'entity_id': 'light.living_room', 'state': 'off',
                                  'attributes': {'brightness': 128, 'supported_features': 1,
                                                 'friendly_name': 'Lamp'}},
            'sensor.kitchen_temperature': {'entity_id': 'sensor.kitchen_temperature', 'state': '21.5',
                                           'attributes': {'device_class': 'temperature',
                                                          'friendly_name': 'Kitchen temperature'}},
        }
        self.lock = threading.Lock()

    def apply(self, entity_id, service, data):
        with self.lock:
            state = self.states[entity_id]
            attrs = state['attributes']
            if service == 'volume_set':
                attrs['volume_level'] = data.get('volume_level', attrs['volume_level'])
            elif service == 'volume_mute':
                attrs['is_volume_muted'] = bool(data.get('is_volume_muted'))
            elif service == 'media_play':
                state['state'] = 'playing'
            elif service == 'media_pause':
                state['state'] = 'paused'
            elif service == 'turn_on':
                state['state'] = 'on'
                if 'brightness' in data:
                    attrs['brightness'] = data['brightness']
            elif service == 'turn_off':
                state['state'] = 'off'
            return json.loads(json.dumps(state))


def _serve(fake):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _json(self, code, obj):
            raw = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            if self.path == '/api/':
                self._json(200, {'message': 'API running.'})
            elif self.path == '/api/states':
                with fake.lock:
                    self._json(200, list(fake.states.values()))
            elif self.path.startswith('/api/states/'):
                entity_id = self.path[len('/api/states/'):]
                with fake.lock:
                    state = fake.states.get(entity_id)
                    self._json(200 if state else 404, state or {'error': 'not found'})
            else:
                self._json(404, {'error': 'not found'})

        def do_POST(self):
            parts = self.path.strip('/').split('/')
            length = int(self.headers.get('Content-Length') or 0)
            try:
                data = json.loads(self.rfile.read(length) or b'{}')
            except ValueError:
                data = {}
            if len(parts) == 4 and parts[0] == 'api' and parts[1] == 'services':
                self._json(200, [fake.apply(data.get('entity_id', ''), parts[3], data)])
            else:
                self._json(404, {'error': 'not found'})

    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server


class HaIngestInteropTests(unittest.TestCase):
    def setUp(self):
        self.fake = _FakeHA()
        self.server = _serve(self.fake)
        self.port = self.server.server_address[1]
        self.url = 'http://127.0.0.1:%d' % self.port
        self.ha = HomeAssistant(self.url, 'interop-token', poll_s=0.05, verify_s=2.0)

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()

    def _key(self, reg, entity_id):
        return next(k for k, d in reg.devices.items() if d.get('ha_entity') == entity_id)

    def test_ingest_then_executor_volume_undo_pause_and_light(self):
        reg = Registry()
        result = ingest_home_assistant(reg, self.ha, b'interop-salt')
        self.assertEqual(result['status'], 'OK')
        self.assertEqual(result['devices'], 3)
        snapshot = json.dumps(reg.snapshot())
        self.assertNotIn('media_player.tv', snapshot)
        self.assertNotIn('127.0.0.1', snapshot)

        tv = self._key(reg, 'media_player.tv')
        lamp = self._key(reg, 'light.living_room')
        ctx = SimpleNamespace(fabric_registry=reg, fabric_salt=b'interop-salt',
                              session_journal=SessionJournal(tempfile.mkdtemp() + '/s.json'),
                              fabric_lock=threading.Lock(),
                              fabric_adapters=lambda providers=None: {'home_assistant': self.ha},
                              fabric_snapshot=reg.snapshot())
        ex = Executor(ctx)

        r = ex.execute('ha_set', tv, {'action': 'set_volume', 'value': 35}, consent=True)
        self.assertEqual(r['state'], 'VERIFIED')
        self.assertEqual(self.fake.states['media_player.tv']['attributes']['volume_level'], 0.35)

        u = ex.execute('ha_undo', tv, {}, consent=True)
        self.assertEqual(u['state'], 'REVERTED')
        self.assertEqual(self.fake.states['media_player.tv']['attributes']['volume_level'], 0.2)

        r = ex.execute('ha_command', tv, {'action': 'pause'}, consent=True)
        self.assertNotEqual(r['state'], 'FAILED')
        self.assertEqual(self.fake.states['media_player.tv']['state'], 'paused')

        r = ex.execute('ha_set', lamp, {'action': 'turn_on'}, consent=True)
        self.assertEqual(r['state'], 'VERIFIED')
        self.assertEqual(self.fake.states['light.living_room']['state'], 'on')

    def test_unreachable_home_assistant_reports_unavailable(self):
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            dead_port = sock.getsockname()[1]
        ha = HomeAssistant('http://127.0.0.1:%d' % dead_port, 'interop-token')
        result = ingest_home_assistant(Registry(), ha, b'interop-salt')
        self.assertEqual(result['status'], 'UNAVAILABLE')


if __name__ == '__main__':
    unittest.main()
