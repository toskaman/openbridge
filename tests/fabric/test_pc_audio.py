"""Tests for Windows PC -> Companion audio bridge (PCM downmix/resample, relay ops, aead1 stream)."""
import hashlib
import hmac
import json
import shutil
import socket
import struct
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from src import cli
from src.fabric import aead
from src.fabric import pc_audio as PA
from src.fabric import relay as R
from src.runtime import api_v2


class PcmConversionTests(unittest.TestCase):
    def test_float32_stereo_and_clamp(self):
        raw = struct.pack('<4f', 0.5, -0.5, 2.0, -2.0)
        out = PA.pcm_to_stereo_s16(raw, src_channels=2, src_rate=48000, bits=32, is_float=True)
        vals = struct.unpack('<4h', out)
        self.assertEqual(vals, (16383, -16383, 32767, -32768))

    def test_float32_8ch_downmix_to_stereo(self):
        # FL=0.4, FR=-0.4, FC=0.0, LFE=0, BL=0, BR=0, SL=0, SR=0
        raw = struct.pack('<8f', 0.4, -0.4, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
        out = PA.pcm_to_stereo_s16(raw, src_channels=8, src_rate=48000, bits=32, is_float=True)
        l, r = struct.unpack('<2h', out)
        self.assertAlmostEqual(l, int(0.4 * 32767), delta=2)
        self.assertAlmostEqual(r, -int(0.4 * 32767), delta=2)

    def test_mono_int16_to_stereo_and_resample(self):
        raw = struct.pack('<100h', *([10000] * 100))
        out = PA.pcm_to_stereo_s16(raw, src_channels=1, src_rate=24000, bits=16, is_float=False, target_rate=48000)
        self.assertEqual(len(out), 200 * 2 * 2)
        first_l, first_r = struct.unpack('<2h', out[:4])
        self.assertAlmostEqual(first_l, 10000, delta=2)
        self.assertAlmostEqual(first_r, 10000, delta=2)

    def test_waveformat_extensible_pack1_offsets_and_parse(self):
        import ctypes
        self.assertEqual(ctypes.sizeof(PA._WAVEFORMATEX), 18)
        self.assertEqual(ctypes.sizeof(PA._WAVEFORMATEXTENSIBLE), 40)
        self.assertEqual(PA._WAVEFORMATEXTENSIBLE.SubFormat.offset, 24)
        ext = PA._WAVEFORMATEXTENSIBLE()
        ext.Format.wFormatTag = PA._WAVE_FORMAT_EXTENSIBLE
        ext.Format.nChannels = 8
        ext.Format.nSamplesPerSec = 48000
        ext.Format.wBitsPerSample = 32
        ext.Format.nBlockAlign = 32
        ext.Format.nAvgBytesPerSec = 48000 * 32
        ext.Format.cbSize = 22
        ext.Samples = 32
        ext.dwChannelMask = 0x63F
        ext.SubFormat = PA._GUID.from_str(str(PA._KSDATAFORMAT_SUBTYPE_IEEE_FLOAT))
        parsed = PA._parse_mix_format(ctypes.pointer(ext.Format))
        self.assertEqual(parsed, {'channels': 8, 'rate': 48000, 'bits': 32, 'block_align': 32, 'is_float': True})

        ext.SubFormat = PA._GUID.from_str(str(PA._KSDATAFORMAT_SUBTYPE_PCM))
        ext.Format.wBitsPerSample = 16
        parsed_pcm = PA._parse_mix_format(ctypes.pointer(ext.Format))
        self.assertFalse(parsed_pcm['is_float'])


class RelayAudioOpsTests(unittest.TestCase):
    def test_audio_ops_command_bounds(self):
        key = b'k' * 32
        self.assertEqual(R.command(key, 'r1', 'bt_audio_status')['op'], 'bt_audio_status')
        self.assertEqual(R.command(key, 'r1', 'bt_audio_scan', {'seconds': 5})['params'], {'seconds': 5})
        self.assertEqual(
            R.command(key, 'r1', 'bt_audio_connect', {'address': 'AA:BB:CC:DD:EE:FF', 'open_settings': True})['op'],
            'bt_audio_connect',
        )
        self.assertEqual(
            R.command(key, 'r1', 'audio_stream_start', {'rate': 48000, 'channels': 2, 'require_bt': True})['op'],
            'audio_stream_start',
        )
        self.assertEqual(R.command(key, 'r1', 'audio_stream_stop')['op'], 'audio_stream_stop')

        with self.assertRaises(R.RelayError):
            R.command(key, 'r1', 'bt_audio_scan', {'seconds': 99})
        with self.assertRaises(R.RelayError):
            R.command(key, 'r1', 'bt_audio_connect', {'address': 'not-a-mac'})
        with self.assertRaises(R.RelayError):
            R.command(key, 'r1', 'audio_stream_start', {'rate': 12345})
        with self.assertRaises(R.RelayError):
            R.command(key, 'r1', 'audio_stream_stop', {'extra': 1})

    def test_relay_manager_admits_bt_audio_and_audio_sink(self):
        mgr = R.RelayManager(lambda _r, _m: {})
        mgr.enroll(
            'relay-abcdef123456',
            b'k' * 32,
            'dev-phone',
            {
                'capabilities': ['bt_audio', 'audio_sink'],
                'permissions': {'BLUETOOTH_CONNECT': True, 'owner_enabled': True},
                'battery_powered': True,
            },
        )
        self.assertEqual(mgr.eligible('bt_audio'), ['relay-abcdef123456'])
        self.assertEqual(mgr.eligible('audio_sink'), ['relay-abcdef123456'])


class AudioStreamRoundtripTests(unittest.TestCase):
    def test_aead1_audio_socket_handshake_and_frame_seal(self):
        key = b'0123456789abcdef0123456789abcdef'
        rid = 'relay-123456789abc'
        token = 'deadbeefcafebabe'
        received = []
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.bind(('127.0.0.1', 0))
        srv.listen(1)
        port = srv.getsockname()[1]

        def _accept():
            conn, _ = srv.accept()
            with conn:
                buf = bytearray()
                while b'\n' not in buf:
                    buf.extend(conn.recv(1024))
                hello = json.loads(bytes(buf).split(b'\n', 1)[0].decode('utf-8'))
                exp_mac = hmac.new(key, f'audio-v1|{hello["token"]}'.encode('ascii'), hashlib.sha256).hexdigest()
                self.assertTrue(hmac.compare_digest(hello['hmac'], exp_mac))
                conn.sendall(b'{"ok":true}\n')
                hdr = conn.recv(4)
                (ln,) = struct.unpack('!I', hdr)
                blob = b''
                while len(blob) < ln:
                    blob += conn.recv(ln - len(blob))
                nonce, tag, ct = blob[:16], blob[16:48], blob[48:]
                kenc, kmac = aead.subkeys(key)
                self.assertEqual(aead._tag(kmac, f'aead1|{rid}|audio|0', nonce, ct), tag.hex())
                received.append(aead._xor_stream(kenc, nonce, ct))

        t = threading.Thread(target=_accept, daemon=True)
        t.start()
        try:
            rctx = {
                'relay_id': rid,
                'key': key,
                'url': f'http://127.0.0.1:{port}',
                'aead': 'aead1',
                'status': {'capabilities': ['audio_sink', 'bt_audio']},
            }
            sess = PA.AudioBridgeSession(rctx)
            sock = sess._connect_audio_socket(port, token)
            kenc, kmac = aead.subkeys(key)
            pcm = b'\x11\x22\x33\x44' * 20
            sealed = PA.seal_audio_frame(kenc, kmac, rid, 0, pcm)
            sock.sendall(struct.pack('!I', len(sealed)) + sealed)
            sock.close()
            t.join(timeout=2.0)
            self.assertEqual(received, [pcm])
        finally:
            srv.close()

    def test_list_render_devices_smoke(self):
        devs = PA.list_render_devices()
        self.assertIsInstance(devs, list)

    def test_android_companion_audio_translations_and_manifest(self):
        import re
        from pathlib import Path
        root = Path(__file__).resolve().parents[2]
        src = root / 'companion' / 'android' / 'src' / 'fr' / 'openbridge' / 'companion'
        fr = set(re.findall(r'FR\.put\("((?:[^"\\]|\\.)*)"', (src / 'L.java').read_text(encoding='utf-8')))
        missing = []
        for name in ('AudioActivity.java', 'AudioRelayService.java', 'DevicesActivity.java', 'MainActivity.java'):
            for s in re.findall(r'L\.t\("((?:[^"\\]|\\.)*)"\)', (src / name).read_text(encoding='utf-8')):
                if s not in fr:
                    missing.append(f'{name}: {s}')
        self.assertEqual(missing, [])
        manifest = (root / 'companion' / 'android' / 'AndroidManifest.xml').read_text(encoding='utf-8')
        self.assertIn('android:name=".AudioActivity"', manifest)
        self.assertIn('android:name=".AudioRelayService"', manifest)
        self.assertIn('FOREGROUND_SERVICE_MEDIA_PLAYBACK', manifest)


class ApiV2AudioTests(unittest.TestCase):
    def _rctx(self, caps=None):
        return {
            'relay_id': 'relay-123456789abc',
            'key': b'k' * 32,
            'url': 'http://192.168.1.40:47800',
            'aead': 'aead1',
            'status': {'capabilities': list(caps if caps is not None else ['bt_audio', 'audio_sink'])},
        }

    def test_audio_status_supports_str_and_dict_query(self):
        srv = SimpleNamespace(audio_bridge=None)
        fake_devs = [{'id': 'dev-1', 'name': 'Headset', 'default': True}]
        with patch.object(PA, 'list_render_devices', return_value=fake_devs), \
             patch.object(PA, 'resolve_audio_relay', return_value=self._rctx()) as mock_res, \
             patch.object(PA, 'relay_call', return_value={'bt_on': True, 'a2dp_devices': []}) as mock_call:
            code, body = api_v2.get(srv, '/api/v2/audio/status', {'host': '192.168.1.40', 'relay_id': 'relay-123456789abc'})
            self.assertEqual(code, 200)
            self.assertEqual(body['pc_devices'], fake_devs)
            self.assertEqual(body['phone'], {'bt_on': True, 'a2dp_devices': []})
            mock_res.assert_called_with(relay_id='relay-123456789abc', host='192.168.1.40')
            mock_call.assert_called_with(self._rctx(), 'bt_audio_status', {})

            code2, body2 = api_v2.get(srv, '/api/v2/audio/status', 'host=192.168.1.40&relay_id=relay-123456789abc')
            self.assertEqual(code2, 200)
            self.assertEqual(body2['relay_url'], 'http://192.168.1.40:47800')
            mock_res.assert_called_with(relay_id='relay-123456789abc', host='192.168.1.40')

    def test_audio_status_flags_old_companion(self):
        srv = SimpleNamespace(audio_bridge=None)
        with patch.object(PA, 'list_render_devices', return_value=[]), \
             patch.object(PA, 'resolve_audio_relay', return_value=self._rctx(caps=['remote_controls'])):
            code, body = api_v2.get(srv, '/api/v2/audio/status', '')
            self.assertEqual(code, 200)
            self.assertTrue(body['phone']['needs_companion_update'])

    def test_audio_post_bt_and_stream_lifecycle(self):
        srv = SimpleNamespace(audio_bridge=None)
        rctx = self._rctx()
        mock_sess = MagicMock()
        mock_sess.running = True
        mock_sess.start.return_value = {'running': True, 'relay_id': rctx['relay_id']}
        mock_sess.snapshot.return_value = {'running': True, 'frames_sent': 5}
        mock_sess.stop.return_value = {'running': False, 'frames_sent': 5}

        with patch.object(PA, 'resolve_audio_relay', return_value=rctx), \
             patch.object(PA, 'relay_call', side_effect=[
                 {'found': [{'name': 'Buds', 'address': 'aa:bb:cc:dd:ee:ff'}]},
                 {'connected': True, 'action': 'created_bond'},
                 {'stopped': True},
             ]) as mock_call, \
             patch.object(PA, 'AudioBridgeSession', return_value=mock_sess) as mock_cls:
            c1, b1 = api_v2.post(srv, '/api/v2/audio/bt-scan', {'seconds': 5, 'host': '192.168.1.40'})
            self.assertEqual((c1, b1['found'][0]['name']), (200, 'Buds'))

            c2, b2 = api_v2.post(srv, '/api/v2/audio/bt-connect', {'address': 'aa:bb:cc:dd:ee:ff', 'name_hint': 'Buds', 'use_cdm': True})
            self.assertEqual((c2, b2['connected']), (200, True))
            self.assertEqual(
                mock_call.call_args_list[1].args[2],
                {'address': 'AA:BB:CC:DD:EE:FF', 'name_hint': 'Buds', 'use_cdm': True},
            )

            c3, b3 = api_v2.post(srv, '/api/v2/audio/stream/start', {'rate': 48000, 'require_bt': True})
            self.assertEqual((c3, b3['running']), (200, True))
            self.assertIs(srv.audio_bridge, mock_sess)
            mock_cls.assert_called_once()

            c4, b4 = api_v2.post(srv, '/api/v2/audio/stream/start', {})
            self.assertEqual((c4, b4['frames_sent']), (200, 5))

            c5, b5 = api_v2.post(srv, '/api/v2/audio/stream/stop', {})
            self.assertEqual((c5, b5['running']), (200, False))
            self.assertIsNone(srv.audio_bridge)

            c6, b6 = api_v2.post(srv, '/api/v2/audio/stream/stop', {})
            self.assertEqual((c6, b6), (200, {'stopped': True}))

    def test_audio_post_error_maps_to_409(self):
        srv = SimpleNamespace(audio_bridge=None)
        with patch.object(PA, 'resolve_audio_relay', side_effect=PA.AudioBridgeError('no phone')):
            code, body = api_v2.post(srv, '/api/v2/audio/bt-scan', {})
            self.assertEqual(code, 409)
            self.assertIn('no phone', body['error'])

    def test_audio_post_validates_bounds_and_cleans_up_failed_start(self):
        srv = SimpleNamespace(audio_bridge=None)
        for route, payload in (
            ('/api/v2/audio/bt-scan', {'seconds': 99}),
            ('/api/v2/audio/bt-scan', {'seconds': True}),
            ('/api/v2/audio/bt-scan', {'unexpected': 1}),
            ('/api/v2/audio/bt-connect', {'open_settings': 'yes'}),
            ('/api/v2/audio/stream/start', {'rate': 0}),
            ('/api/v2/audio/stream/start', {'channels': 5}),
            ('/api/v2/audio/stream/start', {'require_bt': 'no'}),
            ('/api/v2/audio/stream/stop', {'extra': True}),
        ):
            code, _ = api_v2.post(srv, route, payload)
            self.assertEqual(code, 400, (route, payload))

        bad_sess = MagicMock()
        bad_sess.start.side_effect = PA.AudioBridgeError('boom')
        with patch.object(PA, 'resolve_audio_relay', return_value=self._rctx()), \
             patch.object(PA, 'AudioBridgeSession', return_value=bad_sess):
            code, body = api_v2.post(srv, '/api/v2/audio/stream/start', {'rate': 48000})
            self.assertEqual(code, 409)
            self.assertIn('boom', body['error'])
            self.assertIsNone(srv.audio_bridge)
            bad_sess.stop.assert_called_once()


class CliAudioTests(unittest.TestCase):
    def test_cli_audio_parser_and_handlers(self):
        parser = cli.build_parser()
        args = parser.parse_args(['audio', 'bt-connect', '--host', '192.168.1.40', '--address', 'aa:bb:cc:dd:ee:ff', '--cdm'])
        self.assertEqual(args.func, cli.cmd_audio_bt_connect)
        rctx = {'relay_id': 'relay-123456', 'url': 'http://192.168.1.40:47800', 'status': {'capabilities': ['bt_audio']}}
        with patch.object(PA, 'resolve_audio_relay', return_value=rctx), \
             patch.object(PA, 'relay_call', return_value={'action': 'cdm_launched'}) as mock_call:
            out = cli.cmd_audio_bt_connect(args)
            self.assertEqual(out['action'], 'cdm_launched')
            self.assertEqual(mock_call.call_args.args[2], {'address': 'AA:BB:CC:DD:EE:FF', 'use_cdm': True})

        s_args = parser.parse_args(['audio', 'stream', '--allow-phone-speaker', '--seconds', '1'])
        self.assertEqual(s_args.func, cli.cmd_audio_stream)
        self.assertTrue(s_args.allow_phone_speaker)

        p_args = parser.parse_args(['audio', 'pair', '--host', '192.168.1.40', '--start-only'])
        self.assertEqual(p_args.func, cli.cmd_audio_pair)
        self.assertTrue(p_args.start_only)


class LanPairingTests(unittest.TestCase):
    def test_cpace_lan_pair_start_finish_and_pending_file(self):
        from src.fabric import cpace
        from src.fabric.relay_store import RelayStore
        from tests.fabric.test_relay_store import FakeVault

        td = tempfile.mkdtemp()
        self.addCleanup(lambda: shutil.rmtree(td, ignore_errors=True))
        cache_p = Path(td) / 'audio_relay.json'
        store = RelayStore(Path(td) / 'relays.json', FakeVault())
        code = '482913'
        rid = 'relay-aa11bb22cc33'
        relay_nonce = '11' * 16
        state = {}

        def _fake_send(_relay, msg):
            op = msg.get('op')
            if op == 'pair_request':
                sid = (relay_nonce + msg['pc_nonce']).encode('ascii')
                g = cpace.generator(code.encode('ascii'), rid.encode('ascii'), sid)
                y_b, yb = cpace.share(g)
                state.update(sid=sid, y_b=y_b, yb=yb)
                return {
                    'protocol': R.PROTOCOL,
                    'relay_id': rid,
                    'relay_nonce': relay_nonce,
                    'pake': R.PAKE,
                    'pake_share': yb.hex(),
                    'declared': {'app_version': '0.37.0', 'capabilities': ['aead1', 'bt_audio', 'audio_sink']},
                }
            if op == 'discover_capabilities':
                ya = bytes.fromhex(msg['pake_share'])
                k = cpace.isk(state['y_b'], ya, state['sid'], ya, state['yb'])[:32]
                R.verify(k, msg, None)
                rep = {
                    'protocol': R.PROTOCOL,
                    'op': 'reply',
                    'relay_id': rid,
                    'nonce': msg['nonce'],
                    'issued_at': msg['issued_at'],
                    'expires_at': msg['expires_at'],
                    'params': {'app_version': '0.37.0', 'capabilities': ['aead1', 'bt_audio', 'audio_sink']},
                }
                rep['mac'] = R.sign(k, rep)
                return rep
            raise AssertionError(f'Unexpected op {op}')

        with patch.object(PA, '_cache_path', return_value=cache_p):
            pending = PA.pair_lan_start(host='192.168.1.40', transport_factory=lambda _u: _fake_send)
            PA.save_pending_pair(pending)
            loaded = PA.load_pending_pair(clear=True)
            self.assertIsNotNone(loaded)
            self.assertIsNone(PA.load_pending_pair())
            res = PA.pair_lan_finish(loaded, code, store=store, transport_factory=lambda _u: _fake_send)
            self.assertEqual(res['state'], 'PAIRED')
            self.assertEqual(res['pairing'], 'cpace')
            self.assertEqual(res['serial'], 'wifi-192.168.1.40')
            self.assertEqual(res['aead'], 'aead1')
            rows = store.load()
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0][0], rid)
            self.assertEqual(rows[0][1], 'wifi-192.168.1.40')

    def test_pair_lan_start_requires_host_when_multiple_relays_found(self):
        with patch.object(PA, '_discover_lan_relay_urls', return_value=['http://192.168.1.19:47800', 'http://192.168.1.40:47800']):
            with self.assertRaises(PA.AudioBridgeError) as ctx:
                PA.pair_lan_start()
            self.assertIn('--host', str(ctx.exception))


