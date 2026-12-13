"""Cast and DLNA fabric ingest: hidden control endpoints, media_control capability, control link.

No network here: descriptions and mDNS instances are plain dicts. The one loopback HTTP server
serves a static UPnP description so fetch_description is exercised end to end.
"""
import http.server
import ipaddress
import json
import threading
import unittest
from typing import ClassVar

from src.fabric import cast_ingest, dlna_ingest, ssdp
from src.fabric.discovery import ingest_mdns, ingest_ssdp
from src.fabric.registry import Registry

SALT = b'\x33' * 32
CAST = {'service': '_googlecast._tcp', 'instance': 'Living Room TV', 'host': 'tv.local', 'port': 8009,
        'addresses': ['192.168.1.24'], 'txt': {'id': 'cast-abc', 'fn': 'Living Room TV'}, 'category': 'media'}
LOCATION = 'http://192.168.1.30:49152/desc.xml'
DESCRIPTION = {
    'friendly_name': 'Living Room', 'manufacturer': 'Acme', 'model': 'MediaRenderer',
    'device_type': 'urn:schemas-upnp-org:device:MediaRenderer:1', 'udn': 'uuid:tv-1',
    'services': [
        {'service_type': 'urn:schemas-upnp-org:service:RenderingControl:1', 'control_url': '/RenderingControl/control'},
        {'service_type': 'urn:schemas-upnp-org:service:AVTransport:1', 'control_url': '/AVTransport/control'},
    ],
}
SSDP_DEVICE = {'uuid': 'uuid:tv-1', 'ip': '192.168.1.30', 'location': LOCATION,
               'types': ['urn:schemas-upnp-org:device:MediaRenderer:1'], 'description': DESCRIPTION}


def _devices(registry):
    return list(registry.devices.values())


def _caps(device):
    return list(device['capabilities'].values())


def _media_cap(device):
    return next(c for c in _caps(device) if c.name == 'media_control')


def _links(registry):
    return list(registry.links.values())


class CastIngestTests(unittest.TestCase):
    def test_cast_mdns_adds_hidden_endpoint_capability_and_control(self):
        registry = Registry()
        out = ingest_mdns(registry, {'instances': [CAST]}, SALT)
        self.assertEqual(out, {'ingested': 1, 'capped': 0})
        dev = _devices(registry)[0]
        self.assertEqual(dev['cast'], {'host': '192.168.1.24', 'port': 8009})
        cap = _media_cap(dev)
        self.assertEqual((cap.level, cap.status, cap.via), ('write', 'IMPLEMENTED_UNVERIFIED', 'GOOGLE_CAST'))
        links = [l for l in _links(registry) if l.child == dev['key'] and l.source == 'GOOGLE_CAST']
        self.assertEqual(len(links), 1)
        self.assertEqual(set(links[0].grants), {'observe', 'read', 'control'})
        self.assertEqual(registry.snapshot()['devices'][0]['category'], 'media')
        snap = json.dumps(registry.snapshot())
        self.assertNotIn('192.168.1.24', snap)
        self.assertNotIn('"cast"', snap)

    def test_endpoint_rules(self):
        self.assertIsNone(cast_ingest.cast_endpoint({'service': '_airplay._tcp', 'addresses': ['192.168.1.2']}))
        self.assertIsNone(cast_ingest.cast_endpoint('not a dict'))
        self.assertIsNone(cast_ingest.cast_endpoint(dict(CAST, addresses=['fe80::1'])))
        self.assertIsNone(cast_ingest.cast_endpoint(dict(CAST, addresses=[])))
        self.assertIsNone(cast_ingest.cast_endpoint(dict(CAST, port=0)))
        self.assertIsNone(cast_ingest.cast_endpoint(dict(CAST, port=70000)))
        self.assertIsNone(cast_ingest.cast_endpoint(dict(CAST, port=True)))
        self.assertIsNone(cast_ingest.cast_endpoint(dict(CAST, port='x')))
        self.assertEqual(cast_ingest.cast_endpoint(dict(CAST, port=None)), {'host': '192.168.1.24', 'port': 8009})
        self.assertEqual(cast_ingest.cast_endpoint(dict(CAST, port='9000')), {'host': '192.168.1.24', 'port': 9000})
        self.assertEqual(cast_ingest.cast_endpoint(dict(CAST, addresses=['fe80::1', '10.0.0.7'])),
                         {'host': '10.0.0.7', 'port': 8009})

    def test_attach_without_endpoint_changes_nothing(self):
        registry = Registry()
        key = registry.upsert([], category='media', label='TV')
        before = json.dumps(registry.snapshot(), sort_keys=True)
        self.assertFalse(cast_ingest.attach_cast(registry, key, dict(CAST, addresses=['fe80::1'])))
        self.assertFalse(cast_ingest.attach_cast(registry, 'dev-missing', CAST))
        self.assertNotIn('cast', registry.devices[key])
        self.assertEqual(json.dumps(registry.snapshot(), sort_keys=True), before)


