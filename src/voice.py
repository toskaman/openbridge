# SPDX-License-Identifier: AGPL-3.0-only
"""The PC voice: a small local audio player owned by the OpenBridge process.

The air-quality page is only a remote control. It saves the on/off switch, the automatic-announcement switch, the
volume and the interface language here, and the OpenBridge process speaks the alert sentences itself. The voice
therefore keeps working when the browser page is closed.

Synthesis stays local (`src.tts`: Piper when installed, Windows SAPI otherwise). Playback uses the PC speaker
through the Windows standard library (`winsound`) or the usual local command on macOS/Linux (`afplay`, `paplay`,
`aplay`, `ffplay`). Nothing is sent to a cloud, and no audio is recorded.
"""
from __future__ import annotations

import array
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import wave
from collections import deque
from pathlib import Path

from src import tts

DEFAULT_CONFIG = {
    'enabled': True,      # the PC may speak at all
    'auto': True,         # automatic air-quality alerts; explicit tests and answers are separate
    'volume': 80,         # software volume, 0 to 100
    'lang': 'fr',         # last interface language, so the voice works with the page closed
}


def _config_path() -> Path:
    base = os.environ.get('LOCALAPPDATA') or os.environ.get('XDG_CONFIG_HOME') or str(Path.home() / '.config')
    return Path(base) / 'OpenBridge' / 'voice.json'