class ServerRestoreAndCloseTests(unittest.TestCase):
    def test_restore_relays_uses_lan_mdns_when_adb_absent_and_close_stops_audio(self):
        from src.fabric.relay_store import RelayStore
        from src.fabric.session import SessionJournal
        from src.server import create_server
        from tests.fabric.test_relay_store import FakeVault
        from tests.runtime.test_remote_controls import FakeCompanion, KEY

        td = tempfile.mkdtemp()
        self.addCleanup(lambda: shutil.rmtree(td, ignore_errors=True))
        store = RelayStore(Path(td) / 'relays.json', FakeVault())
        store.save('relay-abc123', 'SER-LAN-ONLY', KEY, {'capabilities': ['bt_audio', 'audio_sink']}, None)
        srv = create_server(0, fabric_salt=b't', session_journal=SessionJournal(td + '/s.json'), relay_store=store)
        srv.android.handle_for = lambda serial: None
        srv.android.lan_url_for_relay = lambda rid, timeout=1.0: 'http://192.168.1.40:47800'
        stub_audio = MagicMock()
        srv.audio_bridge = stub_audio

        out = srv.restore_relays(transport_factory=lambda url: FakeCompanion())
        self.assertEqual(out, [('relay-abc123', 'RESTORED')])
        self.assertEqual(srv.relays.relays['relay-abc123']['url'], 'http://192.168.1.40:47800')
        srv.server_close()
        stub_audio.stop.assert_called_once()


