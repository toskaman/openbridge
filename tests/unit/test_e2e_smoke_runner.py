"""Contracts for the E2E smoke manifest and the bounded smoke orchestrator."""
import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest import mock

from tests.e2e import run_smokes, smoke_manifest


ROOT = Path(__file__).resolve().parents[2]


class SmokeManifestTests(unittest.TestCase):
    def test_manifest_covers_every_smoke_script_exactly_once(self):
        files = {path.stem for path in (ROOT / 'tests' / 'e2e').glob('*_smoke.py')}
        names = [smoke.name for smoke in smoke_manifest.SMOKES]

        self.assertEqual(len(names), 24)
        self.assertEqual(len(names), len(set(names)))
        self.assertEqual(set(names), files)
        self.assertEqual(set(smoke_manifest.BY_NAME), files)

    def test_modes_and_resource_counts_match_the_reviewed_inventory(self):
        counts = Counter(smoke.mode for smoke in smoke_manifest.SMOKES)
        servers = Counter(smoke.server for smoke in smoke_manifest.SMOKES)

        self.assertEqual(counts, {'hermetic': 20, 'hardware': 3, 'manual': 1})
        self.assertEqual(servers, {'owned': 19, 'external': 4, 'none': 1})
        self.assertEqual([smoke.name for smoke in smoke_manifest.SMOKES
                          if smoke.mode == 'hermetic' and smoke.server == 'none'],
                         ['control_consent_smoke'])
        self.assertTrue(all(smoke.browser for smoke in smoke_manifest.SMOKES))

    def test_hermetic_scripts_use_the_shared_server_and_browser_helpers(self):
        for smoke in smoke_manifest.SMOKES:
            with self.subTest(smoke=smoke.name):
                self.assertTrue(smoke.path.is_file(), smoke.path)
                self.assertTrue(smoke.description)
                source = smoke.path.read_text(encoding='utf-8')
                if smoke.browser:
                    self.assertIn('from tests.e2e import _browser', source)
                    self.assertIn('_browser.launch(', source)
                if smoke.mode == 'hermetic' and smoke.server == 'owned':
                    self.assertIn('from tests.e2e._server import running', source)
                    self.assertIn('with running(', source)
                    self.assertNotIn('serve_forever(', source)
                if smoke.server == 'none':
                    self.assertNotIn('from tests.e2e._server import running', source)
                    self.assertNotIn('serve_forever(', source)

    def test_modes_are_the_documented_three_plus_all(self):
        self.assertEqual(smoke_manifest.MODES, ('hermetic', 'hardware', 'manual'))
        self.assertEqual(len(run_smokes.select('hermetic')), 20)
        self.assertEqual(len(run_smokes.select('hardware')), 3)
        self.assertEqual(len(run_smokes.select('manual')), 1)
        self.assertEqual(len(run_smokes.select('all')), 24)

    def test_run_smoke_builds_an_importable_module_command(self):
        smoke = smoke_manifest.BY_NAME['agent_portal_smoke']
        with mock.patch.object(run_smokes, 'run_command', return_value={'ok': True}) as run:
            self.assertEqual(run_smokes.run_smoke(smoke, 7, ROOT), {'ok': True})
        self.assertEqual(run.call_args.args[0], smoke.name)
        self.assertEqual(run.call_args.args[1],
                         [sys.executable, '-m', 'tests.e2e.agent_portal_smoke'])
        self.assertEqual(run.call_args.args[2], 7)

    def test_missing_script_is_rejected_before_spawning(self):
        smoke = smoke_manifest.Smoke('does_not_exist', 'hermetic', 'owned', 'missing')
        with mock.patch.object(run_smokes, 'run_command') as run:
            with self.assertRaises(FileNotFoundError):
                run_smokes.run_smoke(smoke, 1, ROOT)
        run.assert_not_called()


class SmokeOrchestratorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.out = Path(self.tmp.name)

    def run_python(self, code, timeout=2, name='fake'):
        return run_smokes.run_command(
            name, [sys.executable, '-c', code], timeout, self.out)

    def test_a_clean_script_passes_and_keeps_its_log(self):
        record = self.run_python('print("smoke ok")')
        self.assertTrue(record['ok'])
        self.assertEqual(record['exit_code'], 0)
        self.assertFalse(record['timed_out'])
        self.assertIn('smoke ok', Path(record['log']).read_text(encoding='utf-8'))

    def test_a_nonzero_script_is_a_failure(self):
        record = self.run_python('raise SystemExit(7)')
        self.assertFalse(record['ok'])
        self.assertEqual(record['exit_code'], 7)
        self.assertFalse(record['timed_out'])

    def test_a_hung_script_is_killed_at_the_bound_and_marked_as_timeout(self):
        record = self.run_python('import time; time.sleep(30)', timeout=0.2)
        self.assertFalse(record['ok'])
        self.assertEqual(record['exit_code'], 124)
        self.assertTrue(record['timed_out'])
        self.assertIn('SMOKE TIMEOUT', Path(record['log']).read_text(encoding='utf-8'))

    def test_a_spawn_failure_is_recorded_without_a_process(self):
        record = run_smokes.run_command(
            'missing', [str(self.out / 'not-a-python')], 1, self.out)
        self.assertFalse(record['ok'])
        self.assertEqual(record['exit_code'], 1)
        self.assertFalse(record['timed_out'])
        self.assertIn('SMOKE START ERROR', record['error'] + Path(record['log']).read_text(encoding='utf-8'))

    def test_a_wait_failure_after_spawn_reaps_the_child(self):
        proc = mock.Mock()
        proc.wait.side_effect = OSError('wait failed')
        with mock.patch.object(run_smokes.subprocess, 'Popen', return_value=proc):
            with mock.patch.object(run_smokes, 'reap_process', return_value=None) as reap:
                record = run_smokes.run_command('wait-error', ['fake'], 1, self.out)
        reap.assert_called_once_with(proc, subprocess.DEVNULL)
        self.assertFalse(record['ok'])
        self.assertEqual(record['exit_code'], 1)
        self.assertIn('SMOKE ERROR', Path(record['log']).read_text(encoding='utf-8'))

    def test_keyboard_interrupt_reaps_the_child_and_propagates(self):
        proc = mock.Mock()
        proc.wait.side_effect = KeyboardInterrupt
        with mock.patch.object(run_smokes.subprocess, 'Popen', return_value=proc):
            with mock.patch.object(run_smokes, 'reap_process', return_value=None) as reap:
                with self.assertRaises(KeyboardInterrupt):
                    run_smokes.run_command('interrupt', ['fake'], 1, self.out)
        reap.assert_called_once_with(proc, subprocess.DEVNULL)

    def test_workdir_and_pythonpath_are_explicit(self):
        record = run_smokes.run_command(
            'workdir',
            [sys.executable, '-c',
             'import os; print(os.getcwd()); print(os.environ.get("PYTHONPATH", ""))'],
            2, self.out, cwd=self.out)
        log = Path(record['log']).read_text(encoding='utf-8')
        self.assertTrue(record['ok'], log)
        self.assertIn(str(self.out).lower(), log.lower())
        self.assertIn(str(ROOT).lower(), log.lower())

    def test_summary_requires_at_least_one_clean_record(self):
        clean = {'name': 'ok', 'ok': True}
        failed = {'name': 'bad', 'ok': False}
        self.assertEqual(run_smokes.build_summary(
            'hermetic', 1, [clean], 'start', 'end', self.out)['status'], 'PASS')
        summary = run_smokes.build_summary('hermetic', 1, [clean, failed],
                                           'start', 'end', self.out)
        self.assertEqual(summary['status'], 'FAIL')
        self.assertEqual(summary['failures'], ['bad'])
        self.assertEqual(run_smokes.build_summary(
            'hermetic', 1, [], 'start', 'end', self.out)['status'], 'FAIL')

    def test_default_mode_is_hermetic(self):
        seen = []

        def fake_run(smokes, timeout_s, out_dir, cwd=None):
            seen.extend(smoke.name for smoke in smokes)
            return [{'name': smoke.name, 'ok': True} for smoke in smokes]

        with mock.patch.object(run_smokes, 'run_selected', side_effect=fake_run):
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(run_smokes.main(['--out', str(self.out)]), 0)
        self.assertEqual(len(seen), 20)
        self.assertNotIn('agent_physical_smoke', seen)
        summary = json.loads((self.out / 'summary.json').read_text(encoding='utf-8'))
        self.assertEqual(summary['status'], 'PASS')
        self.assertEqual(summary['selected'], 20)

    def test_failure_exits_nonzero_and_is_persisted(self):
        def fake_run(smokes, timeout_s, out_dir, cwd=None):
            return [{'name': smoke.name, 'ok': smoke.name != 'ui_v2_smoke'}
                    for smoke in smokes]

        with mock.patch.object(run_smokes, 'run_selected', side_effect=fake_run):
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(run_smokes.main(
                    ['--mode', 'all', '--out', str(self.out)]), 1)
        summary = json.loads((self.out / 'summary.json').read_text(encoding='utf-8'))
        self.assertEqual(summary['mode'], 'all')
        self.assertEqual(summary['selected'], 24)
        self.assertEqual(summary['failures'], ['ui_v2_smoke'])

    def test_list_does_not_create_an_evidence_directory(self):
        stdout = io.StringIO()
        with mock.patch.object(run_smokes, 'ROOT', self.out):
            with contextlib.redirect_stdout(stdout):
                self.assertEqual(run_smokes.main(['--list']), 0)
        lines = [line for line in stdout.getvalue().splitlines() if line.strip()]
        self.assertEqual(len(lines), 20)
        self.assertEqual(list(self.out.glob('e2e-smokes-*')), [])

    def test_timeout_must_be_positive(self):
        with self.assertRaises(SystemExit) as raised:
            with contextlib.redirect_stderr(io.StringIO()):
                run_smokes.main(['--timeout', '0'])
        self.assertEqual(raised.exception.code, 2)


if __name__ == '__main__':
    unittest.main()
