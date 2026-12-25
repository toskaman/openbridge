"""ChinaPC W6 runner against hostile loopback servers and a real TCP broker. SIMULATED / EMULATED.

Real HTTP on 127.0.0.1 (Home Assistant shape, chaos modes) and a real MQTT ``FakeBroker`` socket
seeded from ``ZbdongleEBridgeEmulator`` stand in for the ChinaPC (SZBOX) W6 running Home Assistant
OS with a Sonoff ZBDongle-E. These tests check the runner's failure handling. They say nothing
about the real W6 and are never counted as hardware proof.
"""
import functools
import json
import socket
import struct
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace

from dev import w6_eval as W
from src.adapters import home_assistant as HA
from src.adapters import mqtt as M
from src.adapters.sonoff_zigbee_emulator import ZbdongleEBridgeEmulator
from src.runtime.watchers import Watchers
from tests.fabric import test_home_assistant as T
from tests.fabric.test_mqtt import FakeBroker
from tests.unit.test_w6_eval import Clock, ScriptedHA, door_then_plug, DOOR, PLUG

USB_OK = 'Bus 001 Device 003: ID 1a86:55d4 QinHeng Electronics SONOFF Zigbee 3.0 USB Dongle Plus V2'
TS = '2026-12-10T10:05:00+00:00'


_held_ports = []


def free_closed_port():
    """A port nobody listens on, held bound by this process until module teardown.

    Bind-and-hold instead of bind-and-close: the port cannot be recycled by another
    process between the probe and the test, and a bound-but-not-listening socket still
    refuses connections exactly like a closed one.
    """
    probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    probe.bind(('127.0.0.1', 0))
    _held_ports.append(probe)
    return probe.getsockname()[1]


def tearDownModule():
    for held in _held_ports:
        held.close()
    _held_ports.clear()


class HaServer:
    """Loopback Home Assistant REST shape with switchable chaos modes. SIMULATED."""

    def __init__(self, components=('mqtt',), door='off', plug='off', mode='ok'):
        self.components = list(components)
        self.door, self.plug, self.mode = door, plug, mode
        outer = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def _send(self, code, doc):
                body = json.dumps(doc).encode()
                self.send_response(code)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                try:
                    self.wfile.write(body)
                except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                    pass          # the chaos client may already be gone (slow mode)

            def do_GET(self):
                if outer.mode == 'http401':
                    return self._send(401, {'message': 'Unauthorized'})
                if outer.mode == 'http503':
                    return self._send(503, {'message': 'Service Unavailable'})
                if outer.mode == 'slow':
                    time.sleep(3)
                if outer.mode == 'truncated':
                    self.send_response(200)
                    self.send_header('Content-Type', 'application/json')
                    self.send_header('Content-Length', '5000')
                    self.end_headers()
                    try:
                        self.wfile.write(b'{"message": "API')
                    except (BrokenPipeError, ConnectionResetError):
                        pass
                    self.close_connection = True
                    return
                if self.path == '/api/':
                    return self._send(200, {'message': 'API running.'})
                if self.path == '/api/config':
                    return self._send(200, {'version': '2026.12.0', 'components': outer.components})
                if self.path == '/api/states':
                    return self._send(200, [self._entity(DOOR, outer.door), self._entity(PLUG, outer.plug)])
                if self.path.startswith('/api/states/'):
                    eid = self.path.rsplit('/', 1)[-1]
                    state = outer.door if eid == DOOR else outer.plug
                    return self._send(200, self._entity(eid, state))
                return self._send(404, {'message': 'not found'})

            def _entity(self, eid, state):
                return {'entity_id': eid, 'state': state, 'last_changed': TS,
                        'last_updated': TS, 'attributes': {}}

        self.srv = ThreadingHTTPServer(('127.0.0.1', 0), H)
        self.srv.daemon_threads = True
        threading.Thread(target=self.srv.serve_forever, kwargs={'poll_interval': 0.05}, daemon=True).start()
        self.port = self.srv.server_port

    def client(self, timeout=2.0):
        return HA.HomeAssistant('http://127.0.0.1:%d' % self.port, 'tok',
                                http=functools.partial(HA._http, timeout=timeout))

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()


class BridgeBroker(FakeBroker):
    """FakeBroker that also serves Sonoff ZBDongle-E bridge topics. EMULATED."""

    def __init__(self, bridge_state='online', include_info=True, device_payload=None, friendly='lamp_plug',
                 refuse_subs=False, state_delay_s=0.0, device_availability=None):
        super().__init__(refuse_subs=refuse_subs)
        self.bridge_state, self.include_info = bridge_state, include_info
        self.device_payload, self.friendly = device_payload, friendly
        self.device_availability = device_availability
        self.state_delay_s = state_delay_s
        self.bridge = ZbdongleEBridgeEmulator(devices=[])

    def _retained(self, send, filt):
        if filt == 'zigbee2mqtt/bridge/state' and self.state_delay_s:
            time.sleep(self.state_delay_s)          # slow broker: retained arrives late, after a fixed spin would give up
        super()._retained(send, filt)
        for topic, payload in self.bridge.mqtt_payloads().items():
            if topic == 'zigbee2mqtt/bridge/state':
                payload = json.dumps({'state': self.bridge_state}).encode()
            if topic == 'zigbee2mqtt/bridge/info' and not self.include_info:
                continue
            if M.filter_match(filt, topic):
                self._send_pub(send, topic, payload)
        if self.device_payload is not None and M.filter_match(filt, 'zigbee2mqtt/' + self.friendly):
            self._send_pub(send, 'zigbee2mqtt/' + self.friendly, self.device_payload)
        if self.device_availability is not None and M.filter_match(filt, 'zigbee2mqtt/' + self.friendly + '/availability'):
            self._send_pub(send, 'zigbee2mqtt/' + self.friendly + '/availability', self.device_availability)


class PartialFailure(unittest.TestCase):
    """Case 1: HA answers 200, Z2M offline, entities unavailable. Layer 2 is first faulty."""

    def test_ha_ok_z2m_ko_isolated_to_layer_2(self):
        ha_srv, broker = HaServer(door='unavailable', plug='unavailable'), BridgeBroker(bridge_state='offline')
        try:
            d = W.collect_diagnosis(ha_srv.client(), DOOR, PLUG, mqtt_host='127.0.0.1',
                                    mqtt_port=broker.port, usb_text=USB_OK)
        finally:
            ha_srv.close()
            broker.close()
        self.assertEqual([l['layer'] for l in d['layers']], [1, 2, 3, 4])
        self.assertEqual(d['layers'][0]['status'], 'OK')          # layer 1: HA REST answers
        self.assertEqual(d['layers'][1]['status'], 'FAIL')        # layer 2: entities unavailable
        self.assertEqual(d['layers'][2]['status'], 'FAIL')        # layer 3: bridge offline
        self.assertEqual(d['faulty_layer'], 2)
        kinds = [f['kind'] for layer in d['layers'] for f in layer['findings']]
        self.assertIn('OBSERVED', kinds)
        self.assertTrue(any(f['kind'] == 'INFERRED' for l in d['layers'] for f in l['findings']))


