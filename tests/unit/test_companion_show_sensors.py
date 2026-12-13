"""End-to-end unit tests for companion_show_sensors (NL -> route -> Executor -> RemoteControls -> RelayServer bounds)."""
import re
import secrets
import unittest

from src.fabric import relay as fabric_relay
from src.runtime import composer, dashboards, nl_router, routing, skills
from src.runtime import route_contract as rc
from src.runtime.primitives import Executor
from src.runtime.remote_controls import RemoteControls
from src.server import create_server

_CONTROL_ID_RX = re.compile(r'^[a-z0-9-]{4,40}$')


class AirgradientOneEmulator:
    """Deterministic local AirGradient ONE adapter double."""

    def __init__(self, co2=640, pm25=8.2, temp=21.4, hum=48):
        self.co2 = co2
        self.pm25 = pm25
        self.temp = temp
        self.hum = hum
        self.allow_writes = False

    def facts(self):
        return [
            {'name': 'co2_ppm', 'value': self.co2, 'unit': 'ppm'},
            {'name': 'pm25_ug_m3', 'value': self.pm25, 'unit': 'ug/m3'},
            {'name': 'temperature_c', 'value': self.temp, 'unit': 'C'},
            {'name': 'humidity_pct', 'value': self.hum, 'unit': '%'},
        ]


class ShellyHtG3Emulator:
    """Deterministic local Shelly H&T Gen3 adapter double (awake and sleeping modes)."""

    def __init__(self, temp=20.8, hum=52, battery=94, sleeping=False):
        self.temp = temp
        self.hum = hum
        self.battery = battery
        self.sleeping = sleeping
        self.allow_writes = False
        self.last_probe_status = 'sleeping_no_data' if sleeping else 'awake'

    def set_sleeping(self, sleeping):
        self.sleeping = bool(sleeping)
        self.last_probe_status = 'sleeping_no_data' if self.sleeping else 'awake'

    def facts(self):
        if self.sleeping:
            return []
        return [
            {'name': 'temperature_c', 'value': self.temp, 'unit': 'C'},
            {'name': 'humidity_pct', 'value': self.hum, 'unit': '%'},
            {'name': 'battery_pct', 'value': self.battery, 'unit': '%'},
        ]

    def last_observation_meta(self):
        if self.sleeping:
            return {'freshness': 'stale', 'sleep_state': 'sleeping_no_data'}
        return {'freshness': 'fresh', 'sleep_state': 'awake'}


class _FakeRegistry:
    def __init__(self, devices):
        self.devices = devices


def _signed_ok(key, rid):
    return fabric_relay.command(key, rid, 'get_status', {})


def _enroll_fake_relay(server, rid='relay-phone-1', online=True, v3=True, form_factor='phone',
                       device_key='dev-phone-1', name='Mon Phone', full_control=False):
    key = secrets.token_hex(32).encode()
    caps = ['remote_controls']
    if v3:
        caps.append(fabric_relay.CONTROLS_V3)
    sent = []

    def send(relay, msg):
        # Background polls (get_requests, get_status probes) are not recorded:
        # tests assert exact sequences of server-initiated sends, and a poll
        # landing mid-test on a slow runner would shift every index.
        if msg['op'] not in ('get_requests', 'get_status'):
            sent.append((msg['op'], msg.get('params')))
        if msg['op'] == 'get_status':
            reply = fabric_relay.command(key, rid, 'get_status', {})
            reply['op'] = 'reply'
            reply['params'] = {'full_control': bool(full_control)}
            reply['mac'] = fabric_relay.sign(key, {k: v for k, v in reply.items() if k != 'mac'})
            return reply
        return _signed_ok(key, rid)

    server.relays.enroll(rid, key, device_key, {'capabilities': caps, 'form_factor': form_factor, 'name': name})
    r = server.relays.relays[rid]
    r['capabilities'] = set(caps)
    r['online'] = online
    r['form_factor'] = form_factor
    r['send'] = send
    return sent


