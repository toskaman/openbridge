"""A fine-tune must not start when --max-len cuts the answers.

v5 prompts measure ~2 706 tokens (max 2 831 with the answer). `train_lora.py` used to truncate prompt and
answer together and train anyway: at `--max-len 2560` every label was -100, so hours of GPU produced
nothing. A partly cut answer is worse (half a JSON object), so the guard also checks the closing EOS.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'dev' / 'ai_training'))

import train_lora as T  # noqa: E402


class FakeTok:
    """100-token prompt, 10-token answer that ends with EOS (id 99)."""

    eos_token = '<eos>'
    eos_token_id = 99

    def apply_chat_template(self, msgs, tokenize=False, add_generation_prompt=True, **kw):
        return 'PROMPT'

    def __call__(self, text, add_special_tokens=False):
        if text.startswith('PROMPT'):
            return {'input_ids': [1] * 100}
        return {'input_ids': [2] * 9 + [99]}


ROW = {'prompt': 'wake my pc', 'reply': {'action': 'wake_pc'}}


class SupervisionGuard(unittest.TestCase):
    def test_full_answer_is_accepted(self):
        ids, labels = T.encode(FakeTok(), ROW, 120)
        self.assertEqual(len(ids), 110)
        self.assertEqual(T.unsupervised([(ids, labels)], 99), [])

    def test_answer_without_its_eos_is_flagged(self):
        ids, labels = T.encode(FakeTok(), ROW, 105)
        self.assertEqual(len(ids), 105)
        self.assertEqual(T.unsupervised([(ids, labels)], 99), [0])

    def test_answer_fully_cut_is_flagged(self):
        ids, labels = T.encode(FakeTok(), ROW, 100)
        self.assertEqual(sum(t != -100 for t in labels), 0)
        self.assertEqual(T.unsupervised([(ids, labels)], 99), [0])

    def test_counts_only_the_cut_rows(self):
        complete = T.encode(FakeTok(), ROW, 120)
        cut = T.encode(FakeTok(), ROW, 105)
        self.assertEqual(T.unsupervised([complete, cut, complete], 99), [1])


class WindowFor(unittest.TestCase):
    def test_rounds_up_to_multiple_of_64(self):
        self.assertEqual(T.window_for(FakeTok(), [ROW]), 128)

    def test_exact_length_with_step_one(self):
        self.assertEqual(T.window_for(FakeTok(), [ROW], step=1), 110)

    def test_empty_corpus_returns_zero(self):
        self.assertEqual(T.window_for(FakeTok(), []), 0)

    def test_measured_window_keeps_multiple_rows_supervised(self):
        tok = FakeTok()
        rows = [
            ROW,
            {'prompt': 'turn off the lamp', 'reply': {'action': 'turn_off'}},
            {'prompt': 'dim the kitchen light to 20', 'reply': {'action': 'set_brightness'}},
        ]
        limit = T.window_for(tok, rows)
        self.assertEqual(limit, 128)
        encoded = [T.encode(tok, row, limit) for row in rows]
        self.assertEqual(T.unsupervised(encoded, tok.eos_token_id), [])


if __name__ == '__main__':
    unittest.main()
