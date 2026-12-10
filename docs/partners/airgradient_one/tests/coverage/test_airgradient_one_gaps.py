# SPDX-License-Identifier: Apache-2.0
"""Coverage-audit gap tests: AirGradient ONE adapter, emulator and ingest.

Each test names the uncovered line or partial branch it closes in
audit/coverage/AUDIT.md and audit/coverage/gaps.json. Every HTTP interaction here is a
loopback fake (tests/partners/httpfake.py) or the LAN emulator, so every result is
SIMULATED, never physical-hardware proof.
"""
import json
import unittest

from src.adapters.airgradient_one import (
    MAX_BODY,
    AirgradientOne,
    AirgradientOneBlocked,
    AirgradientOneError,
    AirgradientOneTransport,
    _NoRedirectHandler,
    parse_config,
    parse_measures,
    parse_mqtt_payload,
)
from src.adapters.airgradient_one_emulator import AirgradientOneEmulator
from src.fabric.airgradient_one_ingest import ingest_airgradient_one
from src.fabric.registry import Registry
from tests.partners import httpfake


def serve(handler):
    return httpfake.serve(handler)


class TransportGuardGaps(unittest.TestCase):
    """airgradient_one.py 101-103, 227, 235, 250-251, 253, 258, 264-267, 269, 275, 292, 294, 300, 304."""

    def test_redirect_request_method_refuses_and_closes(self):
        # 101-103: redirect_request (called by urllib for redirects the handler does not short-circuit).
        holder = _NoRedirectHandler()
        closed = []

        class Fp:
            def close(self):
                closed.append(True)

        with self.assertRaises(AirgradientOneError):
            holder.redirect_request(None, Fp(), 307, 'Temporary Redirect', {}, 'http://evil/')
        self.assertEqual(closed, [True])
        with self.assertRaises(AirgradientOneError):
            holder.redirect_request(None, None, 308, 'Permanent Redirect', {}, 'http://evil/')

    def test_every_redirect_code_is_refused_without_following(self):
        # 98: the handler installs the same refusal for 301/302/303/307/308. Only 302 was covered.
        import urllib.error
        import urllib.request
        hits = []

        for code in (301, 302, 303, 307, 308):
            with self.subTest(code=code):
                class H(httpfake.Quiet):
                    def do_GET(self):
                        if self.headers.get('X-Target'):
                            hits.append(self.path)
                            return self._send_json({'unexpected': True})
                        self.send_response(code)
                        self.send_header('Location', '/config')
                        self.send_header('Content-Length', '0')
                        self.end_headers()

                srv = serve(H)
                try:
                    dev = AirgradientOne(AirgradientOneTransport('127.0.0.1', port=srv.server_port))
                    with self.assertRaises(AirgradientOneError):
                        dev.facts()
                finally:
                    srv.shutdown()
                    srv.server_close()
        self.assertEqual(hits, [])

    def test_a_slow_device_is_abandoned_at_the_transport_timeout(self):
        # 71 (TIMEOUT_S) applied at 245: a device that does not answer within the timeout raises.
        import time as _time

        class Slow(httpfake.Quiet):
            def do_GET(self):
                _time.sleep(0.6)
                self._send_json({'pm02': 5})

        srv = serve(Slow)
        try:
            dev = AirgradientOne(AirgradientOneTransport('127.0.0.1', port=srv.server_port, timeout=0.15))
            started = _time.monotonic()
            with self.assertRaises(AirgradientOneError):
                dev.facts()
            self.assertLess(_time.monotonic() - started, 0.6)
        finally:
            srv.shutdown()
            srv.server_close()

    def test_invalid_port_refused_before_any_socket(self):
        # 227
        for port in (0, -1, 65536, 99999):
            with self.subTest(port=port), self.assertRaises(AirgradientOneBlocked):
                AirgradientOneTransport('127.0.0.1', port=port)

    def test_unexpected_method_refused(self):
        # 235
        t = AirgradientOneTransport('127.0.0.1')
        for method in ('POST', 'DELETE', 'PATCH', ''):
            with self.subTest(method=method), self.assertRaises(AirgradientOneBlocked):
                t._request(method, '/config')

    def test_connection_error_becomes_adapter_error(self):
        # 250-251: the socket layer failing is wrapped, not leaked as a bare OSError.
        import socket
        sock = socket.socket()
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
        sock.close()                      # nothing listens on that port any more
        dev = AirgradientOne(AirgradientOneTransport('127.0.0.1', port=port, timeout=0.5))
        with self.assertRaises(AirgradientOneError):
            dev.facts()

    def test_http_status_300_and_above_fails_closed(self):
        # 253
        for code in (300, 400, 404, 500, 503):
            with self.subTest(code=code):
                routes = {('GET', '/measures/current'): (code, {'pm02': 5})}
                srv = serve(httpfake.json_handler(routes))
                try:
                    dev = AirgradientOne(AirgradientOneTransport('127.0.0.1', port=srv.server_port))
                    with self.assertRaises(AirgradientOneError):
                        dev.facts()
                finally:
                    srv.shutdown()
                    srv.server_close()

    def test_put_empty_body_and_plain_text_success_are_accepted(self):
        # 258 (empty PUT body), 262-263 (b'Success' / b'ok' text)
        bodies = [b'', b'Success', b'ok', b'OK\n']

        def make_handler():
            box = {'i': 0}

            class H(httpfake.Quiet):
                def do_PUT(self):
                    self._read_body()
                    raw = bodies[box['i']]
                    box['i'] += 1
                    self._send_raw(raw, 200, 'text/plain')

            return H

        srv = serve(make_handler())
        try:
            t = AirgradientOneTransport('127.0.0.1', port=srv.server_port)
            for _ in bodies:
                self.assertEqual(t._request('PUT', '/config', body={'ledBarBrightness': 50}), {})
        finally:
            srv.shutdown()
            srv.server_close()

    def test_put_unexpected_text_and_non_object_json_fail_closed(self):
        # 264 (unexpected text), 265-266 (JSON that is not an object)
        for raw in (b'not json at all', b'[1, 2, 3]', b'"string"', b'42'):

            class H(httpfake.Quiet):
                def do_PUT(self):
                    self._read_body()
                    self._send_raw(raw, 200, 'text/plain')

            srv = serve(H)
            try:
                t = AirgradientOneTransport('127.0.0.1', port=srv.server_port)
                with self.assertRaises(AirgradientOneError):
                    t._request('PUT', '/config', body={'ledBarBrightness': 50})
            finally:
                srv.shutdown()
                srv.server_close()

    def test_put_json_object_response_is_returned(self):
        # 267
        class H(httpfake.Quiet):
            def do_PUT(self):
                self._read_body()
                self._send_json({'accepted': True})

        srv = serve(H)
        try:
            t = AirgradientOneTransport('127.0.0.1', port=srv.server_port)
            self.assertEqual(t._request('PUT', '/config', body={'ledBarBrightness': 50}), {'accepted': True})
        finally:
            srv.shutdown()
            srv.server_close()

    def test_get_empty_body_fails_closed(self):
        # 269
        class H(httpfake.Quiet):
            def do_GET(self):
                self._send_raw(b'', 200, 'application/json')

        srv = serve(H)
        try:
            dev = AirgradientOne(AirgradientOneTransport('127.0.0.1', port=srv.server_port))
            with self.assertRaises(AirgradientOneError):
                dev.facts()
        finally:
            srv.shutdown()
            srv.server_close()

    def test_get_json_that_is_not_an_object_fails_closed(self):
        # 275
        class H(httpfake.Quiet):
            def do_GET(self):
                self._send_json([{'pm02': 5}])

        srv = serve(H)
        try:
            dev = AirgradientOne(AirgradientOneTransport('127.0.0.1', port=srv.server_port))
            with self.assertRaises(AirgradientOneError):
                dev.facts()
        finally:
            srv.shutdown()
            srv.server_close()

    def test_transport_write_applies_policy_and_allowlist(self):
        # 292 (policy refusal), 294 (not an allowed setting) - before any request is built.
        t = AirgradientOneTransport('127.0.0.1')
        calls = []
        t._request = lambda *a, **k: calls.append((a, k)) or {}
        with self.assertRaises(AirgradientOneBlocked):
            t.write('firmware', '9.9.9')
        with self.assertRaises(AirgradientOneBlocked):
            t.write('ledBarBrightness', 101)
        with self.assertRaises(AirgradientOneBlocked):
            t.write('unknown', 1)
        self.assertEqual(calls, [])
        t.write('ledBarBrightness', 50)
        self.assertEqual(calls, [(('PUT', '/config'), {'body': {'ledBarBrightness': 50}})])

    def test_transport_command_applies_policy_and_name_allowlist(self):
        # 300 (policy refusal), 304 (not a command) - before any request is built.
        t = AirgradientOneTransport('127.0.0.1')
        calls = []
        t._request = lambda *a, **k: calls.append((a, k)) or {}
        with self.assertRaises(AirgradientOneBlocked):
            t.command('reset')
        with self.assertRaises(AirgradientOneBlocked):
            t.command('led_bar_test', True)
        with self.assertRaises(AirgradientOneBlocked):
            t.command('self_destruct')
        self.assertEqual(calls, [])
        t.command('led_bar_test')
        self.assertEqual(calls, [(('PUT', '/config'), {'body': {'ledBarTestRequested': True}})])