class BrokerDown(unittest.TestCase):
    """Case 2: unreachable broker and broker cut mid-run fail cleanly, never a false PASS."""

    def test_unreachable_broker_is_layer_3_not_a_crash(self):
        ha_srv = HaServer()
        try:
            d = W.collect_diagnosis(ha_srv.client(), DOOR, PLUG, mqtt_host='127.0.0.1',
                                    mqtt_port=free_closed_port(), usb_text=USB_OK)
        finally:
            ha_srv.close()
        self.assertEqual(d['layers'][2]['status'], 'FAIL')
        self.assertEqual(d['faulty_layer'], 3)
        self.assertEqual(d['recovery'], 'software')
        self.assertTrue(d['probe']['mqtt_error'])

    def test_broker_cut_mid_run_readback_never_fresh_on(self):
        broker = BridgeBroker(device_payload={'state': 'ON'})
        client = M.Client('127.0.0.1', broker.port)
        topic = 'zigbee2mqtt/lamp_plug'
        try:
            client.connect()
            client.subscribe(topic)
            self.assertTrue(W._wait_topics(client, [topic], timeout_s=3.0), 'retained device state never arrived')
            self.assertEqual(W.parse_bridge_state(client.cached(topic)), 'on')
            # Reuse the same readback closure mid-run (a fresh device would re-subscribe).
            readback = W._z2m_readback(client, 'lamp_plug')
            self.assertEqual(readback()['power'], 'on')
            broker.close()
            payload = client.cache[topic][0]
            client.cache[topic] = (payload, client.clock() - 45.0)
            try:
                result = readback()
            except M.MqttError:
                result = None          # captured: a cut broker surfaces as an error, never fresh data
            if result is not None:
                self.assertIsNone(result['power'], result)
                self.assertGreater(result['age_s'], 30.0, result)
                self.assertNotEqual(result['power'], 'on')
        finally:
            broker.close()
            client.close()


class RetainedStale(unittest.TestCase):
    """Case 3: a retained bridge online is not trusted when info is absent or entities deny it."""

    def test_freshness_cross_checks(self):
        self.assertEqual(W.bridge_freshness('online', True, age_s=5, entities_available=True),
                         {'state': 'online', 'stale_suspect': False, 'reasons': []})
        no_info = W.bridge_freshness('online', False, age_s=5, entities_available=True)
        self.assertTrue(no_info['stale_suspect'])
        old = W.bridge_freshness('online', True, age_s=9999, entities_available=True)
        self.assertTrue(old['stale_suspect'])
        denied = W.bridge_freshness('online', True, age_s=5, entities_available=False)
        self.assertTrue(denied['stale_suspect'])

    def test_retained_online_without_info_fails_layer_3(self):
        broker = BridgeBroker(bridge_state='online', include_info=False)
        try:
            client = M.Client('127.0.0.1', broker.port)
            client.connect()
            for topic in ('zigbee2mqtt/bridge/state', 'zigbee2mqtt/bridge/info'):
                client.subscribe(topic)
            self.assertTrue(W._wait_topics(client, ['zigbee2mqtt/bridge/state'], timeout_s=3.0),
                            'retained bridge state never arrived')
            state = W.parse_bridge_state(client.cached('zigbee2mqtt/bridge/state', max_age=1e9))
            info = W.parse_bridge_info(client.cached('zigbee2mqtt/bridge/info', max_age=1e9))
            client.close()
        finally:
            broker.close()
        self.assertEqual(state, 'online')                          # the retained value lies by omission
        probe = {'ha_ping_ok': True, 'components': ['mqtt'], 'door_state': 'off', 'plug_state': 'off',
                 'mqtt_connected': True, 'bridge_state': state, 'bridge_info_present': info is not None,
                 'bridge_age_s': 1.0, 'z2m_device_present': None, 'usb_text': USB_OK}
        d = W.diagnose_layers(probe)
        self.assertEqual(d['layers'][2]['status'], 'FAIL')
        self.assertEqual(d['faulty_layer'], 3)
        self.assertTrue(any('stale' in f['name'] or 'fresh' in f['name'] for f in d['layers'][2]['findings']))


class ChaosHa(unittest.TestCase):
    """Case 4: hostile HTTP on HA (503, truncated, slow, reset) during probes and trials."""

    def test_http_503_fails_closed_and_diagnose_names_layer_1(self):
        srv = HaServer(mode='http503')
        try:
            with self.assertRaises(HA.HAError):
                srv.client().ping()
            d = W.collect_diagnosis(srv.client(), DOOR, PLUG, usb_text=USB_OK)
        finally:
            srv.close()
        self.assertEqual(d['layers'][0]['status'], 'FAIL')
        self.assertEqual(d['faulty_layer'], 1)

    def test_truncated_body_is_ha_error(self):
        srv = HaServer(mode='truncated')
        try:
            with self.assertRaises(HA.HAError):
                srv.client().states()
        finally:
            srv.close()

    def test_slow_server_times_out_as_ha_error(self):
        srv = HaServer(mode='slow')
        try:
            with self.assertRaises(HA.HAError):
                srv.client(timeout=0.3).ping()
        finally:
            srv.close()

    def test_tcp_reset_is_ha_error(self):
        lsock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        lsock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        lsock.bind(('127.0.0.1', 0))
        lsock.listen(1)
        stop = threading.Event()

        def killer():
            while not stop.is_set():
                try:
                    conn, _ = lsock.accept()
                except OSError:
                    return
                conn.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack('ii', 1, 0))
                conn.close()

        threading.Thread(target=killer, daemon=True).start()
        try:
            cli = HA.HomeAssistant('http://127.0.0.1:%d' % lsock.getsockname()[1], 't')
            with self.assertRaises(HA.HAError):
                cli.ping()
        finally:
            stop.set()
            lsock.close()

    def test_trial_against_dead_ha_is_ha_unreachable_not_a_crash(self):
        dead = HA.HomeAssistant('http://127.0.0.1:%d' % free_closed_port(), 't')
        r = W.run_trial(dead, DOOR, PLUG, wait_open_s=2.0, poll_s=0.1)
        self.assertEqual(r['status'], 'HA_UNREACHABLE')


