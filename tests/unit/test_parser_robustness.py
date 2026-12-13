"""Discovery parsers fail closed: malformed wire bytes raise ValueError (packets/replies) or
return None (descriptions), never an unhandled exception or a half-parsed result."""
import ipaddress
import socket
import struct
import unittest

from src.fabric import mdns, ssdp

VALID_REPLY = (b'HTTP/1.1 200 OK\r\n'
               b'LOCATION: http://192.168.1.20:8200/desc.xml\r\n'
               b'ST: urn:schemas-upnp-org:device:MediaRenderer:1\r\n'
               b'USN: uuid:abc::urn:schemas-upnp-org:device:MediaRenderer:1\r\n'
               b'SERVER: Test/1.0 UPnP/1.0\r\n\r\n')

MINIMAL_DESCRIPTION = (b'<?xml version="1.0"?>'
                       b'<root xmlns="urn:schemas-upnp-org:device-1-0"><device>'
                       b'<deviceType>urn:schemas-upnp-org:device:MediaRenderer:1</deviceType>'
                       b'<friendlyName>Test TV</friendlyName><UDN>uuid:test-1</UDN>'
                       b'<serviceList><service>'
                       b'<serviceType>urn:schemas-upnp-org:service:AVTransport:1</serviceType>'
                       b'<controlURL>/upnp/control/AVTransport1</controlURL>'
                       b'</service></serviceList></device></root>')


class SsdpReplyTests(unittest.TestCase):
    def test_valid_reply_parses(self):
        headers = ssdp.parse_reply(VALID_REPLY)
        self.assertEqual(headers['location'], 'http://192.168.1.20:8200/desc.xml')
        self.assertIn('uuid:abc', headers['usn'])

    def test_garbage_and_incomplete_replies_raise_value_error(self):
        cases = (b'', b'not http at all', b'HTTP/1.1 404 Not Found\r\n\r\n',
                 b'HTTP/1.1 200 OK\r\nLOCATION: http://192.168.1.20/x\r\n\r\n',
                 b'HTTP/1.1 200 OK\r\nUSN: uuid:abc\r\n\r\n',
                 b'\xff\xfe\x00binary\x00junk')
        for data in cases:
            with self.subTest(data=data[:24]):
                with self.assertRaises(ValueError):
                    ssdp.parse_reply(data)


class SsdpDescriptionTests(unittest.TestCase):
    def test_valid_description_parses(self):
        description = ssdp.parse_description(MINIMAL_DESCRIPTION)
        self.assertIsNotNone(description)
        self.assertEqual(description['friendly_name'], 'Test TV')
        self.assertEqual(description['services'][0]['control_url'], '/upnp/control/AVTransport1')

    def test_malformed_bodies_return_none_not_an_exception(self):
        cases = (b'not xml at all', b'<root><unclosed>', b'',
                 b'<!DOCTYPE x [<!ENTITY e "x">]><root/>',
                 b'<root><!ENTITY e "x"></root>',
                 b'<?xml version="1.0"?><root xmlns="urn:schemas-upnp-org:device-1-0"></root>',
                 b'x' * 70000, None, 'a string is not bytes')
        for raw in cases:
            with self.subTest(raw=str(raw)[:30]):
                self.assertIsNone(ssdp.parse_description(raw))


class MdnsPacketTests(unittest.TestCase):
    def test_short_and_truncated_packets_raise_value_error(self):
        cases = (b'', b'\x00\x01', struct.pack('!HHHHHH', 0, 0x8400, 0, 1, 0, 0),
                 struct.pack('!HHHHHH', 0, 0x8400, 0, 1, 0, 0) + b'\x03abc\x00\x00')
        for data in cases:
            with self.subTest(size=len(data)):
                with self.assertRaises(ValueError):
                    mdns.parse_packet(data)

    def test_too_many_records_and_pointer_loop_raise_value_error(self):
        self.assertRaises(ValueError, mdns.parse_packet,
                          struct.pack('!HHHHHH', 0, 0x8400, 0, 301, 0, 0))
        loop = (struct.pack('!HHHHHH', 0, 0x8400, 0, 1, 0, 0) + b'\xc0\x0c'
                + struct.pack('!HHIH', 1, 0x8001, 120, 4) + b'\x7f\x00\x00\x01')
        with self.assertRaises(ValueError):
            mdns.parse_packet(loop)

    def test_valid_packet_still_parses(self):
        from tests.unit.test_media_discovery_interop import _cast_mdns_packet
        records = mdns.parse_packet(_cast_mdns_packet(8009))
        self.assertEqual(len(records), 4)


