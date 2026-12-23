# SPDX-License-Identifier: AGPL-3.0-only
"""Local text-to-speech for spoken alerts (French and English).

Two engines, tried in this order:

1. **Piper** (https://github.com/rhasspy/piper), a small neural model that runs on the CPU. One voice is about
   63 MB on disk, needs no account, no GPU and no internet once the voice file is present. French uses
   `fr_FR-siwis-medium`, English uses `en_US-amy-medium`. This is the voice used when it is installed.
2. **Windows SAPI** through `System.Speech` (PowerShell), which ships with Windows. Lower quality, but always
   available offline, so an alert is never silent.

Voices live in `%LOCALAPPDATA%/OpenBridge/tts/voices` (or `~/.local/share/OpenBridge/tts/voices`). Generated
audio is cached in `cache/` so a repeated alert is instant. Nothing is sent anywhere: synthesis happens on
this PC. The PC player in `src.voice` plays the WAV (the air page no longer does), and the Companion app speaks
with its own Android engine.

The default language follows the PC (`detect_default_lang`): a French Windows or locale speaks French, an
English one speaks English, anything else falls back to French. `ensure_voice` downloads the matching Piper
voice when it is missing, so a fresh install speaks in the PC's language with nothing to click.
"""
from __future__ import annotations

import array
import hashlib
import io
import json
import logging
import os
import re
import subprocess
import sys
import threading
import time
import wave
from pathlib import Path

_log = logging.getLogger('openbridge.tts')

LANGS = ('fr', 'en')
MAX_TEXT = 400
CACHE_MAX_FILES = 200
CACHE_MAX_BYTES = 60 * 1024 * 1024

# One light voice per language. Both are "medium" Piper voices: natural enough for an alert, small enough to
# download in seconds and to run on a laptop CPU.
VOICES = {
    'fr': {
        'id': 'fr_FR-siwis-medium',
        'label': 'Siwis',
        'base': 'https://huggingface.co/rhasspy/piper-voices/resolve/main/fr/fr_FR/siwis/medium/fr_FR-siwis-medium',
        'bytes': 63_800_000,
        'sapi_culture': 'fr-FR',
    },
    'en': {
        'id': 'en_US-amy-medium',
        'label': 'Amy',
        'base': 'https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/amy/medium/en_US-amy-medium',
        'bytes': 63_200_000,
        'sapi_culture': 'en-US',
    },
}

_CONTROL = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]')

# Windows primary language ids (LANGID & 0x3FF) for the languages OpenBridge speaks.
_WINDOWS_PRIMARY_LANGS = {0x09: 'en', 0x0C: 'fr'}


def _windows_primary_lang() -> str:
    """Primary language of the Windows UI language ('fr', 'en', '' when unknown or not Windows)."""
    if sys.platform != 'win32':
        return ''
    try:
        import ctypes
        langid = ctypes.windll.kernel32.GetUserDefaultUILanguage()
    except Exception:  # noqa: BLE001 - a detection helper must never break startup
        return ''
    return _WINDOWS_PRIMARY_LANGS.get(langid & 0x3FF, '')


