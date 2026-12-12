"""Cast and DLNA over the wire: real loopback peers, real transports, no hardware.

Cast: the adapter's TLS CASTV2 transport against CastWireEmulator, whose protobuf codec is written
independently from the adapter's, so agreement on the wire checks both against the protocol shapes.
DLNA: the SOAP transport against DlnaWireEmulator over real HTTP, its description XML through the
real SSDP parser and DLNA ingest. Then the full stack (registry endpoint -> primitives -> transport
-> wire) and media_player entities through a loopback Home Assistant HTTP API. A real device run is
still required before claiming hardware support; nothing here touches a LAN broadcast or a device.
"""
import importlib.util
import json
import socket
import tempfile
import threading
import unittest
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace

from src.adapters.cast import Cast, CastBlocked, CastError, CastTransport
from src.adapters.cast_wire_emulator import CastWireEmulator
from src.adapters.dlna import Dlna, DlnaBlocked, DlnaError, DlnaTransport
from src.adapters.dlna_wire_emulator import DlnaWireEmulator
from src.adapters.home_assistant import HAError, HomeAssistant
from src.fabric import dlna_ingest
from src.fabric.contracts import Capability, Identifier, Link
from src.fabric.registry import Registry
from src.fabric.session import SessionJournal
from src.fabric.ssdp import parse_description
from src.runtime.primitives import Executor

HAS_CRYPTOGRAPHY = importlib.util.find_spec('cryptography') is not None
CAST_SKIP = 'needs cryptography>=42 to mint the wire emulator self-signed certificate (CI installs it)'


def _free_port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


@unittest.skipUnless(HAS_CRYPTOGRAPHY, CAST_SKIP)
class CastWireTests(unittest.TestCase):
    def setUp(self):
        self.emu = CastWireEmulator().start()
        self.cast = Cast(CastTransport('127.0.0.1', port=self.emu.port))

    def tearDown(self):
        self.emu.stop()

    def test_facts_volume_mute_and_exact_undo_over_tls(self):
        facts = {f['name']: f['value'] for f in self.cast.facts()}
        self.assertEqual((facts['volume'], facts['muted'], facts['player_state'], facts['title']),
                         (40, 'off', 'PLAYING', 'Song one'))
        r = self.cast.set_reversible('volume', 55)
        self.assertEqual((r['before'], r['after'], r['verified']), (40, 55, True))
        self.assertEqual(self.cast.undo('volume')['restored'], 40)
        self.assertTrue(self.cast.set_reversible('mute', 'on')['verified'])
        state = {f['name']: f['value'] for f in self.cast.facts()}
        self.assertEqual(state['muted'], 'on')
        self.assertTrue(self.cast.undo('mute')['exact'])
        namespaces = {ns for ns, _ in self.emu.history}
        self.assertIn('urn:x-cast:com.google.cast.receiver', namespaces)

    def test_commands_next_and_load_over_wire(self):
        self.cast.command('pause')
        state = {f['name']: f['value'] for f in self.cast.facts()}
        self.assertEqual(state['player_state'], 'PAUSED')
        self.cast.command('play')
        self.cast.command('next')
        state = {f['name']: f['value'] for f in self.cast.facts()}
        self.assertEqual(state['title'], 'Song two')
        r = self.cast.command('load', 'https://cdn.example.net/clips/breaking-news.mp3')
        self.assertIsNone(r['verified'])
        state = {f['name']: f['value'] for f in self.cast.facts()}
        self.assertEqual((state['title'], state['player_state']), ('breaking-news', 'PLAYING'))
        loads = [p for ns, p in self.emu.history if p.get('type') == 'LOAD']
        self.assertEqual(len(loads), 1)
        self.assertEqual(loads[0]['contentId'], 'https://cdn.example.net/clips/breaking-news.mp3')
        self.assertEqual(loads[0]['contentType'], 'audio/mpeg')

    def test_load_launches_a_session_when_none_runs(self):
        self.emu.stop()
        self.emu = CastWireEmulator(tracks=[]).start()
        self.cast = Cast(CastTransport('127.0.0.1', port=self.emu.port))
        with self.assertRaises(CastError):
            self.cast.command('play')
        self.cast.command('load', 'https://cdn.example.net/movie.mp4')
        types = [p.get('type') for _, p in self.emu.history]
        self.assertLess(types.index('LAUNCH'), types.index('LOAD'))
        state = {f['name']: f['value'] for f in self.cast.facts()}
        self.assertEqual(state['title'], 'movie')

    def test_dropped_write_is_not_verified_over_wire(self):
        self.emu.drop_writes = True
        r = self.cast.set_reversible('volume', 80)
        self.assertFalse(r['verified'])
        self.assertEqual(r['after'], 40)

    def test_no_running_app_refuses_commands(self):
        self.emu.no_app = True
        with self.assertRaises(CastError):
            self.cast.command('play')

    def test_bad_load_urls_are_refused_before_any_frame_is_sent(self):
        before = len(self.emu.history)
        for bad in ('file:///etc/passwd', 'ftp://x/y.mp3', 'https://user:pw@x/y.mp3', '', None, 42):
            with self.subTest(url=bad), self.assertRaises(CastBlocked):
                self.cast.command('load', bad)
        self.assertEqual(len(self.emu.history), before)

    def test_unreachable_device_fails_closed(self):
        cast = Cast(CastTransport('127.0.0.1', port=_free_port(), timeout=1.0))
        with self.assertRaises(CastError):
            cast.facts()


