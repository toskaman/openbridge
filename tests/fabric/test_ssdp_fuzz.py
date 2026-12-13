import random
import socket
import unittest

from src.fabric import ssdp

REPLY = (b'HTTP/1.1 200 OK\r\nLOCATION: http://192.168.1.24:49152/desc.xml\r\n'
         b'SERVER: Linux UPnP/1.0\r\nST: urn:schemas-upnp-org:device:MediaRenderer:1\r\n'
         b'USN: uuid:abc-123::urn:schemas-upnp-org:device:MediaRenderer:1\r\n\r\n')
NS = 'urn:schemas-upnp-org:device-1-0'
DESCRIPTION = (
    f'<root xmlns="{NS}"><device><friendlyName>TV</friendlyName><manufacturer>LG</manufacturer>'
    f'<modelName>webOS</modelName><deviceType>urn:Device:1</deviceType><UDN>uuid:x</UDN>'
    f'<serviceList><service><serviceType>urn:Svc:1</serviceType>'
    f'<controlURL>/ctl</controlURL></service></serviceList></device></root>').encode()


def mutate(rng, data, rounds=8):
    buf = bytearray(data)
    for _ in range(rng.randrange(1, rounds + 1)):
        op = rng.randrange(5)
        if op == 0 and buf:
            buf[rng.randrange(len(buf))] = rng.randrange(256)
        elif op == 1 and buf:
            del buf[rng.randrange(len(buf))]
        elif op == 2:
            pos = rng.randrange(len(buf) + 1)
            buf[pos:pos] = bytes([rng.randrange(256)])
        elif op == 3 and buf:
            buf = buf[:rng.randrange(len(buf) + 1)]
        else:
            pos = rng.randrange(len(buf) + 1)
            buf[pos:pos] = rng.choice([b'\r\n', b':', b'\x00', b'<!DOCTYPE x>', b'HTTP/1.1 200'])
    return bytes(buf)


class Sock:
    def __init__(self, packets):
        self.p = list(packets)

    def setsockopt(self, *a):
        pass

    def bind(self, a):
        pass

    def sendto(self, d, g):
        pass

    def settimeout(self, t):
        pass

    def recvfrom(self, n):
        if not self.p:
            raise socket.timeout()
        return self.p.pop(0), ('192.168.1.24', 1900)

    def close(self):
        pass


class SsdpFuzzTests(unittest.TestCase):
    def test_parse_reply_only_ever_raises_value_error(self):
        rng = random.Random(20261213)
        for i in range(300):
            try:
                headers = ssdp.parse_reply(mutate(rng, REPLY))
            except ValueError:
                continue
            except Exception as exc:
                self.fail(f'iteration {i}: parse_reply raised {exc!r}')
            self.assertIn('usn', headers)
            self.assertIn('location', headers)
            self.assertLessEqual(len(headers), 30)
            self.assertTrue(all(len(v) <= 300 for v in headers.values()))

    def test_parse_description_never_raises_and_stays_bounded(self):
        rng = random.Random(20261214)
        deep = (b'<root xmlns="urn:schemas-upnp-org:device-1-0"><device>' + b'<x>' * 3000 + b'</x>' * 3000)
        samples = [deep] + [mutate(rng, DESCRIPTION) for _ in range(300)]
        for i, raw in enumerate(samples):
            try:
                out = ssdp.parse_description(raw)
            except Exception as exc:
                self.fail(f'iteration {i}: parse_description raised {exc!r}')
            if out is None:
                continue
            self.assertLessEqual(len(out['services']), ssdp.MAX_SERVICES)
            self.assertLessEqual(len(out['friendly_name']), 80)
            for svc in out['services']:
                self.assertLessEqual(len(svc['service_type']), ssdp.SERVICE_FIELD_MAX)
                self.assertLessEqual(len(svc['control_url']), ssdp.SERVICE_FIELD_MAX)

    def test_fetch_description_mutated_locations_never_raise(self):
        scope = ssdp.default_scope()
        locations = ['http://[::1', 'http://exa mple.com/x', '', ':::', 'http://8.8.8.8:99999/x',
                     'ftp://192.168.1.1/x', 'http://' + 'a' * 300 + '.com/x', '\x00http://x/y',
                     'http://8.8.8.8/x.xml', 'https://192.168.1.2/x.xml', 'http://[v1.fe80]/x', 'http://192.168.1.1:99999/x.xml']
        for loc in locations:
            try:
                result = ssdp.fetch_description(loc, scope)
            except Exception as exc:
                self.fail(f'fetch_description({loc!r}) raised {exc!r}')
            self.assertIsNone(result, loc)

    def test_discover_survives_mutated_packets(self):
        rng = random.Random(20261215)
        packets = [mutate(rng, REPLY) for _ in range(40)]
        out = ssdp.discover(0.5, sock_factory=lambda: Sock(packets), fetch=lambda loc, sc: None)
        self.assertEqual(out['status'], 'OK')
        for dev in out['devices']:
            self.assertIsInstance(dev['uuid'], str)
            self.assertIsInstance(dev['location'], str)
