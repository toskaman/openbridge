"""Local STT for push-to-talk clips. No network, no spend.

Two backends share the supervised worker: Meta MMS (facebook/mms-1b-all, the default
when nothing else is available) and faster-whisper when it is installed and a model is
found locally. Selection: OB_STT_BACKEND ('faster-whisper' or 'mms'; unset means auto,
which prefers faster-whisper when installed with a local model, else MMS), the whisper
model itself from OB_STT_WHISPER_MODEL or the local HuggingFace cache, and the compute
type from OB_STT_WHISPER_COMPUTE (default 'int8'). OB_STT_IDLE_TTL_S unloads a warm
worker after that many idle seconds (0 disables).

Whisper gets a few example orders built from the device names the caller passes to
transcribe_pcm (never for MMS). They only ever go with the VAD on, are not logged and do
not leave this PC. OB_STT_PROMPT=0 turns them off.

Input is the same short PCM16 mono 16 kHz clip the cloud Muse Voice path takes;
output is the same transcript dict shape with backend='local-mms' or
backend='local-faster-whisper'.

The multi-GB model never loads in the control server process: transcription runs in
a supervised worker subprocess (spawned lazily, one request at a time). A worker
crash, timeout or OOM-kill is reported as unavailable voice processing; the
control server keeps running. A free-RAM admission check refuses to spawn when
loading the model would starve the host, and repeated worker failures cool down
instead of spawn-crashing in a loop.

Model lookup: $HF_HOME, else $OB_STT_HOME, else D:\\OBModels\\hf, else the
default HuggingFace cache. Set OB_STT_LOCAL=0 to disable the local path.

VRAM admission (23 Nov 2026): before spawning, free GPU memory is read with nvidia-smi. With less than
MIN_FREE_VRAM_MB free (another model holds the GPU), the worker loads the model on the CPU instead of
failing; a CUDA out-of-memory during the GPU load also falls back to the CPU. Without nvidia-smi the old
behaviour stands (GPU if torch sees one).

Residual: the idle TTL only unloads between requests; a transcription in flight always runs to
its timeout. Chunked transcription still transcribes one whole chunk per worker request.
"""
import atexit
import difflib
import multiprocessing
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

from ..ai.voice_normalize import fold
from ..ai.voice_stt import MAX_SECONDS, RATE, STTBlocked

MODEL_ID = 'facebook/mms-1b-all'
LANG_CODE = {'fr': 'fra', 'en': 'eng'}
BACKEND_ENV = 'OB_STT_BACKEND'                 # 'faster-whisper' or 'mms'; unset = auto
WHISPER_MODEL_ENV = 'OB_STT_WHISPER_MODEL'     # model name or local path, beats the cache search
WHISPER_COMPUTE_ENV = 'OB_STT_WHISPER_COMPUTE' # faster-whisper compute_type, default 'int8'
IDLE_TTL_ENV = 'OB_STT_IDLE_TTL_S'             # seconds of idleness before unloading a warm worker; 0 disables
PROMPT_ENV = 'OB_STT_PROMPT'                   # '0' = no example orders from the home's device names
_WORKER_BACKEND_ENV = 'OB_STT_WORKER_BACKEND'  # parent-to-child channel, same pattern as DEVICE_ENV
WHISPER_MIN_FREE_RAM_MB = 1024                 # tiny/base whisper profiles fit in 1 GB free; the model is chosen by the owner
WHISPER_MIN_FREE_VRAM_MB = 1024                # whisper int8 on GPU needs far less VRAM than MMS fp32
MIN_FREE_RAM_MB = 6 * 1024     # mms-1b-all weights (~4 GB fp32) + torch working set, with margin
MIN_FREE_VRAM_MB = 5 * 1024    # same weights on the GPU + activations for a 15 s clip
DEVICE_ENV = 'OB_STT_DEVICE'    # how the parent tells the spawned worker where to load the model ('cpu' or 'auto')
WORKER_TIMEOUT_S = 300         # cold multi-GB load + 15 s of inference, worst case
WORKER_MAX_FAILURES = 3        # consecutive worker failures before a cooldown (no spawn-crash loop)
WORKER_COOLDOWN_S = 60

