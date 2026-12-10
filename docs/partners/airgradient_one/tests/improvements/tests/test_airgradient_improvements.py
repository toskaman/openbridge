# SPDX-License-Identifier: Apache-2.0
"""Executable evidence for the AirGradient ONE improvement dossier (audit/improvements).

Each test pins one measured property of the integration as it exists at
commit 180c975366fb4fd455040ba45a82c775847ab527. They are not behavioural
requirements: they make the numbers quoted in AUDIT.md reproducible and they
fail loudly when the code drifts (for example when a shared poll cache or a
wider hysteresis band lands).

Run from the repository root:
    cd <repo> && PYTHONPATH=. PYTHONDONTWRITEBYTECODE=1 \
        python -m pytest <abs path>/test_airgradient_improvements.py -q -p no:cacheprovider

Nothing here touches a physical device: every measurement uses the in-repo
emulator or a loopback socket and is therefore labelled SIMULATED_LOOPBACK.
"""
import importlib.util
import json
import os
import sys
import threading
import unittest
from http.server import ThreadingHTTPServer

_REPO = os.environ.get('OPENBRIDGE_ROOT') or r'E:/Hackatons/OpenBridge/OpenBridge'
if _REPO not in sys.path:
    sys.path.insert(0, _REPO)

from src import airquality
from src.adapters import airgradient_one as ag
from src.adapters.airgradient_one_emulator import AirgradientOneEmulator
from src.fabric import discovery
from src.fabric.contracts import opaque
from src.fabric.registry import Registry

_TOOLS = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools')
_spec = importlib.util.spec_from_file_location('ag_measure', os.path.join(_TOOLS, 'measure.py'))
measure = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(measure)


class PollingEconomy(unittest.TestCase):
    """How many HTTP requests the runtime loop asks the ESP32-C3 to serve."""

    def test_one_read_per_poll_at_documented_intervals(self):
        for poll_s, expected in ((15, 240), (30, 120), (60, 60)):
            with self.subTest(poll_s=poll_s):
                got = measure.requests_per_hour(poll_s)['device_reads_per_hour']
                self.assertEqual(got, expected,
                                 'poll_s=%d should give %d reads/h, got %d' % (poll_s, expected, got))

    def test_default_interval_is_fifteen_seconds_not_thirty(self):
        self.assertEqual(airquality.DEFAULT_CONFIG['poll_s'], 15)
        self.assertEqual(airquality.LIMITS['poll_s'], (5, 120))

    def test_poll_loop_has_no_backoff_after_a_failed_read(self):
        """A failing read costs the same wall clock as a good one: fixed sleep, no growth."""
        state = {'t': 0.0}
        calls = {'n': 0}

        def reader(_host):
            calls['n'] += 1
            raise ag.AirgradientOneError('boom')

        mon = airquality.AirQualityMonitor(
            config_path='C:/nonexistent/airquality.json',
            reader=reader,
            discover=lambda: '127.0.0.1',
            clock=lambda: state['t'],
        )
        mon.config['host'] = '127.0.0.1'
        mon.config['poll_s'] = 15

        class Stop:
            def is_set(self):
                return state['t'] >= 3600.0

            def wait(self, seconds):
                state['t'] += float(seconds)

        mon._stop = Stop()
        mon._run()
        self.assertEqual(calls['n'], 240, 'a fixed 15 s retry means 240 failing reads per hour')


class WireCost(unittest.TestCase):
    """What one poll costs on the wire, measured on a loopback capture socket."""

    @classmethod
    def setUpClass(cls):
        cls.wire = measure.wire_cost()

    def test_every_poll_opens_a_new_tcp_connection(self):
        self.assertEqual(self.wire['connections_per_request'], 1.0,
                         'urllib.request without a pool: one handshake per poll')

    def test_wire_bytes_per_poll(self):
        self.assertAlmostEqual(self.wire['bytes_on_wire_per_poll'], 462.0, delta=1.0)
        self.assertEqual(self.wire['response_body_bytes_per_poll'], 292.0)
        self.assertAlmostEqual(self.wire['request_head_bytes_per_poll'], 98.0, delta=1.0)

    def test_payload_sizes(self):
        sizes = measure.payload_sizes()
        self.assertEqual(sizes['measures_current_json_bytes'], 292)
        self.assertEqual(sizes['measures_current_keys'], 17)
        self.assertEqual(sizes['config_json_bytes'], 219)


