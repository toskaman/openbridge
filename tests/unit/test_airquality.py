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

    def test_state_for_metrics_matches_the_thresholds(self):
        self.assertEqual(airquality.state_for_metrics({'pm02': 5, 'rco2': 600}), 'ok')
        self.assertEqual(airquality.state_for_metrics({'rco2': 1600}), 'warning')
        self.assertEqual(airquality.state_for_metrics({'rco2': 1900}), 'danger')
        self.assertEqual(airquality.state_for_metrics({'pm02': 800}), 'warning')
        self.assertEqual(airquality.state_for_metrics({}), 'unknown')
        self.assertEqual(airquality.state_for_metrics({'pm02': None, 'rco2': True}), 'unknown')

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
                                            'phone_alerts': False, 'bogus': 1}, path)
            self.assertEqual(saved['host'], '192.168.1.50')
            self.assertEqual(saved['poll_s'], 5)       # clamped to the allowed range
            self.assertEqual(saved['repeat_s'], 3600)
            self.assertNotIn('lang', saved)             # the PC language has one owner: the interface
            self.assertFalse(saved['phone_alerts'])
            self.assertNotIn('bogus', saved)
            self.assertEqual(airquality.load_config(path)['host'], '192.168.1.50')

    def test_five_minute_antispam_is_the_floor(self):
        self.assertEqual(airquality.DEFAULT_CONFIG['repeat_s'], 300)
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'airquality.json'
            path.write_text('{"repeat_s": 60}', encoding='utf8')
            self.assertEqual(airquality.load_config(path)['repeat_s'], 300)   # old stored value raised
            self.assertEqual(airquality.save_config({'repeat_s': 60}, path)['repeat_s'], 300)
            self.assertEqual(airquality.save_config({'repeat_s': 1200}, path)['repeat_s'], 1200)

    def test_bad_host_is_refused(self):
        with TemporaryDirectory() as folder:
            with self.assertRaises(ValueError):
                airquality.save_config({'host': 'http://evil.example/x'}, Path(folder) / 'a.json')


class MonitorTests(unittest.TestCase):
    def monitor(self, values, repeat=60):
        now = {'t': 1000.0}

        def reader(host):
            return values[min(now['i'], len(values) - 1)]

        def clock():
            return now['t']

        sent = []
        mon = airquality.AirQualityMonitor(config_path=None, reader=reader, discover=lambda: '192.168.1.50',
                                           on_alert=lambda due: sent.append((now['t'], [a['key'] for a in due])),
                                           clock=clock)
        mon.config = dict(airquality.DEFAULT_CONFIG, repeat_s=repeat)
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

    def test_danger_again_within_the_window_speaks_at_once(self):
        # danger -> warning -> danger in under five minutes: the last step must not wait, and the
        # stored level must follow the warning in between.
        mon = self.monitor([{'rco2': 1900}, {'rco2': 1600}, {'rco2': 1900}], repeat=300)
        mon.read(); mon._speak_due()
        self.assertEqual(len(mon.sent), 1)
        mon.now['t'] += 100; mon.now['i'] = 1
        mon.read(); mon._speak_due()
        self.assertEqual(len(mon.sent), 1)
        mon.now['t'] += 100; mon.now['i'] = 2
        mon.read(); mon._speak_due()
        self.assertEqual(len(mon.sent), 2)

    def test_escalation_to_danger_speaks_at_once(self):
        mon = self.monitor([{'rco2': 1650}, {'rco2': 1900}])
        mon.read(); mon._speak_due()
        self.assertEqual(mon.sent[0][1], ['co2'])
        mon.now['t'] += 10
        mon.now['i'] = 1
        mon.read(); mon._speak_due()
        self.assertEqual(len(mon.sent), 2)
        snap = mon.snapshot()
        self.assertEqual(snap['state'], 'danger')
        self.assertEqual(len(snap['examples']), 3)     # the page builds its table from these

    def test_released_alert_speaks_again_on_the_next_episode(self):
        mon = self.monitor([{'pm02': 600}, {'pm02': 400}, {'pm02': 700}])
        mon.read(); mon._speak_due()
        mon.now['i'] = 1; mon.read(); mon._speak_due()
        mon.now['i'] = 2; mon.read(); mon._speak_due()
        self.assertEqual(len(mon.sent), 2)

    def test_poll_speaks_after_a_good_read_and_not_after_a_failed_one(self):
        mon = self.monitor([{'pm02': 600}], repeat=300)
        mon.poll()
        self.assertEqual(len(mon.sent), 1)
        mon.now['t'] += 400
        def broken(host):
            raise OSError('down')
        mon._reader = broken
        result = mon.poll()
        self.assertFalse(result['ok'])
        self.assertEqual(len(mon.sent), 1)     # the old sentence is not repeated from a stale reading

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


