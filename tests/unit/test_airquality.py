"""Air quality thresholds, bilingual sentences and the spoken-alert schedule (AirGradient ONE)."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from src import airquality


class ThresholdTests(unittest.TestCase):
    def test_pm25_alert_starts_strictly_above_500(self):
        self.assertEqual(airquality.evaluate({'pm02': 500.0})[0], [])
        alerts, held = airquality.evaluate({'pm02': 500.1})
        self.assertEqual([(a['key'], a['level']) for a in alerts], [('pm25', 'warning')])
        self.assertEqual(held, {'pm25': 'warning'})

    def test_co2_warning_above_1500_and_danger_from_1800(self):
        self.assertEqual(airquality.evaluate({'rco2': 1500})[0], [])
        self.assertEqual(airquality.evaluate({'rco2': 1501})[0][0]['level'], 'warning')
        self.assertEqual(airquality.evaluate({'rco2': 1799})[0][0]['level'], 'warning')
        self.assertEqual(airquality.evaluate({'rco2': 1800})[0][0]['level'], 'danger')
        self.assertEqual(airquality.evaluate({'rco2': 2500})[0][0]['level'], 'danger')

    def test_hysteresis_holds_then_releases(self):
        # Held at 480 (above 95 % of 500) stays active; below 475 it is released.
        alerts, _ = airquality.evaluate({'pm02': 480}, {'pm25': 'warning'})
        self.assertEqual(len(alerts), 1)
        self.assertEqual(airquality.evaluate({'pm02': 470}, {'pm25': 'warning'})[0], [])
        # Danger is said only from 1800 ppm; below it a held episode continues as a warning.
        self.assertEqual(airquality.evaluate({'rco2': 1750}, {'co2': 'danger'})[0][0]['level'], 'warning')
        self.assertEqual(airquality.evaluate({'rco2': 1700}, {'co2': 'danger'})[0][0]['level'], 'warning')
        self.assertEqual(airquality.evaluate({'rco2': 1420}, {'co2': 'warning'})[0], [])
        self.assertIn('aérer', airquality.evaluate({'rco2': 1750}, {'co2': 'danger'})[0][0]['say']['fr'])
        self.assertNotIn('dangereux', airquality.evaluate({'rco2': 1750}, {'co2': 'danger'})[0][0]['say']['fr'])

    def test_danger_sorts_first_and_state_follows(self):
        alerts, _ = airquality.evaluate({'pm02': 900, 'rco2': 1900})
        self.assertEqual([a['key'] for a in alerts], ['co2', 'pm25'])
        self.assertEqual(airquality.overall_state(alerts), 'danger')
        self.assertEqual(airquality.overall_state([]), 'ok')

    def test_missing_or_invalid_measurements_never_alert(self):
        self.assertEqual(airquality.evaluate({})[0], [])
        self.assertEqual(airquality.evaluate({'pm02': None, 'rco2': 'high'})[0], [])
        self.assertEqual(airquality.evaluate({'pm02': True})[0], [])

    def test_pm_just_above_500_is_not_said_as_500_above_500(self):
        alerts, _ = airquality.evaluate({'pm02': 500.2})
        fr, en = alerts[0]['say']['fr'], alerts[0]['say']['en']
        self.assertIn('plus de 500', fr)
        self.assertNotIn('atteignent 500', fr)
        self.assertIn('above 500', en)
        self.assertNotIn('reached 500', en)

    def test_sentences_say_what_the_owner_asked(self):
        alerts, _ = airquality.evaluate({'pm02': 700})
        fr, en = alerts[0]['say']['fr'], alerts[0]['say']['en']
        self.assertIn('vape ou fume', fr)
        self.assertIn('aérer', fr)
        self.assertIn('vaping or smoking', en)
        self.assertIn('Open the windows', en)

        alerts, _ = airquality.evaluate({'rco2': 1650})
        fr, en = alerts[0]['say']['fr'], alerts[0]['say']['en']
        self.assertIn("pas assez d'aération", fr)
        self.assertIn('seuil de 1500', fr)
        self.assertIn('not enough fresh air', en)
        self.assertIn('limit of 1500', en)

        alerts, _ = airquality.evaluate({'rco2': 1900})
        fr, en = alerts[0]['say']['fr'], alerts[0]['say']['en']
        self.assertIn('dangereux', fr)
        self.assertIn('Ouvrez tout de suite', fr)
        self.assertIn('maux de tête', fr)
        self.assertIn('confusions', fr)
        self.assertIn('dangerous', en)
        self.assertIn('Headaches and confusion', en)
        self.assertIn('1900', fr)          # the measured value is spoken
        self.assertNotIn('1\u202f900', en)  # speech never gets a thousands separator

    def test_display_formatting(self):
        self.assertEqual(airquality.display(1706, 'fr'), '1\u202f706')
        self.assertEqual(airquality.display(1706, 'en'), '1,706')
        self.assertEqual(airquality.display(960.4, 'fr'), '960')
        self.assertEqual(airquality.number(1706.6), '1707')


class ConfigTests(unittest.TestCase):
    def test_defaults_and_validated_save(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'airquality.json'
            config = airquality.load_config(path)
            self.assertEqual(config['poll_s'], 15)
            saved = airquality.save_config({'host': ' 192.168.1.50 ', 'poll_s': 1, 'repeat_s': 9999,
                                            'lang': 'en', 'phone_alerts': False, 'bogus': 1}, path)
            self.assertEqual(saved['host'], '192.168.1.50')
            self.assertEqual(saved['poll_s'], 5)       # clamped to the allowed range
            self.assertEqual(saved['repeat_s'], 900)
            self.assertEqual(saved['lang'], 'en')
            self.assertFalse(saved['phone_alerts'])
            self.assertNotIn('bogus', saved)
            self.assertEqual(airquality.load_config(path)['host'], '192.168.1.50')

    def test_bad_host_is_refused(self):
        with TemporaryDirectory() as folder:
            with self.assertRaises(ValueError):
                airquality.save_config({'host': 'http://evil.example/x'}, Path(folder) / 'a.json')


class MonitorTests(unittest.TestCase):
    def monitor(self, values):
        now = {'t': 1000.0}

        def reader(host):
            return values[min(now['i'], len(values) - 1)]

        def clock():
            return now['t']

        sent = []
        mon = airquality.AirQualityMonitor(config_path=None, reader=reader, discover=lambda: '192.168.1.50',
                                           on_alert=lambda due: sent.append((now['t'], [a['key'] for a in due])),
                                           clock=clock)
        mon.config = dict(airquality.DEFAULT_CONFIG, repeat_s=60)
        mon.now = now
        mon.sent = sent
        now['i'] = 0
        return mon

    def test_new_alert_speaks_once_then_after_the_repeat_delay(self):
        mon = self.monitor([{'pm02': 600, 'rco2': 1600}])
        mon.read()
        mon._speak_due()
        self.assertEqual(mon.sent, [(1000.0, ['pm25', 'co2'])])
        mon.now['t'] += 30
        mon.read()
        mon._speak_due()                       # too soon: silent
        self.assertEqual(len(mon.sent), 1)
        mon.now['t'] += 31
        mon.read()
        mon._speak_due()                       # one minute later: said again
        self.assertEqual(len(mon.sent), 2)

    def test_escalation_to_danger_speaks_at_once(self):
        mon = self.monitor([{'rco2': 1650}, {'rco2': 1900}])
        mon.read(); mon._speak_due()
        self.assertEqual(mon.sent[0][1], ['co2'])
        mon.now['t'] += 10
        mon.now['i'] = 1
        mon.read(); mon._speak_due()
        self.assertEqual(len(mon.sent), 2)
        self.assertEqual(mon.snapshot()['state'], 'danger')

    def test_released_alert_speaks_again_on_the_next_episode(self):
        mon = self.monitor([{'pm02': 600}, {'pm02': 400}, {'pm02': 700}])
        mon.read(); mon._speak_due()
        mon.now['i'] = 1; mon.read(); mon._speak_due()
        mon.now['i'] = 2; mon.read(); mon._speak_due()
        self.assertEqual(len(mon.sent), 2)

    def test_unreachable_device_is_reported_not_raised(self):
        def broken(host):
            raise OSError('timed out')
        mon = airquality.AirQualityMonitor(reader=broken, discover=lambda: '192.168.1.50')
        mon.config = dict(airquality.DEFAULT_CONFIG)
        result = mon.read()
        self.assertFalse(result['ok'])
        snap = mon.snapshot()
        self.assertFalse(snap['online'])
        self.assertIn('timed out', snap['error'])


class PhonePushTests(unittest.TestCase):
    """The PC sends the same sentence to paired Companions, through the signed relay channel."""

    def fake_server(self, phone_alerts=True, online=True):
        from types import SimpleNamespace
        sent = []
        relay = {'key': b'k' * 64, 'online': online, 'send': lambda r, msg: sent.append(msg)}
        server = SimpleNamespace(
            airquality=SimpleNamespace(config={'phone_alerts': phone_alerts, 'lang': 'fr'}),
            relays=SimpleNamespace(relays={'relay-0123456789ab': relay}))
        return server, sent

    @staticmethod
    def wait(sent, timeout=2.0):
        import time
        deadline = time.monotonic() + timeout
        while not sent and time.monotonic() < deadline:
            time.sleep(0.02)

    def test_online_companion_receives_a_say_command(self):
        from src.server import _push_air_alert
        server, sent = self.fake_server()
        alerts, _ = airquality.evaluate({'rco2': 1900})
        _push_air_alert(server, alerts)
        self.wait(sent)
        self.assertEqual(len(sent), 1)
        self.assertEqual(sent[0]['op'], 'say')
        self.assertIn('dangereux', sent[0]['params']['text_fr'])
        self.assertIn('dangerous', sent[0]['params']['text_en'])
        self.assertEqual(sent[0]['params']['lang'], 'fr')

    def test_switch_off_or_offline_sends_nothing(self):
        from src.server import _push_air_alert
        for server, sent in (self.fake_server(phone_alerts=False), self.fake_server(online=False)):
            alerts, _ = airquality.evaluate({'pm02': 900})
            _push_air_alert(server, alerts)
            self.wait(sent, 0.3)
            self.assertEqual(sent, [])


if __name__ == '__main__':
    unittest.main()