class ParserGaps(unittest.TestCase):
    """airgradient_one.py 146->135, 154->135, 155->135, 162-163, 166->168, 172-173, 176->168, 178->168, 197-199."""

    def test_out_of_range_temperature_and_blank_strings_are_omitted(self):
        # 146->135 (temperature out of [-50, 100]), 155->135 (blank string), 154->135 (string metric absent)
        parsed = parse_measures({'atmp': 200, 'atmpCompensated': -80, 'firmware': '   ', 'model': 5,
                                 'ledMode': '', 'pm02': 5})
        self.assertEqual(parsed, {'pm02': 5})

    def test_string_metric_is_stripped_and_capped(self):
        # 155->135 taken branch plus the 64-char cap
        parsed = parse_measures({'model': '  ' + 'M' * 80 + '  '})
        self.assertEqual(parsed['model'], 'M' * 64)

    def test_parse_config_rejects_non_object(self):
        # 162-163
        for bad in (None, [], 'x', 3):
            with self.subTest(bad=bad), self.assertRaises(AirgradientOneError):
                parse_config(bad)

    def test_parse_config_skips_booleans_and_unknown_values(self):
        # 166->168 (no configurationControl), 172-173 (bool), 176->168 (string not allowed),
        # 178->168 (int not allowed)
        self.assertEqual(parse_config({'ledBarMode': True, 'ledBarBrightness': 500,
                                       'temperatureUnit': 'kelvin', 'pmStandard': 'eu'}), {})
        self.assertEqual(parse_config({}), {})

    def test_parse_config_normalizes_accepted_values(self):
        self.assertEqual(parse_config({'configurationControl': '  Cloud ', 'ledBarMode': ' CO2 ',
                                       'ledBarBrightness': 50, 'temperatureUnit': 'F'}),
                         {'configurationControl': 'cloud', 'ledBarMode': 'co2',
                          'ledBarBrightness': 50, 'temperatureUnit': 'f'})

    def test_mqtt_payload_accepts_str_and_enforces_max_body(self):
        # 196-199: the str branch of parse_mqtt_payload, including the size cap.
        self.assertEqual(parse_mqtt_payload('{"pm02": 7}'), {'pm02': 7})
        with self.assertRaises(AirgradientOneError):
            parse_mqtt_payload('{"pad": "' + 'x' * (MAX_BODY + 1) + '"}')
        self.assertEqual(parse_mqtt_payload(b'{"pm02": 7}'), {'pm02': 7})


