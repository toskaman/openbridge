"""Example orders given to Whisper: only from the home's names, only with the VAD. No model, no download."""
import importlib.util
import io
import os
import unittest
from contextlib import redirect_stderr
from unittest.mock import patch

from src.ai import mic_oracle, stt_local
from src.runtime import command_drain

NAMES = ['Lampe du salon', 'Living room lamp', 'Télé du salon', 'Living room TV', 'Volets du salon', 'Living room blinds',
         "Porte d'entrée", 'Front door', 'Lampe du bureau', 'Office lamp', 'AA:BB:CC:DD:EE:FF', 'Dreame']
CLIP = b'\x00\x10' * 16000


class FakeWhisper:
    """Answers with `prompted` when a prompt is given, else with `plain`."""
    def __init__(self, prompted, plain=''):
        self.prompted, self.plain, self.calls = prompted, plain, []

    def transcribe(self, samples, **kwargs):
        self.calls.append(kwargs)
        text = self.prompted if kwargs.get('initial_prompt') else self.plain
        return [type('Segment', (), {'text': text})()], {}


def echo_prompt(conn, snapshot):
    """Stub worker: reports the message it was sent."""
    message = conn.recv()
    conn.send(('ok', {'transcript': message[2] if len(message) > 2 else '', 'parts': len(message)}))
    conn.recv()


class HomePrompt(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop(stt_local.PROMPT_ENV, None)

    def test_orders_use_the_names_of_the_right_language(self):
        fr, en = stt_local.home_prompt(NAMES, 'fr'), stt_local.home_prompt(NAMES, 'en')
        self.assertIn('Allume la lampe du salon.', fr)
        self.assertIn('Éteins la télé du salon.', fr)
        self.assertIn('the living room lamp.', en)
        self.assertNotIn('Living', fr)
        self.assertNotIn('salon', en)

    def test_three_to_six_short_orders(self):
        for names in (NAMES[:1], NAMES[:3], NAMES, [f'Lampe {c * 30}' for c in 'abcdefghij']):
            for lang in ('fr', 'en'):
                prompt = stt_local.home_prompt(names, lang)
                if prompt:
                    self.assertTrue(3 <= prompt.count('.') <= 6, prompt)
                    self.assertEqual(len(set(prompt.split('. '))), prompt.count('.'))
                    self.assertLessEqual(len(prompt), 400)

    def test_no_door_address_or_empty_home(self):
        for lang in ('fr', 'en'):
            self.assertNotRegex(stt_local.home_prompt(NAMES, lang), 'orte|door|AA:BB')
            self.assertEqual(stt_local.home_prompt([], lang), '')
            self.assertEqual(stt_local.home_prompt(["Porte d'entrée", 'Garage', ''], lang), '')

    def test_setting_turns_it_off(self):
        os.environ[stt_local.PROMPT_ENV] = '0'
        self.assertEqual(stt_local.home_prompt(NAMES, 'fr'), '')


@unittest.skipUnless(importlib.util.find_spec('numpy'), 'numpy not installed')
class PromptedDecode(unittest.TestCase):
    PROMPT = 'Allume la lampe du salon. Éteins la télé du salon. Ferme les volets du salon.'

    def run_model(self, model, pcm=CLIP, prompt=PROMPT):
        return stt_local._run_whisper_inference(model, 'int8', 'fr', pcm, prompt)['transcript']

    def test_prompt_only_goes_with_the_vad(self):
        model = FakeWhisper('Mets le volume à 20')
        self.assertEqual(self.run_model(model), 'Mets le volume à 20')
        self.assertEqual(len(model.calls), 1)
        self.assertEqual((model.calls[0]['initial_prompt'], model.calls[0]['vad_filter']), (self.PROMPT, True))

    def test_silence_never_reaches_the_model(self):
        model = FakeWhisper('Allume la lampe du salon.')
        self.assertEqual(self.run_model(model, bytes(32000)), '')
        self.assertFalse(model.calls)

    def test_no_prompt_without_names(self):
        model = FakeWhisper('x', 'bonjour')
        self.assertEqual(self.run_model(model, prompt=''), 'bonjour')
        self.assertNotIn('initial_prompt', model.calls[0])

    def test_noise_that_echoes_an_example_is_not_an_order(self):
        for plain in ('', 'Sous-titres réalisés par la communauté', 'Éteins la lampe du salon', 'Allume la lampe du bureau'):
            for echo in ('Allume la lampe du salon.', 'Allume la lampe du salon. Allume la lampe du salon.'):
                with self.subTest(plain=plain):
                    model = FakeWhisper(echo, plain)
                    self.assertEqual(self.run_model(model), plain)
                    self.assertTrue(all(c['vad_filter'] for c in model.calls))

    def test_an_example_really_said_is_kept(self):
        for plain in ('Allume la lampe du salon', 'allume la langue du salon', 'alume la lampe du salom'):
            with self.subTest(plain=plain):
                self.assertEqual(self.run_model(FakeWhisper('Allume la lampe du salon.', plain)), 'Allume la lampe du salon.')


class HandOver(unittest.TestCase):
    def transcribe(self, backend, names):
        with patch.object(stt_local, 'resolve_backend', return_value=(backend, 'stub')), \
                patch.object(stt_local, '_free_ram_mb', return_value=16 * 1024), \
                patch.object(stt_local, '_free_vram_mb', return_value=0), \
                patch.object(stt_local, '_worker_target', echo_prompt):
            self.addCleanup(stt_local.shutdown)
            stt_local.shutdown()
            err = io.StringIO()
            with redirect_stderr(err):
                out = stt_local.transcribe_pcm(CLIP, 'fr', names=names)
            self.assertEqual(err.getvalue(), '')
            return out

    def test_names_reach_the_whisper_worker_only(self):
        self.assertIn('Allume la lampe du salon.', self.transcribe('faster-whisper', NAMES)['transcript'])
        self.assertEqual(self.transcribe('mms', NAMES)['parts'], 2)
        self.assertEqual(self.transcribe('faster-whisper', ())['parts'], 2)

    def test_drain_reads_the_names_of_the_home(self):
        from tests.voice.companion_bench import fixture
        self.assertIn('Lampe du salon', command_drain._home_names(fixture()))
        self.assertEqual(command_drain._home_names(object()), [])

    @unittest.skipUnless(importlib.util.find_spec('numpy') and importlib.util.find_spec('faster_whisper'), 'faster-whisper not installed')
    def test_the_mic_loop_has_no_vad_so_no_prompt(self):
        model = FakeWhisper('', 'bonjour')
        with patch.object(mic_oracle.transcribe_fast, '_fw_model', model, create=True):
            self.assertEqual(mic_oracle.transcribe_fast(CLIP, 'fr'), 'bonjour')
        self.assertNotIn('initial_prompt', model.calls[0])


if __name__ == '__main__':
    unittest.main()
