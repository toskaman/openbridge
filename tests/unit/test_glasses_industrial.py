"""Industrial glasses screens (ENGO / ActiveLook by Microoled): HUD messages, alarms + ack by tap, proximity, procedures,
and the site feeds (webhook, MQTT, Modbus TCP). Everything here runs on the emulator / loopback: SIMULATED, not
physical proof."""
import json
import socket
import struct
import threading
import time
import unittest
import urllib.error
import urllib.request

from src.glasses import hub as G
from src.glasses import industrial as IND
from src.glasses import industrial_feed as F
from src.glasses import ui


class Clock:
    def __init__(self, t=1000.0):
        self.t = t

    def __call__(self):
        return self.t


def make_hub(clock=None):
    clock = clock or Clock()
    h = G.Hub(link=G.NullLink(), settings={'grant': []}, clock=clock)
    h.ctx.input = 'tap'
    return h, clock


ALARM = {'type': 'alarm', 'id': 'press-7/oil', 'severity': 'critical', 'title': 'Press 7 overheating',
         'value': 92.4, 'unit': '°C', 'limit': 85, 'location': 'Line B', 'source': 'plc-b'}


class TestMessages(unittest.TestCase):
    def test_valid_alarm(self):
        m = IND.parse_message(json.dumps(ALARM).encode())
        self.assertEqual(m['severity'], 'critical')
        self.assertTrue(m['requires_ack'])

    def test_refused(self):
        bad = [b'not json', {'type': 'alarm'}, {'type': 'nope', 'id': 'x'}, {'type': 'alarm', 'id': 'x', 'title': 't',
               'severity': 'panic'}, {'type': 'proximity', 'id': 'f'}, {'type': 'procedure', 'id': 'p', 'steps': []},
               {'type': 'alarm', 'id': 'x', 'title': 't', 'value': 'NaN'}, b'{' + b' ' * IND.MAX_MESSAGE_BYTES + b'}',
               {'schema': 'other/2', 'type': 'info', 'id': 'i'}]
        for b in bad:
            with self.subTest(b=str(b)[:40]):
                with self.assertRaises(IND.HudMessageError):
                    IND.parse_message(b)

    def test_batch_and_bearing_normalised(self):
        out = IND.parse_message([{'type': 'proximity', 'id': 'f', 'distance_m': 3, 'bearing_deg': 270},
                                 {'type': 'clear', 'id': 'x'}])
        self.assertEqual(out[0]['bearing_deg'], -90.0)
        self.assertEqual(len(out), 2)


class TestAlarmFlow(unittest.TestCase):
    def test_critical_alarm_takes_over_and_tap_acknowledges(self):
        h, clock = make_hub()
        h.hud(ALARM)
        self.assertIsInstance(h.menu.screen, IND.AlarmScreen)
        clock.t += 2.5
        h.press('next')                                   # ENGO 3 double tap
        h.tick()
        a = h.industrial.alarms['press-7/oil']
        self.assertEqual(a.acked_at, clock.t)
        acked = [r for r in h.industrial.log if r['event'] == 'acked'][0]
        self.assertEqual(acked['reaction_s'], 2.5)
        self.assertNotIsInstance(h.menu.screen, IND.AlarmScreen)   # back to what the wearer was doing
        self.assertIsInstance(h.menu.screen, ui.Home)

    def test_most_severe_first_and_same_severity_stays_acked(self):
        h, clock = make_hub()
        h.hud(dict(ALARM, id='w', severity='warning', title='Low pressure'))
        h.hud(ALARM)
        self.assertEqual(h.industrial.top_alarm().id, 'press-7/oil')
        h.industrial.ack()
        self.assertEqual(h.industrial.top_alarm().id, 'w')
        h.hud(dict(ALARM, value=93.0))                    # refreshed value, same severity: still acknowledged
        self.assertFalse(h.industrial.alarms['press-7/oil'].pending)
        h.hud({'type': 'clear', 'id': 'press-7/oil'})
        self.assertNotIn('press-7/oil', h.industrial.alarms)

    def test_escalation_needs_a_new_ack_timed_from_the_escalation(self):
        clock = Clock()
        eng = IND.Industrial(clock=clock)
        eng.ingest(dict(ALARM, severity='warning'))
        eng.ack()
        clock.t += 5
        eng.ingest(ALARM)                                  # warning -> critical
        self.assertTrue(eng.alarms['press-7/oil'].pending)
        self.assertEqual(eng.log[-1]['event'], 'severity')
        clock.t += 2
        self.assertEqual(eng.ack()['reaction_s'], 2.0)

    def test_info_alarm_needs_no_ack(self):
        h, _ = make_hub()
        h.hud(dict(ALARM, severity='info'))
        self.assertNotIsInstance(h.menu.screen, IND.AlarmScreen)


