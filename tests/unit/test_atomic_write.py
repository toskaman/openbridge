"""Shared atomic replace: transient Windows contention is retried, persistent refusal propagates.

Deterministic counterpart of the two-writer voice test (#337): instead of racing real
processes, os.replace is stubbed to refuse a bounded number of times.
"""

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from src.fabric import atomic_write


class AtomicReplaceTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.target = Path(self.folder.name) / 'store.json'
        self.tmp = Path(self.folder.name) / 'store.json.tmp'
        self.tmp.write_text('payload', encoding='utf-8')

    def test_retries_after_transient_refusals(self):
        real_replace = os.replace
        calls = []

        def flaky(src, dst):
            calls.append(1)
            if len(calls) <= 2:
                raise PermissionError(13, 'Access is denied')
            return real_replace(src, dst)

        with mock.patch.object(atomic_write.os, 'replace', flaky):
            atomic_write.replace_with_retry(self.tmp, self.target, attempts=5, delay_s=0)
        self.assertEqual(len(calls), 3)
        self.assertEqual(self.target.read_text(encoding='utf-8'), 'payload')

    def test_persistent_refusal_propagates_after_bounded_attempts(self):
        calls = []

        def always_refused(src, dst):
            calls.append(1)
            raise PermissionError(13, 'Access is denied')

        with mock.patch.object(atomic_write.os, 'replace', always_refused):
            with self.assertRaises(OSError):
                atomic_write.replace_with_retry(self.tmp, self.target, attempts=3, delay_s=0)
        self.assertEqual(len(calls), 3)
        self.assertFalse(self.target.exists())


class AtomicWriteDurabilityTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.dir = Path(self.folder.name)

    def test_write_atomic_roundtrip_creates_parent(self):
        target = self.dir / 'deep' / 'store.json'
        atomic_write.write_atomic(target, b'payload')
        self.assertEqual(target.read_bytes(), b'payload')

    def test_write_text_atomic_roundtrip(self):
        target = self.dir / 'store.json'
        atomic_write.write_text_atomic(target, 'héllo', encoding='utf-8')
        self.assertEqual(target.read_text(encoding='utf-8'), 'héllo')

    def test_fsync_file_before_replace_and_directory_after_on_posix(self):
        events = []
        real_fsync, real_replace = os.fsync, os.replace

        def fsync(fd):
            events.append('fsync')
            return real_fsync(fd)

        def replace(src, dst):
            events.append('replace')
            return real_replace(src, dst)

        with mock.patch.object(atomic_write.os, 'fsync', fsync), \
                mock.patch.object(atomic_write.os, 'replace', replace):
            atomic_write.write_atomic(self.dir / 'store.json', b'x')
        self.assertEqual(events[0], 'fsync')
        self.assertLess(events.index('fsync'), events.index('replace'))
        if os.name != 'nt':
            last_fsync = len(events) - 1 - events[::-1].index('fsync')
            self.assertGreater(last_fsync, events.index('replace'))

    def test_failed_replace_keeps_old_content_and_no_temp_left(self):
        target = self.dir / 'store.json'
        target.write_bytes(b'old')
        with mock.patch.object(atomic_write.os, 'replace', side_effect=PermissionError(13, 'denied')):
            with self.assertRaises(OSError):
                atomic_write.write_atomic(target, b'new')
        self.assertEqual(target.read_bytes(), b'old')
        self.assertEqual(list(self.dir.glob('*.tmp')), [])

    def test_fsync_failure_keeps_old_content_and_no_temp_left(self):
        target = self.dir / 'store.json'
        target.write_bytes(b'old')
        with mock.patch.object(atomic_write.os, 'fsync', side_effect=OSError(28, 'No space')):
            with self.assertRaises(OSError):
                atomic_write.write_atomic(target, b'new')
        self.assertEqual(target.read_bytes(), b'old')
        self.assertEqual(list(self.dir.glob('*.tmp')), [])


class AtomicWriteGuardTests(unittest.TestCase):
    def test_no_unguarded_replace_with_retry_callers_in_src(self):
        # Every replace_with_retry caller outside the helper itself must go through a
        # durable path: its own fsync (state_store) or the write_atomic helpers.
        root = Path(__file__).resolve().parents[2]
        offenders = []
        for path in sorted((root / 'src').rglob('*.py')):
            text = path.read_text(encoding='utf-8')
            if 'replace_with_retry(' in text and 'def replace_with_retry' not in text:
                if 'fsync' not in text and 'write_atomic' not in text:
                    offenders.append(str(path.relative_to(root)).replace('\\', '/'))
        self.assertEqual(offenders, [])


if __name__ == '__main__':
    unittest.main()
