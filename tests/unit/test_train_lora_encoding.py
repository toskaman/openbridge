"""A fine-tune must not start when --max-len cuts the answers.

v5 prompts measure ~2 706 tokens (max 2 831 with the answer). `train_lora.py` used to truncate prompt and
answer together and train anyway: at `--max-len 2560` every label was -100, so hours of GPU produced
nothing. A partly cut answer is worse (half a JSON object), so the guard also checks the closing EOS.
"""
import json
import random
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'dev' / 'ai_training'))

import make_dataset_v5 as V5  # noqa: E402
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


class SavingModel:
    """Writes a marker file where a real adapter would land."""

    def __init__(self, text='v1'):
        self.text = text

    def save_pretrained(self, folder):
        Path(folder).mkdir(parents=True, exist_ok=True)
        (Path(folder) / 'adapter_model.safetensors').write_text(self.text, encoding='utf-8')


class SavingTok(SavingModel):
    def save_pretrained(self, folder):
        Path(folder).mkdir(parents=True, exist_ok=True)
        (Path(folder) / 'tokenizer_config.json').write_text('{}', encoding='utf-8')


class BrokenModel:
    """Fails in the middle of a save, like a power cut or a full disk."""

    def save_pretrained(self, folder):
        raise RuntimeError('power cut')