def _assert_relay_server_bounds(op, params):
    """Mirror RelayServer.java cleanControl/update_status bounds checks."""
    if op == 'set_controls':
        lay = params.get('layout')
        v3 = lay is not None
        controls = params['controls']
        limit = fabric_relay.MAX_CONTROLS_V3 if v3 else fabric_relay.MAX_CONTROLS
        assert len(controls) <= limit
        for c in controls:
            assert _CONTROL_ID_RX.fullmatch(c['control_id'])
            assert 1 <= len(c['label']) <= 40
            kind = c.get('kind', 'button')
            allowed_kinds = ('button', 'confirm', 'status', 'label', 'toggle', 'slider') if v3 else ('button', 'confirm', 'status', 'label')
            assert kind in allowed_kinds
            if kind == 'status':
                assert isinstance(c.get('value'), str)
                assert len(c['value']) <= 40
            if v3:
                assert len(c.get('section', '')) <= 24
                assert c.get('size', 'normal') in ('normal', 'wide')
    elif op == 'update_status':
        vals = params['values']
        assert 1 <= len(vals) <= fabric_relay.MAX_CONTROLS_V3
        for cid, val in vals.items():
            assert _CONTROL_ID_RX.fullmatch(cid)
            assert isinstance(val, str)
            assert len(val) <= 40


def _build_sensor_server(ag_emu=None, sh_emu=None, with_relay=True, relay_online=True, v3=True):
    server = create_server(port=0)
    ag_emu = ag_emu or AirgradientOneEmulator()
    sh_emu = sh_emu or ShellyHtG3Emulator()
    server.airgradient_one = ag_emu
    server.shelly_ht_g3 = sh_emu
    devices = {
        'dev-ag-1': {
            'key': 'dev-ag-1',
            'label': 'AirGradient ONE',
            'category': 'iot',
            'capabilities': [('airgradient_status', 'observe')],
            'endpoints': {'_airgradient._tcp': ('192.168.1.50', 80)},
            'handles': {},
        },
        'dev-sh-1': {
            'key': 'dev-sh-1',
            'label': 'Shelly H&T G3',
            'category': 'iot',
            'capabilities': [('shelly_ht_g3_status', 'observe')],
            'endpoints': {'_shelly._tcp': ('192.168.1.51', 80)},
            'handles': {},
        },
    }
    server.fabric_registry = _FakeRegistry(devices)
    snap_devices = [
        {
            'key': d['key'],
            'label': d['label'],
            'category': d['category'],
            'capabilities': [{'name': c[0], 'grant': c[1]} for c in d['capabilities']],
            'endpoints': dict(d['endpoints']),
            'handles': dict(d['handles']),
        }
        for d in devices.values()
    ]
    server.fabric_snapshot = {
        'schema_version': 1,
        'devices': snap_devices,
        'links': [],
        'possible_duplicates': [],
        'providers': {},
        'status': 'OK',
    }
    ex = Executor(server)
    rc_mgr = RemoteControls(server)
    server.runtime_executor = ex
    server.remote_controls = rc_mgr
    sent = _enroll_fake_relay(server, online=relay_online, v3=v3) if with_relay else []
    return server, ex, rc_mgr, sent, ag_emu, sh_emu


def test_nl_router_resolves_airgradient_and_shelly_on_companion():
    query = "Affiche les résultats de l'AirGradient et du Shelly sur mon companion"
    assert skills.get('companion_show_sensors') is not None
    assert skills.validate_contract(skills.get('companion_show_sensors')) == []

    # 1. Direct model resolution
    def model_ok(_prompt):
        return {
            'outcome': 'display AirGradient and Shelly sensor readings on companion',
            'skill_id': 'companion_show_sensors',
            'targets': [{'kind': 'category', 'ref': 'fabric'}],
            'params': {},
            'confidence': 0.92,
            'ambiguities': [],
            'clarifying_question': None,
        }

    direct = nl_router.parse(query, 'fr', 'low', model_ok)
    assert direct['status'] == 'resolved'
    assert direct['skill_id'] == 'companion_show_sensors'

    # 2. Deterministic keyword fallback after model abstention
    def model_abstain(_prompt):
        return {
            'outcome': 'show sensor readings on companion',
            'skill_id': None,
            'targets': [],
            'params': {},
            'confidence': 0.0,
            'ambiguities': [],
            'clarifying_question': None,
        }

    fallback = nl_router.parse(query, 'fr', 'low', model_abstain)
    assert fallback['status'] == 'resolved'
    assert fallback['skill_id'] == 'companion_show_sensors'
    assert fallback['targets'] == [{'kind': 'category', 'ref': 'fabric'}]


