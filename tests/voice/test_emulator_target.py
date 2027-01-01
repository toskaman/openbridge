"""Exercise the Android test runner's device checks without an ADB connection."""
from pathlib import Path
import unittest
from unittest.mock import patch

from dev.stt_wake_emulator import run_check


class EmulatorTarget(unittest.TestCase):
    @patch('dev.stt_wake_emulator.subprocess.check_output')
    def test_refuse_non_emulator_before_adb(self, adb):
        for serial in ('', 'device', '127.0.0.1:5555', 'emulator-5554 extra'):
            with self.assertRaises(SystemExit):
                run_check(Path('sdk'), serial, Path('classes.dex'))
        adb.assert_not_called()

    @patch('dev.stt_wake_emulator.subprocess.check_output', return_value='0')
    def test_require_qemu_before_writing(self, adb):
        with self.assertRaises(SystemExit):
            run_check(Path('sdk'), 'emulator-5554', Path('classes.dex'))
        adb.assert_called_once()
        self.assertEqual(adb.call_args.args[0][1:], ['-s', 'emulator-5554', 'shell', 'getprop', 'ro.kernel.qemu'])

    @patch('dev.stt_wake_emulator.subprocess.check_output', side_effect=['1', '/data/local/tmp/wake-../escape'])
    def test_refuse_unexpected_directory(self, adb):
        with self.assertRaises(SystemExit):
            run_check(Path('sdk'), 'emulator-5554', Path('classes.dex'))
        self.assertEqual(adb.call_count, 2)
