"""Simulated 3600 s Shelly H&T Gen3 cadence verification using a virtual clock."""
import json
import unittest
from datetime import datetime, timedelta, timezone

from scripts.verify import shelly_cadence as SC
from src.adapters.shelly_ht_g3 import ShellyHtG3Sleeping
from src.adapters.shelly_ht_g3_emulator import ShellyHtG3Emulator

USB_TTL_S = 900.0
BATTERY_TTL_S = 9000.0


class VirtualClock:
    def __init__(self, start_utc=None):
        self.now_s = 0.0
        self.start_utc = start_utc or datetime(2026, 12, 12, 10, 0, 0, tzinfo=timezone.utc)

    def monotonic(self):
        return self.now_s

    def sleep(self, seconds):
        self.now_s += float(seconds)

    def utc_now(self):
        dt = self.start_utc + timedelta(seconds=self.now_s)
        return dt.isoformat(timespec='seconds').replace('+00:00', 'Z')


class SimulatedShellyPoller:
    """Bridges a virtual clock and ShellyHtG3Emulator to shelly_cadence.run_capture()."""

    def __init__(self, emulator, clock, wake_windows, ttl_s=USB_TTL_S):
        self.emulator = emulator
        self.clock = clock
        self.wake_windows = list(wake_windows)
        self.ttl_s = float(ttl_s)
        self._last_facts = None
        self._last_live_s = None
        self._last_seen_utc = None

    def _is_awake(self, t):
        return any(start <= t < end for start, end in self.wake_windows)

    def read(self):
        t = self.clock.monotonic()
        if self._is_awake(t):
            self.emulator.wake()
        else:
            self.emulator.sleep()

        try:
            values = self.emulator.read()
            info = self.emulator.read_device_info()
        except ShellyHtG3Sleeping:
            if self._last_facts is None:
                return {}
            age = int(round(t - self._last_live_s))
            cached = dict(self._last_facts)
            cached['sleep_state'] = 'sleeping'
            cached['reading_age_s'] = age
            cached['freshness'] = 'fresh' if age <= self.ttl_s else 'stale'
            cached['last_seen_utc'] = self._last_seen_utc
            return cached

        utc = self.clock.utc_now()
        facts = dict(values)
        facts['model'] = info.get('model') or self.emulator.model
        facts['firmware'] = info.get('firmware') or self.emulator.firmware
        facts['source_transport'] = 'http_rpc'
        facts['sleep_state'] = 'awake'
        facts['reading_age_s'] = 0
        facts['freshness'] = 'fresh'
        facts['last_seen_utc'] = utc
        self._last_facts = dict(facts)
        self._last_live_s = t
        self._last_seen_utc = utc
        return facts


