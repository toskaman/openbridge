"""Audit tests for the AirGradient <-> Home Assistant interoperability routes (R1-R4) and the entity/day mapping.

SIMULATED throughout: a loopback fake Home Assistant (ha_fake.FakeHA), a fake AirGradient reading, and the
OpenBridge server bound to 127.0.0.1. No Home Assistant instance, no MQTT broker and no AirGradient hardware.
"""
import csv
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent  # the airgradient_one dossier root
sys.path.insert(0, str(HERE))

from ha_fake import FakeHA, TOKEN, default_states, entity  # noqa: E402

from src import airquality  # noqa: E402
from src.adapters import home_assistant as HA  # noqa: E402
from src.adapters import mqtt as MQTT  # noqa: E402
from src.airquality import AirQualityMonitor  # noqa: E402
from src.fabric.home_assistant_ingest import ingest_home_assistant  # noqa: E402
from src.fabric.registry import Registry  # noqa: E402

# The payload the AirGradient documentation publishes for a ONE (firmware 3.7.0), verbatim, with the serial
# replaced by the example serial used in the same documentation (knowledge base, MQTT configuration guide).
AG_PAYLOAD = {
    'pm01': 0, 'pm02': 0, 'pm10': 0,
    'pm01Standard': 0, 'pm02Standard': 0, 'pm10Standard': 0,
    'pm003Count': 129.83, 'pm005Count': 116.17, 'pm01Count': 18.17, 'pm02Count': 2.33,
    'pm50Count': 0.33, 'pm10Count': 0.33,
    'pm02Compensated': 0, 'atmp': 26.61, 'atmpCompensated': 26.61,
    'rhum': 42.91, 'rhumCompensated': 42.91, 'rco2': 397.33,
    'tvocIndex': 98.83, 'tvocRaw': 30777.58, 'noxIndex': 1, 'noxRaw': 15251,
    'boot': 4, 'bootCount': 4, 'wifi': -47, 'ledMode': 'iaqs',
    'serialno': '34b7daa16674', 'firmware': '3.7.0', 'model': 'I-9PSL',
}
SERIAL = AG_PAYLOAD['serialno']
# Every field the AirGradient MQTT guide documents for an I-9PSL, plus the two it documents as always present.
DOCUMENTED_KEYS = set(AG_PAYLOAD) - {'serialno'}
# The seven entities the R&D brief asks for, with the unit and device_class each one must carry.
WANTED = {
    'pm02': ('µg/m³', 'pm25'),
    'rco2': ('ppm', 'carbon_dioxide'),
    'atmp': ('°C', 'temperature'),
    'rhum': ('%', 'humidity'),
    'tvocIndex': (None, None),
    'noxIndex': (None, None),
    'pm003Count': ('#/dL', None),
}


def yaml_subset(text):
    """Parse the YAML subset used by the two deliverable files (block mappings, one list level, inline lists).

    Deliberately strict: an input this cannot parse raises instead of returning a partial document, so the
    audit never validates a file it silently misread.
    """
    lines = []
    for raw in text.splitlines():
        if not raw.strip() or raw.lstrip().startswith('#'):
            continue
        lines.append((len(raw) - len(raw.lstrip(' ')), raw.strip()))

    def split_kv(s):
        k, _, v = s.partition(':')
        if not _:
            raise ValueError('not a key: value line: %r' % s)
        return k.strip(), v.strip()

    def scalar(v):
        if v.startswith('"') and v.endswith('"') and len(v) >= 2:
            return v[1:-1]
        if v.startswith("'") and v.endswith("'") and len(v) >= 2:
            return v[1:-1]
        if v.startswith('[') and v.endswith(']'):
            inner = v[1:-1].strip()
            return [x.strip().strip('"\'') for x in inner.split(',')] if inner else []
        if re.fullmatch(r'-?\d+', v):
            return int(v)
        return v

    pos = {'i': 0}

    def parse_block(indent):
        container = None
        while pos['i'] < len(lines):
            ind, line = lines[pos['i']]
            if ind < indent:
                break
            if ind > indent:
                raise ValueError('unexpected indent at %r' % line)
            if line.startswith('- '):
                if container is None:
                    container = []
                if not isinstance(container, list):
                    raise ValueError('list item inside a mapping at %r' % line)
                item = {}
                container.append(item)
                key, val = split_kv(line[2:])
                pos['i'] += 1
                item[key] = parse_block(ind + 2) if val == '' else scalar(val)
                # Sibling keys of the same list item sit at ind + 2 without a dash.
                while pos['i'] < len(lines) and lines[pos['i']][0] == ind + 2                         and not lines[pos['i']][1].startswith('- '):
                    sib = lines[pos['i']][0]
                    k, v = split_kv(lines[pos['i']][1])
                    pos['i'] += 1
                    item[k] = parse_block(sib + 2) if v == '' else scalar(v)
                continue
            if container is None:
                container = {}
            if not isinstance(container, dict):
                raise ValueError('mapping line inside a list at %r' % line)
            key, val = split_kv(line)
            pos['i'] += 1
            container[key] = parse_block(indent + 2) if val == '' else scalar(val)
        return container

    doc = parse_block(0)
    return doc


