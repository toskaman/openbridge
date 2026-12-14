"""UPnP IGD interop on loopback: a fake Internet Gateway Device over real HTTP serves its root
description and SOAP control endpoints to the real upnp_igd adapter (default urllib transport:
no proxy, no redirects, content-type gate, size caps), through SSDP ingest and the Executor
read_facts primitive. Pins: normalized read masks the external IPv4, only allowlisted read
actions are sent (one GET + four SOAP POSTs), a SOAP fault leaves its field UNSUPPORTED without
hiding the others, and a redirect or a non-XML description is refused instead of followed or
parsed. The fabric tests cover the same logic with an injected http= fake; this file covers the
socket path, including the content-type check the fake bypasses."""
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace

from src.adapters import upnp_igd
from src.adapters.upnp_igd import IGDBlocked
from src.fabric.discovery import ingest_ssdp
from src.fabric.mdns import default_scope
from src.fabric.registry import Registry
from src.runtime.primitives import Executor

# The default discovery scope is RFC1918 + link-local; the loopback fake joins as the test LAN.
from ipaddress import IPv4Network
LOOPBACK_SCOPE = default_scope() + [IPv4Network('127.0.0.0/8')]

DESC = b'''<?xml version="1.0"?><root xmlns="urn:schemas-upnp-org:device-1-0"><device>
<deviceType>urn:schemas-upnp-org:device:InternetGatewayDevice:1</deviceType><deviceList><device><deviceList><device>
<serviceList><service><serviceType>urn:schemas-upnp-org:service:WANIPConnection:1</serviceType><controlURL>/ctl/IPConn</controlURL></service>
<service><serviceType>urn:schemas-upnp-org:service:WANCommonInterfaceConfig:1</serviceType><controlURL>/ctl/CmnIfCfg</controlURL></service>
</serviceList></device></deviceList></device></deviceList></device></root>'''

RESPONSES = {
    'GetStatusInfo': {'NewConnectionStatus': 'Connected', 'NewLastConnectionError': 'ERROR_NONE', 'NewUptime': '86400'},
    'GetExternalIPAddress': {'NewExternalIPAddress': '88.120.1.2'},
    'GetConnectionTypeInfo': {'NewConnectionType': 'IP_Routed'},
    'GetCommonLinkProperties': {'NewWANAccessType': 'Ethernet', 'NewLayer1UpstreamMaxBitRate': '700000000',
                                'NewLayer1DownstreamMaxBitRate': '1000000000', 'NewPhysicalLinkStatus': 'Up'},
}
FAULT = b'<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body><s:Fault/></s:Body></s:Envelope>'


def _resp(action, fields):
    inner = ''.join(f'<{k}>{v}</{k}>' for k, v in fields.items())
    return (f'<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body>'
            f'<u:{action}Response xmlns:u="x">{inner}</u:{action}Response></s:Body></s:Envelope>').encode()


class FakeIGDServer:
    def __init__(self):
        self.mode = 'ok'          # ok | redirect | plain | truncated | dtd | big | slow
        self.fault_actions = set()
        self.calls = []
        self.lock = threading.Lock()

    def record(self, method, path, soapaction, ctype):
        with self.lock:
            self.calls.append((method, path, soapaction, ctype))


