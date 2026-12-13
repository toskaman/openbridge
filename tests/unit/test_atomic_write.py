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


if __name__ == '__main__':
    unittest.main()
