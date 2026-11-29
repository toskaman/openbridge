"""QR-code pairing (SIMULATED_VERIFIED: Python mirror of RelayServer.java's QR path, real CPace, no device)."""
import os
import tempfile
import time
import unittest
from unittest import mock
from urllib.parse import parse_qs, urlsplit

from src.fabric import cpace as C
from src.fabric import pairing_qr as Q
from src.fabric import relay as R
from src.runtime import qr


class QRCompanion:
    """Mirror of RelayServer.java: pairRequest (code_from pc), pairPoll, scanned, confirmPairing, retryQr."""

    def __init__(self, relay_id='relay-0123456789ab', supports_qr=True):
        self.rid, self.supports_qr = relay_id, supports_qr
        self.failed, self.key, self.code, self.share, self.qr = 0, None, None, None, False

    def __call__(self, _relay, msg):
        op = msg.get('op')
        if op == 'pair_request':
            self.pc, self.rn = msg['pc_nonce'], os.urandom(8).hex()
            self.qr = self.supports_qr and msg.get('code_from') == 'pc' and R.PAKE in (msg.get('pake') or [])
            self.code, self.scalar, self.share = (None if self.qr else '424242'), None, None
            hello = {'protocol': R.PROTOCOL, 'relay_id': self.rid, 'relay_nonce': self.rn, 'declared': {}}
            if self.qr:
                return dict(hello, pake=R.PAKE, awaiting='scan')
            self._share()
            return dict(hello, pake=R.PAKE, pake_share=self.share.hex())
        if op == 'pair_poll':
            if not self.qr or msg.get('pc_nonce') != self.pc:
                raise R.RelayError('no QR pairing in progress')
            hello = {'protocol': R.PROTOCOL, 'relay_id': self.rid, 'relay_nonce': self.rn, 'pake': R.PAKE}
            return dict(hello, awaiting='scan') if self.share is None else dict(hello, pake_share=self.share.hex(), declared={})
        return self._confirm(msg)

    def _share(self):
        g = C.generator(self.code.encode(), self.rid.encode(), (self.rn + self.pc).encode())
        self.scalar, self.share = C.share(g)

    def scanned(self, relay, nonce, code):
        if not self.qr:
            return 'No pairing is waiting.'
        if self.failed >= 5:
            return 'Pairing locked.'
        if self.share is not None:
            return 'This pairing code was already used.'
        if relay is not None and relay != self.rid:
            return 'This QR code is for another device.'
        if nonce is not None and (len(nonce) < 16 or not self.pc.startswith(nonce)):
            return 'This QR code is from an older pairing.'
        if not (code or '').isdigit() or not 8 <= len(code) <= 12:
            return 'Not an OpenBridge pairing code.'
        self.code = code
        self._share()
        return None

    def scan_link(self, url):
        q = {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}
        return self.scanned(q.get('r'), q.get('n'), q.get('c'))

    def _retry(self):
        if self.qr:
            self.code = self.scalar = self.share = None

    def _confirm(self, msg):
        if self.code is None or self.scalar is None:
            raise R.RelayError('not paired')
        ya = bytes.fromhex(msg.get('pake_share') or '00')
        try:
            k = C.isk(self.scalar, ya, (self.rn + self.pc).encode(), ya, self.share)[:32]
            R.verify(k, msg, None)
        except (R.RelayError, C.CPaceError, ValueError):
            self.failed += 1
            self._retry()
            raise R.RelayError('not paired')
        self.key, self.qr = k, False
        now = int(time.time())
        rep = {'protocol': R.PROTOCOL, 'relay_id': self.rid, 'op': 'reply', 'params': {'capabilities': ['ble_scan']},
               'nonce': os.urandom(6).hex(), 'issued_at': now, 'expires_at': now + 30}
        return {**rep, 'mac': R.sign(k, rep)}


