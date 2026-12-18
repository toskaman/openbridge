"""Rotating log: bounded size, tee capture of prints, idempotent install.


Contract (docs/MONETISATION.md point 4): the server process writes to a
rotating file capped at max_bytes * (backup_count + 1) so a mini-PC disk is
never filled by logs, prints are captured too (the server prints instead of
logging), OPENBRIDGE_LOG=0 disables everything, and installing twice is a
no-op.
"""
import logging
from logging.handlers import RotatingFileHandler
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

from src.runtime import rotating_log as rl


class RotatingLogTests(unittest.TestCase):
    def setUp(self):
        rl.uninstall_rotating_log()  # never inherit a tee another test installed in this process
        self.tmp = Path(tempfile.mkdtemp(prefix="ob-log-test-"))
        self.path = self.tmp / "logs" / "openbridge.log"
        self.handlers = []

    def tearDown(self):
        rl.uninstall_rotating_log()
        for handler in self.handlers:
            logging.getLogger().removeHandler(handler)
            handler.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_rollover_bounds_total_size_and_keeps_newest(self):
        handler = rl.configure_rotating_log(self.path, max_bytes=300, backup_count=2)
        self.handlers.append(handler)
        log = logging.getLogger("openbridge.test.rollover")
        self.addCleanup(log.setLevel, logging.NOTSET)
        log.setLevel(logging.INFO)
        log.propagate = True
        for i in range(40):
            log.info("line-%02d-%s", i, "x" * 40)
        handler.flush()
        self.assertTrue(self.path.exists())
        self.assertTrue(Path(str(self.path) + ".1").exists())
        total = sum(p.stat().st_size for p in self.tmp.rglob("openbridge.log*"))
        self.assertLessEqual(total, 300 * 3 + 400)
        newest = self.path.read_text(encoding="utf-8", errors="replace")
        self.assertIn("line-39-", newest)

    def test_tee_captures_prints_to_file_and_stdout(self):
        handler = rl.install_rotating_log(self.tmp, environ={"OPENBRIDGE_LOG_FILE": str(self.path)})
        self.assertIsInstance(handler, RotatingFileHandler)
        self.assertEqual(handler.baseFilename, str(self.path))
        print("tee-marker-12345", flush=True)
        handler.flush()
        lines = self.path.read_text(encoding="utf-8", errors="replace").splitlines()
        marker_lines = [line for line in lines if "tee-marker-12345" in line]
        self.assertEqual(len(marker_lines), 1, lines)
        self.assertIn("INFO", marker_lines[0])

    def test_install_is_idempotent(self):
        first = rl.install_rotating_log(self.tmp, environ={"OPENBRIDGE_LOG_FILE": str(self.path)})
        tee1 = sys.stdout
        second = rl.install_rotating_log(self.tmp, environ={"OPENBRIDGE_LOG_FILE": str(self.path)})
        self.assertIs(first, second)
        self.assertIs(sys.stdout, tee1)

    def test_disabled_by_env(self):
        before = sys.stdout
        result = rl.install_rotating_log(self.tmp, environ={"OPENBRIDGE_LOG": "0"})
        self.assertIsNone(result)
        self.assertIs(sys.stdout, before)

    def test_invalid_env_numbers_fall_back_to_defaults(self):
        handler = rl.install_rotating_log(self.tmp, environ={
            "OPENBRIDGE_LOG_FILE": str(self.path),
            "OPENBRIDGE_LOG_MAX_BYTES": "abc",
            "OPENBRIDGE_LOG_BACKUPS": "-3",
        })
        self.assertIsInstance(handler, RotatingFileHandler)
        self.assertEqual(handler.maxBytes, rl.DEFAULT_MAX_BYTES)
        self.assertEqual(handler.backupCount, rl.DEFAULT_BACKUPS)

    def test_uninstall_restores_streams(self):
        before_out, before_err = sys.stdout, sys.stderr
        rl.install_rotating_log(self.tmp, environ={"OPENBRIDGE_LOG_FILE": str(self.path)})
        self.assertTrue(rl.uninstall_rotating_log())
        self.assertIs(sys.stdout, before_out)
        self.assertIs(sys.stderr, before_err)
        self.assertFalse(rl.uninstall_rotating_log())


if __name__ == "__main__":
    unittest.main()
