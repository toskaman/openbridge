"""The README "What's new" log must exist, sit before the demo, and carry dated, timed entries (newest first)."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ENTRY = re.compile(r'^- `(\d{4}-\d{2}-\d{2} \d{2}:\d{2})` \S', re.M)


class WhatsNew(unittest.TestCase):
    def check(self, name, demo_heading):
        text = (ROOT / name).read_text(encoding='utf8')
        self.assertIn('<!-- whatsnew:start', text, name)
        self.assertIn('<!-- whatsnew:end -->', text, name)
        block = text.split('<!-- whatsnew:start', 1)[1].split('<!-- whatsnew:end -->', 1)[0]
        self.assertLess(text.index('<!-- whatsnew:start'), text.index(demo_heading), name)
        stamps = ENTRY.findall(block)
        self.assertEqual(len(stamps), 3, name + ': keep exactly three dated entries')
        self.assertEqual(stamps, sorted(stamps, reverse=True), name + ': entries must be newest first')
        self.assertNotIn('<details>', block, name + ': older history belongs in CHANGELOG.md')

    def test_english(self):
        self.check('README.md', '## See it in action')

    def test_french(self):
        self.check('README.fr.md', '## En action')

    def test_same_entries_in_both_languages(self):
        get = lambda n: ENTRY.findall((ROOT / n).read_text(encoding='utf8').split('<!-- whatsnew:start', 1)[1].split('<!-- whatsnew:end -->', 1)[0])
        self.assertEqual(get('README.md'), get('README.fr.md'))



class WhatsNewGate(unittest.TestCase):
    """dev/check_whats_new.py: a pull request without a new entry fails CI."""
    def test_gate(self):
        from dev.check_whats_new import missing
        old = "<!-- whatsnew:start -->\n\n- `2026-11-27 15:55` **Old:** x.\n<!-- whatsnew:end -->"
        new = old.replace('\n\n- `2026', "\n\n- `2026-11-28 15:59` **New:** y.\n- `2026")
        base = {'README.md': old, 'README.fr.md': old}
        self.assertEqual(missing(base, base, set()), [])
        self.assertEqual(len(missing(base, base, {'src/x.py'})), 3)
        self.assertEqual(missing(base, {'README.md': new, 'README.fr.md': new}, {'src/x.py', 'README.md', 'README.fr.md', 'CHANGELOG.md'}), [])
        self.assertEqual(len(missing(base, {'README.md': new, 'README.fr.md': old}, {'README.md', 'CHANGELOG.md'})), 1)


if __name__ == '__main__':
    unittest.main()
