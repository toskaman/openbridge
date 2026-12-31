"""Slow-client limits shared by OpenBridge's stdlib HTTP servers (no dependency).

`ThreadingHTTPServer` starts one thread per connection and only offers a per-recv socket
timeout, so a client that drips one header byte just under that timeout holds a thread for
ever, and enough of them exhaust the process. Two bounds close that:

- a total deadline for the request line + headers (`HeaderDeadline`): one reaper thread per
  server shuts down connections whose headers are not complete in time; the handler then
  refuses the truncated request instead of acting on it;
- a cap on concurrent connections (`GuardedServerMixin.max_connections`). When it is reached,
  the connection that has waited longest for its headers is cut to make room (a real client
  sends its headers in milliseconds, so the cut one is a slow client); only when every held
  connection is past its headers is the new one closed, before any thread is started.

Bodies keep their own total deadline (`read_body`), as `src/server.py` already does. A refused request is
answered before its body is read: `RefusalMixin` makes sure that answer reaches the client.
"""
from __future__ import annotations

import os
import socket
import sys
import threading
import time


def _cut(sock) -> None:
    """End a connection whose handler thread may be blocked in recv() on it.

    shutdown() wakes that recv on Linux and macOS. On Windows it does not, but closing the socket does
    (the blocked call fails), so the socket is closed there too; elsewhere closing from another thread
    could let a reused descriptor reach the blocked call, so it is not."""
    try:
        sock.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass
    if os.name == 'nt':
        # socket.close() only marks the socket closed while the handler's rfile/wfile hold it (_io_refs);
        # the real close is what cancels the blocked recv.
        try:
            getattr(sock, '_real_close', sock.close)()
        except OSError:
            pass


class HeaderDeadline:
    """Shuts down sockets whose request headers are not complete `seconds` after arming."""

    POLL_S = 0.25

    def __init__(self, seconds: float, clock=time.monotonic):
        self.seconds = float(seconds)
        self._clock = clock
        self._lock = threading.Lock()
        self._armed: dict = {}
        self._fired: set = set()
        self._thread: threading.Thread | None = None
        self.expired = 0                 # connections cut by the deadline since start
        self.evicted = 0                 # connections cut to make room under the connection cap

    def arm(self, sock) -> None:
        with self._lock:
            self._fired.discard(sock)
            self._armed[sock] = self._clock() + self.seconds
            if self._thread is None:     # the reaper only runs while something is armed
                self._thread = threading.Thread(target=self._run, name='http-header-deadline', daemon=True)
                self._thread.start()

    def disarm(self, sock) -> bool:
        """Stop watching `sock`. False when the deadline already fired for it."""
        with self._lock:
            self._armed.pop(sock, None)
            if sock in self._fired:
                self._fired.discard(sock)
                return False
            return True

    def fired(self, sock) -> bool:
        with self._lock:
            return sock in self._fired

    def forget(self, sock) -> None:
        with self._lock:
            self._armed.pop(sock, None)
            self._fired.discard(sock)

    def evict_oldest(self) -> bool:
        """Cut the armed socket that has waited longest. False when nothing is waiting for headers."""
        with self._lock:
            if not self._armed:
                return False
            sock = min(self._armed, key=self._armed.get)
            del self._armed[sock]
            self._fired.add(sock)
            self.evicted += 1
        _cut(sock)
        return True

    def _run(self) -> None:
        while True:
            time.sleep(self.POLL_S)
            now = self._clock()
            late = []
            with self._lock:
                if not self._armed:
                    self._thread = None
                    return
                for sock, deadline in list(self._armed.items()):
                    if now >= deadline:
                        late.append(sock)
                        del self._armed[sock]
                        self._fired.add(sock)
                self.expired += len(late)
            for sock in late:
                _cut(sock)


