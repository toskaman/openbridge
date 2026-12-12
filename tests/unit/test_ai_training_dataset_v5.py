"""The v5 command-model corpus: complete skill coverage, honest gold labels, no leakage.

`dev/ai_training/make_dataset_v5.py` is the data a fine-tune consumes. A dataset that names a
skill the runtime does not have, or a gold reply the production gate rejects, teaches the model
something the product can never execute. These tests build the corpus from the live registry and
check it exactly as `evaluate.py` scores a model:

- every gold reply goes through `nl_router._interpret` (the production gate);
- every skill in `src/runtime/skills.py` has at least one gold example (no orphan capability);
- each v5 family is written in the three supported dialects;
- train never echoes a held-out test or hand-written novel line;
- the home, chores and v5 reporting sets stay separate.
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'dev' / 'ai_training'))

import make_dataset as V2  # noqa: E402
import make_dataset_v5 as V5  # noqa: E402
from src.runtime import intent as I  # noqa: E402
from src.runtime import nl_router as NR  # noqa: E402
from src.runtime import skills as S  # noqa: E402


def _rows(folder, name):
    path = Path(folder) / ('%s.jsonl' % name)
    return [json.loads(line) for line in path.open(encoding='utf-8') if line.strip()]


def _gold_class(reply):
    if reply['skill_id']:
        return 'resolved'
    return 'needs_clarification' if reply['clarifying_question'] else 'unsupported'


class DatasetV5(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        V5.main(['--out', cls.tmp.name])
        cls.train = _rows(cls.tmp.name, 'train')
        cls.test = _rows(cls.tmp.name, 'test')
        cls.novel = _rows(cls.tmp.name, 'novel')
        cls.v5_test = _rows(cls.tmp.name, 'v5_test')
        cls.v5_novel = _rows(cls.tmp.name, 'v5_novel')
        cls.coverage = json.loads((Path(cls.tmp.name) / 'coverage.json').read_text(encoding='utf-8'))
        cls._index = None

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    # ---------- labels ----------
    def test_every_gold_reply_passes_the_production_gate(self):
        seen = 0
        for split, rows in (('train', self.train), ('test', self.test), ('novel', self.novel)):
            for row in rows:
                with self.subTest(split=split, text=row['text']):
                    got = NR._interpret(I.new_intent(row['text'], row['lang']), row['reply'],
                                        'local', 'eval')
                    self.assertEqual(got['status'], _gold_class(row['reply']), row['reply'])
                    if got['status'] == 'resolved':
                        self.assertEqual(got['skill_id'], row['reply']['skill_id'])
                        self.assertEqual(got['params'], row['reply']['params'])
                        self.assertEqual([t['ref'] for t in got['targets']],
                                         [t['ref'] for t in row['reply']['targets']])
                    seen += 1
        self.assertGreater(seen, 5000)

    def test_no_orphan_capability(self):
        self.assertEqual(self.coverage['uncovered'], [],
                         'registered skills with no training example: %r' % self.coverage['uncovered'])
        self.assertEqual(sorted(c['skill_id'] for c in S.all_skills()), self.coverage['registered'])

    def test_every_v5_family_has_real_training_rows(self):
        counts = {}
        for row in self.train:
            if row['family'].startswith('v5.'):
                counts[row['family']] = counts.get(row['family'], 0) + 1
        for family in self.coverage['families']:
            self.assertGreaterEqual(counts.get(family, 0), 10, family)
        self.assertEqual(sorted(counts), sorted(self.coverage['families']))

    def test_no_capability_is_thin(self):
        for skill in self.coverage['registered']:
            with self.subTest(skill=skill):
                counts = self.coverage['per_skill'][skill]
                self.assertGreaterEqual(counts['train'], 5, skill)
                self.assertGreaterEqual(counts['test'] + counts['novel'], 1, skill)

    def test_gold_skills_exist_in_the_live_registry(self):
        known = {c['skill_id'] for c in S.all_skills()}
        used = {row['reply']['skill_id'] for row in self.train + self.test + self.novel
                if row['reply'].get('skill_id')}
        self.assertEqual(used - known, set())

    # ---------- shape and balance ----------
    def test_each_v5_family_speaks_three_dialects(self):
        by_family = {}
        for row in self.train + self.v5_test:
            if row['family'].startswith('v5.'):
                by_family.setdefault(row['family'], set()).add(row['dialect'])
        self.assertEqual(sorted(by_family), sorted(self.coverage['families']))
        for family, dialects in sorted(by_family.items()):
            self.assertEqual(dialects, {'en-US', 'en-GB', 'fr'}, family)

    def test_reporting_sets_stay_separate_and_are_not_empty(self):
        expected = {'discovery_novel': {'fabric.status', 'device_facts'},
                    'share_novel': {'links.create', 'create.suggest', 'learn.report'},
                    'power_novel': {'tv_wake', 'tv_sleep', 'pc.wake'},
                    'care_novel': {'companion_show_sensors', 'engo_control'},
                    'ui_novel': {'ui.generate'},
                    'probe_novel': {'capability_probe'},
                    'help_novel': {'help.tutorial'}}
        for name, skills in expected.items():
            rows = _rows(self.tmp.name, name)
            self.assertTrue(rows, name)
            self.assertEqual({r['reply']['skill_id'] for r in rows}, skills, name)

    def test_help_labels_agree_with_the_deterministic_rules(self):
        # The model is trained on the same topic the rules pick without a model: the two paths never disagree.
        from src.runtime import tutorial_help as H
        for dialect, text, topic in V5.HELP_TEMPLATES:
            with self.subTest(text=text):
                self.assertIn(topic, H.TOPICS)
                self.assertTrue(H.is_help_question(text), text)
                self.assertEqual(H.match_topic(text), topic, text)
        topics = {t for _, _, t in V5.HELP_TEMPLATES}
        self.assertGreaterEqual(len(topics), 15)

    def test_help_and_probe_are_held_out_and_trained(self):
        for skill in ('help.tutorial', 'capability_probe'):
            counts = self.coverage['per_skill'][skill]
            self.assertGreaterEqual(counts['train'], 40, skill)
            self.assertGreaterEqual(counts['test'], 3, skill)
            self.assertGreaterEqual(counts['novel'], 3, skill)
        help_topics = {r['reply']['params']['topic'] for r in self.train if r['reply'].get('skill_id') == 'help.tutorial'}
        self.assertGreaterEqual(len(help_topics), 12)

    def test_novel_covers_question_and_refusal(self):
        classes = {_gold_class(r['reply']) for r in self.v5_novel}
        self.assertEqual(classes, {'resolved', 'needs_clarification', 'unsupported'})
        self.assertEqual(len({r['text'] for r in self.v5_novel}), len(self.v5_novel))

    def test_prompt_carries_the_live_catalog(self):
        prompt = self.v5_test[0]['prompt']
        for skill in S.all_skills():
            self.assertIn(skill['skill_id'], prompt)
        self.assertIn('Registered skills:', prompt)

    # ---------- leakage ----------
    @classmethod
    def _train_index(cls):
        if cls._index is None:
            index = {}
            for words in (V2._words(r['text']) for r in cls.train):
                for w in words:
                    index.setdefault(w, []).append(words)
            cls._index = index
        return cls._index

    def _echoes_train(self, text):
        words = V2._words(text)
        if not words:
            return None
        index = self._train_index()
        candidates = {}
        for w in words:
            for other in index.get(w, ()):      # only rows sharing one word can reach 0.7
                candidates[id(other)] = other
        for other in candidates.values():
            if words == other or len(words & other) / len(words | other) >= 0.7:
                return other
        return None

    def test_train_never_echoes_test_or_novel(self):
        train_text = {r['text'].lower() for r in self.train}
        for row in self.test + self.novel:
            self.assertNotIn(row['text'].lower(), train_text, row['text'])
        for row in self.v5_test + self.v5_novel:
            self.assertIsNone(self._echoes_train(row['text']), row['text'])

    def test_holdout_rows_are_never_trained(self):
        held = {r['text'].lower() for r in self.v5_test + self.v5_novel}
        self.assertFalse(held & {r['text'].lower() for r in self.train})
        self.assertEqual(self.coverage['novel_v5'], len(self.v5_novel))
        self.assertEqual(self.coverage['test_v5'], len(self.v5_test))

    def test_manifest_matches_built_corpus(self):
        root = Path(self.tmp.name)
        manifest = json.loads((root / 'manifest.json').read_text(encoding='utf-8'))
        self.assertEqual(manifest['fingerprint'], V5.fingerprint(root)[0])
        self.assertEqual(len(manifest['fingerprint']), 64)
        self.assertEqual(manifest['files']['train.jsonl']['lines'], len(self.train))


def _seed_mini_corpus(folder, train_text='{"text": "a"}\n{"text": "b"}\n', test_text='{"text": "c"}\n'):
    root = Path(folder)
    (root / 'train.jsonl').write_text(train_text, encoding='utf-8')
    (root / 'test.jsonl').write_text(test_text, encoding='utf-8')


class CorpusFingerprint(unittest.TestCase):
    def test_write_manifest_records_sha256_lines_and_fingerprint(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _seed_mini_corpus(root)
            V5.write_manifest(root)
            manifest = json.loads((root / 'manifest.json').read_text(encoding='utf-8'))
            self.assertEqual(len(manifest['fingerprint']), 64)
            self.assertTrue(all(c in '0123456789abcdef' for c in manifest['fingerprint']))
            self.assertEqual(manifest['fingerprint'], V5.fingerprint(root)[0])
            self.assertEqual(set(manifest['files']), {'train.jsonl', 'test.jsonl'})
            self.assertEqual(len(manifest['files']['train.jsonl']['sha256']), 64)
            self.assertEqual(manifest['files']['train.jsonl']['lines'], 2)
            self.assertEqual(len(manifest['files']['test.jsonl']['sha256']), 64)
            self.assertEqual(manifest['files']['test.jsonl']['lines'], 1)

    def test_compare_folders_flags_only_changed_file(self):
        with tempfile.TemporaryDirectory() as tmp_a, tempfile.TemporaryDirectory() as tmp_b:
            a, b = Path(tmp_a), Path(tmp_b)
            _seed_mini_corpus(a)
            _seed_mini_corpus(b)
            self.assertEqual(V5.compare_folders(a, b), [])
            _seed_mini_corpus(b, train_text='{"text": "a"}\n{"text": "changed"}\n')
            diffs = V5.compare_folders(a, b)
            self.assertTrue(diffs)
            self.assertTrue(any('train.jsonl' in str(d) for d in diffs), diffs)
            self.assertFalse(any('test.jsonl' in str(d) for d in diffs), diffs)

    def test_check_folder_flags_missing_manifest_and_accepts_complete_folder(self):
        def _build(dest):
            _seed_mini_corpus(dest)
            V5.write_manifest(Path(dest))

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _seed_mini_corpus(root)
            missing = V5.check_folder(root, build=_build)
            self.assertTrue(missing)
            self.assertTrue(any('manifest' in str(item).lower() for item in missing), missing)
            V5.write_manifest(root)
            self.assertEqual(V5.check_folder(root, build=_build), [])


if __name__ == '__main__':
    unittest.main()