def detect_default_lang() -> str:
    """The voice language of this PC: locale first, then the Windows UI language, then French.

    Reads LC_ALL/LC_MESSAGES/LANG (POSIX locales and `fr_FR.UTF-8`-style values, Windows shells included;
    a neutral `C`/`POSIX` value counts as no opinion), then the Windows UI language. An unknown or
    unsupported language falls back to 'fr', the product default, so the voice language is always one of
    LANGS and this helper never raises.

    Known limit: under a Windows service running as SYSTEM (session 0), the UI language is the system
    profile's, not the signed-in user's. A saved voice choice (the settings page) always wins over this
    detection, so one explicit choice fixes it for good.
    """
    tag = ''
    for name in ('LC_ALL', 'LC_MESSAGES', 'LANG'):
        value = os.environ.get(name, '').strip()
        if not value:
            continue
        # 'C' / 'POSIX' locales mean "no opinion" (Git Bash, MSYS2, CI, services), not a language.
        primary = value.lower().replace('_', '-').split('-')[0].split('.')[0].split('@')[0].strip()
        if primary in ('', 'c', 'posix'):
            continue
        tag = value
        break
    if not tag:
        tag = _windows_primary_lang()
    if not tag:
        try:
            import locale
            raw = (locale.getlocale()[0] or '').lower()
        except Exception:  # noqa: BLE001 - detection must never break startup
            raw = ''
        # On Windows getlocale() returns full names ('English_United States'), not ISO codes.
        if raw.startswith('french'):
            tag = 'fr'
        elif raw.startswith('english'):
            tag = 'en'
        else:
            tag = raw
    primary = tag.lower().replace('_', '-').split('-')[0].split('.')[0].split('@')[0].strip()
    return primary if primary in LANGS else 'fr'


class TTSError(RuntimeError):
    """No engine could speak this text on this machine."""


def _root() -> Path:
    base = os.environ.get('LOCALAPPDATA') or os.environ.get('XDG_DATA_HOME') or str(Path.home() / '.local' / 'share')
    return Path(base) / 'OpenBridge' / 'tts'


def voices_dir() -> Path:
    return _root() / 'voices'


def cache_dir() -> Path:
    return _root() / 'cache'


def clean_text(text) -> str:
    """One short spoken sentence: no control characters, bounded length. Refuses empty text."""
    if not isinstance(text, str):
        raise TTSError('text must be a string')
    text = ' '.join(_CONTROL.sub(' ', text).split())
    if not text:
        raise TTSError('nothing to say')
    if len(text) > MAX_TEXT:
        text = text[:MAX_TEXT].rsplit(' ', 1)[0] + '.'
    return text


def voice_paths(lang: str):
    spec = VOICES[lang]
    base = voices_dir() / spec['id']
    return base.with_suffix('.onnx'), base.with_suffix('.onnx.json')


def _piper_module():
    """The piper-tts library module, across its rename: piper-tts >= 1.9 ships `piper_tts`
    (the old `piper` name is deprecated there and removed in 2.0); 1.8 only has `piper`."""
    try:
        import piper_tts
        return piper_tts
    except ImportError:
        import piper
        return piper


def piper_available(lang: str) -> bool:
    if lang not in VOICES:
        return False
    if not _voice_files_ok(lang):
        return False
    try:
        _piper_module()
    except ImportError:
        return False
    return True


_DOWNLOAD_LOCKS = {}
_DOWNLOAD_LOCKS_GUARD = threading.Lock()


def _download_lock(lang: str) -> threading.Lock:
    with _DOWNLOAD_LOCKS_GUARD:
        return _DOWNLOAD_LOCKS.setdefault(lang, threading.Lock())


# A Piper voice config is a JSON object with these structural keys; anything else is not a voice config.
_PIPER_CONFIG_KEYS = ('audio', 'phoneme_id_map')
# The .onnx model must be near its published size: a portal error page is a few KB, a truncated
# download stops short. The spec sizes are rounded, hence the tolerance instead of an exact match.
_MODEL_SIZE_TOLERANCE = 0.9


def _file_ok(target: Path, is_config: bool, lang: str = None) -> bool:
    """One voice file is trustworthy: present, plausibly sized, and (for the config) a real Piper config.

    A captive portal or a killed download can leave a non-empty error page behind; size > 0 alone would
    trust it forever, so the config must parse with Piper's structural keys and the model must reach
    near its published size.
    """
    try:
        if not target.is_file():
            return False
        size = target.stat().st_size
        if size <= 0:
            return False
        if lang in VOICES and not is_config and size < VOICES[lang]['bytes'] * _MODEL_SIZE_TOLERANCE:
            return False
        if not is_config:
            return True
        parsed = json.loads(target.read_text(encoding='utf-8'))
        return isinstance(parsed, dict) and all(isinstance(parsed.get(key), dict) for key in _PIPER_CONFIG_KEYS)
    except (OSError, ValueError):
        return False


