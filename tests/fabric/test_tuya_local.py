"""Tuya vacuum, owner-linked local protocol (SIMULATED_VERIFIED with a fake device; no real robot in CI)."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from src.adapters import tuya_local as t
from src.fabric import capability_explorer
from src.fabric.discovery import ingest_tuya
from src.fabric.registry import Registry
from src.runtime.primitives import Executor

LINK = {'device_id': 'bfxxxxxxxxxxxxxxxxxxds', 'ip': '192.168.1.25', 'local_key': 'k' * 16, 'version': '3.4'}
SWITCH_LINK = {'schema': 2, 'profile': 'tuya-switch-v1', 'device_id': 'bfswitch000000000001',
               'ip': '192.168.1.42', 'local_key': 's' * 16, 'version': '3.3', 'label': 'Lampe salon'}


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

    def test_switch_profile_facts_reversible_and_undo(self):
        dev = ProfileDev({'1': False, '9': 0})
        t._sleep = lambda s: None
        sw = t.build_tuya_device(SWITCH_LINK, device_factory=lambda: dev)
        self.assertIsInstance(sw, t.TuyaSwitch)
        self.assertIsInstance(sw, t.TuyaDevice)
        self.assertEqual(sw.profile_id, 'tuya-switch-v1')
        self.assertEqual(sw.category, 'switch')
        self.assertEqual(sw.label, 'Lampe salon')
        default_sw = t.build_tuya_device({k: v for k, v in SWITCH_LINK.items() if k != 'label'}, device_factory=lambda: dev)
        self.assertEqual(default_sw.label, 'Smart socket / switch (Tuya)')

        facts = {f['name']: (f['value'], f['unit']) for f in sw.facts()}
        self.assertEqual(facts, {'switch_1': (False, ''), 'countdown_s': (0, 's')})

        changed = sw.set_reversible('switch_1', True)
        self.assertEqual((changed['before'], changed['after'], changed['verified']), (False, True, True))
        self.assertEqual(dev.sets, [(1, True)])

        undone = sw.undo('switch_1')
        self.assertEqual((undone['restored'], undone['exact']), (False, True))
        self.assertEqual(dev.dps['1'], False)

        # Int 1/0 must never sneak past boolean allowlist (True, False).
        for bad in (1, 0, 'on', None):
            with self.subTest(bad=bad), self.assertRaises(t.TuyaBlocked):
                sw.set_reversible('switch_1', bad)

    def test_switch_commands_boolean_verification(self):
        dev = ProfileDev({'1': False, '9': 0})
        t._sleep = lambda s: None
        sw = t.TuyaSwitch(SWITCH_LINK, device_factory=lambda: dev)

        on_res = t.command(sw, 'turn_on')
        self.assertEqual(dev.sets[-1], (1, True))
        self.assertTrue(on_res['value'])
        self.assertTrue(on_res['verified'])
        self.assertIsNone(on_res['status_before'])
        self.assertIsNone(on_res['status_after'])

        off_res = t.command(sw, 'turn_off')
        self.assertEqual(dev.sets[-1], (1, False))
        self.assertFalse(off_res['value'])
        self.assertTrue(off_res['verified'])

        # If the device does not reflect the target boolean, verified must be False.
        stuck = StatusDev({'dps': {'1': True, '9': 0}})
        sw_stuck = t.TuyaSwitch(SWITCH_LINK, device_factory=lambda: stuck)
        self.assertFalse(t.command(sw_stuck, 'turn_off')['verified'])

        for name, val in (('turn_on', False), ('turn_on', 1), ('turn_off', True), ('dock', None)):
            with self.subTest(name=name, val=val), self.assertRaises(t.TuyaBlocked):
                t.command(sw, name, val)

    def test_switch_countdown_range_validation(self):
        dev = ProfileDev({'1': True, '9': 0})
        t._sleep = lambda s: None
        sw = t.TuyaSwitch(SWITCH_LINK, device_factory=lambda: dev)

        r = sw.set_reversible('countdown_s', 300)
        self.assertEqual((r['before'], r['after'], r['verified']), (0, 300, True))
        self.assertTrue(sw.undo('countdown_s')['exact'])

        r_max = sw.set_reversible('countdown_s', 86400)
        self.assertTrue(r_max['verified'])
        self.assertTrue(sw.undo('countdown_s')['exact'])

        dev.sets.clear()
        for bad in (-1, 86401, True, False, '60', 3.5, None):
            with self.subTest(bad=bad), self.assertRaises(t.TuyaBlocked):
                sw.set_reversible('countdown_s', bad)
        self.assertEqual(dev.sets, [])

        for bad_range in (('range', 10, 5), ('range', True, 10), ('range', 0, False), ('range', 0), ('range', '0', 10)):
            bad_profile = {
                'read': {'9': 'countdown_s'}, 'units': {}, 'writable': {'countdown_s': ('9', bad_range)},
                'commands': {}, 'expect_status': {}, 'busy': (),
            }
            with self.subTest(bad_range=bad_range), mock.patch.dict(t.PROFILES, {'bad-range': bad_profile}):
                with self.assertRaises(t.TuyaBlocked):
                    t.validate_profile('bad-range')

    def test_owner_links_schema_2_and_3_and_build(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'tuya.json'
            self.assertEqual(t.owner_links(p), [])

            # Schema 2 switch-only
            p.write_text(json.dumps(SWITCH_LINK), encoding='utf-8')
            links = t.owner_links(p)
            self.assertEqual(len(links), 1)
            self.assertEqual(links[0]['profile'], 'tuya-switch-v1')
            self.assertEqual(links[0]['label'], 'Lampe salon')
            self.assertEqual(t.owner_link(p)['device_id'], SWITCH_LINK['device_id'])

            # Schema 3 multi-device: switch listed first, vacuum second -> owner_link prefers vacuum
            vac_entry = dict(LINK, profile='tuya-vacuum-v1', label='Aspirateur')
            sw_entry = {k: v for k, v in SWITCH_LINK.items() if k != 'schema'}
            p.write_text(json.dumps({'schema': 3, 'devices': [sw_entry, vac_entry]}), encoding='utf-8')
            links = t.owner_links(p)
            self.assertEqual(len(links), 2)
            self.assertEqual([l['profile'] for l in links], ['tuya-switch-v1', 'tuya-vacuum-v1'])
            self.assertEqual(t.owner_link(p)['profile'], 'tuya-vacuum-v1')
            built = [t.build_tuya_device(l, device_factory=FakeDev) for l in links]
            self.assertIsInstance(built[0], t.TuyaSwitch)
            self.assertIsInstance(built[1], t.TuyaVacuum)

            # Schema 3 switches only -> owner_link falls back to first device
            sw2 = dict(sw_entry, device_id='bfswitch000000000002', ip='192.168.1.43')
            p.write_text(json.dumps({'schema': 3, 'devices': [sw_entry, sw2]}), encoding='utf-8')
            self.assertEqual(t.owner_link(p)['device_id'], sw_entry['device_id'])

    def test_ingest_tuya_multi_devices_and_error_isolation(self):
        v = vac()
        sw_dev = ProfileDev({'1': True, '9': 60})
        sw = t.build_tuya_device(SWITCH_LINK, device_factory=lambda: sw_dev)
        reg = Registry()

        res = ingest_tuya(reg, [v, sw], b's')
        self.assertEqual(res, {'status': 'OK', 'devices': 2})
        by_cat = {d['category']: d for d in reg.devices.values()}
        self.assertEqual(set(by_cat), {'vacuum', 'switch'})
        self.assertEqual(by_cat['vacuum']['handles'], {'TUYA_LOCAL': v.device_id})
        self.assertEqual(by_cat['switch']['handles'], {'TUYA_LOCAL': sw.device_id})
        self.assertEqual(by_cat['switch']['label'], 'Lampe salon')

        def _obs_value(v):
            if hasattr(v, 'value'):
                return v.value
            if isinstance(v, dict):
                if 'value' in v:
                    return v['value']
                if v:
                    return _obs_value(next(iter(v.values())))
            if isinstance(v, (list, tuple)) and v:
                return _obs_value(v[-1])
            return v

        raw_obs = by_cat['switch']['observations']
        if isinstance(raw_obs, dict):
            sw_obs = {(k[0] if isinstance(k, tuple) else k): _obs_value(v) for k, v in raw_obs.items()}
        else:
            sw_obs = {o.key: o.value for o in raw_obs}
        self.assertEqual(sw_obs['tuya_profile'], 'tuya-switch-v1')
        self.assertTrue(sw_obs['switch_1'])
        self.assertEqual(sw_obs['countdown_s'], 60)

        def _cap_names(entry):
            caps = entry['capabilities']
            items = caps.values() if isinstance(caps, dict) else caps
            names = set()
            for c in items:
                if hasattr(c, 'name'):
                    names.add(c.name)
                elif isinstance(c, dict) and 'name' in c:
                    names.add(c['name'])
                elif isinstance(c, dict):
                    for inner in c.values():
                        if hasattr(inner, 'name'):
                            names.add(inner.name)
                        elif isinstance(inner, dict) and 'name' in inner:
                            names.add(inner['name'])
            if not names and isinstance(caps, dict):
                names = {k[0] if isinstance(k, tuple) else k for k in caps.keys()}
            return names

        sw_caps = _cap_names(by_cat['switch'])
        vac_caps = _cap_names(by_cat['vacuum'])
        self.assertIn('tuya_switch_control', sw_caps)
        self.assertNotIn('robot_control', sw_caps)
        self.assertIn('robot_control', vac_caps)

        # Error in one device must not block ingestion of the healthy device.
        broken = t.TuyaVacuum(LINK, device_factory=lambda: StatusDev(error=RuntimeError('offline')))
        reg2 = Registry()
        partial = ingest_tuya(reg2, [broken, sw], b's')
        self.assertEqual(partial['status'], 'OK')
        self.assertEqual(partial['devices'], 1)
        self.assertEqual(len(partial['errors']), 1)
        self.assertEqual(len(reg2.devices), 1)

    def test_capability_explorer_switch_and_vacuum(self):
        devices = [
            {'key': 'vac-1', 'category': 'vacuum', 'label': 'Robot vacuum (Tuya)',
             'observations': [{'key': 'tuya_profile', 'value': 'tuya-vacuum-v1'}]},
            {'key': 'sw-1', 'category': 'switch', 'label': 'Lampe salon',
             'observations': [{'key': 'tuya_profile', 'value': 'tuya-switch-v1'}]},
        ]
        links = [
            {'parent': 'pc', 'child': 'vac-1', 'grants': ['observe', 'read', 'control']},
            {'parent': 'pc', 'child': 'sw-1', 'grants': ['observe', 'read', 'control']},
        ]
        explored = capability_explorer.explore(devices, links, {}, fingerprints={'vac-1': 'fp-v', 'sw-1': 'fp-s'})
        by_key = {d['key']: d for d in explored['devices']}
        sw_caps = by_key['sw-1']['capabilities']
        cmds = {c['args'].get('command'): c for c in sw_caps if c['primitive_id'] == 'tuya_command'}
        settings = {c['args'].get('setting'): c for c in sw_caps if c['primitive_id'] == 'tuya_setting'}
        self.assertEqual(set(cmds), {'turn_on', 'turn_off'})
        self.assertEqual(cmds['turn_on']['status'], 'READY')
        self.assertEqual(settings['switch_1']['widget'], 'button')
        self.assertEqual(settings['switch_1']['prompt']['options'], [True, False])
        self.assertEqual(settings['countdown_s']['widget'], 'slider')
        self.assertEqual(settings['countdown_s']['range'], [0, 86400])
        self.assertIn('tuya_undo', {c['primitive_id'] for c in sw_caps})

        layout = capability_explorer.draft_layout(explored)
        self.assertTrue(any(w['kind'] == 'slider' and w['args'] == {'setting': 'countdown_s'} for w in layout['widgets']))

        # Alias _vacuum_caps remains usable
        vac_caps = capability_explorer._vacuum_caps(devices[0], {'control'}, 'fp-v')
        self.assertTrue(any(c['args'].get('command') == 'dock' for c in vac_caps))

    def test_a_device_that_changed_address_is_followed_only_when_it_answers_there(self):
        import tempfile
        from pathlib import Path
        robot = {'schema': 2, 'profile': 'tuya-vacuum-v1', 'device_id': 'robot', 'ip': '192.168.1.25', 'local_key': 'k' * 16, 'version': '3.4'}
        plug = {**robot, 'profile': 'tuya-switch-v1', 'device_id': 'plug', 'ip': '192.168.1.50', 'version': '3.1', 'label': 'Hall'}
        asked = []

        def device(link):
            asked.append(link['ip'])
            return SimpleNamespace(status=lambda: {'dps': {'1': True}} if link['ip'] in answering else {'Error': 'Unreachable'})

        def heard(**ips):
            return lambda timeout: [{'device_id': k, 'ip': v} for k, v in ips.items()]

        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / 'tuya.json'
            t.save_links([robot, plug], p)
            before, answering = t.owner_links(p), set()
            self.assertEqual(t.relocate_links(p, scan=heard(robot='192.168.1.26', other='192.168.1.9'), device_factory=device), [])
            self.assertEqual(t.owner_links(p), before, 'no answer there: nothing changes')
            answering = {'192.168.1.26', '192.168.1.50', '8.8.8.8'}
            asked.clear()
            self.assertEqual(t.relocate_links(p, scan=heard(robot='8.8.8.8', plug='192.168.1.50'), device_factory=device), [])
            self.assertEqual(asked, [], 'neither a public address nor an unchanged one is contacted')
            self.assertEqual(t.relocate_links(p, scan=heard(robot='192.168.1.26'), device_factory=device), ['tuya-vacuum-v1'])
            self.assertEqual(t.owner_links(p), [{**before[0], 'ip': '192.168.1.26'}, before[1]], 'the key and the other link are kept')

    def test_scan_lan_decodes_and_deduplicates(self):
        packets = [
            (b'pkt1', ('192.168.1.42', 6667)),
            (b'pkt1-dup', ('192.168.1.42', 6667)),
            (b'pkt2', ('192.168.1.50', 6667)),
        ]
        decoded = {
            b'pkt1': json.dumps({'gwId': 'bfdev1', 'ip': '192.168.1.42', 'version': '3.3',
                                 'productKey': 'pk1', 'active': 2, 'encrypt': True}),
            b'pkt1-dup': json.dumps({'gwId': 'bfdev1', 'ip': '192.168.1.42', 'version': '3.3',
                                     'productKey': 'pk1', 'active': 2, 'encrypt': True}),
            b'pkt2': json.dumps({'gwId': 'bfdev2', 'ip': '192.168.1.50', 'version': '3.4',
                                 'productKey': 'pk2', 'active': 2, 'encrypt': True}),
        }

        class FakeSock:
            def __init__(self, *args, **kwargs):
                self.closed = False
            def setsockopt(self, *a): pass
            def setblocking(self, flag): pass
            def bind(self, addr): pass
            def recvfrom(self, n):
                return packets.pop(0)
            def close(self):
                self.closed = True

        fake_mod = SimpleNamespace(decrypt_udp=lambda data: decoded[data])
        calls = {'n': 0}

        def fake_select(rlist, wlist, xlist, timeout):
            calls['n'] += 1
            return ([rlist[0]] if packets else [], [], [])

        times = iter([0.0, 0.01, 0.02, 0.03, 1.0])
        with mock.patch.dict('sys.modules', {'tinytuya': fake_mod}), \
                mock.patch.object(t.socket, 'getaddrinfo', return_value=[(2, 2, 0, '', ('192.168.1.10', 0))]), \
                mock.patch.object(t.socket, 'socket', side_effect=FakeSock), \
                mock.patch.object(t.select, 'select', side_effect=fake_select), \
                mock.patch.object(t.time, 'monotonic', side_effect=lambda: next(times, 1.0)):
            found = t.scan_lan(timeout=0.5)

        self.assertEqual(len(found), 2)
        self.assertEqual([d['device_id'] for d in found], ['bfdev1', 'bfdev2'])
        self.assertEqual(set(found[0]), {'device_id', 'ip', 'version', 'product_key', 'active', 'encrypt'})
        self.assertEqual(found[0]['ip'], '192.168.1.42')
        self.assertEqual(found[1]['version'], '3.4')

    def test_primitives_switch_and_multi_device_resolution(self):
        v = vac()
        sw_dev = ProfileDev({'1': False, '9': 0})
        t._sleep = lambda s: None
        sw = t.build_tuya_device(SWITCH_LINK, device_factory=lambda: sw_dev)
        reg = Registry()
        self.assertEqual(ingest_tuya(reg, [v, sw], b's'), {'status': 'OK', 'devices': 2})

        vac_key = next(k for k, d in reg.devices.items() if d['category'] == 'vacuum')
        sw_key = next(k for k, d in reg.devices.items() if d['category'] == 'switch')
        self.assertEqual(reg.devices[vac_key]['handles'], {'TUYA_LOCAL': v.device_id})
        self.assertEqual(reg.devices[sw_key]['handles'], {'TUYA_LOCAL': sw.device_id})

        c = SimpleNamespace(
            fabric_registry=reg,
            fabric_snapshot=reg.snapshot(),
            fabric_adapters=lambda p=None: {'tuya': [v, sw]},
        )
        ex = Executor(c)

        # read_facts routes each device_key to its own TuyaDevice
        vac_facts = ex.execute('read_facts', vac_key, {})
        self.assertEqual(vac_facts['state'], 'VERIFIED')
        self.assertIn('battery_level', repr(vac_facts))
        self.assertNotIn('switch_1', repr(vac_facts))

        sw_facts = ex.execute('read_facts', sw_key, {})
        self.assertEqual(sw_facts['state'], 'VERIFIED')
        self.assertIn('switch_1', repr(sw_facts))
        self.assertIn('countdown_s', repr(sw_facts))
        self.assertNotIn('battery_level', repr(sw_facts))

        # tuya_command turn_on / turn_off on switch requires consent and verifies read-back
        self.assertEqual(ex.execute('tuya_command', sw_key, {'command': 'turn_on'})['state'], 'BLOCKED')
        r_on = ex.execute('tuya_command', sw_key, {'command': 'turn_on'}, consent=True)
        self.assertEqual((r_on['state'], r_on['verified']), ('VERIFIED', True))
        self.assertTrue(sw_dev.dps['1'])
        self.assertEqual(FakeDev.sets, [])

        r_off = ex.execute('tuya_command', sw_key, {'command': 'turn_off'}, consent=True)
        self.assertEqual((r_off['state'], r_off['verified']), ('VERIFIED', True))
        self.assertFalse(sw_dev.dps['1'])

        # Vacuum-only command rejected on switch
        self.assertEqual(ex.execute('tuya_command', sw_key, {'command': 'dock'}, consent=True)['state'], 'BLOCKED')

        # tuya_setting switch_1 + tuya_undo on switch
        self.assertEqual(ex.execute('tuya_setting', sw_key, {'setting': 'switch_1', 'value': True})['state'], 'BLOCKED')
        r_set = ex.execute('tuya_setting', sw_key, {'setting': 'switch_1', 'value': True}, consent=True)
        self.assertEqual((r_set['state'], r_set['before'], r_set['after'], r_set['verified']), ('VERIFIED', False, True, True))
        self.assertTrue(sw_dev.dps['1'])
        r_undo = ex.execute('tuya_undo', sw_key, {'setting': 'switch_1'}, consent=True)
        self.assertEqual((r_undo['state'], r_undo['after'], r_undo['verified']), ('REVERTED', False, True))
        self.assertFalse(sw_dev.dps['1'])

        # tuya_setting countdown_s + tuya_undo on switch
        r_cd = ex.execute('tuya_setting', sw_key, {'setting': 'countdown_s', 'value': 120}, consent=True)
        self.assertEqual((r_cd['state'], r_cd['before'], r_cd['after'], r_cd['verified']), ('VERIFIED', 0, 120, True))
        r_cd_undo = ex.execute('tuya_undo', sw_key, {'setting': 'countdown_s'}, consent=True)
        self.assertEqual((r_cd_undo['state'], r_cd_undo['after'], r_cd_undo['verified']), ('REVERTED', 0, True))

        # Vacuum primitives still resolve to the vacuum inside the same multi-device list
        r_vac = ex.execute('tuya_setting', vac_key, {'setting': 'suction', 'value': 'gentle'}, consent=True)
        self.assertEqual((r_vac['state'], r_vac['before'], r_vac['after']), ('VERIFIED', 'strong', 'gentle'))
        self.assertEqual(ex.execute('tuya_undo', vac_key, {'setting': 'suction'}, consent=True)['state'], 'REVERTED')

        # Unlinked handle raises NOT_LINKED even when another Tuya device is linked
        ex_only_vac = Executor(SimpleNamespace(
            fabric_registry=reg,
            fabric_snapshot=reg.snapshot(),
            fabric_adapters=lambda p=None: {'tuya': [v]},
        ))
        r_missing = ex_only_vac.execute('tuya_command', sw_key, {'command': 'turn_on'}, consent=True)
        self.assertEqual(r_missing['state'], 'BLOCKED')
        self.assertIn('NOT_LINKED', r_missing['errors'][0])


if __name__ == '__main__':
    unittest.main()
