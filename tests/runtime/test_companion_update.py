"""The PC says which Companions are behind and updates them over adb with consent (SIMULATED: fake install path)."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from src.runtime import companion_update as CU


def server(tmp, version_code=16, relays=None, attached=('android-h1',)):
    apk = Path(tmp) / 'openbridge-companion.apk'
    apk.write_bytes(b'apk')
    if version_code is not None:
        apk.with_suffix('.json').write_text(json.dumps({'version_name': '0.16.0', 'version_code': version_code, 'bytes': 3, 'sha256': 'ab'}),
                                            encoding='utf-8')
    calls = []

    def install(handle):
        calls.append(handle)
        return 202, {'state': 'RETRYING', 'attempts': 0}
    srv = SimpleNamespace(companion_apk=apk, relays=SimpleNamespace(relays=relays or {}),
                          android=SimpleNamespace(_handles={'SER1': h for h in attached}), start_companion_install=install,
                          companion_install={'state': 'IDLE'})
    srv.android.discover = lambda: setattr(srv.android, '_handles', {'SER1': h for h in attached}) or {}
    return srv, calls


class Updates(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def relays(self):
        return {'r-old': {'device_key': 'android-h1', 'version_code': 15, 'app_version': '0.15.0', 'online': True},
                'r-new': {'device_key': 'android-h2', 'version_code': 16, 'app_version': '0.16.0', 'online': True},
                'r-quiet': {'device_key': 'android-h3', 'online': False}}

    def test_each_screen_gets_a_clear_state(self):
        srv, _ = server(self.tmp, relays=self.relays())
        st = {s['relay_id']: s for s in CU.api_state(srv)['screens']}
        self.assertEqual((st['r-old']['state'], st['r-old']['can_install']), ('update_available', True))
        self.assertEqual((st['r-new']['state'], st['r-new']['can_install']), ('current', False))   # not attached over adb
        self.assertEqual(st['r-quiet']['state'], 'unknown')                                          # Companion too old to say
        self.assertEqual(CU.api_state(srv)['available']['version_name'], '0.16.0')

    def test_update_needs_consent_an_apk_and_an_adb_link(self):
        srv, calls = server(self.tmp, relays=self.relays())
        for body, status in (({'relay_id': 'r-old'}, 403), ({'relay_id': 'r-old', 'consent': True, 'x': 1}, 400),
                             ({'relay_id': 'nope', 'consent': True}, 404), ({'relay_id': 'r-new', 'consent': True}, 409)):
            with self.assertRaises(CU.UpdateError) as e:
                CU.api_update(srv, body)
            self.assertEqual(e.exception.status, status, body)
        self.assertEqual(calls, [])
        out = CU.api_update(srv, {'relay_id': 'r-old', 'consent': True})
        self.assertEqual((calls, out['relay_id']), (['android-h1'], 'r-old'))       # adb install -r on that device only

    def test_no_build_info_means_no_offer(self):
        srv, _ = server(self.tmp, version_code=None, relays=self.relays())
        self.assertIsNone(CU.available(srv))
        self.assertEqual({s['state'] for s in CU.screens(srv)} - {'unknown'}, {'no_apk'})
        with self.assertRaises(CU.UpdateError):
            CU.api_update(srv, {'relay_id': 'r-old', 'consent': True})

    def test_build_writes_the_version_the_pc_offers(self):
        from dev import build_companion as B
        manifest = (B.SRC / 'AndroidManifest.xml').read_text(encoding='utf-8')
        name, code = B.manifest_version(manifest)
        self.assertRegex(name, r'^\d+\.\d+\.\d+$')
        self.assertGreaterEqual(code, 16)
        self.assertEqual(int(name.split('.')[1]), code)                            # 0.16.0 <-> 16: one number to bump


class AutoUpdate(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def relays(self):
        return {'r-old': {'device_key': 'android-h1', 'version_code': 15, 'app_version': '0.15.0', 'online': True},
                'r-new': {'device_key': 'android-h2', 'version_code': 16, 'app_version': '0.16.0', 'online': True},
                'r-quiet': {'device_key': 'android-h3', 'online': False}}

    def test_installs_one_outdated_attached_screen_and_remembers_it(self):
        srv, calls = server(self.tmp, relays=self.relays())
        out = CU.auto_update(srv)
        self.assertEqual(calls, ['android-h1'])
        self.assertEqual(out[0]['relay_id'], 'r-old')
        self.assertEqual(CU.auto_update(srv), [])
        self.assertEqual(calls, ['android-h1'])                                   # no retry storm for the same version

    def test_skips_current_unattached_and_in_progress(self):
        srv, calls = server(self.tmp, relays=self.relays(), attached=())
        self.assertEqual(CU.auto_update(srv), [])
        self.assertEqual(calls, [])
        srv, calls = server(self.tmp, relays=self.relays())
        srv.companion_install = {'state': 'RETRYING'}
        self.assertEqual(CU.auto_update(srv), [])
        self.assertEqual(calls, [])

    def test_refreshes_adb_handles_before_giving_up(self):
        srv, calls = server(self.tmp, relays=self.relays())
        srv.android._handles = {}
        out = CU.auto_update(srv)
        self.assertEqual(calls, ['android-h1'])
        self.assertTrue(out)

    def test_no_apk_means_no_auto_update(self):
        srv, calls = server(self.tmp, version_code=None, relays=self.relays())
        self.assertEqual(CU.auto_update(srv), [])
        self.assertEqual(calls, [])

    def test_reads_the_installed_version_over_adb_for_an_old_companion(self):
        srv, calls = server(self.tmp, relays={'r-old': {'device_key': 'android-h1', 'app_version': '0.15.0', 'online': True}},
                            attached=('android-h1',))
        srv.android._run = lambda args: 'versionCode=15 minSdk=26 targetSdk=34'
        out = CU.auto_update(srv)
        self.assertEqual(calls, ['android-h1'])
        self.assertEqual(srv.relays.relays['r-old']['version_code'], 15)
        self.assertTrue(out)

    def test_a_finished_install_is_not_queued_again(self):
        srv, calls = server(self.tmp, relays=self.relays())
        self.assertTrue(CU.auto_update(srv))
        srv.companion_install = {'state': 'INSTALLED'}
        with mock.patch.object(CU.time, 'monotonic', return_value=10 ** 9):
            self.assertEqual(CU.auto_update(srv), [])
        self.assertEqual(calls, ['android-h1'])

    def test_updates_an_outdated_attached_companion_without_a_relay_entry(self):
        srv, calls = server(self.tmp, relays={}, attached=('android-h1',))
        srv.android._run = lambda args: 'versionCode=15 minSdk=26'
        out = CU.auto_update(srv)
        self.assertEqual(calls, ['android-h1'])
        self.assertEqual(out[0]['relay_id'], 'adb:android-h1')

    def test_start_auto_update_starts_one_daemon_and_stops(self):
        srv, calls = server(self.tmp)
        thread = CU.start_auto_update(srv, interval=0.01)
        self.assertTrue(thread.daemon)
        self.assertIs(CU.start_auto_update(srv), None)
        srv._companion_auto_stop.set()
        thread.join(timeout=2)
        self.assertFalse(thread.is_alive())

    def test_auto_update_reprobes_missing_pairing_and_notifies_once(self):
        """Regression (Xiaomi 'PC unreachable', 2026-12-22): a stored pairing that failed to enroll
        at boot (app closed / ephemeral adb serial) stayed invisible forever because restore only
        ran at discovery — update_info (pc_base_url) never reached the phone."""
        from tests.runtime.test_remote_controls import KEY, FakeCompanion
        srv, calls = server(self.tmp, version_code=41, relays={})
        srv.companion_install = {'state': 'RETRYING'}      # notification yes, adb install never in tests
        fake = FakeCompanion(key=KEY)
        seen_ops = []

        def send(relay, message):
            seen_ops.append(message.get('op'))
            return fake(relay, message)

        restored = []

        def restore():
            restored.append(True)
            srv.relays.relays['r-old'] = {'key': KEY, 'device_key': 'android-h1', 'online': True,
                                          'version_code': 39, 'send': send, 'seen': {}}
            return [('r-old', 'RESTORED')]

        srv.restore_relays = restore
        srv.relay_store = SimpleNamespace(load=lambda: [('r-old', 'SER1', KEY, {}, None)])
        CU.auto_update(srv)
        self.assertEqual(restored, [True])                   # re-probe ran (before the fix: never)
        self.assertIn('update_info', seen_ops)               # phone learns pc_base_url now
        self.assertEqual(calls, [])
        CU.auto_update(srv)
        self.assertEqual(seen_ops.count('update_info'), 1)   # deduped on the second tick
        self.assertEqual(restored, [True])                   # online now: no more re-probes

    def test_notifies_current_online_relay_once_without_installing(self):
        """Regression: an already up-to-date phone over adb forward never learned pc_base_url
        and kept showing 'PC not connected yet' on manual check."""
        from tests.runtime.test_remote_controls import KEY, FakeCompanion
        fake = FakeCompanion(key=KEY)
        seen = []

        def send(relay, message):
            seen.append(message)
            return fake(relay, message)

        relays = {'r-cur': {'key': KEY, 'device_key': 'android-h1', 'online': True,
                            'version_code': 41, 'app_version': '0.41.0', 'send': send, 'seen': {}}}
        srv, calls = server(self.tmp, version_code=41, relays=relays, attached=('android-h1',))
        self.assertEqual(CU.auto_update(srv), [])            # current screen: never queued for install
        self.assertEqual(calls, [])
        self.assertEqual([m.get('op') for m in seen], ['update_info'])
        self.assertTrue(str(seen[0]['params']['pc_base_url']).startswith('http://'))
        self.assertEqual(seen[0]['params']['version_code'], 41)
        self.assertEqual(CU.auto_update(srv), [])            # deduped on the second tick
        self.assertEqual(len(seen), 1)
        with mock.patch.object(CU, 'pc_base_url', return_value='http://192.168.1.99:18871'):
            self.assertEqual(CU.auto_update(srv), [])        # LAN IP change re-notifies immediately
        self.assertEqual(len(seen), 2)
        self.assertEqual(seen[1]['params']['pc_base_url'], 'http://192.168.1.99:18871')
        self.assertEqual(calls, [])

    def test_skips_update_info_for_offline_and_unknown_version_relays(self):
        """Offline current relays and relays without version_code must not be notified."""
        from tests.runtime.test_remote_controls import KEY, FakeCompanion
        fake = FakeCompanion(key=KEY)
        seen_ops = []

        def send(relay, message):
            seen_ops.append((message.get('relay_id'), message.get('op')))
            return fake(relay, message)

        relays = {
            'r-off': {'key': KEY, 'device_key': 'android-h1', 'online': False,
                      'version_code': 41, 'send': send, 'seen': {}},
            'r-unk': {'key': KEY, 'device_key': 'android-h2', 'online': True,
                      'send': send, 'seen': {}},
        }
        srv, calls = server(self.tmp, version_code=41, relays=relays, attached=())
        self.assertEqual(CU.auto_update(srv), [])
        self.assertEqual(seen_ops, [])
        self.assertEqual(calls, [])


class SelfUpdateHttp(unittest.TestCase):
    """Phone-initiated self-update: signed manifest + APK over the PC LAN listener."""

    KEY = b'\x2a' * 32
    RID = 'r-phone'

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.apk = Path(self.tmp) / 'openbridge-companion.apk'
        self.apk.write_bytes(b'FAKEAPKBYTES')
        import hashlib as _h
        self.sha = _h.sha256(b'FAKEAPKBYTES').hexdigest()
        self.apk.with_suffix('.json').write_text(json.dumps(
            {'version_name': '0.40.0', 'version_code': 40, 'bytes': 13, 'sha256': self.sha,
             'cert_sha256': 'cd' * 32}), encoding='utf-8')
        self.sent = []

        def send(relay, msg):
            self.sent.append(msg)
            now = int(__import__('time').time())
            body = {'protocol': 'openbridge-relay/1', 'relay_id': self.RID, 'op': 'reply',
                    'params': {}, 'nonce': 'ab' * 12, 'issued_at': now, 'expires_at': now + 60}
            from src.fabric import relay as _R
            return {**body, 'mac': _R.sign(self.KEY, body)}

        self.relay = {'device_key': 'android-h1', 'version_code': 39, 'app_version': '0.39.0',
                      'online': True, 'key': self.KEY, 'seen': {}, 'send': send}
        self.srv = SimpleNamespace(companion_apk=self.apk,
                                   relays=SimpleNamespace(relays={self.RID: self.relay}),
                                   android=SimpleNamespace(_handles={'SER1': 'android-h1'}),
                                   companion_install={'state': 'IDLE'})
        self.srv.android.discover = lambda: {}
        self.http = CU.start_apk_server(self.srv, port=0)
        self.port = self.http.server_address[1]

    def tearDown(self):
        self.http.shutdown()
        self.http.server_close()

    def _get(self, path, params):
        import urllib.parse, urllib.request, urllib.error
        url = 'http://127.0.0.1:%d%s?%s' % (self.port, path, urllib.parse.urlencode(params))
        try:
            with urllib.request.urlopen(url, timeout=10) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def _signed(self, prefix):
        # The PHONE's formulas (SelfUpdater.java): manifest binds the relay id
        # (manifest-v1|rid|ts|nonce), apk does not (apk-v1|ts|nonce). The helper
        # used to mirror the server's rid-less manifest text, hiding the mismatch
        # that gave every real phone a 403 (W6 live, 2026-12-22).
        import hmac as _hmac, hashlib as _h, time as _t, secrets as _s
        ts = str(int(_t.time()))
        nonce = _s.token_hex(8)
        text = ('%s|%s|%s|%s' % (prefix, self.RID, ts, nonce)) if prefix == 'manifest-v1' \
            else ('%s|%s|%s' % (prefix, ts, nonce))
        sig = _hmac.new(self.KEY, text.encode(), _h.sha256).hexdigest()
        return {'relay': self.RID, 'ts': ts, 'nonce': nonce, 'sig': sig}

    def test_available_carries_cert_sha256(self):
        self.assertEqual(CU.available(self.srv)['cert_sha256'], 'cd' * 32)

    def test_manifest_signed_and_apk_authenticated(self):
        import hmac as _hmac, hashlib as _h
        st, body = self._get('/manifest', self._signed('manifest-v1'))
        self.assertEqual(st, 200)
        doc = json.loads(body)
        self.assertEqual((doc['version_code'], doc['bytes'], doc['sha256']), (40, 13, self.sha))
        expect = _hmac.new(self.KEY, ('update-v1|%s|%s|%s|%s|%s' % (
            doc['version_code'], doc['sha256'], doc['bytes'], doc['cert_sha256'], doc['ts'])).encode(),
            _h.sha256).hexdigest()
        self.assertEqual(doc['sig'], expect)
        bad = self._signed('manifest-v1'); bad['sig'] = '00' * 32
        st, _ = self._get('/manifest', bad)
        self.assertEqual(st, 403)
        legacy = self._signed('manifest-v1')   # pre-fix server formula (no rid): must stay refused
        legacy['sig'] = _hmac.new(self.KEY, ('manifest-v1|%s|%s' % (
            legacy['ts'], legacy['nonce'])).encode(), _h.sha256).hexdigest()
        st, _ = self._get('/manifest', legacy)
        self.assertEqual(st, 403)
        st, body = self._get('/apk', self._signed('apk-v1'))
        self.assertEqual(st, 200)
        self.assertEqual(body, b'FAKEAPKBYTES')
        st, _ = self._get('/apk', bad)
        self.assertEqual(st, 403)

    def test_a_captured_signed_url_cannot_be_replayed(self):
        for path, prefix in (('/manifest', 'manifest-v1'), ('/apk', 'apk-v1')):
            signed = self._signed(prefix)
            self.assertEqual(self._get(path, signed)[0], 200)
            self.assertEqual(self._get(path, signed)[0], 403)
        forged = dict(self._signed('manifest-v1'), sig='00' * 32)
        self._get('/manifest', forged)
        self.assertNotIn((self.RID, forged['nonce']), self.srv._companion_apk_nonces)   # only signed ones are kept

    def test_non_ascii_signature_is_refused_not_a_crash(self):
        self.assertEqual(self._get('/manifest', dict(self._signed('manifest-v1'), sig='\u00e9' * 8))[0], 403)

    def test_silent_clients_are_cut_and_cannot_hold_the_listener(self):
        import socket
        self.assertLessEqual(CU._ApkHandler.timeout, 30)
        held = [socket.create_connection(('127.0.0.1', self.port), timeout=5)
                for _ in range(self.http.max_connections + 2)]
        try:
            self.assertEqual(self._get('/manifest', self._signed('manifest-v1'))[0], 200)
        finally:
            for s in held:
                s.close()

    def test_listener_follows_pairing_and_uses_only_the_private_lan_address(self):
        self.tearDown()
        self.srv._companion_apk_http = None
        relays = self.srv.relays.relays
        with mock.patch.object(CU, '_lan_ip', return_value='127.0.0.1'):
            self.assertIsNone(CU.sync_apk_server(self.srv, port=0))        # no LAN: nothing listens
        with mock.patch.object(CU, '_lan_ip', return_value='203.0.113.7'), \
             mock.patch.object(CU, 'start_apk_server', side_effect=AssertionError('must not listen')):
            self.assertIsNone(CU.sync_apk_server(self.srv, port=0))        # public address: refused
        # 127.0.0.1 stands in for the LAN address: this machine may have no private interface
        with mock.patch.object(CU, '_lan_ip', return_value='127.0.0.1'), \
             mock.patch.object(CU, '_is_lan', side_effect=lambda h: h == '127.0.0.1'):
            relays.clear()
            self.assertIsNone(CU.sync_apk_server(self.srv, port=0))        # nothing paired
            relays[self.RID] = self.relay
            self.http = CU.sync_apk_server(self.srv, port=0)
            self.assertEqual(self.http.server_address[0], '127.0.0.1')
            self.port = self.http.server_address[1]
            self.assertIs(CU.sync_apk_server(self.srv, port=0), self.http)
            self.assertEqual(self._get('/manifest', self._signed('manifest-v1'))[0], 200)
            relays.clear()                                                 # forgotten: closed again
            self.assertIsNone(CU.sync_apk_server(self.srv, port=0))
            self.assertIsNone(self.srv._companion_apk_http)
            with self.assertRaises(OSError):
                self._get('/manifest', self._signed('manifest-v1'))
        self.http = CU.start_apk_server(self.srv, port=0)                  # for tearDown
        self.assertEqual(self.http.server_address[0], '127.0.0.1')         # never 0.0.0.0 by default

    def test_update_loop_opens_the_listener_before_telling_the_phone(self):
        self.srv.start_companion_install = lambda handle: (202, {'state': 'RETRYING', 'attempts': 0})
        order = []
        send = self.relay['send']
        self.relay['send'] = lambda r, m: (order.append(m['op']), send(r, m))[1]
        with mock.patch.object(CU, 'sync_apk_server', side_effect=lambda s: order.append('listen')):
            CU.auto_update(self.srv)
            self.assertNotIn('listen', order)                              # only the real server manages it
            self.srv._companion_apk_managed, self.srv._companion_update_notified = True, None
            order.clear()
            CU.auto_update(self.srv)
        self.assertEqual(order[:2], ['listen', 'update_info'])

    def test_auto_update_notifies_online_phone_once(self):
        def install(handle):
            return 202, {'state': 'RETRYING', 'attempts': 0}
        self.srv.start_companion_install = install
        CU.auto_update(self.srv)
        ops = [m.get('op') for m in self.sent]
        self.assertIn('update_info', ops)
        note = next(m for m in self.sent if m.get('op') == 'update_info')
        self.assertEqual(note['params']['version_code'], 40)
        self.assertEqual(note['params']['cert_sha256'], 'cd' * 32)
        self.assertTrue(str(note['params']['pc_base_url']).startswith('http://'))
        CU.auto_update(self.srv)
        self.assertEqual([m.get('op') for m in self.sent].count('update_info'), 1)


if __name__ == '__main__':
    unittest.main()
