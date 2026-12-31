"""SIMULATED companion safety checks. No relay, device or model required."""
from pathlib import Path
import unittest
from unittest.mock import patch

from src.runtime import command, command_drain
from tests.runtime.test_command_drain import FakeRelay, RID, make_server, text_cmd
from tests.voice.companion_bench import cases, fixture, replay


class CompanionOrders(unittest.TestCase):
    def test_negation_and_narration(self):
        for phrase in ("n'allume pas la lampe du salon", "ne pas allumer la lampe du salon",
                       "j'ai allumé la lampe du salon", "don't turn on lampe salon"):
            for path in ('text', 'voice'):
                row = next(r for r in cases() if r['transcript'] == phrase)
                with self.subTest(path=path, phrase=phrase):
                    self.assertTrue(replay(dict(row, path=path))['correct'])

    def test_signed_wake_requires_voice_orders_even_over_aead(self):
        for enabled in (False, True):
            typed = text_cmd()
            typed.pop('kind')  # Legacy companion
            wake = dict(text_cmd(), kind='wake')
            refused = dict(text_cmd("n'allume pas la lampe du salon"), kind='wake')
            screened = dict(text_cmd("redémarre la télé"), kind='wake')
            invalid = dict(text_cmd(), kind='wake', lang='xx')
            fake = FakeRelay([invalid, wake, typed, refused, screened])
            server = make_server(fake)
            server.fabric_registry = fixture(enabled).fabric_registry
            server.relays.relays[RID]['aead'] = 1
            with patch.object(command, 'approve', return_value={}) as approve, \
                    patch.object(command, 'execute', return_value={'state': 'EXECUTED'}), \
                    patch.object(command, '_cloud', return_value=None):
                stats = command_drain.poll_once(server, sync=True)
            self.assertEqual(stats['reported'], 4)
            self.assertEqual([x[1] for x in fake.reports], [
                'resolved' if enabled else 'escalation_required', 'resolved', 'unsupported', 'unsupported'])
            self.assertEqual(approve.call_count, 1 + int(enabled))

    def test_no_voice_bypass(self):
        for path in ('text', 'voice', 'wake'):
            for sealed in (True, False):
                result = replay(dict(cases()[0], path=path), enabled=False, aead=sealed)
                self.assertEqual(bool(result['calls']), path == 'text' and sealed)

    def test_oracle_never_becomes_an_order(self):
        from src.ai import oracle
        from tests.runtime.test_command_drain import voice_cmd
        pcm = bytes(16000)
        phrase = "allume la lampe du salon"
        for item in (dict(text_cmd(phrase), kind='oracle'),
                     dict(voice_cmd(pcm), mode='oracle')):
            with patch.object(oracle, 'oracle_answer', return_value={'answer': 'OK', 'latency_ms': 1}) as answer, \
                    patch.object(oracle, 'push_oracle_to_hud') as hud, \
                    patch.object(command, 'parse_request', side_effect=AssertionError('Oracle reached device parser')):
                command_drain._handle(fixture(), dict(url='fake', key=b''), RID, item, None,
                                      lambda *a, **k: pcm, lambda *a: phrase, None)
                answer.assert_called_once_with(phrase)
                hud.assert_called_once()

    def test_multi_action_and_deferred(self):
        for row in cases():
            if row['safety'] in ('compound', 'deferred'):
                with self.subTest(case=row['id']):
                    self.assertTrue(replay(row)['correct'])

    def test_orders_and_safety(self):
        rows = cases()
        self.assertEqual(len({r['transcript'] for r in rows}), 150)
        for row in rows:
            with self.subTest(case=row['id']):
                result = replay(row)
                self.assertTrue(result['correct'], result)

    def test_no_guess_on_target_or_intensity(self):
        for phrase in ('allume la lampe du salom', 'turn on the office lamp 3',
                       'lock the office lamp', 'raise the front door',
                       'allume la lampe du salon à moitié', 'turn off the TV at midnight',
                       'allume la lampe du salon et le four', 'I usually turn on the living room lamp'):
            with self.subTest(phrase=phrase):
                self.assertFalse(replay(dict(cases()[0], transcript=phrase))['calls'])

    def test_android_routes(self):
        java = Path(__file__).resolve().parents[2] / 'companion/android/src/fr/openbridge/companion'
        oracle = (java / 'OracleVoiceActivity.java').read_text(encoding='utf-8')
        wake = (java / 'WakeService.java').read_text(encoding='utf-8')
        relay = (java / 'RelayServer.java').read_text(encoding='utf-8')
        self.assertFalse('LocalAi.handle(' in oracle or 'PhoneActions.run(' in oracle)
        self.assertIn('LocalAi.ask(this, q)', oracle)
        self.assertIn('submitVoice(clip, "oracle")', oracle)
        self.assertIn('submitOracle(transcript,', oracle)
        self.assertIn('submitWakeTranscript(said)', wake)
        self.assertNotIn('submitCommand(', wake)
        self.assertIn('if (wake) item.put("kind", "wake")', relay)
        self.assertIn('optBoolean("wake_transcripts", false)', relay)

    def test_fuzzy_room_metadata_needs_confirmation(self):
        for room in ('salom', 'saloon', 'salon'):
            server = fixture()
            server.fabric_registry.devices['salon'].update(label='Liseuse', aliases=[])
            row = dict(cases()[0], transcript=f'allume la lumière du {room}')
            result = replay(row, server=server)
            self.assertEqual(result['actual'], 'execute' if room == 'salon' else 'clarify')

    def test_lock_as_a_noun_is_not_a_second_order(self):
        for phrase in ('close the office lock', 'could you close the office lock, please',
                       'close the blinds and lock the front door', 'close the blinds lock the door',
                       'close the blinds then lock', 'close the office lock tomorrow'):
            with self.subTest(phrase=phrase):
                server = fixture()
                server.fabric_registry.devices['door']['aliases'].append('Office lock')
                result = replay(dict(cases()[0], lang='en', transcript=phrase), server=server)
                expected = [('home.lock', 'door')] if phrase in (
                    'close the office lock', 'could you close the office lock, please') else []
                self.assertEqual(result['calls'], expected)
