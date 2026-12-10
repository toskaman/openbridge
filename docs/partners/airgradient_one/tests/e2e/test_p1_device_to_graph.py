"""P1 - Device to graph (SIMULATED).

Chain: AirgradientOneEmulator -> AirgradientOne adapter -> ingest_airgradient_one -> Registry.snapshot().

Asserts what the mission requires: the device appears once, the capability set matches what the adapter
declares it can do, the raw serial is absent from the snapshot, the pseudonym is stable for a fixed salt
and differs for another salt, and the status is SIMULATED_VERIFIED. Trace: logs/p1_device_to_graph.jsonl.

Run from the repository root:
  PYTHONPATH=. PYTHONDONTWRITEBYTECODE=1 python -m pytest <abs>/audit/e2e/tests/test_p1_device_to_graph.py -q -p no:cacheprovider
"""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _trace import Trace  # noqa: E402

from src.adapters.airgradient_one import READ, AirgradientOne  # noqa: E402
from src.adapters.airgradient_one_emulator import AirgradientOneEmulator  # noqa: E402
from src.fabric.airgradient_one_ingest import ingest_airgradient_one  # noqa: E402
from src.fabric.discovery import ingest_mdns  # noqa: E402
from src.fabric.registry import Registry  # noqa: E402

SERIAL = 'ecda3b1eaaaf'
TRACE = Trace('p1_device_to_graph', 'P1 device -> graph')