class ConflictAndDongle(unittest.TestCase):
    """Cases 5 and 6: zha + z2m conflict, dongle missing, serial drift."""

    def test_double_stack_conflict_blocks(self):
        ha_srv, broker = HaServer(components=('zha', 'mqtt')), BridgeBroker(bridge_state='online')
        try:
            d = W.collect_diagnosis(ha_srv.client(), DOOR, PLUG, mqtt_host='127.0.0.1',
                                    mqtt_port=broker.port, usb_text=USB_OK)
        finally:
            ha_srv.close()
            broker.close()
        self.assertTrue(d['conflict'])
        self.assertEqual(d['layers'][1]['status'], 'FAIL')
        self.assertEqual(d['faulty_layer'], 2)
        with self.assertRaises(SystemExit):
            W.require_stack(d['stack'], 'zha')

    def test_usb_serial_pinning_and_drift(self):
        bare = USB_OK + '\n/dev/ttyACM1'
        r = W.parse_usb_serial(bare)
        self.assertTrue(r['dongle_present'])
        self.assertEqual(r['bare_ttyacm'], ['/dev/ttyACM1'])
        self.assertFalse(r['pinned'])
        self.assertIn('/dev/serial/by-id', r['drift_warning'])
        pinned = W.parse_usb_serial(USB_OK + '\n/dev/serial/by-id/usb-Sonoff_ZBDongle-E-if00-port0')
        self.assertTrue(pinned['pinned'])
        self.assertIsNone(pinned['drift_warning'])
        self.assertIsNone(W.parse_usb_serial(None)['dongle_present'])

    def test_dongle_missing_is_layer_4_fail(self):
        probe = {'ha_ping_ok': True, 'components': ['mqtt'], 'door_state': 'off', 'plug_state': 'off',
                 'mqtt_connected': True, 'bridge_state': 'online', 'bridge_info_present': True,
                 'bridge_age_s': 1.0, 'z2m_device_present': None,
                 'usb_text': 'Bus 001 Device 002: ID 8087:0aaa Intel Bluetooth'}
        d = W.diagnose_layers(probe)
        self.assertEqual(d['layers'][3]['status'], 'FAIL')
        self.assertEqual(d['faulty_layer'], 4)
        self.assertEqual(d['recovery'], 'inspect_on_site')


class ClockSkewAndBattery(unittest.TestCase):
    """Cases 7 and 8: NTP jump rejected, battery door unknown is not a dead dongle."""

    def test_plug_before_door_is_clock_skew(self):
        timelines = {DOOR: [(0, 'off', '2026-12-10T10:00:00+00:00'),
                            (1.0, 'on', '2026-12-10T10:05:00.500000+00:00')],
                     PLUG: [(0, 'off', '2026-12-10T09:59:00+00:00'),
                            (2.0, 'on', '2026-12-10T10:05:00.100000+00:00')]}
        clock = Clock()
        r = W.run_trial(ScriptedHA(clock, timelines), DOOR, PLUG, clock=clock, sleep=clock.sleep, poll_s=0.1)
        self.assertEqual(r['status'], 'CLOCK_SKEW')
        self.assertIsNone(r['latency_ms'])
        self.assertLess(r['raw_delta_ms'], 0)
        self.assertEqual(W.summarize([r])['failures'], {'CLOCK_SKEW': 1})

    def test_battery_door_unknown_passes_with_flag_but_unavailable_fails(self):
        before = {'taken_at': '2026-12-10T10:00:00+00:00', 'z2m': {'bridge': 'online'}}

        def after(door_state):
            return {'taken_at': '2026-12-10T10:06:00+00:00', 'api_ok': True, 'api_wait_s': 95.0,
                    'z2m_wait_s': 100.0, 'entities_wait_s': 110.0,
                    'last_boot': '2026-12-10T10:03:30+00:00', 'door': {'state': door_state},
                    'plug': {'state': 'off'}, 'automation': {'state': 'on'}, 'z2m': {'bridge': 'online'}}

        r = W.evaluate_power(before, after('unknown'), USB_OK, {'status': 'VERIFIED'})
        self.assertEqual(r['status'], 'PASS')
        self.assertEqual(r['readiness']['door_class'], 'battery_unknown')
        self.assertEqual(r['readiness']['entities_wait_s'], 110.0)
        r2 = W.evaluate_power(before, after('unavailable'), USB_OK, {'status': 'VERIFIED'})
        self.assertEqual(r2['status'], 'FAIL')
        self.assertEqual(r2['readiness']['door_class'], 'unavailable')

    def test_plug_power_on_behavior_is_classified_not_guessed(self):
        self.assertEqual(W.classify_plug_after_boot('on', 'off', 'off')['class'], 'as_configured')
        self.assertEqual(W.classify_plug_after_boot('on', 'off', 'previous')['class'], 'not_as_configured')
        self.assertEqual(W.classify_plug_after_boot('on', 'on', 'previous')['class'], 'as_configured')
        self.assertEqual(W.classify_plug_after_boot(None, 'off', None)['class'], 'unknown')


class UncertainPhase4(unittest.TestCase):
    """Case 9: unverified ha_set stays UNCERTAIN; no blind undo, no resend."""

    def _fake(self, set_state):
        calls = []
        ha = SimpleNamespace(state=lambda eid: {'state': 'off'})

        def execute(prim, key, params, consent=False):
            calls.append((prim, consent))
            if prim == 'ha_set' and not consent:
                return {'state': 'BLOCKED', 'verified': False, 'errors': ['consent required'], 'transaction_id': None}
            if prim == 'ha_set':
                return {'state': set_state, 'verified': False, 'errors': ['read-back missing'], 'transaction_id': 'tx-9'}
            if prim == 'ha_command':
                return {'state': 'BLOCKED', 'verified': False, 'errors': ['refused'], 'transaction_id': None}
            return {'state': 'REVERTED', 'verified': True, 'errors': [], 'transaction_id': 'tx-9'}

        return ha, SimpleNamespace(execute=execute), calls

    def test_uncertain_change_skips_undo(self):
        for state in ('UNCERTAIN', 'EXECUTED_UNVERIFIED'):
            ha, ex, calls = self._fake(state)
            r = W.phase4(ex, ha, 'key-plug', PLUG)
            self.assertEqual(r['status'], 'FAIL')
            self.assertTrue(r['steps'][1]['uncertain'], r)
            self.assertIn('skipped', r['steps'][2]['reason'])
            self.assertTrue(r['steps'][2]['uncertain'])
            self.assertNotIn('ha_undo', [prim for prim, _consent in calls])
            self.assertEqual(sum(1 for prim, consent in calls if prim == 'ha_set' and consent), 1, calls)
            self.assertEqual(sum(1 for prim, _consent in calls if prim == 'ha_set'), 2, calls)

    def test_blocked_change_is_not_uncertain_and_skips_undo(self):
        ha, ex, calls = self._fake('BLOCKED')
        r = W.phase4(ex, ha, 'key-plug', PLUG)
        self.assertEqual(r['status'], 'FAIL')
        self.assertEqual(r['steps'][1]['receipt_state'], 'BLOCKED')
        self.assertFalse(r['steps'][1]['uncertain'], r)
        self.assertFalse(r['steps'][2]['uncertain'], r)
        self.assertIn('skipped', r['steps'][2]['reason'])
        self.assertNotIn('UNCERTAIN', r['steps'][2]['reason'])
        self.assertNotIn('ha_undo', [prim for prim, _consent in calls])
        self.assertEqual(sum(1 for prim, consent in calls if prim == 'ha_set' and consent), 1, calls)


