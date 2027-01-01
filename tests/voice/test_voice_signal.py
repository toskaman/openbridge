"""PCM and transcript regression checks. No microphones or devices."""
import unittest
from unittest.mock import ANY, patch

from tests.voice.test_companion_phrasing import say


class SignalTests(unittest.TestCase):
    def setUp(self):
        try:
            import numpy as np
        except ImportError:
            self.skipTest("Optional local speech backend needs NumPy")
        self.np = np
        self.t = np.arange(33047) / 16000
        self.speech = 1300 * np.sin(2 * np.pi * (147 * self.t + 18 * self.t**2))

    def test_strong_stable_hum_is_removed_without_moving_speech(self):
        from src.ai.voice_signal import suppress_hum
        np = self.np
        for hz in (50, 60):
            phase = 2 * np.pi * hz * self.t
            hum = 1800 * np.sin(phase + .3) + 1600 * np.cos(2 * phase)
            raw = (self.speech + hum).astype('<i2').tobytes()
            clean = np.frombuffer(suppress_hum(raw), '<i2')
            self.assertEqual(len(clean), len(self.t))
            self.assertLess(np.std(clean - self.speech), .05 * np.std(hum))
            self.assertLess(abs(clean[0] - self.speech[0]), 100)
            self.assertLess(abs(clean[-1] - self.speech[-1]), 100)

    def test_speech_can_mask_the_upper_harmonics(self):
        from src.ai.voice_signal import suppress_hum
        np = self.np
        phase = 2 * np.pi * 50 * self.t
        hum = 1800 * np.sin(phase) + 1500 * np.cos(2 * phase) + 1100 * np.sin(4 * phase)
        speech = np.zeros_like(phase)
        speech[:16000] = 2200 * np.cos(4 * phase[:16000])
        pcm = np.rint(speech + hum).astype('<i2').tobytes()
        restored = np.frombuffer(suppress_hum(pcm), '<i2')
        self.assertLess(np.std(restored - speech), 5)

    def test_leave_unconfirmed_interference_byte_exact(self):
        from src.ai.voice_signal import suppress_hum
        np = self.np
        hum = 2000 * np.sin(2 * np.pi * 50 * self.t)
        for signal in (self.speech, hum, self.speech + .01 * hum, np.zeros_like(hum),
                       (hum + 1200 * np.cos(2 * np.pi * 100 * self.t)) * (self.t < .8),
                       np.random.default_rng(42).normal(0, 1000, len(hum))):
            pcm = signal.astype('<i2').tobytes()
            self.assertEqual(suppress_hum(pcm), pcm)
        for pcm in (b'', bytes(7998), b'x', bytes(33001)):
            self.assertEqual(suppress_hum(pcm), pcm)

    def test_noise_alone_does_not_leave_a_speech_sized_residue(self):
        from dev.stt_order_signal import add_hum
        from src.ai.voice_signal import suppress_hum
        for hz in (50, 60):
            pcm = add_hum(bytes(64000), hz, 77)
            restored = self.np.frombuffer(suppress_hum(pcm), '<i2')
            self.assertLess(self.np.abs(restored).max(), 3)
            oversized = pcm * 8
            self.assertEqual(suppress_hum(oversized), oversized)

    def test_no_numpy_does_not_break_capture(self):
        from src.ai.voice_signal import suppress_hum
        pcm = self.speech.astype('<i2').tobytes()
        with patch.dict('sys.modules', {'numpy': None}):
            self.assertEqual(suppress_hum(pcm), pcm)

