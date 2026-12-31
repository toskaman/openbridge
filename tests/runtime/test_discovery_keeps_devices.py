"""Every way to start a discovery replaces the device graph, so none may lose devices or the owner's names.

SIMULATED_VERIFIED: a real server object, an isolated data folder and fake adapters. No device is contacted.
"""
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path
from unittest import mock

from src import cli
from src import server as srv
from src.fabric import discovery
from src.fabric.contracts import DeviceObservation, Identifier, now
from src.fabric.registry import Registry
from src.fabric.session import SessionJournal
from src.runtime import crowpanel_bridge, device_names
from src.runtime.api_v2 import executor
from src.runtime.primitives_specs import PRIMITIVES


class ProviderLists(unittest.TestCase):
    def test_a_connected_home_assistant_is_part_of_the_default_discovery(self):
        self.assertIn('home_assistant', discovery.DEFAULT_PROVIDERS)

    def test_the_order_accepts_every_default_provider(self):
        allowed = PRIMITIVES['bounded_discovery'].input_schema['properties']['providers']
        self.assertLessEqual(set(discovery.DEFAULT_PROVIDERS), set(allowed['items']['enum']))
        self.assertGreaterEqual(allowed['maxItems'], len(allowed['items']['enum']))

    def test_the_panel_scan_skips_only_the_bluetooth_listen(self):
        self.assertEqual(set(discovery.DEFAULT_PROVIDERS) - set(crowpanel_bridge.SCAN_PROVIDERS), {'ble'})

    def test_the_command_line_accepts_every_default_provider(self):
        wanted = ','.join(discovery.DEFAULT_PROVIDERS)
        self.assertEqual(cli.default_providers(Namespace(providers=wanted)), list(discovery.DEFAULT_PROVIDERS))
        with self.assertRaises(cli.CliError):
            cli.default_providers(Namespace(providers='mdns,nonsense'))


class NamesSurvive(unittest.TestCase):
    """The owner renamed a plug and allowed spoken orders on it; a new discovery finds the same plug."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        # The names live next to the session journal: without its own journal this test would write the real profile.
        self.server = srv.create_server(0, fabric_salt=b'salt', session_journal=SessionJournal(Path(tmp.name) / 's.json'))
        self.addCleanup(self.server.server_close)
        self.server.fabric_adapters = lambda providers=None: {}
        self.providers = []

        def run(adapters, salt, providers=discovery.DEFAULT_PROVIDERS, **_):
            self.providers.append(tuple(providers))
            reg = Registry()
            self.key = reg.upsert([Identifier('mac_global', 'plug-1', True)], category='plug', label='Factory name',
                                  observations=[DeviceObservation('model', 'P1', 'LAN', 'LAN', now(), False)])
            return dict(reg.snapshot(), providers={}), reg

        patched = mock.patch.object(discovery, 'run', run)
        patched.start()
        self.addCleanup(patched.stop)
        srv._run_fabric_discovery(self.server, ('mdns',))
        device_names.api_set(self.server, {'device_key': self.key, 'name': 'Cafetière', 'voice': True})

    def _check(self):
        device = self.server.fabric_registry.devices[self.key]
        self.assertEqual((device['label'], device['voice_orders']), ('Cafetière', True))
        self.assertEqual([d['label'] for d in self.server.fabric_snapshot['devices']], ['Cafetière'])

    def test_after_a_discovery_order(self):
        receipt = executor(self.server).execute('bounded_discovery', 'fabric', {})
        self.assertEqual(receipt['state'], 'VERIFIED', receipt['errors'])
        self.assertEqual(self.providers[-1], discovery.DEFAULT_PROVIDERS)
        self._check()

    def test_after_a_command_line_discovery(self):
        cli.ensure_discovery(self.server, ['mdns'])
        self._check()

    def test_after_the_server_discovery(self):
        srv._run_fabric_discovery(self.server, ('mdns',))
        self._check()


if __name__ == '__main__':
    unittest.main()
