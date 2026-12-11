"""Sawatell E2E: SONOFF Zigbee sensors over loopback MQTT 3.1.1 and Home Assistant REST API (SIMULATED).

Covers two full loopback paths for pending Zigbee hardware (SNZB-02LD, SNZB-06P, ZBDongle-E):
1. MQTT 3.1.1 wire path: `Snzb02ldEmulator`, `Snzb06pEmulator`, `ZbdongleEBridgeEmulator` ->
   `LoopbackBroker` -> `src.adapters.mqtt.Client` -> `discover()` -> `Zigbee2MqttSensor` ->
   `ingest_mqtt()`, proving `zigbee2mqtt/bridge/*` exclusion, raw radar / private identifier
   stripping, and strict read-only `MqttBlocked`.
2. Home Assistant HTTP path: loopback `FakeHomeAssistant` (`sensor.snzb02ld_temperature`,
   `binary_sensor.snzb06p_occupancy`, ZHA & Zigbee2MQTT configs), proving read-only sensor policy
   (`HABlocked`), presence-driven and cold-probe cross-device automations on a HA light/plug with
   explicit consent, independent post-action read-back (`verified=True`), exact `undo()`
   (`exact=True`), and an empty-room false-positive guard (`occupancy=False` -> zero actions).
"""
from __future__ import annotations

import copy
import importlib.util
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from src.adapters import home_assistant as HA
from src.adapters import mqtt as M
from src.adapters.home_assistant import HABlocked, HomeAssistant
from src.adapters.sonoff_zigbee_emulator import (
    Snzb02ldEmulator,
    Snzb06pEmulator,
    ZbdongleEBridgeEmulator,
)
from src.fabric import mqtt_ingest as MI
from src.fabric.contracts import Capability
from src.fabric.home_assistant_ingest import ingest_home_assistant
from src.fabric.registry import Registry


def _load_sawatell_broker():
    path = Path(__file__).resolve().parent / '_broker.py'
    spec = importlib.util.spec_from_file_location('sawatell_e2e_broker_sonoff', path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


_BROKER_MOD = _load_sawatell_broker()
LoopbackBroker = _BROKER_MOD.LoopbackBroker
publish_retained = _BROKER_MOD.publish_retained

HA_TOKEN = 'sawatell-zigbee-ha-token'


class FakeHomeAssistant:
    """Loopback Home Assistant REST API supporting ZHA/Zigbee2MQTT configs, sensors, light, switch."""

    def __init__(self, states, components=None, token=HA_TOKEN):
        self._lock = threading.Lock()
        self._states = {s['entity_id']: copy.deepcopy(s) for s in states}
        self._components = list(components or ['zha', 'mqtt', 'sensor', 'binary_sensor', 'light', 'switch'])
        self._token = token
        self.calls = []
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_args):
                pass

            def _send_json(self, doc, code=200):
                raw = json.dumps(doc).encode('utf-8')
                self.send_response(code)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def _authorized(self):
                return self.headers.get('Authorization') == 'Bearer ' + fake._token

            def do_GET(self):
                if not self._authorized():
                    return self._send_json({'message': 'Unauthorized'}, code=401)
                path = self.path.split('?', 1)[0]
                with fake._lock:
                    fake.calls.append(('GET', path, None))
                    if path == '/api/':
                        return self._send_json({'message': 'API running.'})
                    if path == '/api/config':
                        return self._send_json({
                            'version': '2026.12.0',
                            'components': list(fake._components),
                        })
                    if path == '/api/states':
                        return self._send_json([copy.deepcopy(v) for v in fake._states.values()])
                    if path.startswith('/api/states/'):
                        eid = path[len('/api/states/'):]
                        row = fake._states.get(eid)
                        if row is None:
                            return self._send_json({'message': 'Not found'}, code=404)
                        return self._send_json(copy.deepcopy(row))
                return self._send_json({'message': 'Not found'}, code=404)

            def do_POST(self):
                if not self._authorized():
                    return self._send_json({'message': 'Unauthorized'}, code=401)
                length = int(self.headers.get('Content-Length') or 0)
                raw = self.rfile.read(length) if length else b'{}'
                body = json.loads(raw.decode('utf-8')) if raw.strip() else {}
                path = self.path.split('?', 1)[0]
                with fake._lock:
                    fake.calls.append(('POST', path, copy.deepcopy(body)))
                    parts = [p for p in path.split('/') if p]
                    if len(parts) == 4 and parts[0] == 'api' and parts[1] == 'services':
                        domain, service = parts[2], parts[3]
                        eid = body.get('entity_id')
                        ent = fake._states.get(eid)
                        if ent is None:
                            return self._send_json({'message': 'Entity not found'}, code=404)
                        attrs = ent.setdefault('attributes', {})
                        if domain == 'light' and service == 'turn_on':
                            ent['state'] = 'on'
                            if 'brightness_pct' in body:
                                attrs['brightness'] = max(1, min(255, round(int(body['brightness_pct']) * 255 / 100)))
                            elif attrs.get('brightness') is None:
                                attrs['brightness'] = 255
                        elif domain == 'light' and service == 'turn_off':
                            ent['state'] = 'off'
                            attrs['brightness'] = None
                        elif domain == 'switch' and service == 'turn_on':
                            ent['state'] = 'on'
                        elif domain == 'switch' and service == 'turn_off':
                            ent['state'] = 'off'
                        else:
                            return self._send_json({'message': 'Unsupported service'}, code=400)
                        return self._send_json([copy.deepcopy(ent)])
                return self._send_json({'message': 'Not found'}, code=404)

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.port = self.server.server_port
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    @property
    def url(self):
        return 'http://127.0.0.1:%d' % self.port

    def set_components(self, components):
        with self._lock:
            self._components = list(components)

    def set_entity_state(self, entity_id, state, **attr_updates):
        with self._lock:
            ent = self._states[entity_id]
            ent['state'] = state
            if attr_updates:
                ent.setdefault('attributes', {}).update(attr_updates)

    def service_calls(self):
        with self._lock:
            return [c for c in self.calls if c[0] == 'POST' and c[1].startswith('/api/services/')]

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)


