"""P2 - Device to spoken alert (SIMULATED).

Chain: AirgradientOneEmulator (loopback HTTP) -> AirgradientOne/AirgradientOneTransport -> AirQualityMonitor
-> evaluate()/due_alerts() -> the exact sentence handed to the TTS layer (src.voice.VoicePlayer).

Drives every boundary: PM2.5 499/500/501, CO2 1499/1500/1501 and 1799/1800/1801. Asserts the exact sentence
in FR and EN, the repeat delay, and that a failed read never repeats an older sentence.
Trace: logs/p2_device_to_spoken_alert.jsonl.

Run from the repository root:
  PYTHONPATH=. PYTHONDONTWRITEBYTECODE=1 python -m pytest <abs>/audit/e2e/tests/test_p2_device_to_spoken_alert.py -q -p no:cacheprovider
"""
import io
import sys
import tempfile
import time
import unittest
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _trace import Trace  # noqa: E402

from src import airquality  # noqa: E402
from src.adapters.airgradient_one import AirgradientOne, AirgradientOneTransport  # noqa: E402
from src.adapters.airgradient_one_emulator import AirgradientOneEmulator  # noqa: E402
from src.voice import VoicePlayer  # noqa: E402

TRACE = Trace('p2_device_to_spoken_alert', 'P2 device -> spoken alert')

PM_SENTENCE_FR = ("Attention. Quelqu'un vape ou fume. Les particules fines atteignent 501 microgrammes "
                  "par mètre cube, au-dessus du seuil de 500. Il faut aérer.")
PM_SENTENCE_EN = ('Warning. Someone is vaping or smoking. Fine particles reached 501 micrograms per cubic '
                  'metre, above the limit of 500. Open the windows.')
PM_DISPLAY_FR = "Quelqu'un vape ou fume : les particules fines dépassent 500 µg/m³ (501 µg/m³ mesurés). Il faut aérer."
PM_DISPLAY_EN = ('Someone is vaping or smoking: fine particles are above 500 µg/m³ (501 µg/m³ measured). '
                 'Open the windows.')
CO2_SENTENCE_FR = ("Beaucoup de CO2 dans la pièce et pas assez d'aération. Le CO2 atteint 1501 parties par "
                   "million, au-dessus du seuil de 1500. Il faut aérer.")
CO2_SENTENCE_EN = ('There is a lot of CO2 in the room and not enough fresh air. Carbon dioxide reached 1501 '
                   'parts per million, above the limit of 1500. Open the windows.')
CO2_DANGER_SENTENCE_FR = ("C'est dangereux. Il y a beaucoup trop de CO2 dans la pièce. Le CO2 atteint 1800 "
                          "parties par million. Ouvrez tout de suite. Des maux de tête et des confusions "
                          "peuvent survenir.")
CO2_DANGER_SENTENCE_EN = ('This is dangerous. There is far too much CO2 in the room. Carbon dioxide reached '
                          '1800 parts per million. Open everything right now. Headaches and confusion can follow.')


def _silent_wav(seconds=0.02, rate=16000):
    buffer = io.BytesIO()
    with wave.open(buffer, 'wb') as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(b'\x00\x00' * int(rate * seconds))
    return buffer.getvalue()


class Chain:
    """Emulator on loopback HTTP, read through the real adapter, fed to one monitor."""

    def __init__(self, repeat_s=300, poll_s=15, clock=None):
        self.emu = AirgradientOneEmulator(serialno='ecda3b1eaaaf', firmware='3.7.0')
        self.http = self.emu.serve_http()
        self.port = self.http.server_port
        self.config_path = Path(tempfile.mkdtemp()) / 'airquality.json'
        airquality.save_config({'host': '127.0.0.1', 'poll_s': poll_s, 'repeat_s': repeat_s},
                               path=self.config_path)
        self.spoken = []
        self.now = [1000.0] if clock is None else clock
        self.monitor = airquality.AirQualityMonitor(
            config_path=self.config_path,
            reader=self._read,
            discover=lambda: '127.0.0.1',
            on_alert=self._on_alert,
            clock=lambda: self.now[0],
        )

    def _read(self, host):
        dev = AirgradientOne(AirgradientOneTransport(host, port=self.port), allow_writes=False)
        return {fact['name']: fact['value'] for fact in dev.facts()}

    def _on_alert(self, due):
        self.spoken.append(due)

    def set(self, **metrics):
        for key, value in metrics.items():
            self.emu.measures[key] = value

    def poll(self):
        return self.monitor.poll(force=True)

    def close(self):
        self.http.shutdown()
        self.http.server_close()


