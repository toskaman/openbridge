"""Check complete utterances, simulated dispatch and the voice permission gate."""
import unittest

from tests.voice.companion_bench import fixture, replay
from tests.voice.room_orders import room_cases
from tests.voice.test_companion_phrasing import say


class RoomRequests(unittest.TestCase):
    def check_language(self, lang):
        for row in room_cases(lang):
            for path in ('voice', 'wake', 'text'):
                with self.subTest(case=row['id'], path=path):
                    case = dict(row, path=path)
                    result = replay(case)
                    self.assertTrue(result['correct'], result)
                    if path != 'text':
                        self.assertFalse(replay(case, enabled=False)['calls'])

    def test_fr(self):
        self.check_language('fr')

    def test_en(self):
        self.check_language('en')

    def test_heard_hesitations(self):
        for text, lang, action, device in (
                ('Allume, e, allume la télé du salon.', 'fr', 'turn_on', 'tv'),
                ('Allume, allume, la télée du salon.', 'fr', 'turn_on', 'tv'),
                ('Ouvre E, ouvre les volets du salon.', 'fr', 'cover_open', 'blinds'),
                ('Switch off a switch off the office light', 'en', 'turn_off', 'bureau')):
            with self.subTest(text=text):
                self.assertEqual(say(text, lang)['calls'], [('home.' + action, device)])
                self.assertFalse(say(text, lang, server=fixture(False))['calls'])

    def test_keep_literal_alias(self):
        for text, lang, alias in (
                ('Allume e allume la télé du salon', 'fr', 'E'),
                ('Allume, allume, la télée du salon', 'fr', 'Télée'),
                ('Switch off a switch off the office light', 'en', 'A switch'),
                ('Peux-tu mettre la télé du salon en route ?', 'fr', 'En route'),
                ('Turn the light on in the office', 'en', 'Light on'),
                ('Turn the lamp off in the office', 'en', 'Off in the office'),
                ('Turn the TV back on in the living room', 'en', 'Back')):
            server = fixture()
            server.fabric_registry.devices['blinds']['aliases'].append(alias)
            with self.subTest(alias=alias):
                self.assertFalse(say(text, lang, server=server)['calls'])

    def test_repeated_subject_requires_a_complete_request(self):
        for phrase in ('Vous pouvez vous mettre en marche la lampe du salon ?',
                       'Vous pourriez-vous mettre la lampe du salon en route ?'):
            self.assertEqual(say(phrase)['calls'], [('home.turn_on', 'salon')])
        for phrase in ('Vous pouvez vous mettre en marche le PC du bureau ?',
                       'Vous pouvez vous mettre en marche la lampe du salon demain ?',
                       'Vous pouvez vous mettre en marche la langue du salon ?'):
            self.assertFalse(say(phrase)['calls'])

    def test_uncertain_state_request_asks_for_repetition(self):
        for text in ('Mais en route la lumière du bureau', "Mais à l'arrêt la lampe du salon",
                     'Tu peux mettre la lumière du bureau en arche', 'Mets à l’arrêt la langue du salon',
                     'Vous pouvez vous mettre en marche la langue du salon ?',
                     'Tu peux maître la lumière du bureau en marche', 'Mais la telle est du salon en route'):
            with self.subTest(text=text):
                self.assertEqual(say(text)['actual'], 'clarify')

    def test_uncertain_transcript_requires_a_fresh_order(self):
        for text, lang, hint, reply, retry in (
                ('Mais en route la lumière du bureau', 'fr', 'allume', 'oui', 'Allume la lampe du bureau'),
                ('Could you turn the light on any office?', 'en', 'room name', 'yes', 'Turn on the office lamp')):
            for path in ('wake', 'voice', 'text'):
                with self.subTest(lang=lang, path=path):
                    server = fixture()
                    result = say(text, lang, path, server)
                    self.assertEqual(result['actual'], 'clarify')
                    self.assertIn(hint, result['message'])
                    self.assertFalse(say(reply, lang, path, server)['calls'])
                    self.assertEqual(say(retry, lang, path, server)['calls'], [('home.turn_on', 'bureau')])

    def test_ambiguous_or_incomplete(self):
        for lang, phrases in (
            ('fr', ("Mais la lampe du salon à l'arrêt", 'État la lumière du bureau',
                    'Peut-il mettre la télé du salon en route ?', 'Mettre en route la lampe du salon',
                    'Peux-tu mettre en route le PC du bureau ?', 'Ouvre un ouvre les volets du salon',
                    'Allume E éteins la télé du salon', 'Allume E allume la télé du salon demain',
                    'Peux-tu mettre en marche la lampe du salon ou du bureau ?',
                    'Peux-tu mettre en marche la lampe du bureau deux ?')),
            ('en', ('Switch off a switch on the office light', 'Switch off a switch off the office PC',
                    'Turn the lamp on in the office later', 'Turn the light on in the living room or office',
                    'Turn the office light on in the living room', 'Turn the lamp on in the office two',
                    'Turn the light on any office', 'Turn the lights on in the office', 'Shut the TV on in the living room',
                    'Turn the lamp on in the office if it gets dark', 'Switch the light off in the garage'))):
            for text in phrases:
                with self.subTest(text=text):
                    self.assertFalse(say(text, lang)['calls'])
