"""The Home page shows the README "What's new" log: same entries, both languages, plain text."""
import unittest

from src.runtime import whats_new as WN


class InApp(unittest.TestCase):
    def test_latest_entries_in_both_languages(self):
        en, fr = WN.entries('en', 3), WN.entries('fr', 3)
        self.assertTrue(1 <= len(en) <= 3, en)
        self.assertEqual(len(en), len(fr))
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

    def test_api_returns_the_readme_block(self):
        """The API gives the same 3 dated lines as the README block, in both languages, and nothing undated."""
        import re
        from pathlib import Path
        root = Path(__file__).resolve().parents[2]
        for name in ('README.md', 'README.fr.md'):
            text = (root / name).read_text(encoding='utf8')
            block = text.split('<!-- whatsnew:start', 1)[1].split('<!-- whatsnew:end -->', 1)[0]
            stamps = re.findall(r'^- `(\d{4}-\d{2}-\d{2} \d{2}:\d{2})`', block, re.M)
            self.assertLessEqual(len(stamps), 3, name)
            lang = 'fr' if name.endswith('fr.md') else 'en'
            for n in ('3', '99', None):
                query = {'lang': [lang]} if n is None else {'n': [n], 'lang': [lang]}
                entries = WN.api(query)['entries']
                self.assertEqual([e['date'] + ' ' + e['time'] for e in entries], stamps, f'{name} n={n}')
                self.assertTrue(all(e['title'] and e['date'] and e['time'] for e in entries), name)


if __name__ == '__main__':
    unittest.main()