def download_voice(lang: str, timeout=240) -> dict:
    """Fetch one Piper voice (model + config) into the local voice folder.

    Serialized per language: the automatic warm-up download and a manual install from the page can
    never write the same files at the same time (on Windows that race is a sharing violation, WinError 32).
    Other languages are unaffected and keep their own lock.
    """
    if lang not in VOICES:
        raise TTSError('unknown language')
    with _download_lock(lang):
        return _download_voice_locked(lang, timeout=timeout)


def _download_voice_locked(lang: str, timeout=240) -> dict:
    """The download itself; callers hold the per-language lock (see download_voice).

    Both files are fetched and validated before either is promoted: promoting the model first would
    let a captive-portal page poison it forever (the retry would skip it as "present" while the
    config download keeps failing validation).
    """
    import urllib.request
    spec = VOICES[lang]
    model, config = voice_paths(lang)
    voices_dir().mkdir(parents=True, exist_ok=True)
    # Stale partials: this process's own right away, anyone's after a day (a killed download's litter).
    own_stamp = '.%d-' % os.getpid()
    for stale in voices_dir().glob(spec['id'] + '*.part'):
        try:
            if own_stamp in stale.name or stale.stat().st_mtime < time.time() - 86400:
                stale.unlink()
        except OSError:
            pass
    stamp = '%d-%d' % (os.getpid(), threading.get_ident())
    pending = []          # (tmp, target) fetched and validated, not yet promoted
    try:
        # Config first: it is small and its validation gates the big model download.
        for url, target, is_config in ((spec['base'] + '.onnx.json', config, True), (spec['base'] + '.onnx', model, False)):
            if _file_ok(target, is_config, lang):
                continue
            tmp = target.with_name(target.name + '.' + stamp + '.part')
            pending.append((tmp, target))
            # Voice files are downloads, not authenticated API calls. Redirects are followed on
            # purpose here because voice hosts commonly redirect to a CDN. Every API opener refuses them.
            request = urllib.request.Request(url, headers={'User-Agent': 'OpenBridge/tts'})
            try:
                with urllib.request.urlopen(request, timeout=timeout) as response, open(tmp, 'wb') as out:
                    while True:
                        chunk = response.read(262_144)
                        if not chunk:
                            break
                        out.write(chunk)
            except OSError as error:
                _log.warning('voice download for %s failed: %s', lang, error)
                raise TTSError('download failed: %s' % error) from None
            if not _file_ok(tmp, is_config, lang):   # never promote a truncated or non-voice download
                _log.warning('voice download for %s rejected: invalid %s file', lang, target.name)
                raise TTSError('downloaded voice file is invalid: %s' % target.name)
    except BaseException:
        for tmp, _target in pending:
            try:
                tmp.unlink()
            except OSError:
                pass
        raise
    for index, (tmp, target) in enumerate(pending):
        try:
            tmp.replace(target)
        except OSError as error:      # e.g. antivirus briefly locking the fresh file on Windows
            for left_tmp, _left_target in pending[index:]:    # no orphaned .part (up to ~63 MB) left behind
                try:
                    left_tmp.unlink()
                except OSError:
                    pass
            _log.warning('voice install for %s could not promote %s: %s', lang, target.name, error)
            raise TTSError('could not install voice file %s: %s' % (target.name, error)) from None
    return {'lang': lang, 'voice': spec['id'], 'bytes': model.stat().st_size}


def _voice_files_ok(lang: str) -> bool:
    model, config = voice_paths(lang)
    return _file_ok(model, False, lang) and _file_ok(config, True, lang)


