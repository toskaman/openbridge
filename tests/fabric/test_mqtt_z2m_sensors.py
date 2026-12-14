"""Zigbee2MQTT read-only sensor routing, normalization, stripping, bridge exclusion, and ingest."""
import json
import select
import socket
import threading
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


class _LocalZ2mBroker:
    """Self-contained loopback MQTT 3.1.1 broker for deterministic Z2M bridge/set/read-back tests."""

    def __init__(self, retained=None, initial_states=None, drop_readback=None, override_readback=None):
        self.retained = dict(retained or {})
        self.states = {k: dict(v) for k, v in (initial_states or {}).items()}
        for fname, state in self.states.items():
            self.retained.setdefault('zigbee2mqtt/%s' % fname, json.dumps(state).encode('utf-8'))
        self.drop_readback = set(drop_readback or ())
        self.override_readback = dict(override_readback or {})
        self.published = []
        self.errors = []          # genuine socket errors, recorded instead of swallowed
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._threads = []

        self._srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._srv.bind(('127.0.0.1', 0))
        self._srv.listen(8)
        self.port = self._srv.getsockname()[1]

        t = threading.Thread(target=self._accept_loop, daemon=True)
        t.start()
        self._threads.append(t)

    def _accept_loop(self):
        while not self._stop.is_set():
            readable, _, _ = select.select([self._srv], [], [], 0.05)
            if not readable:
                continue
            try:
                conn, _ = self._srv.accept()
            except OSError as e:
                self.errors.append(e)
                break
            t = threading.Thread(target=self._serve, args=(conn,), daemon=True)
            t.start()
            self._threads.append(t)

    def _serve(self, conn):
        buf = bytearray()
        subs = []
        try:
            while not self._stop.is_set():
                readable, _, _ = select.select([conn], [], [], 0.05)
                if not readable:
                    continue
                try:
                    chunk = conn.recv(65536)
                except OSError as e:
                    self.errors.append(e)
                    break
                if not chunk:
                    break
                buf += chunk
                while len(buf) >= 2:
                    try:
                        ln, hlen = M._decode_remaining(bytes(buf[1:5]), 0)
                    except M.MqttError:
                        break
                    if len(buf) < 1 + hlen + ln:
                        break
                    ptype, flags = buf[0] >> 4, buf[0] & 0x0F
                    body = bytes(buf[1 + hlen:1 + hlen + ln])
                    del buf[:1 + hlen + ln]

                    if ptype == 1:
                        conn.sendall(b'\x20\x02\x00\x00')
                    elif ptype == 8:
                        pktid = int.from_bytes(body[:2], 'big')
                        pos, filters = 2, []
                        while pos + 2 <= len(body):
                            flen = int.from_bytes(body[pos:pos + 2], 'big')
                            pos += 2
                            filt = body[pos:pos + flen].decode('utf-8', 'replace')
                            pos += flen + 1
                            filters.append(filt)
                            if filt not in subs:
                                subs.append(filt)
                        conn.sendall(M._packet(9, 0, pktid.to_bytes(2, 'big') + bytes([0] * len(filters))))
                        with self._lock:
                            items = list(self.retained.items())
                        for topic, payload in items:
                            if any(M.filter_match(f, topic) for f in filters):
                                conn.sendall(M.encode_publish(topic, payload, qos=0))
                    elif ptype == 3:
                        topic, payload, qos, pktid = M.decode_publish(body, flags)
                        if qos == 1:
                            conn.sendall(M.encode_puback(pktid))
                        with self._lock:
                            self.published.append((topic, payload))
                        if topic.startswith('zigbee2mqtt/') and topic.endswith('/set'):
                            fname = topic[len('zigbee2mqtt/'):-len('/set')]
                            if fname in self.drop_readback:
                                continue
                            cmd = json.loads(payload.decode('utf-8'))
                            if fname in self.override_readback:
                                new_state = dict(self.override_readback[fname])
                            else:
                                with self._lock:
                                    cur = dict(self.states.get(fname, {}))
                                    for k, v in cmd.items():
                                        if k == 'transition':
                                            continue
                                        if k == 'state' and str(v).upper() == 'TOGGLE':
                                            cur['state'] = 'OFF' if str(cur.get('state', '')).upper() == 'ON' else 'ON'
                                        else:
                                            cur[k] = v
                                    self.states[fname] = cur
                                    new_state = cur
                            state_topic = 'zigbee2mqtt/%s' % fname
                            raw_state = json.dumps(new_state).encode('utf-8')
                            with self._lock:
                                self.retained[state_topic] = raw_state
                            if any(M.filter_match(f, state_topic) for f in subs):
                                conn.sendall(M.encode_publish(state_topic, raw_state, qos=0))
                    elif ptype == 12:
                        conn.sendall(M.PINGRESP)
                    elif ptype == 14:
                        return
        finally:
            try:
                conn.close()
            except OSError as e:
                self.errors.append(e)

    def close(self):
        self._stop.set()
        try:
            self._srv.close()
        except OSError as e:
            self.errors.append(e)
        for t in self._threads:
            t.join(timeout=0.3)