class WatchersLoop(unittest.TestCase):
    """Case 10: Watchers emit unavailable on loss and cleared on return. EMULATED executor."""

    def test_unavailable_then_cleared(self):
        class StubEx:
            def __init__(self):
                self.value, self.state, self.events = 'off', 'VERIFIED', []

            def execute(self, prim, key, params):
                if self.state != 'VERIFIED':
                    return {'state': self.state, 'errors': ['device gone'], 'result': {}}
                return {'state': 'VERIFIED', 'errors': [],
                        'result': {'facts': [{'name': 'power', 'value': self.value, 'unit': '', 'kind': 'OBSERVED'}]}}

            def emit(self, kind, **kw):
                self.events.append({'kind': kind, **kw})

        ex = StubEx()
        w = Watchers(ex, sleep=lambda s: True)
        wid = w.start('dev-plug', 'power', 'eq', 'on', 30, lifetime_s=120)['watch_id']
        time.sleep(0.3)                                   # background first check: value off, no event
        ex.value = 'on'
        w.check_once(wid)                                # triggered
        ex.state = 'EXECUTED_UNVERIFIED'
        w.check_once(wid)                                # unavailable
        ex.state, ex.value = 'VERIFIED', 'off'
        w.check_once(wid)                                # cleared
        kinds = [e['kind'] for e in ex.events]
        self.assertEqual(kinds, ['watch_triggered', 'watch_unavailable', 'watch_cleared'], ex.events)
        # Payloads, not just kinds: the consumer downstream keys on these exact fields.
        triggered, unavailable, cleared = ex.events
        self.assertEqual((triggered['watch_id'], triggered['device_key'], triggered['finding']),
                         (wid, 'dev-plug', 'power'))
        self.assertEqual((triggered['value'], triggered['op'], triggered['threshold'], triggered['finding_kind']),
                         ('on', 'eq', 'on', 'OBSERVED'))
        self.assertEqual((unavailable['watch_id'], unavailable['state'], unavailable['errors']),
                         (wid, 'EXECUTED_UNVERIFIED', ['device gone']))
        self.assertEqual((cleared['watch_id'], cleared['finding'], cleared['value']),
                         (wid, 'power', 'off'))


class ReadinessAndSoak(unittest.TestCase):
    """Readiness split (step 2) and case 11: multi-cycle power loss plus soak, all emulated."""

    def test_wait_ready_measures_each_wait_separately(self):
        clock = Clock()
        timelines = {DOOR: [(0, 'unknown', TS)],
                     PLUG: [(0, 'unavailable', TS), (30.0, 'off', TS)]}
        ha = ScriptedHA(clock, timelines)
        ha.ping = lambda: {'ok': True, 'message': 'API running.'}   # ScriptedHA has no ping of its own
        r = W.wait_ready(ha, DOOR, PLUG, z2m_state=lambda: 'online' if clock() >= 20 else 'offline',
                         timeout_s=120, poll_s=5.0, clock=clock, sleep=clock.sleep)
        self.assertEqual(r['api_wait_s'], 0.0)
        self.assertEqual(r['z2m_wait_s'], 20.0)
        self.assertEqual(r['entities_wait_s'], 30.0)
        self.assertEqual(r['door_state'], 'unknown')
        self.assertTrue(r['ready'])

    def test_five_power_cycles_and_soak_all_verified(self):
        T.Base.setUpClass()
        try:
            self._five_cycles()
        finally:
            T.Base.tearDownClass()

    def _five_cycles(self):
        for _cycle in range(5):
            clock = Clock()
            trial = W.run_trial(ScriptedHA(clock, door_then_plug()), DOOR, PLUG,
                                clock=clock, sleep=clock.sleep, poll_s=0.1,
                                readback=lambda: {'channel': 'zigbee2mqtt/lamp_plug', 'power': 'on'})
            self.assertEqual(trial['status'], 'VERIFIED')
            base = T.Base()
            base.setUp()
            try:
                from src.fabric.home_assistant_ingest import ingest_home_assistant
                from src.fabric.registry import Registry
                from src.runtime.primitives import Executor
                reg, bridge = Registry(), base.ha()
                self.assertEqual(ingest_home_assistant(reg, bridge, b'salt')['status'], 'OK')
                keys = {d['ha_entity']: k for k, d in reg.devices.items() if d.get('ha_entity')}
                ex = Executor(SimpleNamespace(fabric_registry=reg, fabric_snapshot=reg.snapshot(),
                                              fabric_adapters=lambda p=None: {'home_assistant': bridge}))
                r = W.phase4(ex, bridge, keys['switch.coffee'], 'switch.coffee')
                self.assertEqual(r['status'], 'PASS', r)
                self.assertEqual(T.FakeHA.states['switch.coffee']['state'], 'off')
            finally:
                base.tearDown()