class GuardedServerMixin:
    """Put before ThreadingHTTPServer in the bases. Pair with GuardedHandlerMixin."""

    max_connections = 128
    header_deadline_s = 10.0
    request_queue_size = 128     # listen backlog (stdlib default 5): a burst of connects is not dropped

    def _guard(self):
        guard = self.__dict__.get('_http_guard')
        if guard is None:
            guard = (threading.BoundedSemaphore(self.max_connections), HeaderDeadline(self.header_deadline_s))
            self.__dict__.setdefault('_http_guard', guard)
            guard = self.__dict__['_http_guard']
        return guard

    @property
    def connections_refused(self) -> int:
        return self.__dict__.get('_connections_refused', 0)

    @property
    def headers_expired(self) -> int:
        return self._guard()[1].expired

    @property
    def slow_clients_evicted(self) -> int:
        return self._guard()[1].evicted

    def process_request(self, request, client_address):
        sem, deadline = self._guard()
        if not sem.acquire(blocking=False):
            # Full: cut the slowest header sender and wait (briefly) for its thread to free the slot.
            if not (deadline.evict_oldest() and sem.acquire(timeout=1.0)):
                self.__dict__['_connections_refused'] = self.connections_refused + 1
                self.shutdown_request(request)
                return
        try:
            super().process_request(request, client_address)
        except BaseException:
            sem.release()
            raise

    def process_request_thread(self, request, client_address):
        sem, deadline = self._guard()
        try:
            super().process_request_thread(request, client_address)
        finally:
            deadline.forget(request)
            sem.release()

    def guard_arm(self, sock) -> None:
        self._guard()[1].arm(sock)

    def guard_disarm(self, sock) -> bool:
        return self._guard()[1].disarm(sock)

    def guard_fired(self, sock) -> bool:
        return self._guard()[1].fired(sock)


class RefusalMixin:
    """Lets the client read a refusal that was sent before its body was read.

    Closing a socket while request bytes are still unread or on their way resets the connection, and Windows then
    drops the answer: the client sees "connection aborted" instead of the 401, 403 or 413. So after a refusal the
    sending side is closed first, then the rest of the body is thrown away, within a small size and time."""

    REFUSAL_DRAIN_S = 1.0
    REFUSAL_DRAIN_BYTES = 256 * 1024

    def send_response(self, code, message=None):
        self._refused = int(code) >= 400
        super().send_response(code, message)

    def finish(self):
        headers = getattr(self, 'headers', None)
        if getattr(self, '_refused', False) and headers and (headers.get('Content-Length') or '0').strip() != '0':
            self._drain_refused()
        super().finish()

    def _drain_refused(self):
        deadline, left = time.monotonic() + self.REFUSAL_DRAIN_S, self.REFUSAL_DRAIN_BYTES
        try:
            self.wfile.flush()
            self.connection.shutdown(socket.SHUT_WR)
            while left > 0 and (wait := deadline - time.monotonic()) > 0:
                self.connection.settimeout(wait)
                chunk = self.connection.recv(min(left, 65536))
                if not chunk:
                    return
                left -= len(chunk)
        except (OSError, ValueError):
            pass          # the client is gone or too slow: close as before


class GuardedHandlerMixin(RefusalMixin):
    """Put before BaseHTTPRequestHandler in the bases: arms the header deadline for every request
    on the connection (keep-alive included) and refuses a request whose headers were cut short."""

    def handle_one_request(self):
        arm = getattr(self.server, 'guard_arm', None)
        if arm is not None:
            arm(self.connection)
        try:
            return super().handle_one_request()
        except OSError:
            fired = getattr(self.server, 'guard_fired', None)
            if fired is None or not fired(self.connection):
                raise
            self.close_connection = True   # we cut it (Windows may raise instead of returning EOF): stay quiet

    def parse_request(self):
        if sys.version_info < (3, 13):
            raw = getattr(self, 'raw_requestline', b'')
            requestline = str(raw, 'iso-8859-1').rstrip('\r\n')
            words = requestline.split()
            if len(words) == 2 and words[0] == 'GET':
                # Python 3.12 falls through into parse_headers() on versionless HTTP/0.9 GETs
                # and stalls for HEADER_TIMEOUT_S; mirror Python 3.13+ by short-circuiting headers.
                self.requestline = requestline
                self.request_version = self.default_request_version
                self.close_connection = True
                self.command = 'GET'
                path = words[1]
                self.path = '/' + path.lstrip('/') if path.startswith('//') else path
                self.headers = {}
                ok = True
            else:
                ok = super().parse_request()
        else:
            ok = super().parse_request()
        disarm = getattr(self.server, 'guard_disarm', None)
        if disarm is not None and not disarm(self.connection):
            self.close_connection = True
            return False
        return ok


def read_body(rfile, length: int, total_s: float) -> bytes:
    """Read exactly `length` bytes within `total_s` seconds in total (TimeoutError), or ValueError on EOF."""
    deadline = time.monotonic() + total_s
    chunks = []
    remaining = length
    read1 = getattr(rfile, 'read1', None)
    while remaining > 0:
        if time.monotonic() >= deadline:
            raise TimeoutError('Request body too slow')
        chunk = read1(min(remaining, 65536)) if read1 is not None else rfile.read(min(remaining, 4096))
        if not chunk:
            raise ValueError('client closed mid-body')
        chunks.append(chunk)
        remaining -= len(chunk)
    return b''.join(chunks)