def value_json_keys(entry):
    return re.findall(r'value_json\.([A-Za-z0-9_]+)', entry.get('value_template') or '')


class AirGradientPayload(unittest.TestCase):
    """R2/R3 payload contract: what the monitor publishes, and what OpenBridge keeps of it."""

    def test_openbridge_parsing_drops_the_fields_it_does_not_allowlist(self):
        from src.adapters.airgradient_one import parse_measures
        got = parse_measures(AG_PAYLOAD)
        self.assertEqual(got, {'pm01': 0, 'pm02': 0, 'pm10': 0, 'pm02Compensated': 0, 'rco2': 397.33,
                               'tvocIndex': 98.83, 'noxIndex': 1, 'atmp': 26.61, 'atmpCompensated': 26.61,
                               'rhum': 42.91, 'rhumCompensated': 42.91, 'wifi': -47, 'boot': 4,
                               'firmware': '3.7.0', 'model': 'I-9PSL', 'ledMode': 'iaqs'})
        for dropped in ('pm003Count', 'pm005Count', 'pm01Count', 'pm02Count', 'pm50Count', 'pm10Count',
                        'pm01Standard', 'pm02Standard', 'pm10Standard', 'tvocRaw', 'noxRaw', 'bootCount',
                        'serialno'):
            with self.subTest(dropped=dropped):
                self.assertNotIn(dropped, got)

    def test_mqtt_payload_parser_matches_the_local_api(self):
        from src.adapters.airgradient_one import parse_mqtt_payload
        raw = json.dumps(AG_PAYLOAD).encode()
        self.assertEqual(parse_mqtt_payload(raw), parse_mqtt_payload(json.dumps(AG_PAYLOAD)))

    def test_topic_shape(self):
        topic = 'airgradient/readings/%s' % SERIAL
        self.assertRegex(SERIAL, r'^[0-9a-f]{12}$')
        self.assertEqual(topic.split('/'), ['airgradient', 'readings', SERIAL])
        self.assertTrue(MQTT.filter_match('airgradient/readings/+', topic))
        self.assertFalse(MQTT.filter_match('airgradient/readings/+', 'airgradient/readings/x/y'))


