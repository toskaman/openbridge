"""ChinaPC W6 evaluation runner (ChinaPC / SZBOX W6 + Sonoff ZBDongle-E): logic only, against a simulated Home
Assistant and a simulated Zigbee2MQTT read-back. SIMULATED: these tests check the runner, never the W6."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from dev import w6_eval as W
from src.adapters import home_assistant as HA
from src.fabric.home_assistant_ingest import ingest_home_assistant
from src.fabric.registry import Registry
from src.runtime.primitives import Executor
from tests.fabric import test_home_assistant as T


class SoakReadsTheBridgeAfresh(unittest.TestCase):
    """A sample every 300 s outlasts the MQTT keepalive, and a bridge that stays online sends nothing new:
    a kept session would be logged as lost or stale. Each sample reads the retained state again."""

    def test_each_sample_opens_and_closes_its_own_session(self):
        opened, closed = [], []

        def connect(args):
            opened.append(args)
            return SimpleNamespace(close=lambda: closed.append(1)), {'bridge': 'online', 'stale_suspect': False}

        read = W._fresh_bridge('args', connect=connect)
        self.assertEqual([read()['bridge'] for _ in range(3)], ['online'] * 3)
        self.assertEqual((len(opened), len(closed)), (3, 3))

    def test_an_unreachable_broker_is_reported_then_recovers(self):
        answers = [(None, {'bridge': None, 'error': 'refused'}),
                   (SimpleNamespace(close=lambda: None), {'bridge': 'online'})]
        read = W._fresh_bridge('args', connect=lambda args: answers.pop(0))
        self.assertIsNone(read()['bridge'])
        self.assertEqual(read()['bridge'], 'online')


class LiveOnlyBroker:
    """Delivers a message only to a filter subscribed before it was published (no retained state)."""

    def __init__(self):
        self.subs, self.cache, self.clock = set(), {}, lambda: 0.0

    def subscribe(self, filt, qos=0):
        self.subs.add(filt)

    def publish(self, topic, payload):
        if topic in self.subs:
            self.cache[topic] = (payload, 0.0)

    def poll(self, timeout=0.2):
        return []

    def cached(self, topic, max_age=30.0):
        return self.cache.get(topic, (None,))[0]


class ReadbackListensFromTheStart(unittest.TestCase):
    """ChinaPC W6, second run: the plug's first message came before the runner had subscribed to it."""

    def test_first_trial_sees_a_state_that_is_not_retained(self):
        broker = LiveOnlyBroker()
        read = W._z2m_readback(broker, 's60_plug')
        broker.publish('zigbee2mqtt/s60_plug', b'{"state": "ON"}')
        self.assertEqual(read()['power'], 'on')


class BrokerKeptAliveWhileWaiting(unittest.TestCase):
    """ChinaPC W6, 30 December 2026: the broker closed the read-back channel while the runner waited for the door."""

    def test_wait_serves_the_broker_and_lasts_as_long(self):
        now, polls = [0.0], []

        def poll(timeout):
            polls.append(timeout)
            now[0] += 0.05                               # returns early, as poll() may

        nap = W._serving_sleep(SimpleNamespace(poll=poll), clock=lambda: now[0],
                               sleep=lambda s: now.__setitem__(0, now[0] + s))
        nap(0.2)
        self.assertEqual(polls, [0.2])
        self.assertAlmostEqual(now[0], 0.2)

    def test_a_lost_broker_does_not_stop_the_wait(self):
        slept = []

        def poll(timeout):
            raise OSError('broker closed the connection')

        W._serving_sleep(SimpleNamespace(poll=poll), clock=lambda: 0.0, sleep=slept.append)(0.2)
        self.assertEqual(slept, [0.2])

    def test_without_a_broker_it_is_a_plain_sleep(self):
        slept = []
        W._serving_sleep(None, sleep=slept.append)(0.2)
        self.assertEqual(slept, [0.2])


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.t += s


class ScriptedHA:
    """state(entity) answers from a timeline: [(from_time, state, last_changed)], read with a fake clock."""
    def __init__(self, clock, timelines):
        self.clock, self.timelines = clock, timelines

    def state(self, eid):
        cur = None
        for t, state, changed in self.timelines[eid]:
            if self.clock() >= t:
                cur = {'entity_id': eid, 'state': state, 'last_changed': changed, 'attributes': {}}
        return cur


