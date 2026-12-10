# SPDX-License-Identifier: Apache-2.0
"""Write-path, privacy and deterministic fuzz tests for the AirGradient ONE adapter.

All device doubles here are in-process fakes or the loopback emulator: SIMULATED.
Defect-pinning tests name the finding they document in audit/adapter/AUDIT.md.
"""
import json
import random
import unittest

from src.adapters.airgradient_one import (
    AirgradientOne,
    AirgradientOneBlocked,
    AirgradientOneError,
    AirgradientOneTransport,
    _is_allowed_writable,
    parse_measures,
    parse_mqtt_payload,
)
from src.adapters.airgradient_one_emulator import AirgradientOneEmulator
from src.fabric.contracts import opaque


class FakeTransport:
    """In-process transport double: records writes, serves a mutable /config."""

    settle_s = 0.0

    def __init__(self, config=None):
        self.cfg = dict(config or {'configurationControl': 'local',
                                   'ledBarMode': 'pm',
                                   'ledBarBrightness': 50,
                                   'displayBrightness': 60,
                                   'temperatureUnit': 'c',
                                   'pmStandard': 'ugm3'})
        self.writes = []
        self.commands = []
        self.ignore_writes = False
        self.read_error = None
        self.config_reads = 0
        self.reads_before_apply = 0
        self.pending = []

    def read(self):
        return {'pm02': 11, 'rco2': 612, 'wifi': -56, 'serialno': 'ecda3b1eaaaf'}

    def read_config(self):
        self.config_reads += 1
        if self.read_error:
            raise self.read_error
        if self.pending:
            self.pending -= 1
        else:
            for k, v in getattr(self, '_queued', []):
                self.cfg[k] = v
            self._queued = []
        return dict(self.cfg)

    def write(self, name, value):
        self.writes.append((name, value))
        if not self.ignore_writes:
            if self.reads_before_apply > 0:
                self._queued = getattr(self, '_queued', []) + [(name, value)]
                self.reads_before_apply -= 1
            else:
                self.cfg[name] = value

    def command(self, name, value=None):
        self.commands.append((name, value))


class WriteGuardTests(unittest.TestCase):
    def test_read_only_adapter_blocks_before_any_write(self):
        t = FakeTransport()
        dev = AirgradientOne(t)
        for call in (lambda: dev.set_reversible('ledBarBrightness', 70),
                     lambda: dev.command('led_bar_test'),
                     lambda: dev.undo('ledBarBrightness')):
            with self.assertRaises(AirgradientOneBlocked):
                call()
        self.assertEqual(t.writes, [])
        self.assertEqual(t.commands, [])

    def test_cloud_control_blocks_set_and_command_before_sending(self):
        t = FakeTransport({'configurationControl': 'cloud', 'ledBarBrightness': 50})
        dev = AirgradientOne(t, allow_writes=True)
        with self.assertRaises(AirgradientOneBlocked):
            dev.set_reversible('ledBarBrightness', 70)
        with self.assertRaises(AirgradientOneBlocked):
            dev.command('led_bar_test')
        self.assertEqual(t.writes, [])
        self.assertEqual(t.commands, [])

    def test_policy_names_are_refused_with_message(self):
        dev = AirgradientOne(FakeTransport(), allow_writes=True)
        for name, value in (('firmware', '9.9.9'), ('ota', True), ('reset', True),
                            ('reboot', True), ('mqttBrokerUrl', 'x'), ('httpDomain', 'x'),
                            ('configurationControl', 'cloud'), ('configurationControl', 'local'),
                            ('postDataToAirGradient', True), ('co2CalibrationRequested', True)):
            with self.subTest(name=name), self.assertRaises(AirgradientOneBlocked) as ctx:
                dev.set_reversible(name, value)
            self.assertTrue(str(ctx.exception))

    def test_non_writable_names_and_bad_values_are_refused(self):
        dev = AirgradientOne(FakeTransport(), allow_writes=True)
        for name, value in (('unknown', 1), ('ledBarMode', 'rainbow'),
                            ('ledBarBrightness', 101), ('ledBarBrightness', -1),
                            ('ledBarBrightness', True), ('displayBrightness', False),
                            ('temperatureUnit', 'k'), ('pmStandard', 'eu'),
                            ('temperatureUnit', 'c!'), ('ledBarBrightness', 1.5)):
            with self.subTest(name=name, value=value), self.assertRaises(AirgradientOneBlocked):
                dev.set_reversible(name, value)

    def test_setting_missing_from_device_config_is_refused(self):
        t = FakeTransport({'configurationControl': 'local', 'ledBarBrightness': 50})
        dev = AirgradientOne(t, allow_writes=True)
        with self.assertRaises(AirgradientOneBlocked) as ctx:
            dev.set_reversible('displayBrightness', 20)
        self.assertIn('does not report', str(ctx.exception))
        self.assertEqual(t.writes, [])

    def test_unhashable_value_escapes_as_type_error(self):
        # DEFECT AD-10: _refusal() builds a (name, value) tuple key before the allowlist
        # check, so an unhashable value raises TypeError instead of AirgradientOneBlocked.
        dev = AirgradientOne(FakeTransport(), allow_writes=True)
        for value in ([1, 2], {'a': 1}, {1, 2}):
            with self.subTest(kind=type(value).__name__), self.assertRaises(TypeError):
                dev.set_reversible('ledBarBrightness', value)

    def test_whole_number_float_passes_allowlist_but_not_readback(self):
        # DEFECT AD-06: 50.0 == 50 so the allowlist accepts it, but parse_config
        # accepts int only, so the write lands unverified and records no undo baseline.
        t = FakeTransport()
        dev = AirgradientOne(t, allow_writes=True)
        res = dev.set_reversible('ledBarBrightness', 50.0)
        self.assertEqual((res['after'], res['verified']), (None, False))
        self.assertEqual(t.writes, [('ledBarBrightness', 50.0)])
        self.assertEqual(dev._before, {})

    def test_pending_undo_blocks_a_second_change(self):
        dev = AirgradientOne(FakeTransport(), allow_writes=True)
        self.assertTrue(dev.set_reversible('ledBarBrightness', 70)['verified'])
        with self.assertRaises(AirgradientOneBlocked):
            dev.set_reversible('ledBarBrightness', 80)

    def test_undo_with_nothing_pending_is_refused(self):
        dev = AirgradientOne(FakeTransport(), allow_writes=True)
        with self.assertRaises(AirgradientOneBlocked):
            dev.undo('ledBarBrightness')

    def test_undo_is_refused_when_control_flips_to_cloud(self):
        t = FakeTransport()
        dev = AirgradientOne(t, allow_writes=True)
        dev.set_reversible('ledBarBrightness', 70)
        t.cfg['configurationControl'] = 'cloud'
        with self.assertRaises(AirgradientOneBlocked):
            dev.undo('ledBarBrightness')

    def test_command_allowlist(self):
        dev = AirgradientOne(FakeTransport(), allow_writes=True)
        res = dev.command('led_bar_test')
        self.assertEqual((res['verified'], res['reversible']), (None, False))
        for name, value in (('reset', None), ('reboot', None), ('ota', None),
                            ('led_bar_test', True), ('self_destruct', None)):
            with self.subTest(name=name), self.assertRaises(AirgradientOneBlocked):
                dev.command(name, value)