def _evaluate_presence_light_automation(ha, consent_granted, *,
                                        occupancy_entity='binary_sensor.snzb06p_occupancy',
                                        light_entity='light.bench_work_light'):
    """Turn on work light only when occupancy is True ('on') and owner grants explicit consent."""
    occupied = ha.state(occupancy_entity)['state'] == 'on'
    if not occupied:
        return {'occupied': False, 'triggered': False, 'blocked': False, 'result': None}
    if not consent_granted:
        return {'occupied': True, 'triggered': True, 'blocked': True, 'result': None}
    return {'occupied': True, 'triggered': True, 'blocked': False, 'result': ha.act(light_entity, 'turn_on')}


def _evaluate_cold_probe_automation(ha, consent_granted, *,
                                    probe_entity='sensor.snzb02ld_temperature',
                                    heater_plug='switch.bench_heater_plug',
                                    cold_threshold_c=18.0):
    """Turn on heater plug when probe temperature drops below threshold and consent is granted."""
    temp_c = float(ha.state(probe_entity)['state'])
    if temp_c >= cold_threshold_c:
        return {'cold': False, 'triggered': False, 'blocked': False, 'result': None}
    if not consent_granted:
        return {'cold': True, 'triggered': True, 'blocked': True, 'result': None}
    return {'cold': True, 'triggered': True, 'blocked': False, 'result': ha.act(heater_plug, 'turn_on')}


