# SPDX-License-Identifier: Apache-2.0
"""Transport-level adversarial tests for AirgradientOneTransport.

Every server here is a loopback HTTP double (httpfake or a raw socket); results are
SIMULATED transport tests, never physical-hardware evidence. Defect-pinning tests name
the finding they document in audit/adapter/AUDIT.md.
"""
import socket
import threading
import time
import unittest

from src.adapters.airgradient_one import (
    MAX_BODY,
    AirgradientOneBlocked,
    AirgradientOneError,
    AirgradientOneTransport,
    _host_allowed,
    _NoRedirectHandler,
)
from tests.partners import httpfake


def _raw_server(handler):
    """Start a loopback TCP server that runs `handler(conn)` per accepted connection."""
    srv = socket.socket()
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(('127.0.0.1', 0))
    srv.listen(8)
    port = srv.getsockname()[1]

    def run():
        while True:
            try:
                conn, _ = srv.accept()
            except OSError:
                return
            try:
                handler(conn)
            except Exception:
                pass
            finally:
                try:
                    conn.close()
                except OSError:
                    pass

    threading.Thread(target=run, daemon=True).start()
    return srv, port


class HostAllowlistTests(unittest.TestCase):
    def test_public_hosts_are_refused_without_connecting(self):
        for host in ('8.8.8.8', '1.1.1.1', 'example.com', 'airgradient.local.evil.com',
                     '127.0.0.1.nip.io', 'user@host', 'a/b', 'a b', '2001:4860:4860::8888',
                     '::ffff:8.8.8.8', '224.0.0.1', '[::1]', '127.0.0.1:80', ''):
            with self.subTest(host=host), self.assertRaises(AirgradientOneBlocked):
                AirgradientOneTransport(host)

    def test_lan_and_loopback_hosts_are_refused_only_when_not_local(self):
        for host in ('192.168.1.42', '10.0.0.5', '172.16.0.10', '127.0.0.1', 'localhost',
                     '::1', 'fd00::1', 'fe80::1', '100.64.0.1', 'airgradient_ecda3b1eaaaf.local',
                     'airgradient', 'foo.lan', 'foo.home.arpa', 'foo.ts.net'):
            self.assertTrue(_host_allowed(host), host)

    def test_zero_address_and_broadcast_and_metadata_are_blocked(self):
        # DEFECT AD-07 fixed: the host guard now rejects the unspecified address, the
        # broadcast address and the link-local cloud metadata address.
        for host in ('0.0.0.0', '255.255.255.255', '169.254.169.254'):
            with self.subTest(host=host):
                self.assertFalse(_host_allowed(host))

    def test_decimal_ip_trick_is_treated_as_a_bare_name(self):
        # DEFECT AD-07b: '2130706433' is 127.0.0.1 in decimal; netguard has no dotted
        # label so it falls through to the bare-name rule and is accepted.
        self.assertTrue(_host_allowed('2130706433'))

    def test_host_is_not_leaked_into_any_repr(self):
        t = AirgradientOneTransport('127.0.0.1', port=80)
        self.assertNotIn('127.0.0.1', repr(t))


class ConstructorValidationTests(unittest.TestCase):
    def test_invalid_ports_are_refused(self):
        for port in (0, -1, 65536, 100000):
            with self.subTest(port=port), self.assertRaises(AirgradientOneBlocked):
                AirgradientOneTransport('127.0.0.1', port=port)

    def test_non_numeric_port_raises_value_error(self):
        # DEFECT AD-08: int(port) runs before the range guard, so a non-numeric port
        # escapes as ValueError rather than AirgradientOneBlocked.
        with self.assertRaises(ValueError):
            AirgradientOneTransport('127.0.0.1', port='abc')

    def test_bool_and_float_ports_are_coerced(self):
        self.assertEqual(AirgradientOneTransport('127.0.0.1', port=True).base,
                         'http://127.0.0.1:1')
        self.assertEqual(AirgradientOneTransport('127.0.0.1', port=80.9).base,
                         'http://127.0.0.1:80')

    def test_ipv6_host_is_bracketed(self):
        self.assertEqual(AirgradientOneTransport('::1', port=8080).base, 'http://[::1]:8080')


class RequestGuardTests(unittest.TestCase):
    def test_method_and_path_allowlists(self):
        t = AirgradientOneTransport('127.0.0.1', port=80)
        for method, path in (('POST', '/config'), ('DELETE', '/config'), ('get', '/measures/current'),
                             ('GET', '/config?x=1'), ('GET', '/measures/current#f'),
                             ('GET', '/ota'), ('GET', '/'), ('GET', '../config'),
                             ('GET', '/measures/current HTTP/1.1\r\nHost: evil'), ('GET', '')):
            with self.subTest(method=method, path=path), self.assertRaises(AirgradientOneBlocked):
                t._request(method, path)

    def test_non_string_path_is_refused(self):
        t = AirgradientOneTransport('127.0.0.1', port=80)
        with self.assertRaises(AirgradientOneBlocked):
            t._request('GET', None)


