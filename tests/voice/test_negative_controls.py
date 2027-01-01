"""Only simulated commands reach the companion parser."""
import unittest

from tests.voice.companion_bench import replay
from tests.voice.negative_controls import controls
from tests.voice.test_companion_phrasing import fixture, say


class NegativeControls(unittest.TestCase):
    def test_french_hesitation_needs_matching_verbs_and_one_target(self):
        for phrase, action, key in (
            ('Ouvre eux, ouvre les volets du salon', 'cover_open', 'blinds'),
            ('Ouvres eux ouvre les volets du salon', 'cover_open', 'blinds'),
            ('Allume, eux, allume la télé du salon', 'turn_on', 'tv')):
            for path in ('voice', 'wake'):
                with self.subTest(path=path, phrase=phrase):
                    self.assertEqual(say(phrase, path=path)['calls'], [('home.' + action, key)])
                    self.assertFalse(say(phrase, path=path, server=fixture(False))['calls'])
                    server = fixture()
                    server.fabric_registry.devices['bureau']['aliases'].append('Eux')
                    self.assertFalse(say(phrase, path=path, server=server)['calls'])
        for phrase in ('Ouvre eux ferme les volets du salon', 'Ouvre deux ouvre les volets du salon',
                       'Ouvre un ouvre les volets du salon', 'Allume eux allume le PC du bureau',
                       'Allume eux allume la télé du salon plus tard', 'Ouvre eux ouvre la porte du garage'):
            self.assertFalse(say(phrase)['calls'])

    def test_any_room_needs_a_full_retry(self):
        for phrase in ('Could you turn the light on any office?', 'Turn on the light in any office.',
                       'Switch on any light in the office.'):
            for path in ('text', 'voice', 'wake'):
                server = fixture()
                with self.subTest(path=path, phrase=phrase):
                    question = say(phrase, 'en', path, server)
                    self.assertEqual(question['actual'], 'clarify')
                    self.assertIn('action first', question['message'])
                    for answer in ('yes', 'office'):
                        self.assertFalse(say(answer, 'en', path, server)['calls'])
                    self.assertEqual(say('Turn on the office light.', 'en', path, server)['calls'],
                                     [('home.turn_on', 'bureau')])

    def test_offline_vocabulary_preserves_disagreement_and_qualifiers(self):
        from dev.stt_order_safety import select_transcript
        raw = 'Mets à l’arrêt la langue du salon.'
        alt = 'Mets à l’arrêt la lampe du salon.'
        self.assertEqual(select_transcript(raw, alt, alt, 'fr'), alt)
        for text in (raw, 'Ne mets pas à l’arrêt la lampe du salon', 'Mets à l’arrêt la lampe du bureau',
                     'Mets en marche la lampe du salon', 'Mets à l’arrêt la lampe du salon deux'):
            self.assertEqual(select_transcript(raw, alt, text, 'fr'), raw)
        for text in ('Ne mets pas à l’arrêt la langue du salon', raw + ' Demain.', raw + ' Deux.',
                     'Mais à l’arrêt la lampe du salon', 'Ouvre un ouvre les volets du salon'):
            self.assertEqual(select_transcript(text, alt, alt, 'fr'), text)
        for tail in (' demain', ' non', ' et la télé'):
            self.assertEqual(select_transcript(raw + tail, alt + tail, alt + tail, 'fr'), raw + tail)
        english = 'Turn the light on any office'
        self.assertEqual(select_transcript(english, alt, alt, 'en'), english)

    def test_control_phrases(self):
        for lang in ('fr', 'en'):
            for row in controls(lang):
                for path in ('text', 'voice', 'wake'):
                    with self.subTest(case=row['id'], path=path):
                        result = replay(dict(row, path=path))
                        self.assertTrue(result['correct'], result)

    def test_cancel_or_wait_retires_selection(self):
        for lang, prompt, answer, cancellations in (
            ('fr', 'allume la lampe', 'bureau', ('attends', 'attendez', 'nallume la lampe',
                                                  'nouvre les volets', 'nactive le profil')),
            ('en', 'turn on the light', 'office', ('wait', 'hold on', 'scratch that',
                                                   'dontturn on the lamp', 'without turning on the lamp'))):
            for path in ('text', 'voice', 'wake'):
                for phrase in cancellations:
                    server = fixture()
                    with self.subTest(path=path, phrase=phrase):
                        self.assertEqual(say(prompt, lang, path, server)['actual'], 'clarify')
                        result = say(phrase, lang, path, server)
                        self.assertFalse(result['calls'])
                        self.assertIn(result['actual'], ('refuse', 'clarify'))
                        self.assertFalse(say(answer, lang, path, server)['calls'])
