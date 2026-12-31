"""SIMULATED signed relay: Oracle questions must never become device actions."""
import unittest
from unittest.mock import Mock, patch

from src.ai import oracle
from src.runtime import command, command_drain
from tests.runtime.test_command_drain import FakeRelay, RID, make_server, text_cmd, voice_cmd
from tests.voice.companion_bench import fixture


QUESTION = 'allume la lampe du salon'
PHOTO = b'\xff\xd8' + bytes(1000) + b'\xff\xd9'
ANSWER = dict(answer='fixture answer', latency_ms=1)


class OracleQueueTests(unittest.TestCase):
    def poll(self, item, *, data=PHOTO, sealed=True):
        fake = FakeRelay([item])
        server = make_server(fake)
        server.fabric_registry = fixture().fabric_registry
        server.relays.relays[RID]['aead'] = 'aead1' if sealed else None
        fetch = Mock(return_value=data)
        parse = Mock(side_effect=AssertionError('Oracle reached device parsing'))
        stt = Mock(return_value=QUESTION)
        with patch.object(oracle, 'vision_answer', return_value=ANSWER) as vision, \
                patch.object(oracle, 'oracle_answer', return_value=ANSWER) as answer, \
                patch.object(oracle, 'push_oracle_to_hud') as hud, \
                patch.object(command, 'approve') as approve, patch.object(command, 'execute') as execute, \
                patch('socket.socket', side_effect=AssertionError('unexpected network')):
            stats = command_drain.poll_once(server, parse_fn=parse, fetch_voice_fn=fetch, transcribe_fn=stt, sync=True)
        parse.assert_not_called()
        approve.assert_not_called()
        execute.assert_not_called()
        self.assertEqual(stats['errors'], [])
        self.assertEqual(stats['reported'], 1)
        self.assertEqual(fake.reports[0][0], item['request_id'])
        return fake.reports[0][1], fetch, stt, vision, answer, hud

    @patch.object(oracle, '_OLLAMA_URL', 'http://127.0.0.1:11434/api/generate')
    def test_photo_question_goes_only_to_visual_oracle(self):
        item = dict(voice_cmd(PHOTO), kind='vision', clip_id='p123456', text=QUESTION)
        status, fetch, stt, vision, answer, hud = self.poll(item)
        self.assertEqual(status, 'resolved')
        fetch.assert_called_once()
        stt.assert_not_called()
        vision.assert_called_once_with(PHOTO, QUESTION, 'fr')
        answer.assert_not_called()
        self.assertEqual(hud.call_args.kwargs['mic_source'], 'phone_camera')

    @patch.object(oracle, '_OLLAMA_URL', 'http://127.0.0.1:11434/api/generate')
    def test_unavailable_or_unsealed_photo_never_falls_back_to_the_caption(self):
        item = dict(voice_cmd(PHOTO), kind='vision', clip_id='p123456', text=QUESTION)
        for data, sealed in ((b'', True), (b'not a JPEG', True), (PHOTO, False)):
            with self.subTest(sealed=sealed, size=len(data)):
                status, fetch, stt, vision, answer, hud = self.poll(item, data=data, sealed=sealed)
                self.assertEqual(status, 'escalation_required')
                if not sealed:
                    fetch.assert_not_called()
                for mock in (stt, vision, answer, hud):
                    mock.assert_not_called()

    def test_no_photo_fetch_with_a_remote_model(self):
        item = dict(voice_cmd(PHOTO), kind='vision', clip_id='p123456', text=QUESTION)
        with patch.object(oracle, '_OLLAMA_URL', 'https://remote.invalid/api/generate'):
            status, fetch, stt, vision, answer, hud = self.poll(item)
        self.assertEqual(status, 'escalation_required')
        for mock in (fetch, stt, vision, answer, hud):
            mock.assert_not_called()

    def test_oracle_mode_survives_text_validation(self):
        for kind in ('text', 'wake', 'oracle'):
            item = dict(text_cmd(QUESTION), kind=kind, mode='oracle')
            status, fetch, stt, vision, answer, hud = self.poll(item)
            self.assertEqual(status, 'resolved')
            answer.assert_called_once_with(QUESTION)
            hud.assert_called_once()
            for mock in (fetch, stt, vision):
                mock.assert_not_called()

    def test_unknown_mode_is_not_a_command(self):
        for mode in ('oracel', 'ORACLE', 1, []):
            for item in (text_cmd(QUESTION), dict(text_cmd(QUESTION), kind='wake'), voice_cmd(bytes(12))):
                self.assertEqual(command_drain._validated_orders({'commands': [dict(item, mode=mode)]}), [])
