"""Tests for code-less Companion direct sync (RelayStore history, server API, LAN/relay pairing, Android gating)."""
import http.client
import json
import os
import re
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from src.fabric import aead as A
from src.fabric import cpace as C
from src.fabric import pc_audio
from src.fabric import relay as R
from src.fabric.relay_store import RelayStore, RelayStoreError
from src.fabric.session import SessionJournal
from src.server import create_server

ROOT = Path(__file__).resolve().parents[2]
COMPANION_SRC = ROOT / 'companion' / 'android' / 'src' / 'fr' / 'openbridge' / 'companion'
DEFAULT_RID = 'relay-a1b2c3d4e5f6'
VALID_TOKEN = '0123456789abcdef0123456789abcdef'
SAMPLE_KEY = bytes(range(32))


class MemVault:
    available = True

    def __init__(self):
        self.d = {}

    def put(self, name, secret):
        self.d[name] = secret

    def get(self, name):
        return self.d.get(name)

    def delete(self, name):
        self.d.pop(name, None)


class DirectSyncCompanion:
    """Fake Companion transport mirroring RelayServer.java CPace + Direct Sync + AEAD1."""

    def __init__(
        self,
        relay_id=DEFAULT_RID,
        code='424242',
        cpace=True,
        direct_sync=True,
        direct_token=VALID_TOKEN,
        capabilities=('ble_scan', 'remote_controls', 'aead1'),
        corrupt_server_token=None,
    ):
        self.rid = relay_id
        self.code = code
        self.cpace = cpace
        self.direct_sync = direct_sync
        self.direct_token = direct_token
        self.capabilities = list(capabilities)
        self.corrupt_server_token = corrupt_server_token
        self.key = None
        self.scalar = None
        self.share = None
        self.pc = None
        self.rn = None
        self.transcript = []

    def __call__(self, _relay, msg):
        self.transcript.append(dict(msg))
        if msg.get('op') == 'pair_request':
            self.pc = msg['pc_nonce']
            self.rn = 'ab' * 8
            want_direct = msg.get('direct') is True
            want_qr = msg.get('code_from') == 'pc'
            hello = {
                'protocol': R.PROTOCOL,
                'op': 'pair_hello',
                'relay_id': self.rid,
                'relay_nonce': self.rn,
                'declared': {},
            }
            if self.direct_sync is not None:
                hello['direct_sync'] = self.direct_sync
            if want_direct and self.direct_sync is True and self.direct_token is not None:
                hello['direct_token'] = self.direct_token
            self.scalar = None
            self.share = None
            if want_qr:
                if self.cpace and R.PAKE in (msg.get('pake') or []):
                    hello['pake'] = R.PAKE
                    hello['awaiting'] = 'scan'
            elif self.cpace and R.PAKE in (msg.get('pake') or []):
                if want_direct and self.direct_sync is True and isinstance(self.direct_token, str):
                    secret = self.corrupt_server_token if self.corrupt_server_token is not None else self.direct_token
                else:
                    secret = self.code
                g = C.generator(secret.encode(), self.rid.encode(), (self.rn + self.pc).encode())
                self.scalar, self.share = C.share(g)
                hello['pake'] = R.PAKE
                hello['pake_share'] = self.share.hex()
            self.transcript.append(dict(hello))
            return hello

        if msg.get('enc') == A.VERSION:
            inner = json.loads(A.open_(self.key, A.aad_for(self.rid, 'pc>relay'), msg))
            R.verify(self.key, inner, None)
            now = int(time.time())
            rep = {
                'protocol': R.PROTOCOL,
                'relay_id': self.rid,
                'op': 'reply',
                'params': {
                    'capabilities': list(self.capabilities),
                    'direct_sync': bool(self.direct_sync),
                    'permissions': {},
                    'app_version': '0.18.0',
                },
                'nonce': os.urandom(6).hex(),
                'issued_at': now,
                'expires_at': now + 30,
            }
            rep['mac'] = R.sign(self.key, rep)
            return A.seal(self.key, A.aad_for(self.rid, 'relay>pc'), json.dumps(rep).encode())

        if self.scalar is not None:
            theirs = msg.get('pake_share') or ''
            if not R.HEX64.match(theirs):
                raise R.RelayError('refused')
            ya = bytes.fromhex(theirs)
            k = C.isk(self.scalar, ya, (self.rn + self.pc).encode(), ya, self.share)[:32]
        else:
            k = R.derive_key(self.code, self.rn, self.pc)
        R.verify(k, msg, None)
        self.key = k
        now = int(time.time())
        rep = {
            'protocol': R.PROTOCOL,
            'relay_id': self.rid,
            'op': 'reply',
            'params': {
                'capabilities': list(self.capabilities),
                'direct_sync': bool(self.direct_sync),
                'app_version': '0.18.0',
            },
            'nonce': os.urandom(6).hex(),
            'issued_at': now,
            'expires_at': now + 30,
        }
        rep['mac'] = R.sign(k, rep)
        self.transcript.append(dict(rep))
        return rep


