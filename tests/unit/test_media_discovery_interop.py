"""Media discovery interop: bytes on the wire -> parsers -> ingest -> primitives -> emulators.

Cast: a hand-built mDNS response packet (PTR/SRV/TXT/A for _googlecast._tcp) is parsed by
src.fabric.mdns, assembled into a service instance, attached by cast_ingest, then driven through
the Executor against the TLS CASTV2 wire emulator. DLNA: a hand-built SSDP reply delivered through
a fake socket makes ssdp.discover fetch the emulator's real description over HTTP; attach_dlna then
wires the Executor to the SOAP wire emulator. Raw-client checks at the end speak CASTV2 framing and
SOAP envelopes written inside this test file, against both emulators, with no adapter code involved.
"""
import http.client
import importlib.util
import ipaddress
import json
import socket
import ssl
import struct
import tempfile
import threading
import unittest
import urllib.parse
from types import SimpleNamespace

from src.adapters.cast_wire_emulator import CastWireEmulator
from src.adapters.dlna import Dlna, DlnaTransport
from src.adapters.dlna_wire_emulator import DlnaWireEmulator
from src.fabric import cast_ingest, dlna_ingest, mdns, ssdp
from src.fabric.contracts import Identifier
from src.fabric.registry import Registry
from src.fabric.session import SessionJournal
from src.runtime.primitives import Executor

HAS_CRYPTOGRAPHY = importlib.util.find_spec('cryptography') is not None
CAST_SKIP = 'needs cryptography>=42 for the CASTV2 wire emulator certificate (CI installs it)'
INSTANCE = 'Wire TV._googlecast._tcp.local'
TARGET = 'wiretv.local'


def _dns_name(dotted):
    out = bytearray()
    for label in dotted.split('.'):
        raw = label.encode('utf-8')
        out.append(len(raw))
        out += raw
    out.append(0)
    return bytes(out)


def _rr(name, rtype, rdata, ttl=120):
    return _dns_name(name) + struct.pack('!HHIH', rtype, 0x8001, ttl, len(rdata)) + rdata


def _cast_mdns_packet(port):
    txt = b''.join(bytes([len(s)]) + s.encode() for s in ('id=wire-cast-1', 'md=Chromecast', 'vn=1'))
    srv = struct.pack('!HHH', 0, 0, port) + _dns_name(TARGET)
    records = (_rr('_googlecast._tcp.local', 12, _dns_name(INSTANCE))
               + _rr(INSTANCE, 33, srv)
               + _rr(INSTANCE, 16, txt)
               + _rr(TARGET, 1, socket.inet_aton('127.0.0.1')))
    return struct.pack('!HHHHHH', 0, 0x8400, 0, 4, 0, 0) + records


def _executor(reg):
    ctx = SimpleNamespace(fabric_registry=reg, fabric_salt=b's',
                          session_journal=SessionJournal(tempfile.mkdtemp() + '/s.json'),
                          fabric_lock=threading.Lock(),
                          fabric_adapters=lambda providers=None: {},
                          fabric_snapshot=reg.snapshot())
    return Executor(ctx)


@unittest.skipUnless(HAS_CRYPTOGRAPHY, CAST_SKIP)
class CastDiscoveryInteropTests(unittest.TestCase):
    def test_mdns_bytes_to_verified_volume_over_tls(self):
        emu = CastWireEmulator().start()
        self.addCleanup(emu.stop)
        instances = mdns.assemble(mdns.parse_packet(_cast_mdns_packet(emu.port)))
        cast_insts = [i for i in instances if i['service'] == '_googlecast._tcp']
        self.assertEqual(len(cast_insts), 1)
        inst = cast_insts[0]
        self.assertEqual(inst['port'], emu.port)
        self.assertEqual(inst['addresses'], ['127.0.0.1'])
        self.assertEqual(inst['txt'].get('id'), 'wire-cast-1')

        reg = Registry()
        key = reg.upsert([Identifier('cast_id', 'wire-cast-1', True)], category='media', label='Wire TV')
        self.assertTrue(cast_ingest.attach_cast(reg, key, inst))
        self.assertEqual(reg.devices[key]['cast'], {'host': '127.0.0.1', 'port': emu.port})

        ex = _executor(reg)
        r = ex.execute('media_set', key, {'setting': 'volume', 'value': 55}, consent=True)
        self.assertEqual((r['state'], r['before'], r['after'], r['verified']), ('VERIFIED', 40, 55, True))
        u = ex.execute('media_undo', key, {}, consent=True)
        self.assertEqual((u['state'], u['after']), ('REVERTED', 40))
        r = ex.execute('media_command', key, {'action': 'load', 'url': 'https://cdn.example.net/discovered.mp4'},
                       consent=True)
        self.assertEqual(r['state'], 'EXECUTED_UNVERIFIED')
        facts = ex.execute('read_facts', key, {}, consent=True)
        self.assertIn('discovered', json.dumps(facts['result']))


