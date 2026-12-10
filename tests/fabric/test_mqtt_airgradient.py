"""AirGradient ONE over MQTT: discovery, typed device, and fabric ingest.

The monitor publishes a flat JSON reading on `airgradient/readings/<serialno>` every 60 s. The
payload is produced by the same writer as `GET /measures/current`, so it is parsed by the adapter's
`parse_mqtt_payload`, which also drops `serialno`. Everything here runs against a loopback broker.
"""
import json
import socket
import threading
import unittest

from src.adapters import mqtt as M
from src.fabric.mqtt_ingest import ingest_mqtt
from src.fabric.registry import Registry

SERIAL = 'ecda3b1eaaaf'
TOPIC = 'airgradient/readings/%s' % SERIAL

# The example payload from the AirGradient knowledge base (firmware 3.7.0, model I-9PSL).
PAYLOAD = {
    'pm01': 0, 'pm02': 7, 'pm10': 8, 'pm003Count': 129.83, 'pm02Compensated': 0,
    'atmp': 26.61, 'rhum': 42.91, 'rco2': 397.33,
    'tvocIndex': 98.83, 'noxIndex': 1, 'boot': 4, 'wifi': -47,
    'ledMode': 'iaqs', 'serialno': SERIAL, 'firmware': '3.7.0', 'model': 'I-9PSL',
}


class LoopbackBroker:
    """A minimal MQTT 3.1.1 broker double: accepts CONNECT, answers SUBSCRIBE, publishes once."""

    def __init__(self, topic, payload, publish_on_subscribe=True):
        self.topic = topic
        self.payload = payload
        self.publish_on_subscribe = publish_on_subscribe
        self.sock = socket.socket()
        self.sock.bind(('127.0.0.1', 0))
        self.sock.listen(1)
        self.port = self.sock.getsockname()[1]
        self.subscriptions = []
        self.thread = threading.Thread(target=self._serve, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *exc):
        try:
            self.sock.close()
        except OSError:
            pass

    def _serve(self):
        conn, _ = self.sock.accept()
        fh = conn.makefile('rb')
        try:
            while True:
                first = fh.read(1)
                if not first:
                    return
                ptype = first[0] >> 4
                length, mult = 0, 1
                while True:
                    byte = fh.read(1)[0]
                    length += (byte & 0x7F) * mult
                    mult *= 128
                    if not byte & 0x80:
                        break
                body = fh.read(length)
                if ptype == 1:
                    conn.sendall(bytes([0x20, 0x02, 0x00, 0x00]))
                elif ptype == 8:
                    self.subscriptions.append(body[2:].decode('utf-8', 'replace'))
                    conn.sendall(bytes([0x90, 0x03]) + body[:2] + bytes([0x00]))
                    if self.publish_on_subscribe:
                        conn.sendall(M.encode_publish(self.topic, json.dumps(self.payload)))
                elif ptype == 12:
                    conn.sendall(M.PINGRESP)
                elif ptype == 14:
                    return
        except OSError:
            return


def connected(broker):
    client = M.Client('127.0.0.1', port=broker.port, timeout=1.0)
    client.connect()
    client.spin(0.4)
    return client


class Discovery(unittest.TestCase):
    def test_the_documented_topic_yields_one_airgradient_descriptor(self):
        with LoopbackBroker(TOPIC, PAYLOAD) as broker:
            client = connected(broker)
            try:
                found = M.discover(client, seconds=0.4)
            finally:
                client.close()
        families = [d['family'] for d in found]
        self.assertEqual(families.count('airgradient'), 1)
        entry = next(d for d in found if d['family'] == 'airgradient')
        self.assertEqual(entry['serial'], SERIAL)
        self.assertEqual(entry['topic'], TOPIC)

    def test_the_label_never_carries_the_serial(self):
        with LoopbackBroker(TOPIC, PAYLOAD) as broker:
            client = connected(broker)
            try:
                found = M.discover(client, seconds=0.4)
            finally:
                client.close()
        for descriptor in found:
            self.assertNotIn(SERIAL, descriptor['label'])

    def test_open_device_builds_a_read_only_typed_device(self):
        with LoopbackBroker(TOPIC, PAYLOAD) as broker:
            client = connected(broker)
            try:
                device = M.open_device(client, {'family': 'airgradient', 'serial': SERIAL, 'topic': TOPIC})
                self.assertEqual(device.topic, TOPIC)
                self.assertEqual(device.WRITABLE, {})
                self.assertEqual(device.COMMANDS, {})
            finally:
                client.close()

    def test_a_bad_serial_is_refused_before_any_subscribe(self):
        for bad in ('', 'a/b', 'a+b', 'a#b', None, 42, 'x' * 65):
            with self.subTest(serial=bad):
                with self.assertRaises(M.MqttBlocked):
                    M.AirgradientMqttDevice(M.Client('127.0.0.1', port=1, timeout=0.1), bad)


class DeviceFacts(unittest.TestCase):
    def test_facts_come_from_parse_mqtt_payload_and_drop_the_serial(self):
        with LoopbackBroker(TOPIC, PAYLOAD) as broker:
            client = connected(broker)
            try:
                device = M.open_device(client, {'family': 'airgradient', 'serial': SERIAL, 'topic': TOPIC})
                facts = device.facts()
            finally:
                client.close()
        names = {f['name'] for f in facts}
        self.assertIn('pm02', names)
        self.assertIn('rco2', names)
        self.assertIn('firmware', names)
        self.assertNotIn('serialno', names)
        by_name = {f['name']: f for f in facts}
        self.assertEqual(by_name['rco2']['unit'], 'ppm')
        self.assertEqual(by_name['pm02']['unit'], 'ug/m3')

    def test_a_stale_reading_raises_instead_of_reporting_old_values(self):
        with LoopbackBroker(TOPIC, PAYLOAD) as broker:
            client = connected(broker)
            try:
                device = M.open_device(client, {'family': 'airgradient', 'serial': SERIAL, 'topic': TOPIC})
                device.max_age = 0.0          # every cached payload counts as stale
                with self.assertRaises(M.MqttError):
                    device.facts()
            finally:
                client.close()


class Ingest(unittest.TestCase):
    def test_ingest_registers_a_sensor_and_keeps_the_serial_out_of_the_snapshot(self):
        with LoopbackBroker(TOPIC, PAYLOAD) as broker:
            client = connected(broker)
            try:
                registry = Registry()
                result = ingest_mqtt(registry, client, b'test-salt', seconds=0.4)
                snapshot = json.dumps(registry.snapshot(), default=str)
                categories = [d['category'] for d in registry.snapshot()['devices']]
            finally:
                client.close()
        self.assertEqual(result['status'], 'OK')
        self.assertEqual(result['devices'], 1)
        self.assertIn('sensor', categories)
        self.assertNotIn(SERIAL, snapshot)

    def test_ingest_is_stable_across_two_runs_with_the_same_salt(self):
        keys = []
        for _ in range(2):
            with LoopbackBroker(TOPIC, PAYLOAD) as broker:
                client = connected(broker)
                try:
                    registry = Registry()
                    ingest_mqtt(registry, client, b'fixed-salt', seconds=0.4)
                    keys.append([d['key'] for d in registry.snapshot()['devices'] if d['category'] == 'sensor'])
                finally:
                    client.close()
        self.assertEqual(keys[0], keys[1])


if __name__ == '__main__':
    unittest.main()
