"""Durable relay pairings (key in the vault only, metadata file atomic, corrupt file fails closed) and restore after
a server restart (signed proof required)."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from src.fabric import aead as A
from src.fabric.relay_store import RelayStore
from tests.runtime.test_remote_controls import FakeCompanion, KEY


class FakeVault:
    available = True

    def __init__(self):
        self.d = {}

    def put(self, n, s): self.d[n] = s
    def get(self, n): return self.d.get(n)
    def delete(self, n): self.d.pop(n, None)


def store():
    d = tempfile.mkdtemp()
    return RelayStore(Path(d) / 'relays.json', FakeVault())


class Store(unittest.TestCase):
    def test_roundtrip_key_only_in_vault(self):
        s = store()
        self.assertTrue(s.save('relay-abc123', 'SER1', KEY, {'capabilities': ['remote_controls', 'aead1']}, 'aead1'))
        self.assertNotIn(KEY.hex(), s.path.read_text(encoding='utf-8'))                      # never on disk in clear
        self.assertEqual(s.load(), [('relay-abc123', 'SER1', KEY, {'capabilities': ['aead1', 'remote_controls'], 'battery_powered': False}, 'aead1')])

    def test_repair_replaces_and_remove_forgets(self):
        s = store()
        s.save('relay-aaa111', 'SER1', KEY, {}, None)
        s.save('relay-bbb222', 'SER1', b'n' * 32, {}, None)                  # same device paired again
        self.assertEqual([r[0] for r in s.load()], ['relay-bbb222'])
        self.assertIsNone(s.vault.get('relay-key-aaa111'))
        s.remove('relay-bbb222')
        self.assertEqual(s.load(), [])
        self.assertEqual(s.vault.d, {})

    def test_corrupt_file_fails_closed_and_is_not_overwritten(self):
        s = store()
        s.path.write_text('{not json', encoding='utf-8')
        self.assertEqual(s.load(), [])
        self.assertIn('unreadable', s.error)
        self.assertFalse(s.save('relay-abc123', 'SER1', KEY, {}, None))
        self.assertEqual(s.path.read_text(encoding='utf-8'), '{not json')

    def test_disabled_without_vault_and_bad_ids(self):
        s = RelayStore(Path(tempfile.mkdtemp()) / 'r.json', None)
        self.assertFalse(s.save('relay-abc123', 'SER1', KEY, {}, None))
        s2 = store()
        self.assertFalse(s2.save('../evil', 'SER1', KEY, {}, None))
        self.assertFalse(s2.save('relay-abc123', 'bad serial!', KEY, {}, None))


class AeadCompanion(FakeCompanion):
    """FakeCompanion that only speaks aead1 after negotiation (mirrors RelayServer.java)."""
    def __init__(self, rid, **kw):
        super().__init__(**kw); self.rid = rid

    def __call__(self, relay, message):
        if message.get('enc') != 'aead1':
            raise OSError('403 encryption required')
        inner = json.loads(A.open_(self.key, A.aad_for(self.rid, 'pc>relay'), message))
        reply = super().__call__(relay, inner)
        return A.seal(self.key, A.aad_for(self.rid, 'relay>pc'), json.dumps(reply).encode())


class Restore(unittest.TestCase):
    def server(self, s, companion, serial_present=True):
        import tempfile as _t
        from src.fabric.session import SessionJournal
        from src.server import create_server
        srv = create_server(0, fabric_salt=b't', session_journal=SessionJournal(_t.mkdtemp() + '/s.json'), relay_store=s)
        srv.android.handle_for = lambda serial: 'android-h1' if serial_present and serial == 'SER1' else None
        srv.android.relay_urls = lambda handle: ['http://127.0.0.1:9']
        self.addCleanup(srv.server_close)
        return srv, srv.restore_relays(transport_factory=lambda url: companion)

    def test_plain_pairing_is_restored_and_proven(self):
        s = store(); s.save('relay-abc123', 'SER1', KEY, {'capabilities': ['remote_controls']}, None)
        srv, out = self.server(s, FakeCompanion())
        self.assertEqual(out, [('relay-abc123', 'RESTORED')])
        r = srv.relays.relays['relay-abc123']
        self.assertTrue(r['online']); self.assertEqual(r['device_key'], 'android-h1')
        self.assertIn('remote_controls', r['capabilities'])

    def test_capabilities_follow_the_companion_after_an_update(self):
        # paired with an old Companion (no layout v3); the updated app reports controls_v3 in its signed status
        s = store(); s.save('relay-abc123', 'SER1', KEY, {'capabilities': ['remote_controls']}, None)

        class Updated(FakeCompanion):
            def __call__(self, relay, message):
                reply = super().__call__(relay, message)
                if message.get('op') in ('get_status', 'discover_capabilities'):
                    from src.fabric import relay as R
                    reply = dict(reply, params=dict(reply['params'], capabilities=['remote_controls', 'controls_v3']))
                    reply.pop('mac'); reply['mac'] = R.sign(self.key, reply)
                return reply
        srv, out = self.server(s, Updated())
        self.assertEqual(out, [('relay-abc123', 'RESTORED')])
        self.assertIn('controls_v3', srv.relays.relays['relay-abc123']['capabilities'])
        srv.relays.relays['relay-abc123']['capabilities'] = {'remote_controls'}          # app updated again, no restart
        self.assertEqual(srv.restore_relays(transport_factory=lambda url: Updated()), [('relay-abc123', 'REFRESHED')])
        self.assertIn('controls_v3', srv.relays.relays['relay-abc123']['capabilities'])

    def test_aead_pairing_is_restored_sealed(self):
        s = store(); s.save('relay-abc123', 'SER1', KEY, {'capabilities': ['remote_controls', 'aead1']}, 'aead1')
        srv, out = self.server(s, AeadCompanion('relay-abc123'))
        self.assertEqual(out, [('relay-abc123', 'RESTORED')])
        relay = srv.relays.relays['relay-abc123']
        self.assertEqual(relay['aead'], 'aead1')
        # The next message must be sealed once: sealed twice, the Companion answers "bad signature" to every order.
        from src.fabric import relay as R
        reply = relay['send'](relay, R.command(KEY, 'relay-abc123', 'get_status'))
        R.verify(KEY, reply, relay['seen'])
        again = srv.restore_relays(transport_factory=lambda url: AeadCompanion('relay-abc123'))
        self.assertEqual(again, [('relay-abc123', 'REFRESHED')])

    def _stale_serial_server(self, s):
        """Server where the stored adb-wireless serial matches nothing: only a current
        handle exists (serial churn after reconnect), mDNS sees nobody."""
        import tempfile as _t
        from src.fabric.session import SessionJournal
        from src.server import create_server
        srv = create_server(0, fabric_salt=b't', session_journal=SessionJournal(_t.mkdtemp() + '/s.json'), relay_store=s)
        srv.android.handle_for = lambda serial: None
        srv.android._handles = {'adb-NEW._adb-tls-connect._tcp': 'HANDLE2'}
        srv.android.relay_urls = lambda handle: ['http://127.0.0.1:9/h2']
        srv.android.lan_url_for_relay = lambda rid, timeout=1.0: None
        self.addCleanup(srv.server_close)
        return srv

    def test_restore_probes_current_handle_when_stored_serial_stale(self):
        s = store(); s.save('relay-abc123', '192.168.1.19:44245', KEY, {'capabilities': ['remote_controls']}, None)
        srv = self._stale_serial_server(s)
        with mock.patch('src.fabric.relay.failover_transport', lambda urls, **kw: FakeCompanion()):
            out = srv.restore_relays()
        self.assertEqual(out, [('relay-abc123', 'RESTORED')])
        r = srv.relays.relays['relay-abc123']
        self.assertTrue(r['online']); self.assertEqual(r['device_key'], 'HANDLE2')
        self.assertEqual(s.load()[0][1], '192.168.1.19:44245')   # store untouched: no re-pairing

    def test_restore_never_enrolls_unproven_other_handle(self):
        s = store(); s.save('relay-abc123', '192.168.1.19:44245', KEY, {}, None)
        srv = self._stale_serial_server(s)

        def dead(urls, **kw):
            raise OSError('connection refused')

        with mock.patch('src.fabric.relay.failover_transport', dead):
            out = srv.restore_relays()
        self.assertEqual(out, [])
        self.assertNotIn('relay-abc123', srv.relays.relays)

    def test_absent_device_is_not_enrolled_and_unprovable_stays_offline(self):
        s = store(); s.save('relay-abc123', 'SER1', KEY, {}, None)
        srv, out = self.server(s, FakeCompanion(), serial_present=False)
        self.assertEqual(out, []); self.assertNotIn('relay-abc123', srv.relays.relays)
        srv2, out2 = self.server(s, FakeCompanion(key=b'x' * 32))         # device was re-paired elsewhere
        self.assertTrue(out2[0][1].startswith('OFFLINE'))
        self.assertFalse(srv2.relays.relays['relay-abc123']['online'])


class DefaultOwnerStore(unittest.TestCase):
    def test_legacy_data_dir_store_used_when_canonical_absent(self):
        # Regression (W6, 2026-12-22): the server read data_dir()/relays.json while
        # the owner tools wrote LOCALAPPDATA/OpenBridge/relays.json — pairings made
        # by one side were invisible to the other, forever ("0 paired Companions").
        from src.fabric.relay_store import default_owner_store
        legacy_dir = Path(tempfile.mkdtemp())
        (legacy_dir / 'relays.json').write_text('{}', encoding='utf-8')
        with mock.patch.dict(os.environ, {'LOCALAPPDATA': tempfile.mkdtemp(),
                                          'OPENBRIDGE_DATA_DIR': str(legacy_dir)}):
            s = default_owner_store()
        self.assertEqual(s.path, legacy_dir / 'relays.json')

    def test_canonical_store_wins_when_both_exist(self):
        from src.fabric.relay_store import default_owner_store
        appdata = Path(tempfile.mkdtemp())
        (appdata / 'OpenBridge').mkdir()
        (appdata / 'OpenBridge' / 'relays.json').write_text('{}', encoding='utf-8')
        legacy_dir = Path(tempfile.mkdtemp())
        (legacy_dir / 'relays.json').write_text('{}', encoding='utf-8')
        with mock.patch.dict(os.environ, {'LOCALAPPDATA': str(appdata),
                                          'OPENBRIDGE_DATA_DIR': str(legacy_dir)}):
            s = default_owner_store()
        self.assertEqual(s.path, appdata / 'OpenBridge' / 'relays.json')

    def test_uses_localappdata_openbridge_path(self):
        from src.fabric.relay_store import default_owner_store
        with mock.patch.dict(os.environ, {'LOCALAPPDATA': 'L:\\'}):
            s = default_owner_store()
        self.assertIsInstance(s, RelayStore)
        # Platform-correct expectation: same join semantics as the
        # product (a hardcoded 'L:/...' spelling only holds on
        # Windows; on POSIX the backslash is a literal char).
        self.assertEqual(s.path,
                         Path('L:\\') / 'OpenBridge' / 'relays.json')
        self.assertEqual(s.path.parts[-2:], ('OpenBridge', 'relays.json'))


if __name__ == '__main__':
    unittest.main()
