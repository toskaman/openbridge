"""ESPHome Light interop on loopback: a fake ESPHome web_server over real HTTP is driven by the
real EsphomeLightTransport (urllib, Basic auth, path allowlist) through EsphomeLight typed
settings with read-back and exact Undo, momentary commands, and esphome_light_ingest into the
fabric registry. Pins: brightness 0-255 on the wire becomes 0-100 in facts, the raw serial never
reaches the snapshot, policy refusals (firmware/ota/restart) send nothing, an unknown light id is
an error (never a fake success), and an unreachable node reports UNAVAILABLE instead of raising.
The partner tests cover the same adapter logic against the in-process emulator; this file covers
the socket path they cannot reach."""
import base64
import json
import socket
import threading
import unittest
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from src.adapters.esphome_light import (EsphomeLight, EsphomeLightBlocked, EsphomeLightError,
                                        EsphomeLightTransport)
from src.fabric.esphome_light_ingest import ingest_esphome_light
from src.fabric.registry import Registry

SALT = b'interop-salt'
SERIAL = 'RAW-SERIAL-SECRET'
AUTH = 'Basic ' + base64.b64encode(b'interop-user:interop-pass').decode()


class FakeEspHome:
    def __init__(self):
        self.state = {'power': 'on', 'brightness255': 128, 'switch': 'off'}
        self.calls = []
        self.redirect = False
        self.redirect_hits = 0
        self.lock = threading.Lock()

    def record(self, method, path, auth):
        with self.lock:
            self.calls.append((method, path, auth))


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
            fake.record('GET', self.path, self.headers.get('Authorization'))
            if self.path == '/redirected':
                with fake.lock:
                    fake.redirect_hits += 1
                    self._json(200, {'state': fake.state['power'], 'brightness': fake.state['brightness255']})
            elif fake.redirect and self.path == '/light/living_room':
                self.send_response(302)
                self.send_header('Location', 'http://127.0.0.1:%d/redirected' % self.server.server_port)
                self.send_header('Content-Length', '0')
                self.end_headers()
            elif self.path == '/device-info':
                self._json(200, {'esphome_version': '2026.1.0', 'name': 'living-room'})
            elif self.path == '/light/living_room':
                with fake.lock:
                    self._json(200, {'state': fake.state['power'], 'brightness': fake.state['brightness255']})
            elif self.path == '/switch/relay':
                with fake.lock:
                    self._json(200, {'state': fake.state['switch']})
            else:
                self._json(404, {'error': 'not found'})

        def do_POST(self):
            fake.record('POST', self.path, self.headers.get('Authorization'))
            parsed = urllib.parse.urlparse(self.path)
            params = urllib.parse.parse_qs(parsed.query)
            with fake.lock:
                if parsed.path == '/light/living_room/turn_on':
                    fake.state['power'] = 'on'
                    if 'brightness' in params:
                        fake.state['brightness255'] = max(0, min(255, int(params['brightness'][0])))
                elif parsed.path == '/light/living_room/turn_off':
                    fake.state['power'] = 'off'
                elif parsed.path == '/light/living_room/toggle':
                    fake.state['power'] = 'off' if fake.state['power'] == 'on' else 'on'
                elif parsed.path == '/switch/relay/turn_on':
                    fake.state['switch'] = 'on'
                elif parsed.path == '/switch/relay/turn_off':
                    fake.state['switch'] = 'off'
                elif parsed.path == '/switch/relay/toggle':
                    fake.state['switch'] = 'off' if fake.state['switch'] == 'on' else 'on'
                else:
                    self._json(404, {'error': 'not found'})
                    return
            self._json(200, {})

    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