SAMPLE_BRIDGE_DEVICES = [
    {
        'ieee_address': '0x00124b0024c00001',
        'type': 'Coordinator',
        'friendly_name': 'Coordinator',
        'supported': False,
        'disabled': False,
    },
    {
        'ieee_address': '0x00158d0001000099',
        'type': 'Router',
        'friendly_name': 'disabled_plug',
        'supported': True,
        'disabled': True,
        'definition': {'exposes': [{'type': 'switch', 'features': [{'type': 'binary', 'name': 'state', 'property': 'state', 'access': 7}]}]},
    },
    {
        'ieee_address': '0x00158d0001000001',
        'type': 'Router',
        'friendly_name': 'living_lamp',
        'supported': True,
        'disabled': False,
        'definition': {
            'model': 'LED1545G12',
            'vendor': 'IKEA',
            'exposes': [
                {
                    'type': 'light',
                    'features': [
                        {'type': 'binary', 'name': 'state', 'property': 'state', 'access': 7, 'value_on': 'ON', 'value_off': 'OFF', 'value_toggle': 'TOGGLE'},
                        {'type': 'numeric', 'name': 'brightness', 'property': 'brightness', 'access': 7, 'value_min': 0, 'value_max': 254},
                        {'type': 'numeric', 'name': 'color_temp', 'property': 'color_temp', 'access': 7, 'value_min': 150, 'value_max': 500, 'unit': 'mired'},
                    ],
                },
                {'type': 'numeric', 'name': 'linkquality', 'property': 'linkquality', 'access': 1, 'unit': 'lqi'},
            ],
        },
    },
    {
        'ieee_address': '0x00158d0001000002',
        'type': 'Router',
        'friendly_name': 'desk_plug',
        'supported': True,
        'disabled': False,
        'definition': {
            'model': 'S31 Lite zb',
            'vendor': 'SONOFF',
            'exposes': [
                {
                    'type': 'switch',
                    'features': [
                        {'type': 'binary', 'name': 'state', 'property': 'state', 'access': 7, 'value_on': 'ON', 'value_off': 'OFF', 'value_toggle': 'TOGGLE'},
                    ],
                },
                {'type': 'numeric', 'name': 'power', 'property': 'power', 'access': 1, 'unit': 'W'},
            ],
        },
    },
    {
        'ieee_address': '0x00158d0001000003',
        'type': 'EndDevice',
        'friendly_name': 'hall_sensor',
        'supported': True,
        'disabled': False,
        'definition': {
            'model': 'SNZB-02D',
            'vendor': 'SONOFF',
            'exposes': [
                {'type': 'numeric', 'name': 'temperature', 'property': 'temperature', 'access': 1, 'unit': 'C'},
                {'type': 'numeric', 'name': 'humidity', 'property': 'humidity', 'access': 1, 'unit': '%'},
                {'type': 'numeric', 'name': 'battery', 'property': 'battery', 'access': 1, 'unit': '%'},
            ],
        },
    },
    {
        'ieee_address': '0x00158d0001000004',
        'type': 'EndDevice',
        'friendly_name': 'living_trv',
        'supported': True,
        'disabled': False,
        'definition': {
            'model': 'TV02-Zigbee',
            'vendor': 'TuYa',
            'exposes': [
                {
                    'type': 'climate',
                    'features': [
                        {'type': 'numeric', 'name': 'occupied_heating_setpoint', 'property': 'occupied_heating_setpoint', 'access': 7, 'value_min': 5, 'value_max': 30, 'value_step': 0.5, 'unit': 'C'},
                        {'type': 'numeric', 'name': 'local_temperature', 'property': 'local_temperature', 'access': 1, 'unit': 'C'},
                        {'type': 'enum', 'name': 'system_mode', 'property': 'system_mode', 'access': 7, 'values': ['off', 'heat', 'auto']},
                    ],
                },
            ],
        },
    },
    {
        'ieee_address': '0x00158d0001000005',
        'type': 'EndDevice',
        'friendly_name': 'bedroom_blind',
        'supported': True,
        'disabled': False,
        'definition': {
            'model': 'E1757',
            'vendor': 'IKEA',
            'exposes': [
                {
                    'type': 'cover',
                    'features': [
                        {'type': 'enum', 'name': 'state', 'property': 'state', 'access': 3, 'values': ['OPEN', 'CLOSE', 'STOP']},
                        {'type': 'numeric', 'name': 'position', 'property': 'position', 'access': 7, 'value_min': 0, 'value_max': 100, 'unit': '%'},
                    ],
                },
            ],
        },
    },
]


