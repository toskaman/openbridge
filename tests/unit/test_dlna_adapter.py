"""DLNA adapter: SOAP bounds, exact read-back/Undo and fail-closed refusals (emulator only, no network)."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from src.adapters.dlna import (AV_SERVICE, COMMANDS, Dlna, DlnaBlocked, DlnaError, DlnaTransport,
                               MAX_BODY, _seconds, _title, parse_soap_response, soap_envelope)
from src.adapters.dlna_emulator import DlnaEmulator

AV_URL = 'http://192.168.1.20:9197/upnp/control/AVTransport1'
RC_URL = 'http://192.168.1.20:9197/upnp/control/RenderingControl1'
INFO = (b'<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/">'
        b'<s:Body><u:GetTransportInfoResponse xmlns:u="urn:schemas-upnp-org:service:AVTransport:1">'
        b'<CurrentTransportState>PLAYING</CurrentTransportState>'
        b'</u:GetTransportInfoResponse></s:Body></s:Envelope>')


class SerializerTests(unittest.TestCase):
    def test_envelope_escapes_values(self):
        raw = soap_envelope(AV_SERVICE, 'Play', {'InstanceID': '0', 'Speed': '1<&>"'})
        self.assertIn(b'<InstanceID>0</InstanceID>', raw)
        self.assertIn(b'<Speed>1&lt;&amp;&gt;&quot;</Speed>', raw)
        self.assertIn(b'<u:Play xmlns:u="urn:schemas-upnp-org:service:AVTransport:1">', raw)

    def test_envelope_rejects_bad_names_and_size(self):
        for service, action, args in (('not-a-urn', 'Play', {}), (AV_SERVICE, 'P</u:Play>', {}),
                                      (AV_SERVICE, 'Play', {'bad name': 'x'}),
                                      (AV_SERVICE, 'Play', {'a%d' % i: 'y' for i in range(17)})):
            with self.subTest(action=action), self.assertRaises(DlnaBlocked):
                soap_envelope(service, action, args)

    def test_parse_response(self):
        out = parse_soap_response(INFO)
        self.assertEqual(out['CurrentTransportState'], 'PLAYING')

    def test_parse_refuses_dtd_oversize_and_garbage(self):
        for raw in (b'<!DOCTYPE x [<!ENTITY e SYSTEM "file:///etc/passwd">]><x/>',
                    b'<x/>' * (MAX_BODY // 4 + 1),
                    b'not xml at all', b''):
            with self.subTest(size=len(raw)), self.assertRaises(DlnaError):
                parse_soap_response(raw)

    def test_parse_upnp_fault(self):
        fault = (b'<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body><s:Fault>'
                 b'<errorCode>701</errorCode><errorDescription>Transition not available</errorDescription>'
                 b'</s:Fault></s:Body></s:Envelope>')
        with self.assertRaises(DlnaError) as caught:
            parse_soap_response(fault)
        self.assertIn('701', str(caught.exception))

    def test_duration_and_title(self):
        self.assertEqual(_seconds('00:03:00'), 180.0)
        self.assertEqual(_seconds('1:02:03.500'), 3723.5)
        self.assertIsNone(_seconds('--:--:--'))
        meta = ('<DIDL-Lite><item><dc:title>A &amp; B</dc:title></item></DIDL-Lite>')
        self.assertEqual(_title(meta), 'A & B')
        self.assertIsNone(_title(None))


class TransportTests(unittest.TestCase):
    def test_non_local_or_credentialed_urls_are_refused(self):
        for url in ('http://8.8.8.8/ctl', 'https://192.168.1.20/ctl', 'http://user:pw@192.168.1.20/ctl',
                    'http://0.0.0.0/ctl', 'file:///etc/passwd'):
            with self.subTest(url=url), self.assertRaises(DlnaBlocked):
                DlnaTransport(url)

    def test_fake_send_uses_the_exact_soapaction_and_sends_nothing_for_a_refusal(self):
        calls = []

        def send(url, body, headers, timeout):
            calls.append((url, headers['SOAPACTION'], body))
            return 200, INFO

        t = DlnaTransport(AV_URL, send=send)
        t.read()
        self.assertEqual(calls[0][0], AV_URL)
        self.assertEqual(calls[0][1], '"%s#GetTransportInfo"' % AV_SERVICE)
        before = len(calls)
        with self.assertRaises(DlnaBlocked):
            t.command('reboot')
        self.assertEqual(len(calls), before)

    def test_write_refused_before_send_without_renderer(self):
        calls = []

        def send(url, body, headers, timeout):
            calls.append(url)
            return 200, INFO

        t = DlnaTransport(AV_URL, send=send)
        with self.assertRaises(DlnaBlocked):
            t.write('volume', 20)
        self.assertEqual(calls, [])


class AdapterTests(unittest.TestCase):
    def setUp(self):
        self.emu = DlnaEmulator()
        self.adapter = Dlna(self.emu, settle_s=0.3, poll_interval=0.01)

    def test_facts(self):
        facts = {f['name']: (f['value'], f['unit']) for f in self.adapter.facts()}
        self.assertEqual(facts['player_state'], ('PLAYING', ''))
        self.assertEqual(facts['volume'], (30, '%'))
        self.assertEqual(facts['muted'], ('off', ''))
        self.assertEqual(facts['title'], ('Emulated track', ''))
        self.assertEqual(facts['duration_s'], (180.0, 's'))

    def test_set_volume_verified_and_exact_undo(self):
        r = self.adapter.set_reversible('volume', 55)
        self.assertEqual((r['before'], r['after'], r['verified'], r['reversible']), (30, 55, True, True))
        self.assertEqual(self.emu.state['volume'], 55)
        u = self.adapter.undo('volume')
        self.assertEqual((u['restored'], u['exact']), (30, True))
        self.assertEqual(self.emu.state['volume'], 30)

    def test_undo_without_pending_raises(self):
        with self.assertRaises(DlnaBlocked):
            self.adapter.undo()

    def test_pending_undo_blocks_a_second_change(self):
        self.adapter.set_reversible('volume', 55)
        with self.assertRaises(DlnaBlocked):
            self.adapter.set_reversible('volume', 60)

    def test_dropped_write_is_not_verified_and_records_no_undo(self):
        self.emu.drop_writes = True
        r = self.adapter.set_reversible('volume', 55)
        self.assertFalse(r['verified'])
        self.assertEqual(r['after'], 30)
        with self.assertRaises(DlnaBlocked):
            self.adapter.undo()

    def test_slow_renderer_settles_before_readback(self):
        self.emu.defer_reads = 2
        r = self.adapter.set_reversible('volume', 55)
        self.assertTrue(r['verified'])
        self.assertEqual(r['after'], 55)

    def test_mute_and_undo(self):
        r = self.adapter.set_reversible('mute', 'on')
        self.assertEqual((r['before'], r['after'], r['verified']), ('off', 'on', True))
        u = self.adapter.undo()
        self.assertEqual((u['setting'], u['restored'], u['exact']), ('mute', 'off', True))

    def test_load_sets_the_track_and_plays(self):
        r = self.adapter.command('load', 'https://cdn.example.net/clips/breaking-news.mp4')
        self.assertIsNone(r['verified'])
        self.assertEqual(self.emu.state['title'], 'breaking-news')
        self.assertEqual(self.emu.state['player_state'], 'PLAYING')
        self.assertIn(('command', 'load', 'https://cdn.example.net/clips/breaking-news.mp4'), self.emu.history)

    def test_load_refuses_bad_urls(self):
        for bad in ('file:///etc/passwd', 'ftp://x/y.mp3', '', None):
            with self.subTest(url=bad), self.assertRaises(DlnaBlocked):
                self.adapter.command('load', bad)

    def test_transport_commands_are_executed_never_verified(self):
        for name in COMMANDS:
            with self.subTest(command=name):
                r = self.adapter.command(name)
                self.assertIsNone(r['verified'])
                self.assertFalse(r['reversible'])
        self.assertIn(('command', 'play', None), self.emu.history)
        with self.assertRaises(DlnaBlocked):
            self.adapter.command('reboot')

    def test_renderer_without_rendering_control(self):
        self.emu.no_renderer = True
        with self.assertRaises(DlnaBlocked):
            self.adapter.set_reversible('volume', 20)
        names = {f['name'] for f in self.adapter.facts()}
        self.assertNotIn('volume', names)
        self.assertNotIn('muted', names)

    def test_empty_transport_raises(self):
        self.emu.no_media = True
        with self.assertRaises(DlnaError):
            self.adapter.command('play')

    def test_bad_volume_values(self):
        for bad in (-1, 101, True, 'loud', None):
            with self.subTest(value=bad), self.assertRaises(DlnaBlocked):
                self.adapter.set_reversible('volume', bad)


if __name__ == '__main__':
    unittest.main()
