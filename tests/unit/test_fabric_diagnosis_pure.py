"""Pure deterministic tests for src.runtime.fabric_diagnosis.diagnose (no I/O, no clock)."""
import unittest

from src.runtime.fabric_diagnosis import diagnose


def cap(name, status, level='read'):
    return {'name': name, 'status': status, 'level': level}


def by_name(findings):
    return {f['name']: f for f in findings}


class FabricDiagnosisPure(unittest.TestCase):
    def test_none_and_empty_snapshot_are_graph_empty(self):
        for snap in (None, {}):
            with self.subTest(snap=snap):
                out = diagnose(snap)
                self.assertEqual(out, [{'name': 'graph', 'value': 'empty', 'unit': '',
                                        'source': 'no discovery yet', 'kind': 'OBSERVED',
                                        'basis': '', 'level': 'warning'}])

    def test_ble_ok_has_no_unreachable_or_unavailable_findings(self):
        out = diagnose({'providers': {'ble': {'status': 'OK'}}, 'devices': []})
        f = by_name(out)
        self.assertEqual(f['provider_ble']['value'], 'OK')
        self.assertEqual(f['provider_ble']['source'], 'discovery report')
        self.assertEqual(f['ble_relay_candidates']['value'], 0)
        self.assertEqual(f['devices_with_verified_reversible_control']['value'], 0)
        self.assertNotIn('pc_bluetooth', f)
        self.assertNotIn('ble_unreachable', f)
        self.assertNotIn('ble_via_relay_possible', f)

    def test_providers_sorted_and_missing_status_defaults_ok(self):
        out = diagnose({'providers': {'lan': {}, 'ble': {'status': 'OK'}}, 'devices': []})
        self.assertEqual([f['name'] for f in out[:2]], ['provider_ble', 'provider_lan'])
        self.assertEqual(out[1]['value'], 'OK')

    def test_ble_down_reports_pc_bluetooth_unavailable(self):
        f = by_name(diagnose({'providers': {'ble': {'status': 'DOWN'}}, 'devices': []}))
        self.assertEqual(f['provider_ble']['value'], 'DOWN')
        self.assertEqual(f['pc_bluetooth'], {'name': 'pc_bluetooth', 'value': 'unavailable', 'unit': '',
                                             'source': 'provider_ble', 'kind': 'OBSERVED',
                                             'basis': '', 'level': 'info'})

    def test_no_ble_and_no_relay_device_is_ble_unreachable(self):
        f = by_name(diagnose({'providers': {}, 'devices': []}))
        self.assertEqual(f['ble_unreachable']['value'], True)
        self.assertEqual(f['ble_unreachable']['kind'], 'INFERRED')
        self.assertEqual(f['ble_unreachable']['level'], 'warning')
        self.assertEqual(f['ble_unreachable']['basis'],
                         'no local adapter and no relay-capable device: BLE devices cannot be observed')

    def test_proven_ble_relay_allows_via_relay(self):
        snap = {'providers': {}, 'devices': [{'label': 'Phone', 'capabilities': [
            cap('ble_relay', 'REAL_HARDWARE_VERIFIED')]}]}
        f = by_name(diagnose(snap))
        self.assertEqual(f['ble_relay_candidates']['value'], 1)
        self.assertEqual(f['ble_via_relay_possible']['kind'], 'INFERRED')
        self.assertEqual(f['ble_via_relay_possible']['level'], 'info')
        self.assertEqual(f['ble_via_relay_possible']['basis'],
                         'PC has no usable Bluetooth; 1 Android device(s) with BLE can relay (1 already proven)')

    def test_unproven_ble_relay_counts_zero_proven(self):
        snap = {'providers': {'ble': {'status': 'DOWN'}}, 'devices': [{'label': 'Phone', 'capabilities': [
            cap('ble_relay', 'IMPLEMENTED_UNVERIFIED')]}]}
        f = by_name(diagnose(snap))
        self.assertEqual(f['ble_relay_candidates']['value'], 1)
        self.assertIn('(0 already proven)', f['ble_via_relay_possible']['basis'])

    def test_mixed_snapshot_degraded_blocked_duplicates_and_control(self):
        snap = {'providers': {'lan': {'status': 'OK'}, 'ble': {'status': 'OK'}},
                'devices': [{'label': 'TV', 'capabilities': [
                    cap('media_control', 'REAL_HARDWARE_VERIFIED', 'write'),
                    cap('inspect', 'BLOCKED', 'read')]}],
                'possible_duplicates': ['a', 'b']}
        routes = [{'status': 'STALE'}, {'status': 'OK'}, {'status': 'OFFLINE'}]
        f = by_name(diagnose(snap, routes, {'pending_transactions': ['t1', 't2']}))
        self.assertEqual(f['relay_routes_degraded']['value'], 2)
        self.assertEqual(f['relay_routes_degraded']['kind'], 'INFERRED')
        self.assertEqual(f['relay_routes_degraded']['level'], 'warning')
        self.assertEqual(f['blocked_capabilities']['value'], 1)
        self.assertEqual(f['blocked_capabilities']['level'], 'warning')
        self.assertEqual(f['possible_duplicates']['value'], 2)
        self.assertEqual(f['possible_duplicates']['level'], 'info')
        self.assertEqual(f['devices_with_verified_reversible_control']['value'], 1)
        self.assertEqual(f['unverified_transactions']['value'], 2)
        self.assertEqual(f['unverified_transactions']['basis'],
                         'actions ended without verification; inspect before further changes')

    def test_no_pending_transactions_no_unverified_finding(self):
        snap = {'providers': {'ble': {'status': 'OK'}}, 'devices': []}
        for recovery in (None, {}, {'pending_transactions': []}):
            with self.subTest(recovery=recovery):
                self.assertNotIn('unverified_transactions', by_name(diagnose(snap, (), recovery)))

    def test_control_requires_write_or_restore_and_verified(self):
        snap = {'providers': {'ble': {'status': 'OK'}}, 'devices': [
            {'label': 'ReadOnly', 'capabilities': [cap('inspect', 'REAL_HARDWARE_VERIFIED', 'read')]},
            {'label': 'WriteUnverified', 'capabilities': [cap('media_control', 'IMPLEMENTED_UNVERIFIED', 'write')]},
            {'label': 'RestoreVerified', 'capabilities': [cap('media_control', 'REAL_HARDWARE_VERIFIED', 'restore')]},
        ]}
        f = by_name(diagnose(snap))
        self.assertEqual(f['devices_with_verified_reversible_control']['value'], 1)

    def test_no_duplicates_no_duplicates_finding(self):
        f = by_name(diagnose({'providers': {'ble': {'status': 'OK'}}, 'devices': []}))
        self.assertNotIn('possible_duplicates', f)
        self.assertNotIn('relay_routes_degraded', f)
        self.assertNotIn('blocked_capabilities', f)

    def test_capability_missing_level_raises_keyerror(self):
        snap = {'providers': {'ble': {'status': 'OK'}}, 'devices': [{'label': 'TV', 'capabilities': [
            {'name': 'inspect', 'status': 'OK'}]}]}
        with self.assertRaises(KeyError):
            diagnose(snap)


if __name__ == '__main__':
    unittest.main()