class DlnaEndpointTests(unittest.TestCase):
    def test_relative_control_urls_resolve_on_the_same_host(self):
        endpoint = dlna_ingest.dlna_endpoint(DESCRIPTION, LOCATION)
        self.assertEqual(endpoint, {'location': LOCATION,
                                    'av_control': 'http://192.168.1.30:49152/AVTransport/control',
                                    'rc_control': 'http://192.168.1.30:49152/RenderingControl/control'})

    def test_rendering_control_is_optional(self):
        desc = dict(DESCRIPTION, services=[DESCRIPTION['services'][1]])
        endpoint = dlna_ingest.dlna_endpoint(desc, LOCATION)
        self.assertIsNotNone(endpoint)
        self.assertIsNone(endpoint['rc_control'])

    def test_rejects_foreign_unsafe_or_unreachable_urls(self):
        cases = [
            dict(DESCRIPTION, services=[{'service_type': 'AVTransport', 'control_url': 'http://192.168.1.99/x'}]),
            dict(DESCRIPTION, services=[{'service_type': 'AVTransport', 'control_url': 'javascript:alert(1)'}]),
            dict(DESCRIPTION, services=[{'service_type': 'AVTransport', 'control_url': 'https://192.168.1.30/x'}]),
            dict(DESCRIPTION, services=[{'service_type': 'AVTransport', 'control_url': 'http://user@192.168.1.30/x'}]),
            dict(DESCRIPTION, services=[{'service_type': 'AVTransport', 'control_url': '/x' * 200}]),
            dict(DESCRIPTION, services=[{'service_type': 'RenderingControl', 'control_url': '/rc'}]),
            dict(DESCRIPTION, services=[]),
            dict(DESCRIPTION, services='nope'),
            {},
        ]
        for desc in cases:
            with self.subTest(desc=desc):
                self.assertIsNone(dlna_ingest.dlna_endpoint(desc, LOCATION))
        for location in ('http://8.8.8.8/desc.xml', 'https://192.168.1.30/desc.xml',
                         'http://user:pw@192.168.1.30/desc.xml', 'file:///desc.xml', 'x'):
            with self.subTest(location=location):
                self.assertIsNone(dlna_ingest.dlna_endpoint(DESCRIPTION, location))

    def test_attach_without_endpoint_changes_nothing(self):
        registry = Registry()
        key = registry.upsert([], category='media', label='Renderer')
        before = json.dumps(registry.snapshot(), sort_keys=True)
        self.assertFalse(dlna_ingest.attach_dlna(registry, key, DESCRIPTION, 'http://8.8.8.8/d.xml'))
        self.assertFalse(dlna_ingest.attach_dlna(registry, 'dev-missing', DESCRIPTION, LOCATION))
        self.assertNotIn('dlna', registry.devices[key])
        self.assertEqual(json.dumps(registry.snapshot(), sort_keys=True), before)


class DlnaIngestTests(unittest.TestCase):
    def test_media_renderer_gets_hidden_dlna_endpoint_and_control(self):
        registry = Registry()
        out = ingest_ssdp(registry, {'devices': [SSDP_DEVICE]}, SALT)
        self.assertEqual(out, {'ingested': 1, 'capped': 0})
        dev = _devices(registry)[0]
        self.assertEqual(dev['category'], 'media')
        self.assertEqual(dev['dlna']['av_control'], 'http://192.168.1.30:49152/AVTransport/control')
        self.assertEqual(dev['dlna']['location'], LOCATION)
        cap = _media_cap(dev)
        self.assertEqual((cap.level, cap.status, cap.via), ('write', 'IMPLEMENTED_UNVERIFIED', 'DLNA'))
        links = [l for l in _links(registry) if l.child == dev['key'] and l.source == 'DLNA']
        self.assertEqual(len(links), 1)
        self.assertIn('control', links[0].grants)
        # Observe-only SSDP link stays exactly as before.
        ssdp_link = next(l for l in _links(registry) if l.source == 'SSDP')
        self.assertEqual(tuple(ssdp_link.grants), ('observe',))
        snap = json.dumps(registry.snapshot())
        self.assertNotIn('/AVTransport/control', snap)
        self.assertNotIn('192.168.1.30', snap)
        self.assertNotIn('"dlna"', snap)

    def test_description_without_services_keeps_observe_only(self):
        registry = Registry()
        old = {'uuid': 'uuid:old', 'ip': '192.168.1.31', 'location': 'http://192.168.1.31/d.xml',
               'types': ['urn:schemas-upnp-org:device:MediaRenderer:1'],
               'description': {'friendly_name': 'Old', 'udn': 'uuid:old'}}
        ingest_ssdp(registry, {'devices': [old]}, SALT)
        dev = _devices(registry)[0]
        self.assertNotIn('dlna', dev)
        self.assertFalse(any(c.name == 'media_control' for c in _caps(dev)))
        self.assertEqual([tuple(l.grants) for l in _links(registry)], [('observe',)])

    def test_same_ip_never_merges_two_upnp_udns(self):
        registry = Registry()
        second = dict(SSDP_DEVICE, uuid='uuid:tv-2', description=dict(DESCRIPTION, udn='uuid:tv-2'))
        ingest_ssdp(registry, {'devices': [SSDP_DEVICE, second]}, SALT)
        self.assertEqual(len(registry.devices), 2)
        self.assertTrue(registry.snapshot()['possible_duplicates'])