class HomeAssistantYaml(unittest.TestCase):
    """R2 deliverable validation: the YAML must only reference fields the payload really carries."""

    @classmethod
    def setUpClass(cls):
        cls.manual = yaml_subset((ROOT / 'tests' / 'homeassistant' / 'ha_airgradient_mqtt.yaml').read_text(encoding='utf-8'))
        cls.discovery = yaml_subset((ROOT / 'tests' / 'homeassistant' / 'ha_airgradient_discovery.yaml').read_text(encoding='utf-8'))

    def test_manual_yaml_shape(self):
        sensors = self.manual['mqtt']['sensor']
        self.assertEqual(len(sensors), 7)
        self.assertEqual({k for s in sensors for k in s}, {
            'name', 'unique_id', 'state_topic', 'value_template', 'unit_of_measurement', 'device_class',
            'state_class', 'suggested_display_precision', 'expire_after', 'json_attributes_topic',
            'json_attributes_template', 'device', 'icon'})

    def test_every_template_reads_a_documented_field(self):
        for entry in self.manual['mqtt']['sensor']:
            keys = value_json_keys(entry)
            self.assertEqual(len(keys), 1, entry['name'])
            with self.subTest(entity=entry['name']):
                self.assertIn(keys[0], DOCUMENTED_KEYS)
                self.assertIn(keys[0], AG_PAYLOAD)
                self.assertEqual(entry['state_topic'], 'airgradient/readings/%s' % SERIAL)
                self.assertEqual(entry['expire_after'], 180)

    def test_units_and_device_classes(self):
        for entry in self.manual['mqtt']['sensor']:
            key = value_json_keys(entry)[0]
            unit, device_class = WANTED[key]
            with self.subTest(metric=key):
                self.assertEqual(entry.get('unit_of_measurement'), unit)
                self.assertEqual(entry.get('device_class'), device_class)
                self.assertEqual(entry['state_class'], 'measurement')
                self.assertEqual(entry['device']['identifiers'], ['airgradient_%s' % SERIAL])
                self.assertEqual(entry['device']['manufacturer'], 'AirGradient')
                self.assertEqual(entry['device']['model'], 'I-9PSL')

    def test_the_seven_briefed_entities_are_all_present(self):
        got = {value_json_keys(e)[0] for e in self.manual['mqtt']['sensor']}
        self.assertEqual(got, set(WANTED))

    def test_discovery_payloads(self):
        topics = self.discovery['topics']
        self.assertEqual(len(topics), 7)
        seen = set()
        for entry in topics:
            with self.subTest(topic=entry['topic']):
                self.assertRegex(entry['topic'],
                                 r'^homeassistant/sensor/airgradient_%s/[a-z0-9_]+/config$' % SERIAL)
                payload = json.loads(entry['payload'])
                key = value_json_keys(payload)[0]
                self.assertIn(key, DOCUMENTED_KEYS)
                self.assertEqual(payload['state_topic'], 'airgradient/readings/%s' % SERIAL)
                self.assertTrue(payload['unique_id'].startswith('airgradient_%s_' % SERIAL))
                self.assertEqual(payload['device']['identifiers'], ['airgradient_%s' % SERIAL])
                self.assertEqual(payload.get('expire_after'), 180)
                unit, device_class = WANTED[key]
                self.assertEqual(payload.get('unit_of_measurement'), unit)
                self.assertEqual(payload.get('device_class'), device_class)
                seen.add(key)
        self.assertEqual(seen, set(WANTED))


class HaEntityPayload(unittest.TestCase):
    """The shape Home Assistant exposes for an AirGradient reading, as OpenBridge reads it back."""

    def test_unit_and_attributes_survive_the_read_path(self):
        state = entity('sensor.airgradient_pm2_5', '11.0', unit_of_measurement='µg/m³', device_class='pm25',
                       state_class='measurement', friendly_name='AirGradient PM2.5')
        fake = FakeHA([state]).start()
        try:
            got = {f['name']: f for f in HA.HomeAssistant(fake.url, TOKEN).facts('sensor.airgradient_pm2_5')}
        finally:
            fake.stop()
        self.assertEqual(got['state']['value'], '11.0')
        self.assertEqual(got['unit_of_measurement']['value'], 'µg/m³')
        self.assertEqual(got['device_class']['value'], 'pm25')

    def test_ingest_drops_the_unit_but_facts_keeps_it(self):
        # The graph stores state, domain and device_class only: unit_of_measurement never reaches it,
        # so nothing in the registry can tell µg/m³ from ppm (AUDIT finding M-07).
        state = entity('sensor.airgradient_co2', '812', unit_of_measurement='ppm',
                       device_class='carbon_dioxide')
        fake = FakeHA([state]).start()
        try:
            reg = Registry()
            self.assertEqual(ingest_home_assistant(reg, HA.HomeAssistant(fake.url, TOKEN), b'salt')['status'], 'OK')
            dev = next(d for d in reg.devices.values() if d.get('ha_entity') == 'sensor.airgradient_co2')
            self.assertEqual(set(dev['observations']), {'state', 'ha_domain', 'device_class'})
            self.assertEqual(next(iter(dev['observations']['state'].values())).value, '812')
            facts = {f['name']: f for f in HA.HomeAssistant(fake.url, TOKEN).facts('sensor.airgradient_co2')}
        finally:
            fake.stop()
        self.assertEqual(facts['unit_of_measurement']['value'], 'ppm')