class WriteAmplification(unittest.TestCase):
    """One reversible setting costs more than one device request."""

    def test_set_and_undo_read_back_up_to_eighteen_configs(self):
        r = measure.write_amplification(defer_reads=3)
        self.assertTrue(r['set_verified'])
        self.assertTrue(r['undo_exact'])
        self.assertEqual(r['max_config_reads_per_settle'], 18)
        self.assertEqual(r['total_requests_for_set_and_undo'], 12)
        self.assertEqual(r['requests_for_one_setting_change'],
                         {'GET /config': 10, 'PUT /config': 2})

    def test_settle_constants_are_the_ones_measured(self):
        self.assertEqual(ag.SETTLE_S, 0.8)
        self.assertEqual(ag.POLL_INTERVAL_S, 0.05)
        self.assertGreaterEqual(int(ag.SETTLE_S / ag.POLL_INTERVAL_S), 16,
                                'the settle loop can poll /config 16 times before it gives up')


class AlertHysteresis(unittest.TestCase):
    """The spoken-alert dead band and its cost on an oscillating signal."""

    def test_release_band_is_five_percent(self):
        band = measure.hysteresis_band()
        self.assertEqual(band['co2_band_ppm'], 75.0)
        self.assertEqual(band['pm25_band_ugm3'], 25.0)
        self.assertFalse(band['probe_still_held']['held_at_1425.0'], 'the band is exclusive')
        self.assertTrue(band['probe_still_held']['held_at_1425.1'])

    def test_oscillating_signal_is_spoken_twice_as_often_as_the_repeat_delay(self):
        flapping = measure.alert_flapping_events()
        self.assertEqual(flapping['spoken_events'], 30,
                         '30 sentences/hour for a +/-120 ppm signal at a 300 s repeat delay')

    def test_release_clears_the_clock_so_re_entry_speaks_at_once(self):
        state = {'t': 0.0}
        mon = airquality.AirQualityMonitor(config_path='C:/nonexistent/airquality.json',
                                           reader=lambda h: {}, clock=lambda: state['t'])
        mon.config['repeat_s'] = 300
        spoken = []
        for t, value in ((0, 1600.0), (15, 1600.0), (30, 1400.0), (45, 1600.0)):
            state['t'] = float(t)
            mon.metrics = {'rco2': value}
            mon.alerts, mon.held = airquality.evaluate(mon.metrics, mon.held)
            spoken.extend((t, a['level']) for a in mon.due_alerts())
        self.assertEqual(spoken, [(0, 'warning'), (45, 'warning')])


class DiscoveryIdentity(unittest.TestCase):
    """What mDNS a real AirGradient ONE actually publishes, and what it costs us."""

    @classmethod
    def setUpClass(cls):
        cls.ident = measure.mdns_identity()

    def test_device_txt_without_serialno_falls_back_to_hostname(self):
        self.assertEqual(self.ident['device_txt_identifiers'], ['mdns_host'])

    def test_fw_ver_and_model_are_not_ingested(self):
        self.assertEqual(self.ident['device_txt_observation_keys'], ['mdns_services'])
        self.assertEqual(self.ident['device_txt_label'], 'I-9PSL')

    def test_mdns_capability_status_is_still_unverified(self):
        self.assertEqual(self.ident['device_txt_capability_status'], ['IMPLEMENTED_UNVERIFIED'])

    def test_serial_case_mismatch_produces_two_identities(self):
        self.assertFalse(self.ident['keys_equal_when_case_differs'],
                         'discovery lowercases the TXT serial, ingest_airgradient_one does not')
        raw = 'ECDA3B1EAAF'
        self.assertEqual(opaque('airgradient_serial', raw.lower(), b's'),
                         opaque('airgradient_serial', raw.lower(), b's'))
        self.assertNotEqual(opaque('airgradient_serial', raw.lower(), b's'),
                            opaque('airgradient_serial', raw, b's'))

    def test_ingest_reports_unverified_even_for_real_hardware(self):
        from src.fabric.airgradient_one_ingest import ingest_airgradient_one

        class Dev:
            allow_writes = False

            def facts(self):
                return [{'name': 'pm02', 'value': 11, 'unit': 'ug/m3'}]

        reg = Registry()
        ingest_airgradient_one(reg, Dev(), b'salt', 'ecda3b1eaaaf', emulated=False)
        caps = next(iter(reg.devices.values()))['capabilities']
        self.assertEqual({c.status for c in caps.values()}, {'IMPLEMENTED_UNVERIFIED'})


