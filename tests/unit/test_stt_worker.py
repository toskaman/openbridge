"""§3.6: local STT runs in a supervised worker; crash/timeout/low-RAM never take down the server.

Stub worker targets (top-level so spawn can pickle them) stand in for the real
multi-GB backend: no torch, no model download. One test proves the parent never
imports torch at all.
"""
import os
import time
import unittest
from unittest.mock import patch

from src.ai import stt_local
from src.ai.voice_stt import STTBlocked

CLIP = b'\x00\x01' * 8000   # 1 s of 16 kHz PCM16 mono


def _echo(conn, snapshot):
    try:
        while True:
            try:
                language, pcm = conn.recv()
            except EOFError:
                return
            conn.send(('ok', {'transcript': 'allume la lampe', 'model': 'stub', 'language': language,
                              'seconds': round(len(bytes(pcm)) / 2 / 16000, 1), 'backend': 'local-mms'}))
    finally:
        conn.close()


def _crasher(conn, snapshot):
    os._exit(3)


def _sleeper(conn, snapshot):
    try:
        conn.recv()
        time.sleep(120)
    finally:
        conn.close()


def _fatal_loader(conn, snapshot):
    try:
        conn.recv()
        conn.send(('fatal', 'local STT model failed to load (RuntimeError)'))
    finally:
        conn.close()


def _echo_env(conn, snapshot):
    backend = os.environ.get(stt_local._WORKER_BACKEND_ENV, 'mms')
    compute = os.environ.get(stt_local.WHISPER_COMPUTE_ENV, '')
    try:
        while True:
            try:
                language, pcm = conn.recv()
            except EOFError:
                return
            conn.send(('ok', {
                'transcript': 'bonjour',
                'model': str(snapshot),
                'language': language,
                'seconds': round(len(bytes(pcm)) / 2 / 16000, 1),
                'backend': 'local-faster-whisper' if backend == 'faster-whisper' else 'local-mms',
                'compute_type': compute,
            }))
    finally:
        conn.close()


def _fail_second_chunk(conn, snapshot):
    """Echoes the first clip per connection, then errors: chunk 2 of a stream must fail loudly."""
    try:
        count = 0
        while True:
            try:
                language, pcm = conn.recv()
            except EOFError:
                return
            count += 1
            if count == 2:
                conn.send(('error', 'second chunk boom'))
                continue
            n = len(bytes(pcm))
            conn.send(('ok', {
                'transcript': f'seg-{n}',
                'model': 'stub-chunk',
                'language': language,
                'seconds': round(n / 2 / 16000, 1),
                'backend': 'local-faster-whisper',
            }))
    finally:
        conn.close()


def _chunk_echo(conn, snapshot):
    try:
        while True:
            try:
                language, pcm = conn.recv()
            except EOFError:
                return
            n = len(bytes(pcm))
            conn.send(('ok', {
                'transcript': f'seg-{n}',
                'model': 'stub-chunk',
                'language': language,
                'seconds': round(n / 2 / 16000, 1),
                'backend': 'local-faster-whisper',
            }))
    finally:
        conn.close()