class EntityDiscovery(unittest.TestCase):
    def setUp(self):
        self.fake = FakeHA().start()
        self.reg = Registry()
        self.result = ingest_home_assistant(self.reg, HA.HomeAssistant(self.fake.url, TOKEN), b'salt')

    def tearDown(self):
        self.fake.stop()

    def test_summary_and_categories(self):
        self.assertEqual(self.result['status'], 'OK')
        self.assertEqual(self.result['capped'], 0)
        by_entity = {d['ha_entity']: d for d in self.reg.devices.values() if 'ha_entity' in d}
        self.assertEqual(by_entity['light.ceiling']['category'], 'light')
        self.assertEqual(by_entity['switch.coffee']['category'], 'plug')
        self.assertEqual(by_entity['climate.hall']['category'], 'thermostat')
        self.assertEqual(by_entity['vacuum.robot']['category'], 'robot')
        self.assertEqual(by_entity['sensor.outside']['category'], 'sensor')
        self.assertEqual(by_entity['alarm_control_panel.home']['category'], 'alarm')
        for gone in ('camera.door', 'person.owner', 'device_tracker.phone', 'scene.movie'):
            self.assertNotIn(gone, by_entity)

    def test_grants_follow_the_action_matrix(self):
        by_entity = {d['ha_entity']: d for d in self.reg.devices.values() if 'ha_entity' in d}
        light = by_entity['light.ceiling']
        self.assertEqual([l.grants for l in self.reg.links.values()
                          if l.child == light['key'] and l.transport == 'LAN'][0],
                         ('observe', 'read', 'control'))
        garage = by_entity['cover.garage']
        caps = [c.status for (n, _), c in garage['capabilities'].items() if n == 'ha_control']
        self.assertEqual(caps, ['BLOCKED'])
        sensor = by_entity['sensor.outside']
        self.assertNotIn('ha_control', {n for (n, _) in sensor['capabilities']})
        alarm = by_entity['alarm_control_panel.home']
        self.assertEqual([c.status for (n, _), c in alarm['capabilities'].items() if n == 'ha_control'], ['BLOCKED'])

    def test_entity_id_stays_off_the_snapshot(self):
        snap = json.dumps(self.reg.snapshot())
        for eid in ('light.ceiling', 'sensor.outside', 'cover.garage'):
            self.assertNotIn(eid, snap)

    def test_unavailable_entities_are_still_listed_with_control(self):
        self.fake.states['switch.coffee']['state'] = 'unavailable'
        reg = Registry()
        ingest_home_assistant(reg, HA.HomeAssistant(self.fake.url, TOKEN), b'salt')
        dev = next(d for d in reg.devices.values() if d.get('ha_entity') == 'switch.coffee')
        self.assertIn(('ha_control', 'HOME_ASSISTANT'), dev['capabilities'])
        # ... and only the act() path refuses it (see test_ha_domains.test_unavailable_entity_is_refused).

    def test_unreachable_home_assistant_is_reported_not_fatal(self):
        fake = FakeHA().start()
        url = fake.url
        fake.stop()
        reg = Registry()
        out = ingest_home_assistant(reg, HA.HomeAssistant(url, TOKEN), b'salt')
        self.assertEqual(out['status'], 'UNAVAILABLE')
        self.assertEqual(out['detail'], 'HAError')

    def test_registry_full_is_capped(self):
        reg = Registry()
        real = reg.upsert
        calls = {'n': 0}

        def limited(*a, **kw):
            calls['n'] += 1
            if calls['n'] > 3:
                raise OverflowError('registry full')
            return real(*a, **kw)

        reg.upsert = limited
        out = ingest_home_assistant(reg, HA.HomeAssistant(self.fake.url, TOKEN), b'salt')
        self.assertEqual(out['status'], 'OK')
        self.assertEqual(out['devices'], 2)                    # the hub plus two entities fit
        self.assertGreaterEqual(out['capped'], 1)

    def test_an_unmapped_domain_is_a_key_error(self):
        # ingest trusts states() to have filtered the domains; a caller that does not gets KeyError.
        class Raw:
            url = 'http://192.168.1.10:8123'

            def states(self):
                return [entity('scene.movie', 'unknown')]

        with self.assertRaises(KeyError):
            ingest_home_assistant(Registry(), Raw(), b'salt')