class ResearchGaps(unittest.TestCase):
    """Gaps found by web research and peer audit: firmware floor, join state, channel, auth,
    refused subscriptions, slow retained delivery, read-back age, cross-clock reboot check."""

    HEALTHY = {'ha_ping_ok': True, 'ha_version': '2026.12.0', 'components': ['mqtt'],
               'door_state': 'off', 'plug_state': 'off', 'mqtt_connected': True,
               'bridge_state': 'online', 'bridge_info_present': True, 'bridge_age_s': 1.0,
               'z2m_device_present': None, 'permit_join': False, 'channel': 25,
               'firmware': '7.4.4 [GA]', 'coordinator_type': 'EmberZNet', 'usb_text': USB_OK}

    def test_ember_firmware_floor_and_info_flags(self):
        self.assertTrue(W.ember_firmware_ok('7.4.4 [GA]'))
        self.assertTrue(W.ember_firmware_ok('8.0.3.0_sw_flow'))
        self.assertFalse(W.ember_firmware_ok('6.10.3'))
        self.assertFalse(W.ember_firmware_ok('7.4.3'))
        self.assertIsNone(W.ember_firmware_ok('garbage'))
        self.assertIsNone(W.ember_firmware_ok(None))
        flags = W.bridge_info_flags(b'{"permit_join": true, "network": {"channel": 11}}')
        self.assertEqual(flags, {'permit_join': True, 'channel': 11})
        self.assertEqual(W.bridge_info_flags(b'not json'), {'permit_join': None, 'channel': None})

    def test_diagnose_warns_on_join_channel_firmware_and_coordinator(self):
        probe = dict(self.HEALTHY, permit_join=True, channel=11, firmware='6.10.3', coordinator_type='zstack')
        d = W.diagnose_layers(probe)
        self.assertEqual(d['layers'][2]['status'], 'WARN')
        self.assertIsNone(d['faulty_layer'])                     # warnings are not failures
        names = [f['name'] for f in d['layers'][2]['findings']]
        for expected in ('permit_join_open', 'channel_warning', 'firmware_below_floor', 'coordinator_type_unexpected'):
            self.assertIn(expected, names)
        clean = W.diagnose_layers(dict(self.HEALTHY))
        self.assertEqual(clean['layers'][2]['status'], 'OK')

    def test_compare_gates_on_firmware_and_devices(self):
        def doc(phase, firmware, door=DOOR):
            return {'phase': phase, 'door': door, 'plug': PLUG,
                    'summary': W.summarize([{'status': 'VERIFIED', 'latency_ms': 300}] * 5),
                    'firmware': firmware}
        zha = doc('phase1', {'coordinator_firmware': '7.4.3'})
        z2m = doc('phase2', {'firmware': '7.4.4'})
        c = W.compare(zha, z2m)
        self.assertFalse(c['firmware_match'])
        self.assertTrue(c['verdict'].startswith('incomparable: coordinator firmware'))
        c2 = W.compare(zha, doc('phase2', {'firmware': '7.4.3'}, door='binary_sensor.other'))
        self.assertTrue(c2['verdict'].startswith('incomparable: the two phases'))
        same = W.compare(doc('phase1', {'coordinator_firmware': '7.4.4'}), doc('phase2', {'firmware': '7.4.4'}))
        self.assertTrue(same['firmware_match'])
        self.assertTrue(same['verdict'].startswith('median latency:'))

    def test_reboot_check_uses_w6_clock_on_both_sides(self):
        before = {'taken_at': '2026-12-10T10:00:00+00:00', 'last_boot': '2026-12-10T09:00:00+00:00',
                  'plug': {'state': 'off'}, 'z2m': {'bridge': 'online'}}
        after = {'taken_at': '2026-12-10T10:06:00+00:00', 'api_ok': True, 'last_boot': '2026-12-10T09:03:30+00:00',
                 'door': {'state': 'off'}, 'plug': {'state': 'off'}, 'automation': {'state': 'on'},
                 'z2m': {'bridge': 'online'}}
        r = W.evaluate_power(before, after, USB_OK, {'status': 'VERIFIED'})
        self.assertEqual((r['status'], r['checks']['rebooted_after_cut']), ('PASS', True))
        skewed = dict(after, taken_at='2026-12-10T09:02:00+00:00')
        r2 = W.evaluate_power(before, skewed, USB_OK, {'status': 'VERIFIED'})
        self.assertTrue(r2['clock_suspect'])
        self.assertIsNone(r2['uptime_s'])

    def test_http401_is_auth_failure_not_dead_host(self):
        srv = HaServer(mode='http401')
        try:
            with self.assertRaises(HA.HABlocked):
                srv.client().ping()
            d = W.collect_diagnosis(srv.client(), DOOR, PLUG, usb_text=USB_OK)
        finally:
            srv.close()
        self.assertEqual(d['layers'][0]['status'], 'FAIL')
        self.assertTrue(d['probe']['ha_auth_failed'])
        self.assertEqual(d['recovery'], 'software')
        self.assertIn('ha_auth', [f['name'] for f in d['layers'][0]['findings']])

    def test_refused_subscription_keeps_tcp_truth(self):
        ha_srv, broker = HaServer(), BridgeBroker(refuse_subs=True)
        try:
            d = W.collect_diagnosis(ha_srv.client(), DOOR, PLUG, mqtt_host='127.0.0.1',
                                    mqtt_port=broker.port, usb_text=USB_OK)
        finally:
            ha_srv.close()
            broker.close()
        self.assertTrue(d['probe']['mqtt_connected'])
        self.assertEqual(d['layers'][2]['status'], 'FAIL')
        self.assertIn('mqtt_subscribe_refused', [f['name'] for f in d['layers'][2]['findings']])

    def test_slow_retained_delivery_still_reads_bridge(self):
        ha_srv, broker = HaServer(), BridgeBroker(state_delay_s=1.5)
        try:
            d = W.collect_diagnosis(ha_srv.client(), DOOR, PLUG, mqtt_host='127.0.0.1',
                                    mqtt_port=broker.port, usb_text=USB_OK)
        finally:
            ha_srv.close()
            broker.close()
        self.assertEqual(d['probe']['bridge_state'], 'online', d['layers'][2])
        self.assertTrue(d['probe']['bridge_info_present'], d['layers'][2])
        self.assertIsNone(d['faulty_layer'], d['layers'][2])
        self.assertEqual(d['layers'][2]['status'], 'OK', d['layers'][2])

    def test_readback_age_bounds_stale_power(self):
        topic = 'zigbee2mqtt/lamp_plug'
        broker = BridgeBroker(device_payload={'state': 'ON'})
        client = M.Client('127.0.0.1', broker.port)
        try:
            client.connect()
            client.subscribe(topic)
            self.assertTrue(W._wait_topics(client, [topic], timeout_s=3.0), 'retained device state never arrived')
            self.assertIsNotNone(client.cached(topic))
            readback = W._z2m_readback(client, 'lamp_plug')
            # First call subscribes the device (real subscribe/poll); later calls reuse
            # those subs, so ageing the cache entry is not overwritten by retained re-delivery.
            self.assertEqual(readback()['power'], 'on')
            payload = client.cache[topic][0]
            client.cache[topic] = (payload, client.clock() - 29.0)
            fresh = readback()
            self.assertEqual(fresh['power'], 'on', fresh)
            self.assertGreaterEqual(fresh['age_s'], 29.0)
            self.assertLess(fresh['age_s'], 30.0)
            client.cache[topic] = (payload, client.clock() - 31.0)
            stale = readback()
            self.assertIsNone(stale['power'], stale)
            self.assertGreaterEqual(stale['age_s'], 31.0)
        finally:
            client.close()
            broker.close()