class QrPairing(unittest.TestCase):
    def setUp(self):
        from src.server import create_server
        from src.fabric.session import SessionJournal
        self.server = create_server(0, fabric_salt=b's', session_journal=SessionJournal(tempfile.mkdtemp() + '/s.json'))
        self.addCleanup(self.server.server_close)
        for name, value in (('relay_urls', ['http://127.0.0.1:47800']), ('lan_url_for_relay', None), ('serial_for', 'SERIAL')):
            p = mock.patch.object(self.server.android, name, return_value=value)
            p.start()
            self.addCleanup(p.stop)
        self.dev = QRCompanion()

    def act(self, path, body):
        return self.server.relay_action(path, body, transport_factory=lambda u: self.dev)

    def start(self):
        return self.act('/api/relay-pair-start', {'device_id': 'h1', 'qr': True})

    def test_scan_pairs_with_nothing_typed(self):
        start = self.start()
        self.assertEqual((start['state'], start['pairing']), ('SCAN_QR_ON_DEVICE', 'cpace'))
        self.assertRegex(start['code'], r'^\d{5} \d{5}$')
        self.assertTrue(start['qr_svg'].startswith('<svg') and 'OpenBridge pairing QR code' in start['qr_svg'])
        self.assertTrue(start['link'].startswith('openbridge://pair?r=relay-0123456789ab&n='))
        self.assertIsNone(self.dev.code)                                   # the Companion shows no code of its own
        self.assertEqual(self.act('/api/relay-pair-poll', {'device_id': 'h1'})['state'], 'WAITING_FOR_SCAN')
        self.assertIsNone(self.dev.scan_link(start['link']))
        done = self.act('/api/relay-pair-poll', {'device_id': 'h1'})
        self.assertEqual((done['state'], done['relay_id'], done['pairing']), ('PAIRED', 'relay-0123456789ab', 'cpace'))
        self.assertEqual(self.server.relays.relays['relay-0123456789ab']['key'], self.dev.key)
        self.assertNotIn('h1', self.server.relay_pending)

    def test_an_old_or_foreign_qr_code_is_refused_and_a_code_works_once(self):
        start = self.start()
        q = parse_qs(urlsplit(start['link']).query)
        self.assertIsNotNone(self.dev.scanned(q['r'][0], 'ab' * 8, q['c'][0]))        # QR of an earlier pairing
        self.assertIsNotNone(self.dev.scanned('relay-ffffffffffff', q['n'][0], q['c'][0]))
        self.assertIsNotNone(self.dev.scanned(q['r'][0], q['n'][0], 'hello'))
        self.assertIsNone(self.dev.scan_link(start['link']))
        self.assertEqual(self.dev.scan_link(start['link']), 'This pairing code was already used.')
        self.assertEqual(self.act('/api/relay-pair-poll', {'device_id': 'h1'})['state'], 'PAIRED')
        with self.assertRaises(R.RelayError):                              # nothing pending any more: replay refused
            self.act('/api/relay-pair-poll', {'device_id': 'h1'})

    def test_a_wrong_typed_code_is_counted_and_asked_again(self):
        start = self.start()
        self.assertIsNone(self.dev.scanned(None, None, '1234567890'))
        again = self.act('/api/relay-pair-poll', {'device_id': 'h1'})
        self.assertEqual(again['state'], 'WAITING_FOR_SCAN')
        self.assertIn('retry', again)
        self.assertEqual((self.server.relay_pending['h1']['attempts'], self.dev.failed), (1, 1))
        self.assertIsNone(self.dev.scanned(None, None, start['code'].replace(' ', '')))
        self.assertEqual(self.act('/api/relay-pair-poll', {'device_id': 'h1'})['state'], 'PAIRED')

    def test_the_typed_pc_path_is_closed_during_a_qr_pairing(self):
        start = self.start()
        with self.assertRaises(R.RelayError):
            self.act('/api/relay-pair-confirm', {'device_id': 'h1', 'code': start['code'].replace(' ', '')})

    def test_the_qr_code_expires(self):
        self.start()
        later = time.monotonic() + 121
        with mock.patch('time.monotonic', return_value=later), self.assertRaises(R.RelayError) as e:
            self.act('/api/relay-pair-poll', {'device_id': 'h1'})
        self.assertIn('expired', str(e.exception))
        self.assertNotIn('h1', self.server.relay_pending)

    def test_an_older_companion_falls_back_to_its_own_code(self):
        self.dev = QRCompanion(supports_qr=False)
        start = self.start()
        self.assertEqual(start['state'], 'CODE_SHOWN_ON_DEVICE')
        self.assertEqual(self.act('/api/relay-pair-confirm', {'device_id': 'h1', 'code': '424242'})['state'], 'PAIRED')

    def test_a_reply_from_another_pairing_is_refused(self):
        start = self.start()
        hello = self.server.relay_pending['h1']['hello']
        with self.assertRaises(R.RelayError):
            Q.scanned_hello(hello, dict(hello, relay_nonce='00' * 8, awaiting='scan'))
        self.assertEqual(Q.link('relay-x', 'ab' * 16, '0123456789'), 'openbridge://pair?r=relay-x&n=abababababababab&c=0123456789')
        self.assertTrue(start['link'].endswith('&c=' + start['code'].replace(' ', '')))


class Encoder(unittest.TestCase):
    def test_qr_codes_decode(self):
        try:
            import cv2
            import numpy as np
        except ImportError:
            self.skipTest('opencv not installed (pip install opencv-python-headless)')
        for text in ('A', 'openbridge://pair?r=relay-f46bb37d5c74&n=0123456789abcdef&c=4829173650', 'é' * 60, 'z' * 213):
            m = qr.matrix(text)
            n = len(m)
            img = np.full((n + 8, n + 8), 255, np.uint8)
            for r, row in enumerate(m):
                for c, v in enumerate(row):
                    if v:
                        img[r + 4, c + 4] = 0
            img = cv2.resize(img, ((n + 8) * 8, (n + 8) * 8), interpolation=cv2.INTER_NEAREST)
            self.assertEqual(cv2.QRCodeDetector().detectAndDecode(img)[0], text)

    def test_sizes_and_limits(self):
        self.assertEqual(len(qr.matrix('hello')), 21)                      # version 1
        self.assertEqual(len(qr.matrix(Q.link('relay-f46bb37d5c74', 'ab' * 16, '0123456789'))), 37)   # version 5
        with self.assertRaises(qr.QRError):
            qr.matrix('x' * 214)
        self.assertIn('aria-label="a &amp; b"', qr.svg('x', label='a & b'))


if __name__ == '__main__':
    unittest.main()