class Z2mNativeBridgeAndControlTests(unittest.TestCase):
    def test_parse_z2m_bridge_devices_exposes_and_exclusions(self):
        parsed = M.parse_z2m_bridge_devices(json.dumps(SAMPLE_BRIDGE_DEVICES).encode('utf-8'))
        by_name = {d['friendly_name']: d for d in parsed}

        self.assertEqual(
            set(by_name.keys()),
            {'living_lamp', 'desk_plug', 'hall_sensor', 'living_trv', 'bedroom_blind'},
        )
        self.assertNotIn('Coordinator', by_name)
        self.assertNotIn('disabled_plug', by_name)

        self.assertEqual(by_name['living_lamp']['ieee_address'], '0x00158d0001000001')
        self.assertEqual(by_name['living_lamp']['exposes'], ['light'])
        self.assertEqual(by_name['living_lamp']['writable'], ['state', 'brightness', 'color_temp'])
        self.assertIn('linkquality', by_name['living_lamp']['capabilities'])
        self.assertEqual(by_name['living_lamp']['family'], 'z2m')

        self.assertEqual(by_name['desk_plug']['ieee_address'], '0x00158d0001000002')
        self.assertEqual(by_name['desk_plug']['exposes'], ['switch', 'sensor'])
        self.assertEqual(by_name['desk_plug']['writable'], ['state'])
        self.assertIn('power', by_name['desk_plug']['readable'])
        self.assertEqual(by_name['desk_plug']['family'], 'z2m')

        self.assertEqual(by_name['hall_sensor']['ieee_address'], '0x00158d0001000003')
        self.assertEqual(by_name['hall_sensor']['exposes'], ['sensor'])
        self.assertEqual(by_name['hall_sensor']['writable'], [])
        self.assertEqual(by_name['hall_sensor']['readable'], ['temperature', 'humidity', 'battery'])
        self.assertEqual(by_name['hall_sensor']['family'], 'z2m_sensor')

        self.assertEqual(by_name['living_trv']['ieee_address'], '0x00158d0001000004')
        self.assertEqual(by_name['living_trv']['exposes'], ['climate'])
        self.assertEqual(by_name['living_trv']['writable'], ['occupied_heating_setpoint', 'system_mode'])
        self.assertIn('local_temperature', by_name['living_trv']['readable'])

        self.assertEqual(by_name['bedroom_blind']['ieee_address'], '0x00158d0001000005')
        self.assertEqual(by_name['bedroom_blind']['exposes'], ['cover'])
        self.assertEqual(by_name['bedroom_blind']['writable'], ['state', 'position'])

        self.assertEqual(M.parse_z2m_bridge_devices(b'not-json'), [])
        self.assertEqual(M.parse_z2m_bridge_devices(b'{}'), [])

    def test_discover_bridge_devices_without_state_topics_and_open_device(self):
        broker = _LocalZ2mBroker(retained={
            'zigbee2mqtt/bridge/devices': json.dumps(SAMPLE_BRIDGE_DEVICES).encode('utf-8'),
        })
        client = M.Client('127.0.0.1', broker.port)
        client.connect()
        try:
            bridge_devs = M.discover_z2m_bridge_devices(client, seconds=0.5)
            self.assertEqual(len(bridge_devs), 5)
            by_fname = {d['friendly_name']: d for d in bridge_devs}
            self.assertEqual(by_fname['living_lamp']['ieee_address'], '0x00158d0001000001')
            self.assertIsInstance(M.open_device(client, by_fname['living_lamp']), M.Zigbee2MqttDevice)
            self.assertIsInstance(M.open_device(client, by_fname['hall_sensor']), M.Zigbee2MqttSensor)

            discovered = M.discover(client, seconds=0.35)
            by_label = {d['label']: d for d in discovered}
            self.assertEqual(
                set(by_label.keys()),
                {'living_lamp', 'desk_plug', 'hall_sensor', 'living_trv', 'bedroom_blind'},
            )
            self.assertEqual(by_label['hall_sensor']['family'], 'z2m_sensor')
            self.assertEqual(by_label['living_trv']['family'], 'z2m')
            self.assertEqual(by_label['living_trv']['exposes'], ['climate'])
            self.assertNotIn('ieee_address', by_label['hall_sensor'])
            self.assertNotIn('ieee_address', by_label['living_lamp'])

            trv_dev = M.open_device(client, by_label['living_trv'])
            self.assertIsInstance(trv_dev, M.Zigbee2MqttDevice)
            self.assertEqual(trv_dev.exposes, ('climate',))
            self.assertIn('occupied_heating_setpoint', trv_dev.features)
        finally:
            client.close()
            broker.close()

    def test_z2m_set_publish_and_state_readback_across_device_types(self):
        broker = _LocalZ2mBroker(
            retained={'zigbee2mqtt/bridge/devices': json.dumps(SAMPLE_BRIDGE_DEVICES).encode('utf-8')},
            initial_states={
                'living_lamp': {'state': 'OFF', 'brightness': 50, 'color_temp': 250},
                'desk_plug': {'state': 'OFF', 'power': 0.0},
                'bedroom_blind': {'state': 'CLOSE', 'position': 0},
                'living_trv': {'occupied_heating_setpoint': 19.0, 'local_temperature': 18.5, 'system_mode': 'auto'},
            },
        )
        client = M.Client('127.0.0.1', broker.port)
        client.connect()
        try:
            devs = {d['friendly_name']: d for d in M.discover_z2m_bridge_devices(client, seconds=0.5)}

            lamp = M.open_device(client, devs['living_lamp'])
            res_lamp = lamp.set_z2m({'state': 'ON', 'brightness': 200, 'color_temp': 320}, timeout=1.0)
            self.assertTrue(res_lamp['verified'])
            self.assertEqual(res_lamp['topic'], 'zigbee2mqtt/living_lamp/set')
            self.assertEqual(res_lamp['state_topic'], 'zigbee2mqtt/living_lamp')
            self.assertEqual(res_lamp['before'], {'state': 'OFF', 'brightness': 50, 'color_temp': 250})
            self.assertEqual(res_lamp['after'], {'state': 'ON', 'brightness': 200, 'color_temp': 320})

            res_toggle = lamp.set_z2m({'state': 'TOGGLE'}, timeout=1.0)
            self.assertTrue(res_toggle['verified'])
            self.assertEqual(res_toggle['after'], {'state': 'OFF'})

            res_plug = M.z2m_set(client, 'desk_plug', {'state': 'ON'}, timeout=1.0)
            self.assertTrue(res_plug['verified'])
            self.assertEqual(res_plug['after'], {'state': 'ON'})

            blind = M.open_device(client, devs['bedroom_blind'])
            res_blind = blind.set_z2m({'position': 65}, timeout=1.0)
            self.assertTrue(res_blind['verified'])
            self.assertEqual(res_blind['after'], {'position': 65})

            trv = M.open_device(client, devs['living_trv'])
            res_trv = trv.set_z2m({'occupied_heating_setpoint': 21.5, 'system_mode': 'heat'}, timeout=1.0)
            self.assertTrue(res_trv['verified'])
            self.assertEqual(res_trv['after'], {'occupied_heating_setpoint': 21.5, 'system_mode': 'heat'})

            rev = trv.set_reversible('occupied_heating_setpoint', 22.5)
            self.assertTrue(rev['verified'])
            self.assertEqual(rev['before'], 21.5)
            self.assertEqual(rev['after'], 22.5)
            undone = trv.undo('occupied_heating_setpoint')
            self.assertTrue(undone['exact'])
            self.assertEqual(undone['restored'], 21.5)

            published_topics = [tp for tp, _ in broker.published]
            self.assertIn('zigbee2mqtt/living_lamp/set', published_topics)
            self.assertIn('zigbee2mqtt/desk_plug/set', published_topics)
            self.assertIn('zigbee2mqtt/bedroom_blind/set', published_topics)
            self.assertIn('zigbee2mqtt/living_trv/set', published_topics)
        finally:
            client.close()
            broker.close()

    def test_z2m_set_readback_failure_and_policy_feature_guards(self):
        broker = _LocalZ2mBroker(
            retained={'zigbee2mqtt/bridge/devices': json.dumps(SAMPLE_BRIDGE_DEVICES).encode('utf-8')},
            initial_states={
                'living_lamp': {'state': 'OFF', 'brightness': 50, 'color_temp': 250},
                'bedroom_blind': {'state': 'CLOSE', 'position': 0},
                'living_trv': {'occupied_heating_setpoint': 19.0, 'local_temperature': 18.5, 'system_mode': 'auto'},
            },
            drop_readback={'bedroom_blind'},
            override_readback={'living_lamp': {'state': 'ON', 'brightness': 99, 'color_temp': 250}},
        )
        client = M.Client('127.0.0.1', broker.port)
        client.connect()
        try:
            devs = {d['friendly_name']: d for d in M.discover_z2m_bridge_devices(client, seconds=0.5)}
            lamp = M.open_device(client, devs['living_lamp'])
            blind = M.open_device(client, devs['bedroom_blind'])
            trv = M.open_device(client, devs['living_trv'])

            # Mismatched read-back (requested 200, device reported 99) -> verified=False.
            mismatch = lamp.set_z2m({'brightness': 200}, timeout=0.3)
            self.assertFalse(mismatch['verified'])
            self.assertEqual(mismatch['after'], {'brightness': 99})

            # Dropped read-back (device silent) -> verified=False.
            silent = blind.set_z2m({'position': 80}, timeout=0.3)
            self.assertFalse(silent['verified'])
            self.assertEqual(silent['after'], {'position': 0})

            # Policy, unknown property, read-only feature, and feature bounds enforcement.
            with self.assertRaises(M.MqttBlocked):
                lamp.set_z2m({'firmware': '1.2.3'})
            with self.assertRaises(M.MqttBlocked):
                lamp.set_z2m({'reset': True})
            with self.assertRaises(M.MqttBlocked):
                lamp.set_z2m({'unknown_prop': 1})
            with self.assertRaises(M.MqttBlocked):
                lamp.set_z2m({'color_temp': 600})       # exceeds feature value_max=500
            with self.assertRaises(M.MqttBlocked):
                trv.set_z2m({'local_temperature': 22.0})  # read-only access=1
            with self.assertRaises(M.MqttBlocked):
                trv.set_z2m({'occupied_heating_setpoint': 32.0})  # exceeds feature value_max=30
            with self.assertRaises(M.MqttBlocked):
                lamp.set_z2m({'state': 'INVALID'})
        finally:
            client.close()
            broker.close()


