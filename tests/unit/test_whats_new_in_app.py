"""The Home page shows the README "What's new" log: same entries, both languages, plain text."""
import unittest

from src.runtime import whats_new as WN


class InApp(unittest.TestCase):
    def test_latest_entries_in_both_languages(self):
        en, fr = WN.entries('en', 3), WN.entries('fr', 3)
        self.assertEqual(len(en), 3)
        self.assertEqual([e['date'] + e['time'] for e in en], [e['date'] + e['time'] for e in fr])   # same entries
        for e in en + fr:
            self.assertTrue(e['title'] and e['text'])
            self.assertNotIn('](', e['text'])                                   # links kept as text + url
            self.assertNotIn('**', e['title'])
            for l in e['links']:
                self.assertTrue(l['url'].startswith('https://'))

    def test_api_bounds(self):
        self.assertEqual(len(WN.api({'n': ['99'], 'lang': ['fr']})['entries']) <= 20, True)
        self.assertEqual(WN.api({'n': ['x']})['lang'], 'en')


if __name__ == '__main__':
    unittest.main()
