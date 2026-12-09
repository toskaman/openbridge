"""Tuya vacuum, owner-linked local protocol (SIMULATED_VERIFIED with a fake device; no real robot in CI)."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from src.adapters import tuya_local as t
from src.fabric.discovery import ingest_tuya
from src.fabric.registry import Registry
from src.runtime.primitives import Executor

LINK = {'device_id': 'bfxxxxxxxxxxxxxxxxxxds', 'ip': '192.168.1.25', 'local_key': 'k' * 16, 'version': '3.4'}


class FakeDev:
    dps = {'5': 'charging', '6': 87, '14': 'strong', '104': 'vol_normal', '7': 90}
    sets = []
    def set_socketTimeout(self, s): pass
    def set_socketRetryLimit(self, n): pass
    def status(self): return {'dps': dict(FakeDev.dps)}
    def set_value(self, dp, v):
        FakeDev.sets.append((dp, v)); FakeDev.dps[str(dp)] = v


class StatusDev:
    """A device factory returning one canned status, or raising one canned exception."""
    def __init__(self, status=None, error=None):
        self._status, self._error, self.sets = status, error, []
    def set_socketTimeout(self, s): pass
    def set_socketRetryLimit(self, n): pass
    def status(self):
        if self._error is not None:
            raise self._error
        return self._status
    def set_value(self, dp, v): self.sets.append((dp, v))


class ProfileDev:
    """A mutable fake device for a profile that uses different DP numbers."""
    def __init__(self, dps):
        self.dps, self.sets = dict(dps), []
    def set_socketTimeout(self, s): pass
    def set_socketRetryLimit(self, n): pass
    def status(self): return {'dps': dict(self.dps)}
    def set_value(self, dp, v):
        self.sets.append((dp, v)); self.dps[str(dp)] = v


def vac():
    FakeDev.dps = {'5': 'charging', '6': 87, '14': 'strong', '104': 'vol_normal', '7': 90}; FakeDev.sets = []
    v = t.TuyaVacuum(LINK, device_factory=FakeDev); t._sleep = lambda s: None
    return v


class Tuya(unittest.TestCase):
    def tearDown(self):
        import time; t._sleep = time.sleep

    def test_owner_link_file(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'tuya.json'
            self.assertIsNone(t.owner_link(p))
            p.write_text(json.dumps(LINK), encoding='utf-8')
            legacy = t.owner_link(p)
            self.assertEqual(legacy['ip'], '192.168.1.25')
            self.assertEqual(legacy['profile'], 'tuya-vacuum-v1')
            self.assertNotIn('schema', legacy)
            p.write_text(json.dumps(dict(LINK, schema=2, profile='tuya-vacuum-v1')), encoding='utf-8')
            selected = t.owner_link(p)
            self.assertEqual((selected['schema'], selected['profile']), (2, 'tuya-vacuum-v1'))
            p.write_text(json.dumps(dict(LINK, local_key='short')), encoding='utf-8'); self.assertIsNone(t.owner_link(p))
        with self.assertRaises(t.TuyaBlocked):
            t.TuyaVacuum(None)

    def test_legacy_link_uses_v1_profile(self):
        v = t.TuyaVacuum(LINK, device_factory=FakeDev)
        self.assertEqual(v.profile_id, 'tuya-vacuum-v1')
        self.assertIs(v.profile, t.PROFILES['tuya-vacuum-v1'])

    def test_schema_2_known_profile_is_selected(self):
        link = dict(LINK, schema=2, profile='tuya-vacuum-v1')
        v = t.TuyaVacuum(link, device_factory=FakeDev)
        self.assertEqual(v.profile_id, 'tuya-vacuum-v1')
        self.assertEqual({f['name'] for f in v.facts()}, {'battery_level', 'main_brush_life', 'suction', 'volume', 'vacuum_status'})

    def test_schema_2_missing_profile_is_rejected(self):
        for link in (dict(LINK, schema=2), dict(LINK, schema=2, profile=None), dict(LINK, schema=2, profile='')):
            with self.subTest(link=link):
                with self.assertRaises(t.TuyaBlocked) as e:
                    t.TuyaVacuum(link, device_factory=FakeDev)
                self.assertIn('profile', str(e.exception).lower())

    def test_schema_2_unknown_profile_is_rejected(self):
        link = dict(LINK, schema=2, profile='not-a-real-profile')
        with self.assertRaises(t.TuyaBlocked) as e:
            t.TuyaVacuum(link, device_factory=FakeDev)
        self.assertIn('Unknown Tuya profile', str(e.exception))

    def test_incomplete_profile_is_rejected(self):
        incomplete = dict(t.PROFILES['tuya-vacuum-v1'])
        del incomplete['commands']
        with mock.patch.dict(t.PROFILES, {'incomplete': incomplete}):
            with self.assertRaises(t.TuyaBlocked) as e:
                t.TuyaVacuum(dict(LINK, schema=2, profile='incomplete'), device_factory=FakeDev)
        self.assertIn('incomplete', str(e.exception))

    def test_mismatched_profile_absent_setting_or_command_is_rejected(self):
        empty = {'read': {}, 'units': {}, 'writable': {}, 'commands': {}, 'expect_status': {}, 'busy': ()}
        FakeDev.sets = []
        with mock.patch.dict(t.PROFILES, {'test-empty': empty}):
            v = t.TuyaVacuum(dict(LINK, schema=2, profile='test-empty'), device_factory=FakeDev)
            with self.assertRaises(t.TuyaBlocked):
                v.set_reversible('suction', 'gentle')
            with self.assertRaises(t.TuyaBlocked):
                t.command(v, 'start')
        self.assertEqual(FakeDev.sets, [])

    def test_non_numeric_dp_is_rejected_before_selection(self):
        for section in ('read', 'writable', 'commands'):
            malformed = dict(t.PROFILES['tuya-vacuum-v1'])
            malformed[section] = dict(malformed[section])
            if section == 'read':
                malformed[section]['x'] = 'battery_level'
            elif section == 'writable':
                malformed[section]['suction'] = ('x', ('gentle',))
            else:
                malformed[section]['start'] = ('x', (True,))
            with self.subTest(section=section), mock.patch.dict(t.PROFILES, {'bad-dp': malformed}):
                with self.assertRaises(t.TuyaBlocked) as e:
                    t.TuyaVacuum(dict(LINK, schema=2, profile='bad-dp'), device_factory=FakeDev)
                self.assertIn('malformed', str(e.exception))

    def test_malformed_profile_allowlist_is_rejected_before_selection(self):
        malformed = dict(t.PROFILES['tuya-vacuum-v1'])
        malformed['writable'] = {'suction': ('14',)}
        with mock.patch.dict(t.PROFILES, {'malformed': malformed}):
            with self.assertRaises(t.TuyaBlocked) as e:
                t.TuyaVacuum(dict(LINK, schema=2, profile='malformed'), device_factory=FakeDev)
        self.assertIn('malformed', str(e.exception))

    def test_profile_without_status_dp_is_rejected_before_action(self):
        profile = dict(t.PROFILES['tuya-vacuum-v1'])
        profile['read'] = {dp: name for dp, name in profile['read'].items() if name != 'vacuum_status'}
        FakeDev.sets = []
        with mock.patch.dict(t.PROFILES, {'no-status': profile}):
            v = t.TuyaVacuum(dict(LINK, schema=2, profile='no-status'), device_factory=FakeDev)
            with self.assertRaises(t.TuyaBlocked):
                v.set_reversible('suction', 'gentle')
            with self.assertRaises(t.TuyaBlocked):
                t.command(v, 'start')
        self.assertEqual(FakeDev.sets, [])

    def test_profile_dps_drive_status_verification_and_move_stop(self):
        profile = {
            'read': {'1': 'vacuum_status', '10': 'suction'},
            'units': {},
            'writable': {'suction': ('10', ('gentle', 'normal', 'strong'))},
            'commands': {
                'start': ('9', (True,)),
                'dock': ('7', ('chargego',)),
                'move': ('8', ('forward', 'backward', 'turn_left', 'turn_right', 'stop')),
            },
            'expect_status': {'start': None, 'dock': ('docked',)},
            'busy': ('cleaning',),
        }
        dev = ProfileDev({'1': 'cleaning', '10': 'strong'})
        t._sleep = lambda seconds: None
        with mock.patch.dict(t.PROFILES, {'alternate': profile}):
            v = t.TuyaVacuum(dict(LINK, schema=2, profile='alternate'), device_factory=lambda: dev)
            with self.assertRaises(t.TuyaBlocked):
                v.set_reversible('suction', 'gentle')
            self.assertEqual(dev.sets, [])              # status DP 1 says busy; no fixed DP 5

            dev.dps['1'] = 'charging'
            changed = v.set_reversible('suction', 'gentle')
            self.assertEqual((changed['before'], changed['after']), ('strong', 'gentle'))
            self.assertEqual(dev.sets, [(10, 'gentle')])

            self.assertTrue(t.command(v, 'start')['verified'])   # DP 9 is the start DP
            self.assertEqual(dev.sets[-1], (9, True))

            dev.dps['1'] = 'docked'
            self.assertTrue(t.command(v, 'dock')['verified'])     # profile status is DP 1
            self.assertEqual(dev.sets[-1], (7, 'chargego'))

            dev.dps['1'] = 'charging'
            moved = t.command(v, 'move', 'forward', move_s=0.2)
            self.assertEqual(dev.sets[-2:], [(8, 'forward'), (8, 'stop')])
            self.assertTrue(moved['auto_stopped'])

    def _assert_invalid_key_message(self, message):
        for part in ('dev.tuya_link', '--config', '--no-cloud', 'restart OpenBridge', 'TROUBLESHOOTING'):
            self.assertIn(part, message)
        self.assertLessEqual(len(message), 160)   # Executor and discovery cap the detail at 160

    def test_invalid_key_status_codes_raise_actionable_error(self):
        for code, error in (('904', 'Unexpected Payload from Device'),
                            ('914', 'Check device key or version')):
            with self.subTest(code=code):
                v = t.TuyaVacuum(LINK, device_factory=lambda: StatusDev(
                    {'Err': code, 'Error': error, 'Payload': 'encrypted-payload'}))
                with self.assertRaises(t.TuyaInvalidKey) as e:
                    v.dps()
                self.assertIsInstance(e.exception, t.TuyaBlocked)
                self._assert_invalid_key_message(str(e.exception))
                self.assertNotIn('encrypted-payload', str(e.exception))

    def test_invalid_key_text_without_code_is_detected(self):
        for error in ('Invalid Key', 'InvalidKey', 'invalid_key', 'invalid-key',
                      'Check device key or version'):
            with self.subTest(error=error):
                v = t.TuyaVacuum(LINK, device_factory=lambda: StatusDev({'Error': error}))
                with self.assertRaises(t.TuyaInvalidKey) as e:
                    v.dps()
                self._assert_invalid_key_message(str(e.exception))

    def test_invalid_key_exception_is_translated(self):
        class InvalidKey(Exception):
            pass
        for error in (InvalidKey('device rejected the key'), RuntimeError('invalid_key'),
                      RuntimeError('Check device key or version')):
            with self.subTest(error=type(error).__name__):
                v = t.TuyaVacuum(LINK, device_factory=lambda: StatusDev(error=error))
                with self.assertRaises(t.TuyaInvalidKey) as e:
                    v.dps()
                self._assert_invalid_key_message(str(e.exception))

    def test_unrelated_status_exception_still_propagates(self):
        v = t.TuyaVacuum(LINK, device_factory=lambda: StatusDev(error=RuntimeError('offline')))
        with self.assertRaises(RuntimeError) as e:
            v.dps()
        self.assertIs(type(e.exception), RuntimeError)

    def test_generic_no_status_is_not_invalid_key(self):
        for status in ({'Err': '905', 'Error': 'Network Error: Device Unreachable'},
                       {'Error': 'Unexpected Payload from Device'}):
            with self.subTest(status=status):
                v = t.TuyaVacuum(LINK, device_factory=lambda: StatusDev(status))
                with self.assertRaises(OSError) as e:
                    v.dps()
                self.assertNotIsInstance(e.exception, t.TuyaInvalidKey)

    def test_valid_status_is_unchanged(self):
        self.assertEqual(t.TuyaVacuum(LINK, device_factory=FakeDev).dps()['6'], 87)

    def test_discovery_reports_invalid_key_remedy(self):
        reg = Registry()
        v = t.TuyaVacuum(LINK, device_factory=lambda: StatusDev(
            {'Err': '904', 'Error': 'Unexpected Payload from Device', 'Payload': 'encrypted-payload'}))
        r = ingest_tuya(reg, v, b's')
        self.assertEqual(r['status'], 'UNAVAILABLE')
        self.assertIn('--no-cloud', r['detail'])
        self.assertIn('restart OpenBridge', r['detail'])
        self.assertLessEqual(len(r['detail']), 160)
        self.assertNotIn('encrypted-payload', r['detail'])

    def test_read_facts_reports_full_remedy(self):
        v = vac(); reg = Registry()
        ingest_tuya(reg, v, b's')
        key = next(iter(reg.devices))
        v._factory = lambda: StatusDev(
            {'Err': '904', 'Error': 'Unexpected Payload from Device', 'Payload': 'encrypted-payload'})
        c = SimpleNamespace(fabric_registry=reg, fabric_snapshot=reg.snapshot(), fabric_adapters=lambda p=None: {'tuya': v})
        r = Executor(c).execute('read_facts', key, {})
        self.assertEqual(r['state'], 'FAILED')
        for part in ('TuyaInvalidKey', '--no-cloud', 'restart OpenBridge'):
            self.assertIn(part, r['errors'][0])

    def test_undo_checks_key_before_writing(self):
        dev = StatusDev({'Err': '904', 'Error': 'Unexpected Payload from Device'})
        v = t.TuyaVacuum(LINK, device_factory=lambda: dev)
        v._before['suction'] = 'strong'
        with self.assertRaises(t.TuyaInvalidKey):
            v.undo('suction')
        self.assertEqual(dev.sets, [])

    def test_missing_reversible_dp_blocks_before_write(self):
        dev = StatusDev({'dps': {'5': 'charging', '6': 87}})
        v = t.TuyaVacuum(LINK, device_factory=lambda: dev)
        with self.assertRaises(t.TuyaBlocked) as e:
            v.set_reversible('suction', 'gentle')
        self.assertIn('not reported', str(e.exception))
        self.assertEqual(dev.sets, [])

    def test_facts_and_reversible_setting(self):
        v = vac()
        names = {f['name']: f['value'] for f in v.facts()}
        self.assertEqual(names['battery_level'], 87)
        r = v.set_reversible('suction', 'gentle')
        self.assertEqual((r['before'], r['after'], r['verified']), ('strong', 'gentle', True))
        u = v.undo('suction')
        self.assertTrue(u['exact']); self.assertEqual(FakeDev.dps['14'], 'strong')
        with self.assertRaises(t.TuyaBlocked):
            v.undo('suction')

    def test_second_change_refused_while_restore_pending(self):
        v = vac()
        v.set_reversible('suction', 'gentle')
        with self.assertRaises(t.TuyaBlocked) as e:
            v.set_reversible('suction', 'strong')
        self.assertIn('pending restore', str(e.exception))
        v.undo('suction')   # undo-first discipline: change works again after
        v.set_reversible('suction', 'gentle')
        self.assertEqual(FakeDev.dps['14'], 'gentle')

    def test_restart_loses_pending_restore(self):
        v = vac()
        v.set_reversible('suction', 'gentle')
        fresh = t.TuyaVacuum(LINK, device_factory=FakeDev)  # new process, same robot
        with self.assertRaises(t.TuyaBlocked) as e:
            fresh.undo('suction')
        self.assertIn('nothing to undo', str(e.exception))

    def test_inexact_restore_is_not_reverted(self):
        v = vac()
        v.set_reversible('suction', 'gentle')
        real_status = FakeDev.status
        FakeDev.status = lambda self: {'dps': dict(FakeDev.dps, **{'14': 'wrong'})}
        try:
            u = v.undo('suction')
        finally:
            FakeDev.status = real_status
        self.assertFalse(u['exact'])
        # Pending restore kept for retry; primitive level reports RESTORE_NOT_EXACT.
        self.assertIn('suction', v._before)

    def test_primitive_inexact_restore_blocked_with_code(self):
        v = vac(); reg = Registry()
        ingest_tuya(reg, v, b's')
        key = next(iter(reg.devices))
        c = SimpleNamespace(fabric_registry=reg, fabric_snapshot=reg.snapshot(), fabric_adapters=lambda p=None: {'tuya': v})
        ex = Executor(c)
        ex.execute('tuya_setting', key, {'setting': 'volume', 'value': 'vol_mute'}, consent=True)
        real_status = FakeDev.status
        FakeDev.status = lambda self: {'dps': dict(FakeDev.dps, **{'104': 'vol_high'})}
        try:
            r = ex.execute('tuya_undo', key, {'setting': 'volume'}, consent=True)
        finally:
            FakeDev.status = real_status
        self.assertEqual(r['state'], 'BLOCKED')
        self.assertIn('RESTORE_NOT_EXACT', r['errors'][0])

    def test_full_control_commands(self):
        v = vac()
        r = t.command(v, 'move', 'forward', move_s=10)
        self.assertEqual(FakeDev.sets[-2:], [(4, 'forward'), (4, 'stop')])     # auto-stop, capped duration
        self.assertTrue(r['auto_stopped']); self.assertFalse(r['reversible'])
        t.command(v, 'start'); self.assertEqual(FakeDev.sets[-1], (2, True))
        FakeDev.dps['5'] = 'goto_charge'
        self.assertTrue(t.command(v, 'dock')['verified'])
        self.assertTrue(t.command(v, 'water_level', 'high')['verified'])
        self.assertIsNone(t.command(v, 'seek')['verified'])
        for name, val in (('move', 'jump'), ('mode', 'turbo'), ('format', None)):
            with self.subTest(name=name), self.assertRaises(t.TuyaBlocked):
                t.command(v, name, val)
        with self.assertRaises(t.TuyaBlocked):
            t.refuse_dp(2)

    def test_bad_values_blocked_before_sending(self):
        v = vac()
        for s, val in (('mode', 'smart'), ('suction', 'turbo'), ('power', True)):
            with self.subTest(s=s), self.assertRaises(t.TuyaBlocked):
                v.set_reversible(s, val)
        FakeDev.dps['5'] = 'cleaning'
        with self.assertRaises(t.TuyaBlocked):
            v.set_reversible('volume', 'vol_mute')
        self.assertEqual(FakeDev.sets, [])

    def test_graph_and_primitives(self):
        v = vac(); reg = Registry()
        self.assertEqual(ingest_tuya(reg, v, b's')['status'], 'OK')
        key, dev = next(iter(reg.devices.items()))
        self.assertEqual(dev['category'], 'vacuum')
        self.assertEqual(dev['handles'], {'TUYA_LOCAL': 'tuya-local'})
        self.assertNotIn('bfxx', repr(reg.snapshot()))
        c = SimpleNamespace(fabric_registry=reg, fabric_snapshot=reg.snapshot(), fabric_adapters=lambda p=None: {'tuya': v})
        ex = Executor(c)
        self.assertEqual(ex.execute('read_facts', key, {})['state'], 'VERIFIED')
        self.assertEqual(ex.execute('tuya_setting', key, {'setting': 'volume', 'value': 'vol_mute'})['state'], 'BLOCKED')
        r = ex.execute('tuya_setting', key, {'setting': 'volume', 'value': 'vol_mute'}, consent=True)
        self.assertEqual((r['state'], r['before'], r['after']), ('VERIFIED', 'vol_normal', 'vol_mute'))
        r = ex.execute('tuya_undo', key, {'setting': 'volume'}, consent=True)
        self.assertEqual((r['state'], r['verified']), ('REVERTED', True))
        self.assertEqual(ex.execute('tuya_command', key, {'command': 'seek'})['state'], 'BLOCKED')
        self.assertEqual(ex.execute('tuya_command', key, {'command': 'seek'}, consent=True)['state'], 'EXECUTED_UNVERIFIED')


if __name__ == '__main__':
    unittest.main()