class SonoffZigbeeMqttE2ETests(unittest.TestCase):
    def setUp(self):
        self.broker = LoopbackBroker()
        self.probe = Snzb02ldEmulator(
            friendly_name='snzb02ld_probe',
            temperature=14.5,
            battery=94,
            voltage=3010,
            linkquality=146,
        )
        self.presence = Snzb06pEmulator(
            friendly_name='snzb06p_presence',
            occupancy=True,
            illumination='dim',
            linkquality=170,
            radar_distance_cm=140,
            target_count=2,
            include_radar_debug=True,
        )
        self.bridge = ZbdongleEBridgeEmulator(devices=[self.probe, self.presence])

    def tearDown(self):
        self.broker.close()

    def test_z2m_sensors_bridge_exclusion_radar_stripping_and_read_only(self):
        # Publish probe, presence (with raw radar debug keys), and ZBDongle-E bridge topics over TCP.
        pub = M.Client('127.0.0.1', self.broker.port, client_id='z2m-sawatell-bridge')
        pub.connect()
        try:
            payloads = {}
            payloads.update(self.probe.mqtt_payloads(include_private=True))
            payloads.update(self.presence.mqtt_payloads(include_radar_debug=True))
            payloads.update(self.bridge.mqtt_payloads())
            for topic, raw in payloads.items():
                publish_retained(pub, topic, raw, qos=1)
        finally:
            pub.close()

        self.assertEqual(len(self.broker.received), 5)
        self.assertIn('zigbee2mqtt/bridge/info', self.broker.retained)

        sub = M.Client('127.0.0.1', self.broker.port, client_id='openbridge-sawatell-z2m')
        sub.connect()
        try:
            found = M.discover(sub, seconds=0.4)
            self.assertEqual(len(found), 2)
            by_name = {d['name']: d for d in found}
            self.assertEqual(set(by_name), {'snzb02ld_probe', 'snzb06p_presence'})
            for desc in found:
                self.assertEqual(desc['family'], 'z2m_sensor')
                self.assertNotIn('bridge', desc['label'].lower())

            probe_dev = M.open_device(sub, by_name['snzb02ld_probe'])
            presence_dev = M.open_device(sub, by_name['snzb06p_presence'])
            self.assertIsInstance(probe_dev, M.Zigbee2MqttSensor)
            self.assertIsInstance(presence_dev, M.Zigbee2MqttSensor)

            probe_facts = {f['name']: f['value'] for f in probe_dev.facts()}
            self.assertEqual(probe_facts, {
                'temperature_c': 14.5,
                'battery_pct': 94,
                'linkquality': 146,
                'voltage_mv': 3010,
            })
            self.assertNotIn('ieee_address', probe_facts)

            presence_facts = {f['name']: f['value'] for f in presence_dev.facts()}
            self.assertEqual(presence_facts, {
                'occupancy': True,
                'illumination': 'dim',
                'linkquality': 170,
            })
            self.assertIs(presence_facts['occupancy'], True)
            for stripped in ('radar_distance_cm', 'target_count', 'ieee_address', 'mac', 'ip'):
                self.assertNotIn(stripped, presence_facts)

            # Strict read-only enforcement on both sensors and bridge name guard.
            for sensor_dev in (probe_dev, presence_dev):
                self.assertEqual(sensor_dev.WRITABLE, {})
                self.assertEqual(sensor_dev.COMMANDS, {})
                with self.assertRaises(M.MqttBlocked):
                    sensor_dev.set_reversible('power', 'on')
                with self.assertRaises(M.MqttBlocked):
                    sensor_dev.command('toggle')
                with self.assertRaises(M.MqttBlocked):
                    sensor_dev._write('occupancy', False)
                with self.assertRaises(M.MqttBlocked):
                    sensor_dev._run_command('reset', None)
            with self.assertRaises(M.MqttBlocked):
                M.Zigbee2MqttSensor(sub, 'bridge')

            # Fabric ingest verification.
            reg = Registry()
            rep = MI.ingest_mqtt(reg, sub, b'sawatell-z2m-salt', seconds=0.4)
            self.assertEqual(rep, {'status': 'OK', 'devices': 2, 'capped': 0})

            snap = reg.snapshot()
            sensors = [d for d in snap['devices'] if d['category'] == 'sensor']
            self.assertEqual(len(sensors), 2)
            access_key = next(
                k for k, v in vars(Capability(
                    'z2m_sensor_status', 'read', 'IMPLEMENTED_UNVERIFIED', 'MQTT', MI.EVIDENCE,
                )).items()
                if v == 'read'
            )
            for sensor in sensors:
                caps = {c['name']: c for c in sensor['capabilities']}
                self.assertIn('mqtt_state', caps)
                self.assertIn('z2m_sensor_status', caps)
                self.assertNotIn('mqtt_control', caps)
                self.assertEqual(caps['z2m_sensor_status'][access_key], 'read')
                self.assertEqual(caps['z2m_sensor_status']['status'], 'IMPLEMENTED_UNVERIFIED')
                links = [lk for lk in snap['links'] if lk['child'] == sensor['key']]
                self.assertTrue(links)
                for lk in links:
                    self.assertEqual(tuple(lk['grants']), ('observe', 'read'))

            dumped = json.dumps(snap)
            for secret in (
                'zigbee2mqtt/bridge',
                'ZBDongle-E',
                'EFR32MG21',
                'radar_distance_cm',
                'target_count',
                self.probe.ieee_address,
                self.presence.ieee_address,
                self.presence.mac,
                self.presence.ip,
            ):
                self.assertNotIn(secret, dumped)
        finally:
            sub.close()