class AvailabilityAndReconnect(unittest.TestCase):
    def setUp(self):
        HA._sleep = lambda s: None
        self.fake = FakeHA().start()
        self.ha = HA.HomeAssistant(self.fake.url, TOKEN, poll_s=0.01, verify_s=0.1, windows={})

    def tearDown(self):
        import time
        HA._sleep = time.sleep
        self.fake.stop()

    def test_home_assistant_restart_is_survived_without_state(self):
        self.assertEqual(self.ha.ping()['ok'], True)
        self.fake.stop()
        with self.assertRaises(HA.HAError) as ctx:
            self.ha.ping()
        self.assertIn('unreachable', str(ctx.exception))
        self.fake.start()
        self.assertEqual(self.ha.ping()['ok'], True)          # same object, next call just works

    def test_a_recorded_undo_outlives_the_restart_and_restores_a_stale_state(self):
        self.assertTrue(self.ha.act('switch.coffee', 'turn_on')['verified'])
        self.fake.restart([entity('switch.coffee', 'on')])     # HA restarted, device still on
        self.fake.states['switch.coffee']['state'] = 'on'
        self.assertEqual(self.ha.undo('switch.coffee')['exact'], True)
        self.assertEqual(self.fake.state_of('switch.coffee')['state'], 'off')

    def test_a_restart_that_changes_the_state_breaks_the_undo(self):
        self.assertTrue(self.ha.act('light.ceiling', 'set_brightness', 30)['verified'])
        self.fake.restart([entity('light.ceiling', 'on', brightness=200, supported_color_modes=['brightness'])])
        out = self.ha.undo('light.ceiling')
        self.assertEqual(out['exact'], True)                    # restores 128, the value recorded before
        self.assertEqual(self.fake.state_of('light.ceiling')['attributes']['brightness'], 128)

    def test_module_reload_keeps_the_snapshot_only_in_memory(self):
        # There is no persisted undo log: a new HomeAssistant object cannot undo the previous one's action.
        self.assertTrue(self.ha.act('switch.coffee', 'turn_on')['verified'])
        fresh = HA.HomeAssistant(self.fake.url, TOKEN, poll_s=0.01, verify_s=0.1, windows={})
        with self.assertRaises(HA.HABlocked):
            fresh.undo('switch.coffee')


class Freshness(unittest.TestCase):
    def test_a_month_old_state_is_accepted_as_current(self):
        # states()/state() never read last_changed or last_updated: a value from before an outage is
        # indistinguishable from a live one (AUDIT finding M-06).
        old = entity('sensor.outside', '21.5', unit_of_measurement='°C')
        old['last_changed'] = old['last_updated'] = '2026-11-01T04:00:00+00:00'
        fake = FakeHA([old]).start()
        try:
            ha = HA.HomeAssistant(fake.url, TOKEN)
            self.assertEqual(ha.state('sensor.outside')['state'], '21.5')
            reg = Registry()
            ingest_home_assistant(reg, ha, b'salt')
        finally:
            fake.stop()
        dev = next(d for d in reg.devices.values() if d.get('ha_entity') == 'sensor.outside')
        self.assertEqual(next(iter(dev['observations']['state'].values())).value, '21.5')
        self.assertEqual({o.observed_at[:4] for obs in dev['observations'].values() for o in obs.values()},
                         {'2026'})                                   # stamped now, not from last_changed


