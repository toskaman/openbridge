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
import hashlib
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

from . import tts
from .fabric.atomic_write import write_text_atomic

DEFAULT_CONFIG = {
    'enabled': True,      # the PC may speak at all
    'auto': True,         # automatic air-quality alerts; explicit tests and answers are separate
    'volume': 80,         # software volume, 0 to 100
    'lang': 'fr',         # ultimate fallback only; load_config prefers the PC's own detected language
}

# After a boot-time network failure (Wi-Fi not up yet), the background install retries at these delays.
VOICE_INSTALL_RETRY_DELAYS = (30, 120)


def _config_path() -> Path:
    base = os.environ.get('LOCALAPPDATA') or os.environ.get('XDG_CONFIG_HOME') or str(Path.home() / '.config')
    return Path(base) / 'OpenBridge' / 'voice.json'


def settings_lock_path(path=None) -> Path:
    """Lock file for the voice.json read-modify-write, next to the settings file."""
    target = Path(path) if path else _config_path()
    return target.with_name(target.name + '.settings.lock')


class _FileByteLock:
    """One byte in a lock file, held across processes.

    OwnerLease takes it once (non-blocking); SettingsLock waits for the current writer. Keeping the platform
    lock in one place means the speaker and the settings cannot drift apart.
    """

    def __init__(self, path, timeout=0.0):
        self.path = Path(path)
        self.timeout = max(0.0, float(timeout))
        self._handle = None

    def acquire(self) -> bool:
        if self._handle is not None:
            return True
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            handle = open(self.path, 'a+b')
        except OSError:
            return False
        deadline = time.monotonic() + self.timeout
        while True:
            try:
                handle.seek(0, 2)
                if handle.tell() == 0:      # Windows cannot lock past an empty file
                    handle.write(b'0')
                    handle.flush()
                handle.seek(0)
                if sys.platform == 'win32':
                    import msvcrt
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                if time.monotonic() >= deadline:
                    handle.close()
                    return False
                time.sleep(0.02)
                continue
            self._handle = handle
            return True

    def release(self) -> None:
        handle, self._handle = self._handle, None
        if handle is None:
            return
        try:
            handle.seek(0)
            if sys.platform == 'win32':
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        except OSError:
            pass
        finally:
            handle.close()

    def __enter__(self):
        if not self.acquire():
            raise TimeoutError('lock is busy')
        return self

    def __exit__(self, *exc_info):
        self.release()


class OwnerLease(_FileByteLock):
    """One OpenBridge process at a time speaks on this PC.

    Two servers can run side by side (a leftover one, a second port). They share the settings file and the
    speaker; without one owner, both announce the same sensor and the last one to write wins. The first process
    that opens the lock file owns the voice; the next one waits until it exits. The lock follows the settings
    file, so tests with a temporary settings path never contend with each other.
    """

    def __init__(self, path):
        super().__init__(path, timeout=0.0)


class SettingsLock(_FileByteLock):
    """Cross-process lock around one voice.json read-modify-write.

    The owner lease keeps one speaker, but two servers can still save settings at the same time. Without
    this lock, a volume write can read `enabled: true`, then save it back after another server muted the
    voice. Every writer now reads and writes while holding the same OS file lock, so a mute cannot be lost.
    """

    def __init__(self, path, timeout=5.0):
        super().__init__(path, timeout=timeout)


def _clean_settings_patch(patch) -> dict:
    """Validate the four settings before the file is touched."""
    if not isinstance(patch, dict):
        raise ValueError('settings must be an object')
    clean = {}
    for key in ('enabled', 'auto', 'volume', 'lang'):
        if key not in patch:
            continue
        value = patch[key]
        if key in ('enabled', 'auto'):
            if not isinstance(value, bool):
                raise ValueError('%s must be true or false' % key)
            clean[key] = value
        elif key == 'volume':
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 100:
                raise ValueError('volume must be between 0 and 100')
            clean['volume'] = int(value)
        else:
            if value not in tts.LANGS:
                raise ValueError('lang must be fr or en')
            clean['lang'] = value
    return clean