class SonoffZigbeeHomeAssistantE2ETests(unittest.TestCase):
    def setUp(self):
        self.fake = FakeHomeAssistant(states=[
            {
                'entity_id': 'sensor.snzb02ld_temperature',
                'state': '14.5',
                'attributes': {
                    'friendly_name': 'SONOFF SNZB-02LD Temperature',
                    'device_class': 'temperature',
                    'unit_of_measurement': '°C',
                },
            },
            {
                'entity_id': 'binary_sensor.snzb06p_occupancy',
                'state': 'on',
                'attributes': {
                    'friendly_name': 'SONOFF SNZB-06P Occupancy',
                    'device_class': 'occupancy',
                },
            },
            {
                'entity_id': 'light.bench_work_light',
                'state': 'off',
                'attributes': {
                    'friendly_name': 'Bench Work Light',
                    'supported_color_modes': ['brightness'],
                    'brightness': None,
                },
            },
            {
                'entity_id': 'switch.bench_heater_plug',
                'state': 'off',
                'attributes': {
                    'friendly_name': 'Bench Heater Plug',
                },
            },
        ])
        self.ha = HomeAssistant(self.fake.url, HA_TOKEN, poll_s=0.02, verify_s=1.0)

    def tearDown(self):
        self.fake.close()

    def test_zha_and_zigbee2mqtt_configs_ingest_and_read_only_sensor_policy(self):
        # Verify ZHA integration detection via /api/config.
        self.fake.set_components(['zha', 'sensor', 'binary_sensor', 'light', 'switch'])
        zha_cfg = self.ha.config()
        self.assertIn('zha', zha_cfg['components'])

        # Verify Zigbee2MQTT (MQTT integration) detection via /api/config.
        self.fake.set_components(['mqtt', 'sensor', 'binary_sensor', 'light', 'switch'])
        z2m_cfg = self.ha.config()
        self.assertIn('mqtt', z2m_cfg['components'])
        self.assertNotIn('zha', z2m_cfg['components'])

        reg = Registry()
        rep = ingest_home_assistant(reg, self.ha, b'sawatell-zigbee-ha-salt')
        self.assertEqual(rep, {'status': 'OK', 'devices': 4, 'capped': 0})

        snap = reg.snapshot()
        sensors = [d for d in snap['devices'] if d['category'] == 'sensor']
        self.assertEqual(len(sensors), 2)
        domains = {d['facts']['ha_domain']['value'] for d in sensors}
        self.assertEqual(domains, {'sensor', 'binary_sensor'})
        for sensor in sensors:
            self.assertEqual([c['name'] for c in sensor['capabilities']], ['ha_state'])

        dumped = json.dumps(snap)
        for eid in ('sensor.snzb02ld_temperature', 'binary_sensor.snzb06p_occupancy'):
            self.assertNotIn(eid, dumped)
            self.assertEqual(HA.actions_for(self.ha.state(eid)), {})
            with self.assertRaises(HABlocked):
                self.ha.act(eid, 'turn_on')
            with self.assertRaises(HABlocked):
                self.ha.act(eid, 'turn_off')

        self.assertEqual(self.fake.service_calls(), [])

    def test_presence_driven_light_automation_consent_verify_undo_and_empty_room_guard(self):
        # 1. Empty-room false-positive guard: occupancy=False ('off') must trigger zero actions even with consent.
        self.fake.set_entity_state('binary_sensor.snzb06p_occupancy', 'off')
        empty = _evaluate_presence_light_automation(self.ha, consent_granted=True)
        self.assertFalse(empty['occupied'])
        self.assertFalse(empty['triggered'])
        self.assertIsNone(empty['result'])
        self.assertEqual(self.fake.service_calls(), [])
        self.assertEqual(self.ha.state('light.bench_work_light')['state'], 'off')

        # 2. Presence detected (occupancy=True), but without explicit consent -> blocked.
        self.fake.set_entity_state('binary_sensor.snzb06p_occupancy', 'on')
        denied = _evaluate_presence_light_automation(self.ha, consent_granted=False)
        self.assertTrue(denied['occupied'])
        self.assertTrue(denied['blocked'])
        self.assertEqual(self.fake.service_calls(), [])
        self.assertEqual(self.ha.state('light.bench_work_light')['state'], 'off')

        # 3. Presence detected with explicit consent -> turns on light, read-back verified, exact undo.
        approved = _evaluate_presence_light_automation(self.ha, consent_granted=True)
        self.assertTrue(approved['occupied'])
        self.assertFalse(approved['blocked'])
        res = approved['result']
        self.assertTrue(res['verified'])
        self.assertEqual(res['before'], 'off')
        self.assertEqual(res['after'], 'on')

        post_idx = next(
            i for i, c in enumerate(self.fake.calls)
            if c[0] == 'POST' and c[1] == '/api/services/light/turn_on'
        )
        after_gets = [
            c for c in self.fake.calls[post_idx + 1:]
            if c[0] == 'GET' and c[1] == '/api/states/light.bench_work_light'
        ]
        self.assertTrue(after_gets, 'expected independent GET read-back after light.turn_on')

        undo_res = self.ha.undo('light.bench_work_light')
        self.assertTrue(undo_res['exact'])
        self.assertEqual(undo_res['restored'], 'off')
        self.assertEqual(self.ha.state('light.bench_work_light')['state'], 'off')

    def test_cold_probe_plug_automation_consent_verify_and_exact_undo(self):
        # 1. Cold probe (14.5 C < 18.0 C) without consent -> blocked, zero writes.
        denied = _evaluate_cold_probe_automation(self.ha, consent_granted=False)
        self.assertTrue(denied['cold'])
        self.assertTrue(denied['blocked'])
        self.assertEqual(self.fake.service_calls(), [])

        # 2. Cold probe with explicit consent -> turns on heater plug, verified read-back, exact undo.
        approved = _evaluate_cold_probe_automation(self.ha, consent_granted=True)
        self.assertTrue(approved['cold'])
        self.assertFalse(approved['blocked'])
        res = approved['result']
        self.assertTrue(res['verified'])
        self.assertEqual(res['before'], 'off')
        self.assertEqual(res['after'], 'on')

        post_idx = next(
            i for i, c in enumerate(self.fake.calls)
            if c[0] == 'POST' and c[1] == '/api/services/switch/turn_on'
        )
        after_gets = [
            c for c in self.fake.calls[post_idx + 1:]
            if c[0] == 'GET' and c[1] == '/api/states/switch.bench_heater_plug'
        ]
        self.assertTrue(after_gets, 'expected independent GET read-back after switch.turn_on')

        undo_res = self.ha.undo('switch.bench_heater_plug')
        self.assertTrue(undo_res['exact'])
        self.assertEqual(undo_res['restored'], 'off')
        self.assertEqual(self.ha.state('switch.bench_heater_plug')['state'], 'off')

        # 3. Warm probe (>= 18.0 C) -> no action taken.
        self.fake.set_entity_state('sensor.snzb02ld_temperature', '22.0')
        before_count = len(self.fake.service_calls())
        warm = _evaluate_cold_probe_automation(self.ha, consent_granted=True)
        self.assertFalse(warm['cold'])
        self.assertFalse(warm['triggered'])
        self.assertEqual(len(self.fake.service_calls()), before_count)


if __name__ == '__main__':
    unittest.main()