class _FakeSSDPSocket:
    def __init__(self, reply):
        self.reply = reply
        self.calls = 0
        self.sent = []

    def setsockopt(self, *args):
        pass

    def bind(self, *args):
        pass

    def sendto(self, data, addr):
        self.sent.append(data)
        return len(data)

    def settimeout(self, *args):
        pass

    def recvfrom(self, size):
        self.calls += 1
        if self.calls == 1:
            return self.reply, ('127.0.0.1', 1900)
        raise socket.timeout()

    def close(self):
        pass


class DlnaDiscoveryInteropTests(unittest.TestCase):
    def test_ssdp_reply_to_verified_volume_over_http(self):
        emu = DlnaWireEmulator().start()
        self.addCleanup(emu.stop)
        reply = ('HTTP/1.1 200 OK\r\n'
                 'LOCATION: %s\r\n'
                 'ST: urn:schemas-upnp-org:device:MediaRenderer:1\r\n'
                 'USN: uuid:00000000-0000-0000-0000-00000000c0de::urn:schemas-upnp-org:device:MediaRenderer:1\r\n'
                 'SERVER: WireEmulator/1.0 UPnP/1.0\r\n\r\n' % emu.location).encode()
        fake = _FakeSSDPSocket(reply)
        scope = [ipaddress.ip_network('127.0.0.0/8')]
        found = ssdp.discover(timeout=0.5, scope=scope, sock_factory=lambda: fake)
        self.assertEqual(found['status'], 'OK')
        self.assertTrue(fake.sent and b'M-SEARCH' in fake.sent[0])
        self.assertEqual(len(found['devices']), 1)
        device = found['devices'][0]
        self.assertIsNotNone(device['description'])
        self.assertEqual(device['description']['friendly_name'], 'Emulated MediaRenderer')

        reg = Registry()
        key = reg.upsert([Identifier('upnp_udn', device['description']['udn'], True)],
                         category='media', label='Wire renderer')
        self.assertTrue(dlna_ingest.attach_dlna(reg, key, device['description'], device['location']))
        self.assertEqual(reg.devices[key]['dlna']['av_control'], emu.av_control)

        ex = _executor(reg)
        r = ex.execute('media_set', key, {'setting': 'volume', 'value': 70}, consent=True)
        self.assertEqual((r['state'], r['before'], r['after']), ('VERIFIED', 30, 70))
        u = ex.execute('media_undo', key, {}, consent=True)
        self.assertEqual((u['state'], u['after']), ('REVERTED', 30))


def _enc_varint(value):
    out = bytearray()
    while True:
        part, value = value & 0x7f, value >> 7
        out.append(part | 0x80 if value else part)
        if not value:
            return bytes(out)


def _enc_str(field, text):
    raw = text.encode()
    return _enc_varint((field << 3) | 2) + _enc_varint(len(raw)) + raw


def _cast_frame(namespace, payload):
    body = (_enc_varint(8) + _enc_varint(0) + _enc_str(2, 'raw-client') + _enc_str(3, 'receiver-0')
            + _enc_str(4, namespace) + _enc_varint(40) + _enc_varint(0) + _enc_str(6, json.dumps(payload)))
    return len(body).to_bytes(4, 'big') + body


def _recv_exact(sock, size):
    buf = bytearray()
    while len(buf) < size:
        chunk = sock.recv(size - len(buf))
        if not chunk:
            raise AssertionError('peer closed the connection')
        buf += chunk
    return bytes(buf)


def _payload_of(frame_body):
    pos = 0
    while pos < len(frame_body):
        tag, shift = 0, 0
        while True:
            byte = frame_body[pos]
            pos += 1
            tag |= (byte & 0x7f) << shift
            shift += 7
            if not byte & 0x80:
                break
        field, wire = tag >> 3, tag & 7
        if wire == 0:
            while frame_body[pos] & 0x80:
                pos += 1
            pos += 1
        elif wire == 2:
            size, shift = 0, 0
            while True:
                byte = frame_body[pos]
                pos += 1
                size |= (byte & 0x7f) << shift
                shift += 7
                if not byte & 0x80:
                    break
            raw = frame_body[pos:pos + size]
            pos += size
            if field == 6:
                return json.loads(raw.decode())
        elif wire == 1:
            pos += 8
        elif wire == 5:
            pos += 4
        else:
            raise AssertionError('unknown wire type %d' % wire)
    raise AssertionError('no payload field in frame')


