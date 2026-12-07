"""Execute the 2,733-scenario interoperability matrix against the real adapters.

SIMULATED: all transports are in-process (FakeHA, loopback MQTT broker, in-memory
Tuya device). These tests prove adapter and routing behaviour, not physical
effects on hardware.

The scenarios themselves live in `scenario_matrix.py`; every row is executed by
one of the tests below. Failures are aggregated so one broken device/action does
not hide the rest of the matrix.
"""
import unittest
from types import SimpleNamespace

from src.adapters import mqtt as M
from src.adapters import tuya_local as T
from src.adapters.home_assistant import HABlocked, HAError, HomeAssistant
from src.adapters.sim_fleet import FakeHA, FakeTuyaDevice
from src.runtime.primitives import Executor
from tests.interop.scenario_matrix import FAULTS, build_scenarios, prepare_registry, summary
from tests.interop.sim_companion import FleetServer


class ScenarioInventory(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scenarios = build_scenarios()

    def test_thousands_of_deterministic_scenarios(self):
        self.assertGreaterEqual(len(self.scenarios), 2700)
        manifest = summary(self.scenarios)
        self.assertEqual(manifest['total'], len(self.scenarios))
        self.assertTrue(manifest['simulated'])
        self.assertGreaterEqual(manifest['suites']['ha'], 1700)
        self.assertGreaterEqual(manifest['suites']['intent'], 900)
        self.assertGreaterEqual(manifest['kinds']['value'], 1400)
        self.assertGreaterEqual(manifest['unique_texts'], 2400)
        self.assertGreaterEqual(manifest['suites']['fault'], 11)
        self.assertIn('policy', manifest['kinds'])
        self.assertIn('mqtt_facts', manifest['kinds'])
        self.assertIn('tuya_command', manifest['kinds'])

    def test_ids_are_unique_and_every_row_has_a_purpose(self):
        ids = [s['id'] for s in self.scenarios]
        self.assertEqual(len(ids), len(set(ids)))
        for s in self.scenarios:
            with self.subTest(id=s['id']):
                self.assertTrue(s['suite'])
                self.assertTrue(s['kind'])
                self.assertTrue(s['id'])


class AdapterMatrix(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fs = FleetServer()
        cls.ha = cls.fs.fleet.ha
        cls.meta = prepare_registry(cls.fs.registry)
        cls.key_by_entity = {d.get('ha_entity'): k for k, d in cls.fs.registry.devices.items()
                             if d.get('ha_entity')}
        cls.scenarios = build_scenarios()

    @classmethod
    def tearDownClass(cls):
        cls.fs.close()

    def test_ha_actions_values_and_exact_undo(self):
        failures = []
        rows = [s for s in self.scenarios if s['suite'] == 'ha' and s['kind'] in ('action', 'value')]
        for s in rows:
            try:
                result = self.ha.act(s['entity'], s['action'], s['value'])
                if not result.get('verified'):
                    failures.append((s['id'], 'not verified', result))
                    continue
                if result.get('reversible'):
                    undo = self.ha.undo(s['entity'])
                    if not undo.get('exact'):
                        failures.append((s['id'], 'undo not exact', undo))
            except Exception as e:  # noqa: BLE001 - aggregate the matrix instead of stopping at row 1
                failures.append((s['id'], type(e).__name__, str(e)))
        self.assertEqual(failures[:12], [], '%d/%d HA scenarios failed' % (len(failures), len(rows)))

    def test_ha_state_and_facts_are_readable(self):
        rows = [s for s in self.scenarios if s['kind'] == 'read']
        self.assertEqual(len(rows), 79)
        for s in rows:
            with self.subTest(id=s['id']):
                state = self.ha.state(s['entity'])
                self.assertEqual(state['entity_id'], s['entity'])
                self.assertTrue(self.ha.facts(s['entity']))

    def test_policy_refusals_change_nothing(self):
        rows = [s for s in self.scenarios if s['kind'] == 'policy']
        before = {e['entity_id']: (e['state'], dict(e['attributes']))
                  for e in self.ha.states()}
        failures = []
        for s in rows:
            try:
                self.ha.act(s['entity'], s['action'])
            except HABlocked as e:
                if s['reason'] not in str(e):
                    failures.append((s['id'], 'wrong reason', str(e)))
            except Exception as e:  # noqa: BLE001
                failures.append((s['id'], type(e).__name__, str(e)))
            else:
                failures.append((s['id'], 'was not blocked'))
        after = {e['entity_id']: (e['state'], dict(e['attributes']))
                 for e in self.ha.states()}
        self.assertEqual(failures, [])
        self.assertEqual(before, after)

    def test_mqtt_families_read_and_undo(self):
        by_family = {}
        for descriptor in self.fs.fleet.mqtt_descriptors:
            by_family.setdefault(descriptor['family'], []).append(descriptor)
        rows = [s for s in self.scenarios if s['suite'] == 'mqtt']
        self.assertEqual(len(rows), 26)
        failures = []
        for s in rows:
            try:
                dev = M.open_device(self.fs.fleet.mqtt, by_family[s['family']][s['index']])
                if s['kind'] == 'mqtt_facts':
                    if not dev.facts():
                        failures.append((s['id'], 'no facts'))
                else:
                    result = dev.set_reversible(s['setting'], s['value'])
                    if not result.get('verified'):
                        failures.append((s['id'], 'not verified', result))
                    elif not dev.undo(s['setting']).get('exact'):
                        failures.append((s['id'], 'undo not exact'))
            except Exception as e:  # noqa: BLE001
                failures.append((s['id'], type(e).__name__, str(e)))
        self.assertEqual(failures, [])

    def test_tuya_settings_and_typed_commands(self):
        vac = self.fs.fleet.tuyas[0]
        rows = [s for s in self.scenarios if s['suite'] == 'tuya']
        self.assertEqual(len(rows), 14)
        failures = []
        for s in rows:
            try:
                if s['kind'] == 'tuya_setting':
                    result = vac.set_reversible(s['setting'], s['value'])
                    if not result.get('verified') or not vac.undo(s['setting']).get('exact'):
                        failures.append((s['id'], 'setting/undo failed', result))
                else:
                    result = T.command(vac, s['action'], s['value'])
                    if result is None:
                        failures.append((s['id'], 'no result'))
            except Exception as e:  # noqa: BLE001
                failures.append((s['id'], type(e).__name__, str(e)))
        self.assertEqual(failures, [])

    def test_every_unique_ha_action_through_the_executor(self):
        """All 221 unique (entity, action) pairs, not just the adapter method, go through
        OpenBridge's consent, receipt and read-back layer; the 221 action rows are one per
        (entity, action), not duplicated per language."""
        ex = Executor(self.fs.server)
        setters = {'turn_on', 'turn_off', 'set_brightness', 'set_color_temp', 'set_color',
                   'set_volume', 'set_mute', 'set_temperature', 'set_mode', 'set_speed'}
        unique = {}
        for s in self.scenarios:
            if s['suite'] == 'ha' and s['kind'] == 'action':
                unique.setdefault((s['entity'], s['action']), s)
        self.assertGreaterEqual(len(unique), 220)
        failures = []
        for (entity, action), s in sorted(unique.items()):
            key = self.key_by_entity[entity]
            params = {'action': action}
            if action in setters and s['value'] is not None:
                params['value'] = s['value']
            if action == 'set_mode':
                params = {'action': action, 'mode': s['value']}
            try:
                result = ex.execute('ha_set' if action in setters else 'ha_command', key, params, consent=True)
                if result['state'] != 'VERIFIED':
                    failures.append((s['id'], result['state'], result['errors']))
                    continue
                if action in setters:
                    undo = ex.execute('ha_undo', key, {}, consent=True)
                    if undo['state'] != 'REVERTED':
                        failures.append((s['id'], 'undo', undo['state'], undo['errors']))
            except Exception as e:  # noqa: BLE001
                failures.append((s['id'], type(e).__name__, str(e)))
        self.assertEqual(failures[:12], [], '%d/%d unique HA actions failed' % (len(failures), len(unique)))

    def test_openbridge_executor_path_on_representative_rows(self):
        """The adapter matrix above calls the adapters directly; these rows go through
        OpenBridge's consent gate, receipt and read-back layer on real registered devices."""
        ex = Executor(self.fs.server)

        def key_for(domain):
            return next(k for k in self.key_by_entity.values()
                        if self.fs.registry.devices[k]['ha_entity'].split('.')[0] == domain)

        cases = [('ha_set', 'light', {'action': 'set_brightness', 'value': 40}),
                 ('ha_set', 'light', {'action': 'set_color_temp', 'value': 3000}),
                 ('ha_set', 'climate', {'action': 'set_temperature', 'value': 21}),
                 ('ha_set', 'media_player', {'action': 'set_volume', 'value': 30}),
                 ('ha_command', 'cover', {'action': 'open'}),
                 ('ha_command', 'lock', {'action': 'lock'}),
                 ('ha_command', 'vacuum', {'action': 'return_to_base'}),
                 ('read_facts', 'sensor', {})]
        for primitive, domain, params in cases:
            with self.subTest(primitive=primitive, domain=domain):
                key = key_for(domain)
                result = ex.execute(primitive, key, params, consent=True)
                self.assertEqual(result['state'], 'VERIFIED', result['errors'])
                self.assertTrue(result['verified'])
                if primitive == 'ha_set':
                    undo = ex.execute('ha_undo', key, {}, consent=True)
                    self.assertEqual(undo['state'], 'REVERTED', undo['errors'])

        light = key_for('light')
        refused = ex.execute('ha_set', light, {'action': 'turn_on'}, consent=False)
        self.assertEqual(refused['state'], 'BLOCKED')
        self.assertIn('CONSENT_REQUIRED', refused['errors'][0])

    def test_name_order_reaches_an_mqtt_light_and_exact_undo(self):
        """The intent rows use Home Assistant devices; this row proves the same quick
        resolver and Executor contract also reach an MQTT-only light."""
        from src.runtime import device_names as DN
        key, device = next((k, d) for k, d in self.fs.registry.devices.items()
                           if d.get('category') == 'light' and not d.get('ha_entity'))
        device['aliases'] = ['the interoperability test lamp']
        device['room'] = None
        doc = DN.quick_intent(self.fs.server, 'turn on the interoperability test lamp', 'en')
        self.assertEqual((doc or {}).get('status'), 'resolved')
        self.assertEqual(doc['skill_id'], 'home.turn_on')
        self.assertEqual(doc['targets'], [{'kind': 'device', 'ref': key}])
        ex = Executor(self.fs.server)
        self.assertEqual(ex.execute('mqtt_set', key, {'action': 'turn_on'}, consent=True)['state'], 'VERIFIED')
        self.assertEqual(ex.execute('mqtt_undo', key, {}, consent=True)['state'], 'REVERTED')

    def test_french_and_english_name_orders_never_misroute(self):
        from src.runtime import device_names as DN
        rows = [s for s in self.scenarios if s['suite'] == 'intent']
        self.assertGreaterEqual(len(rows), 900)
        self.assertIsNone(DN.quick_intent(self.fs.server, 'turn on the bedroom van', 'en'))  # never a fan via one letter
        failures = []
        for s in rows:
            try:
                doc = DN.quick_intent(self.fs.server, s['text'], s['lang'])
                if s['kind'] == 'intent':
                    if not doc or doc.get('status') != 'resolved':
                        failures.append((s['id'], 'not resolved', doc))
                        continue
                    if doc.get('skill_id') != s['expected']:
                        failures.append((s['id'], 'wrong skill', doc.get('skill_id')))
                    if doc.get('targets') != [{'kind': 'device', 'ref': self.key_by_entity[s['target']]}]:
                        failures.append((s['id'], 'wrong target', doc.get('targets')))
                else:
                    if doc is None:
                        continue
                    if doc.get('status') == 'resolved':
                        if doc.get('skill_id') != s['expected']:
                            failures.append((s['id'], 'wrong generic skill', doc.get('skill_id')))
                        elif doc.get('targets') != [{'kind': 'device', 'ref': self.key_by_entity[s['target']]}]:
                            failures.append((s['id'], 'wrong generic target', doc.get('targets')))
                    elif doc.get('status') == 'needs_clarification':
                        if doc.get('targets'):
                            failures.append((s['id'], 'clarification must not target', doc.get('targets')))
                    elif doc.get('status') != 'unsupported':
                        failures.append((s['id'], 'unexpected status', doc.get('status')))
            except Exception as e:  # noqa: BLE001
                failures.append((s['id'], type(e).__name__, str(e)))
        self.assertEqual(failures[:12], [], '%d/%d intent scenarios failed' % (len(failures), len(rows)))


class FaultMatrix(unittest.TestCase):
    """Execute every FAULTS row from its own transport, operation and mode.

    The row is the test input: changing an operation or mode changes what is
    exercised, and an unsupported combination fails instead of silently passing.
    """

    @classmethod
    def setUpClass(cls):
        cls.rows = [s for s in build_scenarios() if s['suite'] == 'fault']

    def test_every_fault_row_never_claims_success(self):
        self.assertGreaterEqual(len(FAULTS), 11)
        self.assertEqual(len(self.rows), len(FAULTS))
        self.assertEqual(
            {row['fault']: (row['transport'], row['operation'], row['mode']) for row in self.rows},
            {row[0]: (row[1], row[2], row[3]) for row in FAULTS},
            'fault scenarios must carry the exact FAULTS transport/operation/mode, not just the id',
        )
        self.assertEqual(len(self.rows), len({row['fault'] for row in self.rows}))
        runners = {'home_assistant': self._run_ha,
                   'mqtt': self._run_mqtt,
                   'tuya': self._run_tuya}
        for row in self.rows:
            with self.subTest(fault=row['fault'], transport=row['transport'],
                              operation=row['operation'], mode=row['mode']):
                self.assertEqual(row['expected'], 'failed')
                runner = runners.get(row['transport'])
                if runner is None:
                    self.fail('unsupported fault transport %r' % row['transport'])
                with FleetServer() as fs:
                    runner(fs, row)

    def _assert_failed(self, receipt):
        self.assertEqual(receipt['state'], 'FAILED')
        self.assertFalse(receipt['verified'])

    def _run_ha(self, fs, row):
        op, mode = row['operation'], row['mode']
        key = next(k for k, d in fs.registry.devices.items()
                   if d.get('ha_entity') == 'light.sim_light_00')
        if mode == 'down':
            class Outage(FakeHA):
                def http(self, method, url, token, body=None, timeout=None):
                    raise HAError('simulated Home Assistant outage')

            transport = Outage()
            ha = HomeAssistant(FakeHA.BASE, FakeHA.TOKEN, http=transport.http,
                               poll_s=0, verify_s=0.01, windows={})
            ctx = SimpleNamespace(fabric_registry=fs.registry,
                                  fabric_adapters=lambda providers=None: {'home_assistant': ha})
            if op == 'read':
                with self.assertRaises(HAError):
                    ha.state('light.sim_light_00')
                self._assert_failed(Executor(ctx).execute('read_facts', key, {}, consent=True))
                return
            if op == 'act':
                before = transport._entities['light.sim_light_00']['state']
                with self.assertRaises(HAError):
                    ha.act('light.sim_light_00', 'turn_on')
                self.assertEqual(transport._entities['light.sim_light_00']['state'], before)
                self._assert_failed(Executor(ctx).execute('ha_set', key, {'action': 'turn_on'}, consent=True))
                return
            self.fail('unsupported Home Assistant fault operation %r' % op)
        if mode == 'stale':
            if op != 'act':
                self.fail('unsupported Home Assistant stale operation %r' % op)

            class Stale(FakeHA):
                def _service(self, domain, service, data):
                    return self._entity(data)  # pretend success, change nothing

            transport = Stale()
            before = transport._entities['light.sim_light_00']['state']
            ha = HomeAssistant(FakeHA.BASE, FakeHA.TOKEN, http=transport.http,
                               poll_s=0, verify_s=0.01, windows={})
            result = ha.act('light.sim_light_00', 'turn_on')
            self.assertIs(result['verified'], False)
            self.assertEqual(transport._entities['light.sim_light_00']['state'], before)
            ctx = SimpleNamespace(fabric_registry=fs.registry,
                                  fabric_adapters=lambda providers=None: {'home_assistant': ha})
            self._assert_failed(Executor(ctx).execute('ha_set', key, {'action': 'turn_on'}, consent=True))
            return
        self.fail('unsupported Home Assistant fault mode %r' % mode)

    def _run_mqtt(self, fs, row):
        op, mode = row['operation'], row['mode']
        if mode != 'down':
            self.fail('unsupported MQTT fault mode %r' % mode)
        desc = next(d for d in fs.fleet.mqtt_descriptors if d['family'] == 'tasmota')
        dev = M.open_device(fs.fleet.mqtt, desc)
        key = next(k for k, d in fs.registry.devices.items()
                   if (d.get('mqtt') or {}).get('family') == 'tasmota'
                   and d['mqtt'].get('topic') == desc.get('topic'))
        mkey = '%s|%s' % (desc['family'], desc.get('topic'))
        fs.server.mqtt_gateway.devices = {mkey: (fs.fleet.mqtt, dev)}
        fs.server.mqtt_gateway.undo_stack = {mkey: ['power']}
        if op == 'read':
            fs.fleet.mqtt.close()
            with self.assertRaises(M.MqttError):
                dev.facts()
            self._assert_failed(Executor(fs.server).execute('read_facts', key, {}, consent=True))
            return
        if op not in ('act', 'undo'):
            self.fail('unsupported MQTT fault operation %r' % op)
        power = {f['name']: f['value'] for f in dev.facts()}.get('power')
        online = dev.set_reversible('power', 'off' if power == 'on' else 'on')
        self.assertIs(online['verified'], True)
        fs.fleet.mqtt.close()
        if op == 'undo':
            with self.assertRaises(M.MqttError):
                dev.undo('power')
            self._assert_failed(Executor(fs.server).execute('mqtt_undo', key, {}, consent=True))
            return
        dev._before.clear()  # the failed Undo keeps its pending restore; test a fresh offline write
        with self.assertRaises(M.MqttError):
            dev.set_reversible('power', 'on')
        self._assert_failed(Executor(fs.server).execute('mqtt_set', key, {'action': 'turn_on'}, consent=True))

    def _run_tuya(self, fs, row):
        op, mode = row['operation'], row['mode']
        vac = fs.fleet.tuyas[0]
        vac_key = next(k for k, d in fs.registry.devices.items() if d['category'] == 'vacuum')
        if mode == 'down':
            def offline():
                raise OSError('simulated Tuya device offline')

            vac._factory = offline
            if op == 'read':
                with self.assertRaises(OSError):
                    vac.facts()
                self._assert_failed(Executor(fs.server).execute('read_facts', vac_key, {}, consent=True))
                return
            if op == 'setting':
                with self.assertRaises(OSError):
                    vac.set_reversible('suction', 'strong')
                self._assert_failed(Executor(fs.server).execute(
                    'tuya_setting', vac_key, {'setting': 'suction', 'value': 'strong'}, consent=True))
                return
            if op == 'command':
                with self.assertRaises(OSError):
                    T.command(vac, 'start')
                self._assert_failed(Executor(fs.server).execute(
                    'tuya_command', vac_key, {'command': 'start'}, consent=True))
                return
            self.fail('unsupported Tuya fault operation %r' % op)
        if mode == 'stale':
            if op not in ('setting', 'command'):
                self.fail('unsupported Tuya stale operation %r' % op)

            class StaleTuya(FakeTuyaDevice):
                def set_value(self, dp, value):
                    return None  # device acknowledges the write but never applies it

            fake = StaleTuya()
            stale = T.TuyaVacuum({'device_id': 'sim-tuya-stale', 'ip': '127.0.0.1',
                                  'local_key': '0' * 16, 'version': '3.4'},
                                 device_factory=lambda: fake)
            ctx = SimpleNamespace(fabric_registry=fs.registry,
                                  fabric_adapters=lambda providers=None: {'tuya': stale})
            if op == 'setting':
                result = stale.set_reversible('suction', 'strong')
                self.assertIs(result['verified'], False)
                self.assertEqual(result['after'], result['before'])
                stale._before.clear()  # the failed setting keeps its pending restore; exercise a fresh attempt
                self._assert_failed(Executor(ctx).execute(
                    'tuya_setting', vac_key, {'setting': 'suction', 'value': 'strong'}, consent=True))
                return
            result = T.command(stale, 'start')
            self.assertIs(result['verified'], False)
            stale._before.clear()  # the failed command keeps its pending restore; exercise a fresh attempt
            self._assert_failed(Executor(ctx).execute(
                'tuya_command', vac_key, {'command': 'start'}, consent=True))
            return
        self.fail('unsupported Tuya fault mode %r' % mode)


if __name__ == '__main__':
    unittest.main()