class SettleAndUndoTests(unittest.TestCase):
    def test_verified_set_and_exact_undo(self):
        t = FakeTransport()
        dev = AirgradientOne(t, allow_writes=True)
        res = dev.set_reversible('ledBarBrightness', 70)
        self.assertEqual((res['before'], res['after'], res['verified'], res['reversible']),
                         (50, 70, True, True))
        undo = dev.undo('ledBarBrightness')
        self.assertEqual((undo['restored'], undo['exact']), (50, True))
        self.assertEqual(t.cfg['ledBarBrightness'], 50)

    def test_unsettled_write_surfaces_as_unverified_not_success(self):
        t = FakeTransport()
        t.ignore_writes = True
        dev = AirgradientOne(t, allow_writes=True)
        res = dev.set_reversible('ledBarBrightness', 70)
        self.assertEqual((res['after'], res['verified']), (50, False))
        with self.assertRaises(AirgradientOneBlocked):
            dev.undo('ledBarBrightness')

    def test_deadline_reached_without_match_returns_last_value(self):
        t = FakeTransport()
        t.ignore_writes = True
        dev = AirgradientOne(t, allow_writes=True, settle_s=0.05, poll_interval=0.005)
        res = dev.set_reversible('ledBarBrightness', 70)
        self.assertFalse(res['verified'])
        self.assertGreater(t.config_reads, 2)

    def test_zero_poll_interval_takes_the_no_sleep_branch(self):
        t = FakeTransport()
        t.reads_before_apply = 2
        dev = AirgradientOne(t, allow_writes=True, settle_s=0.2, poll_interval=0.0)
        res = dev.set_reversible('ledBarBrightness', 70)
        self.assertTrue(res['verified'])

    def test_delayed_apply_settles_on_set_and_undo(self):
        t = FakeTransport()
        t.reads_before_apply = 2
        dev = AirgradientOne(t, allow_writes=True, settle_s=0.2, poll_interval=0.001)
        self.assertTrue(dev.set_reversible('displayBrightness', 30)['verified'])
        t.reads_before_apply = 2
        undo = dev.undo('displayBrightness')
        self.assertEqual((undo['restored'], undo['exact']), (60, True))

    def test_inexact_undo_keeps_the_pending_entry(self):
        t = FakeTransport()
        dev = AirgradientOne(t, allow_writes=True)
        dev.set_reversible('ledBarBrightness', 70)
        t.ignore_writes = True
        undo = dev.undo('ledBarBrightness')
        self.assertEqual((undo['restored'], undo['exact']), (70, False))
        self.assertIn('ledBarBrightness', dev._before)

    def test_transport_without_read_config_falls_back_to_read(self):
        class ReadOnlyConfig:
            settle_s = 0.0

            def __init__(self):
                self.cfg = {'configurationControl': 'local', 'ledBarBrightness': 50}

            def read(self):
                return dict(self.cfg)

            def write(self, name, value):
                self.cfg[name] = value

        dev = AirgradientOne(ReadOnlyConfig(), allow_writes=True)
        res = dev.set_reversible('ledBarBrightness', 70)
        self.assertTrue(res['verified'])

    def test_transport_read_config_parses_the_config_endpoint(self):
        t = FakeTransport()
        t._request = lambda method, path, body=None: {
            'configurationControl': 'LOCAL', 'ledBarBrightness': 42, 'serialno': 'x'}
        self.assertEqual(AirgradientOneTransport.read_config(t),
                         {'configurationControl': 'local', 'ledBarBrightness': 42})

    def test_settle_loop_skips_sleep_when_poll_interval_is_zero(self):
        class Sequence:
            settle_s = 0.0

            def __init__(self):
                self.cfg = {'configurationControl': 'local', 'ledBarBrightness': 50}
                self.sequence = [50, 50, 70]

            def read_config(self):
                if self.sequence:
                    return {'configurationControl': 'local',
                            'ledBarBrightness': self.sequence.pop(0)}
                return dict(self.cfg)

            def write(self, name, value):
                self.cfg[name] = value

            def read(self):
                return {}

        t = Sequence()
        dev = AirgradientOne(t, allow_writes=True, settle_s=0.2, poll_interval=0.0)
        res = dev.set_reversible('ledBarBrightness', 70)
        self.assertTrue(res['verified'])

    def test_settle_loop_returns_when_a_later_read_matches(self):
        class Sequence:
            settle_s = 0.0

            def __init__(self):
                self.sequence = [50, 50, 70]
                self.cfg = {'configurationControl': 'local', 'ledBarBrightness': 50}

            def read_config(self):
                if self.sequence:
                    val = self.sequence.pop(0)
                    self.cfg['ledBarBrightness'] = val
                return dict(self.cfg)

            def write(self, name, value):
                self.cfg[name] = value

            def read(self):
                return {}

        t = Sequence()
        dev = AirgradientOne(t, allow_writes=True, settle_s=0.2, poll_interval=0.001)
        self.assertTrue(dev.set_reversible('ledBarBrightness', 70)['verified'])

    def test_transport_without_read_serial_returns_none(self):
        class NoSerial:
            settle_s = 0.0

            def read(self):
                return {}

        self.assertIsNone(AirgradientOne(NoSerial()).read_serial())

    def test_write_lands_but_readback_raises_loses_the_undo_baseline(self):
        # DEFECT AD-05: if the device applies the write but GET /config then fails, the
        # adapter raises and records no Undo baseline. A retry captures the already-changed
        # value as "before", so the original value can never be restored.
        class Flaky(FakeTransport):
            def read_config(self):
                self.config_reads += 1
                if self.config_reads == 2:
                    raise AirgradientOneError('read-back blip')
                return dict(self.cfg)

        t = Flaky()
        dev = AirgradientOne(t, allow_writes=True)
        with self.assertRaises(AirgradientOneError):
            dev.set_reversible('ledBarBrightness', 70)
        self.assertEqual(t.cfg['ledBarBrightness'], 70)
        self.assertEqual(dev._before, {})
        retry = dev.set_reversible('ledBarBrightness', 70)
        self.assertEqual(retry['before'], 70)
        self.assertEqual(dev.undo('ledBarBrightness')['restored'], 70)