class EsphomeLightInteropTests(unittest.TestCase):
    def setUp(self):
        self.fake = FakeEspHome()
        self.server = _serve(self.fake)
        self.port = self.server.server_address[1]
        transport = EsphomeLightTransport('127.0.0.1', 'living_room', port=self.port,
                                          username='interop-user', password='interop-pass',
                                          switch_id='relay')
        self.dev = EsphomeLight(transport, settle_s=0)

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()

    def test_redirect_on_required_read_is_refused(self):
        self.fake.redirect = True
        with self.assertRaises(EsphomeLightError):
            self.dev.facts()
        self.assertEqual(self.fake.redirect_hits, 0)

    def test_facts_setting_undo_and_command_over_http(self):
        facts = {f['name']: f['value'] for f in self.dev.facts()}
        self.assertEqual(facts['power'], 'on')
        self.assertEqual(facts['brightness'], 50)  # 128/255 on the wire, shown 0-100
        self.assertEqual(facts['firmware'], '2026.1.0')
        self.assertEqual(facts['switch'], 'off')
        self.assertTrue(all(auth == AUTH for _m, _p, auth in self.fake.calls))

        r = self.dev.set_reversible('brightness', 80)
        self.assertEqual((r['before'], r['after'], r['verified']), (50, 80, True))
        self.assertEqual(self.fake.state['brightness255'], 204)  # 80% sent as 0-255
        self.assertTrue(self.dev.undo('brightness')['exact'])
        self.assertEqual(self.fake.state['brightness255'], 128)

        r = self.dev.set_reversible('switch', 'on')
        self.assertEqual((r['before'], r['after'], r['verified']), ('off', 'on', True))
        self.assertTrue(self.dev.undo('switch')['exact'])

        r = self.dev.command('toggle')
        self.assertEqual((r['verified'], r['reversible']), (None, False))
        self.assertEqual(self.fake.state['power'], 'off')

    def test_ingest_lands_in_registry_without_the_raw_serial(self):
        reg = Registry()
        report = ingest_esphome_light(reg, self.dev, SALT, SERIAL)
        self.assertEqual(report, {'status': 'OK', 'devices': 1, 'emulated': True})
        snapshot = json.dumps(reg.snapshot())
        self.assertNotIn(SERIAL, snapshot)
        (device,) = reg.devices.values()
        self.assertEqual((device['category'], device['label']), ('lamp', 'ESPHome Light'))
        self.assertEqual(device['observations']['brightness']['ESPHOME_LIGHT'].value, 50)
        read = device['capabilities'][('esphome_light_status', 'ESPHOME_LIGHT')]
        self.assertEqual((read.level, read.status), ('read', 'SIMULATED_VERIFIED'))
        write = device['capabilities'][('esphome_light_setting', 'ESPHOME_LIGHT')]
        self.assertEqual((write.level, write.status), ('write', 'SIMULATED_VERIFIED'))
        link = next(iter(reg.links.values()))
        self.assertEqual(link.grants, ('observe', 'read', 'control'))

    def test_policy_refusals_send_nothing(self):
        calls_before = len(self.fake.calls)
        for name, value in (('firmware', '9.9'), ('ota', 'go'), ('restart', 'now')):
            with self.subTest(name=name), self.assertRaises(EsphomeLightBlocked):
                self.dev.set_reversible(name, value)
        self.assertEqual(len(self.fake.calls), calls_before)

    def test_unknown_light_id_is_an_error_not_a_fake_success(self):
        transport = EsphomeLightTransport('127.0.0.1', 'no_such_light', port=self.port)
        with self.assertRaises(EsphomeLightError):
            EsphomeLight(transport, settle_s=0).facts()

    def test_unreachable_node_reports_unavailable_instead_of_raising(self):
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            dead_port = sock.getsockname()[1]
        transport = EsphomeLightTransport('127.0.0.1', 'living_room', port=dead_port, timeout=1)
        report = ingest_esphome_light(Registry(), EsphomeLight(transport, settle_s=0), SALT, SERIAL)
        self.assertEqual(report['status'], 'UNAVAILABLE')


if __name__ == '__main__':
    unittest.main()