class RedirectRefusalTests(unittest.TestCase):
    def _serve_redirect(self, code, location='http://127.0.0.1:1/config'):
        hits = []

        class H(httpfake.Quiet):
            def do_GET(self):
                if self.path == '/measures/current':
                    self.send_response(code)
                    self.send_header('Location', location)
                    self.send_header('Content-Length', '0')
                    self.end_headers()
                    return
                hits.append(self.path)
                self._send_json({'unexpected': True})

        srv = httpfake.serve(H)
        try:
            t = AirgradientOneTransport('127.0.0.1', port=srv.server_port, timeout=1.0)
            with self.assertRaises(AirgradientOneError):
                t.read()
            self.assertEqual(hits, [])
        finally:
            srv.shutdown()
            srv.server_close()

    def test_every_redirect_code_is_refused_and_never_followed(self):
        for code in (301, 302, 303, 307, 308):
            with self.subTest(code=code):
                self._serve_redirect(code)

    def test_redirect_handler_blocks_with_and_without_file_pointer(self):
        h = _NoRedirectHandler()
        with self.assertRaises(AirgradientOneError):
            h._block(None, None, 302, 'Found', {})

        class FP:
            closed = False

            def close(self):
                self.closed = True

        class FPN:
            closed = False

            def close(self):
                self.closed = True

        fp = FP()
        with self.assertRaises(AirgradientOneError):
            h.redirect_request(None, fp, 301, 'Moved', {}, 'http://x/')
        self.assertTrue(fp.closed)
        fpn = FPN()
        with self.assertRaises(AirgradientOneError):
            h.redirect_request(None, fpn, 302, 'Found', {}, 'http://x/')
        self.assertTrue(fpn.closed)
        with self.assertRaises(AirgradientOneError):
            h.redirect_request(None, None, 303, 'See Other', {}, 'http://x/')


class ResponseHandlingTests(unittest.TestCase):
    def _serve(self, body, code=200, ctype='application/json', method='GET'):
        class H(httpfake.Quiet):
            def do_GET(self):
                self._send_raw(body, code, ctype)

            def do_PUT(self):
                self._read_body()
                self._send_raw(body, code, ctype)

        srv = httpfake.serve(H)
        try:
            t = AirgradientOneTransport('127.0.0.1', port=srv.server_port, timeout=1.0)
            if method == 'GET':
                return t._request('GET', '/measures/current')
            return t._request('PUT', '/config', body={'ledBarBrightness': 5})
        finally:
            srv.shutdown()
            srv.server_close()

    def test_http_4xx_and_5xx_are_wrapped(self):
        for code in (400, 401, 403, 404, 418, 500, 502, 503):
            with self.subTest(code=code), self.assertRaises(AirgradientOneError):
                self._serve(b'{"pm02": 5}', code=code)

    def test_http_300_and_304_are_wrapped(self):
        for code in (300, 304):
            with self.subTest(code=code), self.assertRaises(AirgradientOneError):
                self._serve(b'', code=code)

    def test_invalid_and_empty_get_bodies_raise(self):
        for body in (b'', b'   ', b'<html>not json</html>', b'[1,2]', b'"s"', b'null'):
            with self.subTest(body=body[:12]):
                with self.assertRaises(AirgradientOneError):
                    self._serve(body)

    def test_oversized_get_body_raises(self):
        body = b'{"model":"I-9PSL","pad":"' + b'x' * (MAX_BODY + 1) + b'"}'
        with self.assertRaises(AirgradientOneError):
            self._serve(body)

    def test_put_response_shapes(self):
        self.assertEqual(self._serve(b'', method='PUT'), {})
        self.assertEqual(self._serve(b'Success', method='PUT'), {})
        self.assertEqual(self._serve(b'ok', method='PUT'), {})
        self.assertEqual(self._serve(b'{"ok": true}', method='PUT'), {'ok': True})
        with self.assertRaises(AirgradientOneError):
            self._serve(b'{"ok": true', method='PUT')
        with self.assertRaises(AirgradientOneError):
            self._serve(b'[1,2]', method='PUT')

    def test_status_guard_is_enforced_above_urllib(self):
        # urllib raises HTTPError for >=400 before we see `status`, so exercise the
        # explicit status >= 300 guard with a stub opener (AD: defensive layer).
        class Resp:
            status = 302

            def read(self, _n):
                return b'{"pm02": 5}'

            def __enter__(self):
                return self

            def __exit__(self, *_):
                return False

        class Opener:
            def open(self, req, timeout=None):
                return Resp()

        t = AirgradientOneTransport('127.0.0.1', port=80)
        t._opener = Opener()
        with self.assertRaises(AirgradientOneError):
            t.read()