class DlnaWireTests(unittest.TestCase):
    def setUp(self):
        self.emu = DlnaWireEmulator().start()
        self.dlna = Dlna(DlnaTransport(self.emu.av_control, self.emu.rc_control))

    def tearDown(self):
        self.emu.stop()

    def test_description_xml_lands_in_the_real_ingest(self):
        raw = urllib.request.urlopen(self.emu.location, timeout=3).read()
        description = parse_description(raw)
        self.assertIsNotNone(description)
        endpoint = dlna_ingest.dlna_endpoint(description, self.emu.location)
        self.assertEqual(endpoint['av_control'], self.emu.av_control)
        self.assertEqual(endpoint['rc_control'], self.emu.rc_control)

    def test_facts_volume_mute_and_exact_undo_over_http(self):
        facts = {f['name']: f['value'] for f in self.dlna.facts()}
        self.assertEqual((facts['player_state'], facts['volume'], facts['muted'], facts['title']),
                         ('PLAYING', 30, 'off', 'Emulated track'))
        r = self.dlna.set_reversible('volume', 55)
        self.assertEqual((r['before'], r['after'], r['verified']), (30, 55, True))
        self.assertEqual(self.dlna.undo('volume')['restored'], 30)
        self.assertTrue(self.dlna.set_reversible('mute', 'on')['verified'])
        self.assertTrue(self.dlna.undo('mute')['exact'])
        actions = [a for a, _ in self.emu.history]
        self.assertIn('SetVolume', actions)
        self.assertIn('GetTransportInfo', actions)

    def test_pause_then_load_over_http(self):
        self.dlna.command('pause')
        facts = {f['name']: f['value'] for f in self.dlna.facts()}
        self.assertEqual(facts['player_state'], 'PAUSED_PLAYBACK')
        self.dlna.command('load', 'https://cdn.example.net/clips/breaking-news.mp4')
        self.assertEqual(self.emu.uri, 'https://cdn.example.net/clips/breaking-news.mp4')
        facts = {f['name']: f['value'] for f in self.dlna.facts()}
        self.assertEqual((facts['title'], facts['player_state']), ('breaking-news', 'PLAYING'))
        loads = [args for action, args in self.emu.history if action == 'SetAVTransportURI']
        self.assertEqual(loads[-1]['CurrentURI'], 'https://cdn.example.net/clips/breaking-news.mp4')

    def test_renderer_without_rendering_control(self):
        self.emu.no_renderer = True
        endpoint = dlna_ingest.dlna_endpoint(
            parse_description(urllib.request.urlopen(self.emu.location, timeout=3).read()),
            self.emu.location)
        self.assertIsNone(endpoint['rc_control'])
        dlna = Dlna(DlnaTransport(endpoint['av_control'], endpoint['rc_control']))
        names = {f['name'] for f in dlna.facts()}
        self.assertNotIn('volume', names)
        with self.assertRaises(DlnaBlocked):
            dlna.set_reversible('volume', 20)

    def test_no_media_faults_transport_commands(self):
        self.emu.no_media = True
        facts = {f['name']: f['value'] for f in self.dlna.facts()}
        self.assertEqual(facts['player_state'], 'NO_MEDIA_PRESENT')
        with self.assertRaises(DlnaError):
            self.dlna.command('play')

    def test_dropped_write_is_not_verified_over_http(self):
        self.emu.drop_writes = True
        r = self.dlna.set_reversible('volume', 55)
        self.assertFalse(r['verified'])
        self.assertEqual(r['after'], 30)

    def test_slow_renderer_times_out_cleanly(self):
        self.emu.slow_s = 1.5
        dlna = Dlna(DlnaTransport(self.emu.av_control, self.emu.rc_control, timeout=0.5))
        with self.assertRaises(DlnaError):
            dlna.facts()

    def test_doctype_bearing_soap_is_faulted_not_parsed(self):
        import urllib.error
        body = (b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY e "boom">]>'
                b'<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body>'
                b'<u:GetTransportInfo xmlns:u="urn:schemas-upnp-org:service:AVTransport:1">'
                b'<InstanceID>&e;</InstanceID></u:GetTransportInfo></s:Body></s:Envelope>')
        req = urllib.request.Request(self.emu.av_control, data=body, method='POST',
                                     headers={'Content-Type': 'text/xml'})
        with self.assertRaises(urllib.error.HTTPError) as caught:
            urllib.request.urlopen(req, timeout=3)
        self.assertEqual(caught.exception.code, 500)

    def test_bad_load_urls_are_refused_before_any_soap_is_sent(self):
        before = len(self.emu.history)
        for bad in ('file:///etc/passwd', 'ftp://x/y.mp3', 'https://user:pw@x/y.mp3', '', None):
            with self.subTest(url=bad), self.assertRaises(DlnaBlocked):
                self.dlna.command('load', bad)
        self.assertEqual(len(self.emu.history), before)