class DeviceGuardsGaps(unittest.TestCase):
    """airgradient_one.py 318, 328, 342->344, 363, 376-377, 382->384."""

    def test_read_config_falls_back_to_measures_read(self):
        # 318: a transport with no read_config() is driven through read().
        class Transport:
            def read(self):
                return {'ledBarMode': 'co2', 'rco2': 800}

            def write(self, name, value):
                raise AssertionError('no write expected')

        dev = AirgradientOne(Transport())
        self.assertEqual({f['name']: f['value'] for f in dev.facts()}, {'rco2': 800})
        # 342->344: no read_serial() on the transport means no serial is exposed.
        self.assertIsNone(dev.read_serial())

    def test_set_reversible_reads_config_through_measures_when_transport_lacks_it(self):
        # 316->318: a transport with only read() still yields config state for the before value.
        class Transport:
            def __init__(self):
                self.doc = {'ledBarMode': 'pm', 'rco2': 700}

            def read(self):
                return dict(self.doc)

            def write(self, name, value):
                self.doc[name] = value

        t = Transport()
        dev = AirgradientOne(t, allow_writes=True, settle_s=0)
        r = dev.set_reversible('ledBarMode', 'co2')
        self.assertEqual((r['before'], r['after'], r['verified']), ('pm', 'co2', True))

    def test_settle_deadline_expiry_returns_the_last_value(self):
        # 328: the settle deadline passes without the target ever appearing.
        class Transport:
            def __init__(self):
                self.reads = 0

            def read(self):
                return {'ledBarMode': 'pm'}

            def read_config(self):
                self.reads += 1
                return {'ledBarMode': 'pm', 'ledBarBrightness': 50}

            def write(self, name, value):
                pass

        t = Transport()
        dev = AirgradientOne(t, allow_writes=True, settle_s=0.05, poll_interval=0.01)
        r = dev.set_reversible('ledBarBrightness', 80)
        self.assertEqual((r['before'], r['after'], r['verified']), (50, 50, False))
        self.assertGreater(t.reads, 1)

    def test_settle_with_zero_poll_interval_skips_the_sleep(self):
        # 330->332: poll_interval 0 means the settle loop never sleeps but still re-reads.
        class Transport:
            def __init__(self):
                self.reads = 0

            def read(self):
                return {}

            def read_config(self):
                self.reads += 1
                return {'ledBarBrightness': 80 if self.reads >= 3 else 50}

            def write(self, name, value):
                pass

        t = Transport()
        dev = AirgradientOne(t, allow_writes=True, settle_s=0.1, poll_interval=0)
        r = dev.set_reversible('ledBarBrightness', 80)
        self.assertGreaterEqual(t.reads, 3)
        self.assertEqual(r['verified'], True)

    def test_redirect_handler_block_path_without_file_object(self):
        # 94->96: _block() called with no fp (urllib passes None when the body is already closed).
        holder = _NoRedirectHandler()
        with self.assertRaises(AirgradientOneError):
            holder.http_error_302(None, None, 302, 'Found', {})

    def test_setting_absent_from_config_is_refused(self):
        # 362-363
        class Transport:
            def read(self):
                return {}

            def read_config(self):
                return {'ledBarMode': 'pm'}

            def write(self, name, value):
                raise AssertionError('must not write an unreported setting')

        dev = AirgradientOne(Transport(), allow_writes=True, settle_s=0)
        with self.assertRaises(AirgradientOneBlocked):
            dev.set_reversible('temperatureUnit', 'f')

    def test_undo_refused_when_control_moves_to_cloud(self):
        # 376-377
        class Transport:
            def __init__(self):
                self.config = {'ledBarMode': 'pm', 'ledBarBrightness': 50}
                self.writes = []

            def read(self):
                return {}

            def read_config(self):
                return dict(self.config)

            def write(self, name, value):
                self.writes.append((name, value))
                self.config[name] = value

        t = Transport()
        dev = AirgradientOne(t, allow_writes=True, settle_s=0)
        dev.set_reversible('ledBarBrightness', 80)
        t.config['configurationControl'] = 'cloud'
        with self.assertRaises(AirgradientOneBlocked):
            dev.undo('ledBarBrightness')
        self.assertEqual(t.config['ledBarBrightness'], 80)

    def test_undo_that_does_not_restore_exactly_keeps_the_pending_undo(self):
        # 382->384: exact is False, the before value is retained so a retry is still possible.
        class Transport:
            def __init__(self):
                self.value = 50
                self.drop = False

            def read(self):
                return {}

            def read_config(self):
                return {'ledBarMode': 'pm', 'ledBarBrightness': self.value}

            def write(self, name, value):
                if not self.drop:
                    self.value = value

        t = Transport()
        dev = AirgradientOne(t, allow_writes=True, settle_s=0)
        dev.set_reversible('ledBarBrightness', 80)
        t.drop = True
        u = dev.undo('ledBarBrightness')
        self.assertEqual((u['restored'], u['exact']), (80, False))
        self.assertIn('ledBarBrightness', dev._before)


