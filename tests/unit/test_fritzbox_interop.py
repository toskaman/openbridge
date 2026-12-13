"""FRITZ!Box interop on loopback: a fake TR-064 server over real HTTP answers the Digest-auth
challenge and the four read-only SOAP Get actions to the real fritzbox_router adapter (its own
Digest opener: challenge/response, SOAPAction routing, XML parsing, size caps), through facts and
the read-only policy. Pins: facts round trip, a SOAP fault or HTTP 500 on an optional service
omitting only its field, refused credentials and unparsable or oversize required answers failing
closed, and writes/commands refused before any traffic. The partner tests cover the same logic
against the in-memory emulator; this file covers the socket path."""

import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from src.adapters.fritzbox_router import (FritzboxRouter, FritzboxRouterBlocked, FritzboxRouterError,
                                          FritzboxRouterTransport)

NONCE = 'testnonce42'
CHALLENGE = 'Digest realm="FRITZ!Box", nonce="%s", qop="auth", algorithm=MD5' % NONCE

INFOS = {'NewUpTime': '172800', 'NewModelName': 'FRITZ!Box 7590', 'NewSoftwareVersion': '7.59'}
FAULT = (b'<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/">'
         b'<s:Body><s:Fault><faultcode>s:Client</faultcode>'
         b'<faultstring>UPnPError: 501</faultstring></s:Fault></s:Body></s:Envelope>')


def _soap(action, service, fields):
    inner = ''.join('<%s>%s</%s>' % (k, v, k) for k, v in fields.items())
    return ('<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/">'
            '<s:Body><u:%sResponse xmlns:u="urn:dslforum-org:service:%s:1">%s</u:%sResponse>'
            '</s:Body></s:Envelope>' % (action, service, inner, action)).encode()


class FakeTr064Server:
    def __init__(self):
        # ok | fault_wlan | http500_wlan | wan_down | bad_xml_info | oversize | bad_auth | redirect
        self.mode = 'ok'
        self.calls = []
        self.redirect_hits = 0
        self.lock = threading.Lock()

    def record(self, path, soapaction, ctype, authed):
        with self.lock:
            self.calls.append((path, soapaction, ctype, authed))


def _serve(fake):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _send(self, code, raw, ctype='text/xml; charset="utf-8"', extra=None):
            self.send_response(code)
            self.send_header('Content-Type', ctype)
            self.send_header('Content-Length', str(len(raw)))
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            if self.path == '/redirected':
                with fake.lock:
                    fake.redirect_hits += 1
                self._send(200, _soap('GetInfo', 'DeviceInfo', INFOS))
            else:
                self._send(404, b'not found', 'text/plain')

        def do_POST(self):
            length = int(self.headers.get('Content-Length') or 0)
            self.rfile.read(length)
            authed = bool(self.headers.get('Authorization'))
            fake.record(self.path, self.headers.get('SOAPAction'),
                        self.headers.get('Content-Type'), authed)
            if not authed or fake.mode == 'bad_auth':
                self._send(401, b'authentication required', 'text/plain',
                           {'WWW-Authenticate': CHALLENGE})
                return
            if fake.mode == 'redirect' and self.path == '/upnp/control/deviceinfo':
                self._send(302, b'', 'text/plain',
                           {'Location': 'http://127.0.0.1:%d/redirected' % self.server.server_port})
                return
            fields = {
                '/upnp/control/deviceinfo': ('GetInfo', 'DeviceInfo', INFOS),
                '/upnp/control/wanipconnection1': ('GetStatusInfo', 'WANIPConnection',
                    {'NewConnectionStatus': 'Disconnected' if fake.mode == 'wan_down' else 'Connected',
                     'NewUptime': '172800'}),
                '/upnp/control/hosts': ('GetHostNumberOfEntries', 'Hosts',
                                       {'NewHostNumberOfEntries': '12'}),
                '/upnp/control/wlanconfig1': ('GetTotalAssociations', 'WLANConfiguration',
                                              {'NewTotalAssociations': '5'}),
            }
            if self.path not in fields:
                self._send(404, FAULT)
                return
            action, service, values = fields[self.path]
            if fake.mode == 'fault_wlan' and service == 'WLANConfiguration':
                self._send(500, FAULT)
            elif fake.mode == 'http500_wlan' and service == 'WLANConfiguration':
                self._send(500, b'internal error', 'text/plain')
            elif fake.mode == 'bad_xml_info' and service == 'DeviceInfo':
                self._send(200, b'<not xml')
            elif fake.mode == 'oversize' and service == 'DeviceInfo':
                self._send(200, b'x' * 300000)
            else:
                self._send(200, _soap(action, service, values))

    return Handler