def test_routing_and_composer_audience_for_companion_show_sensors():
    assert 'companion_show_sensors' in routing.SKILLS
    assert composer.SKILL_AUDIENCE.get('companion_show_sensors') == 'fabric'
    assert set(routing.SKILLS) <= set(composer.SKILL_AUDIENCE)

    # No relay -> no_provider (empty routes, selected_route_id is None)
    server, _ex, rc_mgr, _sent, _ag, _sh = _build_sensor_server(with_relay=False)
    try:
        rt = routing.Router(server)
        doc = rt.skill_routes('companion_show_sensors')
        assert rc.schema_errors(doc) == []
        assert rc.semantic_errors(doc) == []
        assert doc['selected_route_id'] is None
        assert doc['routes'] == []
    finally:
        rc_mgr.close()
        server.server_close()

    # Offline relay -> link_down
    server, _ex, rc_mgr, _sent, _ag, _sh = _build_sensor_server(with_relay=True, relay_online=False)
    try:
        rt = routing.Router(server)
        doc = rt.skill_routes('companion_show_sensors')
        assert rc.schema_errors(doc) == []
        assert rc.semantic_errors(doc) == []
        assert doc['selected_route_id'] is None
        assert len(doc['routes']) == 1
        assert doc['routes'][0]['reason'] == 'link_down'
    finally:
        rc_mgr.close()
        server.server_close()

    # Online relay -> READY route + full arm/invoke flow
    server, _ex, rc_mgr, sent, _ag, _sh = _build_sensor_server(with_relay=True, relay_online=True)
    try:
        rt = routing.Router(server)
        doc = rt.skill_routes('companion_show_sensors')
        assert rc.schema_errors(doc) == []
        assert rc.semantic_errors(doc) == []
        assert doc['selected_route_id'] is not None
        assert doc['routes'][0]['state'] == 'READY'

        lease = rt.arm({
            'skill_id': 'companion_show_sensors',
            'route_id': doc['selected_route_id'],
            'params': {},
            'consent': True,
        })
        inv = rt.invoke({
            'invocation_id': lease['invocation_id'],
            'skill_id': 'companion_show_sensors',
            'route_id': lease['route_id'],
            'lease_id': lease['lease_id'],
            'graph_revision': lease['graph_revision'],
            'params': {},
            'consent': True,
        })
        assert inv['state'] == 'VERIFIED'
        assert inv['result']['mode'] == 'set_controls'
        assert any(op == 'set_controls' for op, _ in sent)
    finally:
        rc_mgr.close()
        server.server_close()


def test_multiple_companions_require_explicit_relay_id():
    server, ex, rc_mgr, sent, _ag, _sh = _build_sensor_server(with_relay=True, relay_online=True, v3=True)
    sent2 = _enroll_fake_relay(server, rid='relay-phone-2', device_key='dev-phone-2', name='Second Phone')
    try:
        blocked = ex.execute('companion_show_sensors', 'fabric', {}, consent=True)
        assert blocked['state'] == 'BLOCKED'
        assert any('AMBIGUOUS_RELAY' in e for e in blocked['errors'])
        assert sent == [] and sent2 == []

        r = ex.execute('companion_show_sensors', 'fabric', {'relay_id': 'relay-phone-2'}, consent=True)
        assert r['state'] == 'VERIFIED'
        assert sent == []
        assert any(op == 'set_controls' for op, _ in sent2)
    finally:
        rc_mgr.close()
        server.server_close()


