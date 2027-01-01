"""Companion command drain: get_commands -> parse/transcribe -> report_command.

The Companion queues owner-typed and owner-spoken commands on-device; without a
drain the queue is never read and the screen stays on "Got it" forever. These
tests pin the drain contract against a fake relay with REAL crypto both ways.
"""
import hashlib
import json
import secrets
import threading
import time
import types
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from src.fabric import relay as R
from src.runtime import command as CMD

KEY = b'\x2a' * 32
RID = 'relay-draintest1'


def signed_reply(params):
    now = int(time.time())
    msg = {'protocol': R.PROTOCOL, 'relay_id': RID, 'op': 'reply', 'params': params,
           'nonce': secrets.token_hex(12), 'issued_at': now, 'expires_at': now + 60}
    return {**msg, 'mac': R.sign(KEY, msg)}


def text_cmd(text='allume la lampe du salon', lang='fr'):
    return {'request_id': secrets.token_hex(16), 'kind': 'text', 'text': text,
            'lang': lang, 'quality': 'auto'}


def voice_cmd(pcm, lang='fr'):
    return {'request_id': secrets.token_hex(16), 'kind': 'voice', 'clip_id': 'vabc12',
            'bytes': len(pcm), 'sha256': hashlib.sha256(pcm).hexdigest(),
            'lang': lang, 'quality': 'auto'}


class FakeRelay:
    """In-memory relay: verifies PC signatures, serves canned commands, records reports."""

    def __init__(self, commands=(), fail_ops=()):
        self.commands = list(commands)
        self.fail_ops = set(fail_ops)
        self.reports = []
        self.ops = []
        self.seen = {}

    def send(self, relay, msg):
        R.verify(KEY, msg, self.seen)
        self.ops.append(msg['op'])
        if msg['op'] in self.fail_ops:
            raise OSError('relay unreachable')
        if msg['op'] == 'get_commands':
            cmds, self.commands = self.commands, []
            return signed_reply({'commands': cmds})
        if msg['op'] == 'report_command':
            p = msg['params']
            self.reports.append((p['request_id'], p['status'], p['text']))
            return signed_reply({})
        raise AssertionError('unexpected op ' + msg['op'])


def make_server(fake, caps=('command_submit',)):
    mgr = R.RelayManager(lambda relay, msg: relay['send'](relay, msg))
    mgr.enroll(RID, KEY, 'dev-1', {'capabilities': list(caps), 'permissions': {}})
    mgr.relays[RID]['send'] = fake.send
    mgr.relays[RID]['url'] = 'http://127.0.0.1:9/'
    return types.SimpleNamespace(relays=mgr)


def resolved(text):
    return {'intent': {'status': 'resolved', 'outcome': 'Would run: ' + text[:60],
                       'skill_id': 'demo.echo', 'targets': [], 'params': {},
                       'confidence': 0.9, 'ambiguities': []}}