DOOR, PLUG = 'binary_sensor.front_door', 'switch.lamp_plug'


def door_then_plug(plug_after=2.0, plug_state='on'):
    return {DOOR: [(0, 'off', '2026-12-10T10:00:00+00:00'), (1.0, 'on', '2026-12-10T10:05:00.100000+00:00')],
            PLUG: [(0, 'off', '2026-12-10T09:59:00+00:00'), (plug_after, plug_state, '2026-12-10T10:05:00.520000+00:00')]}


class Stack(unittest.TestCase):
    def test_bridge_topics_parse_both_formats(self):
        self.assertEqual(W.parse_bridge_state(b'online'), 'online')
        self.assertEqual(W.parse_bridge_state(b'{"state":"offline"}'), 'offline')
        self.assertIsNone(W.parse_bridge_state(None))
        info = W.parse_bridge_info(b'{"version":"2.1.0","coordinator":{"type":"EmberZNet","meta":{"revision":"7.4.4 [GA]"}}}')
        self.assertEqual(info, {'z2m_version': '2.1.0', 'coordinator_type': 'EmberZNet', 'firmware': '7.4.4 [GA]'})
        self.assertIsNone(W.parse_bridge_info(b'not json'))

    def test_zha_and_z2m_live_at_once_is_a_conflict(self):
        self.assertEqual(W.detect_stack(['zha', 'mqtt'], 'offline')['active'], 'zha')
        self.assertEqual(W.detect_stack(['mqtt'], 'online')['active'], 'z2m')
        both = W.detect_stack(['zha', 'mqtt'], 'online')
        self.assertTrue(both['conflict'])
        with self.assertRaises(SystemExit) as e:
            W.require_stack(both, 'zha')
        self.assertIn('both live', str(e.exception))
        with self.assertRaises(SystemExit):
            W.require_stack(W.detect_stack(['mqtt'], 'online'), 'zha')      # wrong stack for phase 1
        self.assertIsNone(W.detect_stack(['zha'], None)['z2m'])              # broker not checked: unknown, not "off"

    def test_home_assistant_config_lists_integrations(self):
        def http(method, url, token, body=None, timeout=None):
            self.assertTrue(url.endswith('/api/config'))
            return {'version': '2026.12.0', 'components': ['zha', 'mqtt', 'zha', 42]}
        cfg = HA.HomeAssistant('http://192.168.1.50:8123', 'tok', http=http).config()
        self.assertEqual(cfg, {'version': '2026.12.0', 'components': ['mqtt', 'zha']})