class Checkpoint(unittest.TestCase):
    """A run must leave something to score and to continue after a crash."""

    def test_writes_the_adapter_and_the_step(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d) / 'checkpoint'
            T.save_state(SavingModel(), SavingTok(), folder, {'step': 50, 'of': 593, 'elapsed_s': 2, 'log': []})
            self.assertTrue((folder / 'adapter' / 'adapter_model.safetensors').is_file())
            self.assertTrue((folder / 'adapter' / 'tokenizer_config.json').is_file())
            state = json.loads((folder / 'state.json').read_text(encoding='utf-8'))
            self.assertEqual((state['step'], state['of']), (50, 593))
            self.assertFalse((Path(d) / 'checkpoint.tmp').exists())

    def test_replaces_the_older_checkpoint(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d) / 'checkpoint'
            T.save_state(SavingModel('v1'), SavingTok(), folder, {'step': 50})
            T.save_state(SavingModel('v2'), SavingTok(), folder, {'step': 100})
            adapter = folder / 'adapter' / 'adapter_model.safetensors'
            self.assertEqual(adapter.read_text(encoding='utf-8'), 'v2')
            self.assertEqual(json.loads((folder / 'state.json').read_text(encoding='utf-8'))['step'], 100)
            self.assertEqual(sorted(p.name for p in Path(d).iterdir()), ['checkpoint'])

    def test_an_interrupted_save_keeps_the_previous_checkpoint(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d) / 'checkpoint'
            T.save_state(SavingModel('v1'), SavingTok(), folder, {'step': 50})
            with self.assertRaises(RuntimeError):
                T.save_state(BrokenModel(), SavingTok(), folder, {'step': 100})
            adapter = folder / 'adapter' / 'adapter_model.safetensors'
            self.assertEqual(adapter.read_text(encoding='utf-8'), 'v1')
            self.assertEqual(json.loads((folder / 'state.json').read_text(encoding='utf-8'))['step'], 50)

    def test_writes_the_optimizer_next_to_the_adapter(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d) / 'checkpoint'
            T.save_state(SavingModel(), SavingTok(), folder, {'step': 50},
                         save_optimizer=lambda p: Path(p).write_bytes(b'opt'))
            self.assertEqual((folder / 'optimizer.pt').read_bytes(), b'opt')
            self.assertFalse((Path(d) / 'checkpoint.tmp').exists())

    def test_a_failed_optimizer_write_keeps_the_previous_checkpoint(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d) / 'checkpoint'
            T.save_state(SavingModel('v1'), SavingTok(), folder, {'step': 50},
                         save_optimizer=lambda p: Path(p).write_bytes(b'opt1'))

            def boom(path):
                raise RuntimeError('disk full')

            with self.assertRaises(RuntimeError):
                T.save_state(SavingModel('v2'), SavingTok(), folder, {'step': 100}, save_optimizer=boom)
            self.assertEqual((folder / 'adapter' / 'adapter_model.safetensors').read_text(encoding='utf-8'), 'v1')
            self.assertEqual((folder / 'optimizer.pt').read_bytes(), b'opt1')

    def test_a_stranded_tmp_checkpoint_is_promoted_on_resume(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d) / 'checkpoint'
            T.save_state(SavingModel('v1'), SavingTok(), folder, {'step': 50},
                         save_optimizer=lambda p: Path(p).write_bytes(b'opt1'))
            # Crash between the two renames of the next save: checkpoint is gone,
            # .old holds the last good point and .tmp the newer complete save.
            folder.replace(Path(d) / 'checkpoint.old')
            tmp = Path(d) / 'checkpoint.tmp'
            (tmp / 'adapter').mkdir(parents=True)
            (tmp / 'state.json').write_text(json.dumps({'step': 100}), encoding='utf-8')
            (tmp / 'optimizer.pt').write_bytes(b'opt2')
            T.promote_stranded_checkpoint(folder)
            self.assertEqual(json.loads((folder / 'state.json').read_text(encoding='utf-8'))['step'], 100)
            self.assertEqual((folder / 'optimizer.pt').read_bytes(), b'opt2')

    def test_a_stranded_old_checkpoint_is_the_fallback(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d) / 'checkpoint'
            T.save_state(SavingModel('v1'), SavingTok(), folder, {'step': 50},
                         save_optimizer=lambda p: Path(p).write_bytes(b'opt1'))
            folder.replace(Path(d) / 'checkpoint.old')
            tmp = Path(d) / 'checkpoint.tmp'
            tmp.mkdir(parents=True)
            (tmp / 'state.json').write_text('{"step": 100}', encoding='utf-8')   # no optimizer: incomplete
            T.promote_stranded_checkpoint(folder)
            self.assertEqual(json.loads((folder / 'state.json').read_text(encoding='utf-8'))['step'], 50)

    def test_a_valid_checkpoint_is_never_overwritten_by_a_tmp(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d) / 'checkpoint'
            T.save_state(SavingModel('v1'), SavingTok(), folder, {'step': 50},
                         save_optimizer=lambda p: Path(p).write_bytes(b'opt1'))
            tmp = Path(d) / 'checkpoint.tmp'
            (tmp / 'adapter').mkdir(parents=True)
            (tmp / 'state.json').write_text(json.dumps({'step': 100}), encoding='utf-8')
            (tmp / 'optimizer.pt').write_bytes(b'opt2')
            T.promote_stranded_checkpoint(folder)
            self.assertEqual(json.loads((folder / 'state.json').read_text(encoding='utf-8'))['step'], 50)
            self.assertEqual((folder / 'optimizer.pt').read_bytes(), b'opt1')

    def test_a_save_interrupted_while_writing_keeps_the_old_checkpoint(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d) / 'checkpoint'
            old = Path(d) / 'checkpoint.old'
            T.save_state(SavingModel('v1'), SavingTok(), folder, {'step': 50},
                         save_optimizer=lambda p: Path(p).write_bytes(b'opt1'))
            T.save_state(SavingModel('v0'), SavingTok(), old, {'step': 10},
                         save_optimizer=lambda p: Path(p).write_bytes(b'opt0'))
            with self.assertRaises(RuntimeError):
                T.save_state(BrokenModel(), SavingTok(), folder, {'step': 100},
                             save_optimizer=lambda p: Path(p).write_bytes(b'opt2'))
            self.assertEqual(json.loads((old / 'state.json').read_text(encoding='utf-8'))['step'], 10)


def run_trainer(*args):
    """The real script in a subprocess: it must stop before it imports torch."""
    return subprocess.run([sys.executable, str(ROOT / 'dev' / 'ai_training' / 'train_lora.py'), *args],
                          capture_output=True, text=True, encoding='utf-8', errors='replace')


