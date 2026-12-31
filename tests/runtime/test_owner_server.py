"""One owner server for both entry points, an honest start line, and the presence re-proof used by presses."""
import os
import tempfile
import unittest
from unittest import mock

from src.fabric.contracts import DeviceObservation, Identifier, now
from src.fabric.registry import Registry


class OwnerServer(unittest.TestCase):
    def owner(self):
        from src import server as S
        with mock.patch.dict(os.environ, {'LOCALAPPDATA': tempfile.mkdtemp()}):
            srv = S.owner_server(0)
        self.addCleanup(srv.server_close)
        return S, srv

    def test_serve_and_module_entry_points_build_the_same_server(self):
        from src import cli
        S, srv = self.owner()
        self.assertTrue(hasattr(srv, 'relay_store'))                     # pairings are loaded by both entry points
        src = open(cli.__file__, encoding='utf-8').read()
        self.assertIn('server_mod.owner_server', src)

    def test_only_the_owner_server_downloads_a_missing_voice(self):
        from src import server as S
        from src import voice
        folder = {'LOCALAPPDATA': tempfile.mkdtemp()}
        for build, extra, expected in ((S.create_server, {}, []), (S.owner_server, {'OPENBRIDGE_VOICE_DOWNLOAD': '0'}, []),
                                       (S.owner_server, {'OPENBRIDGE_VOICE_DOWNLOAD': '1'}, ['fr'])):
            with self.subTest(build=build.__name__, **extra), mock.patch.dict(os.environ, {**folder, **extra}), \
                    mock.patch.object(voice.tts, 'detect_default_lang', return_value='fr'), \
                    mock.patch.object(voice.VoicePlayer, '_install_and_warm', autospec=True) as install:
                srv = build(0)
                srv.server_close()
                self.assertEqual([call.args[1] for call in install.call_args_list], expected)

    def test_banner_says_real_devices_and_never_claims_read_only(self):
        S, srv = self.owner()
        line = S.banner(srv)
        self.assertIn('real devices', line)
        self.assertIn('paired Companion', line)
        self.assertNotIn('read-only', line)

    def test_banner_names_the_local_model_only_when_it_is_ready(self):
        S, srv = self.owner()
        srv.model_broker = mock.Mock()
        srv.model_broker.ready.return_value = True
        self.assertIn('local model on', S.banner(srv))
        srv.model_broker.ready.return_value = False
        line = S.banner(srv)
        self.assertNotIn('local model on', line)
        self.assertIn('local model configured; not ready (fallback active)', line)

    def test_serve_can_use_the_pinned_local_model(self):
        from src import cli
        parser = cli.build_parser()
        self.assertIsNone(cli._serve_model_broker(parser.parse_args(['serve'])))
        args = parser.parse_args(['serve', '--local-meta'])
        self.assertTrue(args.local_meta)
        with mock.patch('src.server.LocalMetaBroker') as broker_cls, \
                mock.patch('src.ai.registry.require') as require:
            broker = cli._serve_model_broker(args)
        self.assertIs(broker, broker_cls.return_value)
        require.assert_called_once_with(broker_cls.return_value.model_id,
                                        broker_cls.return_value.endpoint)

    def test_owner_server_keeps_the_local_broker(self):
        from src import server as S
        broker = mock.Mock()
        with mock.patch.dict(os.environ, {'LOCALAPPDATA': tempfile.mkdtemp()}):
            srv = S.owner_server(0, broker=broker)
        self.addCleanup(srv.server_close)
        self.assertIs(srv.model_broker, broker)

    def test_presence_is_reproved_only_for_an_attached_device(self):
        S, srv = self.owner()
        reg = Registry()
        k = reg.upsert([Identifier('android_serial', 'ph-1', True)], category='phone', label='Phone',
                       observations=[DeviceObservation('model', 'Phone', 'ADB', 'USB', now(), True)])
        reg.devices[k]['handles'] = {'USB': 'android-h1'}
        reg.devices[k]['last_seen'] = '2026-01-01T00:00:00+00:00'
        srv.fabric_registry, srv.fabric_snapshot = reg, reg.snapshot()
        srv.android.discover = lambda: {'devices': [{'id': 'android-h1', 'state': 'device'}]}
        self.assertTrue(srv.refresh_presence(k))
        self.assertNotEqual(srv.fabric_snapshot['devices'][0]['last_seen'], '2026-01-01T00:00:00+00:00')
        srv.android.discover = lambda: {'devices': [{'id': 'android-h1', 'state': 'offline'}]}
        self.assertFalse(srv.refresh_presence(k))                        # offline: stays stale, the press is refused
        self.assertFalse(srv.refresh_presence('dev-unknown'))


if __name__ == '__main__':
    unittest.main()
