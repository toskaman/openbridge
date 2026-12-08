"""Integration tests for one nightly-soak cycle, without the 9-hour campaign.

``run_cycle`` is the part that starts pytest, applies the cycle timeout and
records the outcome. These tests drive it with fake and real child processes;
the real-tree test spawns a parent and a grandchild, lets the cycle time out,
and verifies that both stop writing before it returns.
"""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from scripts.verify.nightly_soak import main, run_cycle


class RunCycleTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.out = Path(self.tmp.name)
        self.campaign = {'cycles': [], 'failures': []}
        self.persisted = 0

    def persist(self):
        self.persisted += 1

    def fake_process(self, returncode=0, wait_error=None):
        proc = mock.Mock()
        proc.returncode = returncode
        proc.wait.side_effect = wait_error if wait_error is not None else None
        if wait_error is None:
            proc.wait.return_value = returncode
        return proc

    def test_main_passes_its_cycle_timeout_to_run_cycle(self):
        class FakeF90:
            def __init__(self, command, **kwargs):
                self.pid = 12345
                self.returncode = 0

            def poll(self):
                return None

            def wait(self, timeout=None):
                return 0

        def fake_cycle(n, full, out, campaign, persist, timeout):
            campaign['cycles'].append({'n': n, 'exit_code': 0})
            persist()
            return 0

        with mock.patch('scripts.verify.nightly_soak.subprocess.Popen',
                        side_effect=FakeF90), \
                mock.patch('scripts.verify.nightly_soak.run_cycle',
                           side_effect=fake_cycle) as cycle, \
                contextlib.redirect_stdout(io.StringIO()):
            result = main(['--hours', '0.0003', '--cycle-seconds', '1',
                           '--cycle-timeout', '7', '--out', str(self.out)])

        self.assertEqual(result, 1)  # no f90 metrics were written: honest FAIL
        campaign = json.loads(
            (self.out / 'campaign.json').read_text(encoding='utf-8'))
        self.assertEqual(campaign['status'], 'FAIL')
        self.assertEqual(len(campaign['cycles']), 1)
        self.assertEqual(campaign['cycles'][0]['exit_code'], 0)
        cycle.assert_called_once()
        self.assertEqual(cycle.call_args.args[5], 7)

    def test_timestamp_is_captured_before_popen(self):
        events = []
        proc = self.fake_process()

        def clock():
            events.append('clock')
            return '2026-12-08T00:00:00Z'

        def spawn(*args, **kwargs):
            events.append('popen')
            return proc

        rc = run_cycle(3, False, self.out, self.campaign, self.persist, 5,
                       command=['fake-cycle'], popen=spawn, clock=clock)

        self.assertEqual(rc, 0)
        self.assertEqual(events, ['clock', 'popen'])
        self.assertEqual(self.campaign['cycles'][0]['started_utc'],
                         '2026-12-08T00:00:00Z')
        self.assertEqual(self.persisted, 1)
        self.assertTrue((self.out / 'cycle-003-targeted.log').exists())

    def test_process_exit_code_is_a_failed_cycle(self):
        proc = self.fake_process(returncode=7)
        rc = run_cycle(4, False, self.out, self.campaign, self.persist, 5,
                       command=['fake-cycle'], popen=lambda *a, **k: proc,
                       clock=lambda: '2026-12-08T00:00:00Z')

        self.assertEqual(rc, 7)
        rec = self.campaign['cycles'][0]
        self.assertEqual((rec['exit_code'], rec['timed_out']), (7, False))
        self.assertNotIn('error', rec)
        self.assertEqual(self.campaign['failures'], [rec])
        self.assertEqual(self.persisted, 1)

    def test_wait_error_is_recorded_as_a_non_timeout_error(self):
        proc = self.fake_process(wait_error=OSError('wait failed'))
        with mock.patch('scripts.verify.nightly_soak.reap_process',
                        return_value='cleanup failed') as reap:
            rc = run_cycle(5, True, self.out, self.campaign, self.persist, 5,
                           command=['fake-cycle'], popen=lambda *a, **k: proc,
                           clock=lambda: '2026-12-08T00:00:00Z')

        self.assertEqual(rc, 1)
        rec = self.campaign['cycles'][0]
        self.assertFalse(rec['timed_out'])
        self.assertIn("OSError('wait failed')", rec['error'])
        self.assertIn('cleanup failed', rec['error'])
        self.assertEqual(self.campaign['failures'], [rec])
        self.assertIn('CYCLE ERROR', (self.out / 'cycle-005-full.log').read_text(
            encoding='utf-8'))
        reap.assert_called_once_with(proc, mock.ANY)

    def test_timeout_is_124_and_contains_cleanup_failure(self):
        proc = self.fake_process(wait_error=subprocess.TimeoutExpired(
            ['pytest'], 2))
        with mock.patch('scripts.verify.nightly_soak.reap_process',
                        return_value='taskkill exit 5') as reap:
            rc = run_cycle(6, False, self.out, self.campaign, self.persist, 2,
                           command=['fake-cycle'], popen=lambda *a, **k: proc,
                           clock=lambda: '2026-12-08T00:00:00Z')

        self.assertEqual(rc, 124)
        rec = self.campaign['cycles'][0]
        self.assertTrue(rec['timed_out'])
        self.assertEqual(rec['exit_code'], 124)
        self.assertEqual(rec['error'], 'taskkill exit 5')
        self.assertEqual(self.campaign['failures'], [rec])
        log = (self.out / 'cycle-006-targeted.log').read_text(encoding='utf-8')
        self.assertIn('CYCLE TIMEOUT after 2s', log)
        proc.wait.assert_called_once_with(timeout=2)
        reap.assert_called_once_with(proc, mock.ANY)

    def test_popen_failure_is_recorded_and_reaps_nothing(self):
        def fail_to_spawn(*args, **kwargs):
            raise OSError('cannot spawn')

        with mock.patch('scripts.verify.nightly_soak.reap_process',
                        return_value=None) as reap:
            rc = run_cycle(7, False, self.out, self.campaign, self.persist, 5,
                           command=['fake-cycle'], popen=fail_to_spawn,
                           clock=lambda: '2026-12-08T00:00:00Z')

        self.assertEqual(rc, 1)
        rec = self.campaign['cycles'][0]
        self.assertFalse(rec['timed_out'])
        self.assertIn("OSError('cannot spawn')", rec['error'])
        self.assertEqual(self.campaign['failures'], [rec])
        reap.assert_called_once_with(None, mock.ANY)
        self.assertTrue((self.out / 'cycle-007-targeted.log').exists())

    def _read_pid(self, path):
        deadline = time.time() + 5
        while time.time() < deadline:
            try:
                return int(path.read_text(encoding='utf-8'))
            except (OSError, ValueError):
                time.sleep(0.05)
        self.fail('process did not write %s' % path)

    @staticmethod
    def _pid_alive(pid):
        if os.name == 'nt':
            tasklist = shutil.which('tasklist')
            if not tasklist:
                raise AssertionError('tasklist is required to check process PIDs')
            result = subprocess.run(
                [tasklist, '/FI', 'PID eq %d' % pid, '/NH'],
                capture_output=True, text=True, timeout=5)
            return str(pid) in result.stdout
        state = Path('/proc/%d/stat' % pid)
        try:
            stat = state.read_text(encoding='utf-8')
        except OSError:
            stat = ''
        if stat.rsplit(')', 1)[-1].split()[:1] == ['Z']:
            return False
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
        return True

    def _wait_dead(self, pid, timeout=5):
        deadline = time.time() + timeout
        while time.time() < deadline:
            if not self._pid_alive(pid):
                return True
            time.sleep(0.05)
        return False

    def test_real_child_and_grandchild_are_cleaned_up(self):
        state = self.out / 'tree'
        state.mkdir()
        heartbeat = state / 'heartbeat.txt'
        parent = state / 'parent.py'
        grandchild = state / 'grandchild.py'
        parent.write_text(
            'import os, subprocess, sys, time\n'
            'from pathlib import Path\n'
            'state = Path(sys.argv[1])\n'
            'child = subprocess.Popen([sys.executable, sys.argv[2], str(state / "heartbeat.txt")])\n'
            '(state / "parent.pid").write_text(str(os.getpid()), encoding="utf-8")\n'
            '(state / "child.pid").write_text(str(child.pid), encoding="utf-8")\n'
            '(state / "heartbeat.txt").write_text("parent\\n", encoding="utf-8")\n'
            'time.sleep(60)\n',
            encoding='utf-8')
        grandchild.write_text(
            'import sys, time\n'
            'from pathlib import Path\n'
            'beat = Path(sys.argv[1])\n'
            'while True:\n'
            '    with beat.open("a", encoding="utf-8") as handle:\n'
            '        handle.write("child\\n")\n'
            '        handle.flush()\n'
            '    time.sleep(0.05)\n',
            encoding='utf-8')

        result = {}
        thread = threading.Thread(target=lambda: result.update(rc=run_cycle(
            8, False, self.out, self.campaign, self.persist, 2,
            command=[sys.executable, str(parent), str(state), str(grandchild)],
            clock=lambda: '2026-12-08T00:00:00Z')))
        thread.start()
        try:
            parent_pid = self._read_pid(state / 'parent.pid')
            child_pid = self._read_pid(state / 'child.pid')
            deadline = time.time() + 5
            while True:
                try:
                    beat = heartbeat.read_text(encoding='utf-8')
                except OSError:
                    beat = ''
                if 'child' in beat:
                    break
                if time.time() >= deadline:
                    self.fail('grandchild never wrote before cleanup')
                time.sleep(0.05)
            self.assertTrue(self._pid_alive(parent_pid),
                            'parent was not alive before cleanup')
            self.assertTrue(self._pid_alive(child_pid),
                            'grandchild was not alive before cleanup')
        finally:
            thread.join(timeout=10)
        self.assertFalse(thread.is_alive(), 'cycle did not finish')
        self.assertEqual(result['rc'], 124)
        self.assertTrue(self.campaign['cycles'][0]['timed_out'])
        self.assertTrue(self._wait_dead(parent_pid),
                        'parent process %d survived cleanup' % parent_pid)
        time.sleep(0.3)
        size = heartbeat.stat().st_size
        time.sleep(0.3)
        self.assertEqual(heartbeat.stat().st_size, size,
                         'grandchild %d kept writing after cleanup' % child_pid)
        self.assertTrue(self._wait_dead(child_pid),
                        'grandchild process %d survived cleanup' % child_pid)


if __name__ == '__main__':
    unittest.main()
