"""Freebox interop end to end on loopback: a fake Freebox OS API over real HTTP feeds the public
discovery adapter and the official app-authorized session into freebox_ingest and the fabric
registry. Pins the contracts: private discovery fields (uid, api_domain) never reach the
registry, LAN hosts are linked observe-only, randomized MACs get no stable identifier, inactive
hosts stay hidden, configuration capabilities stay BLOCKED, and every post-login call is a GET.
A redirecting gateway reports GATEWAY_UNAVAILABLE and creates no device."""
import hashlib
import hmac
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

from src.adapters import freebox, freebox_auth
from src.adapters.freebox import FreeboxAdapter
from src.adapters.freebox_auth import TOKEN_NAME, FreeboxSession
from src.fabric.freebox_ingest import ingest_freebox
from src.fabric.registry import Registry

SALT = b'interop-salt'
HOSTS = [
    {'primary_name': 'Living TV', 'host_type': 'television', 'vendor_name': 'Sony', 'active': True,
     'reachable': True, 'l2ident': {'id': '00:1a:2b:3c:4d:5e', 'type': 'mac_address'},
     'l3connectivities': [{'af': 'ipv4', 'addr': '192.168.1.40', 'active': True}]},
    {'primary_name': 'iPhone', 'host_type': 'smartphone', 'active': True,
     'l2ident': {'id': 'da:11:22:33:44:55', 'type': 'mac_address'}, 'l3connectivities': []},
    {'primary_name': 'Old Laptop', 'host_type': 'workstation', 'active': False,
     'l2ident': {'id': '00:1a:2b:3c:4d:66', 'type': 'mac_address'}, 'l3connectivities': []},
]


class MemVault:
    available = True

    def __init__(self):
        self.d = {}

    def put(self, n, s):
        self.d[n] = s

    def get(self, n):
        return self.d.get(n)

    def delete(self, n):
        self.d.pop(n, None)


class FakeFreebox:
    def __init__(self):
        self.mode = 'ok'
        self.calls = []
        self.lock = threading.Lock()

    def record(self, method, path):
        with self.lock:
            self.calls.append((method, path))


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

        def _body(self):
            length = int(self.headers.get('Content-Length') or 0)
            try:
                return json.loads(self.rfile.read(length) or b'{}')
            except ValueError:
                return {}

        def do_GET(self):
            fake.record('GET', self.path)
            if self.path == '/api_version':
                if fake.mode == 'redirect':
                    self.send_response(302)
                    self.send_header('Location', 'http://127.0.0.1/elsewhere')
                    self.send_header('Content-Length', '0')
                    self.end_headers()
                else:
                    self._json(200, {'device_name': 'Private home name', 'device_type': 'FreeboxServer7,1',
                                     'api_version': '16.1', 'api_base_url': '/api/',
                                     'uid': 'PRIVATE_UUID', 'api_domain': 'PRIVATE_DOMAIN'})
            elif self.path == '/api/v16/login/authorize/7':
                self._json(200, {'success': True, 'result': {'status': 'granted'}})
            elif self.path == '/api/v16/login/':
                self._json(200, {'success': True, 'result': {'challenge': 'CH'}})
            elif self.path == '/api/v16/lan/browser/pub/':
                if self.headers.get('X-Fbx-App-Auth') != 'S1':
                    self._json(200, {'success': False, 'error_code': 'auth_required'})
                else:
                    self._json(200, {'success': True, 'result': HOSTS})
            else:
                self._json(404, {'success': False, 'error_code': 'not_found'})

        def do_POST(self):
            fake.record('POST', self.path)
            body = self._body()
            if self.path == '/api/v16/login/authorize/':
                self._json(200, {'success': True, 'result': {'app_token': 'TOKEN', 'track_id': 7}})
            elif self.path == '/api/v16/login/session/':
                expected = hmac.new(b'TOKEN', b'CH', hashlib.sha1).hexdigest()
                if body.get('password') == expected:
                    self._json(200, {'success': True, 'result': {'session_token': 'S1',
                                        'permissions': {'settings': False, 'explorer': True}}})
                else:
                    self._json(200, {'success': False, 'error_code': 'invalid_password'})
            else:
                self._json(404, {'success': False, 'error_code': 'not_found'})

    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


