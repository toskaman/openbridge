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

    def test_banner_says_real_devices_and_never_claims_read_only(self):
        S, srv = self.owner()
        line = S.banner(srv)
        self.assertIn('real devices', line)
        self.assertIn('paired Companion', line)
        self.assertNotIn('read-only', line)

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
