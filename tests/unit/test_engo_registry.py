"""The ENGO feature registry stays honest: unique stable IDs, known statuses, evidence categories never merged,
referenced tests exist, nothing claims real-hardware validation without real-hardware evidence, and the
traceability matrix is regenerated from it."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from dev import engo_feature_matrix as matrix  # noqa: E402

REG = json.loads((ROOT / 'docs' / 'partners' / 'engo' / 'feature_registry.json').read_text(encoding='utf-8'))


class RegistryTests(unittest.TestCase):
    def test_ids_unique_and_statuses_known(self):
        ids = [f['feature_id'] for f in REG['features']]
        self.assertEqual(len(ids), len(set(ids)))
        for f in REG['features']:
            self.assertIn(f['status'], REG['statuses'], f['feature_id'])
            for e in f['evidence_refs']:
                self.assertIn(e.split(':')[0], REG['evidence_categories'], f['feature_id'])

    def test_claims_are_backed(self):
        for f in REG['features']:
            for t in f['tests']:
                self.assertTrue((ROOT / t).exists(), '%s: %s missing' % (f['feature_id'], t))
            if f['status'] == 'VALIDATED_REAL':
                self.assertTrue(any(e.startswith('REAL_HARDWARE') for e in f['evidence_refs']), f['feature_id'])
            if f['status'] == 'EXISTING':
                self.assertTrue(f['tests'] or f['evidence_refs'] or f['owner_module'], f['feature_id'])

    def test_matrix_is_up_to_date(self):
        r = subprocess.run([sys.executable, str(ROOT / 'dev' / 'engo_feature_matrix.py'), '--check'])
        self.assertEqual(r.returncode, 0, 'run: python dev/engo_feature_matrix.py')


class MatrixEvidenceTests(unittest.TestCase):
    def _record(self, integration, day):
        return {
            'environment': 'REAL_HARDWARE',
            'status': 'VERIFIED',
            'integration': integration,
            'device_alias': 'ENGO 3 Photochromic smart glasses (owner pair)',
            'test_utc': '%sT12:00:00Z' % day,
        }

    def test_only_native_companion_counts_as_phone_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            evidence = Path(tmp) / 'DEVICE_EVIDENCE.json'
            evidence.write_text(json.dumps([
                self._record('NATIVE_COMPANION', '2026-11-26'),
                self._record('HOST_APP_ADAPTER', '2026-11-27'),
            ]), encoding='utf-8')
            with mock.patch.object(matrix, 'EVIDENCE', evidence):
                note = matrix._real_hardware_note({'VALIDATED_REAL': 0})
        self.assertIn('1 VERIFIED phone-path run', note)
        self.assertNotIn('2 VERIFIED', note)
        self.assertNotIn('pair has not arrived', note)

    def test_missing_evidence_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / 'missing.json'
            with mock.patch.object(matrix, 'EVIDENCE', missing):
                with self.assertRaises(matrix.EvidenceError):
                    matrix._real_hardware_note({'VALIDATED_REAL': 0})

    def test_missing_evidence_does_not_write_the_matrix(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / 'missing.json'
            out = Path(tmp) / 'matrix.md'
            with mock.patch.object(matrix, 'EVIDENCE', missing), mock.patch.object(matrix, 'OUT', out):
                self.assertEqual(matrix.main(), 1)
            self.assertFalse(out.exists())

    def test_check_mode_missing_evidence_returns_one(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / 'missing.json'
            out = Path(tmp) / 'matrix.md'
            with mock.patch.object(matrix, 'EVIDENCE', missing), \
                    mock.patch.object(matrix, 'OUT', out), \
                    mock.patch.object(sys, 'argv', ['engo_feature_matrix.py', '--check']):
                self.assertEqual(matrix.main(), 1)
            self.assertFalse(out.exists())

    def test_invalid_json_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            evidence = Path(tmp) / 'DEVICE_EVIDENCE.json'
            evidence.write_text('{not json', encoding='utf-8')
            with mock.patch.object(matrix, 'EVIDENCE', evidence):
                with self.assertRaises(matrix.EvidenceError):
                    matrix._real_hardware_note({'VALIDATED_REAL': 0})

    def test_non_list_evidence_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            evidence = Path(tmp) / 'DEVICE_EVIDENCE.json'
            evidence.write_text('{"records": []}', encoding='utf-8')
            with mock.patch.object(matrix, 'EVIDENCE', evidence):
                with self.assertRaises(matrix.EvidenceError):
                    matrix._real_hardware_note({'VALIDATED_REAL': 0})


if __name__ == '__main__':
    unittest.main()
