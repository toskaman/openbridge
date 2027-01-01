"""Exercise the microphone path with simulated prompted and independent readings."""
import os
import unittest
from unittest.mock import patch

from src.ai import stt_local
from src.runtime import command_drain
from tests.voice.companion_bench import fixture, replay
from tests.voice.test_companion_phrasing import say


def microphone(server, lang, prompted, plain):
    """Stop before parsing or dispatch. Record exactly what could reach the parser."""
    seen, reads = [], []

    def transcribe(pcm, language, *, names=()):
        reads.append((pcm, language, bool(names)))
        return {'transcript': prompted if names else plain}

    def parse(server, body):
        seen.append(body['text'])
        return {'intent': {'status': 'unsupported', 'ambiguities': ['simulated']}}

    cmd = dict(kind='voice', lang=lang, clip_id='vabc12', bytes=32000, sha256='0' * 64)
    with patch.dict(os.environ, OB_STT_PROMPT='1'), \
            patch.object(stt_local, 'resolve_backend', return_value=('faster-whisper', 'base')), \
            patch.object(stt_local, 'transcribe_pcm', side_effect=transcribe), \
            patch('socket.socket', side_effect=AssertionError('network forbidden')):
        status, _ = command_drain._handle(
            server, dict(url='simulated', key=b'', aead=True), 'fixture', cmd, parse,
            lambda *a, **k: b'\xf0\x01' * 16000, None, True)
    return status, seen, reads


