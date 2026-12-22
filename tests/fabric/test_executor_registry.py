"""Verified control read-backs must land in the fabric registry.

Regression (CrowPanel toggle, 2026-12-22): the executor never wrote a verified
tuya_command result back into fabric_registry observations, so every consumer kept
acting on the state from the last discovery — after turning a switch ON, the next
tap still believed it was OFF and replayed turn_on forever.
"""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from src.fabric.contracts import DeviceObservation, Identifier, now
from src.fabric.registry import Registry
from src.runtime.primitives import Executor


class ExecutorRegistryPersistenceTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.reg = Registry()
        self.key = self.reg.upsert(
            [Identifier('tuya_id', 'dev-abc', True)], category='switch', label='Lampe Couloir',
            observations=[DeviceObservation('switch_1', False, 'TUYA_LOCAL', 'LAN', now(), True, 0.9)])
        self.reg.devices[self.key]['handles'] = {'TUYA_LOCAL': {'device_id': 'dev-abc'}}
        ctx = SimpleNamespace(
            fabric_registry=self.reg,
            fabric_snapshot=self.reg.snapshot(),
            fabric_lock=self.reg._lock,
            fabric_salt=b'0' * 16,
            session_journal=SimpleNamespace(
                path=str(Path(self.folder.name) / 's.json'), open_changes=lambda: []),
            android=None, relays=None, agent=None,
            fabric_adapters=lambda *a, **k: {})
        self.ex = Executor(ctx)
        self.ex._tuya = lambda key=None: object()   # handle resolution bypassed; command is mocked
        self.state = {'on': False, 'verified': True}

        def fake_command(handle, command, value=None, move_s=1.0):
            self.state['on'] = command == 'turn_on'
            return {'verified': self.state['verified'],
                    'status_before': {'switch_1': not self.state['on']},
                    'status_after': {'switch_1': self.state['on']}}

        patcher = mock.patch('src.adapters.tuya_local.command', side_effect=fake_command)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _fact(self):
        return self.reg.best_value(self.key, 'switch_1').value

    def test_verified_on_then_off_persist_into_registry(self):
        self.assertFalse(self._fact())
        out = self.ex.execute('tuya_command', self.key, {'command': 'turn_on'}, consent=True)
        self.assertEqual(out['state'], 'VERIFIED', out)
        self.assertTrue(self._fact())
        snap = self.reg.snapshot()
        dev = next(d for d in snap['devices'] if d['key'] == self.key)
        self.assertTrue(dev['facts']['switch_1']['value'])
        out = self.ex.execute('tuya_command', self.key, {'command': 'turn_off'}, consent=True)
        self.assertEqual(out['state'], 'VERIFIED', out)
        self.assertFalse(self._fact())

    def test_unverified_result_is_not_persisted(self):
        self.ex.execute('tuya_command', self.key, {'command': 'turn_on'}, consent=True)
        self.assertTrue(self._fact())
        self.state['verified'] = False
        out = self.ex.execute('tuya_command', self.key, {'command': 'turn_off'}, consent=True)
        self.assertEqual(out['state'], 'FAILED', out)
        self.assertTrue(self._fact())   # honest: unverified read-back never becomes a fact
        self.state['verified'] = None
        out = self.ex.execute('tuya_command', self.key, {'command': 'turn_off'}, consent=True)
        self.assertEqual(out['state'], 'EXECUTED_UNVERIFIED', out)
        self.assertTrue(self._fact())

    def test_best_value_same_second_newest_wins(self):
        ts = now()
        self.reg.observe(self.key, DeviceObservation('switch_1', True, 'TUYA_LOCAL', 'LAN', ts, True, 0.9))
        self.reg.observe(self.key, DeviceObservation(
            'switch_1', False, 'executor:tuya_command', 'LAN', ts, True, 0.9))
        self.assertFalse(self._fact())


if __name__ == '__main__':
    unittest.main()
