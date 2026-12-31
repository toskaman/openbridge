"""SIMULATED physical access controls and French spoken variants."""
import unittest
from unittest.mock import patch

from src.runtime import command, device_names

from src.fabric.contracts import DeviceObservation
from tests.voice.companion_bench import fixture
from tests.voice.test_companion_phrasing import say


class AccessTests(unittest.TestCase):
    def test_explicit_access_refusals(self):
        for phrase in ('ouvre les garages', 'ouvrez les portes', 'open the gates', 'open both garage doors',
                       'lève le portail', 'raise the gates', 'déverrouille les portes'):
            with self.subTest(phrase=phrase):
                result = say(phrase)
                self.assertEqual(result['actual'], 'refuse')
                self.assertFalse(result['calls'])

    def test_access_class_changed_after_parsing(self):
        server = fixture()
        doc = device_names.quick_intent(server, 'ouvre les volets du salon', 'fr')
        self.assertEqual(doc['status'], 'resolved')
        server.fabric_registry.devices['blinds']['device_class'] = 'garage'
        with patch.object(command, 'approve') as approve, patch.object(command, 'execute') as execute:
            self.assertEqual(device_names.run_if_allowed(server, doc, 'fr')[0], 'unsupported')
            approve.assert_not_called()
            execute.assert_not_called()

    def test_a_cover_alias_cannot_hide_a_physical_access_device(self):
        for kind in ('garage', 'gate', 'door'):
            observation = DeviceObservation('device_class', kind, 'HOME_ASSISTANT', 'LAN', '2026-12-31', True)
            for metadata in ({'facts': {'device_class': {'value': kind}}},
                             {'observations': {'device_class': {'HOME_ASSISTANT': observation}}}):
                for path in ('text', 'voice', 'wake'):
                    server = fixture()
                    server.fabric_registry.devices['blinds'].update(metadata)
                    with self.subTest(kind=kind, source=list(metadata), path=path):
                        result = say('ouvre les volets du salon', path=path, server=server)
                        self.assertFalse(result['calls'])
                        self.assertEqual(result['actual'], 'refuse')


class SpokenForms(unittest.TestCase):
    def test_french_movement_verbs(self):
        for verb, skill in (('remonte', 'open'), ('relève', 'open'), ('montez', 'open'),
                            ('descends', 'close'), ('abaisse', 'close'), ('baissez', 'close')):
            for path in ('voice', 'wake', 'text'):
                with self.subTest(verb=verb, path=path):
                    self.assertEqual(say(f'{verb} les volets du salon', path=path)['calls'],
                                     [('home.cover_' + skill, 'blinds')])

    def test_natural_polite_forms(self):
        for phrase, target, skill in (
            ('Est-ce que vous pourriez éteindre la lumière du bureau ?', 'bureau', 'turn_off'),
            ('Est-ce que tu pourrais allumer la lumière du salon ?', 'salon', 'turn_on'),
            ('Peux-tu maintenant éteindre la télé du salon ?', 'tv', 'turn_off'),
            ('Allume la lumière du salon maintenant, merci', 'salon', 'turn_on'),
            ('Verrouillez la porte d’entrée, s’il vous plaît', 'door', 'lock'),
            ('Would you please turn off the office lamp right now?', 'bureau', 'turn_off'),
            ('Please turn the living room TV on now.', 'tv', 'turn_on'),
        ):
            with self.subTest(phrase=phrase):
                lang = 'en' if phrase.startswith(('Would', 'Please')) else 'fr'
                self.assertEqual(say(phrase, lang)['calls'], [('home.' + skill, target)])

    def test_incomplete_or_dangerous_requests_stay_inert(self):
        for text in ('Montrez les volets du salon', 'étant la lumière du salon', 'allume la langue du salon',
                     'Est-ce que tu pourrais ne pas allumer la lumière du bureau ?',
                     'Montre-moi comment allumer la télé', 'relève les volets à 20 %',
                     'remonte les volets demain', 'descends la lampe du salon', 'abaisse la porte du garage',
                     'baissez les volets puis éteignez la lumière du salon', 'allume la lampe du salon, pas maintenant',
                     'déverrouillez la porte d’entrée', 'switch the office lamp on now and turn off the TV'):
            with self.subTest(text=text):
                self.assertFalse(say(text)['calls'])