class ThresholdBoundaryTests(unittest.TestCase):
    """One fresh monitor per boundary value, so hysteresis never masks a boundary."""

    def _alerts_at(self, **metrics):
        chain = Chain()
        try:
            chain.set(**metrics)
            result = chain.poll()
            self.assertTrue(result.get('ok'), result)
            return chain, [dict(alert) for alert in chain.monitor.alerts]
        finally:
            chain.close()

    def test_pm25_boundaries_499_500_501(self):
        for value, expected in ((499, 0), (500, 0), (501, 1)):
            with self.subTest(pm02=value):
                chain, alerts = self._alerts_at(pm02=value, rco2=612)
                TRACE.hop('boundary.pm25', pm02=value, alerts=len(alerts),
                          levels=[a['level'] for a in alerts],
                          say_fr=[a['say']['fr'] for a in alerts],
                          say_en=[a['say']['en'] for a in alerts])
                self.assertEqual(len(alerts), expected)
                if expected:
                    self.assertEqual(alerts[0]['key'], 'pm25')
                    self.assertEqual(alerts[0]['level'], 'warning')
                    self.assertEqual(alerts[0]['threshold'], 500.0)
                    self.assertEqual(alerts[0]['say']['fr'], PM_SENTENCE_FR)
                    self.assertEqual(alerts[0]['say']['en'], PM_SENTENCE_EN)
                    self.assertEqual(alerts[0]['text']['fr'], PM_DISPLAY_FR)
                    self.assertEqual(alerts[0]['text']['en'], PM_DISPLAY_EN)

    def test_co2_warning_boundaries_1499_1500_1501(self):
        for value, expected in ((1499, 0), (1500, 0), (1501, 1)):
            with self.subTest(rco2=value):
                chain, alerts = self._alerts_at(pm02=6, rco2=value)
                TRACE.hop('boundary.co2_warning', rco2=value, alerts=len(alerts),
                          levels=[a['level'] for a in alerts],
                          say_fr=[a['say']['fr'] for a in alerts],
                          say_en=[a['say']['en'] for a in alerts])
                self.assertEqual(len(alerts), expected)
                if expected:
                    self.assertEqual(alerts[0]['key'], 'co2')
                    self.assertEqual(alerts[0]['level'], 'warning')
                    self.assertEqual(alerts[0]['threshold'], 1500.0)
                    self.assertEqual(alerts[0]['say']['fr'], CO2_SENTENCE_FR)
                    self.assertEqual(alerts[0]['say']['en'], CO2_SENTENCE_EN)

    def test_co2_danger_boundaries_1799_1800_1801(self):
        for value, level in ((1799, 'warning'), (1800, 'danger'), (1801, 'danger')):
            with self.subTest(rco2=value):
                chain, alerts = self._alerts_at(pm02=6, rco2=value)
                TRACE.hop('boundary.co2_danger', rco2=value, alerts=len(alerts),
                          levels=[a['level'] for a in alerts],
                          threshold=[a['threshold'] for a in alerts],
                          say_fr=[a['say']['fr'] for a in alerts],
                          say_en=[a['say']['en'] for a in alerts])
                self.assertEqual(len(alerts), 1)
                self.assertEqual(alerts[0]['level'], level)
                self.assertEqual(alerts[0]['threshold'], 1800.0 if level == 'danger' else 1500.0)
                if level == 'danger':
                    # The danger sentence carries the measured value, so it is built per boundary.
                    self.assertEqual(alerts[0]['say']['fr'], CO2_DANGER_SENTENCE_FR.replace('1800', str(value)))
                    self.assertEqual(alerts[0]['say']['en'], CO2_DANGER_SENTENCE_EN.replace('1800', str(value)))

    def test_no_alert_below_every_threshold(self):
        chain, alerts = self._alerts_at(pm02=499, rco2=1499)
        TRACE.hop('boundary.none', pm02=499, rco2=1499, alerts=alerts, state=airquality.overall_state(alerts))
        self.assertEqual(alerts, [])
        self.assertEqual(airquality.overall_state(alerts), 'ok')