class TranscriptionBoundary(unittest.TestCase):
    def test_only_local_whisper_order_clips_are_conditioned(self):
        from src.ai import oracle, stt_local
        from src.runtime import command_drain
        from tests.voice.companion_bench import fixture
        for lang in ('fr', 'en'):
            for backend, model, mode, condition in (
                    ('faster-whisper', 'small', None, True),
                    ('faster-whisper', 'models--Systran--faster-whisper-small/snapshots/abc', None, True),
                    ('faster-whisper', 'small', 'oracle', False),
                    ('mms', 'small', None, False),
                    ('faster-whisper', 'base', None, False),
                    ('faster-whisper', 'small.en', None, False),
                    ('faster-whisper', '/unknown/model', None, False)):
                with self.subTest(lang=lang, backend=backend, mode=mode, model=model), \
                        patch.object(stt_local, 'resolve_backend', return_value=(backend, model)), \
                        patch.object(stt_local, 'transcribe_pcm', return_value={'transcript': 'no'}) as decode, \
                        patch('src.ai.voice_signal.suppress_hum', return_value=b'ab') as suppress, \
                        patch.object(oracle, 'oracle_answer', return_value={'answer': 'no', 'latency_ms': 1}), \
                        patch.object(oracle, 'push_oracle_to_hud'), \
                        patch('socket.socket', side_effect=AssertionError('network forbidden')):
                    cmd = dict(kind='voice', mode=mode, lang=lang, bytes=2, clip_id='vabc12', sha256='0'*64)
                    command_drain._handle(fixture(), dict(url='simulated', key=b'', aead=True),
                                          'fixture', cmd, None, lambda *a, **k: b'cd', None, True)
                    if condition:
                        suppress.assert_called_once_with(b'cd')
                        decode.assert_called_once_with(b'ab', lang, names=ANY)
                    else:
                        suppress.assert_not_called()
                        # Device names go with orders only, never with an Oracle question.
                        decode.assert_called_once_with(b'cd', lang, **({} if mode == 'oracle' else {'names': ANY}))


class SpokenRestarts(unittest.TestCase):
    def test_only_one_complete_request(self):
        from tests.voice.companion_bench import replay
        from tests.voice.spoken_restarts import restarts
        for lang in ('fr', 'en'):
            for row in restarts(lang):
                for path in ('voice', 'wake'):
                    with self.subTest(case=row['id'], path=path):
                        result = replay(dict(row, path=path))
                        self.assertTrue(result['correct'], result)
                        self.assertFalse(replay(dict(row, path=path), enabled=False)['calls'])

    def test_same_spoken_verb_and_ambiguous_nearby_words(self):
        for phrase in ("S'il te plaît éteint éteint la lampe du salon",
                       "Éteint, éteins la lampe du salon"):
            self.assertEqual(say(phrase)['calls'], [('home.turn_off', 'salon')])
        for phrase in ("État, état à la lumière du bureau", "Ouvre, un, ouvre les volets du salon"):
            self.assertEqual(say(phrase)['actual'], 'clarify')

    def test_identical_sounding_inflections_keep_the_same_target(self):
        for phrase, action, target in (
                ('Fermes, ferme les volets du salon', 'cover_close', 'blinds'),
                ('Ouvre, ouvres les volets du salon', 'cover_open', 'blinds'),
                ('Allumes, heu, allume la télé du salon', 'turn_on', 'tv')):
            with self.subTest(phrase=phrase):
                self.assertEqual(say(phrase)['calls'], [('home.' + action, target)])
        for phrase in ('Ferme ouvre les volets du salon', 'Allume volume la télé du salon',
                       'Allume un allume la lampe du salon', 'Allume bureau allume la lampe du salon'):
            self.assertFalse(say(phrase)['calls'])

    def test_short_alias_cannot_be_dropped_as_a_hesitation(self):
        from tests.voice.companion_bench import fixture
        for phrase, alias, lang in (
                ('Allume euh allume la lampe du salon', 'Euh', 'fr'),
                ('Turn um turn the living room lamp on', 'Um', 'en'),
                ('Allume allume la lampe du salon', 'Allume', 'fr')):
            for path in ('text', 'voice', 'wake'):
                server = fixture()
                server.fabric_registry.devices['bureau']['aliases'].append(alias)
                with self.subTest(phrase=phrase, path=path):
                    out = say(phrase, lang, path, server)
                    self.assertFalse(out['calls'])
                    self.assertEqual(out['actual'], 'clarify')

    def test_no_corrections_or_additional_qualifiers(self):
        for lang, prompts in (
            ('fr', ('Allume la lampe du bureau, allume la lampe du salon',
                    'Allume, éteins la lampe du bureau', 'Ouvre, ouvre la porte',
                    'Allume, allume la lampe du salon si je pars', 'Allume, allume le PC du bureau',
                    'Allume, allume les lampes du salon', 'Ferme, ferme les volets du salon à moitié',
                    'Allume allume allume la lampe du salon')),
            ('en', ('Turn on the office light, turn on the living room lamp',
                    'Turn off, turn on the office light', 'Open, open the front door',
                    'Switch off, switch off the office light later', 'Turn on, turn on the office PC',
                    'Switch off, switch off the office lights', 'Close, close the living room blinds halfway',
                    'Open open open the living room blinds'))):
            for text in prompts:
                with self.subTest(text=text):
                    self.assertFalse(say(text, lang)['calls'])