def _contains_key_field(obj):
    if isinstance(obj, dict):
        if 'key' in obj:
            return True
        return any(_contains_key_field(v) for v in obj.values())
    if isinstance(obj, list):
        return any(_contains_key_field(item) for item in obj)
    return False


class RelayStoreDirectSyncHistoryTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.vault = MemVault()
        self.store = RelayStore(Path(self._tmp.name) / 'relays.json', self.vault)

    def test_empty_store_has_no_history(self):
        self.assertFalse(self.store.ever_paired())
        self.assertFalse(self.store.ever_paired(relay_id=DEFAULT_RID))
        self.assertFalse(self.store.ever_paired(serial='SER-1'))
        self.assertEqual(self.store.known_history(), {})

    def test_save_and_resave_updates_last_paired_at_preserving_first_paired_at(self):
        with mock.patch('src.fabric.relay_store.time.time', return_value=1700000100):
            ok = self.store.save(DEFAULT_RID, 'SER-1', SAMPLE_KEY, {'capabilities': ['aead1']}, 'aead1')
        self.assertTrue(ok)
        self.assertTrue(self.store.ever_paired())
        self.assertTrue(self.store.ever_paired(relay_id=DEFAULT_RID))
        self.assertTrue(self.store.ever_paired(serial='SER-1'))

        hist1 = self.store.known_history()
        self.assertEqual(
            hist1,
            {DEFAULT_RID: {'serial': 'SER-1', 'first_paired_at': 1700000100, 'last_paired_at': 1700000100}},
        )

        new_key = bytes(reversed(range(32)))
        with mock.patch('src.fabric.relay_store.time.time', return_value=1700000500):
            ok2 = self.store.save(DEFAULT_RID, 'SER-1', new_key, {'capabilities': ['aead1']}, 'aead1')
        self.assertTrue(ok2)

        hist2 = self.store.known_history()
        self.assertEqual(
            hist2,
            {DEFAULT_RID: {'serial': 'SER-1', 'first_paired_at': 1700000100, 'last_paired_at': 1700000500}},
        )
        # Never leaks keys in metadata or file
        self.assertFalse(_contains_key_field(hist2))
        on_disk = self.store.path.read_text(encoding='utf-8')
        self.assertNotIn(SAMPLE_KEY.hex(), on_disk)
        self.assertNotIn(new_key.hex(), on_disk)
        # Shallow copy isolation
        hist2[DEFAULT_RID]['serial'] = 'MUTATED'
        self.assertEqual(self.store.known_history()[DEFAULT_RID]['serial'], 'SER-1')

    def test_remove_deletes_active_relay_and_vault_secret_but_retains_history(self):
        with mock.patch('src.fabric.relay_store.time.time', return_value=1700000200):
            self.assertTrue(self.store.save(DEFAULT_RID, 'SER-2', SAMPLE_KEY, {'capabilities': ['aead1']}, 'aead1'))
        self.store.remove(DEFAULT_RID)

        self.assertEqual(self.store.load(), [])
        self.assertEqual(self.vault.d, {})
        self.assertTrue(self.store.ever_paired())
        self.assertTrue(self.store.ever_paired(relay_id=DEFAULT_RID))
        self.assertTrue(self.store.ever_paired(serial='SER-2'))
        self.assertEqual(
            self.store.known_history(),
            {DEFAULT_RID: {'serial': 'SER-2', 'first_paired_at': 1700000200, 'last_paired_at': 1700000200}},
        )

    def test_v1_relays_json_without_history_auto_seeds_in_memory(self):
        v1_doc = {
            'version': 1,
            'relays': {
                DEFAULT_RID: {
                    'serial': 'SER-V1',
                    'aead': 'aead1',
                    'paired_at': 1700000050,
                    'declared': {'capabilities': ['aead1'], 'battery_powered': False},
                }
            },
        }
        self.store.path.write_text(json.dumps(v1_doc), encoding='utf-8')

        self.assertTrue(self.store.ever_paired())
        self.assertTrue(self.store.ever_paired(relay_id=DEFAULT_RID))
        self.assertTrue(self.store.ever_paired(serial='SER-V1'))
        self.assertEqual(
            self.store.known_history(),
            {DEFAULT_RID: {'serial': 'SER-V1', 'first_paired_at': 1700000050, 'last_paired_at': 1700000050}},
        )

    def test_corrupt_relays_json_fails_closed(self):
        self.store.path.write_text('{corrupt-json', encoding='utf-8')
        with self.assertRaises((ValueError, RelayStoreError)):
            self.store._read_doc()
        self.assertIn('unreadable', self.store.error)
        self.assertEqual(self.store.load(), [])
        self.assertFalse(self.store.ever_paired())
        self.assertEqual(self.store.known_history(), {})
        self.assertFalse(self.store.save(DEFAULT_RID, 'SER-X', SAMPLE_KEY, {}, None))
        self.assertEqual(self.store.path.read_text(encoding='utf-8'), '{corrupt-json')

        # Malformed history schema also fails closed
        bad_hist = {'version': 1, 'relays': {}, 'history': {DEFAULT_RID: {'serial': 'SER-X', 'first_paired_at': True, 'last_paired_at': 1}}}
        self.store.path.write_text(json.dumps(bad_hist), encoding='utf-8')
        with self.assertRaises((ValueError, RelayStoreError)):
            self.store._read_doc()
        self.assertFalse(self.store.ever_paired())
        self.assertEqual(self.store.known_history(), {})


