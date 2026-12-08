"""Planning invariants for the long-running soak runner."""
import signal
import subprocess
import unittest
from unittest import mock

from scripts.verify.nightly_soak import (campaign_status, cycle_record,
                                         f90_wall_seconds, full_cycle_due,
                                         reap_process, stop_process_tree)


class SoakPlanning(unittest.TestCase):
    def test_initial_full_pass_is_the_default(self):
        self.assertTrue(full_cycle_due(0, 1000, 0, 3600, False))

    def test_no_initial_full_delays_the_first_full_pass(self):
        self.assertFalse(full_cycle_due(0, 1000, 1000, 3600, True))
        self.assertFalse(full_cycle_due(0, 1000, 1000, 0, True))
        self.assertFalse(full_cycle_due(1, 2000, 1000, 3600, True))
        self.assertTrue(full_cycle_due(1, 4600, 1000, 3600, True))

    def test_periodic_full_pass_uses_the_last_completed_pass(self):
        self.assertFalse(full_cycle_due(2, 5000, 4000, 3600, False))
        self.assertTrue(full_cycle_due(3, 7600, 4000, 3600, False))

    def test_campaign_requires_complete_f90_evidence(self):
        metrics = {'config': {'wall_s': 3600}, 'shutdown': {'graceful': True}}
        self.assertEqual(campaign_status([], 0, metrics, 3600, 3601), 'PASS')
        self.assertEqual(campaign_status([], 0, None, 3600, 3601), 'FAIL')
        self.assertEqual(campaign_status([], 0, 'bad', 3600, 3601), 'FAIL')
        self.assertEqual(campaign_status([], 0, {'config': 'bad'}, 3600, 3601), 'FAIL')
        self.assertEqual(campaign_status([], 0, {'config': {'wall_s': 3599},
                                                 'shutdown': {'graceful': True}}, 3600, 3601), 'FAIL')
        self.assertEqual(campaign_status([], 0, {'config': {'wall_s': 3600},
                                                 'shutdown': {'graceful': False}}, 3600, 3601), 'FAIL')
        self.assertEqual(campaign_status([], 1, metrics, 3600, 3601), 'FAIL')
        self.assertEqual(campaign_status([{'n': 1}], 0, metrics, 3600, 3601), 'FAIL')
        self.assertEqual(campaign_status([], 0, metrics, 3600, 3599), 'FAIL')

    def test_f90_wall_seconds_tolerates_malformed_json(self):
        self.assertEqual(f90_wall_seconds({'config': {'wall_s': 1.5}}), 1.5)
        self.assertIsNone(f90_wall_seconds(None))
        self.assertIsNone(f90_wall_seconds('bad'))
        self.assertIsNone(f90_wall_seconds({'config': 'bad'}))
        self.assertIsNone(f90_wall_seconds({'config': {'wall_s': '1.5'}}))

    def test_cycle_record_keeps_the_captured_start(self):
        rec = cycle_record(4, False, '2026-12-08T00:00:00Z', 1.5, 0, 'cycle.log')
        self.assertEqual(rec['started_utc'], '2026-12-08T00:00:00Z')
        self.assertEqual((rec['kind'], rec['exit_code'], rec['timed_out']), ('targeted', 0, False))

    def test_windows_tree_kill_uses_taskkill(self):
        proc = mock.Mock(pid=123)
        proc.poll.return_value = None
        with mock.patch('scripts.verify.nightly_soak.os.name', 'nt'), \
                mock.patch('scripts.verify.nightly_soak.shutil.which', return_value='taskkill'), \
                mock.patch('scripts.verify.nightly_soak.subprocess.run') as run:
            run.return_value.returncode = 0
            self.assertIsNone(stop_process_tree(proc, mock.Mock()))
            self.assertEqual(run.call_args.args[0],
                             ['taskkill', '/F', '/T', '/PID', '123'])
            self.assertTrue(run.call_args.kwargs['timeout'] > 0)
        proc.kill.assert_called_once()

    def test_failed_tree_kill_is_reported_and_direct_process_is_killed(self):
        proc = mock.Mock(pid=123)
        proc.poll.return_value = None
        with mock.patch('scripts.verify.nightly_soak.os.name', 'nt'), \
                mock.patch('scripts.verify.nightly_soak.shutil.which', return_value='taskkill'), \
                mock.patch('scripts.verify.nightly_soak.subprocess.run') as run:
            run.return_value.returncode = 5
            self.assertIn('taskkill exit 5', stop_process_tree(proc, mock.Mock()))
        proc.kill.assert_called_once()

    def test_taskkill_timeout_is_reported(self):
        proc = mock.Mock(pid=123)
        proc.poll.return_value = None
        with mock.patch('scripts.verify.nightly_soak.os.name', 'nt'), \
                mock.patch('scripts.verify.nightly_soak.shutil.which', return_value='taskkill'), \
                mock.patch('scripts.verify.nightly_soak.subprocess.run',
                           side_effect=subprocess.TimeoutExpired('taskkill', 30)):
            self.assertIn('taskkill timeout', stop_process_tree(proc, mock.Mock()))
        proc.kill.assert_called_once()

    def test_posix_tree_kill_uses_the_process_group(self):
        proc = mock.Mock(pid=123)
        proc.poll.return_value = 0
        fake_os = mock.Mock(name='posix')
        fake_os.name = 'posix'
        fake_os.getpgid.return_value = 7
        fake_signal = mock.Mock(SIGKILL=9)
        with mock.patch('scripts.verify.nightly_soak.os', fake_os), \
                mock.patch('scripts.verify.nightly_soak.signal', fake_signal):
            self.assertIsNone(stop_process_tree(proc, mock.Mock()))
        fake_os.killpg.assert_called_once_with(7, 9)
        proc.kill.assert_not_called()

    def test_reap_process_reports_cleanup_and_waits(self):
        proc = mock.Mock()
        with mock.patch('scripts.verify.nightly_soak.stop_process_tree',
                        return_value='taskkill exit 5') as tree:
            self.assertEqual(reap_process(proc, mock.Mock()), 'taskkill exit 5')
        tree.assert_called_once()
        proc.wait.assert_called_once_with(timeout=30)

    def test_reap_process_kills_when_wait_times_out(self):
        proc = mock.Mock()
        proc.wait.side_effect = [subprocess.TimeoutExpired('wait', 30), 0]
        with mock.patch('scripts.verify.nightly_soak.stop_process_tree', return_value=None):
            self.assertIsNone(reap_process(proc, mock.Mock()))
        proc.kill.assert_called_once()
        self.assertEqual(proc.wait.call_count, 2)


if __name__ == '__main__':
    unittest.main()