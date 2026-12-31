"""SIMULATED explicit spoken targets and unsafe look-alikes."""
import unittest

from tests.voice.companion_bench import fixture
from tests.voice.test_companion_phrasing import say


class SpokenTargets(unittest.TestCase):
    def test_explicit_target_then_instruction(self):
        for phrase, lang, target, action in (
            ('La lumière du salon, éteins-la', 'fr', 'salon', 'turn_off'),
            ('La lampe du bureau, allume-la s’il te plaît', 'fr', 'bureau', 'turn_on'),
            ('La télé du salon, éteins-la maintenant', 'fr', 'tv', 'turn_off'),
            ('Les volets du salon, ouvre-les', 'fr', 'blinds', 'cover_open'),
            ('Les stores du salon, ferme-les', 'fr', 'blinds', 'cover_close'),
            ('The office light, switch it off please', 'en', 'bureau', 'turn_off'),
            ('The living room TV, turn it on', 'en', 'tv', 'turn_on'),
            ('The living room blinds, lower them', 'en', 'blinds', 'cover_close'),
        ):
            for path in ('voice', 'wake', 'text'):
                with self.subTest(path=path, phrase=phrase):
                    self.assertEqual(say(phrase, lang, path)['calls'], [('home.' + action, target)])
                    if path != 'text':
                        self.assertFalse(say(phrase, lang, path, fixture(False))['calls'])

    def test_qualifiers_and_pronouns_must_agree(self):
        for phrase, lang in (
            ('La lampe du salon, ne l’allume pas', 'fr'),
            ('La lampe du salon, éteins-les', 'fr'),
            ('La lampe du salon, éteins-la demain', 'fr'),
            ('La lumière du bureau, allume-la et ferme les volets', 'fr'),
            ('La lampe du bureau 2, allume-la', 'fr'),
            ('La lampe du burean, allume-la', 'fr'),
            ('La lampe de la chambre, allume-la', 'fr'),
            ('Les volets du salon, ferme-la', 'fr'),
            ('Les volets du salon, ferme-les à 30 %', 'fr'),
            ('Le portail du salon, ouvre-le', 'fr'),
            ('La télé du salon, je viens de l’éteindre', 'fr'),
            ('The office light, switch them on', 'en'),
            ('The office light, turn it on or off', 'en'),
            ('The bedroom lamp, switch it off', 'en'),
            ('The office light, do not switch it off', 'en'),
            ('The office light, switch it on if needed', 'en'),
            ('The office light, did you turn it on?', 'en'),
            ('The office light, turn it on in five minutes', 'en'),
        ):
            for setup in ('', 'allume la lampe'):
                with self.subTest(phrase=phrase, setup=setup):
                    server = fixture()
                    if setup:
                        say(setup, server=server)
                    self.assertFalse(say(phrase, lang, server=server)['calls'])

    def test_explicit_target_overrides_previous_turn(self):
        for phrase, target, action in (
            ('La lampe du salon, éteins-la', 'salon', 'turn_off'),
            ('Les volets du salon, baisse-les', 'blinds', 'cover_close'),
            ('La télé du salon, allume-la', 'tv', 'turn_on'),
        ):
            server = fixture()
            self.assertEqual(say('allume la lampe du bureau', server=server)['calls'], [('home.turn_on', 'bureau')])
            self.assertEqual(say(phrase, server=server)['calls'], [('home.' + action, target)])
