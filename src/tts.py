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
"""
from __future__ import annotations

import hashlib
import io
import os
import re
import subprocess
import sys
import threading
import wave
from pathlib import Path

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
    model, config = voice_paths(lang)
    if not (model.exists() and config.exists()):
        return False
    try:
        _piper_module()
    except ImportError:
        return False
    return True


def download_voice(lang: str, timeout=240) -> dict:
    """Fetch one Piper voice (model + config) into the local voice folder. Explicit owner action."""
    import urllib.request
    if lang not in VOICES:
        raise TTSError('unknown language')
    spec = VOICES[lang]
    model, config = voice_paths(lang)
    voices_dir().mkdir(parents=True, exist_ok=True)
    for url, target in ((spec['base'] + '.onnx', model), (spec['base'] + '.onnx.json', config)):
        if target.exists() and target.stat().st_size > 0:
            continue
        tmp = target.with_suffix(target.suffix + '.part')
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
            try:
                tmp.unlink()
            except OSError:
                pass
            raise TTSError('download failed: %s' % error) from None
        tmp.replace(target)
    return {'lang': lang, 'voice': spec['id'], 'bytes': model.stat().st_size}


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


def _sapi_wav(text: str, lang: str) -> bytes:
    """Windows SAPI through PowerShell. Works on a stock Windows install with no model download."""
    if sys.platform != 'win32':
        raise TTSError('no offline voice on this system')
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
        "$pick = $null\n"
        "foreach ($v in $s.GetInstalledVoices()) { if ($v.VoiceInfo.Culture.Name -eq $Culture) { $pick = $v.VoiceInfo.Name; break } }\n"
        "if ($pick) { $s.SelectVoice($pick) }\n"
        "$s.Rate = 0\n"
        "$s.Volume = 100\n"
        "$s.SetOutputToWaveFile($OutFile)\n"
        "$s.Speak([IO.File]::ReadAllText($TextFile, [Text.Encoding]::UTF8))\n"
        "$s.Dispose()\n",
        encoding='utf-8')
    try:
        result = subprocess.run(
            [powershell, '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(script),
             '-TextFile', str(txt), '-OutFile', str(out), '-Culture', VOICES[lang]['sapi_culture']],
            capture_output=True, timeout=45)
        if result.returncode != 0 or not out.exists() or out.stat().st_size < 1000:
            raise TTSError('Windows speech engine refused the text')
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
    return 'sapi' if sys.platform == 'win32' else ''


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
    if cached.exists() and cached.stat().st_size > 1000:
        return {'wav': cached.read_bytes(), 'engine': engine, 'lang': lang, 'text': text, 'cached': True}
    with _PIPER_LOCK:
        if engine == 'piper':
            try:
                wav = _PIPER.wav(text, lang)
            except Exception as error:  # noqa: BLE001 - a broken model must not silence the alert
                if sys.platform == 'win32':
                    engine, wav = 'sapi', _sapi_wav(text, lang)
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
        out['languages'][lang] = {
            'voice': spec['id'],
            'label': spec['label'],
            'installed': piper_available(lang),
            'bytes': model.stat().st_size if model.exists() else 0,
            'engine': 'piper' if piper_available(lang) else ('sapi' if sys.platform == 'win32' else 'none'),
        }
    try:
        files = list(cache_dir().glob('*.wav'))
        out['cache_files'] = len(files)
        out['cache_bytes'] = sum(p.stat().st_size for p in files)
    except OSError:
        out['cache_files'], out['cache_bytes'] = 0, 0
    return out
