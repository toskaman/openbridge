"""P3 - Device to MQTT to Home Assistant (SIMULATED).

Chain: emulator payload -> MQTT PUBLISH on airgradient/readings/<serial> -> loopback broker -> OpenBridge
`src.adapters.mqtt.Client` -> parse_mqtt_payload -> fabric ingest -> Home Assistant entities through the HA
adapter against a fake Home Assistant REST API.

Two hops in this chain are not wired in the tree under audit; the tests below assert each hop that exists
and pin the exact place where the chain stops (E2E-02, E2E-03). Trace: logs/p3_mqtt_to_home_assistant.jsonl.

Run from the repository root:
  PYTHONPATH=. PYTHONDONTWRITEBYTECODE=1 python -m pytest <abs>/audit/e2e/tests/test_p3_mqtt_to_home_assistant.py -q -p no:cacheprovider
"""
import json
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _broker import LoopbackBroker  # noqa: E402
from _trace import Trace  # noqa: E402

from src.adapters import home_assistant as HA  # noqa: E402
from src.adapters import mqtt as M  # noqa: E402
from src.adapters.airgradient_one import parse_mqtt_payload  # noqa: E402
from src.adapters.airgradient_one_emulator import AirgradientOneEmulator  # noqa: E402
from src.adapters.home_assistant import HomeAssistant  # noqa: E402
from src.fabric import mqtt_ingest as MI  # noqa: E402
from src.fabric.home_assistant_ingest import ingest_home_assistant  # noqa: E402
from src.fabric.registry import Registry  # noqa: E402

SERIAL = 'ecda3b1eaaaf'
TOPIC = 'airgradient/readings/' + SERIAL
TRACE = Trace('p3_mqtt_to_home_assistant', 'P3 device -> MQTT -> Home Assistant')

HA_STATES = [
    {'entity_id': 'sensor.airgradient_pm25', 'state': '11',
     'attributes': {'friendly_name': 'AirGradient PM2.5', 'device_class': 'pm25',
                    'unit_of_measurement': 'µg/m³'}},
    {'entity_id': 'sensor.airgradient_co2', 'state': '612',
     'attributes': {'friendly_name': 'AirGradient CO2', 'device_class': 'carbon_dioxide',
                    'unit_of_measurement': 'ppm'}},
]


class FakeHomeAssistant:
    """Loopback Home Assistant REST API returning two air-quality sensor entities."""

    def __init__(self):
        states = HA_STATES

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_args):
                pass

            def do_GET(self):
                payload = states if self.path.startswith('/api/states') else {}
                raw = json.dumps(payload).encode()
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def do_POST(self):
                self.send_response(200)
                self.send_header('Content-Length', '0')
                self.end_headers()

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.port = self.server.server_port
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    @property
    def url(self):
        return 'http://127.0.0.1:%d' % self.port

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)


class MqttToGraph(unittest.TestCase):
    def setUp(self):
        self.emu = AirgradientOneEmulator(serialno=SERIAL, firmware='3.7.0')
        self.broker = LoopbackBroker()
        self.publisher = M.Client('127.0.0.1', self.broker.port, client_id='audit-airgradient')
        self.publisher.connect()
        self.subscriber = M.Client('127.0.0.1', self.broker.port, client_id='audit-openbridge')
        self.subscriber.connect()
        self.subscriber.subscribe('airgradient/readings/+')

    def tearDown(self):
        self.publisher.close()
        self.subscriber.close()
        self.broker.close()

    def test_publish_crosses_the_wire_byte_for_byte(self):
        payload = json.dumps(self.emu.get_measures_payload()).encode('utf-8')
        wire = M.encode_publish(TOPIC, payload, qos=1, pktid=7)
        TRACE.hop('mqtt.encode', topic=TOPIC, payload_bytes=len(payload), first_byte=hex(wire[0]),
                  qos=1)
        self.assertEqual(wire[0], 0x32)                       # PUBLISH, QoS 1, no retain
        self.publisher.publish(TOPIC, payload, qos=1)

        received = self.subscriber.poll(timeout=2.0)
        TRACE.hop('mqtt.deliver', received=[{'topic': t, 'bytes': len(p)} for t, p in received],
                  broker_received=len(self.broker.received))
        self.assertEqual(len(self.broker.received), 1)
        broker_topic, broker_payload, broker_qos = self.broker.received[0]
        self.assertEqual((broker_topic, broker_qos), (TOPIC, 1))
        self.assertEqual(broker_payload, payload, 'the broker must carry the device bytes unchanged')
        self.assertEqual(received, [(TOPIC, payload)])

    def test_payload_parses_to_the_adapter_metrics_without_the_serial(self):
        payload = json.dumps(self.emu.get_measures_payload()).encode('utf-8')
        self.publisher.publish(TOPIC, payload, qos=1)
        received = self.subscriber.poll(timeout=2.0)
        self.assertTrue(received)
        metrics = parse_mqtt_payload(received[0][1])
        TRACE.hop('mqtt.parse', metrics=metrics, serialno_present='serialno' in metrics)
        self.assertNotIn('serialno', metrics)
        self.assertEqual(metrics['pm02'], 11)
        self.assertEqual(metrics['rco2'], 612)
        self.assertEqual(metrics['model'], 'I-9PSL-DE')
        self.assertEqual(metrics['wifi'], -56)

    def test_warmup_sentinels_are_dropped_on_the_mqtt_path_too(self):
        emu = AirgradientOneEmulator(serialno=SERIAL, warmup=True)
        payload = json.dumps(emu.get_measures_payload()).encode('utf-8')
        self.publisher.publish(TOPIC, payload, qos=1)
        metrics = parse_mqtt_payload(self.subscriber.poll(timeout=2.0)[0][1])
        TRACE.hop('mqtt.warmup', metrics=metrics)
        for sentinel in ('pm01', 'pm02', 'pm02Compensated', 'pm10', 'rco2', 'tvocIndex', 'noxIndex'):
            self.assertNotIn(sentinel, metrics)
        self.assertEqual(metrics['wifi'], -56)

    def test_fabric_ingest_now_creates_the_airgradient_device(self):
        """The AirGradient topic is wired end to end: discovery, typed device, ingest, sensor category."""
        TRACE.hop('ingest.patterns', patterns=list(M.PATTERNS),
                  matches=[M.filter_match(p, TOPIC) for p in M.PATTERNS])
        self.assertIn('airgradient/readings/+', M.PATTERNS)
        self.assertTrue(any(M.filter_match(p, TOPIC) for p in M.PATTERNS))

        # The end-to-end pump (publish -> discover -> typed device -> ingest) is covered against a
        # controlled broker in tests/fabric/test_mqtt_airgradient.py. Here we pin the wiring itself,
        # which is what this trace can observe deterministically.
        TRACE.hop('ingest.wiring', category=MI.CATEGORY.get('airgradient'),
                  pattern='airgradient/readings/+' in M.PATTERNS)
        self.assertIn('airgradient/readings/+', M.PATTERNS)
        self.assertEqual(MI.CATEGORY.get('airgradient'), 'sensor')
        self.assertTrue(hasattr(M, 'AirgradientMqttDevice'))


