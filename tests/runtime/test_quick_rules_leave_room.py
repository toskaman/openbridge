"""The fast name rules must not answer orders they only half understand."""
import unittest

from src.runtime import device_names as D

DEVICES = {
    'tv': {'key': 'tv', 'label': 'TV salon', 'category': 'tv'},
    'vac': {'key': 'vac', 'label': 'Aspirateur', 'category': 'vacuum', 'ha_entity': 'vacuum.robot'},
    'lamp': {'key': 'lamp', 'label': 'Lampe chevet', 'category': 'light', 'ha_entity': 'light.chevet'},
    'bar': {'key': 'bar', 'label': 'Barre de son', 'category': 'plug', 'ha_entity': 'switch.bar'},
    'blind': {'key': 'blind', 'label': 'Volet chambre', 'category': 'cover', 'ha_entity': 'cover.chambre'},
}


def ask(text, lang='fr'):
    return D.quick_intent(DEVICES, text, lang)


class SoundIsNotPower(unittest.TestCase):
    def test_muting_the_tv_does_not_turn_it_off(self):
        for text, lang in (('coupe le son de la télé', 'fr'), ('coupe le son de la TV salon', 'fr'),
                           ('coupe le volume de la télé', 'fr'), ('turn off the sound on the TV', 'en'),
                           ('turn off the volume on the tv', 'en')):
            with self.subTest(text=text):
                self.assertIsNone(ask(text, lang))

    def test_plain_power_orders_still_work(self):
        self.assertEqual(ask('éteins la télé')['skill_id'], 'tv_sleep')
        self.assertEqual(ask('allume la barre de son')['skill_id'], 'home.turn_on')


class VacuumOrdersReachTheModel(unittest.TestCase):
    def test_start_and_stop_are_not_refused(self):
        for text in ("lance l'aspirateur", "démarre l'aspirateur", "arrête l'aspirateur"):
            with self.subTest(text=text):
                self.assertIsNone(ask(text))


class SettingsReachTheModel(unittest.TestCase):
    def test_colour_and_half_way_are_settings_not_a_second_order(self):
        for text in ('allume la lampe chevet en rouge', 'ferme le volet chambre à moitié'):
            with self.subTest(text=text):
                self.assertIsNone(ask(text))

    def test_unknown_extra_words_still_ask(self):
        self.assertEqual(ask('allume la lampe chevet du voisin')['status'], 'needs_clarification')

    def test_negation_still_does_nothing(self):
        self.assertEqual(ask("ne coupe pas le son de la télé")['status'], 'unsupported')


if __name__ == '__main__':
    unittest.main()
