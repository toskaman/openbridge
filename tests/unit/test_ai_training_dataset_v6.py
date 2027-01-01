"""The v6 corpus teaches only answers the router accepts, for every registered skill (dev/ai_training/make_dataset_v6.py)."""
import json
import random
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'dev' / 'ai_training'))
import make_dataset_v6 as D  # noqa: E402

from src.ai import own_model  # noqa: E402
from src.runtime import skills as S  # noqa: E402

BANK = ROOT / 'dev' / 'ai_training' / 'bank_v6'
KNOWN = {s['skill_id'] for s in S.all_skills()}


def rows(name):
    return D.load_jsonl(BANK / (name + '.jsonl'))


class Bank(unittest.TestCase):
    def test_every_trained_skill_has_phrases_and_none_is_invented(self):
        seen = {r['skill'] for n in ('lights', 'media', 'home', 'system') for r in rows(n) if r.get('skill')}
        seen |= {a['skill'] for r in rows('multi') + rows('round2_multi') for a in r['actions']}
        self.assertEqual(seen, set(own_model.TRAINED_SKILLS))
        self.assertLessEqual(seen, KNOWN)

    def test_dangerous_requests_are_taught_as_nothing_to_do(self):
        texts = {r['text']: r['skill'] for r in rows('round2_none')}
        for text in ('unlock {d}', 'déverrouille {d}', 'factory reset {d}', 'redémarre {d}', 'turn off {d} no cancel'):
            self.assertIn(text, texts)
            self.assertIsNone(texts[text])

    def test_the_held_out_requests_are_not_in_the_bank(self):
        held = {r['text'].lower() for p in (ROOT / 'dev' / 'ai_training' / 'eval_v6').glob('*.jsonl') for r in D.load_jsonl(p)}
        self.assertGreater(len(held), 400)
        names = ('lights', 'media', 'home', 'system', 'none', 'fix', 'round2_none')
        clash = [r['text'] for n in names for r in rows(n) if r['text'].lower() in held and len(r['text'].split()) > 3]
        self.assertLess(len(clash), 40, clash[:10])        # the builder drops these and every close sentence (--exclude)


class Builder(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        apps = json.loads((BANK / 'apps.json').read_text(encoding='utf-8'))
        cls.b = D.Builder({}, {'fr': [], 'en': []}, apps, 11)

    def sample(self, make, source, n):
        rng = random.Random(4)
        out = [make(rng.choice(source)) for _ in range(n)]
        return [r for r in out if r]

    def test_answers_pass_the_production_gate(self):
        bank = [r for n in ('lights', 'media', 'home', 'system') for r in rows(n)]
        made = self.sample(self.b.simple, bank, 300) + self.sample(self.b.follow, rows('follow'), 60) \
            + self.sample(self.b.multi, rows('multi'), 60) + self.sample(self.b.fix, rows('fix'), 40)
        bad = [(r['text'], r['answer']) for r in made if not D.usable(r)]
        self.assertGreater(len(made), 380)
        self.assertLess(len(bad) / len(made), 0.02, bad[:5])   # the builder drops them

    def test_a_whole_room_names_only_its_own_lights(self):
        made = [r for r in (self.b.whole_room() for _ in range(80)) if r]
        self.assertGreater(len(made), 15)
        for r in made:
            kinds = {D.C.safe_label(d['label']): d['category'] for d in r['devices']}
            named = r['answer'].split('|')[1].split(';')
            self.assertGreater(len(named), 1)
            self.assertEqual(len({kinds[n] for n in named}), 1, r['answer'])

    def test_a_device_the_home_does_not_have_gets_no_action(self):
        bank = [r for r in rows('lights') if r.get('skill')]
        for r in self.sample(self.b.absent, bank, 40):
            self.assertEqual(r['answer'], '-')


if __name__ == '__main__':
    unittest.main()