class SupervisedWorker(unittest.TestCase):
    def setUp(self):
        self._env = patch.dict(os.environ, {}, clear=False)
        self._env.start()
        for key in (stt_local.BACKEND_ENV, stt_local.WHISPER_MODEL_ENV, stt_local.IDLE_TTL_ENV):
            os.environ.pop(key, None)
        self._whisper = patch.object(stt_local, 'find_whisper_model', return_value=None)
        self._whisper.start()
        self._snap = patch.object(stt_local, 'find_snapshot', return_value='/fake/snap')
        self._snap.start()
        self._ram = patch.object(stt_local, '_free_ram_mb', return_value=16 * 1024)
        self._ram.start()
        self._target = patch.object(stt_local, '_worker_target', _echo)
        self._target.start()
        self.addCleanup(stt_local.shutdown)
        for p in (self._target, self._ram, self._snap, self._whisper, self._env):
            self.addCleanup(p.stop)
        stt_local._failures.clear()

    def procs(self):
        w = stt_local._worker
        return [] if w is None else [w.proc]

    def test_roundtrip_serves_transcript_and_reuses_warm_worker(self):
        first = stt_local.transcribe_pcm(CLIP, 'fr')
        self.assertEqual((first['transcript'], first['backend']), ('allume la lampe', 'local-mms'))
        worker = stt_local._worker
        self.assertTrue(worker.alive())
        stt_local.transcribe_pcm(CLIP, 'en')
        self.assertIs(stt_local._worker, worker)   # warm worker reused, not respawned

    def test_bad_input_never_spawns(self):
        with self.assertRaises(STTBlocked):
            stt_local.transcribe_pcm(b'', 'fr')
        with self.assertRaises(STTBlocked):
            stt_local.transcribe_pcm(CLIP, 'de')
        with self.assertRaises(STTBlocked):
            stt_local.transcribe_pcm(b'\x00' * 3, 'fr')
        self.assertIsNone(stt_local._worker)

    def test_transcribing_never_imports_torch_in_parent(self):
        import sys
        before = 'torch' in sys.modules
        stt_local.transcribe_pcm(CLIP, 'fr')
        self.assertEqual('torch' in sys.modules, before)

    def test_repeated_low_memory_refuses_without_spawning(self):
        # §3.6: repeated low-memory failures stay contained; the server (this process) is unaffected.
        # Backend must be mocked explicitly: ambient resolution depends on the machine
        # (PC2 resolves faster-whisper), and exactly-at-minimum free RAM must NOT block
        # there (1024 MB == WHISPER_MIN_FREE_RAM_MB) — patch 1 MB below each threshold.
        self._ram.stop()
        for backend, ref, required_mb in (
            ('mms', '/fake/snap', stt_local.MIN_FREE_RAM_MB),
            ('faster-whisper', '/fake/whisper', stt_local.WHISPER_MIN_FREE_RAM_MB),
        ):
            with self.subTest(backend=backend):
                with patch.object(stt_local, 'resolve_backend', return_value=(backend, ref)), \
                        patch.object(stt_local, '_free_ram_mb', return_value=required_mb - 1):
                    for _ in range(3):
                        with self.assertRaisesRegex(STTBlocked, 'free RAM'):
                            stt_local.transcribe_pcm(CLIP, 'fr')
                    self.assertIsNone(stt_local._worker)

    def test_worker_crash_reports_unavailable_and_cleans_up(self):
        self._target.stop()
        crash = patch.object(stt_local, '_worker_target', _crasher)
        crash.start()
        self.addCleanup(crash.stop)
        with self.assertRaises(STTBlocked):
            stt_local.transcribe_pcm(CLIP, 'fr')
        self.assertEqual(self.procs(), [])          # crashed worker discarded, none left behind
        with self.assertRaises(STTBlocked):         # repeated crashes stay contained too
            stt_local.transcribe_pcm(CLIP, 'fr')
        self.assertEqual(self.procs(), [])

    def test_worker_timeout_terminates_and_cleans_up(self):
        self._target.stop()
        sleep = patch.object(stt_local, '_worker_target', _sleeper)
        sleep.start()
        self.addCleanup(sleep.stop)
        for _ in range(2):
            with patch.object(stt_local, 'WORKER_TIMEOUT_S', 1):
                with self.assertRaisesRegex(STTBlocked, 'timed out'):
                    stt_local.transcribe_pcm(CLIP, 'fr')
        self.assertEqual(self.procs(), [])

    def test_fatal_load_reports_once_and_cools_down(self):
        self._target.stop()
        fatal = patch.object(stt_local, '_worker_target', _fatal_loader)
        fatal.start()
        self.addCleanup(fatal.stop)
        for _ in range(3):
            with self.assertRaisesRegex(STTBlocked, 'failed to load'):
                stt_local.transcribe_pcm(CLIP, 'fr')
        with self.assertRaisesRegex(STTBlocked, 'keeps failing'):
            stt_local.transcribe_pcm(CLIP, 'fr')    # cooldown: no spawn-crashing loop
        self.assertEqual(self.procs(), [])

    def test_shutdown_of_busy_worker_terminates_without_full_grace(self):
        self._target.stop()
        sleeper = patch.object(stt_local, '_worker_target', _sleeper)
        sleeper.start()
        self.addCleanup(sleeper.stop)
        worker = stt_local._Worker('/fake/snap', device='cpu')
        worker.parent.send(('fr', CLIP))   # sleeper wakes, then sleeps 120 s ignoring the pipe
        time.sleep(0.3)
        started = time.monotonic()
        worker.shutdown()
        self.assertLess(time.monotonic() - started, 4)  # was a 5 s grace join before terminate
        self.assertFalse(worker.proc.is_alive())

    def test_shutdown_is_idempotent_and_kills_worker(self):
        stt_local.transcribe_pcm(CLIP, 'fr')
        proc = stt_local._worker.proc
        stt_local.shutdown()
        stt_local.shutdown()
        self.assertIsNone(stt_local._worker)
        self.assertIsNotNone(proc.exitcode)