def ensure_voice(lang: str, timeout=240) -> bool:
    """Make sure the Piper voice for `lang` is on disk, downloading it when missing. Never raises.

    Returns True when both voice files are present and valid afterwards. The presence check runs
    outside any lock, so an already-installed language B is never held up by a slow download of
    language A; serialize-or-skip lives inside download_voice, per language. A download failure
    (offline PC, blocked host) returns False and leaves the SAPI fallback in charge, so an alert is
    never silenced by this.
    """
    if lang not in VOICES:
        return False
    try:
        if _voice_files_ok(lang):
            return True
        download_voice(lang, timeout=timeout)
        return _voice_files_ok(lang)
    except Exception as error:  # noqa: BLE001 - automation must fail soft, the SAPI voice still speaks
        _log.warning('voice install for %s failed: %s', lang, error)
        return False


class _Piper:
    """Loaded Piper voices, one per language, kept in memory (about 70 MB each) after first use."""

    def __init__(self):
        self._lock = threading.Lock()
        self._voices = {}

    def voice(self, lang: str):
        with self._lock:
            if lang in self._voices:
                return self._voices[lang]
            PiperVoice = _piper_module().PiperVoice
            model, _ = voice_paths(lang)
            loaded = PiperVoice.load(str(model))
            self._voices[lang] = loaded
            return loaded

    def wav(self, text: str, lang: str) -> bytes:
        voice = self.voice(lang)
        buffer = io.BytesIO()
        with wave.open(buffer, 'wb') as handle:
            voice.synthesize_wav(text, handle)
        return buffer.getvalue()


_PIPER = _Piper()
_PIPER_LOCK = threading.Lock()      # synthesis is CPU-bound; one sentence at a time
_SAPI_MISSING_LANGS: set[str] = set()


def _sapi_wav(text: str, lang: str) -> bytes:
    """Windows SAPI through PowerShell. Works on a stock Windows install with no model download."""
    if sys.platform != 'win32':
        raise TTSError('no offline voice on this system')
    culture = VOICES[lang]['sapi_culture']
    powershell = os.environ.get('SystemRoot', r'C:\Windows') + r'\System32\WindowsPowerShell\v1.0\powershell.exe'
    work = cache_dir() / 'sapi'
    work.mkdir(parents=True, exist_ok=True)
    stamp = '%d-%d' % (os.getpid(), threading.get_ident())
    txt = work / ('say-%s.txt' % stamp)
    out = work / ('say-%s.wav' % stamp)
    script = work / 'sapi.ps1'
    txt.write_text(text, encoding='utf-8')
    script.write_text(
        "param([string]$TextFile,[string]$OutFile,[string]$Culture)\n"
        "Add-Type -AssemblyName System.Speech\n"
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer\n"
        "$lang = ($Culture -split '-')[0]\n"
        "$voices = @($s.GetInstalledVoices() | Where-Object { $_.Enabled })\n"
        "$pick = $null\n"
        "foreach ($v in $voices) { if ($v.VoiceInfo.Culture.Name -eq $Culture) { $pick = $v.VoiceInfo.Name; break } }\n"
        "if (-not $pick) { foreach ($v in $voices) { if ($v.VoiceInfo.Culture.Name -like \"$lang-*\" -or $v.VoiceInfo.Culture.Name -eq $lang) { $pick = $v.VoiceInfo.Name; break } } }\n"
        "if (-not $pick) {\n"
        "  $s.Dispose()\n"
        "  [Console]::Error.WriteLine(\"NO_SAPI_VOICE:$Culture\")\n"
        "  exit 3\n"
        "}\n"
        "$s.SelectVoice($pick)\n"
        "$s.Rate = 0\n"
        "$s.Volume = 100\n"
        "$s.SetOutputToWaveFile($OutFile)\n"
        "$s.Speak([IO.File]::ReadAllText($TextFile, [Text.Encoding]::UTF8))\n"
        "$s.Dispose()\n",
        encoding='utf-8')
    try:
        result = subprocess.run(
            [powershell, '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(script),
             '-TextFile', str(txt), '-OutFile', str(out), '-Culture', culture],
            capture_output=True, timeout=45)
        stderr = (
            result.stderr.decode('utf-8', errors='replace')
            if isinstance(result.stderr, (bytes, bytearray))
            else (result.stderr or '')
        )
        if result.returncode == 3 or 'NO_SAPI_VOICE' in stderr:
            _SAPI_MISSING_LANGS.add(lang)
            raise TTSError(
                f'No Windows SAPI voice installed for {lang} ({culture}); '
                f'install Piper {VOICES[lang]["id"]} or use browser speech'
            )
        if result.returncode != 0 or not out.exists() or out.stat().st_size < 1000:
            raise TTSError('Windows speech engine refused the text')
        _SAPI_MISSING_LANGS.discard(lang)
        return out.read_bytes()
    except (OSError, subprocess.SubprocessError) as error:
        raise TTSError('Windows speech engine unavailable: %s' % error) from None
    finally:
        for path in (txt, out):
            try:
                path.unlink()
            except OSError:
                pass