class EmulatorGaps(unittest.TestCase):
    """airgradient_one_emulator.py 67-70, 80-85, 116-117, 118->127, 123-124, 178->181, 185-186, 189-190."""

    def test_overrides_apply_to_config_and_mirror_led_mode(self):
        # 67-70: an override naming a config key is stored there; ledBarMode also mirrors into measures.
        emu = AirgradientOneEmulator(ledBarMode='co2', displayBrightness=10)
        self.assertEqual(emu.config['ledBarMode'], 'co2')
        self.assertEqual(emu.measures['ledMode'], 'co2')
        self.assertEqual(emu.config['displayBrightness'], 10)

    def test_drop_writes_property_round_trip(self):
        # 80-85: the drop_writes alias reads and writes ignore_writes.
        emu = AirgradientOneEmulator()
        self.assertFalse(emu.drop_writes)
        emu.drop_writes = True
        self.assertTrue(emu.ignore_writes)
        self.assertTrue(emu.drop_writes)
        emu.drop_writes = False
        self.assertFalse(emu.ignore_writes)

    def test_put_config_is_ignored_when_writes_are_dropped(self):
        # 116-117: the emulator acknowledges a PUT but applies nothing.
        emu = AirgradientOneEmulator(ignore_writes=True)
        code, text = emu.put_config_payload({'ledBarBrightness': 10})
        self.assertEqual((code, text), (200, 'Success'))
        self.assertEqual(emu.config['ledBarBrightness'], 50)

    def test_put_config_ignores_non_dict_and_unknown_values(self):
        # 118->127 (non-dict body) and the per-key allowlist inside a dict body.
        emu = AirgradientOneEmulator()
        self.assertEqual(emu.put_config_payload(['not', 'a', 'dict']), (200, 'Success'))
        self.assertEqual(emu.put_config_payload({'ledBarBrightness': 500, 'firmware': '9.9.9'}),
                         (200, 'Success'))
        self.assertEqual(emu.config['ledBarBrightness'], 50)

    def test_put_config_defers_a_valid_write(self):
        # 123-124: a deferred emulator queues the write instead of applying it at once.
        emu = AirgradientOneEmulator(defer_reads=1)
        emu.put_config_payload({'displayBrightness': 20})
        self.assertEqual(emu.config['displayBrightness'], 60)
        self.assertEqual(emu.get_config_payload()['displayBrightness'], 60)   # one read: still pending
        self.assertEqual(emu.get_config_payload()['displayBrightness'], 20)   # settled after the deferral

    def test_http_unknown_paths_are_404(self):
        # 178->181 (GET of a non-allowlisted path) and 185-186 (PUT of a non-allowlisted path).
        import urllib.error
        import urllib.request
        emu = AirgradientOneEmulator()
        srv = emu.serve_http()
        try:
            base = 'http://127.0.0.1:%d' % srv.server_port
            for method, path in (('GET', '/ota'), ('PUT', '/measures/current')):
                with self.subTest(method=method, path=path):
                    req = urllib.request.Request(base + path, data=b'{}' if method == 'PUT' else None,
                                                 method=method)
                    with self.assertRaises(urllib.error.HTTPError) as ctx:
                        urllib.request.urlopen(req, timeout=2)
                    self.assertEqual(ctx.exception.code, 404)
        finally:
            srv.shutdown()
            srv.server_close()

    def test_http_put_with_bad_json_is_400(self):
        # 189-190
        import urllib.error
        import urllib.request
        emu = AirgradientOneEmulator()
        srv = emu.serve_http()
        try:
            req = urllib.request.Request('http://127.0.0.1:%d/config' % srv.server_port,
                                         data=b'{not json', method='PUT')
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(req, timeout=2)
            self.assertEqual(ctx.exception.code, 400)
        finally:
            srv.shutdown()
            srv.server_close()


