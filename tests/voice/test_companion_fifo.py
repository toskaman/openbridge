"""Signed in-memory relays with controlled transcription latency."""
import threading
import unittest
from unittest.mock import patch

from src.runtime import command, command_drain
from tests.runtime.test_command_drain import FakeRelay, make_server, text_cmd, voice_cmd, resolved
from tests.voice.companion_bench import fixture


class ObservedRelay(FakeRelay):
    def __init__(self, items, count):
        super().__init__(items)
        self.count = count
        self.complete = threading.Event()

    def send(self, relay, msg):
        result = super().send(relay, msg)
        if len(self.reports) == self.count:
            self.complete.set()
        return result


class OrderedDrainTests(unittest.TestCase):
    def test_slow_voice_cannot_overtake_a_later_cancellation(self):
        for split in (False, True):
            with self.subTest(split=split):
                self.simulate_dialogue(split)

    def simulate_dialogue(self, split):
        pcm = bytes(16000)
        first = voice_cmd(pcm)
        cancel = dict(text_cmd('non annule'), kind='wake')
        fake = ObservedRelay([first] if split else [first, cancel], 2)
        server = make_server(fake)
        server.fabric_registry = fixture().fabric_registry
        entered = threading.Event()
        release = threading.Event()
        other = ObservedRelay([text_cmd('another conversation')], 1)

        def slow_transcription(data, lang):
            entered.set()
            if not release.wait(5):
                raise TimeoutError('test did not release transcription')
            return 'éteins la lampe'

        with patch.object(command, 'approve', return_value={}) as approve, \
                patch.object(command, 'execute', return_value={'state': 'EXECUTED'}) as execute, \
                patch.object(command, '_low', return_value=None), \
                patch.object(command, '_medium', return_value=None), \
                patch.object(command, '_cloud', return_value=None), \
                patch('socket.socket', side_effect=AssertionError('unexpected network')):
            try:
                command_drain.poll_once(server, fetch_voice_fn=lambda *a, **k: pcm, transcribe_fn=slow_transcription)
                self.assertTrue(entered.wait(2))
                if split:
                    fake.commands.append(cancel)
                    command_drain.poll_once(server)
                # Same relay ID on an independent server must not wait on this STT.
                command_drain.poll_once(make_server(other), parse_fn=lambda s, b: resolved(b['text']))
                self.assertTrue(other.complete.wait(2))
            finally:
                release.set()
                self.assertTrue(fake.complete.wait(3))
            fake.commands.append(text_cmd('salon'))
            command_drain.poll_once(server, sync=True)
            approve.assert_not_called()
            execute.assert_not_called()
            self.assertEqual([x[0] for x in fake.reports[:2]], [first['request_id'], cancel['request_id']])
            self.assertEqual([x[1] for x in fake.reports[:2]], ['needs_clarification', 'unsupported'])

    def test_failed_transcription_releases_the_next_order(self):
        good = text_cmd('second')
        fake = ObservedRelay([voice_cmd(bytes(12)), good], 1)
        server = make_server(fake)

        def fail(*args):
            raise ValueError('simulated transcription failure')

        stats = command_drain.poll_once(server, parse_fn=lambda s, b: resolved(b['text']),
                                        fetch_voice_fn=lambda *a, **k: bytes(12), transcribe_fn=fail)
        self.assertTrue(fake.complete.wait(3))
        self.assertEqual([r[0] for r in fake.reports], [good['request_id']])
        self.assertEqual(len(stats['errors']), 1)

    def test_failed_audio_cannot_leave_a_choice_armed(self):
        for stage in ('fetch', 'transcribe'):
            with self.subTest(stage=stage):
                fake = FakeRelay([text_cmd('allume la lampe'), voice_cmd(bytes(12)), text_cmd('salon')])
                server = make_server(fake)
                server.fabric_registry = fixture().fabric_registry

                def fail(*args, **kwargs):
                    raise OSError('simulated unavailable audio')

                with patch.object(command, 'approve', return_value={}) as approve, \
                        patch.object(command, 'execute', return_value={'state': 'EXECUTED'}) as execute, \
                        patch.object(command, '_low', return_value=None), \
                        patch.object(command, '_medium', return_value=None), \
                        patch.object(command, '_cloud', return_value=None):
                    stats = command_drain.poll_once(
                        server, sync=True, fetch_voice_fn=fail if stage == 'fetch' else lambda *a, **k: bytes(12),
                        transcribe_fn=fail)
                self.assertEqual(len(stats['errors']), 1)
                self.assertEqual(fake.reports[0][1], 'needs_clarification')
                self.assertEqual(approve.call_count, 0)
                self.assertEqual(execute.call_count, 0)