class SoakBench(unittest.TestCase):
    """Day 14 / Day 30 soak recorder: flapping, reboot detection, dead host, CLI surface."""

    BOOT = 'sensor.last_boot'

    def test_soak_counts_flap_reboot_and_unknown(self):
        clock = Clock()
        timelines = {DOOR: [(0, 'unknown', TS)],
                     PLUG: [(0, 'off', TS), (25.0, 'unavailable', TS), (50.0, 'off', TS)],
                     self.BOOT: [(0, '2026-12-10T09:00:00+00:00', TS), (30.0, '2026-12-10T09:03:30+00:00', TS)]}
        ha = ScriptedHA(clock, timelines)
        ha.ping = lambda: {'ok': True, 'message': 'API running.'}
        seen = []
        r = W.run_soak(ha, door=DOOR, plug=PLUG, boot_sensor=self.BOOT, duration_s=60, interval_s=20,
                       clock=clock, sleep=clock.sleep, on_record=seen.append)
        self.assertEqual((r['samples'], len(seen)), (4, 4))
        self.assertEqual(r['api_availability'], 1.0)
        self.assertEqual(r['tag_counts'].get('plug_unavailable'), 1)
        self.assertEqual(r['tag_counts'].get('door_unknown'), 4)
        self.assertEqual(r['reboots_seen'], 1)

    def test_soak_sample_on_dead_host_never_raises(self):
        dead = HA.HomeAssistant('http://127.0.0.1:%d' % free_closed_port(), 't')
        rec = W.soak_sample(dead, door=DOOR, plug=PLUG)
        self.assertFalse(rec['api_ok'])
        self.assertEqual(rec['tags'], ['api_down'])

    def test_soak_parser_surface(self):
        args = W.build_parser().parse_args(['soak', '--door', DOOR, '--plug', PLUG, '--duration-h', '720'])
        self.assertEqual((args.cmd, args.duration_h, args.interval_s), ('soak', 720.0, 300.0))


class ReviewFixes(unittest.TestCase):
    """Regression tests for the adversarial review of dev/w6_eval.py (major findings)."""

    def test_summarize_verified_without_latency_counts(self):
        s = W.summarize([{'status': 'VERIFIED', 'latency_ms': None, 'latency_unavailable': True}])
        self.assertEqual((s['verified'], s['success_rate'], s['failures']), (1, 1.0, {}))

    def test_compare_incomparable_carries_no_delta(self):
        def doc(phase, door=DOOR):
            return {'phase': phase, 'door': door, 'plug': PLUG,
                    'summary': W.summarize([{'status': 'VERIFIED', 'latency_ms': 300}] * 5),
                    'firmware': {'firmware': '7.4.4'}}
        c = W.compare(doc('phase1'), doc('phase2', door='binary_sensor.other'))
        self.assertTrue(c['verdict'].startswith('incomparable'))
        self.assertNotIn('delta_ms', c)

    def test_plug_behavior_unknown_is_incomplete_not_fail(self):
        before = {'taken_at': '2026-12-10T10:00:00+00:00', 'plug': {'state': None}, 'z2m': {'bridge': 'online'}}
        after = {'taken_at': '2026-12-10T10:06:00+00:00', 'api_ok': True, 'last_boot': '2026-12-10T10:03:30+00:00',
                 'door': {'state': 'off'}, 'plug': {'state': 'on', 'power_on_behavior': 'previous'},
                 'automation': {'state': 'on'}, 'z2m': {'bridge': 'online'}}
        r = W.evaluate_power(before, after, USB_OK, {'status': 'VERIFIED'})
        self.assertEqual(r['status'], 'INCOMPLETE')
        self.assertIsNone(r['checks']['plug_power_on_behavior'])

    def test_latency_beyond_window_is_unavailable(self):
        timelines = {DOOR: [(0, 'off', '2026-12-10T10:00:00+00:00'),
                            (1.0, 'on', '2026-12-10T10:05:00.100000+00:00')],
                     PLUG: [(0, 'off', '2026-12-10T09:59:00+00:00'),
                            (2.0, 'on', '2026-12-10T10:07:00.100000+00:00')]}
        clock = Clock()
        r = W.run_trial(ScriptedHA(clock, timelines), DOOR, PLUG, window_s=10.0,
                        clock=clock, sleep=clock.sleep, poll_s=0.1)
        self.assertEqual(r['status'], 'VERIFIED')
        self.assertIsNone(r['latency_ms'])
        self.assertTrue(r['latency_unavailable'])
        self.assertEqual(r['raw_delta_ms'], 120000)

    def test_parsers_survive_hostile_payloads(self):
        self.assertIsNone(W.parse_bridge_state(b'{"state": 1}'))
        self.assertIsNone(W.parse_bridge_state(b'null'))
        self.assertIsNone(W.parse_bridge_state(b'123'))
        self.assertEqual(W.parse_bridge_state('online'), 'online')
        self.assertEqual(W.parse_bridge_state(b'{"state": "online"}'), 'online')
        info = W.parse_bridge_info('{"version": "2.1.0", "coordinator": {"type": "EmberZNet", "meta": {"revision": "7.4.4"}}}')
        self.assertEqual(info['firmware'], '7.4.4')
        self.assertEqual(W.bridge_info_flags('{"permit_join": false, "network": {"channel": 25}}'),
                         {'permit_join': False, 'channel': 25})

    def test_unexpected_bridge_state_is_not_ok(self):
        probe = {'ha_ping_ok': True, 'components': ['mqtt'], 'door_state': 'off', 'plug_state': 'off',
                 'mqtt_connected': True, 'bridge_state': 'starting', 'bridge_info_present': False,
                 'bridge_age_s': 1.0, 'z2m_device_present': None, 'usb_text': USB_OK}
        d = W.diagnose_layers(probe)
        self.assertEqual(d['layers'][2]['status'], 'FAIL')

    def test_door_only_probe_does_not_condemn_bridge(self):
        probe = {'ha_ping_ok': True, 'components': ['mqtt'], 'door_state': 'unknown',
                 'mqtt_connected': True, 'bridge_state': 'online', 'bridge_info_present': True,
                 'bridge_age_s': 1.0, 'z2m_device_present': None, 'usb_text': USB_OK}
        d = W.diagnose_layers(probe)
        self.assertEqual(d['layers'][2]['status'], 'OK')

    def test_collect_nonlocal_broker_is_finding_not_raise(self):
        d = W.collect_diagnosis(None, mqtt_host='8.8.8.8', usb_text=USB_OK)
        self.assertEqual(d['layers'][2]['status'], 'FAIL')
        self.assertFalse(d['probe']['mqtt_connected'])

    def test_phase4_survives_sparse_receipts_and_none_state(self):
        ha = SimpleNamespace(state=lambda eid: {'state': 'off'})

        def execute(prim, key, params, consent=False):
            return {}
        r = W.phase4(SimpleNamespace(execute=execute), ha, 'k', PLUG)
        self.assertEqual(r['status'], 'FAIL')
        self.assertEqual(len(r['steps']), 4)
        ha_none = SimpleNamespace(state=lambda eid: None)
        r2 = W.phase4(SimpleNamespace(execute=execute), ha_none, 'k', PLUG)
        self.assertEqual((r2['status'], r2['steps'][0]['step']), ('FAIL', 'initial_state'))

    def test_soak_guards(self):
        with self.assertRaises(ValueError):
            W.run_soak(SimpleNamespace(ping=lambda: None), interval_s=0, duration_s=1)
        with self.assertRaises(SystemExit):
            W.build_parser().parse_args(['soak', '--interval-s', '0'])


