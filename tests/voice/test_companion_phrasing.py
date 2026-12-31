"""New SIMULATED companion scenarios, separate from the independent evaluation."""
import unittest

from tests.voice.companion_bench import fixture, replay


def say(text, lang='fr', path='voice', server=None):
    row = dict(transcript=text, lang=lang, path=path, expected='ignore')
    return replay(row, server=server)


class ClarificationTests(unittest.TestCase):
    def test_typed_room_cannot_upgrade_a_spoken_request(self):
        for path in ('wake', 'voice'):
            server = fixture(enabled=False)
            self.assertEqual(say('allume la lampe', path=path, server=server)['actual'], 'clarify')
            self.assertFalse(say('bureau', path='text', server=server)['calls'])
            self.assertEqual(say('allume la lampe du bureau', path='text', server=server)['calls'],
                             [('home.turn_on', 'bureau')])

    def test_a_new_action_must_not_select_an_old_target(self):
        for path in ('voice', 'wake', 'text'):
            server = fixture()
            self.assertEqual(say('éteins la lampe', path=path, server=server)['actual'], 'clarify')
            self.assertEqual(say('allume la télé du salon', path=path, server=server)['calls'],
                             [('home.turn_on', 'tv')])

    def test_unrelated_or_uncertain_reply_is_never_a_selection(self):
        for text in ('salon demain', 'je parlais du bureau', 'salom', 'au salon ou au bureau',
                     'finalement non', 'ne choisis pas le bureau', 'le bureau dans deux heures'):
            server = fixture()
            self.assertEqual(say('éteins la lampe', server=server)['actual'], 'clarify')
            with self.subTest(reply=text):
                self.assertFalse(say(text, server=server)['calls'])

    def test_cancellation_retires_the_pending_selection(self):
        server = fixture()
        self.assertEqual(say('allume la lampe', server=server)['actual'], 'clarify')
        self.assertFalse(say('non, annule', server=server)['calls'])
        self.assertFalse(say('bureau', server=server)['calls'])

    def test_explicit_voice_reply_stays_available(self):
        server = fixture()
        self.assertEqual(say('allume la lampe', server=server)['actual'], 'clarify')
        self.assertEqual(say('celle du salon', server=server)['calls'], [('home.turn_on', 'salon')])


class PhrasingTests(unittest.TestCase):
    def test_direct_orders(self):
        for text, lang, action, target in (
            ('Dans le salon, éteins la lumière', 'fr', 'turn_off', 'salon'),
            ('Au bureau, allume la lampe', 'fr', 'turn_on', 'bureau'),
            ('Dans le salon, ferme les volets', 'fr', 'cover_close', 'blinds'),
            ('Pourriez-vous, s’il vous plaît, ouvrir les volets du salon ?', 'fr', 'cover_open', 'blinds'),
            ('Est-ce que tu peux éteindre la télé du salon ?', 'fr', 'turn_off', 'tv'),
            ('Tu pourrais allumer la lampe du bureau ?', 'fr', 'turn_on', 'bureau'),
            ('Turn the office light on, please', 'en', 'turn_on', 'bureau'),
            ('Would you switch the living room TV off?', 'en', 'turn_off', 'tv'),
            ('In the office, switch on the lamp', 'en', 'turn_on', 'bureau'),
            ('Could you please turn the living room lamp off?', 'en', 'turn_off', 'salon'),
        ):
            for path in ('voice', 'text', 'wake'):
                with self.subTest(text=text, path=path):
                    self.assertEqual(say(text, lang, path)['calls'], [('home.' + action, target)])

    def test_no_relaxation_for_unsafe_sentences(self):
        for text, lang in (
            ('Dans le bureau, allume la lampe du salon', 'fr'),
            ('Au bureau, ne touche pas à la lampe', 'fr'),
            ('Dans le salon, allume la lampe demain', 'fr'),
            ('Dans le salon, ouvre la porte', 'fr'),
            ('Est-ce que tu peux me dire comment ouvrir la porte ?', 'fr'),
            ('Tu pourrais ne pas éteindre la lampe du bureau ?', 'fr'),
            ('Would you turn the office lamp on and the TV off?', 'en'),
            ('Please turn the living room lamp off later', 'en'),
            ('In the office, switch off the living room lamp', 'en'),
            ('In the kitchen, turn on the lamp', 'en'),
            ('I heard you turn the office lamp on', 'en'),
            ('Turn the office lamp on or off', 'en'),
            ('Turn the office lamp on at eight', 'en'),
            ('Could you tell me how to turn the office light off?', 'en'),
        ):
            with self.subTest(text=text):
                self.assertFalse(say(text, lang)['calls'])