def load_config(path=None) -> dict:
    """Stored settings, completed with defaults; an unreadable file never silences the voice.

    An unsaved language defaults to this PC's detected language, resolved here (first real use) rather
    than frozen at import time; a stored choice always wins.
    """
    config = dict(DEFAULT_CONFIG)
    config['lang'] = tts.detect_default_lang()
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
    clean['lang'] = config.get('lang') if config.get('lang') in tts.LANGS else tts.detect_default_lang()
    target = Path(path) if path else _config_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    write_text_atomic(target, json.dumps(clean, ensure_ascii=False, indent=2) + '\n')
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


def _wav_duration(wav: bytes):
    """Seconds of audio in a WAV bytestring, or None when it does not parse as one."""
    try:
        with wave.open(io.BytesIO(wav), 'rb') as source:
            rate = source.getframerate()
            return source.getnframes() / rate if rate else None
    except (wave.Error, EOFError, TypeError):
        return None


class SystemPlayer:
    """Play one WAV on the PC speaker with a local tool. Blocking; `stop()` is safe from another thread."""

    def __init__(self):
        self.name = 'none'
        self._winsound = None
        self._command = None
        self._process = None
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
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
            self._play_winsound(wav)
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

    def _play_winsound(self, wav: bytes) -> None:
        # Synchronous SND_MEMORY playback cannot be interrupted: stop() blocks until the sound
        # ends on its own (measured: 3.2 s on a 4 s WAV). Play the WAV from a temp file with
        # SND_ASYNC instead (winsound refuses async from memory) and wait out its measured
        # duration on the stop event, so stop() silences it at once. Unparsable WAVs keep the
        # previous synchronous behaviour.
        duration = _wav_duration(wav)
        if duration is None:
            self._winsound.PlaySound(wav, self._winsound.SND_MEMORY)
            return
        handle, path = tempfile.mkstemp(prefix='openbridge-voice-', suffix='.wav')
        try:
            with os.fdopen(handle, 'wb') as target:
                target.write(wav)
            with self._lock:
                self._stop_event.clear()
            self._winsound.PlaySound(path, self._winsound.SND_ASYNC)
            self._stop_event.wait(duration + 0.25)
            if self._stop_event.is_set():
                self._winsound.PlaySound(None, 0)
        finally:
            try:
                os.unlink(path)
            except OSError:
                pass

    def stop(self) -> None:
        self._stop_event.set()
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

    def __init__(self, config_path=None, synth=None, player=None, clock=time.time, vad=None, prepare=True):
        self.config_path = Path(config_path) if config_path else _config_path()
        self._configured = self.config_path.exists()
        self.config = load_config(self.config_path)
        self._stamp = self._mtime()
        self._settings_lock = SettingsLock(settings_lock_path(self.config_path))
        self._lease = OwnerLease(self.config_path.with_name(self.config_path.name + '.lock'))
        # A muted player holds no lease, except while an explicit test sample plays, so another server
        # can take over for alerts.
        self._owner = self._lease.acquire() if self.config['enabled'] else False
        self._test_active = False
        self._synth = synth or tts.synthesize
        self._real_synth = synth is None        # a test fake must not load the real 70 MB voice
        self._warm_enabled = self._real_synth and prepare
        self._player = player or SystemPlayer()
        self._clock = clock
        self._lock = threading.RLock()
        self._condition = threading.Condition()
        self._queue = deque()
        self._closed = False
        self._generation = 0
        self._speaking = False
        self._busy = False
        self._vad = vad
        self._barge_in_count = 0
        self.last_text = None
        self.last_lang = None
        self.last_at = None
        self.last_engine = None
        self.last_voice = None
        self.last_error = None
        self._warm_lang = None
        self._warm_wake = None    # Event that wakes the install thread the moment it must stop
        self._installing = set()       # languages with a voice download currently running
        self._install_errors = {}     # language -> last install failure message (never secrets)
        self._worker = threading.Thread(target=self._run, name='openbridge-voice', daemon=True)
        self._worker.start()
        if self._owner:
            self._warm_voice()

    # ---- speaking ----
    def _mtime(self):
        """Stamp of the settings file: a digest of its bytes, not its timestamp.

        Windows moves a file time in steps of about 16 ms, so two writes in the same step share one mtime and a
        mute could stay unseen until the next write. The file is a hundred bytes; its bytes are the truth.
        """
        try:
            return hashlib.sha256(self.config_path.read_bytes()).digest()
        except OSError:
            return None

    def _reload(self):
        """Adopt a settings change made by another process (the page server, a second instance)."""
        stamp = self._mtime()
        if stamp is None or stamp == self._stamp:
            return
        self._stamp = stamp
        config = load_config(self.config_path)
        with self._lock:
            self.config = config

    def _claim(self) -> bool:
        """Retry the owner lease: the previous owner may have exited since the last sentence."""
        if not self._owner:
            self._owner = self._lease.acquire()
        return self._owner

    def prepare(self) -> None:
        """Allow the voice download and load it now. Only the owner's server calls this: a throwaway server (a
        command-line call, a test) must not download 63 MB."""
        self._warm_enabled = self._real_synth
        if self._owner:
            self._warm_voice()

    def _warm_voice(self) -> None:
        """Install (when missing) then load the neural voice in the background.

        A fresh PC has no Piper voice yet: the background thread downloads it once (about 63 MB), so the
        first alert speaks with the neural voice instead of the robotic fallback, with nothing to click.
        """
        if not self._owner or not self._warm_enabled:
            return
        with self._lock:
            if self._closed:
                return
            language = self.config['lang']
            if self._warm_lang == language:
                return
            previous_wake = self._warm_wake
            wake = threading.Event()
            self._warm_wake = wake
            self._warm_lang = language
        if previous_wake is not None:
            previous_wake.set()      # the previous language's thread stops waiting and re-checks
        threading.Thread(target=self._install_and_warm, args=(language, wake), name='openbridge-voice-warm', daemon=True).start()

    def _install_and_warm(self, language: str, wake: threading.Event) -> None:
        """Background: download the Piper voice if missing, then load it. Never blocks speech.

        A PC that boots before its network (Wi-Fi still associating) retries after a bounded backoff;
        if every attempt fails, the warm marker is cleared so the next start, settings change or spoken
        sentence retries instead of staying on the robotic fallback for the whole session. The backoff
        wait is interruptible: closing the player or switching language wakes the thread at once, and
        staleness is re-checked after every wake before any download or model load.
        """
        with self._lock:
            self._installing.add(language)
        installed = False
        last_error = None
        try:
            for attempt, delay in enumerate((0,) + tuple(VOICE_INSTALL_RETRY_DELAYS)):
                if attempt and wake.wait(delay):
                    break                # woken: closed or superseded; the stale checks below decide
                with self._lock:
                    still_current = not self._closed and self.config['lang'] == language and not wake.is_set()
                if not still_current:
                    break
                try:
                    ok = tts.ensure_voice(language)
                except Exception as exc:   # never let the install thread die silently
                    ok, last_error = False, f'{type(exc).__name__}: {str(exc)[:120]}'
                if ok:
                    installed = True
                    break
                last_error = last_error or 'voice download failed (offline or interrupted)'
            if not installed:
                with self._lock:
                    # Only clear the marker if it is still this thread's: an fr->en->fr round trip means a
                    # newer thread owns 'fr' now, and clearing it would spawn a duplicate download.
                    if self._warm_lang == language and self._warm_wake is wake:
                        self._warm_lang = None
                    if not wake.is_set() and not self._closed:
                        self._install_errors[language] = last_error or 'voice download failed'
                return
            with self._lock:
                self._install_errors.pop(language, None)
                current = self.config['lang']
                closed = self._closed
            if current == language and not closed and not wake.is_set():
                tts.warm(language)
        finally:
            with self._lock:
                self._installing.discard(language)

    def install_voice(self, lang: str) -> dict:
        """Start (or join) the background download of one Piper voice; never blocks. Returns status."""
        if lang not in tts.LANGS:
            raise ValueError('lang must be fr or en')
        with self._lock:
            if self._closed:
                raise ValueError('voice player is closed')
            already = lang in self._installing
        if not already:
            threading.Thread(target=self._install_only, args=(lang,), daemon=True,
                             name='openbridge-voice-install').start()
        return self.status()

    def _install_only(self, language: str) -> None:
        with self._lock:
            self._installing.add(language)
        try:
            try:
                ok = tts.ensure_voice(language)
                error = None if ok else 'voice download failed (offline or interrupted)'
            except Exception as exc:   # never let the install thread die silently
                ok, error = False, f'{type(exc).__name__}: {str(exc)[:120]}'
            with self._lock:
                if ok:
                    self._install_errors.pop(language, None)
                elif error:
                    self._install_errors[language] = error
                current = self.config['lang']
            if ok and current == language:
                self._warm_voice()      # load it now that it exists (no-owner case is a no-op)
        finally:
            with self._lock:
                self._installing.discard(language)

    def speak(self, text, lang=None, kind='manual') -> bool:
        """Queue one sentence. Alerts also need `auto`; a test may speak while the voice is off.

        A test is the owner's explicit press. It keeps the main switch off, takes the speaker only for the
        labelled sample, and gives the lease back when the sample ends. Every other sentence needs the voice on.
        """
        try:
            text = tts.clean_text(text)
        except tts.TTSError:
            return False
        self._reload()
        self._warm_voice()      # a failed voice install retries here, on the next sentence
        with self._condition:
            if self._closed:
                return False
            # The queue lock makes the mute and this check one step: a mute cannot slip in between.
            with self._lock:
                config = dict(self.config)
            if not config['enabled'] and kind != 'test':
                # A test that is queued or playing owns the lease. A muted manual/alert call must not
                # take it away from that sample.
                with self._lock:
                    release = self._owner and not self._test_active
                if release:
                    self._lease.release()
                    with self._lock:
                        self._owner = False
                return False
            if config['volume'] <= 0 or (kind == 'alert' and not config['auto']):
                return False
            if not self._claim():
                return False    # another OpenBridge process owns the speaker on this PC
            if kind == 'test':
                with self._lock:
                    self._test_active = True
            language = lang if lang in tts.LANGS else config['lang']
            self._queue.append((text, language, kind))
            self._condition.notify()
        return True

    def speak_alerts(self, alerts) -> bool:
        """Speak the sentences of the alerts that the monitor just marked as due."""
        self._reload()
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
                with self._lock:
                    self._busy = True
            self._reload()
            try:
                result = self._synth(text, language)
                with self._lock:
                    config = dict(self.config)
                with self._condition:
                    if self._closed or generation != self._generation:
                        continue
                # A mute during synthesis (or a volume set to zero) drops the sentence before any sound.
                if (not config['enabled'] and kind != 'test') or config['volume'] <= 0 \
                        or (kind == 'alert' and not config['auto']):
                    continue
                wav = scale_wav(result['wav'], config['volume'])
                with self._lock:
                    self._speaking = True
                    self.last_text = text
                    self.last_lang = language
                    self.last_at = self._clock()
                    self.last_engine = result.get('engine')
                    self.last_voice = (tts.VOICES.get(language) or {}).get('id') \
                        if result.get('engine') == 'piper' else result.get('engine')
                self._player.play(wav)
                with self._lock:
                    self.last_error = None
            except Exception as error:  # noqa: BLE001 - a missing voice or speaker must not stop the monitor
                with self._lock:
                    self.last_error = '%s' % (error,)
            finally:
                with self._lock:
                    self._speaking = False
                    self._busy = False
                # A test may speak while the main switch is off. It takes the lease for its own sample and
                # gives it back here, so a muted server never keeps the speaker away from another one.
                with self._condition:
                    if not self._queue and not self._closed:
                        with self._lock:
                            self._test_active = False
                            release = not self.config['enabled'] and self._owner
                        if release:
                            self._lease.release()
                            with self._lock:
                                self._owner = False

    @property
    def is_speaking(self) -> bool:
        with self._lock:
            return self._speaking

    @property
    def is_active(self) -> bool:
        with self._condition:
            with self._lock:
                return self._speaking or self._busy or bool(self._queue)

    def _get_vad(self, vad=None):
        if vad is not None:
            return vad
        if self._vad is None:
            from .ai.vad import SileroVad
            self._vad = SileroVad()
        return self._vad

    def speak_stream(self, text, lang=None, kind='manual', max_chunk_chars: int = 140) -> bool:
        """Queue a multi-sentence response clause-by-clause for fast first-byte playback."""
        try:
            clauses = tts.split_clauses(text, max_chunk_chars=max_chunk_chars)
        except tts.TTSError:
            return False
        queued = False
        for clause in clauses:
            queued = self.speak(clause, lang=lang, kind=kind) or queued
        return queued

    def listen_with_barge_in(
        self,
        audio_chunks,
        vad=None,
        on_event=None,
        on_barge_in=None,
        stop_event=None,
    ) -> list:
        """Monitor a PCM audio stream with VAD and immediately call `stop()` on `speech_start`."""
        detector = self._get_vad(vad)
        events = []
        for chunk in audio_chunks:
            if stop_event is not None and stop_event.is_set():
                break
            for event in detector.process_chunk(chunk):
                if event.type == 'speech_start' and self.is_active:
                    self.stop()
                    with self._lock:
                        self._barge_in_count += 1
                    if on_barge_in is not None:
                        on_barge_in(event)
                if on_event is not None:
                    on_event(event)
                events.append(event)
        return events

    def speak_with_barge_in(
        self,
        text,
        audio_chunks,
        lang=None,
        kind='manual',
        vad=None,
        stream: bool = False,
        on_event=None,
        on_barge_in=None,
        stop_event=None,
    ) -> dict:
        """Start speaking and monitor incoming audio full-duplex, cutting TTS on user speech."""
        spoken = self.speak_stream(text, lang=lang, kind=kind) if stream else self.speak(text, lang=lang, kind=kind)
        if not spoken:
            return {'spoken': False, 'interrupted': False, 'barge_in_event': None, 'events': []}

        interrupted = {'flag': False, 'event': None}

        def _handle_barge_in(event):
            interrupted['flag'] = True
            if interrupted['event'] is None:
                interrupted['event'] = event
            if on_barge_in is not None:
                on_barge_in(event)

        events = self.listen_with_barge_in(
            audio_chunks,
            vad=vad,
            on_event=on_event,
            on_barge_in=_handle_barge_in,
            stop_event=stop_event,
        )
        return {
            'spoken': True,
            'interrupted': interrupted['flag'],
            'barge_in_event': interrupted['event'],
            'events': events,
        }

    def stop(self) -> None:
        with self._condition:
            self._generation += 1
            self._queue.clear()
        self._player.stop()
        with self._lock:
            self._speaking = False
            self._busy = False

    def close(self) -> None:
        with self._condition:
            self._closed = True
            self._queue.clear()
            self._condition.notify_all()
        with self._lock:
            wake = self._warm_wake
        if wake is not None:
            wake.set()      # wake the install thread out of its backoff wait at once
        self._player.stop()
        self._worker.join(timeout=2)
        self._lease.release()
        self._owner = False

    # ---- settings ----
    def set_settings(self, patch) -> dict:
        clean = _clean_settings_patch(patch)
        # One OS file lock for the whole read-modify-write: another server cannot read the old mute and save
        # it back after this write. The file is read again under the lock, never from this process's copy.
        with self._lock:
            try:
                with self._settings_lock:
                    merged = dict(load_config(self.config_path))
                    merged.update(clean)
                    self.config = save_config(merged, self.config_path)
                    self._configured = True
                    self._stamp = self._mtime()
            except TimeoutError:
                raise ValueError('another OpenBridge server is saving the voice settings; try again') from None
            except OSError as error:
                raise ValueError('could not save the voice settings: %s' % error) from None
        if not merged['enabled']:
            self.stop()
            self._lease.release()
            with self._lock:
                self._owner = False
                self._test_active = False
        else:
            if self._claim():
                self._warm_voice()
        return self.status()

    def status(self) -> dict:
        self._reload()   # reflect another process's settings change (e.g. voice.json written by a setup step)
        with self._lock:
            return {
                'enabled': self.config['enabled'],
                'auto': self.config['auto'],
                'volume': self.config['volume'],
                'lang': self.config['lang'],
                'default_lang': tts.detect_default_lang(),
                'installing': sorted(self._installing),
                'install_errors': dict(self._install_errors),
                'configured': self._configured,
                'owner': self._owner,
                'available': self._player.available(),
                'backend': self._player.name,
                'speaking': self._speaking,
                'last_text': self.last_text,
                'last_lang': self.last_lang,
                'last_at': self.last_at,
                'last_engine': self.last_engine,
                'last_voice': self.last_voice,
                'error': self.last_error,
                'barge_ins': self._barge_in_count,
                'voices': tts.status(),
            }
