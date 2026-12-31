"""SIMULATED tests for ambiguity across devices and turns."""
import unittest

from tests.voice.companion_bench import fixture
from tests.voice.test_companion_phrasing import say


def with_second_lamp():
    server = fixture()
    server.fabric_registry.devices['reading'] = dict(
        key='reading', label='Liseuse', aliases=['Reading lamp'], room='salon',
        category='light', voice_orders=True)
    return server


class UncertainTargets(unittest.TestCase):
    def test_plural_does_not_pick_one_of_two_lamps_in_the_same_room(self):
        for text, lang in (('allume les lampes du salon', 'fr'), ('éteins les lumières du salon', 'fr'),
                           ('turn the living room lights off', 'en'), ('switch on the living room lamps', 'en')):
            for path in ('text', 'voice', 'wake'):
                with self.subTest(text=text, path=path):
                    result = say(text, lang, path, with_second_lamp())
                    self.assertFalse(result['calls'])
                    self.assertEqual(result['actual'], 'clarify')

    def test_one_explicit_name_remains_available(self):
        for text, target in (('allume la liseuse', 'reading'), ('allume la lampe du salon', 'salon')):
            self.assertEqual(say(text, server=with_second_lamp())['calls'], [('home.turn_on', target)])

    def test_spelling_repair_cannot_override_a_real_name(self):
        for path in ('text', 'voice', 'wake'):
            server = with_second_lamp()
            server.fabric_registry.devices['reading']['aliases'].append('Lanpe du salon')
            result = say('allume la lanpe du salon', path=path, server=server)
            self.assertEqual(result['actual'], 'clarify')
            self.assertFalse(result['calls'])

    def test_fuzzy_target_does_not_become_a_confirmed_reference(self):
        for phrase in ('allume la lampe du salonn', 'allume la lampe du burean'):
            for reply in ('éteins-la', 'ferme-la', 'turn it off'):
                server = fixture()
                with self.subTest(phrase=phrase, reply=reply):
                    self.assertEqual(say(phrase, server=server)['actual'], 'clarify')
                    self.assertFalse(say(reply, server=server)['calls'])

    def test_shorter_room_is_not_permission_to_use_a_different_room(self):
        for phrase, lang in (('allume la lampe du salon', 'fr'), ('turn the living room light on', 'en')):
            server = fixture()
            server.fabric_registry.devices['salon'].update(room='salon nord', label='Lampadaire', aliases=[])
            with self.subTest(phrase=phrase):
                result = say(phrase, lang, server=server)
                self.assertFalse(result['calls'])
                self.assertEqual(result['actual'], 'clarify')

    def test_full_room_name_is_still_valid(self):
        server = fixture()
        server.fabric_registry.devices['salon'].update(room='salon nord', label='Lampadaire', aliases=[])
        self.assertEqual(say('allume la lampe du salon nord', server=server)['calls'],
                         [('home.turn_on', 'salon')])

    def test_room_shared_by_two_choices_is_not_a_selection(self):
        for phrase in ('salon', 'celle du salon', 'au salon'):
            with self.subTest(reply=phrase):
                server = with_second_lamp()
                self.assertEqual(say('allume les lampes du salon', server=server)['actual'], 'clarify')
                reply = say(phrase, server=server)
                self.assertFalse(reply['calls'])
                self.assertEqual(reply['actual'], 'clarify')
                self.assertEqual(say('la liseuse', server=server)['calls'], [('home.turn_on', 'reading')])

    def test_explicit_choice_after_plural_request(self):
        server = with_second_lamp()
        self.assertEqual(say('allume les lampes du salon', server=server)['actual'], 'clarify')
        self.assertEqual(say('la liseuse', server=server)['calls'], [('home.turn_on', 'reading')])