class RepeatAndFailureTests(unittest.TestCase):
    def setUp(self):
        self.chain = Chain(repeat_s=300)

    def tearDown(self):
        self.chain.close()

    def test_repeat_delay_speaks_once_then_after_five_minutes(self):
        self.chain.set(pm02=501, rco2=612)
        first = self.chain.poll()
        self.assertTrue(first['ok'])
        TRACE.hop('repeat.first_poll', spoken=[[a['key'] for a in due] for due in self.chain.spoken])

        self.chain.now[0] += 299
        self.chain.poll()
        TRACE.hop('repeat.at_299s', spoken_count=len(self.chain.spoken))

        self.chain.now[0] += 2
        self.chain.poll()
        TRACE.hop('repeat.at_301s', spoken_count=len(self.chain.spoken),
                  last_sentence=self.chain.spoken[-1][0]['say']['fr'] if self.chain.spoken else None)

        self.assertEqual(len(self.chain.spoken), 2, 'one sentence at 0 s, one more after the 300 s repeat delay')
        self.assertEqual(self.chain.spoken[0][0]['key'], 'pm25')
        self.assertEqual(self.chain.spoken[1][0]['key'], 'pm25')

    def test_danger_escalation_speaks_immediately(self):
        self.chain.set(pm02=6, rco2=1600)
        self.chain.poll()
        self.assertEqual(len(self.chain.spoken), 1)
        self.chain.now[0] += 30
        self.chain.set(rco2=1850)
        self.chain.poll()
        TRACE.hop('repeat.escalation', spoken_count=len(self.chain.spoken),
                  levels=[[a['level'] for a in due] for due in self.chain.spoken])
        self.assertEqual(len(self.chain.spoken), 2)
        self.assertEqual(self.chain.spoken[-1][0]['level'], 'danger')

    def test_failed_read_never_repeats_a_stale_sentence(self):
        self.chain.set(pm02=501, rco2=612)
        self.chain.poll()
        self.assertEqual(len(self.chain.spoken), 1)

        self.chain.http.shutdown()
        self.chain.http.server_close()
        self.chain.now[0] += 3600          # far past the repeat delay
        failed = self.chain.poll()
        TRACE.hop('failure.read', ok=failed.get('ok'), error=failed.get('error'),
                  spoken_count=len(self.chain.spoken), alerts_retained=[a['key'] for a in self.chain.monitor.alerts])
        self.assertFalse(failed.get('ok'))
        self.assertEqual(len(self.chain.spoken), 1, 'a failed read must not speak the previous sentence again')

    def test_snapshot_reports_offline_after_a_failed_read(self):
        self.chain.set(pm02=501, rco2=612)
        self.chain.poll()
        self.chain.http.shutdown()
        self.chain.http.server_close()
        self.chain.poll()
        snapshot = self.chain.monitor.snapshot()
        TRACE.hop('failure.snapshot', online=snapshot['online'], error=snapshot['error'],
                  state=snapshot['state'], metrics_still_present=sorted(snapshot['metrics'])[:3])
        self.assertFalse(snapshot['online'])
        self.assertTrue(snapshot['error'])


class TtsTextTests(unittest.TestCase):
    """The sentence that actually reaches the TTS layer, captured from the synth call."""

    def _voice(self, lang):
        config = Path(tempfile.mkdtemp()) / 'voice.json'
        config.write_text('{"enabled": true, "auto": true, "volume": 100, "lang": "%s"}' % lang,
                          encoding='utf-8')
        self.synth_calls = []
        self.played = []

        def synth(text, language):
            self.synth_calls.append((text, language))
            return {'wav': _silent_wav(), 'engine': 'audit-stub', 'cached': False}

        player = VoicePlayer(config_path=config, synth=synth, player=type('P', (), {'play': lambda _s, wav: self.played.append(wav), 'stop': lambda _s: None})())
        return player

    def _wait_for(self, predicate, timeout=5.0):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if predicate():
                return True
            time.sleep(0.02)
        return False

    def test_french_and_english_sentence_reach_the_tts_layer(self):
        chain = Chain()
        try:
            chain.set(pm02=501, rco2=612)
            chain.poll()
            due = chain.spoken[0]
            for lang, expected in (('fr', PM_SENTENCE_FR), ('en', PM_SENTENCE_EN)):
                with self.subTest(lang=lang):
                    voice = self._voice(lang)
                    try:
                        self.assertTrue(voice.speak_alerts(due))
                        self.assertTrue(self._wait_for(lambda: self.synth_calls))
                        text, language = self.synth_calls[0]
                        TRACE.hop('tts.text', lang=lang, sentence=text, voice_lang=language)
                        self.assertEqual(text, expected)
                        self.assertEqual(language, lang)
                    finally:
                        voice.close()
        finally:
            chain.close()

    def test_danger_sentence_reaches_the_tts_layer(self):
        chain = Chain()
        try:
            chain.set(pm02=6, rco2=1800)
            chain.poll()
            due = chain.spoken[0]
            voice = self._voice('fr')
            try:
                self.assertTrue(voice.speak_alerts(due))
                self.assertTrue(self._wait_for(lambda: self.synth_calls))
                TRACE.hop('tts.danger', sentence=self.synth_calls[0][0])
                self.assertEqual(self.synth_calls[0][0], CO2_DANGER_SENTENCE_FR)
            finally:
                voice.close()
        finally:
            chain.close()


if __name__ == '__main__':
    unittest.main()