def _wire_ctx(tmp, backing, endpoint):
    reg = Registry()
    key = reg.upsert([Identifier('cast_id' if backing == 'cast' else 'upnp_udn', 'wire-1', True)],
                     category='media', label='Wire TV')
    reg.devices[key][backing] = endpoint
    reg.link(Link('pc', key, 'LAN', ('observe', 'read', 'control'),
                  'GOOGLE_CAST' if backing == 'cast' else 'DLNA'))
    reg.capability(key, Capability('media_control', 'write', 'IMPLEMENTED_UNVERIFIED',
                                   'GOOGLE_CAST' if backing == 'cast' else 'DLNA', 'wire test'))
    ctx = SimpleNamespace(fabric_registry=reg, fabric_salt=b's',
                          session_journal=SessionJournal(tmp + '/s.json'),
                          fabric_lock=threading.Lock(),
                          fabric_adapters=lambda providers=None: {},
                          fabric_snapshot=reg.snapshot())
    return ctx, key


@unittest.skipUnless(HAS_CRYPTOGRAPHY, CAST_SKIP)
class CastPrimitiveWireStackTests(unittest.TestCase):
    """Discovery-shaped endpoint -> primitives -> real CastTransport -> TLS wire emulator."""

    def test_media_set_command_load_and_undo_through_the_executor(self):
        emu = CastWireEmulator().start()
        self.addCleanup(emu.stop)
        ctx, key = _wire_ctx(tempfile.mkdtemp(), 'cast', {'host': '127.0.0.1', 'port': emu.port})
        ex = Executor(ctx)
        r = ex.execute('media_set', key, {'setting': 'volume', 'value': 55}, consent=True)
        self.assertEqual((r['state'], r['before'], r['after'], r['verified']), ('VERIFIED', 40, 55, True))
        u = ex.execute('media_undo', key, {}, consent=True)
        self.assertEqual((u['state'], u['after']), ('REVERTED', 40))
        r = ex.execute('media_command', key, {'action': 'load', 'url': 'https://cdn.example.net/clip.mp4'},
                       consent=True)
        self.assertEqual(r['state'], 'EXECUTED_UNVERIFIED')
        facts = ex.execute('read_facts', key, {}, consent=True)
        self.assertIn('clip', json.dumps(facts['result']))


class DlnaPrimitiveWireStackTests(unittest.TestCase):
    """Description endpoint -> primitives -> real DlnaTransport -> HTTP wire emulator."""

    def test_media_set_command_load_and_undo_through_the_executor(self):
        emu = DlnaWireEmulator().start()
        self.addCleanup(emu.stop)
        ctx, key = _wire_ctx(tempfile.mkdtemp(), 'dlna',
                             {'location': emu.location, 'av_control': emu.av_control,
                              'rc_control': emu.rc_control})
        ex = Executor(ctx)
        r = ex.execute('media_set', key, {'setting': 'volume', 'value': 70}, consent=True)
        self.assertEqual((r['state'], r['before'], r['after']), ('VERIFIED', 30, 70))
        u = ex.execute('media_undo', key, {}, consent=True)
        self.assertEqual((u['state'], u['after']), ('REVERTED', 30))
        r = ex.execute('media_command', key, {'action': 'load', 'url': 'https://cdn.example.net/clip.mp4'},
                       consent=True)
        self.assertEqual(r['state'], 'EXECUTED_UNVERIFIED')
        self.assertEqual(emu.uri, 'https://cdn.example.net/clip.mp4')