class TokenRotation(unittest.TestCase):
    def setUp(self):
        HA._sleep = lambda s: None
        self.fake = FakeHA().start()

    def tearDown(self):
        import time
        HA._sleep = time.sleep
        self.fake.stop()

    def test_a_stale_vault_token_shadows_a_rotated_environment_token(self):
        cfg = {'url': self.fake.url, 'token_env': 'AUDIT_ROTATE_TOKEN'}
        stale = type('V', (), {'get': lambda self, name: 'old-token'})()
        os.environ['AUDIT_ROTATE_TOKEN'] = TOKEN
        try:
            token = HA.resolve_token(cfg, stale)
        finally:
            del os.environ['AUDIT_ROTATE_TOKEN']
        self.assertEqual(token, 'old-token')                    # the environment is never consulted
        with self.assertRaises(HA.HABlocked):
            HA.HomeAssistant(self.fake.url, token).ping()

    def test_rotation_succeeds_when_the_vault_is_updated(self):
        vault = {'token': 'old-token'}

        class V:
            def get(self, name):
                return vault['token']

        cfg = {'url': self.fake.url, 'token_env': 'AUDIT_ROTATE_TOKEN'}
        with self.assertRaises(HA.HABlocked):
            HA.HomeAssistant(cfg['url'], HA.resolve_token(cfg, V())).ping()
        vault['token'] = TOKEN
        self.assertTrue(HA.HomeAssistant(cfg['url'], HA.resolve_token(cfg, V())).ping()['ok'])

    def test_401_and_403_are_indistinguishable(self):
        messages = set()
        for mode in ('401', '403'):
            self.fake.mode = mode
            with self.assertRaises(HA.HABlocked) as ctx:
                HA.HomeAssistant(self.fake.url, TOKEN).ping()
            messages.add(str(ctx.exception))
        self.fake.mode = 'ok'
        self.assertEqual(len(messages), 1)
        self.assertIn('refused the token', messages.pop())


class RouteWiring(unittest.TestCase):
    """What exists on each hop of R3, and what does not."""

    def test_openbridge_polls_the_same_endpoints_the_ha_integration_polls(self):
        from src.adapters.airgradient_one import ALLOWED_PATHS
        self.assertEqual(ALLOWED_PATHS, ('/measures/current', '/config'))   # HA core: same two GETs
        self.assertEqual(airquality.DEFAULT_CONFIG['poll_s'], 15)           # OpenBridge cadence
        self.assertEqual(airquality.LIMITS['poll_s'], (5, 120))

    def test_no_module_publishes_home_assistant_discovery(self):
        offenders = []
        root = Path(HA.__file__).resolve().parents[1]
        for path in root.rglob('*.py'):
            text = path.read_text(encoding='utf-8', errors='ignore')
            if 'homeassistant/' in text or 'homeassistant/sensor' in text:
                offenders.append(str(path))
        self.assertEqual(offenders, [])

    def test_the_mqtt_client_cannot_publish_retained_messages(self):
        import inspect
        params = inspect.signature(MQTT.Client.publish).parameters
        self.assertNotIn('retain', params)
        packet = MQTT.encode_publish('homeassistant/sensor/x/y/config', b'{}')
        self.assertEqual(packet[0] & 0x01, 0)                   # RETAIN bit clear, always
        self.assertFalse(inspect.signature(MQTT.encode_publish).parameters['retain'].default)

    def test_the_two_halves_exist_but_nothing_joins_them(self):
        from src.runtime import primitives
        runners = set(primitives.Executor.RUNNERS)
        self.assertIn('airgradient_one_read', runners)
        self.assertIn('airgradient_one_setting', runners)
        self.assertIn('ha_set', runners)
        self.assertIn('ha_command', runners)
        # No runner takes an air quality reading and emits a Home Assistant action, and no descriptor names one.
        names = set(primitives.PRIMITIVES)
        self.assertFalse({n for n in names if 'air' in n and 'ha_' in n})
        self.assertFalse({n for n in names if n.startswith('ha_') and 'air' in n})

    def test_the_glue_that_would_be_needed_is_caller_side_only(self):
        alerts, held = airquality.evaluate({'pm02': 12.0, 'rco2': 1900.0}, {})
        self.assertEqual([(a['key'], a['level']) for a in alerts], [('co2', 'danger')])
        self.assertEqual(held, {'co2': 'danger'})

        fake = FakeHA([entity('switch.purifier', 'off'), entity('fan.ventilation', 'off', supported_features=1)]).start()
        try:
            ha = HA.HomeAssistant(fake.url, TOKEN, poll_s=0.01, verify_s=0.1, windows={})
            HA._sleep = lambda s: None
            self.assertTrue(ha.act('switch.purifier', 'turn_on')['verified'])
            self.assertEqual(fake.state_of('switch.purifier')['state'], 'on')
        finally:
            fake.stop()
            import time
            HA._sleep = time.sleep