class RelayPairDirectTest(unittest.TestCase):
    def test_pair_direct_succeeds_with_cpace_and_aead1(self):
        dev = DirectSyncCompanion(direct_sync=True, direct_token=VALID_TOKEN)
        res = R.pair_direct(dev)
        self.assertIsInstance(res, tuple)
        self.assertGreaterEqual(len(res), 3)
        rid, key, declared = res[0], res[1], res[2]
        self.assertEqual(rid, dev.rid)
        self.assertEqual(key, dev.key)
        self.assertIn('aead1', declared.get('capabilities', []))

        req = dev.transcript[0]
        self.assertEqual(req.get('op'), 'pair_request')
        self.assertIs(req.get('direct'), True)
        self.assertIn(R.PAKE, req.get('pake') or [])
        confirm = dev.transcript[2]
        self.assertEqual(confirm.get('op'), 'discover_capabilities')
        self.assertRegex(confirm.get('pake_share', ''), R.HEX64)

    def test_pair_direct_rejects_disabled_or_missing_direct_sync(self):
        for flag in (False, None):
            with self.subTest(direct_sync=flag):
                dev = DirectSyncCompanion(direct_sync=flag)
                with self.assertRaises((R.RelayError, ValueError)):
                    R.pair_direct(dev)

    def test_pair_direct_rejects_missing_or_malformed_direct_token(self):
        for bad_token in (None, '', 'short', '0' * 31, '0' * 33, 'g' * 32, 12345):
            with self.subTest(direct_token=bad_token):
                dev = DirectSyncCompanion(direct_sync=True, direct_token=bad_token)
                with self.assertRaises((R.RelayError, ValueError)):
                    R.pair_direct(dev)

    def test_pair_direct_rejects_legacy_downgrade_omitting_cpace1(self):
        dev = DirectSyncCompanion(cpace=False, direct_sync=True, direct_token=VALID_TOKEN)
        with self.assertRaises((R.RelayError, ValueError)):
            R.pair_direct(dev)
        with mock.patch.dict(os.environ, {'OPENBRIDGE_PAIRING_ALLOW_LEGACY': '1'}):
            dev2 = DirectSyncCompanion(cpace=False, direct_sync=True, direct_token=VALID_TOKEN)
            with self.assertRaises((R.RelayError, ValueError)):
                R.pair_direct(dev2)

    def test_pair_direct_rejects_mismatched_token_proof(self):
        dev = DirectSyncCompanion(
            direct_sync=True,
            direct_token=VALID_TOKEN,
            corrupt_server_token='f' * 32,
        )
        with self.assertRaises((R.RelayError, ValueError)):
            R.pair_direct(dev)


class PcAudioLanDirectSyncTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.vault = MemVault()
        self.store = RelayStore(Path(self._tmp.name) / 'relays.json', self.vault)

    def test_pair_lan_start_exposes_direct_sync_flag(self):
        for flag, expected in ((True, True), (False, False), (None, False)):
            with self.subTest(direct_sync=flag):
                dev = DirectSyncCompanion(direct_sync=flag)
                pending = pc_audio.pair_lan_start(host='192.168.1.50', transport_factory=lambda _u: dev)
                self.assertIs(pending['direct_sync'], expected)
                self.assertEqual(pending['hello']['relay_id'], dev.rid)

    def test_pair_lan_direct_completes_cpace_and_persists_history(self):
        dev = DirectSyncCompanion(direct_sync=True, direct_token=VALID_TOKEN)
        with mock.patch.object(pc_audio, '_save_cache') as save_cache:
            res = pc_audio.pair_lan_direct(
                host='192.168.1.50',
                store=self.store,
                transport_factory=lambda _u: dev,
            )
        save_cache.assert_called_once_with(dev.rid, 'http://192.168.1.50:47800')
        self.assertEqual(res['state'], 'PAIRED')
        self.assertEqual(res['pairing'], 'cpace-direct')
        self.assertEqual(res['relay_id'], dev.rid)
        self.assertEqual(res['serial'], 'wifi-192.168.1.50')
        self.assertEqual(res['aead'], 'aead1')

        loaded = self.store.load()
        self.assertEqual(len(loaded), 1)
        self.assertEqual(loaded[0][0], dev.rid)
        self.assertEqual(loaded[0][2], dev.key)
        self.assertTrue(self.store.ever_paired(relay_id=dev.rid))
        self.assertTrue(self.store.ever_paired(serial='wifi-192.168.1.50'))

        self.store.remove(dev.rid)
        self.assertTrue(self.store.ever_paired(relay_id=dev.rid))
        self.assertTrue(self.store.ever_paired(serial='wifi-192.168.1.50'))

    def test_pair_lan_direct_fails_closed_on_invalid_hello(self):
        cases = [
            ('direct_sync_false', DirectSyncCompanion(direct_sync=False)),
            ('missing_token', DirectSyncCompanion(direct_sync=True, direct_token=None)),
            ('bad_token', DirectSyncCompanion(direct_sync=True, direct_token='not-32-hex')),
            ('no_cpace', DirectSyncCompanion(cpace=False, direct_sync=True, direct_token=VALID_TOKEN)),
        ]
        with mock.patch.dict(os.environ, {'OPENBRIDGE_PAIRING_ALLOW_LEGACY': '1'}), \
                mock.patch.object(pc_audio, '_save_cache') as save_cache:
            for label, dev in cases:
                with self.subTest(case=label):
                    with self.assertRaises(pc_audio.AudioBridgeError):
                        pc_audio.pair_lan_direct(
                            host='192.168.1.50',
                            store=self.store,
                            transport_factory=lambda _u: dev,
                        )
        save_cache.assert_not_called()
        self.assertEqual(self.store.load(), [])
        self.assertFalse(self.store.ever_paired())


class ServerDirectSyncEndpointsTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.vault = MemVault()
        self.store = RelayStore(Path(self._tmp.name) / 'relays.json', self.vault)
        self.server = create_server(
            0,
            fabric_salt=b'test-salt',
            session_journal=SessionJournal(str(Path(self._tmp.name) / 'sessions.json')),
            relay_store=self.store,
        )
        self.addCleanup(self.server.server_close)

    def _start_http(self):
        thread = threading.Thread(target=self.server.serve_forever, kwargs={'poll_interval': 0.02}, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 2.0)
        self.addCleanup(self.server.shutdown)

    def _get_json(self, path):
        conn = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=5)
        try:
            conn.request('GET', path)
            resp = conn.getresponse()
            raw = resp.read().decode('utf-8')
            return resp.status, raw, json.loads(raw)
        finally:
            conn.close()

    @staticmethod
    def _find_relay_entry(body, rid):
        for val in body.values():
            if isinstance(val, list):
                for item in val:
                    if isinstance(item, dict) and item.get('relay_id') == rid:
                        return item
            elif isinstance(val, dict):
                if rid in val and isinstance(val[rid], dict):
                    return val[rid]
        return None

    def test_get_relay_direct_sync_lifecycle_and_no_key_leak(self):
        self._start_http()

        status, raw0, body0 = self._get_json('/api/relay-direct-sync')
        self.assertEqual(status, 200)
        self.assertIs(body0['any_ever_paired'], False)
        self.assertIsNone(self._find_relay_entry(body0, DEFAULT_RID))
        self.assertFalse(_contains_key_field(body0))

        dev = DirectSyncCompanion(relay_id=DEFAULT_RID, direct_sync=True, direct_token=VALID_TOKEN)
        with mock.patch.object(self.server.android, 'relay_urls', return_value=['http://127.0.0.1:47800']), \
                mock.patch.object(self.server.android, 'lan_url_for_relay', return_value=None), \
                mock.patch.object(self.server.android, 'serial_for', return_value='SER-DIRECT-1'):
            paired = self.server.relay_action(
                '/api/relay-pair-start',
                {'device_id': 'h1', 'direct': True},
                transport_factory=lambda _u: dev,
            )
        self.assertEqual(paired['state'], 'PAIRED')

        status1, raw1, body1 = self._get_json('/api/relay-direct-sync')
        self.assertEqual(status1, 200)
        self.assertIs(body1['any_ever_paired'], True)
        self.assertFalse(_contains_key_field(body1))
        self.assertNotIn(dev.key.hex(), raw1)
        entry1 = self._find_relay_entry(body1, DEFAULT_RID)
        self.assertIsNotNone(entry1)
        self.assertEqual(entry1['serial'], 'SER-DIRECT-1')
        self.assertIs(entry1['paired'], True)
        self.assertIs(entry1['direct_sync'], True)

        # Unpair / remove active relay and secret: history must keep any_ever_paired=True
        self.store.remove(DEFAULT_RID)
        self.server.relays.relays.pop(DEFAULT_RID, None)

        status2, raw2, body2 = self._get_json('/api/relay-direct-sync')
        self.assertEqual(status2, 200)
        self.assertIs(body2['any_ever_paired'], True)
        self.assertFalse(_contains_key_field(body2))
        self.assertNotIn(dev.key.hex(), raw2)
        entry2 = self._find_relay_entry(body2, DEFAULT_RID)
        self.assertIsNotNone(entry2)
        self.assertEqual(entry2['serial'], 'SER-DIRECT-1')
        self.assertIs(entry2['paired'], False)

    def test_pair_start_direct_succeeds_immediately_with_aead1(self):
        dev = DirectSyncCompanion(relay_id=DEFAULT_RID, direct_sync=True, direct_token=VALID_TOKEN)
        with mock.patch.object(self.server.android, 'relay_urls', return_value=['http://127.0.0.1:47800']), \
                mock.patch.object(self.server.android, 'lan_url_for_relay', return_value=None), \
                mock.patch.object(self.server.android, 'serial_for', return_value='SER-DIRECT-2'):
            res = self.server.relay_action(
                '/api/relay-pair-start',
                {'device_id': 'h1', 'direct': True},
                transport_factory=lambda _u: dev,
            )
        self.assertEqual(res['state'], 'PAIRED')
        self.assertEqual(res['pairing'], 'cpace-direct')
        self.assertEqual(res['relay_id'], DEFAULT_RID)
        self.assertIs(res['direct_sync'], True)
        self.assertIn('aead1', res['declared'].get('capabilities', []))
        self.assertEqual(self.server.relays.relays[DEFAULT_RID]['aead'], 'aead1')
        self.assertEqual(self.server.relays.relays[DEFAULT_RID]['key'], dev.key)
        self.assertNotIn('h1', self.server.relay_pending)
        self.assertTrue(self.store.ever_paired(relay_id=DEFAULT_RID))
        self.assertTrue(self.store.ever_paired(serial='SER-DIRECT-2'))

    def test_pair_start_rejects_qr_and_direct_combined(self):
        dev = DirectSyncCompanion()
        with self.assertRaises(R.RelayError):
            self.server.relay_action(
                '/api/relay-pair-start',
                {'device_id': 'h1', 'qr': True, 'direct': True},
                transport_factory=lambda _u: dev,
            )
        self.assertNotIn('h1', self.server.relay_pending)
        self.assertEqual(dev.transcript, [])

    def test_pair_start_direct_fails_cleanly_without_stale_pending(self):
        cases = [
            ('direct_sync_false', DirectSyncCompanion(direct_sync=False)),
            ('direct_sync_missing', DirectSyncCompanion(direct_sync=None)),
            ('bad_token', DirectSyncCompanion(direct_sync=True, direct_token='zz-not-valid')),
            ('missing_token', DirectSyncCompanion(direct_sync=True, direct_token=None)),
            ('no_cpace', DirectSyncCompanion(cpace=False, direct_sync=True, direct_token=VALID_TOKEN)),
            ('mismatched_proof', DirectSyncCompanion(direct_sync=True, direct_token=VALID_TOKEN, corrupt_server_token='e' * 32)),
        ]
        with mock.patch.dict(os.environ, {'OPENBRIDGE_PAIRING_ALLOW_LEGACY': '1'}), \
                mock.patch.object(self.server.android, 'relay_urls', return_value=['http://127.0.0.1:47800']), \
                mock.patch.object(self.server.android, 'lan_url_for_relay', return_value=None), \
                mock.patch.object(self.server.android, 'serial_for', return_value='SER-FAIL'):
            for label, dev in cases:
                with self.subTest(case=label):
                    with self.assertRaises(R.RelayError):
                        self.server.relay_action(
                            '/api/relay-pair-start',
                            {'device_id': 'h1', 'direct': True},
                            transport_factory=lambda _u: dev,
                        )
                    self.assertNotIn('h1', self.server.relay_pending)
                    self.assertNotIn(dev.rid, self.server.relays.relays)

    def test_pair_start_normal_and_qr_forward_direct_sync_flag(self):
        with mock.patch.object(self.server.android, 'relay_urls', return_value=['http://127.0.0.1:47800']), \
                mock.patch.object(self.server.android, 'lan_url_for_relay', return_value=None), \
                mock.patch.object(self.server.android, 'serial_for', return_value='SER-FWD'):
            for flag in (True, False):
                with self.subTest(mode='code', direct_sync=flag):
                    dev = DirectSyncCompanion(direct_sync=flag)
                    start = self.server.relay_action(
                        '/api/relay-pair-start',
                        {'device_id': f'h-code-{flag}'},
                        transport_factory=lambda _u: dev,
                    )
                    self.assertEqual(start['state'], 'CODE_SHOWN_ON_DEVICE')
                    self.assertIs(start['direct_sync'], flag)

                with self.subTest(mode='qr', direct_sync=flag):
                    dev_qr = DirectSyncCompanion(direct_sync=flag)
                    start_qr = self.server.relay_action(
                        '/api/relay-pair-start',
                        {'device_id': f'h-qr-{flag}', 'qr': True},
                        transport_factory=lambda _u: dev_qr,
                    )
                    self.assertIs(start_qr['direct_sync'], flag)