class DeviceToGraph(unittest.TestCase):
    def setUp(self):
        self.emu = AirgradientOneEmulator(serialno=SERIAL, firmware='3.7.0')

    def _ingest(self, salt, allow_writes=False):
        dev = AirgradientOne(self.emu, allow_writes=allow_writes)
        registry = Registry()
        result = ingest_airgradient_one(registry, dev, salt, dev.read_serial())
        return registry, result, dev

    def test_device_appears_once_with_expected_capabilities_and_status(self):
        registry, result, dev = self._ingest(b'audit-salt', allow_writes=False)
        snapshot = registry.snapshot()
        TRACE.hop('emulator.state', payload=self.emu.get_measures_payload(), serial_present=True)
        TRACE.hop('adapter.facts', facts=dev.facts())
        TRACE.hop('ingest.result', result=result)
        TRACE.hop('registry.snapshot', devices=len(snapshot['devices']), links=len(snapshot['links']))

        self.assertEqual(result, {'status': 'OK', 'devices': 1, 'emulated': True})
        self.assertEqual(len(snapshot['devices']), 1, 'the device must appear exactly once')
        device = snapshot['devices'][0]

        # The read-only adapter declares exactly one capability, at status SIMULATED_VERIFIED.
        capabilities = {c['name']: c for c in device['capabilities']}
        self.assertEqual(set(capabilities), {'airgradient_status'})
        self.assertEqual(capabilities['airgradient_status']['level'], 'read')
        self.assertEqual(capabilities['airgradient_status']['status'], 'SIMULATED_VERIFIED')
        self.assertEqual(capabilities['airgradient_status']['via'], 'AIRGRADIENT_ONE')

        # The facts in the graph are exactly the adapter's facts, minus the serial.
        expected = {f['name'] for f in dev.facts()}
        self.assertEqual(set(device['facts']), expected)
        self.assertLessEqual(expected, set(READ))
        self.assertEqual(device['facts']['model']['value'], 'I-9PSL-DE')
        self.assertEqual(device['facts']['rco2']['value'], 612)
        self.assertTrue(all(f['verified'] for f in device['facts'].values()))

        # Link grants follow the read-only default.
        grants = [link['grants'] for link in snapshot['links'] if link['child'] == device['key']]
        self.assertEqual(grants, [['observe', 'read']])
        self.assertEqual(device['category'], 'sensor')
        self.assertEqual(device['label'], 'AirGradient ONE')

    def test_writable_adapter_adds_exactly_the_two_write_capabilities(self):
        registry, _result, _dev = self._ingest(b'audit-salt', allow_writes=True)
        snapshot = registry.snapshot()
        device = snapshot['devices'][0]
        names = {c['name'] for c in device['capabilities']}
        TRACE.hop('ingest.writable_capabilities', capabilities=sorted(names))
        self.assertEqual(names, {'airgradient_status', 'airgradient_setting', 'airgradient_command'})
        self.assertEqual({c['status'] for c in device['capabilities']}, {'SIMULATED_VERIFIED'})
        grants = [link['grants'] for link in snapshot['links'] if link['child'] == device['key']]
        self.assertEqual(grants, [['observe', 'read', 'control']])

    def test_raw_serial_absent_from_the_snapshot(self):
        registry, _result, _dev = self._ingest(b'audit-salt')
        snapshot = registry.snapshot()
        dumped = json.dumps(snapshot)
        TRACE.hop('snapshot.serial_scan', serial=SERIAL, found=SERIAL in dumped,
                  has_serialno='serialno' in dumped)
        self.assertNotIn(SERIAL, dumped)
        self.assertNotIn('serialno', dumped)
        self.assertEqual(snapshot['devices'][0]['identifier_kinds'], ['airgradient_serial'])
        for fact in snapshot['devices'][0]['facts']:
            self.assertNotIn('serial', fact.lower())

    def test_pseudonym_is_stable_for_one_salt_and_differs_for_another(self):
        first, _r1, _d1 = self._ingest(b'salt-alpha')
        second, _r2, _d2 = self._ingest(b'salt-alpha')
        other, _r3, _d3 = self._ingest(b'salt-beta')
        key_a = first.snapshot()['devices'][0]['key']
        key_b = second.snapshot()['devices'][0]['key']
        key_c = other.snapshot()['devices'][0]['key']
        TRACE.hop('pseudonym.stability',
                  key_salt_alpha_a=key_a, key_salt_alpha_b=key_b, key_salt_beta=key_c)
        self.assertEqual(key_a, key_b, 'same salt and same serial must settle on the same pseudonym')
        self.assertNotEqual(key_a, key_c, 'a different salt must produce a different pseudonym')

    def test_repeated_ingest_merges_into_one_device(self):
        registry, _result, dev = self._ingest(b'audit-salt')
        ingest_airgradient_one(registry, dev, b'audit-salt', SERIAL)
        ingest_airgradient_one(registry, dev, b'audit-salt', SERIAL)
        snapshot = registry.snapshot()
        TRACE.hop('registry.idempotent_ingest', devices=len(snapshot['devices']),
                  possible_duplicates=snapshot['possible_duplicates'])
        self.assertEqual(len(snapshot['devices']), 1)
        self.assertEqual(snapshot['possible_duplicates'], [])

    def test_ingest_reports_unavailable_instead_of_raising(self):
        class Broken:
            allow_writes = False

            def facts(self):
                raise OSError('timeout')

        result = ingest_airgradient_one(Registry(), Broken(), b'audit-salt', SERIAL)
        TRACE.hop('ingest.unavailable', result=result)
        self.assertEqual(result, {'status': 'UNAVAILABLE', 'detail': 'OSError'})

    def test_mdns_and_rest_paths_pseudonymise_the_same_serial_differently(self):
        """E2E-01: the two ingestion paths disagree on case, so one monitor becomes two devices.

        `ingest_airgradient_one` hashes the serial exactly as the adapter reports it
        (src/fabric/airgradient_one_ingest.py:20), while mDNS ingestion lowercases it
        (src/fabric/discovery.py:50). A device whose REST payload carries an upper-case serial is
        therefore recorded twice. This test pins the current behaviour; it asserts the defect, it does
        not endorse it.
        """
        emu = AirgradientOneEmulator(serialno='ECDA3B1EAAAF')
        dev = AirgradientOne(emu)
        registry = Registry()
        ingest_airgradient_one(registry, dev, b'salt', dev.read_serial())
        mdns_result = {'instances': [{
            'service': '_airgradient._tcp',
            'instance': 'airgradient_ecda3b1eaaaf._airgradient._tcp.local',
            'host': 'airgradient_ecda3b1eaaaf.local', 'port': 80,
            'addresses': ['192.168.1.42'], 'category': 'sensor',
            'txt': {'serialno': 'ecda3b1eaaaf', 'model': 'I-9PSL-DE'},
        }]}
        ingest_mdns(registry, mdns_result, b'salt')
        snapshot = registry.snapshot()
        TRACE.hop('finding.E2E-01', serial_as_reported='ECDA3B1EAAAF',
                  devices=len(snapshot['devices']), expected=1,
                  keys=[d['key'] for d in snapshot['devices']])
        self.assertEqual(len(snapshot['devices']), 2,
                         'E2E-01 reproduced: the same serial in two cases yields two graph devices')


if __name__ == '__main__':
    unittest.main()