def _cache_key(text: str, lang: str, engine: str) -> str:
    return hashlib.sha256(('%s|%s|%s' % (lang, engine, text)).encode('utf-8')).hexdigest()[:40]


def _prune_cache() -> None:
    folder = cache_dir()
    try:
        files = sorted((p for p in folder.glob('*.wav')), key=lambda p: p.stat().st_mtime)
    except OSError:
        return
    total = sum(p.stat().st_size for p in files)
    while files and (len(files) > CACHE_MAX_FILES or total > CACHE_MAX_BYTES):
        old = files.pop(0)
        try:
            total -= old.stat().st_size
            old.unlink()
        except OSError:
            pass


def warm(lang: str) -> str:
    """Load the Piper voice now, so the first alert does not pay the model load (about 2 s on a CPU)."""
    if lang not in VOICES:
        return ''
    try:
        if piper_available(lang):
            _PIPER.voice(lang)
            return 'piper'
    except Exception:  # noqa: BLE001 - a broken model must not block the server at startup
        return ''
    return 'sapi' if (sys.platform == 'win32' and lang not in _SAPI_MISSING_LANGS) else ''


def synthesize(text, lang='fr') -> dict:
    """Return {'wav': bytes, 'engine': 'piper'|'sapi', 'lang', 'text', 'cached': bool} for one short sentence."""
    text = clean_text(text)
    lang = lang if lang in LANGS else 'fr'
    folder = cache_dir()
    folder.mkdir(parents=True, exist_ok=True)
    engine = 'piper' if piper_available(lang) else ('sapi' if sys.platform == 'win32' else '')
    if not engine:
        raise TTSError('no local voice for %s: install the Piper voice' % lang)
    cached = folder / (_cache_key(text, lang, engine) + '.wav')
    if cached.exists() and cached.stat().st_size > 1000 and not (engine == 'sapi' and lang in _SAPI_MISSING_LANGS):
        return {'wav': cached.read_bytes(), 'engine': engine, 'lang': lang, 'text': text, 'cached': True}
    with _PIPER_LOCK:
        if engine == 'piper':
            try:
                wav = _PIPER.wav(text, lang)
            except Exception as error:  # noqa: BLE001 - a broken model must not silence the alert
                if sys.platform == 'win32':
                    engine, wav = 'sapi', _sapi_wav(text, lang)
                    # Recompute the cache path for the fallback engine: SAPI audio must never be
                    # stored under the Piper cache key (it would poison later Piper cache hits).
                    cached = folder / (_cache_key(text, lang, 'sapi') + '.wav')
                else:
                    raise TTSError('speech synthesis failed: %s' % error) from None
        else:
            wav = _sapi_wav(text, lang)
    try:
        cached.write_bytes(wav)
        _prune_cache()
    except OSError:
        pass
    return {'wav': wav, 'engine': engine, 'lang': lang, 'text': text, 'cached': False}


