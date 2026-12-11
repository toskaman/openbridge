"""Target resolution for POST /api/companion-install (ADB serial, graph key or handle)."""
import http.client
import json
import threading
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from src.fabric.contracts import Identifier
from src.fabric.registry import Registry
from src.fabric.session import SessionJournal
from src.server import create_server


class CompanionInstallTargetTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        root = Path(self.tmp.name)
        self.apk = root / 'companion.apk'
        self.apk.write_bytes(b'fake-apk')
        self.server = create_server(0, fabric_salt=b'target-test',
                                   session_journal=SessionJournal(str(root / 'journal.json')))
        self.server.companion_apk = self.apk
        self.server.android._handles = {'SERIAL-1': 'android-1'}
        self.server.android._run = lambda *args, **kwargs: ''
        self.server.android.discover = lambda: {'status': 'READY', 'devices': [
            {'id': 'android-1', 'state': 'device', 'transport': 'USB'}]}
        self.installs = []
        self.server.android.install_companion = self._install
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.origin = f'http://127.0.0.1:{self.server.server_port}'
        self.csrf = self.get('/api/session')['csrf_token']

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.tmp.cleanup()

    def _install(self, handle, apk):
        self.installs.append((handle, apk))
        return 'Success'

    def call(self, method, path, payload=None):
        conn = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=5)
        headers = {}
        body = None
        if payload is not None:
            body = json.dumps(payload).encode()
            headers = {'Content-Type': 'application/json', 'Origin': self.origin,
                       'X-CSRF-Token': self.csrf}
        conn.request(method, path, body=body, headers=headers)
        response = conn.getresponse()
        result = response.status, json.loads(response.read() or b'{}')
        conn.close()
        return result

    def get(self, path):
        return self.call('GET', path)[1]

    def post_install(self, value):
        return self.call('POST', '/api/companion-install', {'device_id': value})

    def wait_finished(self):
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            state = self.get('/api/companion-install')
            if state.get('state') != 'RETRYING':
                return state
            time.sleep(0.02)
        self.fail(f'install did not finish: {self.get("/api/companion-install")}')

    def add_graph_device(self, handles):
        reg = Registry()
        key = reg.upsert([Identifier('android_serial', 'opaque-serial', True)],
                         category='phone', label='Phone')
        reg.devices[key]['handles'] = dict(handles)
        self.server.fabric_registry = reg
        return key

    def test_accepts_adb_serial(self):
        code, body = self.post_install('SERIAL-1')
        self.assertEqual(code, 202)
        self.assertIn(body['state'], ('RETRYING', 'INSTALLED'))
        self.assertEqual(self.wait_finished()['state'], 'INSTALLED')
        self.assertEqual(self.installs, [('android-1', self.apk)])

    def test_accepts_graph_key(self):
        key = self.add_graph_device({'USB': 'android-1'})
        code, body = self.post_install(key)
        self.assertEqual(code, 202)
        self.assertIn(body['state'], ('RETRYING', 'INSTALLED'))
        self.assertEqual(self.wait_finished()['state'], 'INSTALLED')
        self.assertEqual(self.installs, [('android-1', self.apk)])

    def test_unknown_target_has_no_usb_guide(self):
        code, body = self.post_install('NO-SUCH-DEVICE')
        self.assertEqual(code, 404)
        self.assertEqual(body['code'], 'DEVICE_UNKNOWN')
        self.assertNotIn('guide', body)
        self.assertEqual(self.installs, [])

    def test_unattached_graph_key_has_no_usb_guide(self):
        key = self.add_graph_device({'USB': 'android-2'})
        code, body = self.post_install(key)
        self.assertEqual(code, 409)
        self.assertEqual(body['code'], 'DEVICE_UNAVAILABLE')
        self.assertNotIn('guide', body)
        self.assertEqual(self.installs, [])

    def test_adb_failure_is_not_reported_as_usb_authorization(self):
        self.server.android.discover = lambda: {'status': 'READY', 'devices': [
            {'id': 'android-1', 'state': 'offline', 'transport': 'USB'}]}

        def fail(handle, apk):
            raise OSError('adb missing')

        self.server.android.install_companion = fail
        code, body = self.post_install('SERIAL-1')
        self.assertEqual(code, 202)
        state = self.wait_finished()
        self.assertEqual(state['state'], 'FAILED')
        self.assertEqual(state['code'], 'DEVICE_UNAVAILABLE')
        self.assertNotIn('guide', state)

    def test_graph_key_prefers_a_live_transport(self):
        self.server.android._handles = {'SERIAL-USB': 'android-usb', 'SERIAL-WIFI': 'android-wifi'}
        self.server.android._run = lambda *args, **kwargs: ''
        self.server.android.discover = lambda: {'status': 'READY', 'devices': [
            {'id': 'android-usb', 'state': 'offline', 'transport': 'USB'},
            {'id': 'android-wifi', 'state': 'device', 'transport': 'WIFI'}]}
        key = self.add_graph_device({'USB': 'android-usb', 'WIFI': 'android-wifi'})
        code, body = self.post_install(key)
        self.assertEqual(code, 202)
        self.assertIn(body['state'], ('RETRYING', 'INSTALLED'))
        self.assertEqual(self.wait_finished()['state'], 'INSTALLED')
        self.assertEqual(self.installs, [('android-wifi', self.apk)])

    def test_real_unauthorized_state_keeps_the_usb_guide(self):
        self.server.android.discover = lambda: {'status': 'READY', 'devices': [
            {'id': 'android-1', 'state': 'unauthorized', 'transport': 'USB'}]}

        def fail(handle, apk):
            raise OSError('adb install failed')

        self.server.android.install_companion = fail
        code, body = self.post_install('SERIAL-1')
        self.assertEqual(code, 202)
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            state = self.get('/api/companion-install')
            if state.get('guide'):
                self.assertEqual(state['guide']['issue'], 'usb_authorization_pending')
                self.assertEqual(state['state'], 'RETRYING')
                return
            time.sleep(0.02)
        self.fail(f'authorization guide missing: {self.get("/api/companion-install")}')


if __name__ == '__main__':
    unittest.main()
