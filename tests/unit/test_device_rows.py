"""The README hardware rows are generated from docs/DEVICE_ROWS.json and checked against the registry."""
from __future__ import annotations

import copy
import importlib.util
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT_PATH = ROOT / 'scripts' / 'site' / 'device_rows.py'


def _load_module():
    spec = importlib.util.spec_from_file_location('device_rows', SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


device_rows = _load_module()


class TestDeviceRows(unittest.TestCase):
    def test_check_passes_on_repository(self) -> None:
        self.assertEqual(device_rows.check_readmes(), [])
        self.assertEqual(device_rows.main(['--check']), 0)

    def test_thirteen_rows_in_both_languages(self) -> None:
        rows_doc = device_rows.load_rows()
        entries = device_rows.read_registry()
        rows = device_rows.validate_rows(rows_doc, entries)
        self.assertEqual(len(rows), 13)

        for lang in ('en', 'fr'):
            table = device_rows.render_table(rows, lang)
            lines = table.splitlines()
            self.assertEqual(len(lines), 15)
            self.assertEqual(lines[0], device_rows.HEADERS[lang])
            self.assertEqual(lines[1], device_rows.SEPARATOR)

    def test_every_row_has_unique_id(self) -> None:
        rows_doc = device_rows.load_rows()
        ids = [row['id'] for row in rows_doc['rows']]
        self.assertEqual(len(ids), 13)
        self.assertEqual(len(ids), len(set(ids)))

        dup_doc = copy.deepcopy(rows_doc)
        dup_doc['rows'][1]['id'] = dup_doc['rows'][0]['id']
        with self.assertRaises(ValueError):
            device_rows.validate_rows(dup_doc, device_rows.read_registry())

    def test_unknown_evidence_id_raises(self) -> None:
        rows_doc = copy.deepcopy(device_rows.load_rows())
        rows_doc['rows'][0]['evidence'].append('nonexistent-device-id-99')
        with self.assertRaises(ValueError):
            device_rows.validate_rows(rows_doc, device_rows.read_registry())

    def test_verified_entry_with_unknown_environment_raises(self) -> None:
        bad_entries = [
            {
                'public_device_id': 'example-device-01',
                'environment': 'UNKNOWN_ENV',
                'status': 'VERIFIED',
            }
        ]
        with self.assertRaises(ValueError):
            device_rows.index_evidence(bad_entries)

        non_public_entries = [
            {
                'public_device_id': 'example-device-02',
                'environment': 'MOCK_ONLY',
                'status': 'VERIFIED',
            }
        ]
        with self.assertRaises(ValueError):
            device_rows.index_evidence(non_public_entries)

    def test_tested_text_contradicting_registry_raises(self) -> None:
        entries = device_rows.read_registry()

        # Real hardware row claiming official emulators
        rows_doc = copy.deepcopy(device_rows.load_rows())
        rows_doc['rows'][0]['tested_en'] = 'official emulators'
        rows_doc['rows'][0]['tested_fr'] = 'émulateurs officiels'
        with self.assertRaises(ValueError):
            device_rows.validate_rows(rows_doc, entries)

        # Official emulators row claiming real device
        rows_doc2 = copy.deepcopy(device_rows.load_rows())
        emu_row = next(r for r in rows_doc2['rows'] if r['tested_en'] == 'official emulators')
        emu_row['tested_en'] = 'real device'
        emu_row['tested_fr'] = 'le vrai appareil'
        with self.assertRaises(ValueError):
            device_rows.validate_rows(rows_doc2, entries)

        # received_setup_pending state row pointing to a VERIFIED device id
        # (synthetic since 2026-12-21: the on-hand row moved to in_progress,
        # so no real row carries this state anymore)
        rows_doc3 = copy.deepcopy(device_rows.load_rows())
        state_row = rows_doc3['rows'][-1]
        state_row['state'] = 'received_setup_pending'
        state_row['evidence'] = ['vacuum-tuya-01']
        with self.assertRaises(ValueError):
            device_rows.validate_rows(rows_doc3, entries)

        # Unknown state value
        rows_doc4 = copy.deepcopy(device_rows.load_rows())
        rows_doc4['rows'][-1]['state'] = 'unknown_state'
        with self.assertRaises(ValueError):
            device_rows.validate_rows(rows_doc4, entries)

    def test_row_without_evidence_and_without_state_raises(self) -> None:
        rows_doc = copy.deepcopy(device_rows.load_rows())
        rows_doc['rows'][-1]['evidence'] = []
        rows_doc['rows'][-1]['state'] = None
        with self.assertRaises(ValueError):
            device_rows.validate_rows(rows_doc, device_rows.read_registry())

    def test_rendered_block_keeps_tuya_and_heltec_links(self) -> None:
        rows = device_rows.validate_rows(device_rows.load_rows(), device_rows.read_registry())
        en_table = device_rows.render_table(rows, 'en')
        fr_table = device_rows.render_table(rows, 'fr')
        self.assertIn('[Tuya robot vacuum](docs/TUYA_LOCAL.md)', en_table)
        self.assertIn('[Heltec WiFi LoRa 32 V4](docs/partners/HELTEC.md)', en_table)
        self.assertIn('[Aspirateur robot Tuya](docs/TUYA_LOCAL.fr.md)', fr_table)
        self.assertIn('[Heltec WiFi LoRa 32 V4](docs/partners/HELTEC.fr.md)', fr_table)

    def test_write_preserves_crlf_and_check_detects_drift(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            en_path = Path(tmp) / 'README.md'
            fr_path = Path(tmp) / 'README.fr.md'
            en_path.write_bytes(
                f'Header\r\n\r\n{device_rows.START}\r\nstale\r\n{device_rows.END}\r\n'.encode('utf-8')
            )
            fr_path.write_bytes(
                f'En-tête\n\n{device_rows.START}\nstale\n{device_rows.END}\n'.encode('utf-8')
            )
            pair = (('en', en_path), ('fr', fr_path))
            drifts = device_rows.check_readmes(readmes=pair)
            self.assertEqual(len(drifts), 2)

            changed = device_rows.write_readmes(readmes=pair)
            self.assertEqual(changed, [en_path, fr_path])
            self.assertEqual(device_rows.check_readmes(readmes=pair), [])
            self.assertIn(b'\r\n', en_path.read_bytes())
            self.assertNotIn(b'\r\n', fr_path.read_bytes())


if __name__ == '__main__':
    unittest.main()
