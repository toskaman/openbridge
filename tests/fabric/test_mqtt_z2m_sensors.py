"""Zigbee2MQTT read-only sensor routing, normalization, stripping, bridge exclusion, and ingest."""
import json
import unittest

from src.adapters import mqtt as M
from src.adapters.sonoff_zigbee_emulator import (
    Snzb02ldEmulator,
    Snzb06pEmulator,
    ZbdongleEBridgeEmulator,
)
from src.fabric import mqtt_ingest as MI
from src.fabric.contracts import Capability
from src.fabric.registry import Registry
from tests.fabric.test_mqtt import FakeBroker


class Z2mSensorBroker(FakeBroker):
    """FakeBroker extended with SONOFF Zigbee2MQTT sensor and bridge retained payloads."""

    def __init__(self, extra_payloads):
        self.extra_payloads = dict(extra_payloads)
        super().__init__()

    def _retained(self, send, filt):
        super()._retained(send, filt)
        for topic, payload in self.extra_payloads.items():
            if M.filter_match(filt, topic):
                self._send_pub(send, topic, payload)


class Z2mSensorRoutingAndIngestTests(unittest.TestCase):
    def setUp(self):
        self.probe = Snzb02ldEmulator(
            friendly_name='snzb02ld_probe',
            temperature=19.75,
            battery=93,
            voltage=3020,
            linkquality=148,
        )
        self.presence = Snzb06pEmulator(
            friendly_name='snzb06p_presence',
            occupancy=True,
            illumination='dim',
            linkquality=172,
            radar_distance_cm=132,
            target_count=2,
            include_radar_debug=True,
        )
        self.bridge = ZbdongleEBridgeEmulator(devices=[self.probe, self.presence])

        payloads = {}
        payloads.update(self.probe.mqtt_payloads(include_private=True))
        payloads.update(self.presence.mqtt_payloads(include_radar_debug=True))
        payloads.update(self.bridge.mqtt_payloads())

        self.broker = Z2mSensorBroker(payloads)
        self.client = M.Client('127.0.0.1', self.broker.port)
        self.client.connect()

    def tearDown(self):
        self.client.close()
        self.broker.close()

    def test_is_z2m_sensor_msg_classifier(self):
        self.assertTrue(M._is_z2m_sensor_msg(b'{"temperature": 21.4, "battery": 95}'))
        self.assertTrue(M._is_z2m_sensor_msg(b'{"occupancy": true, "illumination": "dim"}'))
        self.assertTrue(M._is_z2m_sensor_msg(b'{"presence": false, "linkquality": 120}'))
        self.assertTrue(M._is_z2m_sensor_msg(b'{"humidity": 52.0}'))
        # Actuators with state/brightness/color stay in z2m even if telemetry keys coexist.
        self.assertFalse(M._is_z2m_sensor_msg(b'{"state": "ON", "brightness": 120}'))
        self.assertFalse(M._is_z2m_sensor_msg(b'{"state": "OFF", "temperature": 30.0}'))
        self.assertFalse(M._is_z2m_sensor_msg(b'{"color": {"x": 0.3, "y": 0.3}, "humidity": 40}'))
        self.assertFalse(M._is_z2m_sensor_msg(b'{}'))
        self.assertFalse(M._is_z2m_sensor_msg(b'not-json'))

    def test_discover_routes_sensors_actuators_and_excludes_bridge(self):
        found = M.discover(self.client, seconds=0.6)
        by_name = {d['label']: d for d in found}

        self.assertEqual(by_name['bulb']['family'], 'z2m')
        self.assertEqual(by_name['snzb02ld_probe']['family'], 'z2m_sensor')
        self.assertEqual(by_name['snzb06p_presence']['family'], 'z2m_sensor')

        # Bridge metadata topics must never be discovered as devices.
        for d in found:
            self.assertNotIn('bridge', d['label'].lower())
            self.assertNotEqual(d.get('name'), 'bridge')

        bulb_dev = M.open_device(self.client, by_name['bulb'])
        probe_dev = M.open_device(self.client, by_name['snzb02ld_probe'])
        presence_dev = M.open_device(self.client, by_name['snzb06p_presence'])

        self.assertIsInstance(bulb_dev, M.Zigbee2MqttDevice)
        self.assertIsInstance(probe_dev, M.Zigbee2MqttSensor)
        self.assertIsInstance(presence_dev, M.Zigbee2MqttSensor)

    def test_sensor_normalization_stripping_and_read_only_enforcement(self):
        probe_dev = M.Zigbee2MqttSensor(self.client, 'snzb02ld_probe')
        probe_facts = {f['name']: f['value'] for f in probe_dev.facts()}
        self.assertEqual(probe_facts, {
            'temperature_c': 19.75,
            'battery_pct': 93,
            'linkquality': 148,
            'voltage_mv': 3020,
        })
        self.assertNotIn('ieee_address', probe_facts)

        presence_dev = M.Zigbee2MqttSensor(self.client, 'snzb06p_presence')
        presence_facts = {f['name']: f['value'] for f in presence_dev.facts()}
        self.assertEqual(presence_facts, {
            'occupancy': True,
            'linkquality': 172,
            'illumination': 'dim',
        })
        self.assertIs(presence_facts['occupancy'], True)
        for forbidden in ('radar_distance_cm', 'target_count', 'ieee_address', 'mac', 'ip'):
            self.assertNotIn(forbidden, presence_facts)

        # Write and command paths are strictly blocked.
        self.assertEqual(probe_dev.WRITABLE, {})
        self.assertEqual(probe_dev.COMMANDS, {})
        with self.assertRaises(M.MqttBlocked):
            probe_dev.set_reversible('power', 'on')
        with self.assertRaises(M.MqttBlocked):
            probe_dev.command('toggle')
        with self.assertRaises(M.MqttBlocked):
            probe_dev._write('temperature_c', 22.0)
        with self.assertRaises(M.MqttBlocked):
            probe_dev._run_command('reset', None)

    def test_sensor_bounds_and_strict_bool_occupancy(self):
        self.client.cache['zigbee2mqtt/edge_sensor'] = (json.dumps({
            'temperature': 250.0,
            'humidity': -5.0,
            'occupancy': 1,
            'presence': False,
            'battery': 150,
            'linkquality': 300,
            'voltage': -10,
            'illumination': 'bright',
            'ieee_address': '0x00124b0099999999',
        }).encode('utf-8'), self.client.clock())

        dev = M.Zigbee2MqttSensor(self.client, 'edge_sensor')
        dev._subbed = True
        facts = {f['name']: f['value'] for f in dev.facts()}
        # Non-bool occupancy (1) is skipped in favor of strict bool presence (False); out-of-range values dropped.
        self.assertEqual(facts, {'occupancy': False, 'illumination': 'bright'})
        self.assertIs(facts['occupancy'], False)

        with self.assertRaises(M.MqttBlocked):
            M.Zigbee2MqttSensor(self.client, 'bridge')

    def test_ingest_mqtt_z2m_sensors_read_only_capabilities_and_privacy(self):
        reg = Registry()
        rep = MI.ingest_mqtt(reg, self.client, b'salt', seconds=0.6)
        self.assertEqual(rep, {'status': 'OK', 'devices': 5, 'capped': 0})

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
            cap_by_name = {c['name']: c for c in sensor['capabilities']}
            self.assertIn('mqtt_state', cap_by_name)
            self.assertIn('z2m_sensor_status', cap_by_name)
            self.assertNotIn('mqtt_control', cap_by_name)
            self.assertEqual(cap_by_name['z2m_sensor_status'][access_key], 'read')
            self.assertEqual(cap_by_name['z2m_sensor_status']['status'], 'IMPLEMENTED_UNVERIFIED')

            sensor_links = [lk for lk in snap['links'] if lk['child'] == sensor['key']]
            self.assertTrue(sensor_links)
            for lk in sensor_links:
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


if __name__ == '__main__':
    unittest.main()
