"""Sawatell E2E: Shelly H&T Gen3 over loopback MQTT 3.1.1 and Home Assistant REST API (SIMULATED).

Covers two full loopback paths:
1. MQTT 3.1.1 wire path: `ShellyHtG3Emulator.mqtt_payloads()` -> `LoopbackBroker` ->
   `src.adapters.mqtt.Client` -> `discover()` -> `ShellyGen3Sensor` -> `ingest_mqtt()`, proving
   retained deep-sleep recovery, partial `NotifyStatus` handling, strict read-only `MqttBlocked`,
   and snapshot privacy (no raw IP, MAC, SSID, or hardware device id).
2. Home Assistant HTTP path: loopback `FakeHomeAssistant` (`GET /api/config`, `GET /api/states`,
   `GET /api/states/<id>`, `POST /api/services/...`) with `HomeAssistant` + `ingest_home_assistant()`,
   proving read-only `HABlocked` on `sensor.shelly_ht_g3_*` entities and warm-room (>24 C) /
   humid-room (>65 %) cross-device automations on a switch and fan with explicit consent,
   independent post-action read-back (`verified=True`), and exact `undo()` (`exact=True`).
"""
from __future__ import annotations

import copy
import importlib.util
import json
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from src.adapters import home_assistant as HA
from src.adapters import mqtt as M
from src.adapters.home_assistant import HABlocked, HomeAssistant
from src.adapters.shelly_ht_g3 import ShellyHtG3Sleeping
from src.adapters.shelly_ht_g3_emulator import ShellyHtG3Emulator
from src.fabric import mqtt_ingest as MI
from src.fabric.contracts import Capability
from src.fabric.home_assistant_ingest import ingest_home_assistant
from src.fabric.registry import Registry


