"""Packets from devices on the network: hostile bytes give a documented error, never an unexpected exception."""
import random
import socket
import unittest
import xml.etree.ElementTree as ET
from unittest import mock

from src.adapters import dlna, upnp_igd
from src.fabric import mdns, ssdp
from src.fabric.safe_xml import parse_xml
from tests.fuzz import lan_parsers

DTD = '<?xml version="1.0" encoding="%s"?><!DOCTYPE r [<!ENTITY a "AAAA">]><r><x>&a;</x></r>'
ODD_ENCODINGS = ('x', 'hex', 'idna', 'big5', 'utf-7', 'utf-32', 'cp037')


class ParserFuzz(unittest.TestCase):
    def test_valid_packets_are_accepted(self):
        for name, (parser, _, seed) in lan_parsers.TARGETS.items():
            with self.subTest(name):
                self.assertIsNotNone(parser(seed))

    def test_random_changes_never_escape(self):
        rng = random.Random(137940)
        tokens = [b'encoding="%s"' % e.encode() for e in ODD_ENCODINGS] + [b'\xc0\x0c', b'\xff' * 4, b'9' * 5000, b'\x15' * 40]
        for _ in range(20000):
            data = bytearray(rng.choice(lan_parsers.SEEDS))
            for _ in range(rng.randint(1, 4)):
                at = rng.randint(1, len(data))
                data[at:at + rng.randint(0, 6)] = rng.choice([rng.randbytes(rng.randint(0, 6)), rng.choice(tokens)])
            lan_parsers.one_input(bytes(data))

    def test_json_nested_too_deep_is_refused(self):
        for name in ('airgradient', 'shelly_mqtt'):
            with self.subTest(name):
                lan_parsers.one_input(bytes([lan_parsers.NAMES.index(name)]) + b'{"a":' + b'[' * 30000)


class SafeXml(unittest.TestCase):
    def test_a_dtd_is_refused_in_any_encoding_and_at_any_place(self):
        late = '<?xml version="1.0"?>' + ' ' * 5000 + DTD.split('?>')[1]
        for raw in ((DTD % 'utf-8').encode(), (DTD % 'utf-16').encode('utf-16'), late.encode()):
            with self.subTest(raw[:30]):
                self.assertRaises(ValueError, parse_xml, raw)
                self.assertRaises(dlna.DlnaError, dlna.parse_soap_response, raw)
                self.assertRaises(upnp_igd.IGDBlocked, upnp_igd._parse, raw, 65536)
                self.assertIsNone(ssdp.parse_description(raw))

    def test_an_unusable_encoding_is_a_value_error(self):
        for name in ODD_ENCODINGS:
            with self.subTest(name):
                self.assertRaises(ValueError, parse_xml, b'<?xml version="1.0" encoding="%s"?><r/>' % name.encode())

    def test_ordinary_documents_still_parse(self):
        text = '<?xml version="1.0" encoding="%s"?><r><x>\u00e9t\u00e9 &amp; &#233;</x></r>'
        for name in ('utf-8', 'iso-8859-1', 'utf-16'):
            with self.subTest(name):
                self.assertEqual(parse_xml((text % name).encode(name)).findtext('x'), '\u00e9t\u00e9 & \u00e9')

    def test_the_tree_is_the_same_as_the_standard_one(self):
        docs = [seed for _, _, seed in lan_parsers.TARGETS.values() if seed.lstrip().startswith(b'<')]
        docs.append(b'<a:r xmlns:a="urn:a" xmlns="urn:b" a:k="1" k="2"><!-- c --><x>1<y/>2</x>3<![CDATA[<z>]]><?p i?>4</a:r>')
        self.assertGreaterEqual(len(docs), 4)
        for raw in docs:
            with self.subTest(raw[:40]):
                self.assertEqual(ET.tostring(parse_xml(raw)), ET.tostring(ET.fromstring(raw)))


class DiscoveryBind(unittest.TestCase):
    def test_discovery_listens_on_one_approved_interface(self):
        for module, browse in ((mdns, lambda: mdns.discover(timeout=0.2)), (ssdp, lambda: ssdp.discover(0.5, describe=False))):
            with self.subTest(module.__name__), mock.patch.object(mdns, 'lan_interface_ip', return_value='192.168.1.20'), \
                    mock.patch.object(module.socket, 'socket') as factory:
                factory.return_value.recvfrom.side_effect = socket.timeout
                self.assertEqual(browse()['status'], 'OK')
                factory.return_value.bind.assert_called_once_with(('192.168.1.20', 0))

    def test_without_an_approved_interface_nothing_listens(self):
        for status, browse in (('MDNS_UNAVAILABLE', lambda: mdns.discover(timeout=0.2)), ('SSDP_UNAVAILABLE', lambda: ssdp.discover(0.5))):
            with self.subTest(status), mock.patch.object(mdns, 'lan_interface_ip', return_value=None), \
                    mock.patch.object(socket, 'gethostbyname_ex', return_value=('pc', [], ['127.0.1.1', '8.8.8.8'])), \
                    mock.patch.object(socket, 'socket') as factory:
                self.assertEqual(browse()['status'], status)
                factory.return_value.bind.assert_not_called()

    def test_behind_a_vpn_the_local_network_address_is_used(self):
        with mock.patch.object(mdns, 'lan_interface_ip', return_value=None), \
                mock.patch.object(socket, 'gethostbyname_ex', return_value=('pc', [], ['100.64.0.2', '192.168.1.20'])):
            self.assertEqual(mdns.discovery_ip(mdns.default_scope()), '192.168.1.20')

    def test_every_interface_is_refused(self):
        for ip in ('', '0.0.0.0', None, 'x'):
            with self.subTest(ip):
                self.assertRaises(ValueError, mdns.bind_lan, mock.Mock(), ip)


if __name__ == '__main__':
    unittest.main()
