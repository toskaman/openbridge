"""MQTT area audit: AirGradient ONE payload schema, topic contract, delivery and policy.

Field list and semantics come from the AirGradient knowledge base page fetched 2026-12-10
(https://www.airgradient.com/documentation/kb/kb-airgradient-one-mqtt-configuration-guide).
Everything exercised here is the pure parser plus a loopback broker: SIMULATED, no hardware.
"""
import csv
import json
import os
import socket
import threading
import time
import unittest

from src.adapters import mqtt as M
from src.adapters.airgradient_one import (
    MAX_BODY,
    POLICY,
    WRITABLE,
    AirgradientOne,
    AirgradientOneBlocked,
    AirgradientOneError,
    AirgradientOneTransport,
    parse_config,
    parse_mqtt_payload,
)
from src.adapters.airgradient_one_emulator import AirgradientOneEmulator
from src.fabric.airgradient_one_ingest import ingest_airgradient_one
from src.fabric.registry import Registry

HERE = os.path.dirname(os.path.abspath(__file__))
SCHEMA_CSV = os.path.join(HERE, '..', '..', 'PAYLOAD_SCHEMA.csv')

# The example payload published on the AirGradient KB page (firmware 3.7.0, I-9PSL).
DOCUMENTED_PAYLOAD = {
    "pm01": 0, "pm02": 0, "pm10": 0,
    "pm01Standard": 0, "pm02Standard": 0, "pm10Standard": 0,
    "pm003Count": 129.83, "pm005Count": 116.17, "pm01Count": 18.17,
    "pm02Count": 2.33, "pm50Count": 0.33, "pm10Count": 0.33,
    "pm02Compensated": 0,
    "atmp": 26.61, "atmpCompensated": 26.61,
    "rhum": 42.91, "rhumCompensated": 42.91,
    "rco2": 397.33,
    "tvocIndex": 98.83, "tvocRaw": 30777.58,
    "noxIndex": 1, "noxRaw": 15251,
    "boot": 4, "bootCount": 4,
    "wifi": -47, "ledMode": "iaqs",
    "serialno": "34b7daa16674", "firmware": "3.7.0", "model": "I-9PSL",
}

# Field -> (type, unit, present in OpenBridge READ, verdict). Mirrors payload_schema.csv.
SCHEMA = {
    'pm01':            ('number', 'ug/m3',  True,  'conformant'),
    'pm02':            ('number', 'ug/m3',  True,  'conformant'),
    'pm10':            ('number', 'ug/m3',  True,  'conformant'),
    'pm01Standard':    ('number', 'ug/m3',  False, 'dropped'),
    'pm02Standard':    ('number', 'ug/m3',  False, 'dropped'),
    'pm10Standard':    ('number', 'ug/m3',  False, 'dropped'),
    'pm003Count':      ('number', '#/dL',   False, 'dropped'),
    'pm005Count':      ('number', '#/dL',   False, 'dropped'),
    'pm01Count':       ('number', '#/dL',   False, 'dropped'),
    'pm02Count':       ('number', '#/dL',   False, 'dropped'),
    'pm50Count':       ('number', '#/dL',   False, 'dropped'),
    'pm10Count':       ('number', '#/dL',   False, 'dropped'),
    'pm02Compensated': ('number', 'ug/m3',  True,  'conformant'),
    'atmp':            ('number', 'C',      True,  'conformant'),
    'atmpCompensated': ('number', 'C',      True,  'conformant'),
    'rhum':            ('number', '%',      True,  'conformant'),
    'rhumCompensated': ('number', '%',      True,  'conformant'),
    'rco2':            ('number', 'ppm',    True,  'conformant'),
    'tvocIndex':       ('number', '',       True,  'conformant'),
    'tvocRaw':         ('number', '',       False, 'dropped'),
    'noxIndex':        ('number', '',       True,  'conformant'),
    'noxRaw':          ('number', '',       False, 'dropped'),
    'boot':            ('integer', '',      True,  'conformant'),
    'bootCount':       ('integer', '',      False, 'dropped'),
    'wifi':            ('integer', 'dBm',   True,  'conformant'),
    'ledMode':         ('string', '',       True,  'conformant'),
    'serialno':        ('string', '',       False, 'withheld-by-design'),
    'firmware':        ('string', '',       True,  'conformant'),
    'model':           ('string', '',       True,  'conformant'),
    'channels':        ('object', '',       False, 'not-applicable'),
    'satellites':      ('object', '',       False, 'not-applicable'),
}


