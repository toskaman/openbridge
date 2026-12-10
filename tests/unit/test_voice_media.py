"""Voice media transport proposals in French and English, resolved by device name.

Only transport commands are proposed: volume keeps the existing clarification screen, and a repaired
STT token never becomes a media proposal.
"""
import unittest

from src.ai import voice_intent as VI

DEVICES = [
    {'key': 'dev-tv', 'category': 'tv', 'label': 'TV du salon'},
    {'key': 'dev-speaker', 'category': 'media_player', 'label': 'Enceinte cuisine'},
    {'key': 'dev-phone', 'category': 'phone', 'label': 'Telephone'},   # no voice match: no category and no route here
]


class MediaIntentTests(unittest.TestCase):
    def test_french_pause_by_name(self):
        r = VI.compile_intent('pause la musique du salon', DEVICES, lang_hint='fr')
        self.assertEqual((r['outcome'], r['primitive_id'], r['params']), ('proposal', 'media_command', {'action': 'pause'}))
        self.assertEqual(r['device_key'], 'dev-tv')
        self.assertTrue(r['requires_consent'])
        self.assertEqual(r['lang'], 'fr')
        self.assertIn('pause', r['says'].lower())

    def test_english_play_by_name(self):
        devices = [{'key': 'dev-tv', 'category': 'tv', 'label': 'Living room TV'},
                   {'key': 'dev-speaker', 'category': 'media_player', 'label': 'Kitchen speaker'}]
        r = VI.compile_intent('play music on the kitchen speaker', devices, lang_hint='en')
        self.assertEqual((r['outcome'], r['device_key']), ('proposal', 'dev-speaker'))
        self.assertEqual(r['params'], {'action': 'play'})
        self.assertEqual(r['lang'], 'en')

    def test_next_and_previous(self):
        devices = [{'key': 'tv', 'category': 'tv', 'label': 'TV du salon'}]
        self.assertEqual(VI.compile_intent('chanson suivante sur la tv', devices, lang_hint='fr')['params'],
                         {'action': 'next'})
        self.assertEqual(VI.compile_intent('previous track on the tv', devices, lang_hint='en')['params'],
                         {'action': 'previous'})

    def test_ambiguous_media_target_asks_one_question(self):
        r = VI.compile_intent('pause la musique', DEVICES, lang_hint='fr')
        self.assertEqual(r['outcome'], 'needs_clarification')
        self.assertTrue(r['needs_target'])
        self.assertIn('TV du salon', r['clarifying_question'])
        self.assertIn('Enceinte cuisine', r['clarifying_question'])

    def test_no_media_device_asks_for_one(self):
        r = VI.compile_intent('pause la musique', [DEVICES[2]], lang_hint='fr')
        self.assertEqual(r['outcome'], 'needs_clarification')
        self.assertNotIn('primitive_id', r)

    def test_volume_stays_out_of_media_voice(self):
        r = VI.compile_intent('mets le volume a 30', DEVICES, lang_hint='fr')
        self.assertNotEqual(r.get('primitive_id'), 'media_set')
        self.assertIn(r['outcome'], ('needs_clarification', 'unsupported'))

    def test_generic_verb_about_another_device_is_not_media(self):
        devices = DEVICES[:2] + [{'key': 'vac', 'category': 'vacuum', 'label': 'Robot aspirateur'}]
        self.assertIsNone(VI.compile_intent('stop the vacuum', devices, lang_hint='en')['intent'])
        self.assertIsNone(VI.compile_intent('pause le robot', devices, lang_hint='fr')['intent'])

    def test_unrelated_sentence_is_not_a_media_command(self):
        r = VI.compile_intent('tell me a joke about robots', DEVICES, lang_hint='en')
        self.assertNotEqual(r.get('primitive_id'), 'media_command')


if __name__ == '__main__':
    unittest.main()