class FritzboxInteropTests(unittest.TestCase):
    def setUp(self):
        self.fake = FakeTr064Server()
        self.srv = ThreadingHTTPServer(('127.0.0.1', 0), _serve(self.fake))
        self.srv.daemon_threads = True
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.port = self.srv.server_port

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()

    def _dev(self):
        transport = FritzboxRouterTransport('127.0.0.1', 'openbridge', 'secret', port=self.port)
        return FritzboxRouter(transport)

    def _facts(self, dev):
        return {f['name']: f['value'] for f in dev.facts()}

    def _authed(self):
        return [c for c in self.fake.calls if c[3]]

    def test_facts_round_trip_over_loopback(self):
        dev = self._dev()
        self.assertEqual(self._facts(dev), {'uptime': 172800, 'wan': 'up', 'hosts': 12,
                                            'wifi_clients': 5, 'model': 'FRITZ!Box 7590',
                                            'firmware': '7.59'})
        # each Get is challenged once, then replayed authenticated with its SOAPAction
        authed = self._authed()
        self.assertEqual({c[0] for c in authed}, {'/upnp/control/deviceinfo',
                                                  '/upnp/control/wanipconnection1',
                                                  '/upnp/control/hosts',
                                                  '/upnp/control/wlanconfig1'})
        for _path, soapaction, ctype, _auth in authed:
            self.assertTrue(soapaction.startswith('"urn:dslforum-org:service:'), soapaction)
            self.assertIn('#Get', soapaction)
            self.assertTrue(ctype.startswith('text/xml'), ctype)

    def test_soap_fault_on_optional_service_omits_only_its_field(self):
        self.fake.mode = 'fault_wlan'
        facts = self._facts(self._dev())
        self.assertEqual(facts['uptime'], 172800)
        self.assertNotIn('wifi_clients', facts)

    def test_http_500_on_optional_service_omits_only_its_field(self):
        self.fake.mode = 'http500_wlan'
        facts = self._facts(self._dev())
        self.assertEqual(facts['hosts'], 12)
        self.assertNotIn('wifi_clients', facts)

    def test_wan_down_when_disconnected(self):
        self.fake.mode = 'wan_down'
        self.assertEqual(self._facts(self._dev())['wan'], 'down')

    def test_refused_credentials_block_before_optional_calls(self):
        self.fake.mode = 'bad_auth'
        with self.assertRaises(FritzboxRouterBlocked):
            self._dev().facts()
        paths = {c[0] for c in self.fake.calls}
        self.assertEqual(paths, {'/upnp/control/deviceinfo'})

    def test_invalid_xml_on_required_call_fails_closed(self):
        self.fake.mode = 'bad_xml_info'
        with self.assertRaises(FritzboxRouterError):
            self._dev().facts()

    def test_oversize_required_answer_is_refused(self):
        self.fake.mode = 'oversize'
        with self.assertRaises(FritzboxRouterError):
            self._dev().facts()

    def test_redirect_on_required_call_is_refused(self):
        self.fake.mode = 'redirect'
        with self.assertRaises(FritzboxRouterError):
            self._dev().facts()
        self.assertEqual(self.fake.redirect_hits, 0)

    def test_writes_and_commands_are_refused_without_traffic(self):
        dev = self._dev()
        with self.assertRaises(FritzboxRouterBlocked):
            dev.set_reversible('wan', 'down')
        with self.assertRaises(FritzboxRouterBlocked):
            dev.command('reboot')
        self.assertEqual(self.fake.calls, [])


if __name__ == '__main__':
    unittest.main()

