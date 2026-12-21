"""Shared loopback HTTP fakes for partner-adapter tests (stdlib only).

`serve(handler)` starts a ThreadingHTTPServer on 127.0.0.1 with an ephemeral port and returns it;
the caller shuts it down in a finally. `json_handler(routes)` builds a handler from
{(method, path): (code, doc) | callable} for the common static/dynamic JSON case.
"""
import json
import socket
import struct
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def _reset_fail_counter(handler):
    lock = getattr(handler, '_fail_lock', None)
    if lock is None:
        handler._fail_lock = threading.Lock()
        handler._fail_count = 0
        return
    with lock:
        handler._fail_count = 0


class _Server(ThreadingHTTPServer):
    """ThreadingHTTPServer whose close first stops and joins the serve thread.

    Closing the listening socket while `serve_forever` is still selecting on it
    raises WinError 10038 inside that thread (unhandled-thread warnings in
    pytest). Joining before the socket closes removes the race entirely.
    """

    def server_close(self):
        thread = getattr(self, '_serve_thread', None)
        if thread is not None and thread is threading.current_thread():
            # Called from the serve thread itself: shutdown()/join would deadlock.
            # Close the socket only; serve() callers never do this.
            super().server_close()
            return
        if not getattr(self, '_close_started', False):
            self._close_started = True
            self.shutdown()
        if thread is not None:
            thread.join(timeout=5.0)
        super().server_close()


def serve(handler):
    _reset_fail_counter(handler)
    srv = _Server(('127.0.0.1', 0), handler)
    srv.fault_errors = []   # cleanup errors from injected fault modes, recorded not swallowed
    srv._serve_thread = threading.Thread(
        target=srv.serve_forever, kwargs={'poll_interval': 0.05}, daemon=True)
    srv._serve_thread.start()
    return srv


class Quiet(BaseHTTPRequestHandler):
    # Fault modes (loopback chaos): latency_s delays the headers, trickle_s sleeps between
    # body chunks. Both default to 0.0 so the fast path stays byte-identical.
    latency_s = 0.0
    trickle_s = 0.0
    # Sequenced faults, all off by default: fail_first answers fail_code with a JSON error
    # for the first N responses of this handler class, then normal service resumes.
    # truncate_body sends full Content-Length headers with only half the body, then a clean
    # shutdown(SHUT_WR). reset_connection closes the socket abruptly with no response.
    fail_first = 0
    fail_code = 503
    truncate_body = False
    reset_connection = False
    _fail_count = 0
    _fail_lock = threading.Lock()

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        cls._fail_count = 0
        cls._fail_lock = threading.Lock()

    def log_message(self, *_):
        pass

    def _write_body(self, raw):
        if not self.trickle_s or len(raw) <= 1024:
            self.wfile.write(raw)
            return
        for off in range(0, len(raw), 1024):
            self.wfile.write(raw[off:off + 1024])
            self.wfile.flush()
            time.sleep(self.trickle_s)

    def _read_body(self):
        ln = int(self.headers.get('Content-Length') or 0)
        # Always drain the body before answering: answering a POST with an unread body aborts
        # the connection on some stacks (the client then sees a reset instead of the reply).
        return self.rfile.read(ln) if ln else b''

    def _consume_fail(self):
        if not self.fail_first:
            return False
        cls = type(self)
        lock = getattr(cls, '_fail_lock', None)
        if lock is None:
            lock = threading.Lock()
            cls._fail_lock = lock
            cls._fail_count = 0
        with lock:
            count = getattr(cls, '_fail_count', 0)
            if count < self.fail_first:
                cls._fail_count = count + 1
                return True
        return False

    def _note_cleanup_error(self, error):
        bucket = getattr(self.server, 'fault_errors', None)
        if bucket is not None:
            bucket.append(error)

    def _abort_connection(self):
        self.close_connection = True
        try:
            self.connection.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER,
                                        struct.pack('ii', 1, 0))
        except (AttributeError, OSError) as error:
            self._note_cleanup_error(error)
        try:
            self.connection.close()
        except (AttributeError, OSError) as error:
            self._note_cleanup_error(error)

    def _send(self, raw, code=200, ctype='application/json', headers=()):
        if self.reset_connection:
            self._abort_connection()
            return
        if self._consume_fail():
            raw = json.dumps({'error': 'injected failure'}).encode()
            code = self.fail_code
            ctype = 'application/json'
            headers = ()
        if self.latency_s:
            time.sleep(self.latency_s)
        self.send_response(code)
        for k, v in headers:
            self.send_header(k, v)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(raw)))
        self.end_headers()
        if self.truncate_body:
            half = raw[:len(raw) // 2]
            if half:
                self.wfile.write(half)
            self.wfile.flush()
            try:
                self.connection.shutdown(socket.SHUT_WR)
            except (AttributeError, OSError) as error:
                self._note_cleanup_error(error)
            self.close_connection = True
            return
        self._write_body(raw)

    def _send_json(self, doc, code=200, headers=()):
        self._send(json.dumps(doc).encode(), code, 'application/json', headers)

    def _send_raw(self, raw, code=200, ctype='text/plain'):
        self._send(raw, code, ctype)


def json_handler(routes):
    """A Quiet handler serving {(method, path): (code, doc)} or {(method, path): fn(handler) -> None}."""
    class H(Quiet):
        def _route(self, method):
            route = routes.get((method, self.path))
            body = self._read_body()
            if route is None:
                return self._send_json({}, 404)
            if callable(route):
                return route(self, body)
            code, doc = route
            return self._send_json(doc, code)

        def do_GET(self):
            self._route('GET')

        def do_POST(self):
            self._route('POST')

        def do_PUT(self):
            self._route('PUT')

        def do_DELETE(self):
            self._route('DELETE')

    return H