_lock = threading.Lock()
_worker = None                 # live _Worker, or None (lazy spawn, respawn after death)
_failures = []                 # monotonic times of consecutive worker failures (reset by any success)


def _candidate_homes():
    homes = []
    for env in ('HF_HOME', 'OB_STT_HOME'):
        v = os.environ.get(env)
        if v:
            homes.append(Path(v))
    homes.append(Path(r'D:\OBModels\hf'))
    homes.append(Path.home() / '.cache' / 'huggingface' / 'hub')
    return homes


def _hub_dir(home):
    """The HF hub dir for a candidate home; a home already ending in 'hub' is used as-is."""
    return home if home.name == 'hub' else home / 'hub'


_home_override = None  # tests only


def find_snapshot():
    """Return the local mms-1b-all snapshot dir, or None when not downloaded."""
    repo = 'models--facebook--mms-1b-all'
    best = None
    for home in _candidate_homes() if _home_override is None else [Path(_home_override)]:
        snaps = _hub_dir(home) / repo / 'snapshots'
        if not snaps.is_dir():
            continue
        for snap in snaps.iterdir():
            if (snap / 'config.json').is_file() and (
                    (snap / 'pytorch_model.bin').is_file() or (snap / 'model.safetensors').is_file()):
                if best is None or snap.stat().st_mtime > best.stat().st_mtime:
                    best = snap
    return best


_WHISPER_REPO_RANK = {
    'models--Systran--faster-whisper-tiny': 0,
    'models--Systran--faster-whisper-base': 1,
    'models--Systran--faster-whisper-small': 2,
}


def find_whisper_model():
    """Preferred local faster-whisper snapshot dir (tiny > base > small > others, newest snapshot), or None."""
    best = None
    best_key = None
    homes = _candidate_homes() if _home_override is None else [Path(_home_override)]
    for home in homes:
        hub = _hub_dir(home)
        if not hub.is_dir():
            continue
        for repo in hub.glob('models--Systran--faster-whisper-*'):
            snaps = repo / 'snapshots'
            if not snaps.is_dir():
                continue
            rank = _WHISPER_REPO_RANK.get(repo.name, 3)
            for snap in snaps.iterdir():
                if (snap / 'model.bin').is_file():
                    key = (rank, repo.name, -snap.stat().st_mtime)
                    if best_key is None or key < best_key:
                        best_key = key
                        best = snap
    return str(best) if best is not None else None


def _faster_whisper_installed():
    """True when faster_whisper is importable. find_spec only: the parent never imports it (or torch)."""
    import importlib.util
    return importlib.util.find_spec('faster_whisper') is not None


def resolve_backend():
    """(backend, model_ref): 'faster-whisper' with a model name/path, or 'mms' with a snapshot dir.

    Auto (env unset) prefers faster-whisper only when it is installed AND a model is available
    (env override or local cache); otherwise MMS. An explicit env always wins so the owner can
    force either side; a missing local snapshot is reported by the caller, never guessed here
    beyond the 'tiny' default name faster-whisper itself resolves.
    """
    explicit = (os.environ.get(BACKEND_ENV) or '').strip().lower()
    env_model = os.environ.get(WHISPER_MODEL_ENV) or None
    if explicit == 'mms':
        return 'mms', find_snapshot()
    if explicit == 'faster-whisper':
        return 'faster-whisper', env_model or find_whisper_model() or 'tiny'
    if _faster_whisper_installed():
        found = env_model or find_whisper_model()
        if found:
            return 'faster-whisper', found
    return 'mms', find_snapshot()


def available():
    if os.environ.get('OB_STT_LOCAL') == '0':
        return False
    backend, ref = resolve_backend()
    if backend == 'faster-whisper':
        return _faster_whisper_installed() and ref is not None
    return ref is not None


