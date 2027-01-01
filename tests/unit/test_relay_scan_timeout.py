import unittest
from unittest import mock

from src.fabric import relay as relay_mod


class RelayScanTimeoutTests(unittest.TestCase):
    def test_scan_uses_full_timeout_on_lan_while_get_status_stays_fail_fast(self):
        lan_url = 'http://192.168.1.11:47800/relay'
        adb_url = 'http://127.0.0.1:47801/relay'
        recorded = []
        fail_lan_on_status = True

        def recording_factory(url, timeout):
            def _call(relay_entry, message):
                op = str(message.get('op', ''))
                recorded.append((url, timeout, op))
                if op == 'get_status' and url == lan_url and fail_lan_on_status:
                    raise TimeoutError('simulated LAN timeout')
                return {'ok': True, 'url': url, 'timeout': timeout, 'op': op}
            return _call

        send = relay_mod.failover_transport(
            [lan_url, adb_url], timeout=25.0, lan_timeout=3.0,
            transport_factory=recording_factory)
        entry = {'key': b'k' * 32, 'urls': [lan_url, adb_url], 'send': send}

        # 1. Short op (get_status): LAN stays fail-fast at 3s, then fails over to loopback at 25s.
        status_reply = entry['send'](entry, {'op': 'get_status'})
        self.assertTrue(status_reply['ok'])
        self.assertEqual(recorded, [(lan_url, 3.0, 'get_status'), (adb_url, 25.0, 'get_status')])

        # 2. Long op (scan, seconds=8): LAN gets 8 + margin so it finishes without failover/replay.
        recorded.clear()
        dur = min(8, relay_mod.MAX_SCAN_SECONDS)
        scan_timeout = float(dur) + relay_mod.SCAN_TIMEOUT_MARGIN
        scan_reply = relay_mod.send_with_timeout(
            lambda r, m: r['send'](r, m), entry,
            {'op': 'start_discovery', 'seconds': dur}, scan_timeout)
        self.assertTrue(scan_reply['ok'])
        self.assertEqual(len(recorded), 1)
        self.assertEqual(recorded[0][0], lan_url)
        self.assertAlmostEqual(recorded[0][1], scan_timeout)
        self.assertGreaterEqual(recorded[0][1], 8.0 + relay_mod.SCAN_TIMEOUT_MARGIN)

        # 3. Over-cap scan request still respects MAX_SCAN_SECONDS + margin.
        recorded.clear()
        capped = min(999, relay_mod.MAX_SCAN_SECONDS)
        capped_timeout = float(capped) + relay_mod.SCAN_TIMEOUT_MARGIN
        relay_mod.send_with_timeout(
            lambda r, m: r['send'](r, m), entry,
            {'op': 'start_discovery', 'seconds': capped}, capped_timeout)
        self.assertEqual(len(recorded), 1)
        self.assertAlmostEqual(recorded[0][1], capped_timeout)

    def test_encrypting_send_forwards_timeout_override(self):
        from src.fabric import aead as aead_mod
        lan_url = 'http://192.168.1.11:47800/relay'
        recorded = []

        key = b'k' * 32
        rid = 'relay-abc123'
        aad_back = aead_mod.aad_for(rid, 'relay>pc')

        def recording_factory(url, timeout):
            def _call(relay_entry, message):
                recorded.append((url, timeout))
                self.assertEqual(message.get('enc'), aead_mod.VERSION)
                return aead_mod.seal(key, aad_back, b'{"ok": true}')
            return _call

        inner = relay_mod.failover_transport([lan_url], timeout=25.0, lan_timeout=3.0,
                                             transport_factory=recording_factory)
        wrapped = aead_mod.encrypting_send(inner, rid)
        self.assertTrue(callable(getattr(wrapped, 'send_with_timeout', None)))
        self.assertEqual(tuple(getattr(wrapped, 'urls', ())), (lan_url,))
        entry = {'key': key, 'send': wrapped}
        reply = relay_mod.send_with_timeout(lambda r, m: r['send'](r, m), entry, {'op': 'x'}, 30.0)
        self.assertEqual(reply, {'ok': True})
        self.assertEqual([t for _, t in recorded], [30.0])

    def test_absent_phone_still_fails_over_fast_during_a_long_operation(self):
        lan_url, adb_url = 'http://192.168.1.11:47800', 'http://127.0.0.1:47801'
        attempts = []

        def absent(address, timeout=None, *args, **kwargs):
            attempts.append((address[0], timeout))
            raise TimeoutError('timed out')

        send = relay_mod.failover_transport([lan_url, adb_url], timeout=25.0, lan_timeout=3.0)
        with mock.patch('socket.create_connection', absent), self.assertRaises(OSError):
            send.send_with_timeout(None, {'op': 'get_commands'}, 60.0)
        self.assertEqual(attempts, [('192.168.1.11', 3.0), ('127.0.0.1', 25.0)])


if __name__ == '__main__':
    unittest.main()
