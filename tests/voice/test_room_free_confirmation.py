"""Only audio can request a third reading. A disagreement never grants permission."""
import importlib.util
import sys
import unittest
from unittest.mock import patch

from tests.voice.companion_bench import fixture, replay


def check(named, plain, third, *, lang='fr', server=None):
    row = dict(path='voice', lang=lang, transcript=named, expected='ignore')
    return replay(row, server=server, readings=(named, plain, third))


class RoomFreeConfirmation(unittest.TestCase):
    def test_requires_another_reading_of_the_entire_order(self):
        for lang, named, plain, skill, target in (
                ('fr', 'Mets en marche la lampe du salon.', 'Mets en marche la langue du salon.', 'turn_on', 'salon'),
                ('fr', 'Mets la télé du salon en marche.', 'Mais la télé du salon en marche.', 'turn_on', 'tv'),
                ('fr', 'Éteins la lampe du bureau.', 'Étant la lampe du bureau.', 'turn_off', 'bureau'),
                ('fr', 'Ouvre les volets du salon.', "Ouvre l'évolée du salon.", 'cover_open', 'blinds'),
                ('en', 'Open the living room blinds.', 'Open the living room lines.', 'cover_open', 'blinds'),
                ('en', 'Switch the light off in the living room.', 'Switch the life off in the living room.',
                 'turn_off', 'salon')):
            with self.subTest(named=named):
                self.assertEqual(check(named, plain, named, lang=lang)['calls'], [('home.' + skill, target)])
                for third in ('', plain, 'Turn off the office lamp.', 'Ferme les volets du salon.',
                              named + ' demain', named + ' no', named + ' at 8 pm'):
                    self.assertFalse(check(named, plain, third, lang=lang)['calls'])
                self.assertFalse(check(named, plain, named, lang=lang, server=fixture(False))['calls'])

    def test_never_drop_a_qualifier_or_take_a_vote_over_a_veto(self):
        for lang, named, plain, extras in (
                ('fr', 'Allume la lampe du bureau.', 'Allume la langue du bureau.',
                 ('pas', 'non', 'sauf lundi', 'si tu peux', 'numéro deux', '2', 'au salon', 'ou la télé',
                  'annule', 'plus tard', 'dans cinq minutes', 'à moitié', 'attends', 'à 20 %')),
                ('en', 'Open the living room blinds.', 'Open the living room lines.',
                 ('not', 'never', 'later', 'but wait', 'and the TV', 'in the office', 'two', '2', 'tomorrow'))):
            for token in extras:
                for out in (token + ' ' + plain, plain + ' ' + token):
                    with self.subTest(out=out):
                        self.assertFalse(check(named, out, named, lang=lang)['calls'])

    def test_literal_alias_and_other_appliances_are_not_repaired(self):
        named = 'Allume la lampe du salon.'
        server = fixture()
        server.fabric_registry.devices['other'] = dict(
            label='Langue du salon', key='other', category='light', room='salon', aliases=[], voice_orders=True)
        self.assertFalse(check(named, 'Allume la langue du salon.', named, server=server)['calls'])
        for plain in ("N'alume pas la lumière du salon.", 'Éteins la lampe du salon.',
                      'Allume la télé du salon.', 'Allume la langue du bureau.',
                      'Allume la lampe du salon et du bureau.', 'Allume la langue.', 'Allume 2, allume la lampe du salon.'):
            with self.subTest(plain=plain):
                self.assertFalse(check(named, plain, named)['calls'])

    def test_agreement_does_not_override_conflicting_actions(self):
        for lang, named, plain in (
                ('fr', 'Baisse les volets du salon.', "Mais la l'arrête est l'alente du salon."),
                ('fr', 'Allume la lampe du salon.', "mais l'arrêt de la lampe du salon."),
                ('fr', 'Allume la lampe du bureau.', "N'alume pas la lumière du bureau."),
                ('en', 'Could you turn the office lamp off?', 'Could you turn the office lamp on?')):
            self.assertFalse(check(named, plain, named, lang=lang)['calls'])

    def test_confirmed_pronoun_and_repeated_start(self):
        for named, plain, third, target in (
                ('Est-ce que vous pourriez ouvrir les volets du salon ?',
                 "Est-ce que vous pourriez m'ouvrir les volés du salon ?",
                 "Est-ce que vous pourriez m'ouvrir les volets du salon ?", 'blinds'),
                ('Éteins eux. Éteins la télé du salon.', 'Étant eux, étant la télé du salon.',
                 'Éteins, eux, éteins la télé du salon.', 'tv')):
            with self.subTest(named=named):
                self.assertEqual([ref for _, ref in check(named, plain, third)['calls']], [target])
                self.assertFalse(check(named, plain, third + ' et la lumière')['calls'])

    @unittest.skipUnless(importlib.util.find_spec('numpy'), 'Optional local speech backend needs NumPy')
    def test_long_inversion_and_short_imperative_only_change_confirmation_audio(self):
        from src.ai.voice_signal import confirmation_audio
        from src.ai.voice_stt import RATE
        pcm = b'\xf0\x01' * RATE
        long = 'Est-ce que tu pourrais me descendre les volets du salon ?'
        short = 'Allume la télé du salon.'
        for model in ('base', 'models--Systran--faster-whisper-base/snapshots/abc'):
            self.assertEqual(len(confirmation_audio(pcm, model, 'fr', long)), len(pcm) + 4800)
        for model in ('small', 'models--Systran--faster-whisper-small/snapshots/abc'):
            faster = confirmation_audio(pcm, model, 'fr', short)
            self.assertLess(len(faster), len(pcm))
            self.assertGreater(len(faster), len(pcm) * .85)
            self.assertEqual(faster[-2:], pcm[-2:])
            for clip in (b'', pcm[:-1], pcm[:100], pcm * 16):
                self.assertIs(confirmation_audio(clip, model, 'fr', short), clip)
            for lang, bad in (('en', short), ('fr', short + ' demain'), ('fr', "N'allume pas la télé du salon")):
                self.assertIs(confirmation_audio(pcm, model, lang, bad), pcm)
        self.assertIs(confirmation_audio(pcm, 'small.en', 'fr', short), pcm)

    def test_spoken_elision_keeps_the_verb_and_all_qualifiers(self):
        named = 'Est-ce que vous pourriez ouvrir les volets du salon ?'
        plain = 'Est-ce que vous pourriez mouvrir les volés du salon ?'
        third = "Est-ce que vous pourriez m'ouvrir les volets du salon ?"
        self.assertEqual(check(named, plain, third)['calls'], [('home.cover_open', 'blinds')])
        self.assertFalse(check(named, plain + ' demain', third)['calls'])

    @unittest.skipUnless(importlib.util.find_spec('numpy'), 'Optional local speech backend needs NumPy')
    def test_short_french_cover_confirmation_only_filters_a_sustained_noise_floor(self):
        import numpy as np
        from src.ai.voice_signal import confirmation_audio
        from src.ai.voice_stt import RATE
        rng = np.random.default_rng(42)
        quiet = np.zeros(RATE, dtype='<i2')
        quiet[RATE // 4:3 * RATE // 4] = rng.integers(-4000, 4000, RATE // 2)
        clean = quiet.tobytes()
        noisy = (quiet + rng.integers(-1200, 1200, RATE)).astype('<i2').tobytes()
        words = 'Ouvre les volets du salon.'
        checked = confirmation_audio(noisy, 'base', 'fr', words)
        self.assertEqual(len(checked), len(noisy))
        self.assertTrue(checked != noisy)
        self.assertIs(confirmation_audio(clean, 'base', 'fr', words), clean)
        self.assertIs(confirmation_audio(noisy, 'small', 'fr', words), noisy)
        self.assertIs(confirmation_audio(noisy, 'base', 'fr', words + ' attends'), noisy)

    @unittest.skipUnless(importlib.util.find_spec('numpy'), 'Optional local speech backend needs NumPy')
    def test_pace_of_french_wishes_changes_only_in_the_second_decode(self):
        from src.ai.voice_signal import confirmation_audio
        from src.ai.voice_stt import RATE
        pcm = b'\xf0\x01' * RATE
        for model, request in (('base', "J'aimerais que tu fermes les volets du salon."),
                               ('small', 'Voulez-vous bien éteindre la télé du salon ?')):
            faster = confirmation_audio(pcm, model, 'fr', request)
            self.assertLess(len(faster), len(pcm))
            self.assertGreater(len(faster), len(pcm) * .94)
            self.assertEqual(faster[-2:], pcm[-2:])

    def test_silent_french_inflection_cannot_hide_a_different_action(self):
        named = "J'aimerais que tu allumes la lampe du salon."
        plain = "J'aimerais que tu allumes la langue du salon."
        third = "J'aimerais que tu allume la lampe du salon."
        self.assertEqual(check(named, plain, third)['calls'], [('home.turn_on', 'salon')])
        self.assertFalse(check(named, plain, third.replace('allume', 'éteignes'))['calls'])

    def test_audio_without_numpy_is_left_intact(self):
        from src.ai.voice_signal import confirmation_audio
        pcm = bytes(32000)
        with patch.dict(sys.modules, numpy=None):
            self.assertIs(confirmation_audio(pcm, 'small', 'fr', 'Allume la télé du salon.'), pcm)
            self.assertIs(confirmation_audio(pcm, 'base', 'fr', 'Ferme les volets du salon.'), pcm)

    def test_benchmark_uses_the_same_three_worker_calls_and_no_room_in_the_last_prompt(self):
        from dev.stt_prompt_safety import compare
        row = dict(lang='fr', transcript='Allume la lampe du salon.', expected='execute',
                   skill='home.turn_on', target='salon')
        prompts = []
        answers = iter((row['transcript'], 'Allume la langue du salon.', row['transcript']))

        def decode(pcm, lang, prompt):
            prompts.append(prompt)
            return next(answers)

        scores = compare(row, bytes(32000), 'base', decode)
        self.assertTrue(scores['guarded']['correct'])
        self.assertEqual(len(prompts), 3)
        self.assertIn('salon', prompts[0])
        self.assertEqual(prompts[1], '')
        self.assertTrue(prompts[2])
        self.assertNotIn('salon', prompts[2])
        self.assertNotIn('bureau', prompts[2])
        self.assertEqual(scores['retry'], row['transcript'])