class _FakeSocketQueue:
    """SSDP socket stub: hands out queued replies, then times out like a quiet network."""

    def __init__(self, replies):
        self.replies = list(replies)

    def setsockopt(self, *args):
        pass

    def bind(self, *args):
        pass

    def sendto(self, data, addr):
        return len(data)

    def settimeout(self, *args):
        pass

    def recvfrom(self, size):
        if self.replies:
            return self.replies.pop(0)
        raise socket.timeout()

    def close(self):
        pass


def _reply(location, usn):
    return ('HTTP/1.1 200 OK\r\nLOCATION: %s\r\n'
            'ST: urn:schemas-upnp-org:device:MediaRenderer:1\r\nUSN: %s\r\n\r\n'
            % (location, usn)).encode()


class SsdpDiscoverTests(unittest.TestCase):
    SCOPE = [ipaddress.ip_network('127.0.0.0/8')]

    def test_duplicate_usn_replies_collapse_to_one_device(self):
        one = (_reply('http://127.0.0.1:1901/desc.xml', 'uuid:one'), ('127.0.0.1', 1900))
        two = (_reply('http://127.0.0.1:1902/desc.xml', 'uuid:two'), ('127.0.0.1', 1900))
        fake = _FakeSocketQueue([one, one, two])
        found = ssdp.discover(timeout=0.5, scope=self.SCOPE, sock_factory=lambda: fake, describe=False)
        self.assertEqual(found['status'], 'OK')
        self.assertEqual(sorted(d['location'] for d in found['devices']),
                         ['http://127.0.0.1:1901/desc.xml', 'http://127.0.0.1:1902/desc.xml'])

    def test_out_of_scope_source_is_ignored(self):
        reply = (_reply('http://127.0.0.1:1901/desc.xml', 'uuid:one'), ('8.8.8.8', 1900))
        fake = _FakeSocketQueue([reply])
        found = ssdp.discover(timeout=0.5, scope=self.SCOPE, sock_factory=lambda: fake, describe=False)
        self.assertEqual(found['devices'], [])


class MdnsAssembleEdgeTests(unittest.TestCase):
    def test_instance_without_an_a_record_has_no_endpoint(self):
        from src.fabric.cast_ingest import cast_endpoint
        from tests.unit.test_media_discovery_interop import INSTANCE, TARGET, _dns_name, _rr
        txt = b''.join(bytes([len(s)]) + s.encode() for s in ('id=wire-cast-1', 'md=Chromecast'))
        srv = struct.pack('!HHH', 0, 0, 8009) + _dns_name(TARGET)
        packet = (struct.pack('!HHHHHH', 0, 0x8400, 0, 3, 0, 0)
                  + _rr('_googlecast._tcp.local', 12, _dns_name(INSTANCE))
                  + _rr(INSTANCE, 33, srv)
                  + _rr(INSTANCE, 16, txt))
        instances = mdns.assemble(mdns.parse_packet(packet))
        cast_insts = [i for i in instances if i['service'] == '_googlecast._tcp']
        self.assertEqual(len(cast_insts), 1)
        self.assertEqual(cast_insts[0]['addresses'], [])
        self.assertIsNone(cast_endpoint(cast_insts[0]))


class DiagnosticsNumberScanTests(unittest.TestCase):
    """CodeQL flags _NUMBER_RE as polynomial-redos; pin its linear behaviour on adversarial text."""

    def test_number_regex_is_linear_on_adversarial_input(self):
        import time

        from src.fabric.diagnostics import _NUMBER_RE
        text = '9' * 20000 + 'a' + '1.' * 5000 + ' 42 ' + 'x' * 20000
        start = time.monotonic()
        hits = _NUMBER_RE.findall(text)
        self.assertLess(time.monotonic() - start, 2.0)
        self.assertIn('42', hits)
        self.assertEqual([h for h in hits if len(h) > 100], [])


if __name__ == '__main__':
    unittest.main()