def test_remote_control_press_pins_its_own_companion():
    server, _ex, rc_mgr, sent, _ag, _sh = _build_sensor_server(with_relay=True, relay_online=True, v3=True)
    sent2 = _enroll_fake_relay(server, rid='relay-phone-2', device_key='dev-phone-2', name='Second Phone')
    try:
        state = rc_mgr.set_controls({
            'relay_id': 'relay-phone-2',
            'controls': [{
                'label': 'Sensors',
                'skill_id': 'companion_show_sensors',
                'params': {'sensors': ['AirGradient ONE']},
            }],
            'consent': True,
        })
        control_id = state['controls'][0]['control_id']
        before = len(sent2)
        entry = rc_mgr.process('relay-phone-2', {
            'request_id': secrets.token_hex(16),
            'control_id': control_id,
            'pressed_at': int(rc_mgr.clock() * 1000),
            'gesture': 'tap',
        })
        assert entry['state'] == 'VERIFIED', entry
        assert sent == []
        assert any(op == 'set_controls' for op, _ in sent2[before:])
    finally:
        rc_mgr.close()
        server.server_close()


def test_invoke_now_pins_its_own_companion():
    server, _ex, rc_mgr, sent, _ag, _sh = _build_sensor_server(with_relay=True, relay_online=True, v3=True)
    sent2 = _enroll_fake_relay(server, rid='relay-phone-2', device_key='dev-phone-2',
                               name='Second Phone', full_control=True)
    try:
        state = rc_mgr.set_controls({
            'relay_id': 'relay-phone-2',
            'controls': [{
                'label': 'Sensors',
                'skill_id': 'companion_show_sensors',
                'params': {'sensors': ['AirGradient ONE']},
            }],
            'consent': True,
        })
        control_id = state['controls'][0]['control_id']
        before = len(sent2)
        entry = rc_mgr.invoke_now('relay-phone-2', control_id)
        assert entry['state'] == 'VERIFIED', entry
        assert sent == []
        assert any(op == 'set_controls' for op, _ in sent2[before:])
    finally:
        rc_mgr.close()
        server.server_close()


def test_control_params_can_pin_an_explicit_other_companion():
    server, _ex, rc_mgr, sent, _ag, _sh = _build_sensor_server(with_relay=True, relay_online=True, v3=True)
    sent2 = _enroll_fake_relay(server, rid='relay-phone-2', device_key='dev-phone-2', name='Second Phone')
    try:
        state = rc_mgr.set_controls({
            'relay_id': 'relay-phone-2',
            'controls': [{
                'label': 'Sensors on first phone',
                'skill_id': 'companion_show_sensors',
                'params': {'sensors': ['AirGradient ONE'], 'relay_id': 'relay-phone-1'},
            }],
            'consent': True,
        })
        control_id = state['controls'][0]['control_id']
        before_second = len(sent2)
        entry = rc_mgr.process('relay-phone-2', {
            'request_id': secrets.token_hex(16),
            'control_id': control_id,
            'pressed_at': int(rc_mgr.clock() * 1000),
            'gesture': 'tap',
        })
        assert entry['state'] == 'VERIFIED', entry
        assert any(op == 'set_controls' for op, _ in sent)
        assert not any(op == 'set_controls' for op, _ in sent2[before_second:])
    finally:
        rc_mgr.close()
        server.server_close()


