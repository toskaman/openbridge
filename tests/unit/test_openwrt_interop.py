"""OpenWrt interop on loopback: a fake LuCI JSON-RPC server over real HTTP serves the auth login
and the read-only ubus-style calls to the real openwrt_router adapter (default urllib transport:
JSON parsing, error field, size caps), through facts and the read-only policy. Pins: facts round
trip with the session token, the dhcp.leases file fallback when the leases method errors, an
optional-call error omitting only its field, a refused login and unparsable or oversize uptime
failing closed, and writes/commands refused before any traffic. The partner tests cover the same
logic against the in-memory emulator; this file covers the socket path."""

import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from src.adapters.openwrt_router import (OpenwrtRouter, OpenwrtRouterBlocked, OpenwrtRouterError,
                                         OpenwrtRouterTransport)

PASSWORD = 'secret'
TOKEN = 'tok-abc123'
LEASE_FILE = 'aa:bb:cc:dd:ee:01 192.168.1.10 host1\nbb:bb:cc:dd:ee:02 192.168.1.11 host2\ncc:bb:cc:dd:ee:03 192.168.1.12 host3\n'


class FakeLuciServer:
    def __init__(self):
        self.mode = 'ok'  # ok | leases_file | optional_error | wan_down | broken_uptime | oversize | redirect
        self.calls = []
        self.redirect_hits = 0
        self.lock = threading.Lock()

    def record(self, path, method, params, ctype):
        with self.lock:
            self.calls.append((path, method, params, ctype))


def _serve(fake):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _json(self, code, obj):
            raw = obj if isinstance(obj, bytes) else json.dumps(obj).encode()
            self.send_response(code)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            if self.path == '/redirected':
                with fake.lock:
                    fake.redirect_hits += 1
                self._json(200, {'id': 9, 'result': 86400})
            else:
                self._json(404, {'error': 'not found'})

        def do_POST(self):
            length = int(self.headers.get('Content-Length') or 0)
            try:
                doc = json.loads(self.rfile.read(length) or b'{}')
            except ValueError:
                doc = {}
            method = doc.get('method')
            params = doc.get('params') or []
            fake.record(self.path, method, params, self.headers.get('Content-Type'))
            if self.path == '/cgi-bin/luci/rpc/auth' and method == 'login':
                if params == ['root', PASSWORD]:
                    self._json(200, {'id': 1, 'result': TOKEN})
                else:
                    self._json(200, {'id': 1, 'result': None})
            elif self.path == '/cgi-bin/luci/rpc/sys' and method == 'uptime':
                if fake.mode == 'redirect':
                    self.send_response(302)
                    self.send_header('Location', 'http://127.0.0.1:%d/redirected' % self.server.server_port)
                    self.send_header('Content-Length', '0')
                    self.end_headers()
                elif fake.mode == 'broken_uptime':
                    self._json(200, b'not json at all')
                elif fake.mode == 'oversize':
                    self._json(200, b'x' * 300000)
                else:
                    self._json(200, {'id': 2, 'result': 86400})
            elif self.path == '/cgi-bin/luci/rpc/sys' and method == 'load':
                self._json(200, {'id': 3, 'result': [0.42, 0.31, 0.2]})
            elif self.path == '/cgi-bin/luci/rpc/network' and method == 'get_wan_status':
                if fake.mode == 'optional_error':
                    self._json(200, {'id': 4, 'error': 'network subsystem unavailable'})
                elif fake.mode == 'wan_down':
                    self._json(200, {'id': 4, 'result': {'up': False}})
                else:
                    self._json(200, {'id': 4, 'result': {'up': True}})
            elif self.path == '/cgi-bin/luci/rpc/dhcp' and method == 'leases':
                if fake.mode == 'leases_file':
                    self._json(200, {'id': 5, 'error': 'leases method not exposed'})
                else:
                    self._json(200, {'id': 5, 'result': [['aa:bb', '192.168.1.10'], ['bb:bb', '192.168.1.11']]})
            elif self.path == '/cgi-bin/luci/rpc/fs' and method == 'read' and params[1:] == ['/tmp/dhcp.leases']:
                self._json(200, {'id': 6, 'result': LEASE_FILE})
            else:
                self._json(404, {'error': 'not found'})

    return Handler


class OpenWrtInteropTests(unittest.TestCase):
    def setUp(self):
        self.fake = FakeLuciServer()
        self.srv = ThreadingHTTPServer(('127.0.0.1', 0), _serve(self.fake))
        self.srv.daemon_threads = True
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.port = self.srv.server_port

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()

    def _dev(self, password=PASSWORD):
        return OpenwrtRouter(OpenwrtRouterTransport('127.0.0.1', 'root', password, port=self.port))

    def _facts(self, dev):
        return {f['name']: f['value'] for f in dev.facts()}

    def test_facts_round_trip_over_loopback(self):
        dev = self._dev()
        self.assertEqual(self._facts(dev),
                         {'uptime': 86400, 'wan': 'up', 'load': '0.42', 'dhcp_leases': 2})
        # login first, then the token rides every call; no path leaves the RPC tree
        self.assertEqual(self.fake.calls[0][1], 'login')
        for path, _method, params, ctype in self.fake.calls:
            self.assertTrue(path.startswith('/cgi-bin/luci/rpc/'), path)
            self.assertEqual(ctype, 'application/json')
            if path.endswith('/auth'):
                self.assertEqual(params, ['root', PASSWORD])
            else:
                self.assertEqual(params[0], TOKEN)

    def test_leases_fall_back_to_the_lease_file(self):
        self.fake.mode = 'leases_file'
        self.assertEqual(self._facts(self._dev())['dhcp_leases'], 3)
        paths = [c[0] for c in self.fake.calls]
        self.assertIn('/cgi-bin/luci/rpc/fs', paths)

    def test_optional_call_error_omits_only_its_field(self):
        self.fake.mode = 'optional_error'
        facts = self._facts(self._dev())
        self.assertEqual(facts['uptime'], 86400)
        self.assertNotIn('wan', facts)

    def test_wan_down_when_reported_down(self):
        self.fake.mode = 'wan_down'
        self.assertEqual(self._facts(self._dev())['wan'], 'down')

    def test_bad_password_is_refused_before_any_read(self):
        with self.assertRaises(OpenwrtRouterError):
            self._dev(password='wrong').facts()
        self.assertEqual([c[1] for c in self.fake.calls], ['login'])

    def test_non_json_uptime_fails_closed(self):
        self.fake.mode = 'broken_uptime'
        with self.assertRaises(OpenwrtRouterError):
            self._dev().facts()

    def test_oversize_uptime_is_refused(self):
        self.fake.mode = 'oversize'
        with self.assertRaises(OpenwrtRouterError):
            self._dev().facts()

    def test_redirect_on_required_call_is_refused(self):
        self.fake.mode = 'redirect'
        with self.assertRaises(OpenwrtRouterError):
            self._dev().facts()
        self.assertEqual(self.fake.redirect_hits, 0)

    def test_writes_and_commands_are_refused_without_traffic(self):
        dev = self._dev()
        with self.assertRaises(OpenwrtRouterBlocked):
            dev.set_reversible('uptime', 1)
        with self.assertRaises(OpenwrtRouterBlocked):
            dev.command('reboot')
        self.assertEqual(self.fake.calls, [])


if __name__ == '__main__':
    unittest.main()