class _FakeHAState:
    """media_player entities behind a loopback HTTP API with the real HA REST shapes."""

    def __init__(self):
        features = 16829
        self.states = {
            'media_player.tv': {'entity_id': 'media_player.tv', 'state': 'playing',
                                'attributes': {'volume_level': 0.2, 'is_volume_muted': False,
                                               'supported_features': features, 'media_title': 'Cast movie',
                                               'friendly_name': 'TV'}},
            'media_player.speaker': {'entity_id': 'media_player.speaker', 'state': 'paused',
                                     'attributes': {'volume_level': 0.5, 'is_volume_muted': False,
                                                    'supported_features': features, 'media_title': 'Radio',
                                                    'friendly_name': 'Speaker'}},
        }
        self.lock = threading.Lock()

    def apply(self, entity_id, service, data):
        with self.lock:
            state = self.states[entity_id]
            attrs = state['attributes']
            if service == 'volume_set':
                attrs['volume_level'] = data.get('volume_level', attrs['volume_level'])
            elif service == 'volume_mute':
                attrs['is_volume_muted'] = bool(data.get('is_volume_muted'))
            elif service == 'media_play':
                state['state'] = 'playing'
            elif service == 'media_pause':
                state['state'] = 'paused'
            elif service == 'media_next_track':
                attrs['media_title'] = 'Next track'
            elif service == 'media_previous_track':
                attrs['media_title'] = 'Previous track'
            elif service == 'turn_on':
                state['state'] = 'idle'
            elif service == 'turn_off':
                state['state'] = 'off'
            return json.loads(json.dumps(state))


class HomeAssistantWireTests(unittest.TestCase):
    """The HA adapter's real urllib path against a loopback HA REST API (no injected http callable)."""

    def setUp(self):
        self.fake = _FakeHAState()
        fake = self.fake

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _json(self, code, obj):
                raw = json.dumps(obj).encode()
                self.send_response(code)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def do_GET(self):
                if self.path == '/api/':
                    self._json(200, {'message': 'API running.'})
                elif self.path == '/api/states':
                    with fake.lock:
                        self._json(200, list(fake.states.values()))
                elif self.path.startswith('/api/states/'):
                    entity_id = self.path[len('/api/states/'):]
                    with fake.lock:
                        state = fake.states.get(entity_id)
                        self._json(200 if state else 404, state or {'error': 'not found'})
                else:
                    self._json(404, {'error': 'not found'})

            def do_POST(self):
                parts = self.path.strip('/').split('/')
                length = int(self.headers.get('Content-Length') or 0)
                try:
                    data = json.loads(self.rfile.read(length) or b'{}')
                except ValueError:
                    data = {}
                if len(parts) == 4 and parts[0] == 'api' and parts[1] == 'services' \
                        and parts[2] == 'media_player':
                    state = fake.apply(data.get('entity_id', ''), parts[3], data)
                    self._json(200, [state])
                else:
                    self._json(404, {'error': 'not found'})

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.ha = HomeAssistant('http://127.0.0.1:%d' % self.port, 'wire-token',
                                poll_s=0.05, verify_s=2.0)

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()

    def test_ping_and_states_over_real_http(self):
        self.assertTrue(self.ha.ping()['ok'])
        ids = {s['entity_id'] for s in self.ha.states()}
        self.assertEqual(ids, {'media_player.tv', 'media_player.speaker'})

    def test_volume_mute_pause_and_exact_undo_over_real_http(self):
        self.assertTrue(self.ha.act('media_player.tv', 'set_volume', 35)['verified'])
        self.assertEqual(self.fake.states['media_player.tv']['attributes']['volume_level'], 0.35)
        self.assertTrue(self.ha.undo('media_player.tv')['exact'])
        self.assertEqual(self.fake.states['media_player.tv']['attributes']['volume_level'], 0.2)
        self.assertTrue(self.ha.act('media_player.tv', 'set_mute', 1)['verified'])
        self.assertTrue(self.fake.states['media_player.tv']['attributes']['is_volume_muted'])
        self.assertTrue(self.ha.undo('media_player.tv')['exact'])
        self.assertFalse(self.fake.states['media_player.tv']['attributes']['is_volume_muted'])
        self.assertTrue(self.ha.act('media_player.tv', 'pause')['verified'])
        self.assertEqual(self.fake.states['media_player.tv']['state'], 'paused')
        self.assertTrue(self.ha.act('media_player.speaker', 'play')['verified'])

    def test_unreachable_home_assistant_fails_closed(self):
        ha = HomeAssistant('http://127.0.0.1:%d' % _free_port(), 'wire-token')
        with self.assertRaises(HAError):
            ha.ping()


if __name__ == '__main__':
    unittest.main()
