"""Nightly bench: picks the one phone, never generates a layout, keeps a log (logic only, no phone)."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from dev import nightly_bench as N


class Nightly(unittest.TestCase):
    def test_the_device_with_a_paired_companion_is_picked(self):
        out = 'List of devices attached\nBV9300X\tdevice\n192.168.1.15:5555\tdevice\nemulator-5554\tdevice\nOTHER\toffline\n'
        with mock.patch('subprocess.run', return_value=mock.Mock(stdout=out)):
            serials = N.attached()
        self.assertEqual(serials, ['BV9300X', '192.168.1.15:5555'])
        self.assertEqual(N.pick(serials, {'BV9300X': 'relay-1'}), ('BV9300X', 'relay-1'))   # the TV has no Companion
        with self.assertRaises(SystemExit):
            N.pick(['192.168.1.15:5555'], {'BV9300X': 'relay-1'})                            # phone unplugged: clear FAIL

    def test_run_logs_without_generating(self):
        tmp = tempfile.mkdtemp()
        calls = {}

        class FakeBench:
            def __init__(self, serial, base, out):
                self.out = Path(out) / 'run'
                self.report = {'steps': [{'name': 'press "Open OpenBridge"', 'ok': True}], 'companion_version': '0.16.0'}

            def run(self, relay, presses, **kw):
                calls.update(relay=relay, presses=presses, kw=kw)
                return True
        with mock.patch.object(N, 'OUT', Path(tmp)), mock.patch.object(N, 'up', return_value=True), \
                mock.patch('dev.companion_bench.Bench', FakeBench):
            self.assertEqual(N.main(['--serial', 'S1', '--relay', 'relay-1']), 0)
        self.assertEqual(calls, {'relay': 'relay-1', 'presses': ['Open OpenBridge'], 'kw': {}})     # no generate
        latest = json.loads(Path(tmp, 'latest.json').read_text(encoding='utf-8'))
        self.assertTrue(latest['ok'])
        self.assertEqual(len(Path(tmp, 'history.jsonl').read_text(encoding='utf-8').splitlines()), 1)

    def test_store_listing_text_exists_in_both_languages(self):
        from dev import build_companion as B
        root = Path(__file__).resolve().parents[2] / 'fastlane' / 'metadata' / 'android'
        code = B.manifest_version((B.SRC / 'AndroidManifest.xml').read_text(encoding='utf-8'))[1]
        for lang in ('en-US', 'fr-FR'):
            self.assertTrue((root / lang / 'changelogs' / f'{code}.txt').exists(), f'{lang}: changelog for version {code}')
            short = (root / lang / 'short_description.txt').read_text(encoding='utf-8').strip()
            self.assertLessEqual(len(short), 80)
            self.assertTrue((root / lang / 'changelogs' / '16.txt').exists())
            self.assertNotIn('polyform', (root / lang / 'full_description.txt').read_text(encoding='utf-8').lower())   # AGPL-3.0 since 30 Nov 2026


if __name__ == '__main__':
    unittest.main()
