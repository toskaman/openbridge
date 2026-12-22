"""The README "What's new" log must exist, sit before the demo, and carry dated, timed entries (newest first)."""
import os
import re
import subprocess
import sys
import tempfile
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
        self.assertLessEqual(len(stamps), 3, name + ': at most three dated entries')
        self.assertGreaterEqual(len(stamps), 1, name + ': at least one dated entry')
        self.assertEqual(stamps, sorted(stamps, reverse=True), name + ': entries must be newest first')
        items = [line for line in block.splitlines() if line.strip().startswith('- ')]
        self.assertEqual(len(items), len(stamps), name + ': every item is dated, no undated history')
        self.assertLessEqual(len(items), 3, name + ': at most three items')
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

    def test_gate_keeps_three_items(self):
        from dev.check_whats_new import missing
        old = "<!-- whatsnew:start -->\n\n- `2026-11-27 15:55` **Old:** x.\n<!-- whatsnew:end -->"
        body = ''.join(f'- `2026-11-2{i} 15:5{i}` **E{i}:** x.\n' for i in range(4))
        new = "<!-- whatsnew:start -->\n\n" + body + "<!-- whatsnew:end -->"
        problems = missing({'README.md': old, 'README.fr.md': old},
                           {'README.md': new, 'README.fr.md': new},
                           {'README.md', 'README.fr.md', 'CHANGELOG.md'})
        self.assertEqual(len(problems), 2, problems)
        self.assertTrue(all('3 items' in p for p in problems), problems)

    def test_trim_block_keeps_three_newest_dated_first_and_is_idempotent(self):
        from dev.check_whats_new import trim_block
        text = ("# T\n<!-- whatsnew:start -->\n\n"
                "- `2026-12-12 10:00` **Old:** a.\n"
                "- `2026-12-12 15:00` **New:** b.\n"
                "- `2026-12-12 12:00` **Mid:** c.\n"
                "- `2026-12-12 09:00` **Older:** d.\n"
                "- undated history line\n"
                "<!-- whatsnew:end -->\n# After\n")
        out = trim_block(text)
        stamps = re.findall(r'^- `(\d{4}-\d{2}-\d{2} \d{2}:\d{2})`', out, re.M)
        self.assertEqual(stamps, ['2026-12-12 15:00', '2026-12-12 12:00', '2026-12-12 10:00'])
        self.assertNotIn('Older', out, 'older dated entries go to CHANGELOG.md, not to the block')
        self.assertNotIn('undated history line', out, 'no undated line stays in the block')
        self.assertEqual(len(re.findall(r'^- ', out, re.M)), 3, 'the block holds three items only')
        self.assertTrue(out.endswith('# After\n'))
        self.assertEqual(trim_block(out), out)
        self.assertEqual(trim_block('# no markers\n'), '# no markers\n')


class WhatsNewPreCommit(unittest.TestCase):
    """dev/check_whats_new.py --staged: the local pre-commit hook blocks a commit with no entry."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.git('init', '-q')
        self.write('CHANGELOG.md', "# What's new in OpenBridge\n\n## Unreleased\n")
        self.write_readme('README.md', '- `2026-12-12 10:00` **Old:** x.')
        self.write_readme('README.fr.md', '- `2026-12-12 10:00` **Ancien :** x.')
        self.git('add', '-A')
        self.git('-c', 'user.email=t@e.x', '-c', 'user.name=T', 'commit', '-q', '-m', 'base')

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *args):
        done = subprocess.run(['git', '-c', 'commit.gpgsign=false', *args], cwd=self.root,
                              capture_output=True, text=True, encoding='utf-8')
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout

    def write(self, name, text):
        (self.root / name).write_text(text, encoding='utf8')

    def write_readme(self, name, body):
        self.write(name, "## What's new\n\n<!-- whatsnew:start -->\n\n" + body + '\n\n<!-- whatsnew:end -->\n')

    def hook(self):
        env = dict(os.environ, PYTHONPATH=str(ROOT))
        return subprocess.run([sys.executable, '-m', 'dev.check_whats_new', '--staged'], cwd=self.root,
                              capture_output=True, text=True, encoding='utf-8', env=env)

    def test_staged_change_without_entry_fails(self):
        self.write('src.py', 'x = 1\n')
        self.git('add', 'src.py')
        done = self.hook()
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertIn('README.md: add a dated', done.stdout)
        self.assertIn('CHANGELOG.md: add the matching line', done.stdout)

    def test_staged_entry_and_changelog_pass(self):
        self.write('src.py', 'x = 1\n')
        self.write_readme('README.md', '- `2026-12-12 15:00` **New:** y.\n- `2026-12-12 10:00` **Old:** x.')
        self.write_readme('README.fr.md', '- `2026-12-12 15:00` **Nouveau :** y.\n- `2026-12-12 10:00` **Ancien :** x.')
        self.write('CHANGELOG.md', "# What's new in OpenBridge\n\n## Unreleased\n\n- `2026-12-12 15:00` **New:** y.\n")
        self.git('add', '-A')
        done = self.hook()
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_nothing_staged_passes(self):
        self.assertEqual(self.hook().returncode, 0)

    def test_fix_mode_trims_the_working_tree_readmes(self):
        body = ('- `2026-12-12 09:00` **A:** a.\n- `2026-12-12 15:00` **B:** b.\n'
                '- `2026-12-12 12:00` **C:** c.\n- `2026-12-12 18:00` **D:** d.')
        self.write_readme('README.md', body)
        self.write_readme('README.fr.md', body)
        env = dict(os.environ, PYTHONPATH=str(ROOT))
        done = subprocess.run([sys.executable, '-m', 'dev.check_whats_new', '--fix'], cwd=self.root,
                              capture_output=True, text=True, encoding='utf-8', env=env)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn('trimmed README.md', done.stdout)
        text = (self.root / 'README.md').read_text(encoding='utf8')
        stamps = re.findall(r'^- `(\d{4}-\d{2}-\d{2} \d{2}:\d{2})`', text, re.M)
        self.assertEqual(stamps, ['2026-12-12 18:00', '2026-12-12 15:00', '2026-12-12 12:00'])


if __name__ == '__main__':
    unittest.main()
