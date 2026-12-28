"""`python -m src.server`: one clear sentence when the port is taken, and a clean stop on SIGTERM (`docker stop`)."""
import os
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import http.client
from pathlib import Path

from src import server

ROOT = Path(__file__).resolve().parents[2]


class PortInUse(unittest.TestCase):
    def test_another_openbridge_and_another_program(self):
        import errno
        error = OSError(errno.EADDRINUSE, 'in use')
        ours = server.create_server(0)
        threading.Thread(target=ours.serve_forever, kwargs={'poll_interval': 0.05}, daemon=True).start()
        try:
            self.assertIn('already running: open http://127.0.0.1:%d' % ours.server_port,
                          server.port_in_use_message(ours.server_port, error))
        finally:
            ours.shutdown()
            ours.server_close()
        with socket.socket() as other:
            other.bind(('127.0.0.1', 0))
            port = other.getsockname()[1]           # bound, not listening: the probe is refused at once
            self.assertIn('Port %d is already used by another program' % port, server.port_in_use_message(port, error))
        self.assertIsNone(server.port_in_use_message(1, OSError(errno.EADDRNOTAVAIL, 'no such address')))


class Process(unittest.TestCase):
    def start(self, home, port):
        env = {k: v for k, v in os.environ.items() if not k.startswith(('OB_', 'OPENBRIDGE_'))}
        env.update(HOME=home, LOCALAPPDATA=home, APPDATA=home, USERPROFILE=home, PYTHONUNBUFFERED='1', OPENBRIDGE_AIRQUALITY='0')
        log = open(os.path.join(home, 'server-%d.log' % time.monotonic_ns()), 'w+', encoding='utf-8')
        self.addCleanup(log.close)
        return subprocess.Popen([sys.executable, '-m', 'src.server', '--port', str(port), '--no-auto-discover'],
                                cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT), log

    def test_second_server_and_sigterm(self):
        with socket.socket() as s:
            s.bind(('127.0.0.1', 0))
            port = s.getsockname()[1]
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as home:
            first, log = self.start(home, port)
            try:
                deadline = time.monotonic() + 60
                while time.monotonic() < deadline and first.poll() is None:
                    try:
                        conn = http.client.HTTPConnection('127.0.0.1', port, timeout=5)
                        conn.request('GET', '/')
                        if conn.getresponse().status == 200:
                            break
                    except OSError:
                        time.sleep(0.2)
                    finally:
                        conn.close()
                self.assertIsNone(first.poll())
                second, second_log = self.start(home, port)
                self.assertNotEqual(second.wait(timeout=60), 0)
                second_log.seek(0)
                text = second_log.read()
                self.assertIn('OpenBridge is already running', text)
                self.assertNotIn('Traceback', text)
                if os.name != 'nt':
                    first.send_signal(signal.SIGTERM)
                    self.assertEqual(first.wait(timeout=20), 0)
                    log.seek(0)
                    self.assertNotIn('Traceback', log.read())
            finally:
                if first.poll() is None:
                    first.kill()
                first.wait()


if __name__ == '__main__':
    unittest.main()