class BackendSelection(unittest.TestCase):
    def setUp(self):
        self._env = patch.dict(os.environ, {}, clear=False)
        self._env.start()
        for key in (stt_local.BACKEND_ENV, stt_local.WHISPER_MODEL_ENV, stt_local.WHISPER_COMPUTE_ENV, stt_local.IDLE_TTL_ENV):
            os.environ.pop(key, None)
        self.addCleanup(stt_local.shutdown)
        self.addCleanup(self._env.stop)
        stt_local._failures.clear()

    def test_auto_prefers_faster_whisper_with_low_ram_threshold(self):
        with patch.object(stt_local, 'find_whisper_model', return_value='/fake/whisper-tiny-fr4'), \
                patch.object(stt_local, '_faster_whisper_installed', return_value=True), \
                patch.object(stt_local, 'find_snapshot', return_value='/fake/mms'), \
                patch.object(stt_local, '_free_ram_mb', return_value=1024), \
                patch.object(stt_local, '_worker_target', _echo_env):
            self.assertEqual(stt_local.resolve_backend(), ('faster-whisper', '/fake/whisper-tiny-fr4'))
            res = stt_local.transcribe_pcm(CLIP, 'fr')
            self.assertEqual(res['backend'], 'local-faster-whisper')
            self.assertEqual(res['model'], '/fake/whisper-tiny-fr4')
            self.assertEqual(res['compute_type'], 'int8')

    def test_auto_falls_back_to_mms_when_whisper_unavailable(self):
        with patch.object(stt_local, 'find_whisper_model', return_value=None), \
                patch.object(stt_local, '_faster_whisper_installed', return_value=False), \
                patch.object(stt_local, 'find_snapshot', return_value='/fake/mms'), \
                patch.object(stt_local, '_free_ram_mb', return_value=16 * 1024), \
                patch.object(stt_local, '_worker_target', _echo_env):
            self.assertEqual(stt_local.resolve_backend(), ('mms', '/fake/mms'))
            res = stt_local.transcribe_pcm(CLIP, 'fr')
            self.assertEqual(res['backend'], 'local-mms')
            self.assertEqual(res['model'], '/fake/mms')

    def test_explicit_backend_and_whisper_low_ram_refusal(self):
        os.environ[stt_local.BACKEND_ENV] = 'faster-whisper'
        os.environ[stt_local.WHISPER_MODEL_ENV] = 'large-v3-turbo'
        with patch.object(stt_local, 'find_whisper_model', return_value=None), \
                patch.object(stt_local, '_faster_whisper_installed', return_value=True), \
                patch.object(stt_local, '_free_ram_mb', return_value=stt_local.WHISPER_MIN_FREE_RAM_MB - 1), \
                patch.object(stt_local, '_worker_target', _echo_env):
            self.assertEqual(stt_local.resolve_backend(), ('faster-whisper', 'large-v3-turbo'))
            with self.assertRaisesRegex(STTBlocked, 'free RAM'):
                stt_local.transcribe_pcm(CLIP, 'fr')
            self.assertIsNone(stt_local._worker)

        os.environ[stt_local.BACKEND_ENV] = 'mms'
        with patch.object(stt_local, 'find_whisper_model', return_value='/fake/whisper'), \
                patch.object(stt_local, '_faster_whisper_installed', return_value=True), \
                patch.object(stt_local, 'find_snapshot', return_value='/fake/mms'):
            self.assertEqual(stt_local.resolve_backend(), ('mms', '/fake/mms'))


