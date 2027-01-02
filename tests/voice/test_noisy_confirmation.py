"""Offline checks for noisy requests. No real device or microphone."""
import importlib.util
import unittest

from tests.voice.companion_bench import fixture
from tests.voice.test_room_free_confirmation import check


class NoisyConfirmation(unittest.TestCase):
    def test_explicit_state_request_and_light_wish(self):
        for named, plain, skill, target in (
            ("Est-ce que tu peux me mettre la télée du salon à l'arrêt ?",
             "Est-ce que tu peux me mettre la télé du salon à l'arrêt ?", 'turn_off', 'tv'),
            ("J'aimerais que tu rallume la lampe du salon.",
             "J'aimerais que tu rallume la lampe du salon.", 'turn_on', 'salon'),
        ):
            with self.subTest(named=named):
                self.assertEqual(check(named, plain, '')['calls'], [('home.' + skill, target)])
                self.assertFalse(check(named, plain, '', server=fixture(False))['calls'])
                self.assertFalse(check(named, plain.replace('salon', 'bureau'), '')['calls'])
                for tail in (' demain', ' non', ' à moitié', ' et la télé', ' si je pars'):
                    self.assertFalse(check(named + tail, plain + tail, '')['calls'])

    def test_no_literal_alias_or_indirect_wish(self):
        phrase = "Est-ce que tu peux me mettre la télée du salon à l'arrêt ?"
        server = fixture()
        server.fabric_registry.devices['bureau']['aliases'].append('Télée')
        self.assertFalse(check(phrase, phrase, '', server=server)['calls'])
        for text in ("J'aimerais que tu rallumes le PC du bureau", "Il rallume la lampe du salon",
                     "J'aimerais que tu ne rallumes pas la lampe du salon",
                     "J'aimerais que tu rallumes la lampe du salon puis éteins la télé"):
            self.assertFalse(check(text, text, '')['calls'])

    def test_unprompted_order_needs_a_complete_room_free_repeat(self):
        for lang, named, plain, skill, target, alias in (
            ('fr', 'Est-ce que tu peux me mettre la télé du salon à la ré ?',
             "Est-ce que tu peux me mettre la télé du salon à l'arrêt ?", 'turn_off', 'tv', 'Ré'),
            ('fr', 'Petit mettre la lumière du bureau en marche.',
             'Peut-tu mettre la lumière du bureau en marche ?', 'turn_on', 'bureau', 'Petit'),
            ('fr', 'Beutu bien allumé la lumière du bureau.',
             'Veux-tu bien allumer la lumière du bureau ?', 'turn_on', 'bureau', 'Beutu'),
            ('fr', 'Est-ce que vous pourriez mouvrir les volets du salon ?',
             "Est-ce que vous pourriez m'ouvrir les volets du salon ?", 'cover_open', 'blinds', 'Mouvrir'),
            ('fr', "Veux-tu bien allumer l'alumnière du bureau ?",
             'Veux-tu bien allumer la lumière du bureau ?', 'turn_on', 'bureau', 'Alumnière'),
            ('fr', 'Vétue bien allumée la lumière du bureau.',
             'Veux-tu bien allumer la lumière du bureau ?', 'turn_on', 'bureau', 'Vétue'),
            ('fr', 'Allume, eux, la télé du salon.',
             'Allume, eux, allume la télé du salon.', 'turn_on', 'tv', 'Eux'),
            ('en', 'Turn on the living room TV on, please.',
             'Turn the living room TV on please.', 'turn_on', 'tv', 'TV on'),
            ('en', 'Please turn the live on in the office.',
             'Please turn the light on in the office.', 'turn_on', 'bureau', 'Live'),
        ):
            with self.subTest(named=named):
                self.assertEqual(check(named, plain, plain, lang=lang)['calls'], [('home.' + skill, target)])
                self.assertFalse(check(named, plain, plain, lang=lang, server=fixture(False))['calls'])
                server = fixture()
                server.fabric_registry.devices['salon']['aliases'].append(alias)
                self.assertFalse(check(named, plain, plain, lang=lang, server=server)['calls'])
                for bad in ('', named, plain + ' wait', plain + ' demain', plain + ' 2',
                            'Éteins la télé du salon', 'Turn off the light in the office'):
                    self.assertFalse(check(named, bad, plain, lang=lang)['calls'])
                    self.assertFalse(check(named, plain, bad, lang=lang)['calls'])
                for tail in (' non', ' not', ' et la lampe', ' later', ' 2', ' à 30 %'):
                    self.assertFalse(check(named + tail, plain, plain, lang=lang)['calls'])

    def test_partial_or_opposite_particle_never_confirms(self):
        for named in ('Turn off the living room TV on, please.', 'Turn on the living room TV off, please.',
                      'Turn on the living room TV on Monday.', 'Turn on the living room TV on the left.',
                      'Turn on the living room TV on, wait.', 'Turn on the living room TV on, please, cancel.',
                      'Turn the light on any office.', 'Please turn the live on in the office later.'):
            plain = 'Turn the living room TV on please.'
            self.assertFalse(check(named, plain, plain, lang='en')['calls'])
        for text in ('Ouvre un, ouvre les volets du salon.', 'Mais en route la lumière du bureau.',
                     'Pour étudier mettre en route la télé du salon.', 'Éteins le, éteins la télé du salon.'):
            self.assertFalse(check(text, text, text)['calls'])

    @unittest.skipUnless(importlib.util.find_spec('numpy'), 'Optional local speech backend needs NumPy')
    def test_shorter_verification_keeps_final_sample_and_only_targets_base(self):
        from src.ai.voice_signal import confirmation_audio
        audio = bytes(31998) + b'\x11\x55'
        for text in ('Est-ce que vous pourriez mouvrir les volets du salon ?',
                     'Vétue bien allumée la lumière du bureau.'):
            other = confirmation_audio(audio, 'base', 'fr', text)
            self.assertLess(len(other), len(audio))
            self.assertGreater(len(other), .9 * len(audio))
            self.assertEqual(other[-2:], audio[-2:])
            self.assertIs(confirmation_audio(audio, 'small', 'fr', text), audio)
            self.assertIs(confirmation_audio(audio, 'base', 'en', text), audio)

    def test_new_room_without_home_examples_or_extra_retries(self):
        from dev.stt_prompt_safety import compare
        from tests.voice.companion_bench import replay
        for lang, named, plain, skill in (
            ('fr', 'Petit mettre la lampe de la cuisine en marche.',
             'Peut-tu mettre la lampe de la cuisine en marche ?', 'turn_on'),
            ('en', 'Turn off the kitchen lamp off please.', 'Turn the kitchen lamp off please.', 'turn_off'),
        ):
            server = fixture()
            server.fabric_registry.devices['bureau'].update(
                label='Lampe de la cuisine', room='cuisine', aliases=['Kitchen lamp'])
            row = dict(lang=lang, path='voice', transcript=plain, expected='execute',
                       skill='home.' + skill, target='bureau')
            self.assertTrue(replay(row, server=server, readings=(named, plain, plain))['correct'])
            moved = plain.replace('cuisine', 'chambre').replace('kitchen', 'bedroom')
            for readings in ((named, moved, plain), (named, plain, moved), (named, moved, moved)):
                self.assertFalse(replay(row, server=server, readings=readings)['calls'])

        readings = iter(('Please turn the live on in the office.', 'Please turn the light on in the office.',
                         'Please turn the light on in the office.'))
        prompts = []

        def decode(pcm, lang, prompt):
            prompts.append(prompt)
            return next(readings)

        row = dict(lang='en', transcript='Please turn the light on in the office.', expected='execute',
                   skill='home.turn_on', target='bureau')
        result = compare(row, bytes(32000), 'base', decode)
        self.assertTrue(result['guarded']['correct'])
        self.assertEqual(len(prompts), 3)
        self.assertIn('office', prompts[0].lower())
        self.assertEqual(prompts[1], '')
        self.assertTrue(prompts[2])
        self.assertNotIn('office', prompts[2].lower())
        self.assertNotIn('living room', prompts[2].lower())

    def test_repeated_misrecognition_does_not_reach_a_fallback_parser(self):
        for lang, text in (
            ('fr', "J'aimerais que tu rallumes la lampe du salon et la télévision."),
            ('fr', "J'aimerais que tu rallumes la lampe du salon dans cinq minutes."),
            ('fr', 'Faire les volets du salon dans 5 minutes.'),
            ('fr', 'Vétue bien allumée la lumière du bureau.'),
            ('fr', 'Mais la lumière du salon à la rue.'),
            ('fr', 'Mais la télé du salon remarche.'),
            ('fr', 'Pour étudier mettre en route la télé du salon.'),
            ('fr', "J'aimerais que tu values la lampe du salon et celle du bureau."),
            ('fr', 'Est-ce que vous pourriez mourir les volets du salon ?'),
            ('en', 'Please turn the live on in the office.'),
        ):
            with self.subTest(text=text):
                self.assertEqual(check(text, text, '', lang=lang)['actual'], 'clarify')
        access = "Peux-tu démérouiller la porte d'entrée ?"
        self.assertEqual(check(access, access, '')['actual'], 'refuse')