class ResearchWave3(unittest.TestCase):
    """Web-research gaps (2026-12-14): computed Wi-Fi/Zigbee overlap, last_seen, availability."""

    HEALTHY = {'ha_ping_ok': True, 'ha_version': '2026.12.0', 'components': ['mqtt'],
               'door_state': 'off', 'plug_state': 'off', 'mqtt_connected': True,
               'bridge_state': 'online', 'bridge_info_present': True, 'bridge_age_s': 1.0,
               'z2m_device_present': None, 'permit_join': False, 'channel': 25,
               'firmware': '7.4.4 [GA]', 'coordinator_type': 'EmberZNet', 'usb_text': USB_OK}

    def test_channel_geometry_and_best_pick(self):
        self.assertEqual(W.zigbee_band_mhz(15), (2424, 2426))
        self.assertEqual(W.wifi_band_mhz(6), (2427, 2447))
        self.assertEqual(W.channel_guard_mhz(15, 6), 1)        # 1 MHz clear of the Wi-Fi 6 edge
        self.assertEqual(W.channel_guard_mhz(11, 1), -2)       # 2 MHz inside Wi-Fi 1
        self.assertEqual(W.best_zigbee_channel(1), 25)
        self.assertEqual(W.best_zigbee_channel(6), 25)
        self.assertEqual(W.best_zigbee_channel(11), 11)        # Zigbee 11 sits 46 MHz below Wi-Fi 11; it overlaps Wi-Fi 1, not 11
        with self.assertRaises(ValueError):
            W.wifi_band_mhz(99)
        with self.assertRaises(ValueError):
            W.zigbee_band_mhz(10)

    def test_diagnose_names_computed_overlap_only_when_wifi_known(self):
        overlap = W.diagnose_layers(dict(self.HEALTHY, channel=15, wifi_channel=3))
        self.assertEqual(overlap['layers'][2]['status'], 'WARN')
        self.assertIsNone(overlap['faulty_layer'])
        self.assertIn('channel_wifi_overlap', [f['name'] for f in overlap['layers'][2]['findings']])
        tight = W.diagnose_layers(dict(self.HEALTHY, channel=15, wifi_channel=6))
        self.assertNotIn('channel_wifi_overlap', [f['name'] for f in tight['layers'][2]['findings']])
        self.assertEqual(tight['layers'][2]['status'], 'OK')

    def test_diagnose_last_seen_and_availability_findings(self):
        probe = dict(self.HEALTHY, z2m_device_present=True, z2m_device_last_seen=False,
                     z2m_device_availability='offline')
        d = W.diagnose_layers(probe)
        self.assertEqual(d['layers'][2]['status'], 'WARN')
        names = [f['name'] for f in d['layers'][2]['findings']]
        self.assertIn('last_seen_disabled', names)
        self.assertIn('device_availability_offline', names)
        healthy = W.diagnose_layers(dict(self.HEALTHY, z2m_device_present=True, z2m_device_last_seen=True,
                                         z2m_device_availability='online'))
        self.assertEqual(healthy['layers'][2]['status'], 'OK')

    def test_collect_reads_last_seen_and_availability(self):
        ha_srv = HaServer()
        broker = BridgeBroker(device_payload={'state': 'ON'}, device_availability='offline')
        try:
            d = W.collect_diagnosis(ha_srv.client(), DOOR, PLUG, mqtt_host='127.0.0.1',
                                    mqtt_port=broker.port, z2m_plug='lamp_plug', usb_text=USB_OK)
        finally:
            ha_srv.close()
            broker.close()
        self.assertFalse(d['probe']['z2m_device_last_seen'])   # advanced.last_seen defaults to disable
        self.assertEqual(d['probe']['z2m_device_availability'], 'offline')
        self.assertEqual(d['layers'][2]['status'], 'WARN')

    def test_diagnose_parser_accepts_wifi_channel(self):
        args = W.build_parser().parse_args(['diagnose', '--wifi-channel', '6'])
        self.assertEqual(args.wifi_channel, 6)
        with self.assertRaises(SystemExit):
            W.build_parser().parse_args(['diagnose', '--wifi-channel', '99'])


class ResearchWave5(unittest.TestCase):
    """Web research wave 2 (2026-12-14): device telemetry fields and door battery level."""

    HEALTHY = {'ha_ping_ok': True, 'ha_version': '2026.12.0', 'components': ['mqtt'],
               'door_state': 'off', 'plug_state': 'off', 'mqtt_connected': True,
               'bridge_state': 'online', 'bridge_info_present': True, 'bridge_age_s': 1.0,
               'z2m_device_present': None, 'permit_join': False, 'channel': 25,
               'firmware': '7.4.4 [GA]', 'coordinator_type': 'EmberZNet', 'usb_text': USB_OK}

    def test_diagnose_warns_on_low_door_and_device_battery(self):
        door_low = W.diagnose_layers(dict(self.HEALTHY, door_battery=15))
        self.assertEqual(door_low['layers'][1]['status'], 'WARN')
        self.assertIn('door_battery_low', [f['name'] for f in door_low['layers'][1]['findings']])
        self.assertIsNone(door_low['faulty_layer'])
        door_ok = W.diagnose_layers(dict(self.HEALTHY, door_battery=87))
        self.assertEqual(door_ok['layers'][1]['status'], 'OK')
        self.assertNotIn('door_battery_low', [f['name'] for f in door_ok['layers'][1]['findings']])
        dev_low = W.diagnose_layers(dict(self.HEALTHY, z2m_device_present=True, z2m_device_last_seen=True,
                                         z2m_device_availability='online', z2m_device_battery=12))
        self.assertEqual(dev_low['layers'][2]['status'], 'WARN')
        self.assertIn('device_battery_low', [f['name'] for f in dev_low['layers'][2]['findings']])

    def test_collect_reads_device_telemetry_and_door_battery(self):
        payload = {'state': 'ON', 'battery': 12, 'linkquality': 80, 'software_build_id': '1.2.3',
                   'date_code': '20260101', 'last_seen': '2026-12-10T10:00:00.000Z'}
        ha_srv = HaServer()
        broker = BridgeBroker(device_payload=payload, device_availability='online')
        fake_ha = SimpleNamespace(
            ping=lambda: {'ok': True},
            config=lambda: {'version': '2026.12.0', 'components': ['mqtt']},
            state=lambda eid: {'state': 'off', 'attributes': {'battery': 15}} if eid == DOOR
            else {'state': 'off', 'attributes': {}})
        try:
            d = W.collect_diagnosis(fake_ha, DOOR, PLUG, mqtt_host='127.0.0.1',
                                    mqtt_port=broker.port, z2m_plug='lamp_plug', usb_text=USB_OK)
        finally:
            ha_srv.close()
            broker.close()
        self.assertEqual(d['probe']['door_battery'], 15)
        self.assertEqual(d['probe']['z2m_device_battery'], 12)
        self.assertEqual(d['probe']['z2m_device_linkquality'], 80)
        self.assertEqual(d['probe']['z2m_device_software_build_id'], '1.2.3')
        self.assertEqual(d['probe']['z2m_device_date_code'], '20260101')
        self.assertTrue(d['probe']['z2m_device_last_seen'])
        self.assertEqual(d['layers'][1]['status'], 'WARN')
        self.assertEqual(d['layers'][2]['status'], 'WARN')