@unittest.skipUnless(HAS_CRYPTOGRAPHY, CAST_SKIP)
class RawCastClientInteropTests(unittest.TestCase):
    """A third CASTV2 client, written in this file, against the emulator: no adapter code involved."""

    def test_hand_rolled_client_reads_and_sets_volume(self):
        emu = CastWireEmulator().start()
        self.addCleanup(emu.stop)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.check_hostname = False
        # codeql[py/insecure-protocol] Test client against the loopback wire emulator's
        # throwaway self-signed certificate; never used outside tests.
        context.verify_mode = ssl.CERT_NONE
        ns = 'urn:x-cast:com.google.cast.receiver'
        with socket.create_connection(('127.0.0.1', emu.port), timeout=3) as raw:
            with context.wrap_socket(raw, server_hostname='127.0.0.1') as sock:
                sock.sendall(_cast_frame('urn:x-cast:com.google.cast.tp.connection', {'type': 'CONNECT'}))
                sock.sendall(_cast_frame(ns, {'type': 'GET_STATUS', 'requestId': 41}))
                size = int.from_bytes(_recv_exact(sock, 4), 'big')
                payload = _payload_of(_recv_exact(sock, size))
                self.assertEqual(payload['type'], 'RECEIVER_STATUS')
                self.assertEqual(payload['requestId'], 41)
                self.assertEqual(payload['status']['volume']['level'], 0.4)
                self.assertEqual(payload['status']['applications'][0]['appId'], 'CC1AD845')
                sock.sendall(_cast_frame(ns, {'type': 'SET_VOLUME', 'volume': {'level': 0.55, 'muted': False}}))
                sock.sendall(_cast_frame(ns, {'type': 'GET_STATUS', 'requestId': 42}))
                while True:
                    size = int.from_bytes(_recv_exact(sock, 4), 'big')
                    payload = _payload_of(_recv_exact(sock, size))
                    if payload.get('requestId') == 42:
                        break
                self.assertEqual(payload['status']['volume']['level'], 0.55)


class RawDlnaClientInteropTests(unittest.TestCase):
    """Hand-written SOAP with a foreign prefix against the emulator, then read back via the adapter."""

    def _post(self, emu, path, action, inner):
        body = ('<?xml version="1.0"?>\n<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/" '
                'xmlns:u="urn:schemas-upnp-org:service:AVTransport:1">\n  <soapenv:Body>\n'
                '    <u:%s>\n%s\n    </u:%s>\n  </soapenv:Body>\n</soapenv:Envelope>'
                % (action, inner, action)).encode()
        conn = http.client.HTTPConnection('127.0.0.1', emu.port, timeout=3)
        try:
            conn.request('POST', path, body=body,
                         headers={'Content-Type': 'text/xml', 'SOAPACTION': '"urn:schemas-upnp-org:service:AVTransport:1#%s"' % action})
            resp = conn.getresponse()
            return resp.status, resp.read()
        finally:
            conn.close()

    def test_hand_written_soap_loads_and_plays(self):
        emu = DlnaWireEmulator().start()
        self.addCleanup(emu.stop)
        path = urllib.parse.urlsplit(emu.av_control).path
        status, _ = self._post(emu, path, 'SetAVTransportURI',
                               '<InstanceID>0</InstanceID><CurrentURI>https://cdn.example.net/raw-clip.mp4</CurrentURI>'
                               '<CurrentURIMetaData></CurrentURIMetaData>')
        self.assertEqual(status, 200)
        status, raw = self._post(emu, path, 'Play', '<InstanceID>0</InstanceID><Speed>1</Speed>')
        self.assertEqual(status, 200)
        self.assertIn(b'PlayResponse', raw)
        dlna = Dlna(DlnaTransport(emu.av_control, emu.rc_control))
        facts = {f['name']: f['value'] for f in dlna.facts()}
        self.assertEqual((facts['title'], facts['player_state']), ('raw-clip', 'PLAYING'))
        status, _ = self._post(emu, '/no-such-control', 'Play', '<InstanceID>0</InstanceID>')
        self.assertEqual(status, 404)


if __name__ == '__main__':
    unittest.main()