class Trials(unittest.TestCase):
    def run_trial(self, timelines, **kw):
        clock = Clock()
        ha = ScriptedHA(clock, timelines)
        return W.run_trial(ha, DOOR, PLUG, clock=clock, sleep=clock.sleep, poll_s=0.1, **kw)

    def test_latency_comes_from_home_assistant_timestamps_and_plug_is_read_back(self):
        r = self.run_trial(door_then_plug(), readback=lambda: {'channel': 'zigbee2mqtt/lamp_plug', 'power': 'on'},
                           ask=lambda prompt: True)
        self.assertEqual((r['status'], r['latency_ms'], r['lamp_seen_on']), ('VERIFIED', 420, True))
        self.assertEqual(r['readback']['channel'], 'zigbee2mqtt/lamp_plug')

    def test_readback_timeout_is_never_verified(self):
        r = self.run_trial(door_then_plug(plug_after=99.0), window_s=5.0)
        self.assertEqual((r['status'], r['plug_state']), ('READBACK_TIMEOUT', 'off'))
        self.assertNotIn('latency_ms', r)

    def test_second_channel_disagreeing_is_a_mismatch(self):
        r = self.run_trial(door_then_plug(), readback=lambda: {'channel': 'zigbee2mqtt/lamp_plug', 'power': 'off'})
        self.assertEqual(r['status'], 'READBACK_MISMATCH')

    def test_no_door_event_and_plug_already_on(self):
        tl = door_then_plug()
        tl[DOOR] = tl[DOOR][:1]
        self.assertEqual(self.run_trial(tl, wait_open_s=3.0)['status'], 'NO_DOOR_EVENT')
        tl = door_then_plug()
        tl[PLUG] = [(0, 'on', '2026-12-10T09:00:00+00:00')]
        self.assertEqual(self.run_trial(tl)['status'], 'SKIPPED')

    def test_summary_and_comparison(self):
        zha = [{'status': 'VERIFIED', 'latency_ms': v} for v in (300, 320, 340, 360, 900)] + [{'status': 'READBACK_TIMEOUT'}]
        z2m = [{'status': 'VERIFIED', 'latency_ms': v} for v in (200, 210, 220, 230, 400, 250)]
        s = W.summarize(zha)
        self.assertEqual((s['trials'], s['verified'], s['success_rate']), (6, 5, 0.833))
        self.assertEqual((s['latency_ms']['p50'], s['latency_ms']['p95'], s['failures']), (340, 900, {'READBACK_TIMEOUT': 1}))
        a = {'phase': 'phase1', 'door': DOOR, 'plug': PLUG, 'summary': s, 'firmware': {'coordinator_firmware': '7.4.4'}}
        b = {'phase': 'phase2', 'door': DOOR, 'plug': PLUG, 'summary': W.summarize(z2m), 'firmware': {'firmware': '7.4.4'}}
        c = W.compare(a, b)
        self.assertEqual(c['delta_ms']['p50'], 220 - 340)
        self.assertTrue(c['verdict'].startswith('median latency: z2m'))
        b['summary'] = W.summarize(z2m[:3])
        self.assertIn('insufficient data', W.compare(a, b)['verdict'])


class PowerLoss(unittest.TestCase):
    BEFORE = {'taken_at': '2026-12-10T10:00:00+00:00', 'z2m': {'bridge': 'online'}}

    def after(self, **over):
        doc = {'taken_at': '2026-12-10T10:06:00+00:00', 'api_ok': True, 'api_wait_s': 95.0,
               'last_boot': '2026-12-10T10:03:30+00:00', 'door': {'state': 'off'}, 'plug': {'state': 'off'},
               'automation': {'state': 'on'}, 'z2m': {'bridge': 'online'}}
        doc.update(over)
        return doc

    USB = 'Bus 001 Device 003: ID 1a86:55d4 QinHeng Electronics SONOFF Zigbee 3.0 USB Dongle Plus V2'

    def test_full_recovery_passes(self):
        r = W.evaluate_power(self.BEFORE, self.after(), self.USB, {'status': 'VERIFIED'})
        self.assertEqual((r['status'], r['uptime_s']), ('PASS', 150))

    def test_dongle_missing_after_reboot_fails(self):
        r = W.evaluate_power(self.BEFORE, self.after(), 'Bus 001 Device 002: ID 8087:0aaa Intel Bluetooth', {'status': 'VERIFIED'})
        self.assertEqual((r['status'], r['checks']['dongle_on_usb']), ('FAIL', False))

    def test_no_reboot_or_bridge_down_fails_and_unchecked_is_incomplete(self):
        self.assertEqual(W.evaluate_power(self.BEFORE, self.after(last_boot='2026-12-01T08:00:00+00:00'), self.USB,
                                          {'status': 'VERIFIED'})['checks']['rebooted_after_cut'], False)
        r = W.evaluate_power(self.BEFORE, self.after(z2m={'bridge': 'offline'}), self.USB, {'status': 'VERIFIED'})
        self.assertEqual((r['status'], r['checks']['z2m_bridge_back']), ('FAIL', False))
        self.assertEqual(W.evaluate_power(self.BEFORE, self.after(), None, None)['status'], 'INCOMPLETE')
        r = W.evaluate_power(self.BEFORE, self.after(plug={'state': 'unavailable'}), self.USB, {'status': 'VERIFIED'})
        self.assertEqual(r['checks']['zigbee_devices_available'], False)

    def test_api_that_never_comes_back(self):
        clock = Clock()
        down = SimpleNamespace(ping=lambda: (_ for _ in ()).throw(HA.HAError('unreachable')))
        self.assertIsNone(W.wait_api(down, timeout_s=60, poll_s=5, clock=clock, sleep=clock.sleep))