class TestProximity(unittest.TestCase):
    def test_danger_preempts_alarm_and_lost_is_never_silent(self):
        h, clock = make_hub()
        h.hud(ALARM)
        h.hud({'type': 'proximity', 'id': 'fl-12', 'label': 'Forklift 12', 'distance_m': 2.0, 'bearing_deg': -40})
        self.assertIsInstance(h.menu.screen, IND.ProximityScreen)
        clock.t += IND.PROXIMITY_STALE_S + 1                # tracker went quiet while in danger
        h.tick()
        t = h.industrial.tracks['fl-12']
        self.assertEqual(h.industrial.track_state(t), 'lost')
        self.assertIsInstance(h.menu.screen, IND.ProximityScreen)
        h.hud({'type': 'proximity', 'id': 'fl-12', 'distance_m': 15})   # moved away
        self.assertIsInstance(h.menu.screen, IND.AlarmScreen)            # the alarm underneath comes back

    def test_seen_mutes_until_closer(self):
        eng = IND.Industrial(clock=Clock())
        eng.ingest({'type': 'proximity', 'id': 'f', 'distance_m': 6, 'bearing_deg': 30})
        self.assertEqual(eng.interrupt(), 'proximity')
        eng.seen()
        self.assertIsNone(eng.interrupt())
        eng.ingest({'type': 'proximity', 'id': 'f', 'distance_m': 2.5, 'bearing_deg': 30})
        self.assertEqual(eng.interrupt(), 'proximity')


class TestProcedure(unittest.TestCase):
    def test_steps_by_tap_and_report(self):
        h, clock = make_hub()
        h.hud({'type': 'procedure', 'id': 'loto', 'title': 'Lockout', 'steps': ['Stop', {'text': 'Isolate', 'check': 'Q1 on 0'}, 'Padlock']})
        self.assertIsInstance(h.menu.screen, IND.ProcedureScreen)
        for _ in range(3):
            clock.t += 10
            h.press('next')
            h.tick()
        rep = h.industrial.procedure.report()
        self.assertEqual(rep['total_s'], 30.0)
        self.assertEqual([s['took_s'] for s in rep['steps']], [10.0, 10.0, 10.0])
        self.assertTrue(any(r['event'] == 'procedure_finished' for r in h.industrial.log))
        h.press('next')                                    # closes the summary
        h.tick()
        self.assertIsNone(h.industrial.procedure)
        self.assertNotIsInstance(h.menu.screen, IND.ProcedureScreen)

    def test_step_back(self):
        eng = IND.Industrial(clock=Clock())
        eng.ingest({'type': 'procedure', 'id': 'p', 'steps': ['a', 'b']})
        eng.step_done()
        eng.step_back()
        self.assertEqual(eng.procedure.step, 0)


class TestInfo(unittest.TestCase):
    def test_info_card_shows_then_tap_dismisses(self):
        h, clock = make_hub()
        h.hud({'type': 'info', 'id': 'wo-4521', 'title': 'Work order 4521', 'text': 'Filter change, line B', 'ttl_s': 20})
        self.assertTrue(h.industrial.info_active())
        self.assertIn(b'Work order 4521', h.redraw(force=True))
        h.press('next')
        h.tick()
        self.assertFalse(h.industrial.info_active())
        self.assertIsInstance(h.menu.screen, ui.Home)          # the tap did not move the menu
        self.assertEqual(h.industrial.log[-1]['event'], 'info_seen')

    def test_info_expires(self):
        eng = IND.Industrial(clock=Clock())
        eng.ingest({'type': 'info', 'id': 'i', 'title': 't', 'ttl_s': 5})
        eng.clock.t += 6
        self.assertFalse(eng.info_active())


class TestRendering(unittest.TestCase):
    def test_every_screen_renders_inside_the_panel(self):
        try:
            import PIL  # noqa: F401  (the dependency-free CI job has no Pillow)
            from src.glasses.preview import to_image
        except ImportError:                                  # pragma: no cover
            self.skipTest('Pillow missing')
        for lang in ('fr', 'en'):
            frames = IND.preview_frames(lang)
            self.assertEqual(len(frames), 6)
            for name, fr in frames.items():
                self.assertGreater(len(fr), 50, name)
                try:
                    img = to_image(fr, 'ENGO 3', 'raw')
                except Exception as e:                       # noqa: BLE001
                    self.fail('%s: %s' % (name, e))
                self.assertIsNotNone(img.getbbox(), name)

    def test_site_entry_on_home(self):
        h, _ = make_hub()
        h.attach_industrial(IND.Industrial(clock=h.clock))
        self.assertEqual(ui.Home().items(h.ctx)[0][3], IND.IndustrialHome)


