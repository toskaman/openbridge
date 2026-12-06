"""CLA gate for external pull requests (dev/check_cla.py, docs/CLA.md)."""
import unittest

from dev.check_cla import AGREEMENT, check

SIGNED = 'Fix a thing\n\nSigned-off-by: Ada Lovelace <ada@example.org>\n'
BODY = f'Adds a driver.\n\n{AGREEMENT} (docs/CLA.md).'


class CheckClaTests(unittest.TestCase):
    def test_owner_and_bots_are_not_asked(self):
        self.assertEqual(check([('a' * 40, 'x@y', 'no trailer')], 'toskaman', 'toskaman', ''), [])
        self.assertEqual(check([('a' * 40, 'x@y', 'no trailer')], 'dependabot[bot]', 'toskaman', ''), [])

    def test_signed_external_pr_passes(self):
        self.assertEqual(check([('a' * 40, 'ada@example.org', SIGNED)], 'ada', 'toskaman', BODY), [])

    def test_missing_signoff_fails(self):
        problems = check([('b' * 40, 'ada@example.org', 'Fix a thing')], 'ada', 'toskaman', BODY)
        self.assertEqual(len(problems), 1)
        self.assertIn('Signed-off-by', problems[0])

    def test_signoff_must_match_author_email(self):
        problems = check([('c' * 40, 'mallory@example.org', SIGNED)], 'mallory', 'toskaman', BODY)
        self.assertIn('does not match', problems[0])

    def test_missing_agreement_sentence_fails(self):
        problems = check([('a' * 40, 'ada@example.org', SIGNED)], 'ada', 'toskaman', 'Adds a driver.')
        self.assertEqual(len(problems), 1)
        self.assertIn(AGREEMENT, problems[0])

    def test_unknown_author_fails_closed(self):
        self.assertTrue(check([], '', 'toskaman', BODY))


if __name__ == '__main__':
    unittest.main()