class IngestGaps(unittest.TestCase):
    """airgradient_one_ingest.py 26-28: a writable device also publishes the write capabilities."""

    def test_writable_device_publishes_setting_and_command_capabilities(self):
        emu = AirgradientOneEmulator()
        dev = AirgradientOne(emu, allow_writes=True)
        reg = Registry()
        out = ingest_airgradient_one(reg, dev, b'salt', 'ecda3b1eaaaf', emulated=True)
        self.assertEqual(out, {'status': 'OK', 'devices': 1, 'emulated': True})
        dumped = json.dumps(reg.snapshot())
        self.assertIn('airgradient_setting', dumped)
        self.assertIn('airgradient_command', dumped)
        # The link is not part of the snapshot; it lives on the registry itself.
        grants = [link.grants for link in reg.links.values()]
        self.assertTrue(any('control' in g for g in grants), 'a writable device must be linked with control')

    def test_read_only_device_publishes_status_only(self):
        emu = AirgradientOneEmulator()
        dev = AirgradientOne(emu, allow_writes=False)
        reg = Registry()
        ingest_airgradient_one(reg, dev, b'salt', 'ecda3b1eaaaf', emulated=True)
        dumped = json.dumps(reg.snapshot())
        self.assertIn('airgradient_status', dumped)
        self.assertNotIn('airgradient_setting', dumped)
        self.assertNotIn('airgradient_command', dumped)


if __name__ == '__main__':
    unittest.main()