class CorpusFingerprint(unittest.TestCase):
    """A long run must not start on a folder whose fingerprint does not describe it."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self.tmp.name) / 'corpus'
        self.folder.mkdir()
        for name in ('train.jsonl', 'test.jsonl'):
            (self.folder / name).write_text('{"prompt": "a", "reply": {"skill_id": "x"}}\n', encoding='utf-8')
        (self.folder / 'coverage.json').write_text('{}\n', encoding='utf-8')

    def tearDown(self):
        self.tmp.cleanup()

    def stamp(self):
        V5.write_manifest(self.folder)

    def test_a_folder_without_a_manifest_is_refused(self):
        problem = T.corpus_problem(self.folder)
        self.assertIsNotNone(problem)
        self.assertIn('manifest.json', problem)
        self.assertIn('nothing proves', problem)

    def test_a_stamped_folder_passes(self):
        self.stamp()
        self.assertIsNone(T.corpus_problem(self.folder, check=lambda folder: []))

    def test_a_corpus_the_builder_no_longer_writes_is_refused(self):
        self.stamp()
        stale = lambda folder: ['train.jsonl: 1 lines on disk, 2 from the builder (content differs)']
        problem = T.corpus_problem(self.folder, check=stale)
        self.assertIn('the builder writes a different corpus', problem)
        self.assertIn('train.jsonl', problem)

    def test_a_builder_that_cannot_run_is_refused(self):
        self.stamp()

        def broken(folder):
            raise FileNotFoundError('the runtime cannot be imported')

        problem = T.corpus_problem(self.folder, check=broken)
        self.assertIn('could not check this folder', problem)
        self.assertIn('the runtime cannot be imported', problem)

    def test_the_checkpoint_hash_matches_the_manifest_hash(self):
        self.stamp()
        manifest = json.loads((self.folder / 'manifest.json').read_text(encoding='utf-8'))
        self.assertEqual(T.file_sha256(self.folder / 'train.jsonl'),
                         manifest['files']['train.jsonl']['sha256'])

    def test_a_builder_that_cannot_be_imported_is_refused(self):
        self.stamp()
        saved = sys.modules.get('make_dataset_v5')
        sys.modules['make_dataset_v5'] = None
        try:
            problem = T.corpus_problem(self.folder)
        finally:
            if saved is None:
                sys.modules.pop('make_dataset_v5', None)
            else:
                sys.modules['make_dataset_v5'] = saved
        self.assertIn('could not check this folder', problem)

    def test_a_file_changed_after_the_build_is_refused(self):
        self.stamp()
        with open(self.folder / 'train.jsonl', 'a', encoding='utf-8') as f:
            f.write('{"prompt": "b", "reply": {"skill_id": "x"}}\n')
        problem = T.corpus_problem(self.folder)
        self.assertIn('does not describe this folder', problem)
        self.assertIn('train.jsonl', problem)
        self.assertNotIn('test.jsonl', problem)

    def test_a_manifest_of_another_folder_is_refused(self):
        self.stamp()
        (self.folder / 'test.jsonl').unlink()
        self.assertIn('test.jsonl', T.corpus_problem(self.folder))

    def test_an_unreadable_manifest_is_refused(self):
        (self.folder / 'manifest.json').write_text('{not json', encoding='utf-8')
        self.assertIn('unreadable', T.corpus_problem(self.folder))

    def test_a_missing_folder_is_refused(self):
        self.assertIn('not a folder', T.corpus_problem(Path(self.tmp.name) / 'nowhere'))

    def test_the_command_refuses_the_folder(self):
        done = run_trainer('--base', 'nowhere', '--data', str(self.folder), '--out', str(Path(self.tmp.name) / 'run'))
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertIn('refusing to train on this corpus', done.stderr)
        self.assertIn('manifest.json', done.stderr)

    def test_the_command_refuses_a_resume_without_checkpoint(self):
        self.stamp()
        done = run_trainer('--base', 'nowhere', '--data', str(self.folder),
                           '--out', str(Path(self.tmp.name) / 'run'), '--resume', '--allow-unfingerprinted')
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertIn('nothing to resume', done.stderr)
        self.assertIn('checkpoint', done.stderr)


class FakeTensor:
    def __init__(self, values):
        self.values = list(values)

    def tolist(self):
        return self.values


class FakeCuda:
    def __init__(self, states):
        self.states = [FakeTensor(s) for s in states]
        self.restored = None

    def get_rng_state_all(self):
        return self.states

    def set_rng_state_all(self, states):
        self.restored = [s.tolist() for s in states]


class FakeTorch:
    """Only the four calls the generator helpers use, so the tests need no torch."""

    uint8 = 'uint8'

    def __init__(self, state=(1, 2, 3), cuda_states=((7, 8),)):
        self.state = FakeTensor(state)
        self.cuda = FakeCuda(cuda_states)
        self.set = None

    def get_rng_state(self):
        return self.state

    def set_rng_state(self, tensor):
        self.set = tensor.tolist()

    def tensor(self, values, dtype=None):
        assert dtype == self.uint8, dtype
        return FakeTensor(values)


class Generators(unittest.TestCase):
    """A resume must keep the dropout dynamics, so the three generators travel with the checkpoint."""

    def test_python_random_continues_where_it_stopped(self):
        random.seed(7)
        state = T.rng_state(FakeTorch())
        json.dumps(state)                      # plain JSON: no tensor in state.json
        before = [random.random() for _ in range(3)]
        T.restore_rng(FakeTorch(), state)
        self.assertEqual([random.random() for _ in range(3)], before)

    def test_torch_and_cuda_states_round_trip(self):
        state = T.rng_state(FakeTorch(state=[4, 5], cuda_states=[[9, 10]]))
        back = FakeTorch()
        T.restore_rng(back, state)
        self.assertEqual(back.set, [4, 5])
        self.assertEqual(back.cuda.restored, [[9, 10]])

class Resume(unittest.TestCase):
    """--resume must replay the same examples with the same partial loss and stop on a changed job."""

    def test_keeps_the_examples_still_to_do(self):
        state = T.checkpoint_state(step=2, total_steps=8, elapsed_s=1.4, base='b', max_len=256, examples=4,
                                   running=0.25, log=[{'step': 2}], order=[3, 1, 0, 2], i=1, rng={'cuda': []})
        self.assertEqual(state['remaining'], [0, 2])
        self.assertEqual(state['running'], 0.25)
        self.assertEqual(json.loads(json.dumps(state))['remaining'], [0, 2])

    def test_the_last_example_leaves_nothing_to_do(self):
        state = T.checkpoint_state(step=8, total_steps=8, elapsed_s=9, base='b', max_len=256, examples=4,
                                   running=0.0, log=[], order=[3, 1, 0, 2], i=3, rng={'cuda': []})
        self.assertEqual(state['remaining'], [])

    def test_a_changed_job_is_named(self):
        state = {'base': 'b', 'examples': 4, 'max_len': 256, 'of': 8}
        self.assertIsNone(T.resume_mismatch(state, 'b', 4, 256, 8))
        self.assertEqual(T.resume_mismatch(state, 'b', 5, 256, 8), ('examples', 5))
        self.assertEqual(T.resume_mismatch(state, 'b', 4, 320, 8), ('max_len', 320))
        self.assertEqual(T.resume_mismatch(state, 'b', 4, 256, 6), ('of', 6))

    def test_checkpoint_pins_the_corpus_and_the_prompt(self):
        state = T.checkpoint_state(step=2, total_steps=8, elapsed_s=1.4, base='b', max_len=256, examples=4,
                                   running=0.0, log=[], order=[0, 1], i=0, rng={}, corpus_sha256='abc',
                                   system='SYS', no_think=True)
        self.assertIsNone(T.resume_mismatch(state, 'b', 4, 256, 8, corpus_sha256='abc', system='SYS', no_think=True))
        self.assertEqual(T.resume_mismatch(state, 'b', 4, 256, 8, corpus_sha256='xyz', system='SYS', no_think=True),
                         ('corpus_sha256', 'xyz'))
        self.assertEqual(T.resume_mismatch(state, 'b', 4, 256, 8, corpus_sha256='abc', system='OTHER', no_think=True),
                         ('system', 'OTHER'))
        self.assertEqual(T.resume_mismatch(state, 'b', 4, 256, 8, corpus_sha256='abc', system='SYS', no_think=False),
                         ('no_think', False))

    def test_a_checkpoint_without_a_fingerprint_cannot_resume_a_pinned_run(self):
        state = {'base': 'b', 'examples': 4, 'max_len': 256, 'of': 8}
        self.assertEqual(T.resume_mismatch(state, 'b', 4, 256, 8, corpus_sha256='abc'),
                         ('corpus_sha256', 'abc'))

    def test_the_corpus_fingerprint_ignores_line_endings(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'train.jsonl'
            p.write_bytes(b'a\nb\n')
            lf = T.file_sha256(p)
            p.write_bytes(b'a\r\nb\r\n')
            self.assertEqual(T.file_sha256(p), lf)


if __name__ == '__main__':
    unittest.main()