def status():
    """Return local STT availability and active backend/model info. Never raises."""
    try:
        pkg = bool(_faster_whisper_installed())
        avail = bool(available())
        backend, ref = resolve_backend()
        return {
            'available': avail,
            'backend': backend if avail else None,
            'model': str(ref) if (avail and ref is not None) else None,
            'package': pkg,
        }
    except Exception:  # noqa: BLE001 - status must never raise
        return {'available': False, 'backend': None, 'model': None, 'package': False}


def install_tiny_model(timeout=300):
    """Download the faster-whisper 'tiny' model into the local HuggingFace cache."""
    if not _faster_whisper_installed():
        raise STTBlocked('Voice is not set up yet. One-time fix: run '
                         '.\\scripts\\setup\\setup.ps1 -WithVoice, then try again.')
    try:
        proc = subprocess.run(
            [sys.executable, '-c', "from faster_whisper import WhisperModel; WhisperModel('tiny')"],
            timeout=timeout, capture_output=True, text=True, check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise STTBlocked('voice model download failed') from exc
    if proc.returncode != 0:
        raise STTBlocked('voice model download failed')
    return find_whisper_model() is not None


def _free_ram_mb():
    """Free host RAM in MiB, or None when it cannot be determined (admission then proceeds)."""
    try:
        if os.name == 'nt':
            import ctypes

            class _Status(ctypes.Structure):
                _fields_ = [('length', ctypes.c_ulong), ('memory_load', ctypes.c_ulong),
                            ('total_phys', ctypes.c_ulonglong), ('avail_phys', ctypes.c_ulonglong),
                            ('total_page', ctypes.c_ulonglong), ('avail_page', ctypes.c_ulonglong),
                            ('total_virt', ctypes.c_ulonglong), ('avail_virt', ctypes.c_ulonglong),
                            ('avail_ext', ctypes.c_ulonglong)]

            st = _Status()
            st.length = ctypes.sizeof(_Status)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
                return st.avail_phys // (1024 * 1024)
            return None
        with open('/proc/meminfo', encoding='utf-8') as handle:
            for line in handle:
                if line.startswith('MemAvailable:'):
                    return int(line.split()[1]) // 1024
    except (OSError, ValueError):
        pass
    return None


def _free_vram_mb():
    """Free memory of the emptiest NVIDIA GPU in MiB, or None when unknown (no nvidia-smi, error).

    Runs nvidia-smi rather than importing torch: the control server must never load torch."""
    exe = shutil.which('nvidia-smi')
    if not exe:
        return None
    try:
        out = subprocess.run([exe, '--query-gpu=memory.free', '--format=csv,noheader,nounits'],
                             capture_output=True, text=True, timeout=5, check=False).stdout
        values = [int(v.strip()) for v in out.splitlines() if v.strip().isdigit()]
        return max(values) if values else None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def choose_device():
    """'cpu' when the GPU is known to be too full for the model, else 'auto' (GPU if torch sees one)."""
    free = _free_vram_mb()
    return 'cpu' if free is not None and free < MIN_FREE_VRAM_MB else 'auto'


def _load_backend(snapshot, device='auto'):
    """Worker-side only: load the model + one processor per language. Never runs in the server."""
    import torch
    from transformers import AutoProcessor, Wav2Vec2ForCTC
    model = Wav2Vec2ForCTC.from_pretrained(str(snapshot), target_lang=LANG_CODE['fr'], local_files_only=True)
    if device != 'cpu' and torch.cuda.is_available():
        try:
            model = model.to('cuda')
        except torch.cuda.OutOfMemoryError:     # the GPU filled up since admission: stay on the CPU
            model = model.to('cpu')
            torch.cuda.empty_cache()
    model.eval()
    # One processor per language: set_target_lang does not reload the decode vocab.
    processors = {lang: AutoProcessor.from_pretrained(str(snapshot), target_lang=code, local_files_only=True)
                  for lang, code in LANG_CODE.items()}
    return model, processors, 'fr'


def _run_inference(backend, language, pcm16):
    import torch
    model, processors, loaded = backend
    raw = torch.frombuffer(bytearray(pcm16), dtype=torch.int16) if pcm16 else torch.empty(0, dtype=torch.int16)
    seconds = round(len(pcm16) / 2 / RATE, 1)
    if raw.numel() == 0 or int(raw.to(torch.int32).abs().max().item()) < 64:
        return backend, {'transcript': '', 'model': MODEL_ID,
                         'language': language, 'seconds': seconds, 'backend': 'local-mms'}
    if loaded != language:
        model.load_adapter(LANG_CODE[language])
        backend = (model, processors, language)
    processor = processors[language]
    samples = raw.to(torch.float32) / 32768.0
    device = next(model.parameters()).device
    inputs = processor(samples.tolist(), sampling_rate=RATE, return_tensors='pt')
    input_values = inputs.input_values.to(device)
    attention = inputs.get('attention_mask')
    if attention is not None:
        attention = attention.to(device)
    with torch.no_grad():
        logits = model(input_values, attention_mask=attention).logits
    ids = torch.argmax(logits, dim=-1)
    text = processor.batch_decode(ids)[0]
    return backend, {'transcript': ' '.join(str(text).split())[:400], 'model': MODEL_ID,
                     'language': language, 'seconds': seconds, 'backend': 'local-mms'}


def _load_whisper(model_ref, compute_type, device='auto'):
    """Worker-side only: load a faster-whisper model. Never runs in the server."""
    from faster_whisper import WhisperModel
    ref = str(model_ref)
    local_only = Path(ref).is_dir()
    try:
        return WhisperModel(ref, device=device, compute_type=compute_type, local_files_only=local_only)
    except Exception:
        if device != 'cpu':
            return WhisperModel(ref, device='cpu', compute_type='int8', local_files_only=local_only)
        raise


_FR_NOUNS = {'lampe': 'la ', 'lumiere': 'la ', 'tele': 'la ', 'television': 'la ', 'tv': 'la ', 'prise': 'la ',
             'clim': 'la ', 'climatisation': 'la ', 'guirlande': 'la ', 'radio': 'la ', 'box': 'la ',
             'ventilateur': 'le ', 'chauffage': 'le ', 'radiateur': 'le ', 'plafonnier': 'le ', 'volet': 'le ',
             'store': 'le ', 'rideau': 'le ', 'pc': 'le ', 'robot': 'le ', 'ampoule': "l'", 'aspirateur': "l'",
             'enceinte': "l'", 'ordinateur': "l'", 'lampes': 'les ', 'lumieres': 'les ', 'prises': 'les ',
             'volets': 'les ', 'stores': 'les ', 'rideaux': 'les '}
_EN_NOUNS = frozenset('lamp lamps light lights tv television plug plugs fan heater heating thermostat speaker vacuum '
                      'blind blinds shutter shutters curtain curtains pc computer'.split())
_COVERS = re.compile(r'\b(?:volets?|stores?|rideaux?|blinds?|shutters?|curtains?)\b')
_ACCESS = re.compile(r'\b(?:portes?|portail|garage|serrure|verrou|alarme|doors?|gates?|locks?|alarm)\b')
_EXAMPLES = {'fr': (('Allume {}.', 'Éteins {}.', 'Mets {} en marche.'), ('Ouvre {}.', 'Ferme {}.', 'Baisse {}.')),
             'en': (('Turn on {}.', 'Turn off {}.', 'Switch on {}.'), ('Open {}.', 'Close {}.', 'Lower {}.'))}


def home_prompt(names, language):
    """3 to 6 short example orders with the home's own device names, or '' (no usable name, or turned off).

    Whole orders help Whisper, a bare word list does not. A door, gate, lock or alarm is never an example."""
    if os.environ.get(PROMPT_ENV) == '0':
        return ''
    known, other, seen, heads = [], [], set(), {}
    for name in names:
        words = fold(name).split()
        if (not words or len(words) > 6 or len(name) > 40 or ' '.join(words) in seen
                or not re.fullmatch(r"[A-Za-zÀ-ÿœŒ0-9 '’-]+", name) or sum(c.isdigit() for c in name) > 3
                or _ACCESS.search(' '.join(words))):
            continue
        seen.add(' '.join(words))
        fr, en = words[0] in _FR_NOUNS, words[-1] in _EN_NOUNS
        if language == 'fr' and en and not fr or language == 'en' and fr and not en:
            continue        # an alias in the other language
        name = name.strip()
        if fr or en:
            head = words[0] if language == 'fr' else words[-1]
            heads[head] = heads.get(head, 0) + 1
            plain = name if name[:2].isupper() else name[0].lower() + name[1:]
            known.append((heads[head], (_FR_NOUNS[head] if language == 'fr' else 'the ') + plain))
        else:
            other.append(name)
    # One device of each kind first: more different words in the same few orders.
    targets = ([target for _rank, target in sorted(known, key=lambda k: k[0])] + other)[:6]
    count = len(targets)
    switch, cover = _EXAMPLES[language]
    orders = []
    for i in range(min(6, 3 * count)):
        target = targets[i % count]
        verbs = cover if _COVERS.search(fold(target)) else switch
        orders.append(verbs[(i % count + i // count) % 3].format(target))
    return ' '.join(orders)


def _content(text):
    return [w for w in fold(text).split() if len(w) > 3 or w in ('on', 'off', 'tv', 'pc')]


def _confirmed(text, plain, prompt):
    """Check a transcript made only of example orders against a decode without them.

    Noise that gets past the VAD can come back as one of the examples, which would be a real order."""
    said = _content(plain)
    if any(not difflib.get_close_matches(w, fold(plain).split(), 1, .5) for w in _content(text)):
        return False
    return not (set(said) & set(_content(prompt))) - set(_content(text))


def _only_examples(text, prompt):
    rest = fold(text)
    for example in sorted((fold(s) for s in prompt.split('.') if s.strip()), key=len, reverse=True):
        rest = rest.replace(example, ' ')
    return bool(fold(text)) and not rest.strip()


def _run_whisper_inference(model, compute_type, language, pcm16, prompt=''):
    import numpy as np
    raw = np.frombuffer(bytes(pcm16), dtype=np.int16)
    model_name = str(model.model_path) if hasattr(model, 'model_path') else 'faster-whisper'
    seconds = round(len(pcm16) / 2 / RATE, 1)
    if raw.size == 0 or int(np.max(np.abs(raw.astype(np.int32)))) < 64:
        return {'transcript': '', 'model': model_name, 'language': language,
                'seconds': seconds, 'backend': 'local-faster-whisper',
                'compute_type': compute_type}
    samples = raw.astype(np.float32) / 32768.0

    def decode(**extra):
        # The VAD always runs first: on noise, Whisper repeats its prompt.
        segments, _info = model.transcribe(samples, language=language,
                                           vad_filter=True, condition_on_previous_text=False, **extra)
        return ' '.join(seg.text.strip() for seg in segments).strip()

    text = decode(initial_prompt=prompt) if prompt else decode()
    if prompt and _only_examples(text, prompt):
        plain = decode()
        text = text if _confirmed(text, plain, prompt) else plain
    return {'transcript': ' '.join(text.split())[:4000], 'model': model_name,
            'language': language, 'seconds': seconds, 'backend': 'local-faster-whisper',
            'compute_type': compute_type}


def _worker_main(conn, snapshot):
    """Worker entry (top-level for spawn pickling): lazy-load once, serve transcriptions."""
    device = os.environ.get(DEVICE_ENV, 'auto')
    worker_backend = os.environ.get(_WORKER_BACKEND_ENV, 'mms')
    compute_type = os.environ.get(WHISPER_COMPUTE_ENV) or 'int8'
    backend = None
    try:
        while True:
            try:
                language, pcm, *prompt = conn.recv()
            except EOFError:
                return
            if backend is None:
                try:
                    backend = _load_whisper(snapshot, compute_type, device) if worker_backend == 'faster-whisper' \
                        else _load_backend(snapshot, device)
                except Exception as error:  # noqa: BLE001 - unloadable install: report once, exit, no retry loop
                    try:
                        conn.send(('fatal', f'local STT model failed to load ({type(error).__name__})'))
                    except (OSError, EOFError):
                        pass
                    return
            try:
                if worker_backend == 'faster-whisper':
                    result = _run_whisper_inference(backend, compute_type, language, bytes(pcm), *prompt)
                    result['model'] = str(snapshot)
                else:
                    backend, result = _run_inference(backend, language, bytes(pcm))
            except STTBlocked as error:
                conn.send(('error', str(error)))
            except Exception as error:  # noqa: BLE001 - the worker must never die on a bad clip
                conn.send(('error', f'local STT failed ({type(error).__name__})'))
            else:
                try:
                    conn.send(('ok', result))
                except (OSError, EOFError):
                    return
    finally:
        conn.close()


_worker_target = _worker_main   # seam: tests inject crashing/sleeping stub targets
_ctx = multiprocessing.get_context('spawn')


class _WorkerGone(STTBlocked):
    """Transport/timeout/death/fatal: the worker must be discarded (and counts toward cooldown)."""


_env_lock = threading.Lock()


class _Worker:
    def __init__(self, snapshot, device=None, backend='mms'):
        self.snapshot = snapshot
        self.backend = backend
        self.idle_ttl_s = _idle_ttl_s()
        self._idle_timer = None
        if device is None and backend == 'faster-whisper':
            free = _free_vram_mb()
            self.device = 'cpu' if (free is not None and free < WHISPER_MIN_FREE_VRAM_MB) else 'auto'
        else:
            self.device = choose_device() if device is None else device    # VRAM admission
        self.parent, child = _ctx.Pipe(duplex=True)
        self.proc = _ctx.Process(target=_worker_target, args=(child, str(snapshot)), daemon=True)
        with _env_lock:      # the spawned child inherits the environment at start: pass device, backend and compute type that way
            old_device = os.environ.get(DEVICE_ENV)
            old_backend = os.environ.get(_WORKER_BACKEND_ENV)
            old_compute = os.environ.get(WHISPER_COMPUTE_ENV)
            os.environ[DEVICE_ENV] = self.device
            os.environ[_WORKER_BACKEND_ENV] = backend
            os.environ[WHISPER_COMPUTE_ENV] = old_compute or 'int8'
            try:
                self.proc.start()
            finally:
                if old_device is None:
                    os.environ.pop(DEVICE_ENV, None)
                else:
                    os.environ[DEVICE_ENV] = old_device
                if old_backend is None:
                    os.environ.pop(_WORKER_BACKEND_ENV, None)
                else:
                    os.environ[_WORKER_BACKEND_ENV] = old_backend
                if old_compute is None:
                    os.environ.pop(WHISPER_COMPUTE_ENV, None)
                else:
                    os.environ[WHISPER_COMPUTE_ENV] = old_compute
        child.close()

    def alive(self):
        return self.proc.exitcode is None

    def _cancel_idle_timer(self):
        timer, self._idle_timer = self._idle_timer, None
        if timer is not None:
            timer.cancel()

    def _arm_idle_timer(self):
        """(Re)start the idle-unload countdown after a successful transcription."""
        self._cancel_idle_timer()
        if not self.idle_ttl_s or not self.idle_ttl_s > 0:
            return
        timer = threading.Timer(self.idle_ttl_s, _idle_expire_worker, args=(self,))
        timer.daemon = True
        self._idle_timer = timer
        timer.start()

    def transcribe(self, language, pcm, prompt=''):
        if not self.alive():
            raise _WorkerGone(f'local STT worker died (exit {self.proc.exitcode}); try again')
        try:
            self.parent.send((language, bytes(pcm), prompt) if prompt else (language, bytes(pcm)))
        except (OSError, EOFError):
            raise _WorkerGone('local STT worker unreachable; try again') from None
        if not self.parent.poll(WORKER_TIMEOUT_S):
            # The worker may still be busy: it is discarded (terminated) by the caller, never reused,
            # so a late reply can never be mistaken for the next request's answer.
            raise _WorkerGone('local STT timed out; try again')
        try:
            status, payload = self.parent.recv()
        except (OSError, EOFError):
            raise _WorkerGone('local STT worker failed mid-transcription; try again') from None
        if status == 'ok':
            return payload
        if status == 'fatal':    # worker-side load failure: the worker exits itself; never reuse it
            raise _WorkerGone(payload)
        raise STTBlocked(payload)

    def shutdown(self):
        try:
            self.parent.close()
        except (OSError, EOFError):
            pass
        # Terminate first: an idle worker needs no grace (its only cleanup is conn.close()),
        # and a busy one must not hold shutdown for a full grace join before being stopped —
        # that delayed every timeout discard by 5 s. Kill escalates if terminate is ignored.
        if self.proc.is_alive():
            self.proc.terminate()
            self.proc.join(5)
        if self.proc.is_alive():
            self.proc.kill()
            self.proc.join(5)


_worker_key = None          # (backend, str(model_ref)) of the live worker; a change forces a respawn


def _idle_ttl_s():
    try:
        return float(os.environ.get(IDLE_TTL_ENV) or 0)
    except (TypeError, ValueError):
        return 0.0


def _idle_expire_worker(worker):
    """Unload `worker` after IDLE_TTL idle seconds. Never disturbs an in-flight request."""
    global _worker, _worker_key
    worker._idle_timer = None
    if not _lock.acquire(blocking=False):
        return                        # a transcription is running; its completion re-arms the timer
    try:
        if _worker is not worker:
            return
        worker.shutdown()
        _worker = None
        _worker_key = None
    finally:
        _lock.release()


def shutdown():
    """Stop the worker if any (idempotent). Safe to call at server shutdown and in tests."""
    global _worker, _worker_key
    with _lock:
        worker, _worker = _worker, None
        _worker_key = None
    if worker is not None:
        worker._cancel_idle_timer()
        worker.shutdown()


atexit.register(shutdown)


def _cooling_down():
    now = time.monotonic()
    while _failures and now - _failures[0] > WORKER_COOLDOWN_S:
        _failures.pop(0)
    return len(_failures) >= WORKER_MAX_FAILURES


def transcribe_pcm(pcm16, language='fr', names=()):
    """Transcribe raw PCM16 mono 16 kHz bytes in the supervised worker. Raises STTBlocked.

    names: the home's device names, for a spoken order (see home_prompt)."""
    if not isinstance(pcm16, (bytes, bytearray)) or not pcm16 or len(pcm16) > MAX_SECONDS * RATE * 2 or len(pcm16) % 2:
        raise STTBlocked(f'push-to-talk clip must be 16 kHz PCM16 mono, at most {MAX_SECONDS} s')
    if language not in ('fr', 'en'):
        raise STTBlocked('language must be fr or en')
    backend, ref = resolve_backend()
    if ref is None:
        raise STTBlocked('Voice is not set up yet. One-time fix: run '
                         '.\\scripts\\setup\\setup.ps1 -WithVoice, then try again.')
    global _worker, _worker_key
    with _lock:
        if _cooling_down():
            raise STTBlocked('local STT worker keeps failing; try again later')
        desired_key = (backend, str(ref))
        worker = _worker
        if worker is not None and (not worker.alive() or _worker_key != desired_key):
            worker.shutdown()
            worker = _worker = None
            _worker_key = None
        if worker is None:
            required_mb = WHISPER_MIN_FREE_RAM_MB if backend == 'faster-whisper' else MIN_FREE_RAM_MB
            free = _free_ram_mb()
            if free is not None and free < required_mb:
                raise STTBlocked(f'local STT needs {required_mb // 1024} GB free RAM '
                                  f'({free // 1024} GB available); close something and try again')
            worker = _worker = _Worker(ref, backend=backend)
            _worker_key = desired_key
        try:
            result = worker.transcribe(language, pcm16, home_prompt(names, language) if backend == 'faster-whisper' else '')
        except _WorkerGone:
            _failures.append(time.monotonic())
            worker._cancel_idle_timer()
            worker.shutdown()        # never reuse a timed-out, dead or fatally failed worker
            if _worker is worker:
                _worker = None
                _worker_key = None
            raise
        else:
            _failures.clear()
            worker._arm_idle_timer()
            return result


def prewarm():
    """Spawn a background daemon thread to warm up the local STT worker."""
    if os.environ.get('OB_STT_WARMUP') == '0' or not available():
        return None

    def _run():
        try:
            transcribe_pcm(b'\x00\x01' * 8000, 'fr')
        except Exception:  # noqa: BLE001, S110 - warmup is best-effort; a cold first clip still works
            pass

    t = threading.Thread(target=_run, name='stt-prewarm', daemon=True)
    t.start()
    return t


def _join_stream(stream):
    try:
        return b''.join(bytes(piece) for piece in stream)
    except (TypeError, ValueError):
        raise STTBlocked('stream must be PCM16 bytes pieces') from None


def _split_chunks(data, chunk_seconds):
    try:
        size = int(float(chunk_seconds) * RATE * 2)
    except (TypeError, ValueError):
        size = 0
    if size <= 0:
        raise STTBlocked('chunk_seconds must be positive')
    size = min(size, MAX_SECONDS * RATE * 2)     # a slice can never exceed what the worker accepts
    return [data[i:i + size] for i in range(0, len(data), size)]


def transcribe_chunks(stream, language='fr', chunk_seconds=20):
    """Transcribe a streamed clip: join the pieces, re-split into chunk_seconds slices,
    transcribe each in order through the supervised worker and merge the transcripts.
    Raises STTBlocked on empty/odd-length input, a bad language or a non-positive chunk size."""
    if language not in ('fr', 'en'):
        raise STTBlocked('language must be fr or en')
    data = _join_stream(stream)
    if not data or len(data) % 2:
        raise STTBlocked('stream must be non-empty 16 kHz PCM16 mono')
    pieces = _split_chunks(data, chunk_seconds)
    chunks = []
    parts = []
    for index, piece in enumerate(pieces):
        result = transcribe_pcm(piece, language=language)
        entry = dict(result)
        entry['chunk_index'] = index
        entry['is_final'] = index == len(pieces) - 1
        chunks.append(entry)
        text = (result.get('transcript') or '').strip()
        if text:
            parts.append(text)
    last = chunks[-1]
    return {'transcript': ' '.join(parts), 'model': last.get('model'),
            'language': language, 'seconds': round(len(data) / 2 / RATE, 1),
            'backend': last.get('backend'), 'chunks': chunks}


def transcribe_stream(stream, language='fr', chunk_seconds=20):
    """Generator form of transcribe_chunks: yields one cumulative dict per slice as it completes,
    with chunk_index, cumulative_transcript and is_final set on each yield."""
    if language not in ('fr', 'en'):
        raise STTBlocked('language must be fr or en')
    data = _join_stream(stream)
    if not data or len(data) % 2:
        raise STTBlocked('stream must be non-empty 16 kHz PCM16 mono')
    pieces = _split_chunks(data, chunk_seconds)
    parts = []
    for index, piece in enumerate(pieces):
        result = transcribe_pcm(piece, language=language)
        text = (result.get('transcript') or '').strip()
        if text:
            parts.append(text)
        yield {**result, 'chunk_index': index, 'cumulative_transcript': ' '.join(parts),
               'is_final': index == len(pieces) - 1}