class _Handler(http.server.BaseHTTPRequestHandler):
    bodies: ClassVar[dict] = {}

    def do_GET(self):
        if self.path == '/redirect.xml':
            self.send_response(302)
            self.send_header('Location', '/ok.xml')
            self.send_header('Content-Length', '0')
            self.end_headers()
            return
        body = self.bodies.get(self.path)
        if body is None:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header('Content-Type', 'text/xml')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def _xml(services, friendly='Living Room'):
    items = ''.join(f'<service><serviceType>{kind}</serviceType><controlURL>{control}</controlURL></service>'
                    for kind, control in services)
    return ('<?xml version="1.0"?><root xmlns="urn:schemas-upnp-org:device-1-0"><device>'
            f'<friendlyName>{friendly}</friendlyName><manufacturer>Acme</manufacturer>'
            '<modelName>Renderer</modelName>'
            '<deviceType>urn:schemas-upnp-org:device:MediaRenderer:1</deviceType><UDN>uuid:x</UDN>'
            f'<serviceList>{items}</serviceList></device></root>').encode()


class FetchDescriptionTests(unittest.TestCase):
    def setUp(self):
        _Handler.bodies = {
            '/ok.xml': _xml([('urn:schemas-upnp-org:service:AVTransport:1', '/AVTransport/control'),
                             ('urn:schemas-upnp-org:service:RenderingControl:1', '/RenderingControl/control')]),
            '/many.xml': _xml([(f'urn:schemas-upnp-org:service:AVTransport:{i}', f'/c/{i}') for i in range(10)]),
            '/long.xml': _xml([('urn:schemas-upnp-org:service:AVTransport:1', '/x' * 300)]),
            '/dtd.xml': b'<?xml version="1.0"?><!DOCTYPE root [<!ENTITY x "y">]><root/>',
            '/bad.xml': b'this is not xml at all',
            '/big.xml': _xml([('urn:schemas-upnp-org:service:AVTransport:1', '/AVTransport/control')]) + b' ' * 70000,
        }
        self.server = http.server.HTTPServer(('127.0.0.1', 0), _Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.base = f'http://127.0.0.1:{self.server.server_address[1]}'
        self.scope = [ipaddress.ip_network('127.0.0.1/32')]

    def test_fetch_keeps_existing_keys_and_adds_bounded_services(self):
        desc = ssdp.fetch_description(self.base + '/ok.xml', self.scope)
        self.assertEqual((desc['friendly_name'], desc['manufacturer'], desc['model'], desc['udn']),
                         ('Living Room', 'Acme', 'Renderer', 'uuid:x'))
        self.assertEqual(desc['services'], [
            {'service_type': 'urn:schemas-upnp-org:service:AVTransport:1', 'control_url': '/AVTransport/control'},
            {'service_type': 'urn:schemas-upnp-org:service:RenderingControl:1', 'control_url': '/RenderingControl/control'},
        ])
        self.assertLessEqual(len(ssdp.fetch_description(self.base + '/many.xml', self.scope)['services']), 8)
        long = ssdp.fetch_description(self.base + '/long.xml', self.scope)['services'][0]
        self.assertLessEqual(len(long['control_url']), 200)

    def test_fetch_still_rejects_dtd_and_out_of_scope(self):
        self.assertIsNone(ssdp.fetch_description(self.base + '/dtd.xml', self.scope))
        self.assertIsNone(ssdp.fetch_description(self.base + '/ok.xml', ssdp.default_scope()))

    def test_fetch_rejects_malformed_and_oversize_bodies(self):
        self.assertIsNone(ssdp.fetch_description(self.base + '/bad.xml', self.scope))
        self.assertIsNone(ssdp.fetch_description(self.base + '/big.xml', self.scope))

    def test_fetch_refuses_redirects(self):
        # A redirect is refused fail-closed: fetch_description returns None and
        # never follows the Location to a second, unvetted URL.
        self.assertIsNone(ssdp.fetch_description(self.base + '/redirect.xml', self.scope))


if __name__ == '__main__':
    unittest.main()