class OpenBridgeOnTop(T.Base):
    """Phase 4 through the real executor, against the simulated Home Assistant of tests/fabric/test_home_assistant.py."""
    def setUp(self):
        super().setUp()
        self.reg, self.bridge = Registry(), self.ha()
        self.assertEqual(ingest_home_assistant(self.reg, self.bridge, b'salt')['status'], 'OK')
        self.keys = {d['ha_entity']: k for k, d in self.reg.devices.items() if d.get('ha_entity')}
        self.ex = Executor(SimpleNamespace(fabric_registry=self.reg, fabric_snapshot=self.reg.snapshot(),
                                           fabric_adapters=lambda p=None: {'home_assistant': self.bridge}))

    def test_consent_readback_exact_undo_and_refusal(self):
        r = W.phase4(self.ex, self.bridge, self.keys['switch.coffee'], 'switch.coffee')
        self.assertEqual(r['status'], 'PASS', r)
        self.assertEqual([s['step'] for s in r['steps']], ['consent_required', 'change_with_consent', 'exact_undo', 'safety_refusal'])
        self.assertEqual(T.FakeHA.states['switch.coffee']['state'], 'off')                  # back where it was
        self.assertEqual([c for c in T.FakeHA.calls if 'unlock' in json.dumps(c)], [])      # refusal sent nothing

    def test_undo_that_does_not_restore_is_a_failure(self):
        real = self.ex.execute

        def execute(prim, key, params, consent=False):
            if prim == 'ha_undo':
                T.FakeHA.ignore_calls = True              # the plug changed, then ignores the Undo
            return real(prim, key, params, consent=consent)
        r = W.phase4(SimpleNamespace(execute=execute), self.bridge, self.keys['switch.coffee'], 'switch.coffee')
        undo = r['steps'][2]
        self.assertEqual((r['status'], undo['step'], undo['ok'], undo['restored']), ('FAIL', 'exact_undo', False, 'on'))

    def test_device_that_ignores_the_command_fails_and_skips_undo(self):
        T.FakeHA.ignore_calls = True
        r = W.phase4(self.ex, self.bridge, self.keys['switch.coffee'], 'switch.coffee')
        self.assertEqual(r['status'], 'FAIL')
        self.assertFalse(r['steps'][1]['ok'])
        self.assertIn('skipped', r['steps'][2]['reason'])


class Reports(unittest.TestCase):
    def test_reports_name_the_partner_and_keep_a_history(self):
        tmp = tempfile.mkdtemp()
        doc = {'phase': 'phase1', 'status': 'FAIL', 'summary': W.summarize([{'status': 'READBACK_TIMEOUT'}]),
               'measured_on': 'test VM', 'finished': '2026-12-10T10:00:00+00:00'}
        path = W.write_report(doc, tmp)
        self.assertEqual(json.loads(path.read_text(encoding='utf-8'))['measured_on'], 'test VM')
        self.assertIn('ChinaPC', path.with_suffix('.md').read_text(encoding='utf-8'))
        self.assertEqual(len((Path(tmp) / 'history.jsonl').read_text(encoding='utf-8').splitlines()), 1)

    def test_compare_from_the_command_line(self):
        tmp = Path(tempfile.mkdtemp())
        s = W.summarize([{'status': 'VERIFIED', 'latency_ms': 300}] * 5)
        for name, phase in (('a.json', 'phase1'), ('b.json', 'phase2')):
            (tmp / name).write_text(json.dumps({'phase': phase, 'summary': s, 'door': DOOR, 'plug': PLUG}), encoding='utf-8')
        self.assertEqual(W.main(['--out', str(tmp / 'out'), 'compare', str(tmp / 'a.json'), str(tmp / 'b.json')]), 0)
        with self.assertRaises(SystemExit):                                                # reports swapped
            W.main(['--out', str(tmp / 'out'), 'compare', str(tmp / 'b.json'), str(tmp / 'a.json')])

    def test_phase4_refuses_without_consent_before_touching_anything(self):
        with self.assertRaises(SystemExit) as e:
            W.main(['phase4', '--plug', 'switch.lamp_plug'])
        self.assertIn('--consent ALLOW', str(e.exception))


if __name__ == '__main__':
    unittest.main()