class ReviewDebt(unittest.TestCase):
    """Residual medium findings from the adversarial reviews: layer-1 config refusal,
    wait_ready timeout branches, soak_sample attribute branches, _z2m_session recovery."""

    HEALTHY = {'ha_ping_ok': True, 'ha_version': '2026.12.0', 'components': ['mqtt'],
               'door_state': 'off', 'plug_state': 'off', 'mqtt_connected': True,
               'bridge_state': 'online', 'bridge_info_present': True, 'bridge_age_s': 1.0,
               'z2m_device_present': None, 'usb_text': USB_OK}

    def test_layer1_warns_when_config_refused_after_ping_ok(self):
        probe = dict(self.HEALTHY, ha_version=None, ha_error='GET /api/config refused (403)')
        d = W.diagnose_layers(probe)
        self.assertEqual(d['layers'][0]['status'], 'WARN')        # alive host, degraded REST: never silent OK
        self.assertIn('ha_config', [f['name'] for f in d['layers'][0]['findings']])
        self.assertIsNone(d['faulty_layer'])                      # WARN is not a failure layer
        clean = W.diagnose_layers(dict(self.HEALTHY))
        self.assertEqual(clean['layers'][0]['status'], 'OK')

    def test_wait_ready_api_never_answers_times_out_none(self):
        clock = Clock()
        ha = ScriptedHA(clock, {DOOR: [(0, 'off', TS)], PLUG: [(0, 'off', TS)]})

        def down():
            raise OSError('no route to host')
        ha.ping = down
        r = W.wait_ready(ha, DOOR, PLUG, timeout_s=30, poll_s=5.0, clock=clock, sleep=clock.sleep)
        self.assertEqual((r['api_wait_s'], r['z2m_wait_s'], r['entities_wait_s']), (None, None, None))
        self.assertFalse(r['ready'])

    def test_wait_ready_entities_never_leave_unavailable(self):
        clock = Clock()
        ha = ScriptedHA(clock, {DOOR: [(0, 'off', TS)], PLUG: [(0, 'unavailable', TS)]})
        ha.ping = lambda: {'ok': True}
        r = W.wait_ready(ha, DOOR, PLUG, timeout_s=20, poll_s=5.0, clock=clock, sleep=clock.sleep)
        self.assertEqual(r['api_wait_s'], 0.0)
        self.assertIsNone(r['entities_wait_s'])
        self.assertEqual(r['plug_state'], 'unavailable')
        self.assertFalse(r['ready'])
        with self.assertRaises(ValueError):
            W.wait_ready(ha, DOOR, PLUG, poll_s=0)

    def test_soak_sample_attribute_and_bridge_branches(self):
        states = {
            DOOR: {'state': 'off', 'last_changed': TS, 'attributes': {'battery': 87, 'linkquality': 120}},
            PLUG: {'state': 'off', 'last_changed': TS, 'attributes': {'power_on_behavior': 'previous'}},
            'automation.x': {'state': 'off', 'last_changed': TS, 'attributes': {}},
            'sensor.cpu_temp': {'state': '61.5', 'last_changed': TS, 'attributes': {}},
            'sensor.boot': {'state': '2026-12-10T09:00:00+00:00', 'last_changed': TS, 'attributes': {}},
        }
        ha = SimpleNamespace(ping=lambda: {'ok': True}, state=lambda eid: states[eid])
        rec = W.soak_sample(ha, door=DOOR, plug=PLUG, automation='automation.x', boot_sensor='sensor.boot',
                            temp_sensor='sensor.cpu_temp',
                            z2m_state=lambda: {'bridge': 'offline', 'stale_suspect': True})
        self.assertEqual(rec['door']['battery'], 87)
        self.assertEqual(rec['door']['linkquality'], 120)
        self.assertEqual(rec['plug']['power_on_behavior'], 'previous')
        self.assertEqual(rec['last_boot'], '2026-12-10T09:00:00+00:00')
        self.assertEqual(rec['cpu_temp'], 61.5)
        self.assertEqual(rec['bridge'], 'offline')
        self.assertTrue(rec['bridge_stale_suspect'])
        for tag in ('automation_off', 'bridge_offline', 'bridge_stale'):
            self.assertIn(tag, rec['tags'], rec)
        states['sensor.cpu_temp'] = {'state': 'unknown', 'last_changed': TS, 'attributes': {}}
        states[DOOR] = {'state': 'unknown', 'last_changed': TS, 'attributes': {}}
        rec2 = W.soak_sample(ha, door=DOOR, temp_sensor='sensor.cpu_temp', z2m_state=lambda: None)
        self.assertEqual(rec2['cpu_temp'], 'unknown')             # non-numeric state kept raw, never guessed
        self.assertIn('door_unknown', rec2['tags'])
        self.assertIn('bridge_absent', rec2['tags'])

    def test_z2m_session_throttles_retries_and_reconnects_dead_client(self):
        now = [100.0]
        attempts = []

        def refusing(_args):
            attempts.append(now[0])
            return None, {'bridge': None, 'info': None, 'stale_suspect': False, 'error': 'down'}

        current, close = W._z2m_session(None, retry_s=2.0, clock=lambda: now[0], connect=refusing)
        self.assertEqual(current()['error'], 'down')
        self.assertEqual(current()['error'], 'down')
        self.assertEqual(len(attempts), 1)                        # throttled: no hammering a booting broker
        now[0] += 2.0
        self.assertEqual(current()['error'], 'down')
        self.assertEqual(len(attempts), 2)                        # retry window elapsed: one new attempt
        close()

        class FakeClient:
            def __init__(self, dead):
                self.dead, self.cache, self.closed = dead, {}, False

            def clock(self):
                return 0.0

            def cached(self, topic, max_age=30.0):
                return None

            def spin(self, _seconds):
                if self.dead:
                    raise M.MqttError('connection lost')
                return []

            def close(self):
                self.closed = True

        dead, good = FakeClient(True), FakeClient(False)
        fresh = iter([dead, good])
        connects = []

        def connector(_args):
            client = next(fresh)
            connects.append(client)
            return client, {'bridge': None, 'info': None, 'stale_suspect': False}

        current2, close2 = W._z2m_session(None, retry_s=2.0, clock=lambda: now[0], connect=connector)
        lost = current2()
        self.assertIn('session lost', lost['error'])              # dead client reported, not silently reused
        self.assertTrue(dead.closed)
        recovered = current2()                                    # immediate reconnect after a loss
        self.assertEqual(len(connects), 2)
        self.assertNotIn('error', recovered)
        close2()


if __name__ == '__main__':
    unittest.main()
