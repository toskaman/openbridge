"""The chain that scores a fine-tune must wait for a duration, not for a count of polls.

The v5 chain gave up while the trainer was still running. A poll count is not a duration, so the wait now
reads the clock: these tests replay a long run on a fake clock, which takes milliseconds.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'dev' / 'ai_training'))

import wait_for_run as W  # noqa: E402


class Clock:
    def __init__(self):
        self.t = 0.0

    def now(self):
        return self.t

    def sleep(self, seconds):
        self.t += seconds


class AppearsAt:
    """A run folder whose marker file shows up at `at` seconds on the clock, or never when `at` is None."""

    def __init__(self, clock, at=None):
        self.clock = clock
        self.at = at

    def exists(self):
        return self.at is not None and self.clock.t >= self.at


class Budget(unittest.TestCase):
    def test_waits_through_a_fourteen_hour_run(self):
        clock = Clock()
        found, waited = W.wait_for(AppearsAt(clock, 14 * 3600), 24 * 3600, 120, clock.now, clock.sleep)
        self.assertTrue(found)
        self.assertGreaterEqual(waited, 14 * 3600)

    def test_gives_up_only_when_the_budget_ends(self):
        clock = Clock()
        found, waited = W.wait_for(AppearsAt(clock), 24 * 3600, 120, clock.now, clock.sleep)
        self.assertFalse(found)
        self.assertGreater(waited, 24 * 3600)

    def test_the_interval_does_not_change_the_budget(self):
        for interval in (1, 300):
            clock = Clock()
            found, waited = W.wait_for(AppearsAt(clock), 3600, interval, clock.now, clock.sleep)
            self.assertFalse(found, interval)
            self.assertGreater(waited, 3600, interval)

    def test_the_default_budget_outlasts_a_fourteen_hour_run(self):
        self.assertGreater(W.DEFAULT_MAX_HOURS * 3600, 14 * 3600)

    def test_an_existing_file_returns_at_once(self):
        clock = Clock()
        self.assertEqual(W.wait_for(AppearsAt(clock, 0), 24 * 3600, 120, clock.now, clock.sleep), (True, 0))

    def test_a_nonpositive_interval_is_refused(self):
        with self.assertRaises(SystemExit):
            W.main(['--out', 'nowhere', '--interval', '0'])
        with self.assertRaises(SystemExit):
            W.main(['--out', 'nowhere', '--max-hours', '-1'])


if __name__ == '__main__':
    unittest.main()