class IdleTTLUnload(unittest.TestCase):
    def setUp(self):
        self._env = patch.dict(os.environ, {}, clear=False)
        self._env.start()
        for key in (stt_local.BACKEND_ENV, stt_local.WHISPER_MODEL_ENV, stt_local.IDLE_TTL_ENV):
            os.environ.pop(key, None)
        self._whisper = patch.object(stt_local, 'find_whisper_model', return_value=None)
        self._whisper.start()
        self._snap = patch.object(stt_local, 'find_snapshot', return_value='/fake/snap')
        self._snap.start()
        self._ram = patch.object(stt_local, '_free_ram_mb', return_value=16 * 1024)
        self._ram.start()
        self._target = patch.object(stt_local, '_worker_target', _echo)
        self._target.start()
        self.addCleanup(stt_local.shutdown)
        for p in (self._target, self._ram, self._snap, self._whisper, self._env):
            self.addCleanup(p.stop)
        stt_local._failures.clear()

    def test_idle_ttl_auto_unloads_and_respawns_cleanly(self):
        os.environ[stt_local.IDLE_TTL_ENV] = '0.25'
        stt_local.transcribe_pcm(CLIP, 'fr')
        w1 = stt_local._worker
        self.assertIsNotNone(w1)
        self.assertTrue(w1.alive())
        # Immediate follow-up reuses the same warm worker before TTL expires
        stt_local.transcribe_pcm(CLIP, 'en')
        self.assertIs(stt_local._worker, w1)

        deadline = time.monotonic() + 3.0
        while stt_local._worker is not None and time.monotonic() < deadline:
            time.sleep(0.05)
        self.assertIsNone(stt_local._worker)
        # shutdown() itself may join 5 s after terminate and 5 s more after kill,
        # so the test budget must exceed that worst case plus scheduling delay.
        w1.proc.join(15)
        self.assertIsNotNone(w1.proc.exitcode)
        self.assertFalse(w1.alive())

        # Next transcription respawns a fresh worker transparently
        stt_local.transcribe_pcm(CLIP, 'fr')
        self.assertIsNotNone(stt_local._worker)
        self.assertIsNot(stt_local._worker, w1)
        self.assertTrue(stt_local._worker.alive())

    def test_idle_ttl_zero_disables_unload(self):
        os.environ[stt_local.IDLE_TTL_ENV] = '0'
        stt_local.transcribe_pcm(CLIP, 'fr')
        w1 = stt_local._worker
        self.assertEqual(w1.idle_ttl_s, 0.0)
        self.assertIsNone(w1._idle_timer)
        time.sleep(0.15)
        self.assertIs(stt_local._worker, w1)
        self.assertTrue(w1.alive())