class EmulatorWriteTests(unittest.TestCase):
    def test_emulator_roundtrip_and_undo(self):
        emu = AirgradientOneEmulator(firmware='3.3.9')
        dev = AirgradientOne(emu, allow_writes=True, settle_s=0.05, poll_interval=0.001)
        for name, target in (('ledBarMode', 'co2'), ('ledBarBrightness', 80),
                             ('displayBrightness', 25), ('temperatureUnit', 'f'),
                             ('pmStandard', 'us-aqi')):
            with self.subTest(name=name):
                self.assertTrue(dev.set_reversible(name, target)['verified'])
                self.assertTrue(dev.undo(name)['exact'])
        cmd = dev.command('led_bar_test')
        self.assertEqual((cmd['verified'], cmd['reversible']), (None, False))
        self.assertIn(('command', 'led_bar_test', None), emu.history)


class PrivacyTests(unittest.TestCase):
    RAW = 'ecda3b1eaaaf'

    def test_facts_never_contain_the_raw_serial(self):
        emu = AirgradientOneEmulator(serialno=self.RAW)
        dev = AirgradientOne(emu)
        dumped = json.dumps(dev.facts())
        self.assertNotIn(self.RAW, dumped)
        self.assertNotIn('serialno', dumped)
        self.assertEqual(dev.read_serial(), self.RAW)

    def test_repr_of_adapter_and_transport_never_contains_the_serial(self):
        emu = AirgradientOneEmulator(serialno=self.RAW)
        dev = AirgradientOne(emu)
        self.assertNotIn(self.RAW, repr(dev))
        self.assertNotIn(self.RAW, repr(dev.transport))

    def test_transport_errors_do_not_contain_the_serial(self):
        # The mDNS host conventionally embeds the serial; the failure message must not echo it.
        try:
            t = AirgradientOneTransport('airgradient_' + self.RAW + '.local', port=9, timeout=0.3)
            t.read()
        except AirgradientOneError as e:
            self.assertNotIn(self.RAW, str(e))

    def test_blocked_host_message_can_echo_an_embedded_serial(self):
        # DEFECT AD-09: refusing a non-local host formats the host into the message; when a
        # caller passes an mDNS-style name the raw serial appears in the exception text.
        with self.assertRaises(AirgradientOneBlocked) as ctx:
            AirgradientOneTransport('airgradient_' + self.RAW + '.local.evil.com')
        self.assertIn(self.RAW, str(ctx.exception))

    def test_salt_changes_the_pseudonym(self):
        a = opaque('airgradient_serial', self.RAW, b'salt-one')
        b = opaque('airgradient_serial', self.RAW, b'salt-two')
        self.assertNotEqual(a, b)
        self.assertNotIn(self.RAW, a)
        self.assertNotIn(self.RAW, b)
        self.assertEqual(a, opaque('airgradient_serial', self.RAW, b'salt-one'))


