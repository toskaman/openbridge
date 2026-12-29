"""The permanent partner-pack gate runs in the normal unit suite too."""
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
import check_partner_pack  # noqa: E402


class PartnerPackTests(unittest.TestCase):

    def test_pack_is_consistent(self):
        self.assertEqual(len(check_partner_pack.EXPECTED_FILES), 9)
        for private in ('_REVIEW.md', '_FACTS.md'):
            self.assertNotIn(private, check_partner_pack.EXPECTED_FILES)
        self.assertEqual(check_partner_pack.check_all(), [])

    def _errors_after_edit(self, name, old, new):
        with tempfile.TemporaryDirectory() as tmp:
            pack = Path(tmp) / 'sellable'
            shutil.copytree(check_partner_pack.PACK, pack)
            page = pack / name
            page.write_text(page.read_text(encoding='utf-8').replace(old, new), encoding='utf-8')
            with mock.patch.object(check_partner_pack, 'PACK', pack):
                return check_partner_pack.check_all()

    def test_a_second_contradictory_formula_price_fails(self):
        errors = self._errors_after_edit(
            'README.md', 'Tous les prix sont en euros hors taxes.',
            'Pilote : 8 000 € HT.\n\nTous les prix sont en euros hors taxes.')
        self.assertTrue(any('unexpected price 8 000' in error for error in errors), errors)

    def test_a_changed_p1_occurrence_fails(self):
        errors = self._errors_after_edit(
            'PRICING.md', 'Support P1 à 2 500 € HT/an', 'Support P1 à 3 000 € HT/an')
        self.assertTrue(any('unexpected price 3 000' in error for error in errors), errors)

    def test_a_broken_source_reference_fails(self):
        errors = self._errors_after_edit(
            'CONTRACT.md', '`ORDER_FORM.md`', '`../MISSING.fr.md`')
        self.assertTrue(any('broken source reference' in error for error in errors), errors)


if __name__ == '__main__':
    unittest.main()