def _serve(fake):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _xml(self, code, raw):
            self.send_response(code)
            self.send_header('Content-Type', 'text/xml; charset="utf-8"')
            self.send_header('Content-Length', str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            fake.record('GET', self.path, None, None)
            if self.path != '/rootDesc.xml':
                self._xml(404, FAULT)
            elif fake.mode == 'redirect':
                self.send_response(302)
                self.send_header('Location', 'http://127.0.0.1/rootDesc.xml')
                self.send_header('Content-Length', '0')
                self.end_headers()
            elif fake.mode == 'plain':
                raw = DESC
                self.send_response(200)
                self.send_header('Content-Type', 'text/plain')
                self.send_header('Content-Length', str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
            elif fake.mode == 'truncated':
                self._xml(200, DESC[:len(DESC) // 2])          # cutoff mid-document: malformed XML
            elif fake.mode == 'dtd':
                self._xml(200, b'<?xml version="1.0"?><!DOCTYPE root [<!ENTITY x "y">]>' + DESC)
            elif fake.mode == 'big':
                self._xml(200, DESC + b' ' * (upnp_igd.MAX_DESC + 1 - len(DESC)))
            elif fake.mode == 'slow':
                time.sleep(3)                                   # client timeout must win, closed
                self._xml(200, DESC)
            else:
                self._xml(200, DESC)

        def do_POST(self):
            fake.record('POST', self.path, self.headers.get('SOAPAction'), self.headers.get('Content-Type'))
            length = int(self.headers.get('Content-Length') or 0)
            self.rfile.read(length)
            action = (self.headers.get('SOAPAction') or '').strip('"').split('#')[-1]
            if action in fake.fault_actions or action not in RESPONSES:
                self._xml(200, FAULT)
            else:
                self._xml(200, _resp(action, RESPONSES[action]))

    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    server.daemon_threads = True        # a sleeping slow-mode handler must not block shutdown
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


class UpnpIgdInteropTests(unittest.TestCase):
    def setUp(self):
        self.fake = FakeIGDServer()
        self.server = _serve(self.fake)
        self.port = self.server.server_address[1]
        self.loc = 'http://127.0.0.1:%d/rootDesc.xml' % self.port

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()

    def test_read_over_http_normalizes_and_masks(self):
        r = upnp_igd.read(self.loc, LOOPBACK_SCOPE)  # default transport: real urllib HTTP
        self.assertEqual(r['connection_status'], 'Connected')
        self.assertEqual(r['uptime_s'], 86400)
        self.assertEqual(r['max_bitrate_down_mbps'], 1000.0)
        self.assertEqual(r['max_bitrate_up_mbps'], 700.0)
        self.assertEqual(r['external_ipv4'], 'present, public (masked)')
        self.assertNotIn('88.120', repr(r))
        self.assertEqual([c['ok'] for c in r['calls']], [True] * 4)

        gets = [c for c in self.fake.calls if c[0] == 'GET']
        posts = [c for c in self.fake.calls if c[0] == 'POST']
        self.assertEqual(len(gets), 1)
        self.assertEqual(len(posts), 4)
        for _m, _p, soapaction, ctype in posts:
            self.assertIn(soapaction.strip('"').split('#')[1], upnp_igd.READ_ACTIONS)
            self.assertTrue(ctype.startswith('text/xml'), ctype)

    def test_soap_fault_leaves_only_its_field_unsupported(self):
        self.fake.fault_actions = {'GetCommonLinkProperties'}
        r = upnp_igd.read(self.loc, LOOPBACK_SCOPE)
        self.assertEqual(r['connection_status'], 'Connected')
        self.assertEqual(r['wan_access_type'], 'UNSUPPORTED')
        failed = [c for c in r['calls'] if not c['ok']]
        self.assertEqual(failed, [{'action': 'GetCommonLinkProperties', 'ok': False, 'error': 'IGDBlocked'}])

    def test_redirect_and_non_xml_description_are_refused(self):
        self.fake.mode = 'redirect'
        with self.assertRaises(IGDBlocked):
            upnp_igd.read(self.loc, LOOPBACK_SCOPE)
        self.fake.mode = 'plain'
        with self.assertRaises(IGDBlocked):
            upnp_igd.read(self.loc, LOOPBACK_SCOPE)

    def test_malformed_oversize_and_dtd_descriptions_are_blocked_not_raw(self):
        # Every hostile description surfaces as IGDBlocked (the adapter's refusal type),
        # never as a raw XML ParseError escaping read().
        for mode in ('truncated', 'dtd', 'big'):
            with self.subTest(mode=mode):
                self.fake.mode = mode
                with self.assertRaises(IGDBlocked):
                    upnp_igd.read(self.loc, LOOPBACK_SCOPE)

    def test_slow_description_times_out_closed(self):
        self.fake.mode = 'slow'
        with self.assertRaises(OSError):        # urllib timeout: closed failure, no partial read
            upnp_igd.read(self.loc, LOOPBACK_SCOPE, timeout=0.3)

    def test_ssdp_ingest_then_executor_read_facts(self):
        reg = Registry()
        ingest_ssdp(reg, {'devices': [{'uuid': 'uuid:abc', 'ip': '127.0.0.1', 'location': self.loc,
                                       'types': ['urn:schemas-upnp-org:device:InternetGatewayDevice:1'],
                                       'description': {'udn': 'uuid:abc', 'friendly_name': 'Gateway',
                                                       'device_type': 'urn:schemas-upnp-org:device:InternetGatewayDevice:1'}}]},
                    b'interop-salt')
        key, dev = next(iter(reg.devices.items()))
        self.assertEqual(dev['category'], 'router')
        ctx = SimpleNamespace(fabric_registry=reg, fabric_snapshot=reg.snapshot(),
                              igd_read=lambda loc, scope: upnp_igd.read(loc, LOOPBACK_SCOPE))
        r = Executor(ctx).execute('read_facts', key, {})
        self.assertEqual(r['state'], 'VERIFIED', r)
        facts = {f['name']: f['value'] for f in r['result']['facts']}
        self.assertEqual(facts['igd_connection_status'], 'Connected')
        self.assertNotIn('88.120', repr(r))


if __name__ == '__main__':
    unittest.main()