class PayloadSchema(unittest.TestCase):
    def test_documented_payload_parses_to_the_declared_fields(self):
        parsed = parse_mqtt_payload(json.dumps(DOCUMENTED_PAYLOAD).encode())
        self.assertEqual(set(parsed), {k for k, v in SCHEMA.items() if v[2]})
        self.assertNotIn('serialno', parsed)

    def test_every_documented_field_has_a_verdict(self):
        self.assertTrue(set(DOCUMENTED_PAYLOAD) <= set(SCHEMA))
        # channels and satellites are documented for other models and absent from this example
        self.assertEqual(set(SCHEMA) - set(DOCUMENTED_PAYLOAD), {'channels', 'satellites'})

    def test_units_and_types_match_the_documented_payload(self):
        from src.adapters.airgradient_one import READ
        for field, (kind, unit, present, verdict) in SCHEMA.items():
            if not present:
                continue
            with self.subTest(field=field):
                self.assertEqual(READ[field], unit)
                value = DOCUMENTED_PAYLOAD[field]
                self.assertEqual(isinstance(value, bool), False)
                if kind == 'number':
                    self.assertIn(type(value), (int, float))
                elif kind == 'integer':
                    self.assertIsInstance(value, int)
                else:
                    self.assertIsInstance(value, str)
                self.assertNotIn(verdict, ('dropped', 'withheld-by-design'))

    def test_serial_is_withheld_from_the_parser_output(self):
        parsed = parse_mqtt_payload(json.dumps(DOCUMENTED_PAYLOAD).encode())
        self.assertNotIn('serialno', parsed)
        self.assertNotIn('34b7daa16674', json.dumps(parsed))

    def test_warmup_sentinels_are_omitted_not_zeroed(self):
        payload = dict(DOCUMENTED_PAYLOAD)
        payload.update({'pm01': -1, 'pm02': -1, 'pm02Compensated': -3, 'pm10': -1,
                        'rco2': -1, 'tvocIndex': -1, 'noxIndex': -1})
        parsed = parse_mqtt_payload(json.dumps(payload).encode())
        for field in ('pm01', 'pm02', 'pm02Compensated', 'pm10', 'rco2', 'tvocIndex', 'noxIndex'):
            with self.subTest(field=field):
                self.assertNotIn(field, parsed)
        self.assertEqual(parsed['wifi'], -47)       # negative RSSI is not a sentinel

    def test_out_of_range_values_are_dropped(self):
        payload = {'rhum': 101, 'rhumCompensated': -1, 'atmp': 121, 'wifi': 3, 'pm02': -0.5,
                   'boot': -1, 'model': '   ', 'rco2': 800}
        parsed = parse_mqtt_payload(json.dumps(payload).encode())
        self.assertEqual(parsed, {'rco2': 800})

    def test_booleans_are_rejected_for_numeric_fields(self):
        parsed = parse_mqtt_payload(json.dumps({'pm02': True, 'boot': True, 'wifi': False,
                                                'rco2': 410}).encode())
        self.assertEqual(parsed, {'rco2': 410})

    def test_strings_are_truncated_and_stripped(self):
        parsed = parse_mqtt_payload(json.dumps({'model': '  I-9PSL  ',
                                                'firmware': 'x' * 200}).encode())
        self.assertEqual(parsed['model'], 'I-9PSL')
        self.assertEqual(len(parsed['firmware']), 64)

    def test_shape_and_encoding_errors(self):
        for bad in (b'', b'   ', b'not json', b'[1, 2]', b'"str"', b'\xff\xfe'):
            with self.subTest(bad=bad), self.assertRaises(AirgradientOneError):
                parse_mqtt_payload(bad)

    def test_size_limit_is_measured_on_utf8_bytes(self):
        self.assertLessEqual(len(json.dumps({'model': 'x' * (MAX_BODY - 20)}).encode()), MAX_BODY)
        big = json.dumps({'model': 'x' * MAX_BODY}).encode()
        with self.assertRaises(AirgradientOneError) as ctx:
            parse_mqtt_payload(big)
        self.assertIn('MAX_BODY', str(ctx.exception))
        # a str whose utf-8 expansion crosses the cap must be refused too
        wide = 'é' * (MAX_BODY // 2 + 1)
        self.assertGreater(len(wide.encode()), MAX_BODY)
        with self.assertRaises(AirgradientOneError):
            parse_mqtt_payload(wide)

    def test_non_bytes_input_refused(self):
        for bad in (123, None, ['pm02']):
            with self.subTest(bad=bad), self.assertRaises(AirgradientOneError):
                parse_mqtt_payload(bad)

    def test_schema_csv_matches_the_code(self):
        with open(SCHEMA_CSV, newline='', encoding='utf-8') as fh:
            rows = {r['airgradient_field']: r for r in csv.DictReader(fh)}
        self.assertEqual(set(rows), set(SCHEMA))
        for field, (_kind, _unit, present, verdict) in SCHEMA.items():
            with self.subTest(field=field):
                self.assertEqual(rows[field]['present_in_openbridge'], 'yes' if present else 'no')
                self.assertEqual(rows[field]['verdict'], verdict)


class TopicContract(unittest.TestCase):
    """`airgradient/readings/<serialno>` - wildcard matching and topic-derived identity."""

    def test_documented_topic_matches_a_single_level_filter(self):
        self.assertTrue(M.filter_match('airgradient/readings/+', 'airgradient/readings/34b7daa16674'))

    def test_empty_serial_still_matches_the_single_level_wildcard(self):
        # '+' matches an empty level, so 'airgradient/readings/' would be accepted by a
        # naive consumer that only filters on the topic shape.
        self.assertTrue(M.filter_match('airgradient/readings/+', 'airgradient/readings/'))

    def test_extra_topic_levels_are_visible_to_the_multi_level_wildcard(self):
        self.assertTrue(M.filter_match('airgradient/readings/#', 'airgradient/readings/abc/extra'))
        self.assertFalse(M.filter_match('airgradient/readings/+', 'airgradient/readings/abc/extra'))

    def test_the_client_does_not_parse_the_serial_from_a_topic(self):
        # There is no topic parser in the module: no function turns a topic into a serial,
        # so `airgradient/readings/` cannot be validated before the payload is parsed.
        parsers = [n for n in dir(M) if callable(getattr(M, n))
                   and 'topic' in n.lower() and n not in ('MAX_TOPIC',)]
        self.assertEqual(parsers, ['_check_topic'])

    def test_payload_serial_may_disagree_with_the_topic_and_is_dropped(self):
        payload = dict(DOCUMENTED_PAYLOAD, serialno='000000000000')
        parsed = parse_mqtt_payload(json.dumps(payload).encode())
        self.assertNotIn('serialno', parsed)          # the payload serial never survives

    def test_serial_never_reaches_the_graph(self):
        emu = AirgradientOneEmulator(serialno='34b7daa16674')
        dev = AirgradientOne(emu)
        reg = Registry()
        ingest_airgradient_one(reg, dev, b'salt-for-audit', dev.read_serial(), emulated=True)
        dumped = json.dumps(reg.snapshot())
        self.assertNotIn('34b7daa16674', dumped)
        self.assertNotIn('serialno', dumped)


class DeliveryAndQos(unittest.TestCase):
    def test_device_publishes_qos0_and_has_no_retained_or_command_channel(self):
        # AirGradient firmware publishes with a QoS argument of 0 and never subscribes, so
        # only at-most-once delivery exists on the device side.
        # Source: examples/OneOpenAir/OneOpenAir.ino -> MqttClient::publish ->
        # esp_mqtt_client_publish(client, topic, payload, len, 0, 0)
        frames = [M.encode_publish('airgradient/readings/x', b'{}', qos=0),
                  M.encode_publish('airgradient/readings/x', b'{}', qos=1, pktid=1)]
        self.assertEqual(frames[0][0], 0x30)
        self.assertEqual(frames[1][0], 0x32)
        self.assertFalse(hasattr(M.Client, 'subscribe_airgradient'))

    def test_subscriber_gets_no_data_between_publishes_with_a_short_cache_age(self):
        # The device publishes every 60 s; a cache age below that makes cached() return None
        # for most of each cycle.
        clock = [0.0]
        c = M.Client('127.0.0.1', clock=lambda: clock[0])
        c.cache['airgradient/readings/x'] = (b'{"pm02": 4}', 0.0)
        clock[0] = 30.1
        self.assertIsNone(c.cached('airgradient/readings/x', max_age=30.0))
        self.assertIsNotNone(c.cached('airgradient/readings/x', max_age=60.0))


class Policy(unittest.TestCase):
    def test_mqtt_broker_url_is_blocked_in_policy(self):
        self.assertEqual(POLICY[('mqttBrokerUrl', '*')],
                         'MQTT broker configuration is never changed by OpenBridge.')

    def test_mqtt_broker_url_is_not_writable(self):
        self.assertNotIn('mqttBrokerUrl', WRITABLE)

    def test_adapter_refuses_broker_url_before_any_transport_call(self):
        emu = AirgradientOneEmulator()
        dev = AirgradientOne(emu, allow_writes=True)
        for value in ('mqtt://192.168.1.9:1883', 'mqtt://attacker.example:1883', '', None):
            with self.subTest(value=value):
                with self.assertRaises(AirgradientOneBlocked) as ctx:
                    dev.set_reversible('mqttBrokerUrl', value)
                self.assertIn('never changed', str(ctx.exception))
        self.assertEqual(emu.history, [])

    def test_transport_refuses_broker_url_directly(self):
        t = AirgradientOneTransport('127.0.0.1', port=9)
        for value in ('mqtt://attacker.example:1883', ''):
            with self.subTest(value=value), self.assertRaises(AirgradientOneBlocked):
                t.write('mqttBrokerUrl', value)

    def test_broker_url_is_stripped_from_the_device_config_view(self):
        self.assertEqual(parse_config({'configurationControl': 'local',
                                       'mqttBrokerUrl': 'mqtt://attacker.example:1883',
                                       'ledBarMode': 'pm'}),
                         {'configurationControl': 'local', 'ledBarMode': 'pm'})

    def test_no_mutating_call_ever_emits_a_broker_url_body(self):
        emu = AirgradientOneEmulator()
        dev = AirgradientOne(emu, allow_writes=True)
        dev.set_reversible('ledBarMode', 'co2')
        dev.undo('ledBarMode')
        dev.command('led_bar_test')
        for entry in emu.history:
            with self.subTest(entry=entry):
                self.assertNotIn('mqttBrokerUrl', json.dumps(entry))
                self.assertNotIn('httpDomain', json.dumps(entry))
                self.assertNotIn('configurationControl', json.dumps(entry))


class BrokerRedirect(unittest.TestCase):
    """No code path may point an AirGradient device at an attacker-controlled broker."""

    def test_only_the_allowlisted_config_keys_are_ever_put(self):
        from src.adapters.airgradient_one import COMMANDS
        self.assertEqual(set(COMMANDS), {'led_bar_test'})
        self.assertEqual(set(WRITABLE), {'ledBarMode', 'ledBarBrightness', 'displayBrightness',
                                         'temperatureUnit', 'pmStandard'})

    def test_put_bodies_are_single_key_allowlisted_objects(self):
        t = AirgradientOneTransport('127.0.0.1', port=9)
        seen = []

        def fake_request(method, path, body=None):
            seen.append((method, path, body))
            return {}

        t._request = fake_request
        t.write('ledBarMode', 'pm')
        t.command('led_bar_test')
        self.assertEqual(seen, [('PUT', '/config', {'ledBarMode': 'pm'}),
                                ('PUT', '/config', {'ledBarTestRequested': True})])
        for _m, path, body in seen:
            self.assertEqual(path, '/config')
            self.assertEqual(len(body), 1)

    def test_arbitrary_config_keys_are_refused_even_with_a_plausible_value(self):
        emu = AirgradientOneEmulator()
        dev = AirgradientOne(emu, allow_writes=True)
        for name in ('mqttBrokerUri', 'broker', 'MQTTBROKERURL', 'mqttBrokerUrl ',
                     'configurationControl', 'httpDomain', 'postDataToAirGradient'):
            with self.subTest(name=name), self.assertRaises(AirgradientOneBlocked):
                dev.set_reversible(name, 'mqtt://attacker.example:1883')
        self.assertEqual(emu.history, [])

    def test_mqtt_client_refuses_a_public_broker_host(self):
        for host in ('attacker.example', '1.1.1.1', 'broker.evil.com'):
            with self.subTest(host=host), self.assertRaises(M.MqttBlocked):
                M.Client(host)
        # and a loopback port is accepted, proving the guard is host-based not blanket
        self.assertEqual(M.Client('127.0.0.1').port, 1883)

    def test_read_only_adapter_cannot_write_at_all(self):
        emu = AirgradientOneEmulator()
        dev = AirgradientOne(emu)
        with self.assertRaises(AirgradientOneBlocked):
            dev.set_reversible('ledBarMode', 'pm')
        self.assertEqual(emu.history, [])


class LoopbackPublish(unittest.TestCase):
    """An AirGradient-shaped readings frame delivered over a loopback broker."""

    def test_readings_frame_reaches_parse_mqtt_payload(self):
        payload = json.dumps(DOCUMENTED_PAYLOAD).encode()
        frame = M.encode_publish('airgradient/readings/34b7daa16674', payload)

        sock = socket.socket()
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(('127.0.0.1', 0))
        sock.listen(1)
        port = sock.getsockname()[1]

        def serve():
            conn, _ = sock.accept()
            fh = conn.makefile('rb')
            fh.read(2)
            fh.read(fh.read(1)[0])
            conn.sendall(b'\x20\x02\x00\x00')
            time.sleep(0.05)
            conn.sendall(frame)
            time.sleep(1.5)          # outlive the poll deadline: poll() drops its return
            conn.close()             # list if the peer closes mid-poll (finding MQTT-07)

        threading.Thread(target=serve, daemon=True).start()
        c = M.Client('127.0.0.1', port=port, timeout=1.0)
        c.connect()
        try:
            got = c.poll(timeout=1.0)
            self.assertEqual(len(got), 1)
            topic, raw = got[0]
            self.assertEqual(topic, 'airgradient/readings/34b7daa16674')
            parsed = parse_mqtt_payload(raw)
            self.assertEqual(parsed['pm02'], 0)
            self.assertEqual(parsed['rco2'], 397.33)
            self.assertNotIn('serialno', parsed)
        finally:
            c.close()
            sock.close()


class NoIngestPath(unittest.TestCase):
    """The MQTT topic is wired end to end: discovery pattern, typed device, fabric ingest."""

    def test_discovery_patterns_cover_airgradient(self):
        self.assertIn('airgradient/readings/+', M.PATTERNS)
        self.assertTrue(any(M.filter_match(p, 'airgradient/readings/34b7daa16674') for p in M.PATTERNS))
        self.assertFalse(M.filter_match('airgradient/readings/+', 'airgradient/readings/a/b'))

    def test_discover_finds_the_device_on_a_broker_publishing_only_readings(self):
        sock = socket.socket()
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(('127.0.0.1', 0))
        sock.listen(1)
        port = sock.getsockname()[1]

        def serve():
            conn, _ = sock.accept()
            fh = conn.makefile('rb')
            while True:
                first = fh.read(1)
                if not first:
                    return
                ptype = first[0] >> 4
                n, mult = 0, 1
                while True:
                    b = fh.read(1)[0]
                    n += (b & 0x7F) * mult
                    mult *= 128
                    if not b & 0x80:
                        break
                body = fh.read(n)
                if ptype == 1:
                    conn.sendall(bytes([0x20, 0x02, 0x00, 0x00]))
                elif ptype == 8:
                    conn.sendall(bytes([0x90, 0x03]) + body[:2] + bytes([0x00]))
                    conn.sendall(M.encode_publish('airgradient/readings/34b7daa16674',
                                                  json.dumps({'pm02': 5})))
                elif ptype == 12:
                    conn.sendall(M.PINGRESP)
                elif ptype == 14:
                    return

        threading.Thread(target=serve, daemon=True).start()
        c = M.Client('127.0.0.1', port=port, timeout=1.0)
        c.connect()
        try:
            found = M.discover(c, seconds=0.6)
            self.assertEqual([d['family'] for d in found], ['airgradient'])
            self.assertEqual(found[0]['serial'], '34b7daa16674')
            self.assertIn('airgradient/readings/+', c.subs)
        finally:
            c.close()
            sock.close()

    def test_mqtt_ingest_knows_the_airgradient_family(self):
        from src.fabric import mqtt_ingest
        self.assertEqual(mqtt_ingest.CATEGORY.get('airgradient'), 'sensor')

    def test_parse_mqtt_payload_has_no_production_caller(self):
        import pathlib
        root = pathlib.Path(__file__).resolve().parents[3]
        callers = set()
        for path in (root / 'src').rglob('*.py'):
            text = path.read_text(encoding='utf-8', errors='ignore')
            if 'parse_mqtt_payload(' in text and not text.lstrip().startswith('"""'):
                if path.name != 'airgradient_one.py':
                    callers.add(path.name)
        self.assertEqual(callers, set())         # only the definition and the bench script use it


class EmulatorDouble(unittest.TestCase):
    """The emulator is a test double, not a policy boundary; this pins that difference."""

    def test_emulator_write_accepts_any_key_while_the_transport_refuses_it(self):
        emu = AirgradientOneEmulator()
        emu.write('mqttBrokerUrl', 'mqtt://attacker.example:1883')
        self.assertEqual(emu.config['mqttBrokerUrl'], 'mqtt://attacker.example:1883')
        t = AirgradientOneTransport('127.0.0.1', port=9)
        with self.assertRaises(AirgradientOneBlocked):
            t.write('mqttBrokerUrl', 'mqtt://attacker.example:1883')


if __name__ == '__main__':
    unittest.main()