def status() -> dict:
    out = {'languages': {}, 'cache': str(cache_dir()), 'voices': str(voices_dir())}
    for lang, spec in VOICES.items():
        model, _ = voice_paths(lang)
        has_piper = piper_available(lang)
        has_sapi = sys.platform == 'win32' and lang not in _SAPI_MISSING_LANGS
        out['languages'][lang] = {
            'voice': spec['id'],
            'label': spec['label'],
            'installed': has_piper,
            'bytes': model.stat().st_size if model.exists() else 0,
            'engine': 'piper' if has_piper else ('sapi' if has_sapi else 'none'),
        }
    try:
        files = list(cache_dir().glob('*.wav'))
        out['cache_files'] = len(files)
        out['cache_bytes'] = sum(p.stat().st_size for p in files)
    except OSError:
        out['cache_files'], out['cache_bytes'] = 0, 0
    return out


_SENTENCE_SPLIT = re.compile(r'(?<=[.!?;:])\s+')
_CLAUSE_SPLIT = re.compile(r'(?<=,)\s+')
_LINE_CONTROL = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]')

KOKORO_VOICES = {
    'fr': ('ff_siwis', 'fr-fr'),
    'en': ('af_heart', 'en-us'),
}


def kokoro_paths() -> tuple[Path, Path]:
    model_env = os.environ.get('OPENBRIDGE_KOKORO_MODEL')
    voices_env = os.environ.get('OPENBRIDGE_KOKORO_VOICES')
    base = voices_dir() / 'kokoro'
    model = Path(model_env) if model_env else base / 'kokoro-v1.0.onnx'
    voices = Path(voices_env) if voices_env else base / 'voices-v1.0.bin'
    return model, voices


def kokoro_available(lang: str) -> bool:
    if lang not in KOKORO_VOICES:
        return False
    model, voices = kokoro_paths()
    if not (model.is_file() and voices.is_file()):
        return False
    try:
        import kokoro_onnx  # noqa: F401
    except ImportError:
        return False
    return True


class _Kokoro:
    """Optional local Kokoro ONNX engine (loaded lazily only when installed)."""

    def __init__(self):
        self._lock = threading.Lock()
        self._engine = None

    def engine(self):
        with self._lock:
            if self._engine is not None:
                return self._engine
            from kokoro_onnx import Kokoro
            model, voices = kokoro_paths()
            self._engine = Kokoro(str(model), str(voices))
            return self._engine

    def wav(self, text: str, lang: str) -> bytes:
        voice_id, kokoro_lang = KOKORO_VOICES.get(lang, KOKORO_VOICES['fr'])
        samples, sample_rate = self.engine().create(text, voice=voice_id, speed=1.0, lang=kokoro_lang)
        pcm = array.array('h', (max(-32768, min(32767, int(float(s) * 32767.0))) for s in samples))
        if sys.byteorder == 'big':
            pcm.byteswap()
        buffer = io.BytesIO()
        with wave.open(buffer, 'wb') as handle:
            handle.setnchannels(1)
            handle.setsampwidth(2)
            handle.setframerate(int(sample_rate))
            handle.writeframes(pcm.tobytes())
        return buffer.getvalue()


_KOKORO = _Kokoro()
_CUSTOM_BACKENDS: dict[str, tuple[object, object]] = {}


def register_backend(name: str, synth_fn, available_fn=None) -> None:
    """Register a pluggable TTS backend for `synthesize_stream`."""
    if not name or not callable(synth_fn):
        raise ValueError('backend requires a non-empty name and callable synth_fn')
    _CUSTOM_BACKENDS[name] = (synth_fn, available_fn)


def unregister_backend(name: str) -> None:
    """Remove a previously registered custom TTS backend."""
    _CUSTOM_BACKENDS.pop(name, None)


def _wrap_clause(clause: str, max_chunk_chars: int) -> list[str]:
    if len(clause) <= max_chunk_chars:
        return [clause]
    parts: list[str] = []
    for sub in _CLAUSE_SPLIT.split(clause):
        sub = sub.strip()
        if not sub:
            continue
        if len(sub) <= max_chunk_chars:
            parts.append(sub)
            continue
        words = sub.split()
        current = ''
        for word in words:
            candidate = (current + ' ' + word).strip() if current else word
            if len(candidate) <= max_chunk_chars or not current:
                current = candidate
            else:
                parts.append(current)
                current = word
        if current:
            parts.append(current)
    return parts


