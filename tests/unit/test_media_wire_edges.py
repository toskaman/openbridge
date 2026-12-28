"""Wire emulator edge behaviour: clamping, clock-based positions, playlist wrap-around, long
durations and SOAP argument faults, exercised through the real adapters (and one raw client)."""
import http.client
import importlib.util
import socket
import ssl
import time
import unittest
import urllib.parse

from src.adapters.cast import Cast, CastTransport
from src.adapters.cast_wire_emulator import CastWireEmulator
from src.adapters.dlna import Dlna, DlnaTransport
from src.adapters.dlna_wire_emulator import DlnaWireEmulator
from tests.unit.test_media_discovery_interop import _cast_frame, _payload_of, _recv_exact

HAS_CRYPTOGRAPHY = importlib.util.find_spec('cryptography') is not None
CAST_SKIP = 'needs cryptography>=42 for the CASTV2 wire emulator certificate (CI installs it)'


@unittest.skipUnless(HAS_CRYPTOGRAPHY, CAST_SKIP)
class CastWireEdgeTests(unittest.TestCase):
    def setUp(self):
        self.emu = CastWireEmulator().start()
        self.cast = Cast(CastTransport('127.0.0.1', port=self.emu.port))

    def tearDown(self):
        self.cast.transport.close()
        self.emu.stop()

    def _facts(self):
        return {f['name']: f['value'] for f in self.cast.facts()}

    def test_position_advances_while_playing_and_freezes_on_pause(self):
        before = self._facts()['position_s']
        time.sleep(1.15)
        advanced = self._facts()['position_s']
        self.assertGreater(advanced, before)
        self.cast.command('pause')
        frozen = self._facts()['position_s']
        time.sleep(0.35)
        self.assertEqual(self._facts()['position_s'], frozen)

    def test_next_wraps_around_the_playlist(self):
        self.cast.command('next')
        self.assertEqual(self._facts()['title'], 'Song two')
        self.cast.command('next')
        self.assertEqual(self._facts()['title'], 'Song one')

    def test_raw_set_volume_above_one_is_clamped(self):
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
        ns = 'urn:x-cast:com.google.cast.receiver'
        with socket.create_connection(('127.0.0.1', self.emu.port), timeout=3) as raw:
            with context.wrap_socket(raw, server_hostname='127.0.0.1') as sock:
                sock.sendall(_cast_frame(ns, {'type': 'SET_VOLUME', 'volume': {'level': 1.5, 'muted': False}}))
                sock.sendall(_cast_frame(ns, {'type': 'GET_STATUS', 'requestId': 7}))
                while True:
                    size = int.from_bytes(_recv_exact(sock, 4), 'big')
                    payload = _payload_of(_recv_exact(sock, size))
                    if payload.get('requestId') == 7:
                        break
                self.assertEqual(payload['status']['volume']['level'], 1.0)


class DlnaWireEdgeTests(unittest.TestCase):
    def test_long_duration_round_trips_through_position_info(self):
        emu = DlnaWireEmulator(duration_s=3723.5).start()
        self.addCleanup(emu.stop)
        dlna = Dlna(DlnaTransport(emu.av_control, emu.rc_control))
        facts = {f['name']: f['value'] for f in dlna.facts()}
        self.assertEqual(facts['duration_s'], 3723.5)

    def test_position_advances_while_playing_and_freezes_on_pause(self):
        emu = DlnaWireEmulator(duration_s=600.0).start()
        self.addCleanup(emu.stop)
        dlna = Dlna(DlnaTransport(emu.av_control, emu.rc_control))
        before = {f['name']: f['value'] for f in dlna.facts()}['position_s']
        time.sleep(0.35)
        advanced = {f['name']: f['value'] for f in dlna.facts()}['position_s']
        self.assertGreater(advanced, before)
        dlna.command('pause')
        frozen = {f['name']: f['value'] for f in dlna.facts()}['position_s']
        time.sleep(0.3)
        self.assertEqual({f['name']: f['value'] for f in dlna.facts()}['position_s'], frozen)

    def test_out_of_range_set_volume_is_a_soap_fault(self):
        emu = DlnaWireEmulator().start()
        self.addCleanup(emu.stop)
        path = urllib.parse.urlsplit(emu.rc_control).path
        body = ('<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/">'
                '<s:Body><u:SetVolume xmlns:u="urn:schemas-upnp-org:service:RenderingControl:1">'
                '<InstanceID>0</InstanceID><Channel>Master</Channel><DesiredVolume>150</DesiredVolume>'
                '</u:SetVolume></s:Body></s:Envelope>').encode()
        conn = http.client.HTTPConnection('127.0.0.1', emu.port, timeout=3)
        try:
            conn.request('POST', path, body=body,
                         headers={'Content-Type': 'text/xml',
                                  'SOAPACTION': '"urn:schemas-upnp-org:service:RenderingControl:1#SetVolume"'})
            resp = conn.getresponse()
            raw = resp.read()
            self.assertEqual(resp.status, 500)
            self.assertIn(b'<errorCode>402</errorCode>', raw)
        finally:
            conn.close()
        self.assertEqual(emu.volume, 30)


if __name__ == '__main__':
    unittest.main()