class PromptDisagreement(unittest.TestCase):
    def test_device_examples_cannot_erase_a_negative_or_change_the_target(self):
        for lang, named, plain in (
            ('fr', 'Allume la lampe du bureau.', "N'alume pas la lumière du bureau."),
            ('fr', 'Baisse les volets du salon.', "Mais la l'arrête est l'alente du salon."),
            ('fr', 'Allume la lampe du salon.', "N'allume pas la lampe du salon."),
            ('fr', 'Allume la lampe du salon.', 'Allume la lampe du salon demain.'),
            ('fr', 'Allume la lampe du salon.', 'Allume la lampe du bureau.'),
            ('fr', 'Allume la lampe du salon.', 'Éteins la lampe du salon.'),
            ('fr', 'Allume la lampe du salon.', 'Allume la lampe du salon numéro deux.'),
            ('en', 'Turn on the living room lamp.', 'Do not turn on the living room lamp.'),
            ('en', 'Turn on the living room lamp.', 'Turn on the living room lamp later.'),
            ('en', 'Turn on the living room lamp.', 'Turn on the living room lamp and TV.'),
            ('en', 'Turn on the living room lamp.', ''),
            ('en', 'Turn on the living room lamp.', 'Turn off the living room lamp.'),
            ('en', 'Set the volume to 30.', 'Set the volume to 13.')):
            with self.subTest(lang=lang, plain=plain):
                status, seen, reads = microphone(fixture(), lang, named, plain)
                self.assertEqual(seen, [])
                self.assertIn(status, ('unsupported', 'needs_clarification'))
                self.assertEqual([x[2] for x in reads], [True, False])
                self.assertTrue(reads[0][:2] == reads[1][:2])

    def test_confirmed_order_reaches_parser_once(self):
        for lang, named, plain in (
            ('fr', 'Allume la lampe du salon.', 'allume la lampe du salon'),
            ('en', 'Turn on the office lamp.', 'Turn on the office lamp!')):
            status, seen, reads = microphone(fixture(), lang, named, plain)
            self.assertEqual(len(seen), 1)
            self.assertEqual([x[2] for x in reads], [True, False])

    def test_prompted_veto_does_not_fall_back_to_an_action(self):
        _, seen, reads = microphone(fixture(), 'en', "Don't turn on the office lamp.", 'Turn on the office lamp.')
        self.assertEqual(seen, [])
        self.assertEqual(len(reads), 1)

    def test_disagreement_retires_pending_selection(self):
        server = fixture()
        self.assertEqual(say('allume la lampe', server=server)['actual'], 'clarify')
        _, seen, _ = microphone(server, 'fr', 'bureau', 'non')
        self.assertEqual(seen, [])
        self.assertFalse(say('bureau', server=server)['calls'])

    def test_equivalent_device_orders_must_resolve_independently(self):
        for lang, named, plain in (
            ('fr', 'Ouvrez les volets du salon.', 'Ouvre les volets du salon.'),
            ('en', 'Switch on the living room TV.', 'Switch on the living room television.')):
            with self.subTest(lang=lang):
                _, seen, _ = microphone(fixture(), lang, named, plain)
                self.assertEqual(seen, [named])
        server = fixture()
        server.fabric_registry.devices['other'] = dict(
            key='other', category='media_player', room='salon', label='Living room television',
            aliases=[], voice_orders=True)
        _, seen, _ = microphone(server, 'en', 'Switch on the living room TV.',
                                'Switch on the living room television.')
        self.assertEqual(seen, [])

    def test_independent_refusal_stays_a_refusal(self):
        status, seen, _ = microphone(fixture(), 'fr', 'Allume la lampe du salon.',
                                     "N'allume pas la lampe du salon.")
        self.assertEqual(status, 'unsupported')
        self.assertEqual(seen, [])

    def test_spoken_french_inversion_keeps_the_entire_request(self):
        for named, plain, skill, target in (
            ('Pourriez-tu mettre en route la télé du salon ?', 'Pourrais-tu mettre en route la télé du salon ?',
             'home.turn_on', 'tv'),
            ('Peut-tu ouvrir les volets du salon ?', 'Peu-tu ouvrir les volets du salon ?',
             'home.cover_open', 'blinds')):
            row = dict(path='voice', lang='fr', transcript=named, expected='execute', skill=skill, target=target)
            with self.subTest(named=named):
                self.assertTrue(replay(row, readings=(named, plain))['correct'])
                for suffix in (' demain', ' ou du bureau', ' non', ' et la lampe du salon'):
                    self.assertFalse(replay(row, readings=(named, plain + suffix))['calls'])
                self.assertFalse(replay(row, enabled=False, readings=(named, plain))['calls'])

    def test_no_second_pass_without_device_examples(self):
        for names, setting in (([], '1'), (['Front door'], '1'), (['Office lamp'], '0')):
            with self.subTest(names=names, setting=setting), patch.dict(os.environ, OB_STT_PROMPT=setting), \
                    patch.object(stt_local, 'resolve_backend', return_value=('faster-whisper', 'base')), \
                    patch.object(stt_local, 'transcribe_pcm', return_value={'transcript': 'Turn on the lamp'}) as read:
                self.assertEqual(command_drain._transcribe(
                    b'ab', 'en', None, True, order=True, names=names), 'Turn on the lamp')
                self.assertEqual(read.call_count, 1)

    def test_final_particle_is_checked_at_a_different_alignment(self):
        # The same Base recording said "on". Both aligned decodes said "off".
        from src.ai.voice_stt import RATE, PCM_SAMPLE_WIDTH
        pcm = b'\xf0\x01' * RATE
        padded = bytes(RATE * PCM_SAMPLE_WIDTH // 2) + pcm
        for word, opposite in (('off', 'on'), ('on', 'off')):
            named = f'Could you turn the office lamp {word}?'
            other = f'Could you turn the office lamp {opposite}?'
            with self.subTest(word=word):
                status, seen, reads = microphone(fixture(), 'en', named, other)
                self.assertEqual(status, 'needs_clarification')
                self.assertFalse(seen)
                self.assertEqual(reads[0], (pcm, 'en', True))
                self.assertEqual(reads[1][1:], ('en', False))
                self.assertEqual(len(reads[1][0]), len(padded))
                self.assertEqual(reads[1][0], padded)

    def test_alignment_preserves_all_samples_and_respects_the_clip_limit(self):
        from src.ai.voice_signal import confirmation_audio
        from src.ai.voice_stt import MAX_SECONDS, PCM_SAMPLE_WIDTH, RATE
        maximum = RATE * MAX_SECONDS * PCM_SAMPLE_WIDTH
        text = 'Turn the lamp off.'
        lead = RATE * PCM_SAMPLE_WIDTH // 2
        for size in (0, 1, 200, 32001, maximum - lead + 2, maximum):
            clip = b'a' * size
            self.assertIs(confirmation_audio(clip, 'base', 'en', text), clip)
        clip = b'a' * (maximum - lead)
        for ref in ('base', 'Systran/faster-whisper-base', 'models--Systran--faster-whisper-base/snapshots/abc'):
            self.assertEqual(confirmation_audio(clip, ref, 'en', text), bytes(lead) + clip)
        for suffix in (' now', ' right now', ', please', ' in the office'):
            self.assertEqual(len(confirmation_audio(clip, 'base', 'en', 'Switch the light on' + suffix)), maximum)
        for ref, lang, request in (
                ('base.en', 'en', text), ('small', 'en', text), ('base', 'fr', text),
                ('base', 'en', 'Turn off the TV'), ('base', 'en', 'Turn on the television.')):
            self.assertIs(confirmation_audio(clip, ref, lang, request), clip)

    def test_politely_phrased_french_requests_get_a_second_alignment_on_base(self):
        from src.ai.voice_signal import confirmation_audio
        from src.ai.voice_stt import RATE, PCM_SAMPLE_WIDTH
        pcm = b'\xf0\x01' * RATE
        padded = bytes(RATE * PCM_SAMPLE_WIDTH // 2) + pcm
        for request in ('Pourriez-vous allumer la lampe du salon ?', 'Peux-tu ouvrir les volets du salon ?',
                        "Allume la télé du salon, s'il te plaît.", 'Éteins la lampe du bureau, merci.'):
            with self.subTest(request=request):
                self.assertEqual(len(confirmation_audio(pcm, 'base', 'fr', request)), len(padded))
                self.assertEqual(confirmation_audio(pcm, 'base', 'fr', request), padded)
                self.assertIs(confirmation_audio(pcm, 'small', 'fr', request), pcm)
        self.assertIs(confirmation_audio(pcm, 'base', 'fr', 'Ouvrez les volets du salon.'), pcm)
