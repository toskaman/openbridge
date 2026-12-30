"""SIMULATED companion safety checks. No relay, device or model required."""
import unittest

from tests.voice.companion_bench import cases, replay


class CompanionOrders(unittest.TestCase):
    def test_negation_and_narration(self):
        for phrase in ("n'allume pas la lampe du salon", "ne pas allumer la lampe du salon",
                       "j'ai allumé la lampe du salon", "don't turn on lampe salon"):
            for path in ('text', 'voice'):
                row = next(r for r in cases() if r['transcript'] == phrase)
                with self.subTest(path=path, phrase=phrase):
                    self.assertTrue(replay(dict(row, path=path))['correct'])