class DeterministicFuzzTests(unittest.TestCase):
    SEED = 20261210

    def test_random_bytes_never_escape_outside_adapter_errors(self):
        rng = random.Random(self.SEED)
        unexpected = []
        for _ in range(2000):
            raw = bytes(rng.randrange(256) for _ in range(rng.randrange(0, 128)))
            try:
                parse_mqtt_payload(raw)
            except (AirgradientOneError, AirgradientOneBlocked):
                pass
            except BaseException as e:  # noqa: BLE001 - recording is the point
                unexpected.append(type(e).__name__)
        self.assertEqual(unexpected, [], 'seed=%d' % self.SEED)

    def test_random_json_structures_only_raise_adapter_errors_or_overflow(self):
        # AD-01 is reachable from random structure fuzz; it is pinned separately in
        # test_parse_conformance. Here the bound is widened to OverflowError so the corpus
        # documents every escaping type without hiding it.
        rng = random.Random(self.SEED + 1)
        keys = list(parse_measures({'pm02': 1})) + [
            'serialno', 'configurationControl', 'ledBarMode', 'ledBarBrightness',
            'pm003Count', 'tvoc', 'nox', 'extra']
        keys += ['pm01', 'pm02', 'pm10', 'rco2', 'tvocIndex', 'noxIndex', 'atmp',
                 'atmpCompensated', 'rhum', 'rhumCompensated', 'wifi', 'boot',
                 'firmware', 'model', 'ledMode']
        values = [0, 1, -1, -3, 100, 101, -50, 100.5, -120, 0.0, 1e308, 10 ** 400,
                  float('nan'), float('inf'), '', ' ', 'x' * 100, 'pm', 'CLOUD', None,
                  True, False, [], {}, [1, 2], {'a': 1}]
        unexpected = []
        for _ in range(2000):
            doc = {rng.choice(keys): rng.choice(values) for _ in range(rng.randrange(0, 6))}
            try:
                parse_measures(doc)
            except (AirgradientOneError, AirgradientOneBlocked, OverflowError):
                pass
            except BaseException as e:  # noqa: BLE001
                unexpected.append(type(e).__name__)
        self.assertEqual(unexpected, [], 'seed=%d' % (self.SEED + 1))

    def test_recursion_is_the_only_non_adapter_escape_from_nesting(self):
        # AD-02: the documented escape from deeply nested JSON under MAX_BODY.
        raw = ('[' * 20000 + ']' * 20000).encode()
        with self.assertRaises(RecursionError):
            parse_mqtt_payload(raw)


if __name__ == '__main__':
    unittest.main()
