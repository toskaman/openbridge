"""Slow-client limits (src/runtime/http_guard.py): header deadline, connection cap, slowloris."""
import json
import socket
import threading
import time
import unittest
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from src.runtime.http_guard import GuardedHandlerMixin, GuardedServerMixin, HeaderDeadline, read_body


def _ended(sock, timeout=3.0):
    """True when the peer ended the connection: EOF, or a reset/abort (Windows), or the socket is closed (ours)."""
    try:
        sock.settimeout(timeout)
        return sock.recv(100) == b''
    except (ConnectionError, OSError) as e:
        return not isinstance(e, TimeoutError)


def _wait(pred, timeout=5.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if pred():
            return True
        time.sleep(0.02)
    return pred()


class _CountingServer(GuardedServerMixin, ThreadingHTTPServer):
    daemon_threads = True
    max_connections = 8
    header_deadline_s = 0.5


class _CountingHandler(GuardedHandlerMixin, BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.0'
    timeout = 5
    calls = []

    def log_message(self, *_):
        pass

    def do_POST(self):
        type(self).calls.append(self.path)
        self.send_response(204)
        self.end_headers()

    def do_GET(self):
        try:
            self.send_response(200)
            self.send_header('Content-Length', '2')
            self.end_headers()
            self.wfile.write(b'ok')
        except OSError:
            pass                                # the test already dropped this client


class HeaderDeadlineTests(unittest.TestCase):
    def test_disarm_before_deadline_reports_ok(self):
        d = HeaderDeadline(5)
        a, b = socket.socketpair()
        try:
            d.arm(a)
            self.assertTrue(d.disarm(a))
            self.assertEqual(d.expired, 0)
        finally:
            a.close()
            b.close()

    def test_deadline_shuts_the_socket_and_disarm_reports_it(self):
        d = HeaderDeadline(0.1)
        a, b = socket.socketpair()
        try:
            d.arm(a)
            self.assertTrue(_ended(a))              # the deadline ends the blocked read
            self.assertFalse(d.disarm(a))
            self.assertEqual(d.expired, 1)
            self.assertTrue(_wait(lambda: d._thread is None))   # reaper exits when idle
        finally:
            a.close()
            b.close()

    def test_read_body_total_deadline(self):
        class Drip:
            def read1(self, n):
                time.sleep(0.05)
                return b'x'
        with self.assertRaises(TimeoutError):
            read_body(Drip(), 1000, 0.2)
        with self.assertRaises(ValueError):
            read_body(type('E', (), {'read1': lambda self, n: b''})(), 3, 1)


class GuardedServerTests(unittest.TestCase):
    def setUp(self):
        _CountingHandler.calls = []
        self.srv = _CountingServer(('127.0.0.1', 0), _CountingHandler)
        self.thread = threading.Thread(target=self.srv.serve_forever, kwargs={'poll_interval': 0.05}, daemon=True)
        self.thread.start()
        self.socks = []

    def tearDown(self):
        for s in self.socks:
            s.close()
        self.srv.shutdown()
        self.srv.server_close()
        self.thread.join(timeout=2)

    def _open(self, payload=b''):
        s = socket.create_connection(('127.0.0.1', self.srv.server_port), timeout=5)
        if payload:
            s.sendall(payload)
        self.socks.append(s)
        return s

    def test_truncated_request_is_cut_and_never_dispatched(self):
        s = self._open(b'POST /act HTTP/1.0\r\nContent-Length: 0\r\n')   # headers never finish
        self.assertTrue(_ended(s))
        self.assertEqual(self.srv.headers_expired, 1)
        time.sleep(0.2)
        self.assertEqual(_CountingHandler.calls, [])

    def test_full_server_cuts_the_slowest_header_sender(self):
        held = [self._open(b'GET / HTTP/1.0\r\n') for _ in range(_CountingServer.max_connections)]
        self.assertTrue(_wait(lambda: self.srv._guard()[0]._value == 0, 2))
        # The semaphore reaching 0 only proves accept; the handler threads may not have armed
        # their header deadlines yet under load, and eviction needs an armed socket to cut.
        self.assertTrue(_wait(lambda: len(self.srv._guard()[1]._armed) == _CountingServer.max_connections, 5))
        ok = self._open(b'GET / HTTP/1.0\r\n\r\n')       # a real client gets in at once
        self.assertIn(b'200', ok.recv(100))
        self.assertEqual(self.srv.slow_clients_evicted, 1)
        self.assertEqual(self.srv.connections_refused, 0)
        self.assertTrue(_ended(held[0]))                    # the oldest slow client was the one cut

    def test_full_server_of_finished_requests_refuses_new_ones(self):
        gate = threading.Event()
        entered = []

        class Blocking(_CountingHandler):
            def do_GET(self):
                entered.append(self)    # past its headers: parse_request already disarmed it
                gate.wait(30)           # generous: the test sets the gate long before this
                super().do_GET()

        self.srv.RequestHandlerClass = Blocking
        held = [self._open(b'GET / HTTP/1.0\r\n\r\n') for _ in range(_CountingServer.max_connections)]
        self.assertTrue(_wait(lambda: self.srv._guard()[0]._value == 0, 2))
        # Semaphore 0 precedes handler threads under load: a held handler still armed for its
        # headers would be evicted to make room instead of the extra connection being refused.
        self.assertTrue(_wait(lambda: len(entered) == _CountingServer.max_connections, 5))
        extra = self._open()
        self.assertTrue(_ended(extra))
        self.assertEqual(self.srv.connections_refused, 1)
        gate.set()
        for s in held:
            self.assertIn(b'200', s.recv(100))


class LocalServerSlowlorisTests(unittest.TestCase):
    """Audit kill criterion: a normal request is answered in under 1 s while 200 slow clients are connected."""

    def test_normal_request_answered_during_200_slow_clients(self):
        from src import server as ob_server
        srv = ob_server.create_server(0)
        thread = threading.Thread(target=srv.serve_forever, kwargs={'poll_interval': 0.05}, daemon=True)
        thread.start()
        slow = []
        try:
            for _ in range(200):
                s = socket.create_connection(('127.0.0.1', srv.server_port), timeout=5)
                s.sendall(b'GET /api/session HTTP/1.0\r\nHost: 127.0.0.1')   # never completes
                slow.append(s)
            t0 = time.monotonic()
            req = urllib.request.Request(f'http://127.0.0.1:{srv.server_port}/api/session',
                                         headers={'Host': f'127.0.0.1:{srv.server_port}'})
            with urllib.request.urlopen(req, timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                self.assertIn('csrf_token', json.loads(resp.read()))
            self.assertLess(time.monotonic() - t0, 1.0)
            self.assertEqual(srv.connections_refused, 0)
            self.assertGreaterEqual(srv.slow_clients_evicted, 73)   # 128 cap: 72 slow ones + room for ours
            self.assertLessEqual(srv._guard()[0]._value, ob_server.MAX_CONNECTIONS)
        finally:
            for s in slow:
                s.close()
            srv.shutdown()
            srv.server_close()
            thread.join(timeout=2)


if __name__ == '__main__':
    unittest.main()