class BrokenTransportTests(unittest.TestCase):
    def test_connection_refused_is_wrapped(self):
        probe = socket.socket()
        probe.bind(('127.0.0.1', 0))
        port = probe.getsockname()[1]
        probe.close()
        with self.assertRaises(AirgradientOneError):
            AirgradientOneTransport('127.0.0.1', port=port, timeout=0.4).read()

    def test_timeout_is_wrapped(self):
        def slow(conn):
            conn.recv(4096)
            time.sleep(1.5)
            conn.sendall(b'HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\n{}')

        srv, port = _raw_server(slow)
        try:
            with self.assertRaises(AirgradientOneError):
                AirgradientOneTransport('127.0.0.1', port=port, timeout=0.3).read()
        finally:
            srv.close()

    def test_socket_closed_mid_body_is_wrapped(self):
        def short(conn):
            conn.recv(4096)
            conn.sendall(b'HTTP/1.1 200 OK\r\nContent-Length: 100\r\n\r\n{"pm02":')

        srv, port = _raw_server(short)
        try:
            with self.assertRaises(AirgradientOneError):
                AirgradientOneTransport('127.0.0.1', port=port, timeout=1.0).read()
        finally:
            srv.close()

    def test_truncated_chunked_body_escapes_as_http_exception(self):
        # DEFECT AD-04: _request catches (OSError, ValueError) only; http.client exceptions
        # (IncompleteRead) are generic Exception subclasses and escape unwrapped.
        def truncated(conn):
            conn.recv(4096)
            conn.sendall(b'HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n5\r\n{"pm0')

        srv, port = _raw_server(truncated)
        try:
            with self.assertRaises(Exception) as ctx:
                AirgradientOneTransport('127.0.0.1', port=port, timeout=1.0).read()
            self.assertNotIsInstance(ctx.exception, AirgradientOneError)
            self.assertEqual(type(ctx.exception).__name__, 'IncompleteRead')
        finally:
            srv.close()

    def test_malformed_status_line_escapes_as_http_exception(self):
        # DEFECT AD-04b: BadStatusLine is not an OSError/ValueError and escapes unwrapped.
        def garbage(conn):
            conn.recv(4096)
            conn.sendall(b'GARBAGE STATUS\r\n\r\n')

        srv, port = _raw_server(garbage)
        try:
            with self.assertRaises(Exception) as ctx:
                AirgradientOneTransport('127.0.0.1', port=port, timeout=1.0).read()
            self.assertEqual(type(ctx.exception).__name__, 'BadStatusLine')
        finally:
            srv.close()

    def test_oversized_status_line_escapes_as_http_exception(self):
        # DEFECT AD-04c: LineTooLong from the status line escapes unwrapped.
        def long_line(conn):
            conn.recv(4096)
            conn.sendall(b'HTTP/1.1 200 ' + b'x' * 70000 + b'\r\n\r\n')

        srv, port = _raw_server(long_line)
        try:
            with self.assertRaises(Exception) as ctx:
                AirgradientOneTransport('127.0.0.1', port=port, timeout=1.0).read()
            self.assertEqual(type(ctx.exception).__name__, 'LineTooLong')
        finally:
            srv.close()


class TransportWriteGuardTests(unittest.TestCase):
    def test_write_refuses_policy_and_unlisted_settings_before_sending(self):
        t = AirgradientOneTransport('127.0.0.1', port=80)
        calls = []
        t._request = lambda *a, **k: calls.append((a, k))
        with self.assertRaises(AirgradientOneBlocked):
            t.write('firmware', '9.9.9')
        with self.assertRaises(AirgradientOneBlocked):
            t.write('reboot', True)
        with self.assertRaises(AirgradientOneBlocked):
            t.write('ledBarBrightness', 101)
        with self.assertRaises(AirgradientOneBlocked):
            t.write('ledBarBrightness', True)
        self.assertEqual(calls, [])

    def test_write_sends_only_allowlisted_body(self):
        t = AirgradientOneTransport('127.0.0.1', port=80)
        sent = []
        t._request = lambda method, path, body=None: sent.append((method, path, body))
        t.write('ledBarBrightness', 70)
        self.assertEqual(sent, [('PUT', '/config', {'ledBarBrightness': 70})])

    def test_command_guard(self):
        t = AirgradientOneTransport('127.0.0.1', port=80)
        sent = []
        t._request = lambda method, path, body=None: sent.append((method, path, body))
        t.command('led_bar_test')
        self.assertEqual(sent, [('PUT', '/config', {'ledBarTestRequested': True})])
        for name, value in (('reset', None), ('led_bar_test', True), ('unknown', None)):
            with self.subTest(name=name), self.assertRaises(AirgradientOneBlocked):
                t.command(name, value)


class ReadSerialTests(unittest.TestCase):
    def test_serial_is_trimmed_and_absent_values_are_none(self):
        def handler(routes):
            return httpfake.json_handler(routes)

        for serial, expected in (('  ecda3b1eaaaf ', 'ecda3b1eaaaf'), ('x' * 100, 'x' * 64),
                                 (123, None), (None, None)):
            with self.subTest(serial=repr(serial)[:10]):
                routes = {('GET', '/measures/current'): (200, {'serialno': serial, 'pm02': 5})}
                srv = httpfake.serve(handler(routes))
                try:
                    t = AirgradientOneTransport('127.0.0.1', port=srv.server_port)
                    self.assertEqual(t.read_serial(), expected)
                finally:
                    srv.shutdown()
                    srv.server_close()


if __name__ == '__main__':
    unittest.main()