class RouteR4Server(unittest.TestCase):
    """The pull alternative: Home Assistant reading OpenBridge's own air-quality endpoint."""

    def test_snapshot_shape_the_rest_sensor_would_read(self):
        with tempfile.TemporaryDirectory() as d:
            # Both the reader and the discovery are injected: no mDNS search, no device on the network.
            mon = AirQualityMonitor(config_path=Path(d) / 'airquality.json',
                                    reader=lambda host: {'pm02': 11, 'rco2': 812, 'atmp': 22.4, 'rhum': 46},
                                    discover=lambda: '192.0.2.10')
            out = mon.read(force=True)
            self.assertTrue(out['ok'])
            snap = mon.snapshot()
        for key in ('ok', 'online', 'metrics', 'alerts', 'state', 'age_s', 'read_at', 'thresholds'):
            self.assertIn(key, snap)
        self.assertEqual(snap['metrics']['pm02'], 11)
        self.assertEqual(snap['state'], 'ok')

    def test_the_server_answers_only_a_loopback_host_header(self):
        import http.client
        import threading
        os.environ['OPENBRIDGE_AIRQUALITY'] = '0'          # never start the real monitor in an audit
        try:
            from src import server as S
            with S.owner_server(port=0) as srv:
                threading.Thread(target=srv.serve_forever, daemon=True).start()
                port = srv.server_port

                def get(host_header):
                    c = http.client.HTTPConnection('127.0.0.1', port, timeout=5)
                    c.putrequest('GET', '/api/airquality', skip_host=True)
                    c.putheader('Host', host_header)
                    c.endheaders()
                    r = c.getresponse()
                    return r.status, r.read()
                foreign = get('192.168.1.50:%d' % port)
                loopback = get('127.0.0.1:%d' % port)
                srv.shutdown()
        finally:
            os.environ.pop('OPENBRIDGE_AIRQUALITY', None)
        self.assertEqual(foreign[0], 403)
        self.assertIn(b'Untrusted host', foreign[1])
        self.assertIn(loopback[0], (200, 503))


class InteropMatrix(unittest.TestCase):
    def test_csv_matches_the_report(self):
        rows = list(csv.DictReader((ROOT / 'INTEROP_MATRIX.csv').open(encoding='utf-8')))
        self.assertEqual([r['route_id'] for r in rows], ['R1', 'R2', 'R3', 'R4'])
        for row in rows:
            with self.subTest(route=row['route_id']):
                self.assertIn(row['verdict'], {'Met', 'Partial', 'Missing'})
                self.assertTrue(row['evidence'].strip())
                self.assertTrue(row['gap'].strip())
                self.assertRegex(row['evidence'], r'(src/|https://|logs/)')

if __name__ == '__main__':
    unittest.main()
