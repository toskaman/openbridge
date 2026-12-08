"""The bilingual documentation contract: pairs, links, encoding and defaults."""
import unittest
from unittest import mock

from dev.check_docs import (
    ROOT,
    anchors,
    check_all,
    check_default_language,
    check_links,
    check_manifest_coverage,
    check_pairs,
)


class Documentation(unittest.TestCase):
    def test_all_documentation_checks(self):
        self.assertEqual(check_all(), [])

    def test_links(self):
        self.assertEqual(check_links(), [])

    def test_language_pairs(self):
        self.assertEqual(check_pairs(), [])

    def test_manifest_covers_every_french_page(self):
        self.assertEqual(check_manifest_coverage(), [])

    def test_english_is_default(self):
        self.assertEqual(check_default_language(), [])

    def test_french_anchor_slugs(self):
        known = anchors(ROOT / "README.fr.md")
        self.assertIn("essayer-en-2-minutes-sans-matériel", known)
        self.assertNotIn("try-it-in-2-minutes-no-hardware-needed", known)

    def test_same_page_anchor_is_checked(self):
        page = ROOT / "docs" / "_anchor_regression.md"
        page.write_text("# Test\n\n[bad](#ancre-absente)\n", encoding="utf-8")
        try:
            with mock.patch("dev.check_docs.current_docs", return_value=[page]):
                errors = check_links()
            self.assertTrue(
                any("broken anchor" in error and "_anchor_regression" in error for error in errors),
                errors,
            )
        finally:
            page.unlink()


if __name__ == '__main__':
    unittest.main()