class ShellyCadenceSimulatedTests(unittest.TestCase):
    def test_usb_powered_3600s_12_wakes_unconditional_reporting(self):
        clock = VirtualClock()
        emu = ShellyHtG3Emulator(
            external_power=True,
            firmware='1.4.5',
            temperature_c=21.4,
            humidity_pct=48.5,
            sleeping=True,
        )
        # 12 wake windows at 300 s spacing (t = 150, 450, ..., 3450), each open for 40 s
        # so the 30 s poller sees a live read and a repeated live read in the same wake window.
        wakes = [(150.0 + i * 300.0, 190.0 + i * 300.0) for i in range(12)]
        poller = SimulatedShellyPoller(emu, clock, wakes, ttl_s=USB_TTL_S)

        receipt = SC.run_capture(
            poller.read,
            duration_s=3600.0,
            interval_s=30.0,
            clock=clock.monotonic,
            sleep=clock.sleep,
            utc_now=clock.utc_now,
            commit='simulated-usb-1.4.5',
        )

        self.assertEqual(receipt['result'], 'PASS')
        self.assertEqual(SC.exit_code(receipt), 0)
        self.assertEqual(receipt['reasons'], [])
        self.assertEqual(receipt['device'], {'model': 'S3SN-0U12A', 'firmware': '1.4.5'})
        self.assertEqual(receipt['run']['reports'], 12)
        self.assertEqual(receipt['run']['empty_polls'], 5)
        self.assertGreater(receipt['run']['sleeping_polls'], 0)
        self.assertEqual(receipt['run']['repeated_live_reads_ignored'], 12)
        self.assertEqual(receipt['gaps_s'], [300.0] * 11)
        self.assertEqual(receipt['metrics']['median_s'], 300.0)
        self.assertEqual(receipt['metrics']['start_gap_s'], 150.0)
        self.assertEqual(receipt['metrics']['end_gap_s'], 150.0)
        self.assertEqual(receipt['metrics']['max_s'], 300.0)

        # Constant temperature and humidity across all 12 reports proves unconditional 5-min USB reporting.
        temps = {r['values']['temperature_c'] for r in receipt['reports']}
        hums = {r['values']['humidity_pct'] for r in receipt['reports']}
        ext_pwr = {r['values']['external_power'] for r in receipt['reports']}
        self.assertEqual(temps, {21.4})
        self.assertEqual(hums, {48.5})
        self.assertEqual(ext_pwr, {True})

        # Privacy scrub check: no IP, MAC, device_id, or SSID leaks into the receipt.
        self.assertEqual(SC._privacy_violations(receipt), [])
        dumped = json.dumps(receipt)
        for secret in (emu.mac, emu.sta_ip, emu.device_id, 'lab-lan'):
            self.assertNotIn(secret, dumped)

    def test_no_fabricated_readings_during_sleep_and_usb_15min_ttl(self):
        clock = VirtualClock()
        emu = ShellyHtG3Emulator(
            external_power=True,
            firmware='1.4.5',
            temperature_c=22.0,
            humidity_pct=45.0,
            sleeping=True,
        )
        poller = SimulatedShellyPoller(emu, clock, wake_windows=[(150.0, 170.0)], ttl_s=USB_TTL_S)

        # Before first wake, sleeping sensor yields empty mapping (no fabricated telemetry).
        self.assertEqual(poller.read(), {})

        # First wake captures a live fresh reading.
        clock.sleep(150.0)
        live = poller.read()
        self.assertEqual(live['sleep_state'], 'awake')
        self.assertEqual(live['reading_age_s'], 0)
        self.assertEqual(live['freshness'], 'fresh')
        self.assertEqual(live['temperature_c'], 22.0)

        # Mutate emulator temperature while sleeping: poller must NOT fabricate or read while asleep.
        emu.temperature_c = 28.5
        clock.sleep(899.0)
        sleeping_fresh = poller.read()
        self.assertEqual(sleeping_fresh['sleep_state'], 'sleeping')
        self.assertEqual(sleeping_fresh['reading_age_s'], 899)
        self.assertEqual(sleeping_fresh['freshness'], 'fresh')
        self.assertEqual(sleeping_fresh['temperature_c'], 22.0)

        # Past the 15-minute (900 s) USB TTL, cached reading transitions to stale.
        clock.sleep(2.0)
        sleeping_stale = poller.read()
        self.assertEqual(sleeping_stale['sleep_state'], 'sleeping')
        self.assertEqual(sleeping_stale['reading_age_s'], 901)
        self.assertEqual(sleeping_stale['freshness'], 'stale')
        self.assertEqual(sleeping_stale['temperature_c'], 22.0)

    def test_battery_fallback_comparison_fails_usb_cadence(self):
        clock = VirtualClock()
        emu = ShellyHtG3Emulator(
            external_power=False,
            firmware='1.4.5',
            temperature_c=21.4,
            humidity_pct=48.5,
            battery_pct=88,
            battery_v=5.40,
            sleeping=True,
        )
        # On battery with constant temperature/humidity, sensor only reports once in an hour.
        poller = SimulatedShellyPoller(emu, clock, wake_windows=[(150.0, 170.0)], ttl_s=BATTERY_TTL_S)

        receipt = SC.run_capture(
            poller.read,
            duration_s=3600.0,
            interval_s=30.0,
            clock=clock.monotonic,
            sleep=clock.sleep,
            utc_now=clock.utc_now,
            commit='simulated-battery-1.4.5',
        )

        self.assertEqual(receipt['result'], 'FAIL')
        self.assertEqual(SC.exit_code(receipt), 1)
        self.assertEqual(receipt['run']['reports'], 1)
        self.assertIn('reports', receipt['reasons'])
        self.assertIn('largest_gap', receipt['reasons'])
        self.assertIn('usb_power', receipt['reasons'])
        self.assertEqual(SC._privacy_violations(receipt), [])


if __name__ == '__main__':
    unittest.main()