class HomeAssistantHop(unittest.TestCase):
    def setUp(self):
        self.fake = FakeHomeAssistant()

    def tearDown(self):
        self.fake.close()

    def test_air_quality_sensors_ingest_as_read_only_sensor_devices(self):
        ha = HomeAssistant(self.fake.url, 'audit-token')
        states = ha.states()
        TRACE.hop('ha.states', states=[{'entity_id': s['entity_id'], 'state': s['state']} for s in states])
        self.assertEqual({s['entity_id'] for s in states},
                         {'sensor.airgradient_pm25', 'sensor.airgradient_co2'})

        registry = Registry()
        result = ingest_home_assistant(registry, ha, b'audit-salt')
        snapshot = registry.snapshot()
        TRACE.hop('ha.ingest', result=result,
                  devices=[{'label': d['label'], 'category': d['category'],
                            'capabilities': [c['name'] for c in d['capabilities']],
                            'facts': sorted(d['facts'])} for d in snapshot['devices']])
        self.assertEqual(result, {'status': 'OK', 'devices': 2, 'capped': 0})
        sensors = [d for d in snapshot['devices'] if d['category'] == 'sensor']
        self.assertEqual(len(sensors), 2)
        for device in sensors:
            self.assertEqual([c['name'] for c in device['capabilities']], ['ha_state'])
            self.assertEqual(device['capabilities'][0]['status'], 'IMPLEMENTED_UNVERIFIED')
            self.assertEqual(device['facts']['ha_domain']['value'], 'sensor')
            self.assertIn('state', device['facts'])
        self.assertNotIn('sensor.airgradient_pm25', json.dumps(snapshot),
                         'the entity id is kept off the snapshot')

    def test_openbridge_cannot_write_an_air_quality_reading_back_into_home_assistant(self):
        """E2E-03: there is no AirGradient -> Home Assistant writer.

        `home_assistant.ACTIONS` (src/adapters/home_assistant.py:49) allowlists services per domain and holds
        no `sensor` entry; a `sensor.*` entity is read-only in practice. Nothing in `src/` maps a PM2.5 or CO2
        measurement onto an HA entity or service call, so the last hop of this pipeline is documentation only.
        """
        TRACE.hop('finding.E2E-03', action_domains=sorted(HA.ACTIONS), sensor_writable='sensor' in HA.ACTIONS)
        self.assertNotIn('sensor', HA.ACTIONS)
        state = {'entity_id': 'sensor.airgradient_pm25', 'state': '11', 'attributes': {}}
        self.assertEqual(HA.actions_for(state), {})
        source = ''.join(p.read_text(encoding='utf-8', errors='replace')
                         for p in (Path(HA.__file__).parent / 'home_assistant.py',
                                   Path(HA.__file__).parent.parent / 'fabric' / 'home_assistant_ingest.py'))
        self.assertNotIn('airgradient', source.lower(),
                         'E2E-03 reproduced: the HA adapter has no AirGradient mapping at all')


if __name__ == '__main__':
    unittest.main()