def _load_sawatell_broker():
    path = Path(__file__).resolve().parent / '_broker.py'
    spec = importlib.util.spec_from_file_location('sawatell_e2e_broker_shelly', path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


_BROKER_MOD = _load_sawatell_broker()
LoopbackBroker = _BROKER_MOD.LoopbackBroker
publish_retained = _BROKER_MOD.publish_retained

SHELLY_PREFIX = 'sawatell-bench-ht'
HA_TOKEN = 'sawatell-e2e-ha-token'


class _ShiftableClock:
    def __init__(self):
        self.offset = 0.0

    def __call__(self):
        return time.monotonic() + self.offset


class FakeHomeAssistant:
    """Loopback Home Assistant REST API with mutable switch/fan actuators and read-only sensors."""

    def __init__(self, states, components=None, token=HA_TOKEN):
        self._lock = threading.Lock()
        self._states = {s['entity_id']: copy.deepcopy(s) for s in states}
        self._components = list(components or ['mqtt', 'shelly', 'sensor', 'switch', 'fan'])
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
                        if domain == 'switch' and service == 'turn_on':
                            ent['state'] = 'on'
                        elif domain == 'switch' and service == 'turn_off':
                            ent['state'] = 'off'
                        elif domain == 'fan' and service == 'turn_on':
                            ent['state'] = 'on'
                            if not attrs.get('percentage'):
                                attrs['percentage'] = 50
                        elif domain == 'fan' and service == 'turn_off':
                            ent['state'] = 'off'
                            attrs['percentage'] = 0
                        elif domain == 'fan' and service == 'set_percentage':
                            pct = int(body.get('percentage', 0))
                            attrs['percentage'] = pct
                            ent['state'] = 'on' if pct > 0 else 'off'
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


def _evaluate_shelly_room_automation(ha, consent_granted, *,
                                     temp_entity='sensor.shelly_ht_g3_temperature',
                                     humidity_entity='sensor.shelly_ht_g3_humidity',
                                     cooling_switch='switch.bench_cooling_plug',
                                     dehumidifier_fan='fan.bench_dehumidifier_fan',
                                     warm_threshold_c=24.0,
                                     humid_threshold_pct=65.0):
    """Cross-device automation: warm room (>24 C) -> switch on; humid room (>65 %) -> fan on."""
    temp_c = float(ha.state(temp_entity)['state'])
    humidity_pct = float(ha.state(humidity_entity)['state'])
    planned = []
    if temp_c > warm_threshold_c:
        planned.append((cooling_switch, 'turn_on', None))
    if humidity_pct > humid_threshold_pct:
        planned.append((dehumidifier_fan, 'turn_on', None))
    if not planned:
        return {'triggered': False, 'consent': consent_granted, 'results': []}
    if not consent_granted:
        return {'triggered': True, 'consent': False, 'blocked': True, 'results': []}
    results = [ha.act(eid, action, val) for eid, action, val in planned]
    return {'triggered': True, 'consent': True, 'blocked': False, 'results': results}


class ShellyGen3MqttE2ETests(unittest.TestCase):
    def setUp(self):
        self.broker = LoopbackBroker()
        self.emu = ShellyHtG3Emulator(
            device_id='shellyhtg3-f85b1b014744',
            mac='F85B1B014744',
            sta_ip='192.168.1.28',
            temperature_c=25.6,
            humidity_pct=68.4,
            battery_pct=96,
            battery_v=5.92,
            external_power=True,
            wifi_rssi_dbm=-58,
            sleeping=False,
        )

    def tearDown(self):
        self.broker.close()

    def test_retained_deep_sleep_recovery_read_only_and_privacy(self):
        # 1. Device wakes, publishes retained status/RPC packets over TCP, then enters deep sleep.
        pub = M.Client('127.0.0.1', self.broker.port, client_id='shelly-ht-g3-device')
        pub.connect()
        try:
            for topic, payload in self.emu.mqtt_payloads(prefix=SHELLY_PREFIX).items():
                publish_retained(pub, topic, payload, qos=1)
        finally:
            pub.close()

        self.emu.sleep()
        with self.assertRaises(ShellyHtG3Sleeping):
            self.emu.read()
        self.assertEqual(len(self.broker.retained), 5)

        # 2. OpenBridge connects AFTER the sensor is asleep and recovers retained state.
        clock = _ShiftableClock()
        sub = M.Client('127.0.0.1', self.broker.port, client_id='openbridge-sawatell', clock=clock)
        sub.connect()
        try:
            found = M.discover(sub, seconds=0.4)
            self.assertEqual(len(found), 1)
            desc = found[0]
            self.assertEqual(desc['family'], 'shelly_gen3_sensor')
            self.assertEqual(desc['prefix'], SHELLY_PREFIX)

            dev = M.open_device(sub, desc)
            self.assertIsInstance(dev, M.ShellyGen3Sensor)

            # Advance clock by 1 hour of deep sleep: max_age=None must keep retained facts valid.
            clock.offset += 3600.0
            facts = {f['name']: f['value'] for f in dev.facts()}
            self.assertEqual(facts, {
                'temperature_c': 25.6,
                'humidity_pct': 68.4,
                'battery_pct': 96,
                'battery_v': 5.92,
                'external_power': True,
                'wifi_rssi_dbm': -58,
            })

            # Strict read-only enforcement over MQTT.
            self.assertEqual(dev.WRITABLE, {})
            self.assertEqual(dev.COMMANDS, {})
            with self.assertRaises(M.MqttBlocked):
                dev.set_reversible('power', 'on')
            with self.assertRaises(M.MqttBlocked):
                dev.set_reversible('temperature_unit', 'F')
            with self.assertRaises(M.MqttBlocked):
                dev.command('toggle')
            with self.assertRaises(M.MqttBlocked):
                dev._write('temperature_c', 20.0)
            with self.assertRaises(M.MqttBlocked):
                dev._run_command('reboot', None)

            # Fabric ingest -> read-only sensor capabilities, grants, and privacy.
            reg = Registry()
            rep = MI.ingest_mqtt(reg, sub, b'sawatell-salt', seconds=0.4)
            self.assertEqual(rep, {'status': 'OK', 'devices': 1, 'capped': 0})

            snap = reg.snapshot()
            sensors = [d for d in snap['devices'] if d['category'] == 'sensor']
            self.assertEqual(len(sensors), 1)
            sensor = sensors[0]

            access_key = next(
                k for k, v in vars(Capability(
                    'shelly_ht_g3_status', 'read', 'IMPLEMENTED_UNVERIFIED', 'MQTT', MI.EVIDENCE,
                )).items()
                if v == 'read'
            )
            caps = {c['name']: c for c in sensor['capabilities']}
            self.assertIn('mqtt_state', caps)
            self.assertIn('shelly_ht_g3_status', caps)
            self.assertNotIn('mqtt_control', caps)
            self.assertEqual(caps['shelly_ht_g3_status'][access_key], 'read')
            self.assertEqual(caps['shelly_ht_g3_status']['status'], 'IMPLEMENTED_UNVERIFIED')
            self.assertEqual(sensor['facts']['temperature_c']['value'], 25.6)
            self.assertEqual(sensor['facts']['humidity_pct']['value'], 68.4)
            self.assertIs(sensor['facts']['external_power']['value'], True)

            links = [lk for lk in snap['links'] if lk['child'] == sensor['key']]
            self.assertTrue(links)
            for lk in links:
                self.assertEqual(tuple(lk['grants']), ('observe', 'read'))

            dumped = json.dumps(snap)
            for secret in (
                self.emu.sta_ip,
                self.emu.mac,
                self.emu.mac.lower(),
                self.emu.device_id,
                'lab-lan',
            ):
                self.assertNotIn(secret, dumped)
        finally:
            sub.close()

    def test_partial_notify_status_merges_without_dropping_existing_fields(self):
        # Publish initial full state (retained), then a partial NotifyStatus with temperature only.
        pub = M.Client('127.0.0.1', self.broker.port, client_id='shelly-ht-g3-partial')
        pub.connect()
        clock = _ShiftableClock()
        sub = M.Client('127.0.0.1', self.broker.port, client_id='openbridge-partial', clock=clock)
        sub.connect()
        try:
            for topic, payload in self.emu.mqtt_payloads(prefix=SHELLY_PREFIX).items():
                publish_retained(pub, topic, payload, qos=1)

            dev = M.ShellyGen3Sensor(sub, SHELLY_PREFIX)
            initial = {f['name']: f['value'] for f in dev.facts()}
            self.assertEqual(initial['temperature_c'], 25.6)
            self.assertEqual(initial['humidity_pct'], 68.4)

            # Advance clock so the partial NotifyStatus has a strictly newer cache timestamp.
            clock.offset += 5.0
            partial_rpc = json.dumps({
                'src': self.emu.device_id,
                'dst': '%s/events' % SHELLY_PREFIX,
                'method': 'NotifyStatus',
                'params': {'temperature:0': {'id': 0, 'tC': 26.8}},
            }).encode('utf-8')
            publish_retained(pub, '%s/events/rpc' % SHELLY_PREFIX, partial_rpc, qos=1)

            updated = {f['name']: f['value'] for f in dev.facts()}
            self.assertEqual(updated['temperature_c'], 26.8)
            self.assertEqual(updated['humidity_pct'], 68.4)
            self.assertEqual(updated['battery_pct'], 96)
            self.assertIs(updated['external_power'], True)
        finally:
            sub.close()
            pub.close()

    def test_partial_only_notification_is_discoverable_and_readable(self):
        # Sensor that has only ever published a partial NotifyStatus still discovers cleanly.
        pub = M.Client('127.0.0.1', self.broker.port, client_id='shelly-partial-only')
        pub.connect()
        try:
            partial_rpc = json.dumps({
                'src': self.emu.device_id,
                'dst': '%s/events' % SHELLY_PREFIX,
                'method': 'NotifyStatus',
                'params': {'temperature:0': {'id': 0, 'tC': 23.2}},
            }).encode('utf-8')
            publish_retained(pub, '%s/events/rpc' % SHELLY_PREFIX, partial_rpc, qos=1)
        finally:
            pub.close()

        sub = M.Client('127.0.0.1', self.broker.port, client_id='openbridge-partial-only')
        sub.connect()
        try:
            found = M.discover(sub, seconds=0.4)
            self.assertEqual(len(found), 1)
            dev = M.open_device(sub, found[0])
            facts = {f['name']: f['value'] for f in dev.facts()}
            self.assertEqual(facts, {'temperature_c': 23.2})
        finally:
            sub.close()


class ShellyHomeAssistantE2ETests(unittest.TestCase):
    def setUp(self):
        self.fake = FakeHomeAssistant(states=[
            {
                'entity_id': 'sensor.shelly_ht_g3_temperature',
                'state': '25.6',
                'attributes': {
                    'friendly_name': 'Shelly H&T Gen3 Temperature',
                    'device_class': 'temperature',
                    'unit_of_measurement': '°C',
                },
            },
            {
                'entity_id': 'sensor.shelly_ht_g3_humidity',
                'state': '68.4',
                'attributes': {
                    'friendly_name': 'Shelly H&T Gen3 Humidity',
                    'device_class': 'humidity',
                    'unit_of_measurement': '%',
                },
            },
            {
                'entity_id': 'sensor.shelly_ht_g3_external_power',
                'state': 'on',
                'attributes': {
                    'friendly_name': 'Shelly H&T Gen3 External Power',
                },
            },
            {
                'entity_id': 'switch.bench_cooling_plug',
                'state': 'off',
                'attributes': {
                    'friendly_name': 'Bench Cooling Plug',
                },
            },
            {
                'entity_id': 'fan.bench_dehumidifier_fan',
                'state': 'off',
                'attributes': {
                    'friendly_name': 'Bench Dehumidifier Fan',
                    'percentage': 0,
                    'supported_features': 1,
                },
            },
        ])
        self.ha = HomeAssistant(self.fake.url, HA_TOKEN, poll_s=0.02, verify_s=1.0)

    def tearDown(self):
        self.fake.close()

    def test_config_ingest_and_strict_read_only_shelly_sensors(self):
        cfg = self.ha.config()
        self.assertEqual(cfg['version'], '2026.12.0')
        self.assertIn('mqtt', cfg['components'])
        self.assertIn('shelly', cfg['components'])

        reg = Registry()
        rep = ingest_home_assistant(reg, self.ha, b'sawatell-ha-salt')
        self.assertEqual(rep, {'status': 'OK', 'devices': 5, 'capped': 0})

        snap = reg.snapshot()
        sensors = [d for d in snap['devices'] if d['category'] == 'sensor']
        self.assertEqual(len(sensors), 3)
        for sensor in sensors:
            self.assertEqual([c['name'] for c in sensor['capabilities']], ['ha_state'])
            self.assertEqual(sensor['facts']['ha_domain']['value'], 'sensor')

        dumped = json.dumps(snap)
        for eid in (
            'sensor.shelly_ht_g3_temperature',
            'sensor.shelly_ht_g3_humidity',
            'sensor.shelly_ht_g3_external_power',
        ):
            self.assertNotIn(eid, dumped)
            self.assertEqual(HA.actions_for(self.ha.state(eid)), {})
            with self.assertRaises(HABlocked):
                self.ha.act(eid, 'turn_on')
            with self.assertRaises(HABlocked):
                self.ha.act(eid, 'turn_off')

        self.assertEqual(self.fake.service_calls(), [])

    def test_warm_and_humid_room_automations_require_consent_verify_and_undo_exact(self):
        # 1. Without explicit consent, warm (>24 C) + humid (>65 %) triggers zero actuator writes.
        blocked = _evaluate_shelly_room_automation(self.ha, consent_granted=False)
        self.assertTrue(blocked['triggered'])
        self.assertTrue(blocked['blocked'])
        self.assertEqual(self.fake.service_calls(), [])
        self.assertEqual(self.ha.state('switch.bench_cooling_plug')['state'], 'off')
        self.assertEqual(self.ha.state('fan.bench_dehumidifier_fan')['state'], 'off')

        # 2. With explicit consent, both actuators turn on with independent post-action read-back.
        outcome = _evaluate_shelly_room_automation(self.ha, consent_granted=True)
        self.assertTrue(outcome['triggered'])
        self.assertFalse(outcome['blocked'])
        self.assertEqual(len(outcome['results']), 2)

        by_entity = {r['entity']: r for r in outcome['results']}
        self.assertTrue(by_entity['switch.bench_cooling_plug']['verified'])
        self.assertEqual(by_entity['switch.bench_cooling_plug']['before'], 'off')
        self.assertEqual(by_entity['switch.bench_cooling_plug']['after'], 'on')
        self.assertTrue(by_entity['fan.bench_dehumidifier_fan']['verified'])
        self.assertEqual(by_entity['fan.bench_dehumidifier_fan']['before'], 'off')
        self.assertEqual(by_entity['fan.bench_dehumidifier_fan']['after'], 'on')

        # Confirm independent GET read-back occurred after each POST /api/services call.
        for svc_path, state_path in (
            ('/api/services/switch/turn_on', '/api/states/switch.bench_cooling_plug'),
            ('/api/services/fan/turn_on', '/api/states/fan.bench_dehumidifier_fan'),
        ):
            post_idx = next(i for i, c in enumerate(self.fake.calls) if c[0] == 'POST' and c[1] == svc_path)
            after_gets = [c for c in self.fake.calls[post_idx + 1:] if c[0] == 'GET' and c[1] == state_path]
            self.assertTrue(after_gets, 'expected independent GET read-back after %s' % svc_path)

        # 3. Exact undo restores both actuators to 'off'.
        undo_switch = self.ha.undo('switch.bench_cooling_plug')
        self.assertTrue(undo_switch['exact'])
        self.assertEqual(undo_switch['restored'], 'off')
        self.assertEqual(self.ha.state('switch.bench_cooling_plug')['state'], 'off')

        undo_fan = self.ha.undo('fan.bench_dehumidifier_fan')
        self.assertTrue(undo_fan['exact'])
        self.assertEqual(undo_fan['restored'], 'off')
        self.assertEqual(self.ha.state('fan.bench_dehumidifier_fan')['state'], 'off')

    def test_comfortable_room_triggers_no_actuator_calls(self):
        self.fake.set_entity_state('sensor.shelly_ht_g3_temperature', '21.5')
        self.fake.set_entity_state('sensor.shelly_ht_g3_humidity', '48.0')

        outcome = _evaluate_shelly_room_automation(self.ha, consent_granted=True)
        self.assertFalse(outcome['triggered'])
        self.assertEqual(outcome['results'], [])
        self.assertEqual(self.fake.service_calls(), [])


if __name__ == '__main__':
    unittest.main()
