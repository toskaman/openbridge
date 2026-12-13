"""Degraded-mode pins: a store must never report success for a write that failed,
and a corrupt pending file reads as empty instead of crashing the CLI."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from src import cli
from src.fabric import atomic_write, ssdp


class PendingStoreDegradedTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        patcher = mock.patch.dict(os.environ, {'LOCALAPPDATA': self.folder.name})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.path = cli.pending_path()

    def test_corrupt_pending_file_reads_as_empty(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text('{not json', encoding='utf-8')
        self.assertEqual(cli.pending_load(), {})

    def test_fsync_failure_propagates_and_keeps_old_pending(self):
        cli.pending_save([{'id': 1}])
        before = self.path.read_text(encoding='utf-8')
        with mock.patch.object(atomic_write.os, 'fsync', side_effect=OSError(28, 'No space')):
            with self.assertRaises(OSError):
                cli.pending_save([{'id': 2}])
        self.assertEqual(self.path.read_text(encoding='utf-8'), before)
        self.assertEqual(list(self.path.parent.glob('*.tmp')), [])


class SsdpUnavailableTests(unittest.TestCase):
    def test_socket_failure_reports_unavailable_not_exception(self):
        class BrokenSock:
            def setsockopt(self, *a):
                pass

            def bind(self, a):
                raise OSError(49, 'cannot assign requested address')

            def close(self):
                pass

        out = ssdp.discover(0.5, sock_factory=BrokenSock, fetch=lambda loc, sc: None)
        self.assertEqual(out['status'], 'SSDP_UNAVAILABLE')
        self.assertEqual(out['devices'], [])


if __name__ == '__main__':
    unittest.main()