class ChunkedTranscription(unittest.TestCase):
    def setUp(self):
        self._env = patch.dict(os.environ, {stt_local.BACKEND_ENV: 'faster-whisper'}, clear=False)
        self._env.start()
        self._whisper = patch.object(stt_local, 'find_whisper_model', return_value='/fake/whisper')
        self._whisper.start()
        self._ram = patch.object(stt_local, '_free_ram_mb', return_value=2048)
        self._ram.start()
        self._target = patch.object(stt_local, '_worker_target', _chunk_echo)
        self._target.start()
        self.addCleanup(stt_local.shutdown)
        for p in (self._target, self._ram, self._whisper, self._env):
            self.addCleanup(p.stop)
        stt_local._failures.clear()

    def test_transcribe_chunks_splits_and_merges_incrementally(self):
        # 2.5 s of 16 kHz PCM16 mono = 80,000 bytes, fed in irregular 16,000-byte pieces
        raw = b'\x01\x02' * (16000 * 5 // 2)
        pieces = [raw[i:i + 16000] for i in range(0, len(raw), 16000)]
        out = stt_local.transcribe_chunks(pieces, language='fr', chunk_seconds=1.0)
        self.assertEqual(out['transcript'], 'seg-32000 seg-32000 seg-16000')
        self.assertEqual(out['seconds'], 2.5)
        self.assertEqual(out['backend'], 'local-faster-whisper')
        self.assertEqual(len(out['chunks']), 3)
        self.assertEqual([c['chunk_index'] for c in out['chunks']], [0, 1, 2])
        self.assertTrue(out['chunks'][-1]['is_final'])

    def test_transcribe_stream_yields_cumulative_and_rejects_bad_input(self):
        # CLIP is 16,000 bytes (0.5 s at 16 kHz PCM16): feed 1.0 s + 0.5 s -> 2 chunks
        gen = stt_local.transcribe_stream([CLIP + CLIP, CLIP], language='fr', chunk_seconds=1.0)
        first = next(gen)
        self.assertEqual(first['chunk_index'], 0)
        self.assertEqual(first['cumulative_transcript'], 'seg-32000')
        self.assertFalse(first['is_final'])
        second = next(gen)
        self.assertEqual(second['chunk_index'], 1)
        self.assertEqual(second['cumulative_transcript'], 'seg-32000 seg-16000')
        self.assertTrue(second['is_final'])

        with self.assertRaises(STTBlocked):
            stt_local.transcribe_chunks([], language='fr')
        with self.assertRaises(STTBlocked):
            stt_local.transcribe_chunks([b'\x00\x01\x02'], language='fr')
        with self.assertRaises(STTBlocked):
            stt_local.transcribe_chunks([CLIP], language='de')
        with self.assertRaises(STTBlocked):
            stt_local.transcribe_chunks([CLIP], language='fr', chunk_seconds=0)

    def test_default_chunking_clamps_to_worker_max(self):
        # 31 s of audio with the DEFAULT chunk_seconds (20) must still work: the worker rejects
        # clips over MAX_SECONDS (15 s), so slices are clamped instead of failing every long stream.
        raw = b'\x01\x02' * (16000 * 31)
        out = stt_local.transcribe_chunks([raw], language='fr')
        self.assertEqual([len(c['transcript']) for c in out['chunks']], [len('seg-480000'), len('seg-480000'), len('seg-32000')])
        self.assertEqual(out['transcript'], 'seg-480000 seg-480000 seg-32000')
        self.assertEqual(out['seconds'], 31.0)
        big = stt_local.transcribe_chunks([raw], language='fr', chunk_seconds=60)
        self.assertEqual(len(big['chunks']), 3)          # an oversized request clamps the same way

    def test_stream_yields_first_chunk_before_later_failure(self):
        self._target.stop()
        failing = patch.object(stt_local, '_worker_target', _fail_second_chunk)
        failing.start()
        self.addCleanup(failing.stop)
        raw = CLIP * 5                                    # 2.5 s -> chunks of 1.0 s, 1.0 s, 0.5 s
        gen = stt_local.transcribe_stream([raw], language='fr', chunk_seconds=1.0)
        first = next(gen)
        self.assertEqual(first['chunk_index'], 0)
        self.assertEqual(first['cumulative_transcript'], 'seg-32000')
        self.assertFalse(first['is_final'])
        with self.assertRaises(STTBlocked):
            next(gen)                                     # chunk 2 fails: loud, never a silent merge


class _FakeWhisperModel:
    """Records transcribe kwargs; stands in for a faster-whisper WhisperModel."""

    class _Seg:
        text = 'bonjour'

    def __init__(self):
        self.kwargs = None

    def transcribe(self, samples, language=None, **kwargs):
        self.kwargs = dict(kwargs)
        return [self._Seg()], {}


class VoiceSpeedRegressions(unittest.TestCase):
    """Companion voice latency: VAD on, tiny-first model pick, startup prewarm, one-press install."""

    def setUp(self):
        self._env = patch.dict(os.environ, {}, clear=False)
        self._env.start()
        for key in (stt_local.BACKEND_ENV, stt_local.WHISPER_MODEL_ENV, stt_local.IDLE_TTL_ENV, 'OB_STT_LOCAL'):
            os.environ.pop(key, None)
        self._whisper = patch.object(stt_local, 'find_whisper_model', return_value=None)
        self._whisper.start()
        self._snap = patch.object(stt_local, 'find_snapshot', return_value='/fake/snap')
        self._snap.start()
        self._ram = patch.object(stt_local, '_free_ram_mb', return_value=16 * 1024)
        self._ram.start()
        self._target = patch.object(stt_local, '_worker_target', _echo)
        self._target.start()
        self.addCleanup(stt_local.shutdown)
        for p in (self._target, self._ram, self._snap, self._whisper, self._env):
            self.addCleanup(p.stop)
        stt_local._failures.clear()

    def test_whisper_inference_enables_vad(self):
        import importlib.util
        if importlib.util.find_spec('numpy') is None:
            self.skipTest('numpy not installed')
        fake = _FakeWhisperModel()
        out = stt_local._run_whisper_inference(fake, 'int8', 'fr', CLIP)
        self.assertEqual(out['transcript'], 'bonjour')
        self.assertIs(fake.kwargs.get('vad_filter'), True,
                      'silence/tails must be VAD-trimmed: without it a silent clip decodes for seconds')

    def test_find_whisper_prefers_tiny_over_newer_base(self):
        import tempfile
        self._whisper.stop()   # exercise the real finder against the temp hub
        old = stt_local._home_override
        try:
            with tempfile.TemporaryDirectory() as tmp:
                hub = os.path.join(tmp, 'hub')
                tiny = os.path.join(hub, 'models--Systran--faster-whisper-tiny', 'snapshots', 'w1')
                base = os.path.join(hub, 'models--Systran--faster-whisper-base', 'snapshots', 'w2')
                for d in (tiny, base):
                    os.makedirs(d)
                    with open(os.path.join(d, 'model.bin'), 'wb') as f:
                        f.write(b'x')
                older = 1000000000
                os.utime(tiny, (older, older))
                os.utime(base, (older + 1000, older + 1000))   # base downloaded later: newest-mtime would pick it
                stt_local._home_override = hub
                found = stt_local.find_whisper_model()
                self.assertTrue(str(found).endswith('w1'), 'fastest adequate model (tiny) must win: %r' % found)
        finally:
            stt_local._home_override = old

    def test_prewarm_warms_the_worker(self):
        import time as _time
        thread = stt_local.prewarm()
        if thread is not None:
            thread.join(timeout=10)
        deadline = _time.monotonic() + 10
        while _time.monotonic() < deadline and stt_local._worker is None:
            _time.sleep(0.05)
        self.assertIsNotNone(stt_local._worker, 'prewarm must spawn the worker before the first real clip')
        self.assertTrue(stt_local._worker.alive())

    def test_install_tiny_model_downloads_snapshot(self):
        import tempfile, types as _types
        self._whisper.stop()   # the real finder must see the fake-downloaded snapshot
        old = stt_local._home_override
        calls = []

        def fake_run(argv, **kwargs):
            calls.append((list(argv), dict(kwargs)))
            hub = stt_local._home_override
            snap = os.path.join(hub, 'models--Systran--faster-whisper-tiny', 'snapshots', 'w9')
            os.makedirs(snap, exist_ok=True)
            with open(os.path.join(snap, 'model.bin'), 'wb') as f:
                f.write(b'x')
            return _types.SimpleNamespace(returncode=0, stdout='', stderr='')

        try:
            with tempfile.TemporaryDirectory() as tmp:
                stt_local._home_override = os.path.join(tmp, 'hub')
                with patch.object(stt_local.subprocess, 'run', fake_run), \
                        patch.object(stt_local, '_faster_whisper_installed', return_value=True):
                    result = stt_local.install_tiny_model()
                self.assertTrue(result)
                self.assertTrue(str(stt_local.find_whisper_model()).endswith('w9'))
                self.assertIn('tiny', ' '.join(calls[0][0]))
        finally:
            stt_local._home_override = old

    def test_status_reports_availability_without_raising(self):
        st = stt_local.status()
        self.assertIn('available', st)
        self.assertIn('backend', st)
        self.assertIn('model', st)
        self.assertIn('package', st)
        self.assertTrue(st['available'])   # setUp stubs the MMS snapshot as present

    def test_stt_status_and_install_endpoints(self):
        from types import SimpleNamespace
        from src.runtime import api_v2
        fake_status = {'available': False, 'backend': None, 'model': None, 'package': True}
        with patch.object(stt_local, 'status', return_value=dict(fake_status)):
            code, body = api_v2.get(SimpleNamespace(), '/api/v2/voice/stt/status', '')
        self.assertEqual(code, 200)
        self.assertEqual(body['package'], True)
        self.assertFalse(body['available'])

        with patch.object(stt_local, 'install_tiny_model', return_value=True), \
                patch.object(stt_local, 'status', return_value={'available': True, 'backend': 'faster-whisper',
                                                                 'model': '/fake/tiny', 'package': True}), \
                patch.object(stt_local, 'prewarm', return_value=None):
            code, body = api_v2.post(SimpleNamespace(), '/api/v2/voice/stt/install', {})
        self.assertEqual(code, 200)
        self.assertTrue(body['installed'])
        self.assertTrue(body['status']['available'])

        with patch.object(stt_local, 'install_tiny_model', side_effect=STTBlocked('not installed')):
            code, body = api_v2.post(SimpleNamespace(), '/api/v2/voice/stt/install', {})
        self.assertEqual(code, 409)
