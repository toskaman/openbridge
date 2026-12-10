"""The ENGO matrix header counts only phone-path runs and never claims facts when evidence is unreadable.

This file owns every test of the evidence note. Temporary files passed with evidence= keep the real
docs/DEVICE_EVIDENCE.json untouched, and no test patches matrix.EVIDENCE.
"""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from dev import engo_feature_matrix as matrix

REG = {'features': [], 'statuses': ['EXISTING', 'VALIDATED_REAL'], 'evidence_categories': ['REAL_HARDWARE']}
ALIAS = 'ENGO 3 Photochromic smart glasses (owner pair)'


def _record(integration='NATIVE_COMPANION', environment='REAL_HARDWARE', status='VERIFIED',
            alias=ALIAS, day='2026-11-26'):
    return {'environment': environment, 'status': status, 'integration': integration,
            'device_alias': alias, 'test_utc': f'{day}T12:00:00Z'}


class EvidenceNoteTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)
        self.path = self.dir / 'DEVICE_EVIDENCE.json'

    def _render(self, records):
        self.path.write_text(json.dumps(records), encoding='utf-8')
        return matrix.render(REG, evidence=self.path)

    def _note(self, path=None):
        """The strict note builder that main() uses: it refuses to guess."""
        return matrix._real_hardware_note({'VALIDATED_REAL': 0}, evidence=path or self.path)

    def test_two_phone_runs_plus_one_pc_run_counts_two(self):
        page = self._render([_record(), _record(day='2026-11-27'),
                             _record(integration='HOST_APP_ADAPTER', day='2026-11-28')])
        self.assertIn('2 VERIFIED phone-path runs', page)
        self.assertIn('26–27 Nov 2026', page)
        self.assertNotIn('3 VERIFIED', page)

    def test_phone_run_next_to_a_pc_run_counts_one(self):
        page = self._render([_record(), _record(integration='HOST_APP_ADAPTER', day='2026-11-27')])
        self.assertIn('1 VERIFIED phone-path run', page)
        self.assertNotIn('2 VERIFIED', page)
        self.assertNotIn('pair has not arrived', page)

    def test_pc_only_record_is_not_a_phone_path_run(self):
        page = self._render([_record(integration='HOST_APP_ADAPTER')])
        self.assertIn('No NATIVE_COMPANION REAL_HARDWARE run', page)
        self.assertNotIn('VERIFIED phone-path run', page)
        self.assertNotIn('PC-Bluetooth validation remains pending', page)

    def test_only_verified_real_hardware_counts(self):
        page = self._render([_record(status='OBSERVED'), _record(environment='EMULATOR', day='2026-11-27')])
        self.assertIn('No NATIVE_COMPANION REAL_HARDWARE run', page)

    def test_near_miss_aliases_are_not_engo3(self):
        for alias in ('ENGO 3X Photochromic (test unit)', 'ENGO 30 dev kit'):
            with self.subTest(alias=alias):
                page = self._render([_record(alias=alias)])
                self.assertIn('No NATIVE_COMPANION REAL_HARDWARE run', page)
        for alias in (ALIAS, 'My ENGO 3 pair', 'engo 3'):
            with self.subTest(alias=alias):
                self.assertTrue(matrix.is_engo3(alias))
        for alias in ('', None, 'ENGO 2', 'XENGO 3'):
            with self.subTest(alias=alias):
                self.assertFalse(matrix.is_engo3(alias))

    def test_singular_wording(self):
        page = self._render([_record()])
        self.assertIn('1 VERIFIED phone-path run on the real ENGO 3 (26 Nov 2026)', page)
        self.assertNotIn('phone-path runs', page)

    def test_dates_across_months_are_listed(self):
        page = self._render([_record(day='2026-11-26'), _record(day='2026-12-02')])
        self.assertIn('(26 Nov 2026, 2 Dec 2026)', page)

    def test_missing_evidence_says_unavailable(self):
        page = matrix.render(REG, evidence=self.dir / 'missing.json')
        self.assertIn('Hardware evidence is unavailable', page)
        self.assertNotIn('has not arrived', page)
        self.assertNotIn('No NATIVE_COMPANION', page)

    def test_malformed_evidence_says_unavailable(self):
        self.path.write_text('{not json', encoding='utf-8')
        page = matrix.render(REG, evidence=self.path)
        self.assertIn('Hardware evidence is unavailable', page)
        self.assertNotIn('has not arrived', page)

    def test_non_list_evidence_says_unavailable(self):
        self.path.write_text('{"records": []}', encoding='utf-8')
        page = matrix.render(REG, evidence=self.path)
        self.assertIn('Hardware evidence is unavailable', page)

    def test_invalid_date_says_unavailable(self):
        page = self._render([_record(day='not-a-date')])
        self.assertIn('Hardware evidence is unavailable', page)

    def test_missing_evidence_strict_note_raises(self):
        with self.assertRaises(matrix.EvidenceError):
            self._note(self.dir / 'missing.json')

    def test_invalid_json_strict_note_raises(self):
        self.path.write_text('{not json', encoding='utf-8')
        with self.assertRaises(matrix.EvidenceError):
            self._note()

    def test_non_list_evidence_strict_note_raises(self):
        self.path.write_text('{"records": []}', encoding='utf-8')
        with self.assertRaises(matrix.EvidenceError):
            self._note()

    def test_check_mode_reports_an_out_of_date_page(self):
        self.path.write_text(json.dumps([_record()]), encoding='utf-8')
        self.assertEqual(matrix.main(['--check'], evidence=self.path), 1)

    def test_missing_evidence_stops_before_writing(self):
        out = self.dir / 'matrix.md'
        with mock.patch.object(matrix, 'OUT', out), contextlib.redirect_stderr(io.StringIO()) as err:
            code = matrix.main([], evidence=self.dir / 'missing.json')
        self.assertEqual(code, 1)
        self.assertFalse(out.exists())
        self.assertIn('missing or unreadable', err.getvalue())

    def test_check_mode_with_missing_evidence_returns_one(self):
        out = self.dir / 'matrix.md'
        with mock.patch.object(matrix, 'OUT', out), contextlib.redirect_stderr(io.StringIO()) as err:
            code = matrix.main(['--check'], evidence=self.dir / 'missing.json')
        self.assertEqual(code, 1)
        self.assertFalse(out.exists())
        # 1 must come from the fail-closed error, not from comparing with an out-of-date page.
        self.assertIn('missing or unreadable', err.getvalue())


if __name__ == '__main__':
    unittest.main()
