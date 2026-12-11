"""Shelly cadence bench: 5-minute acceptance and JSON receipt without hardware."""
import contextlib
import io
import json
import re
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'scripts' / 'verify'))
import shelly_cadence as C  # noqa: E402
from src.adapters.shelly_ht_g3_emulator import ShellyHtG3Emulator  # noqa: E402

START = datetime(2026, 12, 12, tzinfo=timezone.utc)


def _iso(seconds):
    return (START + timedelta(seconds=seconds)).isoformat(timespec='seconds').replace('+00:00', 'Z')


class FakeTime:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t

    def sleep(self, seconds):
        self.t += float(seconds)

    def utc_now(self):
        return _iso(self.t)


class SyntheticSensor:
    """Reports at fixed times; a read is live for a short window after each report."""

    def __init__(self, clock, report_times, external_power=True, live_window_s=45.0):
        self.clock = clock
        self.report_times = list(report_times)
        self.external_power = bool(external_power)
        self.live_window_s = float(live_window_s)

    def read(self):
        now = self.clock()
        past = [stamp for stamp in self.report_times if stamp <= now]
        if not past:
            return {}
        last = past[-1]
        age = now - last
        live = age <= self.live_window_s
        return {
            'temperature_c': 20.8,
            'humidity_pct': 52.5,
            'battery_pct': 0,
            'battery_v': 0.01,
            'external_power': self.external_power,
            'firmware': '1.4.5',
            'model': 'S3SN-0U12A',
            'reading_age_s': 0 if live else int(age),
            'last_seen_utc': _iso(last),
            'freshness': 'fresh' if age <= 900 else 'stale',
            'sleep_state': 'awake' if live else 'sleeping_cached',
            'source_transport': 'http_rpc',
        }


def capture(report_times, *, duration_s=3600.0, external_power=True, live_window_s=45.0):
    clock = FakeTime()
    sensor = SyntheticSensor(clock, report_times, external_power, live_window_s)
    return C.run_capture(sensor.read, duration_s=duration_s, interval_s=30.0, clock=clock,
                         sleep=clock.sleep, utc_now=clock.utc_now, commit='test-commit')