def split_clauses(text, max_chunk_chars: int = 140) -> list[str]:
    """Split text into sentence/clause chunks for low-latency first-byte TTS streaming."""
    if not isinstance(text, str):
        raise TTSError('text must be a string')
    limit = max(20, min(MAX_TEXT, int(max_chunk_chars)))
    cleaned = _LINE_CONTROL.sub(' ', text)
    clauses: list[str] = []
    for line in cleaned.splitlines():
        normalized = ' '.join(line.split())
        if not normalized:
            continue
        for sentence in _SENTENCE_SPLIT.split(normalized):
            sentence = sentence.strip()
            if not sentence:
                continue
            clauses.extend(_wrap_clause(sentence, limit))
    if not clauses:
        raise TTSError('nothing to say')
    return clauses


def _synthesize_clause(clause: str, lang: str, backend: str = 'auto') -> dict:
    if backend in _CUSTOM_BACKENDS:
        fn, avail = _CUSTOM_BACKENDS[backend]
        if avail is not None and not avail(lang):
            raise TTSError('backend %s unavailable for %s' % (backend, lang))
        result = fn(clause, lang)
        if isinstance(result, bytes):
            return {'wav': result, 'engine': backend, 'lang': lang, 'text': clause, 'cached': False}
        return dict(result)

    if backend == 'kokoro' or (backend == 'auto' and kokoro_available(lang)):
        folder = cache_dir()
        folder.mkdir(parents=True, exist_ok=True)
        cached = folder / (_cache_key(clause, lang, 'kokoro') + '.wav')
        if cached.exists() and cached.stat().st_size > 1000:
            return {'wav': cached.read_bytes(), 'engine': 'kokoro', 'lang': lang, 'text': clause, 'cached': True}
        try:
            with _PIPER_LOCK:
                wav = _KOKORO.wav(clause, lang)
            try:
                cached.write_bytes(wav)
                _prune_cache()
            except OSError:
                pass
            return {'wav': wav, 'engine': 'kokoro', 'lang': lang, 'text': clause, 'cached': False}
        except Exception as error:  # noqa: BLE001 - fall back to piper/sapi in auto mode
            if backend == 'kokoro':
                raise TTSError('kokoro synthesis failed: %s' % error) from None

    if backend == 'sapi':
        wav = _sapi_wav(clause, lang)
        return {'wav': wav, 'engine': 'sapi', 'lang': lang, 'text': clause, 'cached': False}

    if backend == 'piper' and not piper_available(lang):
        raise TTSError('piper voice unavailable for %s' % lang)

    return synthesize(clause, lang=lang)


def synthesize_stream(text, lang='fr', backend='auto', synth_fn=None, max_chunk_chars: int = 140):
    """Stream synthesized WAV chunks sentence-by-sentence for low-latency playback.

    Keeps `synthesize()` intact while supporting pluggable backends (`kokoro`, `piper`, `sapi`,
    or any custom backend registered via `register_backend`).
    """
    clauses = split_clauses(text, max_chunk_chars=max_chunk_chars)
    language = lang if lang in LANGS else 'fr'
    total = len(clauses)

    def _generate():
        for index, clause in enumerate(clauses):
            if synth_fn is not None:
                raw = synth_fn(clause, language)
                result = {'wav': raw, 'engine': backend, 'lang': language, 'text': clause, 'cached': False} \
                    if isinstance(raw, bytes) else dict(raw)
            else:
                result = _synthesize_clause(clause, language, backend=backend)
            yield {
                'wav': result['wav'],
                'engine': result.get('engine', backend),
                'lang': result.get('lang', language),
                'text': clause,
                'cached': bool(result.get('cached', False)),
                'index': index,
                'total': total,
                'final': index == total - 1,
            }

    return _generate()