def test_executor_companion_show_sensors_awake_then_sleeping():
    server, ex, rc_mgr, sent, ag_emu, sh_emu = _build_sensor_server(with_relay=True, relay_online=True, v3=True)
    try:
        adapters = server.fabric_adapters(('mdns',))
        assert adapters['airgradient_one'] is ag_emu
        assert adapters['shelly_ht_g3'] is sh_emu

        # First run: both sensors awake -> set_controls with display status tiles
        r1 = ex.execute('companion_show_sensors', 'fabric', {}, consent=True)
        assert r1['state'] == 'VERIFIED'
        assert r1['verified'] is True
        assert r1['result']['mode'] == 'set_controls'
        assert set(r1['result']['display']) == {'ui-sensor-airgradient', 'ui-sensor-shelly',
                                                  'ui-sensor-state', 'ui-sensor-thresholds'}
        assert len(sent) == 1
        op1, p1 = sent[0]
        assert op1 == 'set_controls'
        _assert_relay_server_bounds(op1, p1)
        by_id = {c['control_id']: c for c in p1['controls']}
        assert by_id['ui-sensor-airgradient']['kind'] == 'status'
        assert '640' in by_id['ui-sensor-airgradient']['value']
        assert by_id['ui-sensor-shelly']['kind'] == 'status'
        assert '20.8' in by_id['ui-sensor-shelly']['value']
        assert by_id['ui-sensor-state']['kind'] == 'status'
        assert by_id['ui-sensor-state']['value'] == 'Bon · air sain'
        assert by_id['ui-sensor-thresholds']['kind'] == 'status'
        assert by_id['ui-sensor-thresholds']['value'] == 'PM2.5 500 · CO2 1500/1800'
        assert any(c.get('kind', 'button') == 'button' and c['label'] == 'Rafraîchir capteurs' for c in p1['controls'])

        # Second run: Shelly enters deep sleep -> in-place update_status, honest PARTIAL
        ag_emu.co2 = 710
        sh_emu.set_sleeping(True)
        r2 = ex.execute('companion_show_sensors', 'fabric', {}, consent=True)
        assert r2['state'] == 'PARTIAL'
        assert r2['verified'] is False
        assert r2['result']['mode'] == 'update_status'
        assert len(sent) == 2
        op2, p2 = sent[1]
        assert op2 == 'update_status'
        _assert_relay_server_bounds(op2, p2)
        assert '710' in p2['values']['ui-sensor-airgradient']
        assert 'ui-sensor-shelly' in p2['values']
        assert p2['values']['ui-sensor-state'] == 'Bon · air sain'
        assert p2['values']['ui-sensor-thresholds'] == 'PM2.5 500 · CO2 1500/1800'
        assert len(p2['values']['ui-sensor-shelly']) <= 40

        # Third run: the same screen updates in place; a danger CO2 changes the state, not the tile set.
        ag_emu.co2 = 1900
        sh_emu.set_sleeping(False)
        r3 = ex.execute('companion_show_sensors', 'fabric', {}, consent=True)
        assert r3['state'] == 'VERIFIED'
        assert r3['result']['mode'] == 'update_status'
        op3, p3 = sent[2]
        assert op3 == 'update_status'
        _assert_relay_server_bounds(op3, p3)
        assert '1900' in p3['values']['ui-sensor-airgradient']
        assert p3['values']['ui-sensor-state'] == 'Mauvais · aérer'
    finally:
        rc_mgr.close()
        server.server_close()


def test_companion_show_sensors_airgradient_filter_ignores_shelly():
    server, ex, rc_mgr, sent, _ag, _sh = _build_sensor_server(with_relay=True, relay_online=True, v3=True)
    try:
        r = ex.execute('companion_show_sensors', 'fabric', {'sensors': ['AirGradient ONE']}, consent=True)
        assert r['state'] == 'VERIFIED'
        assert set(r['result']['display']) == {'ui-sensor-airgradient', 'ui-sensor-state', 'ui-sensor-thresholds'}
        assert 'ui-sensor-shelly' not in r['result']['display']
        op, p = sent[0]
        assert op == 'set_controls'
        _assert_relay_server_bounds(op, p)
        ids = {c['control_id'] for c in p['controls']}
        assert 'ui-sensor-airgradient' in ids and 'ui-sensor-shelly' not in ids
        assert 'ui-sensor-state' in ids and 'ui-sensor-thresholds' in ids
    finally:
        rc_mgr.close()
        server.server_close()