class ExampleTests(unittest.TestCase):
    def test_examples_use_the_live_sentences(self):
        examples = airquality.threshold_examples()
        self.assertEqual([e['key'] for e in examples], ['pm25', 'co2', 'co2'])
        self.assertEqual([e['level'] for e in examples], ['warning', 'warning', 'danger'])
        # One source for the three fixed samples: the page table and the Test buttons read the same values.
        self.assertEqual(list(airquality.SAMPLES), ['pm25', 'co2', 'co2_danger'])
        for index, metrics in enumerate(airquality.SAMPLES.values()):
            live, _ = airquality.evaluate(metrics, set())
            self.assertEqual(examples[index]['say'], live[0]['say'])
            self.assertEqual(examples[index]['text'], live[0]['text'])
            self.assertEqual((examples[index]['metric'], examples[index]['value']),
                             (live[0]['metric'], live[0]['value']))
        self.assertEqual([e['value'] for e in examples], [721.0, 1683.0, 1925.0])
        self.assertTrue(all(e['example'] for e in examples))
        self.assertIn('500', examples[0]['label']['fr'])
        self.assertEqual(examples[2]['label']['en'], 'CO2 · from 1800 ppm')
        for example in examples:
            self.assertEqual(set(example['say']), {'fr', 'en'})

    def test_test_alerts_label_both_forms_and_keep_the_sample(self):
        for scenario, metrics in airquality.SAMPLES.items():
            alert = airquality.test_alert(scenario)
            self.assertIsNotNone(alert)
            self.assertEqual(alert['value'], next(iter(metrics.values())))
            for lang in ('fr', 'en'):
                self.assertTrue(alert['say'][lang].startswith('Test. '))
                self.assertTrue(alert['text'][lang].startswith('Test. '))
        with self.assertRaises(ValueError):
            airquality.test_alert('nope')

    def test_docs_do_not_copy_the_alert_sentences(self):
        root = Path(__file__).resolve().parents[2]
        docs = (root / 'docs/AIR_QUALITY.md').read_text(encoding='utf8') \
            + (root / 'docs/AIR_QUALITY.fr.md').read_text(encoding='utf8')
        for example in airquality.threshold_examples():
            for lang in ('fr', 'en'):
                # Both the spoken sentence and the written one; the guide must stay in words.
                self.assertNotIn(example['say'][lang], docs)
                self.assertNotIn(example['text'][lang], docs)


class PhonePushTests(unittest.TestCase):
    """The PC sends the same sentence to paired Companions, through the signed relay channel."""

    def fake_server(self, phone_alerts=True, online=True):
        from types import SimpleNamespace
        sent = []
        relay = {'key': b'k' * 64, 'online': online, 'send': lambda r, msg: sent.append(msg)}
        pc_spoken = []
        voice = SimpleNamespace(speak_alerts=lambda due: pc_spoken.extend(due))
        server = SimpleNamespace(
            airquality=SimpleNamespace(config={'phone_alerts': phone_alerts}),
            voice=voice,
            relays=SimpleNamespace(relays={'relay-0123456789ab': relay}))
        server.pc_spoken = pc_spoken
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
        self.assertNotIn('lang', sent[0]['params'])    # each phone picks its own language
        self.assertEqual(sent[0]['params']['text'], sent[0]['params']['text_fr'])

    def test_switch_off_or_offline_sends_nothing(self):
        from src.server import _push_air_alert
        for server, sent in (self.fake_server(phone_alerts=False), self.fake_server(online=False)):
            alerts, _ = airquality.evaluate({'pm02': 900})
            _push_air_alert(server, alerts)
            self.wait(sent, 0.3)
            self.assertEqual(sent, [])

    def test_pc_speaks_even_when_phone_alerts_are_off(self):
        # The PC player is independent of the phone switch: the owner hears the alert on this PC.
        from src.server import _push_air_alert
        server, sent = self.fake_server(phone_alerts=False)
        alerts, _ = airquality.evaluate({'pm02': 900})
        _push_air_alert(server, alerts)
        self.assertEqual([a['key'] for a in server.pc_spoken], ['pm25'])
        self.assertEqual(sent, [])


if __name__ == '__main__':
    unittest.main()
