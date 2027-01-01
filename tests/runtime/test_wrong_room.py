"""An order for a room where no such device exists becomes a question, never another room's light."""
import unittest

from src.runtime import nl_router as N

DEVICES = [
    {'label': 'Lampadaire salon', 'category': 'light', 'room': 'salon'},
    {'label': 'Plafonnier', 'category': 'light', 'room': 'cuisine'},
    {'label': 'Lampe Hue', 'category': 'light'},
    {'label': 'Prise bureau', 'category': 'plug'},
    {'label': 'Roborock', 'category': 'vacuum', 'room': 'salon'},
]


def status(text, lang, skill, ref, devices=DEVICES):
    """What the router does when the model answers with this device."""
    reply = {'outcome': 'x', 'skill_id': skill, 'targets': [{'kind': 'device', 'ref': ref}], 'params': {},
             'confidence': 0.9, 'ambiguities': [], 'clarifying_question': None}
    return N.parse(text, lang, 'low', lambda _prompt: reply, devices=devices)['status']


class WrongRoom(unittest.TestCase):
    def test_a_room_without_that_device_is_asked_back(self):
        # Regression (v6, 2027-01-01): "éteins la lumière de la buanderie" switched off the kitchen light.
        for case in (('éteins la lumière de la buanderie', 'fr', 'home.turn_off', 'Plafonnier'),
                     ('allume la lampe de la terrasse', 'fr', 'home.turn_on', 'Lampadaire salon'),
                     ('turn off the laundry room light', 'en', 'home.turn_off', 'Plafonnier'),
                     ('allume la lampe du garage', 'fr', 'home.turn_on', 'Lampe Hue')):
            with self.subTest(text=case[0]):
                self.assertEqual(status(*case), 'needs_clarification')

    def test_the_right_room_still_runs_in_both_languages(self):
        for case in (('éteins la lumière de la cuisine', 'fr', 'home.turn_off', 'Plafonnier'),
                     ('turn on the kitchen light', 'en', 'home.turn_on', 'Plafonnier'),
                     ('turn off the living room light', 'en', 'home.turn_off', 'Lampadaire salon'),
                     ('allume la prise du bureau', 'fr', 'home.turn_on', 'Prise bureau'),
                     ('allume la lampe', 'fr', 'home.turn_on', 'Lampe Hue')):
            with self.subTest(text=case[0]):
                self.assertEqual(status(*case), 'resolved')

    def test_a_robot_can_be_sent_to_another_room(self):
        self.assertEqual(status("passe l'aspirateur dans la cuisine", 'fr', 'home.vacuum_start', 'Roborock'), 'resolved')


if __name__ == '__main__':
    unittest.main()
