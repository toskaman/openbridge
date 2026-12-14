"""httpfake fault modes: latency, trickle, and sequenced faults (loopback).

Handlers subclass Quiet and set latency_s/trickle_s; with both at their defaults the fast path
is unchanged, which the first test pins. The sequenced faults (fail_first, truncate_body,
reset_connection) are likewise off by default and pinned by the tests at the bottom.
"""
import http.client
import threading
import time
import unittest

from tests.partners import httpfake


def _get(port, timeout=2.0):
    conn = http.client.HTTPConnection('127.0.0.1', port, timeout=timeout)
    try:
        conn.request('GET', '/x')
        resp = conn.getresponse()
        return resp.status, resp.read()
    finally:
        conn.close()


class HttpfakeFaults(unittest.TestCase):
    def _serve(self, handler):
        srv = httpfake.serve(handler)
        self.addCleanup(srv.shutdown)
        self.addCleanup(srv.server_close)
        return srv.server_address[1]

    def test_default_fast_path_unchanged(self):
        class H(httpfake.Quiet):
            def do_GET(self):
                self._send_json({'ok': True})

        port = self._serve(H)
        started = time.monotonic()
        status, body = _get(port)
        self.assertEqual((status, body), (200, b'{"ok": true}'))
        self.assertLess(time.monotonic() - started, 1.0)

    def test_latency_exceeds_client_timeout_closed(self):
        class H(httpfake.Quiet):
            latency_s = 1.5

            def do_GET(self):
                self._send_json({'ok': True})

        port = self._serve(H)
        with self.assertRaises(OSError):            # socket timeout: closed failure, no body
            _get(port, timeout=0.2)

    def test_trickle_body_exceeds_client_timeout_closed(self):
        # Socket timeouts are per-operation: a gap between chunks longer than the timeout
        # surfaces as OSError even though earlier chunks arrived fine.
        class H(httpfake.Quiet):
            trickle_s = 0.4

            def do_GET(self):
                self._send_json({'blob': 'x' * 20000})

        port = self._serve(H)
        with self.assertRaises(OSError):
            _get(port, timeout=0.25)

    def test_trickle_within_timeout_delivers_full_body_slowly(self):
        class H(httpfake.Quiet):
            trickle_s = 0.05

            def do_GET(self):
                self._send_json({'blob': 'x' * 5000})

        port = self._serve(H)
        started = time.monotonic()
        status, body = _get(port, timeout=2.0)
        self.assertEqual(status, 200)
        self.assertIn(b'xxxx', body)
        self.assertGreaterEqual(time.monotonic() - started, 0.2)   # ~5 chunks x 0.05 s

    def test_latency_within_timeout_still_answers(self):
        class H(httpfake.Quiet):
            latency_s = 0.15

            def do_GET(self):
                self._send_json({'ok': True})

        port = self._serve(H)
        started = time.monotonic()
        status, _body = _get(port, timeout=2.0)
        self.assertEqual(status, 200)
        self.assertGreaterEqual(time.monotonic() - started, 0.15)

    def test_sequenced_fault_defaults_are_off(self):
        self.assertEqual(httpfake.Quiet.fail_first, 0)
        self.assertEqual(httpfake.Quiet.fail_code, 503)
        self.assertIs(httpfake.Quiet.truncate_body, False)
        self.assertIs(httpfake.Quiet.reset_connection, False)

    def test_fail_first_sequence_then_recovers(self):
        class H(httpfake.Quiet):
            fail_first = 2

            def do_GET(self):
                self._send_json({'ok': True})

        port = self._serve(H)
        results = [_get(port) for _ in range(3)]
        self.assertEqual([status for status, _ in results], [503, 503, 200])
        self.assertEqual(results[0][1], b'{"error": "injected failure"}')
        self.assertEqual(results[1][1], b'{"error": "injected failure"}')
        self.assertEqual(results[2][1], b'{"ok": true}')

    def test_fail_sequence_restarts_on_new_server_same_handler(self):
        class H(httpfake.Quiet):
            fail_first = 2

            def do_GET(self):
                self._send_json({'ok': True})

        for _ in range(2):
            srv = httpfake.serve(H)
            try:
                port = srv.server_address[1]
                self.assertEqual([_get(port)[0] for _ in range(3)], [503, 503, 200])
            finally:
                srv.shutdown()
                srv.server_close()

    def test_fail_first_applies_through_json_handler(self):
        class H(httpfake.json_handler({('GET', '/x'): (200, {'ok': True})})):
            fail_first = 1

        port = self._serve(H)
        self.assertEqual(_get(port), (503, b'{"error": "injected failure"}'))
        self.assertEqual(_get(port), (200, b'{"ok": true}'))

    def test_fail_first_custom_code_on_post_send_raw(self):
        class H(httpfake.Quiet):
            fail_first = 1
            fail_code = 500

            def do_POST(self):
                self._read_body()
                self._send_raw(b'hello', 200)

        port = self._serve(H)

        def _post():
            conn = http.client.HTTPConnection('127.0.0.1', port, timeout=2.0)
            try:
                conn.request('POST', '/x', body=b'abc')
                resp = conn.getresponse()
                return resp.status, resp.read()
            finally:
                conn.close()

        self.assertEqual(_post(), (500, b'{"error": "injected failure"}'))
        self.assertEqual(_post(), (200, b'hello'))

    def test_truncate_body_raises_incomplete_read(self):
        # Observed on loopback: full Content-Length headers, half the body, clean FIN, so
        # http.client raises IncompleteRead carrying the half-body it did receive.
        class H(httpfake.Quiet):
            truncate_body = True

            def do_GET(self):
                self._send_json({'blob': 'x' * 100})

        port = self._serve(H)
        full = b'{"blob": "' + b'x' * 100 + b'"}'
        with self.assertRaises(http.client.IncompleteRead) as ctx:
            _get(port)
        self.assertEqual(ctx.exception.partial, full[:len(full) // 2])

    def test_reset_connection_aborts_without_response(self):
        # Observed on loopback: SO_LINGER 0 close sends RST while the client reads the
        # status line, surfacing as ConnectionResetError (10054), an OSError subclass.
        class H(httpfake.Quiet):
            reset_connection = True

            def do_GET(self):
                self._send_json({'ok': True})

        port = self._serve(H)
        with self.assertRaises(ConnectionResetError):
            _get(port)


if __name__ == '__main__':
    unittest.main()
