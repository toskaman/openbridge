# SPDX-License-Identifier: Apache-2.0
"""Reproduction probes for the findings in audit/adapter/AUDIT.md.

Run from the repository root:
  PYTHONPATH=. PYTHONDONTWRITEBYTECODE=1 python audit/adapter/logs/probe_defects.py

Loopback sockets and in-process fakes only: every network result here is SIMULATED.
"""
import json
import socket
import threading
import time

from src.adapters import airgradient_one as A


def show(label, fn):
    try:
        result = fn()
    except BaseException as e:  # noqa: BLE001 - the escaping type is the evidence
        print('%-42s RAISED %s.%s: %s' % (label, type(e).__module__, type(e).__name__, str(e)[:90]))
    else:
        print('%-42s RETURNED %r' % (label, result))


def raw_server(handler):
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


print('== AD-01 huge JSON integer (OverflowError escapes parse contract) ==')
show('parse_measures pm02=10**400', lambda: A.parse_measures({'pm02': 10 ** 400}))
show('parse_mqtt_payload {"pm02": 10**400}',
     lambda: A.parse_mqtt_payload(b'{"pm02": 1' + b'0' * 400 + b'}'))
show('parse_measures wifi=10**400', lambda: A.parse_measures({'wifi': 10 ** 400}))

print('\n== AD-02 deeply nested JSON (RecursionError escapes) ==')
nested = ('[' * 20000 + ']' * 20000).encode()
print('payload bytes:', len(nested), 'MAX_BODY:', A.MAX_BODY)
show('parse_mqtt_payload nested[20000]', lambda: A.parse_mqtt_payload(nested))

print('\n== AD-03 lone surrogate str (UnicodeEncodeError escapes) ==')
show('parse_mqtt_payload "\\ud800"', lambda: A.parse_mqtt_payload('\ud800'))

print('\n== AD-04 malformed HTTP escapes _request wrapping ==')
def short_body(conn):
    conn.recv(4096)
    conn.sendall(b'HTTP/1.1 200 OK\r\nContent-Length: 100\r\n\r\n{"pm02":')


def truncated_chunk(conn):
    conn.recv(4096)
    conn.sendall(b'HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n5\r\n{"pm0')


def bad_status(conn):
    conn.recv(4096)
    conn.sendall(b'GARBAGE STATUS\r\n\r\n')


def long_status(conn):
    conn.recv(4096)
    conn.sendall(b'HTTP/1.1 200 ' + b'x' * 70000 + b'\r\n\r\n')


for name, handler in (('short Content-Length', short_body),
                      ('truncated chunked', truncated_chunk),
                      ('garbage status line', bad_status),
                      ('overlong status line', long_status)):
    srv, port = raw_server(handler)
    try:
        show('GET /measures/current [%s]' % name,
             lambda port=port: A.AirgradientOneTransport('127.0.0.1', port=port, timeout=1.0).read())
    finally:
        srv.close()

print('\n== AD-05 write applied, read-back fails: undo baseline lost ==')
class Flaky:
    settle_s = 0.0

    def __init__(self):
        self.cfg = {'configurationControl': 'local', 'ledBarBrightness': 50}
        self.reads = 0

    def read_config(self):
        self.reads += 1
        if self.reads == 2:
            raise A.AirgradientOneError('read-back blip')
        return dict(self.cfg)

    def write(self, name, value):
        self.cfg[name] = value
        if name == 'ledBarBrightness' and value == 70 and self.reads == 1:
            self.cfg[name] = value

    def read(self):
        return {}


f = Flaky()
dev = A.AirgradientOne(f, allow_writes=True)
show('set_reversible(ledBarBrightness,70) [read-back fails]',
     lambda: dev.set_reversible('ledBarBrightness', 70))
print('device value after failed set:', f.cfg['ledBarBrightness'])
print('undo entries after failed set:', dict(dev._before))
retry = dev.set_reversible('ledBarBrightness', 70)
print('retry before =', retry['before'], '(original was 50)')
print('undo restores =', dev.undo('ledBarBrightness')['restored'])

print('\n== AD-06 float passes write allowlist but not config parser ==')
print('_is_allowed_writable(ledBarBrightness, 50.0):',
      A._is_allowed_writable('ledBarBrightness', 50.0))
print('parse_config({ledBarBrightness: 50.0}):',
      A.parse_config({'ledBarBrightness': 50.0}))

print('\n== AD-07 host allowlist accepts 0.0.0.0 / broadcast / link-local / decimal IP ==')
for host in ('0.0.0.0', '255.255.255.255', '169.254.169.254', '2130706433'):
    print('%-18s _host_allowed -> %s' % (host, A._host_allowed(host)))

print('\n== AD-08 non-numeric port escapes as ValueError ==')
show("AirgradientOneTransport(port='abc')", lambda: A.AirgradientOneTransport('127.0.0.1', port='abc'))

print('\n== AD-09 blocked-host message echoes embedded serial ==')
show("AirgradientOneTransport('airgradient_ecda3b1eaaaf.local.evil.com')",
     lambda: A.AirgradientOneTransport('airgradient_ecda3b1eaaaf.local.evil.com'))

print('\n== AD-10 unhashable value escapes as TypeError ==')
dev2 = A.AirgradientOne(Flaky(), allow_writes=True)
show('set_reversible(ledBarBrightness, [1,2])',
     lambda: dev2.set_reversible('ledBarBrightness', [1, 2]))