class StreamResilienceTests(unittest.TestCase):
    def test_sender_loop_auto_reconnects_on_socket_drop(self):
        import time as _t
        key = b'0123456789abcdef0123456789abcdef'
        rid = 'relay-123456789abc'
        kenc, kmac = aead.subkeys(key)
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.bind(('127.0.0.1', 0))
        srv.listen(4)
        port = srv.getsockname()[1]
        decrypted = []
        done = threading.Event()

        def _server():
            try:
                for conn_idx in range(2):
                    conn, _ = srv.accept()
                    buf = bytearray()
                    while b'\n' not in buf:
                        buf.extend(conn.recv(1024))
                    conn.sendall(b'{"ok":true}\n')
                    hdr = conn.recv(4)
                    (ln,) = struct.unpack('!I', hdr)
                    blob = b''
                    while len(blob) < ln:
                        blob += conn.recv(ln - len(blob))
                    nonce, tag, ct = blob[:16], blob[16:48], blob[48:]
                    self.assertEqual(aead._tag(kmac, f'aead1|{rid}|audio|0', nonce, ct), tag.hex())
                    decrypted.append((conn_idx, aead._xor_stream(kenc, nonce, ct)))
                    conn.close()
                done.set()
            except Exception:
                done.set()

        srv_t = threading.Thread(target=_server, daemon=True)
        srv_t.start()

        class FakeCap:
            def __init__(self, **_kw):
                self.device_name = 'Fake Headphone'
                self.source_format = {'channels': 2, 'rate': 48000, 'bits': 16, 'is_float': False}
                self.error = None
                self.restarts = 0
                self._cb = None
                self._stop = False

            def start(self, cb, on_exit=None):
                self._cb = cb
                def _pump():
                    while not self._stop:
                        cb(b'\x01\x02' * 20)
                        _t.sleep(0.03)
                threading.Thread(target=_pump, daemon=True).start()
                return self

            def stop(self):
                self._stop = True

        rctx = {
            'relay_id': rid,
            'key': key,
            'url': f'http://127.0.0.1:{port}',
            'aead': 'aead1',
            'status': {'capabilities': ['audio_sink', 'bt_audio']},
        }
        sess = PA.AudioBridgeSession(rctx)
        calls = [0]

        def _fake_relay_call(_rctx, op, _p=None, timeout=20.0):
            if op == 'audio_stream_start':
                calls[0] += 1
                return {'port': port, 'token': f'tok-{calls[0]}'}
            return {'stopped': True}

        try:
            with patch.object(PA, 'relay_call', side_effect=_fake_relay_call), \
                 patch.object(PA, 'WasapiLoopbackCapture', FakeCap):
                snap = sess.start()
                self.assertEqual(snap['pc_device'], 'Fake Headphone')
                self.assertTrue(done.wait(timeout=4.0))
                final = sess.stop()
                self.assertEqual(final['pc_device'], 'Fake Headphone')
                self.assertGreaterEqual(final['reconnects'], 1)
                self.assertEqual(len(decrypted), 2)
        finally:
            srv.close()

    def test_capture_worker_recovers_after_transient_com_error(self):
        cap = PA.WasapiLoopbackCapture()
        chunks = []
        attempts = [0]

        def _fake_once(_ole32, on_chunk, ready, is_initial, clock_ref):
            attempts[0] += 1
            if is_initial:
                cap.device_name = 'Recoverable'
                ready.set()
            on_chunk(b'\x00' * cap.chunk_bytes)
            if attempts[0] == 1:
                raise PA.AudioBridgeError('GetNextPacketSize failed: 0x88890004')
            cap._stop.set()

        fake_ole = MagicMock()
        with patch.object(PA, '_com_init', return_value=(fake_ole, False)), \
             patch.object(cap, '_capture_once', side_effect=_fake_once):
            cap.start(chunks.append)
            cap._thread.join(timeout=3.0)
            self.assertEqual(cap.restarts, 1)
            self.assertGreaterEqual(len(chunks), 2)


