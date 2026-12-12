"""The promotion gate: a candidate replaces the official command model only on clear evidence.

Every case is a plain number, no model and no hardware: the gate must be boring and strict.
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'dev' / 'ai_training'))

import promote as P  # noqa: E402


def summary(split, score, **extra):
    return dict({'split': split, 'fully_correct_pct': score, 'valid_json_pct': 100.0,
                 'invented_or_wrong_action': 0}, **extra)


def run(base, cand, primary='v5_test', tolerance=0.5):
    return P.compare({s: summary(s, v) for s, v in base.items()},
                     {s: summary(s, v) for s, v in cand.items()}, primary, tolerance)


class PromotionGate(unittest.TestCase):
    def test_clear_win_promotes(self):
        v = run({'v5_test': 70.0, 'home_novel': 97.2, 'novel': 95.0},
                {'v5_test': 74.0, 'home_novel': 97.2, 'novel': 95.4})
        self.assertTrue(v['promote'], v['reasons'])
        self.assertEqual([r['split'] for r in v['rows']], ['home_novel', 'novel', 'v5_test'])

    def test_small_gain_keeps_the_official_model(self):
        v = run({'v5_test': 70.0}, {'v5_test': 70.4})
        self.assertFalse(v['promote'])
        self.assertIn('did not improve enough', v['reasons'][0])

    def test_gain_equal_to_tolerance_is_not_enough(self):
        self.assertFalse(run({'v5_test': 70.0}, {'v5_test': 70.5})['promote'])

    def test_regression_blocks_promotion(self):
        v = run({'v5_test': 70.0, 'chores_novel': 88.2}, {'v5_test': 80.0, 'chores_novel': 87.0})
        self.assertFalse(v['promote'])
        self.assertTrue(any('chores_novel regressed' in r for r in v['reasons']))

    def test_regression_within_tolerance_is_accepted(self):
        v = run({'v5_test': 70.0, 'novel': 95.0}, {'v5_test': 80.0, 'novel': 94.7})
        self.assertTrue(v['promote'], v['reasons'])

    def test_candidate_must_cover_every_baseline_split(self):
        with self.assertRaises(ValueError):
            P.compare({'v5_test': summary('v5_test', 70), 'novel': summary('novel', 95)},
                      {'v5_test': summary('v5_test', 80)}, 'v5_test')

    def test_primary_must_exist(self):
        with self.assertRaises(ValueError):
            P.compare({'v5_test': summary('v5_test', 70)}, {'v5_test': summary('v5_test', 80)}, 'missing')

    def test_invalid_json_or_a_new_invented_action_blocks_promotion(self):
        good = {'v5_test': summary('v5_test', 70.0)}
        bad_json = {'v5_test': summary('v5_test', 80.0, valid_json_pct=98.0)}
        bad_act = {'v5_test': summary('v5_test', 80.0, invented_or_wrong_action=3)}
        self.assertFalse(P.compare(good, bad_json, 'v5_test')['promote'])
        self.assertFalse(P.compare(good, bad_act, 'v5_test')['promote'])

    def test_non_finite_score_is_refused(self):
        nan, inf = float('nan'), float('inf')
        for base, cand in (({'v5_test': nan}, {'v5_test': 80.0}),
                           ({'v5_test': 70.0}, {'v5_test': nan}),
                           ({'v5_test': 70.0}, {'v5_test': inf})):
            with self.assertRaises(ValueError):
                P.compare({s: summary(s, v) for s, v in base.items()},
                          {s: summary(s, v) for s, v in cand.items()}, 'v5_test')

    def test_missing_number_is_refused(self):
        with self.assertRaises(ValueError):
            P.compare({'v5_test': {'split': 'v5_test'}}, {'v5_test': summary('v5_test', 80)}, 'v5_test')

    def test_load_reads_evaluate_files_and_rejects_junk(self):
        with tempfile.TemporaryDirectory() as tmp:
            ok = Path(tmp) / 'ok.json'
            ok.write_text(json.dumps({'summary': summary('v5_novel', 41.0), 'results': []}), encoding='utf-8')
            junk = Path(tmp) / 'junk.json'
            junk.write_text('{"results": []}', encoding='utf-8')
            broken = Path(tmp) / 'broken.json'
            broken.write_text('not json', encoding='utf-8')
            self.assertEqual(P.load([str(ok)])['v5_novel']['fully_correct_pct'], 41.0)
            with self.assertRaises(ValueError):
                P.load([str(junk)])
            with self.assertRaises(ValueError):
                P.load([str(broken)])
            with self.assertRaises(ValueError):
                P.load([str(ok), str(ok)])

    def test_cli_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            def write(name, split, score):
                path = Path(tmp) / name
                path.write_text(json.dumps({'summary': summary(split, score)}), encoding='utf-8')
                return str(path)
            base = [write('b.json', 'v5_test', 70.0)]
            win = [write('w.json', 'v5_test', 80.0)]
            keep = [write('k.json', 'v5_test', 70.1)]
            self.assertEqual(P.main(['--baseline', *base, '--candidate', *win]), 0)
            self.assertEqual(P.main(['--baseline', *base, '--candidate', *keep]), 1)
            self.assertEqual(P.main(['--baseline', *base, '--candidate', str(Path(tmp) / 'nope.json')]), 2)


if __name__ == '__main__':
    unittest.main()
