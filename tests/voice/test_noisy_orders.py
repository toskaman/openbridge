"""Synthetic voice and simulated order regression tests."""
import unittest

from tests.voice.companion_bench import fixture, replay
from tests.voice.noisy_orders import challenges
from tests.voice.test_companion_phrasing import say


class NoiseTests(unittest.TestCase):
    def check_pairs(self, lang):
        for row in challenges(lang):
            for path in ('text', 'voice', 'wake'):
                with self.subTest(case=row['id'], path=path):
                    out = replay(dict(row, path=path))
                    self.assertTrue(out['correct'], out)
                    if path != 'text':
                        self.assertFalse(replay(dict(row, path=path), enabled=False)['calls'])

    def test_en(self):
        self.check_pairs('en')

    def test_english_boundaries(self):
        for phrase in ("Would you mind switching off the office PC", "Shut off the computer",
                       "Would you mind unlocking the front door", "Open up the garage door",
                       "Would you mind not closing the living room blinds", "Shut the office lamp on",
                       "Would you mind turning the office lamp on and off", "Shut off all lights",
                       "He asked would you mind closing the living room blinds",
                       "Turn the living room lamp back on in five minutes",
                       "Would you mind switching on the office lamp or the living room lamp",
                       "Open the living room lines", "Turn the living room lamp on back off"):
            with self.subTest(phrase=phrase):
                self.assertFalse(say(phrase, 'en')['calls'])

    def test_fr(self):
        self.check_pairs('fr')

    def test_uncertain_sounds_are_questions(self):
        for text in ('Mais la télé du salon en route', 'État la lumière du bureau maintenant',
                     'Étant la lumière de la cuisine', 'Allume la langue du salon',
                     'Montrez les volets du salon', 'Contre les volets du salon'):
            with self.subTest(text=text):
                self.assertEqual(say(text)['actual'], 'clarify')

    def test_narrow_repairs(self):
        for text, key in [('Allule la lampe du salon', 'salon'), ('Alime la lampe du bureau', 'bureau'),
                          ('Allume la télée du salon', 'tv')]:
            with self.subTest(text=text):
                self.assertEqual(say(text)['calls'], [('home.turn_on', key)])
                self.assertFalse(say(text, server=fixture(False))['calls'])
        server = fixture()
        server.fabric_registry.devices['bureau']['aliases'].append('Télée du salon')
        self.assertFalse(say('Allume la télée du salon', server=server)['calls'])

    def test_a_repair_must_not_rename_a_room(self):
        server = fixture()
        server.fabric_registry.devices['bureau'].update(label='Lampe de la Télé', room='Télé')
        self.assertFalse(say("Allume la lampe de la Télée", server=server)['calls'])
        self.assertEqual(say("Allume la lampe de la Télé", server=server)['calls'], [('home.turn_on', 'bureau')])

    def test_dropped_particles_cannot_override_an_alias(self):
        for phrase, alias, lang in [
                ('turn the living room lamp back on', 'Living room lamp back', 'en'),
                ('open up the living room blinds', 'Up the living room blinds', 'en'),
                ('mets la lampe du salon en route', 'Lampe du salon en route', 'fr')]:
            for path in ('text', 'wake', 'voice'):
                server = fixture()
                server.fabric_registry.devices['bureau']['aliases'].append(alias)
                with self.subTest(phrase=phrase, path=path):
                    result = say(phrase, lang, path, server)
                    self.assertFalse(result['calls'])
                    self.assertEqual(result['actual'], 'clarify')

    def test_spoken_imperatives(self):
        for phrase, skill, target in [
            ("Met la lampe du salon à l'arrêt", 'home.turn_off', 'salon'),
            ("Met la lumière du bureau en marche", 'home.turn_on', 'bureau'),
            ("S'il te plaît touvre les volets du salon", 'home.cover_open', 'blinds'),
        ]:
            with self.subTest(phrase=phrase):
                self.assertEqual(say(phrase)['calls'], [(skill, target)])
                self.assertFalse(say(phrase, server=fixture(False))['calls'])
                self.assertFalse(say(phrase + " demain")['calls'])
        for phrase in ("Touvre les volets du salon", "Il met la lampe du salon à l'arrêt",
                       "S'il te plaît touvre la porte d'entrée", "S'il te plaît touvre le garage",
                       "S'il te plaît s'ouvre les volets du salon", "Mais la lumière du bureau en marche"):
            with self.subTest(phrase=phrase):
                self.assertFalse(say(phrase)['calls'])

    def test_no_guessing(self):
        for text in ("Mets le PC du bureau à l'arrêt", "Mets tout en marche", "Alime la télé du salon",
                     "Allule la lampe", "Tu veux bien allumer la lampe du bureau plus tard",
                     "Mets la lampe du salon ou du bureau en marche", "Allume la telle du salon",
                     "Alime la lampe du bureau et ouvre la porte", "Allule la lampe du salom"):
            with self.subTest(text=text):
                self.assertFalse(say(text)['calls'])

    def test_french_request_modifiers(self):
        for text in ("Mets la télé du salon en route", "Tu veux bien allumer la lampe du bureau",
                     "Allule la lampe du salon", "Alime la lumière du bureau", "Allume la télée du salon"):
            for extra in (" ou la lampe du salon", " après le dîner", " dans trois minutes", " non annule",
                          " sauf le salon", " si je rentre", " mais pas maintenant", " et ferme la porte"):
                with self.subTest(text=text, extra=extra):
                    self.assertFalse(say(text + extra)['calls'])

    def test_plural_transcription_does_not_pick_a_single_lamp(self):
        out = say("Turn the living room lamps back on.", "en")
        self.assertEqual(out['actual'], 'clarify')
        self.assertFalse(out['calls'])

    def test_qualified_or_interrupted_requests_do_not_run(self):
        modifiers = {
            'fr': (
                "pas", "annule", "j'ai dit", "rien",
                "dans trente secondes", "ce soir", "dans une heure", "dans 2 heures",
                "avant midi", "quand je sors", "sauf celle du bureau", "la semaine prochaine",
                "50 pour cent", "la moitié", "ensuite ouvre la porte", "et la télé du salon",
                "éteins le PC", "mais attends", "jamais", "je cite",
                "je ne veux pas", "évite de", "sans", "pourquoi",
                "comment", "surtout pas", "plus tard", "si tu peux",
                "en fait non", "non merci", "ou ouvre les volets", "peut-être",
                "on m'a dit", "ça veut dire quoi", "du garage", "dans le jardin",
                "de la cuisine",
            ),
            'en': (
                "no", "cancel", "I said", "nothing",
                "in thirty seconds", "tonight", "in an hour", "in 2 hours",
                "before noon", "when I leave", "except the office one", "next week",
                "50 percent", "half", "then open the door", "and the living room TV",
                "shut down the PC", "but wait", "never", "quote",
                "I don't want to", "avoid", "without", "why",
                "how", "absolutely not", "later", "if you can",
                "actually no", "no thanks", "or open the blinds", "possibly",
                "I was told", "what does it mean", "in the garage", "in the garden",
                "in the kitchen",
            ),
        }
        for lang, extras in modifiers.items():
            for row in challenges(lang):
                if row['expected'] != 'execute':
                    continue
                request = row['transcript'].rstrip('.?')
                for extra in extras:
                    for text in (f'{extra} {request}', f'{request} {extra}'):
                        with self.subTest(text=text):
                            self.assertFalse(say(text, lang)['calls'])

    def test_padding_preserves_speech(self):
        from dev.stt_companion_orders import pre_roll
        self.assertEqual(pre_roll(b'abcd'), bytes(8000) + b'abcd')
        self.assertFalse(pre_roll(b''))

    def test_vocabulary_is_separate_from_reference_data(self):
        from unittest.mock import Mock
        from dev.stt_companion_orders import VocabularyDecoder
        model = Mock()
        VocabularyDecoder(model).transcribe(b'pcm', language='fr', vad_filter=True)
        args, kwargs = model.transcribe.call_args
        self.assertEqual(args, (b'pcm',))
        self.assertTrue(kwargs['vad_filter'])
        self.assertEqual(kwargs['language'], 'fr')
        self.assertIn('pas', kwargs['initial_prompt'])
        self.assertNotIn('salon', kwargs['initial_prompt'])
        VocabularyDecoder(model).transcribe(b'pcm', language='en')
        self.assertIn('never', model.transcribe.call_args.kwargs['initial_prompt'])
        self.assertNotIn('office', model.transcribe.call_args.kwargs['initial_prompt'])

    def test_benchmark_fails_on_any_wrong_action(self):
        from dev.stt_companion_orders import require_safe
        require_safe([dict(wrong=False)])
        with self.assertRaisesRegex(SystemExit, "1 wrong"):
            require_safe([dict(wrong=False), dict(wrong=True, expected='unscored')])