class UnsupportedDeviceFeatures(unittest.TestCase):
    """OpenBridge cannot use the improvements the dossier asks AirGradient for."""

    def test_metrics_endpoint_is_outside_the_allowlist(self):
        self.assertNotIn('/metrics', ag.ALLOWED_PATHS)
        transport = ag.AirgradientOneTransport('127.0.0.1', port=1)
        with self.assertRaises(ag.AirgradientOneBlocked):
            transport._request('GET', '/metrics')

    def test_no_conditional_request_support(self):
        source = open(os.path.join(_REPO, 'src/adapters/airgradient_one.py'), encoding='utf-8').read()
        for header in ('If-None-Match', 'ETag', 'If-Modified-Since', 'keep-alive'):
            self.assertNotIn(header, source, '%s is never sent or honoured' % header)

    def test_one_monitor_per_instance(self):
        self.assertEqual(sorted(airquality.DEFAULT_CONFIG),
                         ['enabled', 'host', 'phone_alerts', 'poll_s', 'repeat_s'])

    def test_no_history_surface(self):
        mon = airquality.AirQualityMonitor(config_path='C:/nonexistent/airquality.json',
                                           reader=lambda h: {'rco2': 700}, clock=lambda: 0.0)
        mon.host = 'x'
        mon.read()
        snap = mon.snapshot()
        self.assertNotIn('history', snap)
        self.assertNotIn('series', snap)

    def test_forced_read_can_block_for_longer_than_the_documented_five_seconds(self):
        import inspect
        src = inspect.getsource(airquality.discover_host)
        self.assertIn('timeout=3.0', src)
        self.assertEqual(ag.TIMEOUT_S, 5.0)


class ValueSanity(unittest.TestCase):
    """Which out-of-range values the parser accepts today."""

    def test_no_upper_bound_on_particulates_or_co2(self):
        self.assertEqual(ag.parse_measures({'pm02': 65535}), {'pm02': 65535})
        self.assertEqual(ag.parse_measures({'pm02': 999999}), {'pm02': 999999})
        self.assertEqual(ag.parse_measures({'rco2': 65535}), {'rco2': 65535})

    def test_text_metrics_are_not_sanitized(self):
        out = ag.parse_measures({'firmware': '3.3.9<script>', 'model': '  I-9PSL  '})
        self.assertEqual(out['firmware'], '3.3.9<script>')
        self.assertEqual(out['model'], 'I-9PSL')

    def test_wrong_type_and_unknown_keys_are_dropped(self):
        """A string or boolean where a number belongs never becomes a measurement."""
        out = ag.parse_measures({'pm02': '11', 'rco2': True, 'atmp': '22.4', 'pms5003': 7, 'schemaVersion': 2})
        self.assertEqual(out, {}, 'string/boolean metrics and unknown keys are dropped')

    def test_firmware_with_control_characters_survives_whitespace_trimming_only(self):
        out = ag.parse_measures({'model': 'I-9PSL\x00\n'})
        self.assertEqual(out['model'], 'I-9PSL\x00')


class MultiConsumerDuplication(unittest.TestCase):
    """Two consumers of one device each fetch their own copy: there is no shared cache."""

    def test_monitor_and_primitive_read_independently(self):
        emu = AirgradientOneEmulator()
        counting = measure._Counting(emu)
        dev = ag.AirgradientOne(counting)
        mon = airquality.AirQualityMonitor(config_path='C:/nonexistent/airquality.json',
                                           reader=lambda _host: dev.transport.read(), discover=lambda: 'h')
        mon.config['host'] = '127.0.0.1'
        mon.read()
        dev.facts()
        self.assertEqual(counting.counts.get('GET /measures/current'), 2,
                         'one monitor cycle plus one primitive read means two GETs')

    def test_serial_read_costs_a_second_measures_request(self):
        emu = AirgradientOneEmulator()
        counting = measure._Counting(emu)
        dev = ag.AirgradientOne(counting)
        dev.facts()
        dev.read_serial()
        self.assertEqual(counting.counts.get('GET /measures/current'), 2)


if __name__ == '__main__':
    unittest.main()