class DrainTests(unittest.TestCase):
    def test_text_command_reported(self):
        from src.runtime import command_drain as D
        c = text_cmd()
        fake = FakeRelay([c])
        stats = D.poll_once(make_server(fake), parse_fn=lambda s, b: resolved(b['text']), sync=True)
        self.assertEqual(stats['commands'], 1)
        self.assertEqual(stats['reported'], 1)
        self.assertEqual(len(fake.reports), 1)
        rid, status, text = fake.reports[0]
        self.assertEqual(rid, c['request_id'])
        self.assertEqual(status, 'resolved')
        self.assertIn('lampe', text)

    def test_empty_queue_nothing_reported(self):
        from src.runtime import command_drain as D
        fake = FakeRelay([])
        stats = D.poll_once(make_server(fake), parse_fn=lambda s, b: resolved('x'), sync=True)
        self.assertEqual(stats['commands'], 0)
        self.assertEqual(fake.reports, [])
        self.assertIn('get_commands', fake.ops)

    def test_relay_without_capability_skipped(self):
        from src.runtime import command_drain as D
        fake = FakeRelay([text_cmd()])
        stats = D.poll_once(make_server(fake, caps=('ble_scan',)),
                            parse_fn=lambda s, b: resolved('x'), sync=True)
        self.assertEqual(stats['relays_polled'], 0)
        self.assertEqual(fake.ops, [])

    def test_unreachable_relay_skipped_not_crashed(self):
        from src.runtime import command_drain as D
        fake = FakeRelay([text_cmd()], fail_ops=('get_commands',))
        stats = D.poll_once(make_server(fake), parse_fn=lambda s, b: resolved('x'), sync=True)
        self.assertEqual(stats['commands'], 0)
        self.assertEqual(fake.reports, [])
        self.assertTrue(stats['errors'])

    def test_voice_clip_transcribed_parsed_reported(self):
        from src.runtime import command_drain as D
        pcm = b'\x01\x02' * 9000  # 18000 bytes of fake 16 kHz PCM16
        c = voice_cmd(pcm)
        fake = FakeRelay([c])
        seen = {}

        def fetch(url, key, clip_id, nbytes, sha, **kw):
            seen['clip'] = clip_id
            self.assertEqual(nbytes, len(pcm))
            return pcm

        stats = D.poll_once(make_server(fake),
                            parse_fn=lambda s, b: resolved(b['text']),
                            fetch_voice_fn=fetch,
                            transcribe_fn=lambda p, lang: 'allume la lampe', sync=True)
        self.assertEqual(seen.get('clip'), 'vabc12')
        self.assertEqual(stats['reported'], 1)
        self.assertIn('lampe', fake.reports[0][2])

    def test_voice_without_transcription_reports_honestly(self):
        from src.runtime import command_drain as D
        pcm = b'\x00' * 32000  # 1 s of silence
        c = voice_cmd(pcm)
        fake = FakeRelay([c])
        stats = D.poll_once(make_server(fake),
                            parse_fn=lambda s, b: resolved('x'),
                            fetch_voice_fn=lambda *a, **k: pcm,
                            transcribe_fn=None,
                            stt_available=False, sync=True)
        self.assertEqual(stats['reported'], 1)
        rid, status, text = fake.reports[0]
        self.assertEqual(status, 'escalation_required')
        self.assertIn('transcription', text.lower())

    def test_parse_error_reported_not_stuck(self):
        from src.runtime import command_drain as D
        c = text_cmd('???')
        fake = FakeRelay([c])

        def bad_parse(s, b):
            raise CMD.CommandError(400, 'text must be 1..2000 characters')

        stats = D.poll_once(make_server(fake), parse_fn=bad_parse, sync=True)
        self.assertEqual(stats['reported'], 1)
        self.assertEqual(fake.reports[0][1], 'escalation_required')

    def test_time_is_answered_without_a_command_model(self):
        # Regression (W6, 2027-01-01): "Quelle heure est-il ?" came back as "all local tiers failed".
        from src.runtime import command_drain as D
        fake = FakeRelay([text_cmd('Quelle heure est-il ?'), text_cmd('What time is it?', 'en')])
        D.poll_once(make_server(fake), parse_fn=lambda s, b: self.fail('the order parser must not run'), sync=True)
        self.assertRegex(fake.reports[0][2], r'^Il est \d{1,2} h \d\d\.$')
        self.assertRegex(fake.reports[1][2], r'^It is \d{1,2}:\d\d\.$')
        self.assertEqual([r[1] for r in fake.reports], ['resolved', 'resolved'])

    def test_unanswered_question_is_reported_in_plain_words(self):
        from src.runtime import command_drain as D
        fake = FakeRelay([text_cmd('Quelle est la capitale du Japon ?')])
        doc = {'intent': {'status': 'escalation_required', 'ambiguities': ['all local tiers failed']}}
        D.poll_once(make_server(fake), parse_fn=lambda s, b: doc, sync=True)
        self.assertEqual(fake.reports[0][1], 'escalation_required')
        self.assertIn('pas reconnu d’ordre', fake.reports[0][2])

    def test_async_workers_report_without_blocking(self):
        from src.runtime import command_drain as D
        c = text_cmd()
        fake = FakeRelay([c])
        stats = D.poll_once(make_server(fake), parse_fn=lambda s, b: resolved(b['text']))
        self.assertEqual(stats['commands'], 1)  # dispatched, worker still running
        for _ in range(100):
            if fake.reports:
                break
            time.sleep(0.05)
        self.assertEqual(len(fake.reports), 1)
        self.assertEqual(fake.reports[0][0], c['request_id'])

    def test_report_failure_counted_not_crashed(self):
        from src.runtime import command_drain as D
        fake = FakeRelay([text_cmd()], fail_ops=('report_command',))
        stats = D.poll_once(make_server(fake), parse_fn=lambda s, b: resolved('x'), sync=True)
        self.assertEqual(stats['commands'], 1)
        self.assertEqual(stats['reported'], 0)
        self.assertTrue(stats['errors'])

    def test_text_command_executes_without_voice_orders(self):
        from src.runtime import command_drain as D
        from src.runtime import device_names as DN
        from tests.runtime.test_device_names import add
        from tests.runtime.test_routing import Clock, world
        server, _keys = world(Clock())
        reg = server.fabric_registry
        usb = add(reg, 'op-usb1', 'plug', 'Multiprise USB 1', ha='switch.multiprise_usb_1')
        server.fabric_snapshot = reg.snapshot()
        DN.api_set(server, {'device_key': usb, 'name': 'Port USB 1'})   # voice_orders stays False
        mgr = R.RelayManager(lambda relay, msg: relay['send'](relay, msg))
        mgr.enroll(RID, KEY, 'dev-1', {'capabilities': ['command_submit'], 'permissions': {}, 'aead': 'aead1'})
        mgr.relays[RID]['aead'] = 'aead1'
        fake = FakeRelay([text_cmd('eteins le port usb 1')])
        mgr.relays[RID]['send'] = fake.send
        mgr.relays[RID]['url'] = 'http://127.0.0.1:9/'
        server.relays = mgr
        calls = []
        orig_approve, orig_execute = CMD.approve, CMD.execute
        CMD.approve = lambda s, d: (calls.append(('approve', d)), ('preview',))[1]
        CMD.execute = lambda s, d, consent=False, preview=None: (calls.append(('execute', consent)), {'state': 'VERIFIED'})[1]
        try:
            stats = D.poll_once(server, sync=True)
        finally:
            CMD.approve, CMD.execute = orig_approve, orig_execute
        self.assertEqual(stats['commands'], 1)
        self.assertTrue(any(c[0] == 'execute' and c[1] is True for c in calls), calls)
        self.assertEqual(fake.reports[0][1], 'resolved')