def test_offline_airquality_fallback_never_says_the_air_is_good():
    server, ex, rc_mgr, sent, _ag, _sh = _build_sensor_server(with_relay=True, relay_online=True, v3=True)
    try:
        server.fabric_registry.devices.pop('dev-ag-1', None)
        server.fabric_snapshot['devices'] = [d for d in server.fabric_snapshot['devices'] if d['key'] != 'dev-ag-1']
        server.airquality = type('AQ', (), {
            'snapshot': lambda self: {'online': False, 'device': 'AirGradient ONE', 'host': '192.168.1.50',
                                      'metrics': {'pm02': 5, 'rco2': 600}, 'state': 'ok'},
        })()
        r = ex.execute('companion_show_sensors', 'fabric', {'sensors': ['AirGradient ONE']}, consent=True)
        assert r['result']['display']['ui-sensor-state'] == 'Inconnu · capteur hors ligne'
        assert 'ui-sensor-thresholds' in r['result']['display']
        op, p = sent[0]
        _assert_relay_server_bounds(op, p)
        by_id = {c['control_id']: c for c in p['controls']}
        assert by_id['ui-sensor-state']['value'] == 'Inconnu · capteur hors ligne'
    finally:
        rc_mgr.close()
        server.server_close()


def test_dashboards_install_patch_multi_targets_and_display():
    server, _ex, rc_mgr, sent, _ag, _sh = _build_sensor_server(with_relay=True, relay_online=True, v3=True)
    try:
        patch = {
            'widgets': [
                {
                    'widget_id': 'w-tv-vol',
                    'kind': 'button',
                    'label': 'Vol +',
                    'binding_primitive': 'tv_volume_step',
                    'target': 'Living Room TV',
                    'params': {'direction': 'up'},
                },
                {
                    'widget_id': 'w-vac-start',
                    'kind': 'button',
                    'label': 'Start Vacuum',
                    'binding_primitive': 'vacuum_command',
                    'target': 'Robot Vac',
                    'params': {'command': 'start'},
                },
                {
                    'widget_id': 'ui-sensor-airgradient',
                    'kind': 'status',
                    'label': 'AirGradient ONE',
                    'value': 'CO2 640ppm · 21.4°C',
                    'section': 'Capteurs',
                    'size': 'wide',
                },
                {
                    'widget_id': 'ui-hdr-env',
                    'kind': 'label',
                    'label': 'Environnement',
                    'section': 'Capteurs',
                },
            ],
        }
        bindable = ('tv_volume_step', 'vacuum_command')
        target_map = {'Living Room TV': 'dev-tv-live', 'Robot Vac': 'dev-vac-live'}

        # Default allow_display=False preserves strict button-only rejection
        with unittest.TestCase().assertRaises(dashboards.DashboardError):
            dashboards.install_patch(
                rc_mgr, 'relay-phone-1', patch, 'Living Room TV', bindable,
                consent=True, resolve_target=target_map.__getitem__,
            )

        # allow_display=True installs multi-target buttons + display widgets
        state = dashboards.install_patch(
            rc_mgr, 'relay-phone-1', patch, None, bindable,
            consent=True, resolve_target=target_map.__getitem__, allow_display=True,
        )
        targets_by_label = {c['label']: c['target'] for c in state['controls']}
        assert targets_by_label == {'Vol +': 'dev-tv-live', 'Start Vacuum': 'dev-vac-live'}
        assert len(sent) == 1
        op, params = sent[0]
        assert op == 'set_controls'
        _assert_relay_server_bounds(op, params)
        disp = state['layouts']['relay-phone-1']['display']
        disp_ids = {d['control_id']: d for d in disp}
        assert disp_ids['ui-sensor-airgradient']['kind'] == 'status'
        assert disp_ids['ui-sensor-airgradient']['value'] == 'CO2 640ppm · 21.4°C'
        assert disp_ids['ui-hdr-env']['kind'] == 'label'
    finally:
        rc_mgr.close()
        server.server_close()


def load_tests(loader, tests, pattern):
    """Let unittest discovery run the module-level test functions (CI uses unittest)."""
    suite = unittest.TestSuite()
    suite.addTests(tests)
    for name, func in sorted(globals().items()):
        if name.startswith('test_') and callable(func) and not isinstance(func, type):
            suite.addTest(unittest.FunctionTestCase(func))
    return suite
