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


class RealTuyaShapeTests(unittest.TestCase):
    """The REAL tuya_local.command() shape (never a dict): status_after is None for
    tuya-switch-v1 (no vacuum_status DP -> verified via DP equality) or a scalar bool
    when a status DP exists. Proven live on W6 2026-12-22: VERIFIED receipts with
    after=None left the registry fact stale forever (CrowPanel toggle-once bug)."""

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.reg = Registry()
        self.key = self.reg.upsert(
            [Identifier('tuya_id', 'dev-real', True)], category='switch', label='Lampe Salon',
            observations=[DeviceObservation('switch_1', False, 'TUYA_LOCAL', 'LAN', now(), True, 0.9)])
        self.reg.devices[self.key]['handles'] = {'TUYA_LOCAL': {'device_id': 'dev-real'}}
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
        self.ex._tuya = lambda key=None: object()
        self.shape = {'mode': 'none', 'verified': True}

        def fake_command(handle, command, value=None, move_s=1.0):
            on = command == 'turn_on'
            after = None if self.shape['mode'] == 'none' else on  # scalar status DP value
            return {'verified': self.shape['verified'],
                    'status_before': not on, 'status_after': after}

        patcher = mock.patch('src.adapters.tuya_local.command', side_effect=fake_command)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _fact(self):
        return self.reg.best_value(self.key, 'switch_1').value

    def _source(self):
        dev = next(d for d in self.reg.snapshot()['devices'] if d['key'] == self.key)
        return dev['facts']['switch_1']['sources']

    def test_none_status_after_verified_persists_on_then_off(self):
        self.assertFalse(self._fact())
        out = self.ex.execute('tuya_command', self.key, {'command': 'turn_on'}, consent=True)
        self.assertEqual(out['state'], 'VERIFIED', out)
        self.assertTrue(self._fact())                       # RED before fix: stays False
        self.assertIn('executor:tuya_command', self._source())
        out = self.ex.execute('tuya_command', self.key, {'command': 'turn_off'}, consent=True)
        self.assertEqual(out['state'], 'VERIFIED', out)
        self.assertFalse(self._fact())

    def test_scalar_status_after_persists(self):
        self.shape['mode'] = 'scalar'
        out = self.ex.execute('tuya_command', self.key, {'command': 'turn_on'}, consent=True)
        self.assertEqual(out['state'], 'VERIFIED', out)
        self.assertTrue(self._fact())
        out = self.ex.execute('tuya_command', self.key, {'command': 'turn_off'}, consent=True)
        self.assertEqual(out['state'], 'VERIFIED', out)
        self.assertFalse(self._fact())

    def test_extract_guards_vacuum_reverted_and_unverified(self):
        ex = self.ex
        # Vacuum-shaped device: a scalar/None must never become a switch_1 fact.
        self.assertEqual(ex._extract_verified_facts(
            'tuya_command', {'command': 'clean'}, 'VERIFIED', True, True, {'vacuum_status'}), {})
        self.assertEqual(ex._extract_verified_facts(
            'tuya_command', {'command': 'turn_on'}, 'VERIFIED', None, True, {'vacuum_status'}), {})
        self.assertEqual(ex._extract_verified_facts(
            'tuya_command', {'command': 'turn_on'}, 'VERIFIED', True, True,
            {'vacuum_status', 'switch_1'}), {})
        # REVERTED with after=None: params hold the cancelled command, not the final state.
        self.assertEqual(ex._extract_verified_facts(
            'tuya_command', {'command': 'turn_on'}, 'REVERTED', None, True, {'switch_1'}), {})
        # REVERTED with a scalar read-back: the reverted value IS the final state.
        self.assertEqual(ex._extract_verified_facts(
            'tuya_command', {'command': 'turn_on'}, 'REVERTED', False, True, {'switch_1'}),
            {'switch_1': False})
        # Unverified / unverified-state never persist, whatever the shape.
        self.assertEqual(ex._extract_verified_facts(
            'tuya_command', {'command': 'turn_on'}, 'VERIFIED', None, False, {'switch_1'}), {})
        self.assertEqual(ex._extract_verified_facts(
            'tuya_command', {'command': 'turn_on'}, 'EXECUTED_UNVERIFIED', None, True, {'switch_1'}), {})


if __name__ == '__main__':
    unittest.main()