class TestWebhook(unittest.TestCase):
    def setUp(self):
        self.h, self.clock = make_hub()
        self.eng = self.h.attach_industrial(IND.Industrial(clock=self.clock))
        self.lock = threading.RLock()
        self.feed = F.WebhookFeed(self.eng, 0, token='s3cret', hub=self.h, lock=self.lock).start()
        self.url = 'http://127.0.0.1:%d' % self.feed.port

    def tearDown(self):
        self.feed.stop()

    def _req(self, path, body=None, token='s3cret'):
        req = urllib.request.Request(self.url + path, data=None if body is None else json.dumps(body).encode(),
                                     headers={'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json'},
                                     method='POST' if body is not None else 'GET')
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read())

    def test_post_ack_and_events(self):
        code, out = self._req('/hud', ALARM)
        self.assertEqual((code, out['accepted']), (202, 1))
        self.assertIsInstance(self.h.menu.screen, IND.AlarmScreen)
        with self.lock:
            self.h.press('next')
            self.h.tick()
        _, ev = self._req('/hud/events?after=0')
        self.assertEqual([e['event'] for e in ev['events']], ['raised', 'acked'])
        _, st = self._req('/hud/state')
        self.assertIsNotNone(st['alarms'][0]['acked_at'])

    def test_token_and_bad_body(self):
        with self.assertRaises(urllib.error.HTTPError) as cm:
            self._req('/hud', ALARM, token='wrong')
        self.assertEqual(cm.exception.code, 401)
        with self.assertRaises(urllib.error.HTTPError) as cm:
            self._req('/hud', {'type': 'alarm'})
        self.assertEqual(cm.exception.code, 400)

    def test_network_bind_needs_token(self):
        with self.assertRaises(ValueError):
            F.WebhookFeed(self.eng, 0, host='0.0.0.0')


class FakeMqtt:
    def __init__(self, inbound):
        self.inbound, self.published, self.sock = list(inbound), [], object()

    def poll(self, timeout=0.2):
        out, self.inbound = self.inbound, []
        return out

    def publish(self, topic, payload, qos=0, timeout=5.0):
        self.published.append((topic, json.loads(payload)))


class TestMqtt(unittest.TestCase):
    def test_in_and_out(self):
        h, _ = make_hub()
        eng = h.attach_industrial(IND.Industrial(clock=h.clock))
        fake = FakeMqtt([('openbridge/hud/in/plc', json.dumps(ALARM).encode()), ('openbridge/hud/in/x', b'garbage')])
        feed = F.MqttFeed(eng, '127.0.0.1', hub=h, client_factory=lambda: fake)
        feed.client = fake
        feed.step()
        self.assertEqual((feed.stats['messages'], feed.stats['refused']), (1, 1))
        h.press('next')
        h.tick()
        feed.step()
        topics = [t for t, _ in fake.published]
        self.assertIn('openbridge/hud/out/acked/press-7/oil', topics)


class FakePLC:
    """Modbus TCP server with 4 holding registers (function 3 only)."""

    def __init__(self, regs):
        self.regs = list(regs)
        self.sock = socket.create_server(('127.0.0.1', 0))
        self.port = self.sock.getsockname()[1]
        threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self):
        while True:
            try:
                c, _ = self.sock.accept()
            except OSError:
                return
            threading.Thread(target=self._one, args=(c,), daemon=True).start()

    def _one(self, c):
        with c:
            while True:
                try:
                    head = F._recv_exact(c, 7)
                except OSError:
                    return
                tid, _, length, unit = struct.unpack('>HHHB', head)
                fn, addr, n = struct.unpack('>BHH', F._recv_exact(c, length - 1))
                data = struct.pack('>%dH' % n, *self.regs[addr:addr + n])
                pdu = struct.pack('>BB', 3, len(data)) + data
                c.sendall(struct.pack('>HHHB', tid, 0, len(pdu) + 1, unit) + pdu)

    def close(self):
        self.sock.close()


class TestModbus(unittest.TestCase):
    def test_thresholds_with_hysteresis(self):
        plc = FakePLC([700, 70, 0, 0])                    # 70.0 °C, 7.0 bar
        self.addCleanup(plc.close)
        eng = IND.Industrial(clock=Clock())
        rules = [{'id': 'oil', 'register': 0, 'scale': 0.1, 'title': 'Oil temp', 'unit': '°C', 'warning': 80,
                  'critical': 85, 'clear': 78},
                 {'id': 'air', 'register': 1, 'scale': 0.1, 'title': 'Air', 'unit': 'bar', 'warning': 6.5, 'below': True,
                  'clear': 6.8}]
        poll = F.ModbusPoller(eng, '127.0.0.1', plc.port, rules=rules)
        self.addCleanup(poll.stop)
        self.assertEqual(poll.poll_once(), [])
        plc.regs[0] = 862                                  # 86.2 °C -> critical
        self.assertEqual(poll.poll_once()[0]['severity'], 'critical')
        plc.regs[0] = 790                                  # 79 °C: under warning but over clear -> stays raised
        poll.poll_once()
        self.assertIn('oil', eng.alarms)
        plc.regs[0] = 770                                  # 77 °C -> cleared
        poll.poll_once()
        self.assertNotIn('oil', eng.alarms)
        plc.regs[1] = 60                                   # 6.0 bar, watched from below -> warning
        poll.poll_once()
        self.assertEqual(eng.alarms['air'].severity, 'warning')

    def test_public_host_refused(self):
        with self.assertRaises(PermissionError):
            F.ModbusPoller(IND.Industrial(), '8.8.8.8', rules=[{'id': 'x', 'register': 0, 'critical': 1}])


if __name__ == '__main__':
    unittest.main()
