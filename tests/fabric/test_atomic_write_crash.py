"""Process-kill crash test for atomic writes: the target is always the old or the new
complete value, never torn, whatever the kill moment.

This proves process-crash atomicity only. The page cache survives proc.kill(), so this
test would pass even without fsync; power-loss durability is pinned separately by the
fsync-order tests in tests/unit/test_atomic_write.py.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from src.fabric.atomic_write import write_text_atomic

ROOT = Path(__file__).resolve().parents[2]
PAD_BYTES = 262144
DELAYS = [0, 0.002, 0.005, 0.01, 0.02, 0.05, 0.1, 0.2]

WORKER = '''
import json, sys
from pathlib import Path
sys.path.insert(0, __ROOT__)
from src.fabric.atomic_write import write_text_atomic
args = json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))
target = Path(args['target'])
pad = 'x' * args['pad_bytes']
n = 0
if args.get('resume'):
    try:
        n = json.loads(target.read_text(encoding='utf-8'))['n']
    except Exception:
        n = 0
while True:
    n += 1
    print('BEGIN %d' % n, flush=True)
    write_text_atomic(target, json.dumps({'n': n, 'pad': pad}))
    print('WROTE %d' % n, flush=True)
    print('DONE %d' % n, flush=True)
'''


def marker_max(log_text, name):
    values = [int(v) for v in re.findall(r'%s (\d+)' % name, log_text)]
    return max(values) if values else 0


class AtomicCrashTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix='ob-crash-'))
        cls.worker = cls.tmp / 'worker.py'
        cls.worker.write_text(WORKER.replace('__ROOT__', repr(str(ROOT))), encoding='utf-8')

    @classmethod
    def tearDownClass(cls):
        if not os.environ.get('KEEP_TMPDIR'):
            shutil.rmtree(cls.tmp, ignore_errors=True)
        else:
            print('crash test dir kept at', cls.tmp)

    def spawn(self, workdir, resume=False):
        target = workdir / 'store.json'
        args = {'target': str(target), 'pad_bytes': PAD_BYTES, 'resume': resume}
        args_path = workdir / 'args.json'
        args_path.write_text(json.dumps(args), encoding='utf-8')
        log = open(workdir / 'worker.log', 'w+', encoding='utf-8', errors='replace')
        proc = subprocess.Popen([sys.executable, str(self.worker), str(args_path)],
                                stdout=log, stderr=subprocess.STDOUT)
        return proc, target, log

    def wait_for_done(self, proc, log, at_least, timeout=15.0):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            log.seek(0)
            if 'DONE %d' % at_least in log.read():
                return True
            if proc.poll() is not None:
                return False
            time.sleep(0.02)
        return False

    def kill(self, proc):
        if proc.poll() is None:
            try:
                proc.kill()
            except OSError:
                pass
        proc.wait(timeout=10)

    def read_log(self, log):
        log.seek(0)
        return log.read()

    def test_kills_at_every_phase_keep_complete_value(self):
        kills = int(os.environ.get('OPENBRIDGE_ATOMIC_CRASH_N', '12'))
        for i in range(kills + 1):  # first pass is an uncounted warmup
            workdir = self.tmp / f'kill-{i}'
            workdir.mkdir()
            target = workdir / 'store.json'
            write_text_atomic(target, json.dumps({'n': 0, 'pad': 'x' * PAD_BYTES}))
            proc, target, log = self.spawn(workdir)
            try:
                if not self.wait_for_done(proc, log, 3):
                    self.fail(f'iteration {i}: worker never reached DONE 3\n{self.read_log(log)[-1500:]}')
                time.sleep(DELAYS[i % len(DELAYS)])
                self.kill(proc)
            finally:
                if proc.poll() is None:
                    self.kill(proc)
            text = self.read_log(log)
            log.close()
            data = json.loads(target.read_text(encoding='utf-8'))
            self.assertEqual(len(data['pad']), PAD_BYTES, f'iteration {i}: torn payload')
            last_done, last_begin = marker_max(text, 'DONE'), marker_max(text, 'BEGIN')
            self.assertGreaterEqual(data['n'], last_done, f'iteration {i}')
            self.assertLessEqual(data['n'], last_begin, f'iteration {i}')
            self.assertLessEqual(data['n'], last_done + 1, f'iteration {i}')
            self.assertNotEqual(proc.returncode, 0)

    def test_restart_cycles_are_monotonic(self):
        workdir = self.tmp / 'restart'
        workdir.mkdir()
        write_text_atomic(workdir / 'store.json', json.dumps({'n': 0, 'pad': 'x' * PAD_BYTES}))
        previous = 0
        for cycle in range(6):
            proc, target, log = self.spawn(workdir, resume=True)
            try:
                if not self.wait_for_done(proc, log, previous + 2):
                    self.fail(f'cycle {cycle}: no progress\n{self.read_log(log)[-1500:]}')
                self.kill(proc)
            finally:
                if proc.poll() is None:
                    self.kill(proc)
                log.close()
            data = json.loads(target.read_text(encoding='utf-8'))
            self.assertEqual(len(data['pad']), PAD_BYTES, f'cycle {cycle}: torn payload')
            self.assertGreaterEqual(data['n'], previous, f'cycle {cycle}: went backwards')
            previous = data['n']
        self.assertGreaterEqual(previous, 6)


if __name__ == '__main__':
    unittest.main()