class FreeboxInteropTests(unittest.TestCase):
    def setUp(self):
        self.fake = FakeFreebox()
        self.server = _serve(self.fake)
        self.port = self.server.server_address[1]
        self.url = 'http://127.0.0.1:%d' % self.port
        self._patches = [mock.patch.object(freebox, 'DISCOVERY_URL', self.url + '/api_version'),
                         mock.patch.object(freebox_auth, 'BASE', self.url)]
        for patch in self._patches:
            patch.start()
        self.vault = MemVault()
        self.session = FreeboxSession(self.vault, 16)  # default transport: real urllib HTTP

    def tearDown(self):
        for patch in self._patches:
            patch.stop()
        self.server.shutdown()
        self.server.server_close()

    def _device(self, reg, category):
        return next(d for d in reg.devices.values() if d['category'] == category)

    def test_authorized_ingest_is_read_only_observe_only(self):
        self.assertEqual(self.session.request_authorization(), 7)
        self.assertEqual(self.session.poll_authorization(), 'granted')
        self.assertEqual(self.session.state(), 'AUTHORIZED')
        self.assertEqual(self.vault.get(TOKEN_NAME), 'TOKEN')

        public = FreeboxAdapter()  # default fetch: real urllib HTTP against the loopback server
        discovered = public.discover()
        self.assertEqual(discovered['status'], 'READY')
        self.assertNotIn('PRIVATE', str(discovered))
        self.assertEqual(sorted(discovered['devices'][0]['facts']),
                         ['api_base_path', 'api_version', 'device_family'])

        reg = Registry()
        report = ingest_freebox(reg, {'public': public, 'session': self.session}, SALT)
        self.assertEqual(report['status'], 'AUTHENTICATED')
        self.assertEqual(report['lan_hosts'], 2)
        self.assertEqual(report['inactive_hidden'], 1)
        self.assertEqual(report['capped'], 0)
        self.assertNotIn('PRIVATE', json.dumps(reg.snapshot()))

        box = self._device(reg, 'router')
        inventory = box['capabilities'][('lan_inventory', 'FREEBOX_API')]
        self.assertEqual((inventory.level, inventory.status), ('read', 'REAL_HARDWARE_VERIFIED'))
        for name in ('router_settings', 'wifi_settings', 'dhcp', 'firewall'):
            write = box['capabilities'][(name, 'FREEBOX_API')]
            self.assertEqual((write.level, write.status), ('write', 'BLOCKED'))
        self.assertEqual(reg.links[('pc', box['key'], 'LAN', 'FREEBOX_API:public')].grants, ('read',))

        tv = self._device(reg, 'tv')
        self.assertIn('mac_global', {i.kind for i in tv['identifiers']})
        self.assertEqual(tv['observations']['manufacturer']['FREEBOX_API'].value, 'Sony')
        phone = self._device(reg, 'phone')
        self.assertEqual(phone['observations']['randomized_mac']['FREEBOX_API'].value, True)
        self.assertNotIn('mac_global', {i.kind for i in phone['identifiers']})
        for host in (tv, phone):
            link = reg.links[(box['key'], host['key'], 'INVENTORY', 'FREEBOX_API:lan')]
            self.assertEqual(link.grants, ('observe',))  # hosts are observed, never controlled

        post_login = [(m, p) for m, p in self.fake.calls if 'login' not in p]
        self.assertTrue(post_login and all(m == 'GET' for m, _p in post_login),
                        'only GET after login: %r' % (self.fake.calls,))

    def test_public_only_without_session_needs_authorization(self):
        reg = Registry()
        report = ingest_freebox(reg, {'public': FreeboxAdapter(), 'session': None}, SALT)
        self.assertEqual(report, {'status': 'PUBLIC_ONLY', 'lan_hosts': 0})
        box = self._device(reg, 'router')
        cap = box['capabilities'][('lan_inventory', 'FREEBOX_API')]
        self.assertEqual(cap.status, 'BLOCKED')

    def test_redirecting_gateway_creates_no_device(self):
        self.fake.mode = 'redirect'
        public = FreeboxAdapter()
        self.assertEqual(public.discover(), {'status': 'GATEWAY_UNAVAILABLE', 'devices': []})
        reg = Registry()
        report = ingest_freebox(reg, {'public': public, 'session': None}, SALT)
        self.assertEqual(report, {'status': 'GATEWAY_UNAVAILABLE'})
        self.assertEqual(reg.devices, {})


if __name__ == '__main__':
    unittest.main()