class CompanionJavaDirectSyncContractTest(unittest.TestCase):
    def _read_java(self, filename):
        path = COMPANION_SRC / filename
        self.assertTrue(path.is_file(), f'Expected Companion source file: {path}')
        return path.read_text(encoding='utf-8')

    def test_bgprefs_direct_sync_contract(self):
        src = self._read_java('BgPrefs.java')
        self.assertRegex(src, r'\bKEY_EVER_PAIRED\b')
        self.assertRegex(src, r'\bKEY_DIRECT_SYNC\b')
        self.assertIn('"ever_paired"', src)
        self.assertIn('"direct_sync"', src)

    def test_relay_server_direct_sync_security_invariants(self):
        src = self._read_java('RelayServer.java')
        bg = self._read_java('BgPrefs.java')
        self.assertRegex(src + '\n' + bg, r'\bDIRECT_PAIR_TTL_MS\b')
        self.assertRegex(src, r'\beverPaired\s*\(')
        self.assertRegex(src, r'\bdirectSyncEnabled\s*\(')
        self.assertRegex(src, r'\bsetDirectSync\s*\(')
        self.assertIn('direct_sync', src)
        self.assertIn('direct_token', src)
        self.assertRegex(src, r'(?i)full[_]?control')
        self.assertRegex(src, r'(?i)(require[_]?aead|aead[_]?required)')
        self.assertRegex(src, r'(?i)foreground')

    def test_settings_and_main_activity_gate_visibility_on_ever_paired(self):
        for filename in ('SettingsActivity.java', 'MainActivity.java'):
            with self.subTest(file=filename):
                src = self._read_java(filename)
                self.assertRegex(src, r'\beverPaired\s*\(')
                self.assertRegex(src, r'(?i)direct[_]?sync')
                self.assertRegex(src, r'(setVisibility|View\.GONE|View\.VISIBLE|addView)')

    def test_l_java_contains_direct_sync_french_translations(self):
        src = self._read_java('L.java')
        self.assertRegex(src, r'(?i)direct[\s_-]?sync')
        self.assertRegex(
            src,
            r'(?i)(sync\w*\s+direct\w*|(?:re)?connexion\s+direct\w*|(?:ap)?pairage\s+direct\w*|sans\s+(?:\w+\s+){0,2}code)',
        )


if __name__ == '__main__':
    unittest.main()