class CadenceAcceptanceTests(unittest.TestCase):
    def test_300_second_reports_pass_and_write_a_json_receipt(self):
        receipt = capture(range(0, 3600, 300))
        self.assertEqual(receipt['result'], 'PASS', receipt['reasons'])
        self.assertEqual(receipt['run']['reports'], 12)
        self.assertEqual(receipt['metrics']['median_s'], 300.0)
        self.assertEqual(receipt['metrics']['max_s'], 300.0)
        self.assertEqual(receipt['metrics']['end_gap_s'], 300.0)
        self.assertEqual(receipt['device'], {'model': 'S3SN-0U12A', 'firmware': '1.4.5'})
        self.assertEqual(receipt['commit'], 'test-commit')
        self.assertTrue(all(check['pass'] for check in receipt['checks']), receipt['checks'])
        text = json.dumps(receipt)
        self.assertNotIn('192.168.', text)
        self.assertNotIn('"host"', text)
        self.assertIsNone(re.search(r'\b[0-9A-Fa-f]{2}(?::[0-9A-Fa-f]{2}){5}\b', text))

        with tempfile.TemporaryDirectory() as tmp:
            path = C.write_receipt(Path(tmp) / 'nested' / 'receipt.json', receipt)
            saved = path.read_text(encoding='utf-8')
            self.assertTrue(saved.endswith('\n'))
            self.assertEqual(json.loads(saved)['result'], 'PASS')

    def test_slow_median_fails_the_five_minute_window(self):
        receipt = capture(range(0, 4000, 400))
        self.assertEqual(receipt['result'], 'FAIL')
        self.assertIn('median_interval', receipt['reasons'])
        self.assertEqual(receipt['metrics']['median_s'], 400.0)

    def test_gap_over_ten_minutes_fails(self):
        times = [0] + [700 + 300 * i for i in range(10)]
        receipt = capture(times, duration_s=3600)
        self.assertEqual(receipt['result'], 'FAIL')
        self.assertIn('largest_gap', receipt['reasons'])
        self.assertEqual(receipt['metrics']['max_s'], 700.0)
        self.assertEqual(receipt['metrics']['median_s'], 300.0)

    def test_short_window_fails_even_with_ten_reports(self):
        receipt = capture(range(0, 3000, 300), duration_s=3000)
        self.assertEqual(receipt['result'], 'FAIL')
        self.assertIn('window', receipt['reasons'])
        self.assertEqual(receipt['run']['reports'], 10)

    def test_silent_tail_gap_fails(self):
        receipt = capture(range(0, 3000, 300), duration_s=3600)
        self.assertEqual(receipt['result'], 'FAIL')
        self.assertIn('largest_gap', receipt['reasons'])
        self.assertEqual(receipt['metrics']['end_gap_s'], 900.0)
        self.assertEqual(receipt['metrics']['max_s'], 900.0)

    def test_silent_start_gap_fails(self):
        receipt = capture([900 + 300 * i for i in range(10)], duration_s=3600)
        self.assertEqual(receipt['result'], 'FAIL')
        self.assertIn('largest_gap', receipt['reasons'])
        self.assertEqual(receipt['metrics']['start_gap_s'], 900.0)
        self.assertEqual(receipt['metrics']['max_s'], 900.0)

    def test_battery_power_fails_the_usb_run(self):
        receipt = capture(range(0, 3600, 300), external_power=False)
        self.assertEqual(receipt['result'], 'FAIL')
        self.assertIn('usb_power', receipt['reasons'])

    def test_no_report_is_skipped_never_a_pass(self):
        receipt = capture([])
        self.assertEqual(receipt['result'], 'SKIPPED')
        self.assertIn('no_reports', receipt['reasons'])
        self.assertEqual(C.exit_code(receipt), 2)
        checks = {check['check']: check for check in receipt['checks']}
        for name in ('fresh_reports', 'live_reads', 'usb_power'):
            self.assertFalse(checks[name]['pass'], name)

    def test_all_read_errors_fail_instead_of_looking_absent(self):
        clock = FakeTime()

        def read():
            raise OSError('HTTP 500')

        receipt = C.run_capture(read, duration_s=0, interval_s=1, clock=clock,
                                sleep=clock.sleep, utc_now=clock.utc_now)
        self.assertEqual(receipt['result'], 'FAIL')
        self.assertEqual(receipt['reasons'], ['read_errors'])
        self.assertEqual(receipt['run']['read_errors'], 1)

    def test_repeated_live_reads_in_one_wake_window_count_once(self):
        receipt = capture(range(0, 3600, 300), live_window_s=120.0)
        self.assertEqual(receipt['run']['reports'], 12)
        self.assertEqual(receipt['run']['repeated_live_reads_ignored'], 48)
        self.assertEqual(receipt['result'], 'PASS', receipt['reasons'])

    def test_interrupt_marks_the_run_incomplete(self):
        clock = FakeTime()
        sensor = SyntheticSensor(clock, range(0, 3600, 300))
        calls = []

        def read():
            calls.append(1)
            if len(calls) == 5:
                raise KeyboardInterrupt
            return sensor.read()

        receipt = C.run_capture(read, duration_s=3600, interval_s=30, clock=clock,
                                sleep=clock.sleep, utc_now=clock.utc_now)
        self.assertTrue(receipt['run']['interrupted'])
        self.assertEqual(receipt['result'], 'FAIL')
        self.assertIn('completed', receipt['reasons'])

    def test_privacy_scan_names_paths_without_the_value(self):
        self.assertEqual(C._privacy_violations({'host': '192.168.1.5'}), ['host'])
        self.assertEqual(C._privacy_violations({'nested': {'mac': 'AA:BB:CC:DD:EE:FF'}}),
                         ['nested.mac'])
        self.assertEqual(C._privacy_violations({'observed_utc': '2026-12-12T00:00:00Z'}), [])

    def test_exit_codes(self):
        self.assertEqual(C.exit_code({'result': 'PASS'}), 0)
        self.assertEqual(C.exit_code({'result': 'FAIL'}), 1)
        self.assertEqual(C.exit_code({'result': 'SKIPPED'}), 2)


class LoopbackCliTests(unittest.TestCase):
    def test_main_reads_the_adapter_and_prints_a_receipt(self):
        emu = ShellyHtG3Emulator()
        server = emu.serve_http(host='127.0.0.1', port=0)
        try:
            port = server.server_address[1]
            with contextlib.redirect_stdout(io.StringIO()) as out:
                rc = C.main(['--host', '127.0.0.1', '--port', str(port),
                             '--duration', '0', '--interval', '1'])
        finally:
            server.shutdown()
            server.server_close()

        receipt = json.loads(out.getvalue())
        self.assertEqual(rc, 1)
        self.assertEqual(receipt['result'], 'FAIL')
        self.assertEqual(receipt['run']['reports'], 1)
        self.assertEqual(receipt['device'], {'model': 'S3SN-0U12A', 'firmware': '1.4.4'})
        self.assertIn('reports', receipt['reasons'])
        self.assertNotIn('127.0.0.1', out.getvalue())


if __name__ == '__main__':
    unittest.main()