def load_config(path=None) -> dict:
    """Stored settings, completed with defaults; an unreadable file never silences the voice."""
    config = dict(DEFAULT_CONFIG)
    target = Path(path) if path else _config_path()
    try:
        stored = json.loads(target.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return config
    if not isinstance(stored, dict):
        return config
    for key in ('enabled', 'auto'):
        if isinstance(stored.get(key), bool):
            config[key] = stored[key]
    value = stored.get('volume')
    if isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= 100:
        config['volume'] = value
    if stored.get('lang') in tts.LANGS:
        config['lang'] = stored['lang']
    return config


def save_config(config: dict, path=None) -> dict:
    """Store the four settings atomically. Returns what was written."""
    clean = dict(DEFAULT_CONFIG)
    clean['enabled'] = bool(config.get('enabled', clean['enabled']))
    clean['auto'] = bool(config.get('auto', clean['auto']))
    try:
        volume = int(config.get('volume', clean['volume']))
    except (TypeError, ValueError):
        volume = clean['volume']
    clean['volume'] = max(0, min(100, volume))
    clean['lang'] = config.get('lang') if config.get('lang') in tts.LANGS else clean['lang']
    target = Path(path) if path else _config_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(target.suffix + '.tmp')
    temporary.write_text(json.dumps(clean, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    temporary.replace(target)
    return clean


def scale_wav(wav: bytes, volume: int) -> bytes:
    """Apply a software volume to a PCM WAV. A volume of 100 (or more) returns the bytes unchanged."""
    try:
        volume = int(volume)
    except (TypeError, ValueError):
        volume = 100
    if volume >= 100:
        return wav
    factor = max(0, volume) / 100.0
    try:
        with wave.open(io.BytesIO(wav), 'rb') as source:
            params = source.getparams()
            frames = source.readframes(source.getnframes())
    except (wave.Error, EOFError, TypeError):
        return wav
    if params.sampwidth == 2:
        samples = array.array('h')
        samples.frombytes(frames)
        if sys.byteorder == 'big':
            samples.byteswap()
        for index, value in enumerate(samples):
            samples[index] = int(value * factor)
        if sys.byteorder == 'big':
            samples.byteswap()
        frames = samples.tobytes()
    elif params.sampwidth == 1:
        frames = bytes(max(0, min(255, int((value - 128) * factor) + 128)) for value in frames)
    else:
        return wav
    output = io.BytesIO()
    with wave.open(output, 'wb') as target:
        target.setparams(params)
        target.writeframes(frames)
    return output.getvalue()


class SystemPlayer:
    """Play one WAV on the PC speaker with a local tool. Blocking; `stop()` is safe from another thread."""

    def __init__(self):
        self.name = 'none'
        self._winsound = None
        self._command = None
        self._process = None
        self._lock = threading.Lock()
        if sys.platform == 'win32':
            try:
                import winsound
                self._winsound = winsound
                self.name = 'winsound'
            except ImportError:  # pragma: no cover - stock Windows always has it
                pass
        if self._winsound is None:
            candidates = [('afplay', ['afplay'])]
            if sys.platform != 'darwin':
                candidates = [('paplay', ['paplay']), ('aplay', ['aplay', '-q']),
                              ('ffplay', ['ffplay', '-nodisp', '-autoexit', '-loglevel', 'quiet'])]
            for name, command in candidates:
                found = shutil.which(command[0])
                if found:
                    self.name = name
                    self._command = [found] + command[1:]
                    break

    def available(self) -> bool:
        return self._winsound is not None or self._command is not None

    def play(self, wav: bytes) -> None:
        if self._winsound is not None:
            self._winsound.PlaySound(wav, self._winsound.SND_MEMORY)
            return
        if self._command is None:
            raise RuntimeError('no audio player on this system')
        handle, path = tempfile.mkstemp(prefix='openbridge-voice-', suffix='.wav')
        try:
            with os.fdopen(handle, 'wb') as target:
                target.write(wav)
            with self._lock:
                self._process = subprocess.Popen(self._command + [path], stdout=subprocess.DEVNULL,
                                                 stderr=subprocess.DEVNULL)
            self._process.wait()
        finally:
            with self._lock:
                self._process = None
            try:
                os.unlink(path)
            except OSError:
                pass

    def stop(self) -> None:
        if self._winsound is not None:
            try:
                self._winsound.PlaySound(None, 0)
            except RuntimeError:
                pass
        with self._lock:
            process = self._process
        if process is not None and process.poll() is None:
            try:
                process.terminate()
            except OSError:
                pass


class VoicePlayer:
    """Queue, synthesise and play alert sentences on this PC. One worker keeps the monitor thread free."""

    def __init__(self, config_path=None, synth=None, player=None, clock=time.time):
        self.config_path = Path(config_path) if config_path else _config_path()
        self._configured = self.config_path.exists()
        self.config = load_config(self.config_path)
        self._synth = synth or tts.synthesize
        self._player = player or SystemPlayer()
        self._clock = clock
        self._lock = threading.RLock()
        self._condition = threading.Condition()
        self._queue = deque()
        self._closed = False
        self._generation = 0
        self._speaking = False
        self.last_text = None
        self.last_lang = None
        self.last_at = None
        self.last_error = None
        self._worker = threading.Thread(target=self._run, name='openbridge-voice', daemon=True)
        self._worker.start()

    # ---- speaking ----
    def speak(self, text, lang=None, kind='manual') -> bool:
        """Queue one sentence. Alerts also need `auto`; every sentence needs the voice on and a volume."""
        try:
            text = tts.clean_text(text)
        except tts.TTSError:
            return False
        with self._condition:
            if self._closed:
                return False
            # The queue lock makes the mute and this check one step: a mute cannot slip in between.
            with self._lock:
                config = dict(self.config)
            if not config['enabled'] or config['volume'] <= 0 or (kind == 'alert' and not config['auto']):
                return False
            language = lang if lang in tts.LANGS else config['lang']
            self._queue.append((text, language, kind))
            self._condition.notify()
        return True

    def speak_alerts(self, alerts) -> bool:
        """Speak the sentences of the alerts that the monitor just marked as due."""
        language = self.config['lang']
        queued = False
        for alert in alerts or ():
            say = alert.get('say') or {}
            text = say.get(language) or (alert.get('text') or {}).get(language)
            if text:
                queued = self.speak(text, language, kind='alert') or queued
        return queued

    def _run(self):
        while True:
            with self._condition:
                while not self._queue and not self._closed:
                    self._condition.wait()
                if self._closed:
                    return
                text, language, kind = self._queue.popleft()
                generation = self._generation
            try:
                result = self._synth(text, language)
                with self._lock:
                    config = dict(self.config)
                with self._condition:
                    if self._closed or generation != self._generation:
                        continue
                # A mute during synthesis (or a volume set to zero) drops the sentence before any sound.
                if not config['enabled'] or config['volume'] <= 0 or (kind == 'alert' and not config['auto']):
                    continue
                wav = scale_wav(result['wav'], config['volume'])
                with self._lock:
                    self._speaking = True
                    self.last_text = text
                    self.last_lang = language
                    self.last_at = self._clock()
                self._player.play(wav)
                with self._lock:
                    self.last_error = None
            except Exception as error:  # noqa: BLE001 - a missing voice or speaker must not stop the monitor
                with self._lock:
                    self.last_error = '%s' % (error,)
            finally:
                with self._lock:
                    self._speaking = False

    def stop(self) -> None:
        with self._condition:
            self._generation += 1
            self._queue.clear()
        self._player.stop()
        with self._lock:
            self._speaking = False

    def close(self) -> None:
        with self._condition:
            self._closed = True
            self._queue.clear()
            self._condition.notify_all()
        self._player.stop()
        self._worker.join(timeout=2)

    # ---- settings ----
    def set_settings(self, patch) -> dict:
        if not isinstance(patch, dict):
            raise ValueError('settings must be an object')
        with self._lock:
            merged = dict(self.config)
            for key in ('enabled', 'auto', 'volume', 'lang'):
                if key not in patch:
                    continue
                value = patch[key]
                if key in ('enabled', 'auto'):
                    if not isinstance(value, bool):
                        raise ValueError('%s must be true or false' % key)
                    merged[key] = value
                elif key == 'volume':
                    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 100:
                        raise ValueError('volume must be between 0 and 100')
                    merged['volume'] = int(value)
                else:
                    if value not in tts.LANGS:
                        raise ValueError('lang must be fr or en')
                    merged['lang'] = value
            try:
                self.config = save_config(merged, self.config_path)
            except OSError as error:
                raise ValueError('could not save the voice settings: %s' % error) from None
            self._configured = True
        if not merged['enabled']:
            self.stop()
        return self.status()

    def status(self) -> dict:
        with self._lock:
            return {
                'enabled': self.config['enabled'],
                'auto': self.config['auto'],
                'volume': self.config['volume'],
                'lang': self.config['lang'],
                'configured': self._configured,
                'available': self._player.available(),
                'backend': self._player.name,
                'speaking': self._speaking,
                'last_text': self.last_text,
                'last_lang': self.last_lang,
                'last_at': self.last_at,
                'error': self.last_error,
                'voices': tts.status(),
            }