class AudioHardeningTests(unittest.TestCase):
    def test_capture_session_and_pcm_reject_invalid_params(self):
        for bad_rate in (0, -48000, 12345, True, False, 48000.0):
            with self.assertRaises(ValueError):
                PA.WasapiLoopbackCapture(target_rate=bad_rate)
            with self.assertRaises(ValueError):
                PA.AudioBridgeSession({'relay_id': 'r1', 'key': b'k' * 32, 'url': 'http://127.0.0.1:47800'}, rate=bad_rate)

        for bad_ch in (0, -1, 3, True, False, 2.0):
            with self.assertRaises(ValueError):
                PA.WasapiLoopbackCapture(target_channels=bad_ch)
            with self.assertRaises(ValueError):
                PA.AudioBridgeSession({'relay_id': 'r1', 'key': b'k' * 32, 'url': 'http://127.0.0.1:47800'}, channels=bad_ch)
            with self.assertRaises(ValueError):
                PA.pcm_to_stereo_s16(b'\x00' * 8, src_channels=2, src_rate=48000, bits=16, is_float=False, target_channels=bad_ch)

        for bad_src_ch in (0, -2, True, False, 1.5):
            with self.assertRaises(ValueError):
                PA.pcm_to_stereo_s16(b'\x00' * 8, src_channels=bad_src_ch, src_rate=48000, bits=16, is_float=False)

        for bad_ms in (0, -10, True, False, 20.0):
            with self.assertRaises(ValueError):
                PA.WasapiLoopbackCapture(chunk_ms=bad_ms)
            with self.assertRaises(ValueError):
                PA.AudioBridgeSession({'relay_id': 'r1', 'key': b'k' * 32, 'url': 'http://127.0.0.1:47800'}, chunk_ms=bad_ms)

    def test_session_capture_exit_closes_socket_and_stops_stream(self):
        rctx = {
            'relay_id': 'relay-123456789abc',
            'key': b'k' * 32,
            'url': 'http://127.0.0.1:47800',
            'aead': 'aead1',
            'status': {'capabilities': ['audio_sink', 'bt_audio']},
        }
        sess = PA.AudioBridgeSession(rctx)
        fake_sock = MagicMock()
        captured_on_exit = []
        cap_holder = []

        class FakeCap:
            def __init__(self, **_kw):
                self.device_name = 'Speaker'
                self.source_format = {'channels': 2, 'rate': 48000, 'bits': 16, 'is_float': False}
                self.error = None
                self.restarts = 0
                self.stopped = False
                cap_holder.append(self)

            def start(self, _cb, on_exit=None):
                captured_on_exit.append(on_exit)
                return self

            def stop(self):
                self.stopped = True

        with patch.object(PA, 'relay_call', side_effect=[{'port': 47801, 'token': 'tok'}, {'stopped': True}]) as mock_call, \
             patch.object(PA, 'WasapiLoopbackCapture', FakeCap), \
             patch.object(sess, '_connect_audio_socket', return_value=fake_sock):
            sess.start()
            captured_on_exit[0]('device unplugged')
            self.assertFalse(sess.running)
            self.assertEqual(sess.last_error, 'device unplugged')
            fake_sock.close.assert_called_once()
            self.assertEqual(mock_call.call_args_list[-1].args[1], 'audio_stream_stop')
            if sess._sender_thread is not None:
                sess._sender_thread.join(timeout=1.0)
            self.assertTrue(cap_holder[0].stopped)

    def test_session_sender_exit_stops_capture(self):
        rctx = {
            'relay_id': 'relay-123456789abc',
            'key': b'k' * 32,
            'url': 'http://127.0.0.1:47800',
            'aead': 'aead1',
            'status': {'capabilities': ['audio_sink', 'bt_audio']},
        }
        sess = PA.AudioBridgeSession(rctx)
        fake_sock = MagicMock()
        fake_sock.sendall.side_effect = OSError('broken pipe')
        cap_holder = []

        class FakeCap:
            def __init__(self, **_kw):
                self.device_name = 'Speaker'
                self.source_format = {'channels': 2, 'rate': 48000, 'bits': 16, 'is_float': False}
                self.error = None
                self.restarts = 0
                self.stopped = threading.Event()
                cap_holder.append(self)

            def start(self, cb, on_exit=None):
                cb(b'\x00' * 3840)
                return self

            def stop(self):
                self.stopped.set()

        with patch.object(PA, 'relay_call', return_value={'port': 47801, 'token': 'tok'}), \
             patch.object(PA, 'WasapiLoopbackCapture', FakeCap), \
             patch.object(sess, '_connect_audio_socket', return_value=fake_sock), \
             patch.object(sess, '_reconnect_socket', return_value=None):
            sess.start()
            self.assertTrue(cap_holder[0].stopped.wait(timeout=2.0))
            if sess._sender_thread is not None:
                sess._sender_thread.join(timeout=1.0)
            self.assertFalse(sess.running)

    def test_resolve_audio_relay_respects_enrolled_relays_and_store(self):
        from src.fabric.relay_store import RelayStore
        from tests.fabric.test_relay_store import FakeVault

        td = tempfile.mkdtemp()
        self.addCleanup(lambda: shutil.rmtree(td, ignore_errors=True))
        store = RelayStore(Path(td) / 'relays.json', FakeVault())
        store_rid = 'relay-aabbcc112233'
        enroll_rid = 'relay-ddeeff445566'
        self.assertTrue(
            store.save(store_rid, 'SER-STORE', b'0123456789abcdef0123456789abcdef', {'capabilities': ['audio_sink', 'aead1']}, 'aead1')
        )

        mgr = R.RelayManager(lambda _r, _m: {})
        mgr.enroll(enroll_rid, b'fedcba9876543210fedcba9876543210', 'SER-ENROLL', {'capabilities': ['audio_sink', 'aead1']})
        mgr.relays[enroll_rid]['url'] = 'http://192.168.1.40:47800'

        def _fake_probe(rid, key, aead_v, url):
            return {'relay_id': rid, 'key': key, 'aead': aead_v, 'url': url, 'status': {'capabilities': ['audio_sink']}}

        fake_android = MagicMock()
        fake_android.discover.return_value = {'devices': []}
        fake_android.lan_url_for_relay.return_value = None

        with patch('src.fabric.relay_store.default_owner_store', side_effect=AssertionError('must not use default store')), \
             patch('src.adapters.android.AndroidAdapter', return_value=fake_android), \
             patch.object(PA, '_probe_relay_url', side_effect=_fake_probe) as mock_probe, \
             patch.object(PA, '_save_cache'), \
             patch.object(PA, '_load_cache', return_value={}):
            # 1) Pre-enrolled relay resolves first without touching default_owner_store or store fallback
            got = PA.resolve_audio_relay(relays=mgr, store=store)
            self.assertEqual(got['relay_id'], enroll_rid)
            self.assertEqual(got['url'], 'http://192.168.1.40:47800')
            self.assertEqual(got['serial'], 'SER-ENROLL')
            self.assertEqual(mock_probe.call_count, 1)

            # 2) Non-enrolled relay_id falls back cleanly to threaded isolated store
            got_store = PA.resolve_audio_relay(relay_id=store_rid, host='192.168.1.50', relays=mgr, store=store)
            self.assertEqual(got_store['relay_id'], store_rid)
            self.assertEqual(got_store['url'], 'http://192.168.1.50:47800')
            self.assertEqual(got_store['serial'], 'SER-STORE')

            # 3) Empty relays with store=None raises cleanly without instantiating default_owner_store
            empty_mgr = R.RelayManager(lambda _r, _m: {})
            with self.assertRaises(PA.AudioBridgeError):
                PA.resolve_audio_relay(relays=empty_mgr)


if __name__ == '__main__':
    unittest.main()