class LongPollTimeout(unittest.TestCase):
    """The phone removes an order from its queue as it answers, so the PC must outlast the long poll."""

    LAN = 'http://192.168.1.11:47800'

    def server_for(self, sends):
        mgr = R.RelayManager(lambda relay, msg: relay['send'](relay, msg))
        for rid, send in sends.items():
            mgr.enroll(rid, KEY, 'dev-' + rid, {'capabilities': ['command_submit'], 'permissions': {}})
            mgr.relays[rid]['send'] = send
        return types.SimpleNamespace(relays=mgr)

    def recording_send(self, rid, fake, recorded):
        """The sealed LAN transport the server builds, with the network replaced by `fake`."""
        from src.fabric import aead

        def factory(url, timeout):
            def call(relay, envelope):
                msg = json.loads(aead.open_(KEY, aead.aad_for(rid, 'pc>relay'), envelope))
                recorded.append((msg['op'], timeout, msg.get('params', {}).get('wait_ms')))
                return aead.seal(KEY, aead.aad_for(rid, 'relay>pc'), json.dumps(fake.send(relay, msg)).encode())
            return call
        return aead.encrypting_send(R.failover_transport([self.LAN], transport_factory=factory), rid)

    def wait_for_report(self, fake):
        for _ in range(100):
            if fake.reports:
                return
            time.sleep(0.05)
        self.fail('the order was never reported')

    def test_pc_waits_longer_than_the_phone_for_get_commands_only(self):
        from src.runtime import command_drain as D
        fake, recorded = FakeRelay([text_cmd()]), []
        server = self.server_for({RID: self.recording_send(RID, fake, recorded)})
        stats = D.poll_once(server, parse_fn=lambda s, b: resolved(b['text']), long_poll=True)
        self.assertEqual(stats['errors'], [])
        self.wait_for_report(fake)
        op, timeout, wait_ms = recorded[0]
        self.assertEqual((op, wait_ms), ('get_commands', 3000))
        self.assertGreaterEqual(timeout, wait_ms / 1000 + 1)
        self.assertEqual(recorded[1][:2], ('report_command', 3))      # every other operation stays fail-fast

    def test_several_relays_keep_the_short_wait_and_the_fast_timeout(self):
        from src.runtime import command_drain as D
        recorded, other = [], 'relay-draintest2'
        server = self.server_for({rid: self.recording_send(rid, FakeRelay(), recorded) for rid in (RID, other)})
        # FakeRelay signs as RID, so the second reply is refused here; only the outgoing calls matter.
        D.poll_once(server, long_poll=True)
        self.assertEqual(recorded, [('get_commands', 3, 1000)] * 2)

    def test_order_answered_after_the_fast_timeout_is_not_lost(self):
        from src.runtime import command_drain as D
        fake = FakeRelay([text_cmd()])

        class Phone(BaseHTTPRequestHandler):
            def do_POST(self):
                msg = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                body = json.dumps(fake.send(None, msg)).encode()      # dequeued from here on
                if msg['op'] == 'get_commands':
                    time.sleep(msg['params']['wait_ms'] / 1000 + 0.3)
                try:
                    self.send_response(200)
                    self.send_header('Content-Length', str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                except OSError:
                    pass                                              # the PC already gave up

            def log_message(self, *args):
                pass

        httpd = ThreadingHTTPServer(('127.0.0.1', 0), Phone)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        # Same race as 3000 ms against 3 s, ten times faster (loopback takes `timeout`, not `lan_timeout`).
        send = R.failover_transport(['http://127.0.0.1:%d' % httpd.server_port], timeout=0.3)
        stats = D.poll_once(self.server_for({RID: send}), parse_fn=lambda s, b: resolved(b['text']),
                            long_poll=True, wait_ms=300)
        self.assertEqual(stats['errors'], [])
        self.assertEqual(stats['commands'], 1)
        self.wait_for_report(fake)


if __name__ == '__main__':
    unittest.main()