class SonoffAvailabilityPayloadTests(unittest.TestCase):
    """Availability/bridge-state payloads the Sonoff emulators now emit (Z2M retained topics)."""

    def test_availability_and_bridge_state_payload_shapes(self):
        probe = Snzb02ldEmulator(friendly_name='door_sensor')
        presence = Snzb06pEmulator(friendly_name='hall_presence')
        bridge = ZbdongleEBridgeEmulator(devices=[probe, presence])
        self.assertEqual(probe.availability_payload('online'),
                         {'zigbee2mqtt/door_sensor/availability': b'online'})
        self.assertEqual(probe.availability_payload('offline'),
                         {'zigbee2mqtt/door_sensor/availability': b'offline'})
        self.assertEqual(presence.availability_payload('offline'),
                         {'zigbee2mqtt/hall_presence/availability': b'offline'})
        self.assertEqual(bridge.bridge_state_payload('offline'),
                         {'zigbee2mqtt/bridge/state': b'{"state": "offline"}'})
        self.assertEqual(bridge.mqtt_payloads(state='offline')['zigbee2mqtt/bridge/state'],
                         b'{"state": "offline"}')
        self.assertEqual(bridge.mqtt_payloads()['zigbee2mqtt/bridge/state'],
                         b'{"state": "online"}')
        for bad in ('dead', '', None, 1):
            with self.subTest(state=bad), self.assertRaises(ValueError):
                probe.availability_payload(bad)
            with self.assertRaises(ValueError):
                bridge.bridge_state_payload(bad)

    def test_availability_delivered_over_broker_and_never_discovered_as_device(self):
        probe = Snzb02ldEmulator(friendly_name='door_sensor')
        bridge = ZbdongleEBridgeEmulator(devices=[probe])
        payloads = {}
        payloads.update(probe.mqtt_payloads())
        payloads.update(probe.availability_payload('offline'))
        payloads.update(bridge.mqtt_payloads(state='offline'))
        broker = Z2mSensorBroker(payloads)
        client = M.Client('127.0.0.1', broker.port)
        try:
            client.connect()
            client.subscribe('zigbee2mqtt/door_sensor/availability')
            client.subscribe('zigbee2mqtt/bridge/state')
            deadline = client.clock() + 3.0
            while client.clock() < deadline and (
                    client.cached('zigbee2mqtt/door_sensor/availability') is None
                    or client.cached('zigbee2mqtt/bridge/state') is None):
                client.spin(0.1)
            self.assertEqual(client.cached('zigbee2mqtt/door_sensor/availability'), b'offline')
            self.assertEqual(json.loads(client.cached('zigbee2mqtt/bridge/state')), {'state': 'offline'})
            found = M.discover(client, seconds=0.4)
            self.assertTrue(all('availability' not in d['label'].lower() for d in found), found)
        finally:
            client.close()
            broker.close()


if __name__ == '__main__':
    unittest.main()
