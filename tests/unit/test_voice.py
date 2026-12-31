"""The PC voice player: settings, volume scaling, queue and the local speaker call (no audio hardware)."""
import array
import io
import json
import math
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from src import tts, voice
from src.ai.vad import SileroVad
from src.ai.wake_word import WakeWordDetector
from tests import _profile

# The voice files already on this PC, only read: the temporary test profile holds none.
_REAL_VOICES = Path(_profile.REAL) / 'OpenBridge' / 'tts' / 'voices' if _profile.REAL else tts.voices_dir()
_use_real_voices = mock.patch.object(tts, 'voices_dir', return_value=_REAL_VOICES)
with _use_real_voices:
    _HAS_PIPER_FR = tts.piper_available('fr')


def make_wav(samples=(1000, -1000, 2000, -2000), rate=16000):
    output = io.BytesIO()
    with wave.open(output, 'wb') as target:
        target.setnchannels(1)
        target.setsampwidth(2)
        target.setframerate(rate)
        target.writeframes(array.array('h', samples).tobytes())
    return output.getvalue()


def read_samples(wav):
    with wave.open(io.BytesIO(wav), 'rb') as source:
        data = source.readframes(source.getnframes())
    samples = array.array('h')
    samples.frombytes(data)
    return list(samples)


def wait_until(predicate, timeout=3.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return False


class FakeSynth:
    def __init__(self):
        self.calls = []
        self.wav = make_wav()

    def __call__(self, text, lang):
        self.calls.append((text, lang))
        return {'wav': self.wav, 'engine': 'piper', 'lang': lang, 'text': text, 'cached': False}


class FakePlayer:
    name = 'fake'

    def __init__(self):
        self.played = []
        self.stops = 0
        self.started = threading.Event()
        self.release = threading.Event()
        self.release.set()

    def available(self):
        return True

    def play(self, wav):
        self.started.set()
        self.release.wait(3)
        self.played.append(wav)

    def stop(self):
        self.stops += 1
        self.release.set()


class VoiceTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.path = Path(self.folder.name) / 'voice.json'
        self.player = FakePlayer()
        self.synth = FakeSynth()
        lang_patcher = mock.patch.object(tts, 'detect_default_lang', return_value='fr')
        lang_patcher.start()
        self.addCleanup(lang_patcher.stop)
        self.voice = self.make()

    def tearDown(self):
        self.voice.close()
        self.folder.cleanup()

    def make(self):
        return voice.VoicePlayer(config_path=self.path, synth=self.synth, player=self.player)

    def test_defaults_then_settings_are_saved_and_reloaded(self):
        status = self.voice.status()
        self.assertFalse(status['configured'])
        self.assertTrue(status['enabled'])
        self.assertTrue(status['auto'])
        self.assertEqual(status['volume'], 80)
        self.assertEqual(status['lang'], tts.detect_default_lang())   # nothing saved yet: the PC's language
        self.assertTrue(status['available'])
        saved = self.voice.set_settings({'volume': 40, 'lang': 'en', 'auto': False})
        self.assertEqual((saved['volume'], saved['lang'], saved['auto']), (40, 'en', False))
        self.assertTrue(self.path.exists())
        other = voice.VoicePlayer(config_path=self.path, synth=self.synth, player=self.player)
        try:
            self.assertEqual(other.config['volume'], 40)
            self.assertEqual(other.config['lang'], 'en')
            self.assertFalse(other.config['auto'])
        finally:
            other.close()

    def test_invalid_settings_are_refused(self):
        for patch in ({'volume': 101}, {'volume': True}, {'lang': 'de'}, {'enabled': 'yes'}):
            with self.assertRaises(ValueError, msg=patch):
                self.voice.set_settings(patch)

    def test_voice_off_speaks_nothing_and_stops(self):
        self.voice.set_settings({'enabled': False})
        self.assertFalse(self.voice.speak('Bonjour.'))
        self.assertGreaterEqual(self.player.stops, 1)

    def test_a_labelled_test_plays_while_the_voice_is_off(self):
        self.voice.set_settings({'enabled': False})
        self.assertFalse(self.voice.status()['owner'])
        self.assertTrue(self.voice.speak('Test. Attention.', kind='test'))
        self.assertTrue(wait_until(lambda: len(self.player.played) == 1))
        status = self.voice.status()
        self.assertEqual(status['last_text'], 'Test. Attention.')
        self.assertFalse(status['enabled'])                 # the switch never moved
        self.assertTrue(wait_until(lambda: self.voice.status()['owner'] is False))

    def test_a_muted_test_at_zero_volume_does_not_take_the_lease(self):
        self.voice.set_settings({'enabled': False, 'volume': 0})
        self.assertFalse(self.voice.speak('Test. Attention.', kind='test'))
        self.assertFalse(self.voice.status()['owner'])

    def test_a_muted_manual_call_does_not_release_a_playing_test(self):
        self.voice.set_settings({'enabled': False})
        self.player.release.clear()
        self.assertTrue(self.voice.speak('Test. Attention.', kind='test'))
        self.assertTrue(wait_until(self.player.started.is_set))
        self.assertFalse(self.voice.speak('Ne doit pas sortir.'))
        self.assertTrue(self.voice.status()['owner'])       # the test still owns the speaker
        self.player.release.set()
        self.assertTrue(wait_until(lambda: len(self.player.played) == 1))
        self.assertTrue(wait_until(lambda: self.voice.status()['owner'] is False))

    def test_auto_off_keeps_alerts_silent_but_manual_words_work(self):
        self.voice.set_settings({'auto': False})
        self.assertFalse(self.voice.speak('Alerte.', kind='alert'))
        self.assertTrue(self.voice.speak('Test.', kind='manual'))
        self.assertTrue(wait_until(lambda: len(self.player.played) == 1))
        self.assertEqual(self.voice.status()['last_text'], 'Test.')

    def test_volume_scales_the_wav_samples(self):
        self.voice.set_settings({'volume': 50})
        self.voice.speak('Bonjour.')
        self.assertTrue(wait_until(lambda: len(self.player.played) == 1))
        self.assertEqual(read_samples(self.player.played[0]), [500, -500, 1000, -1000])
        self.assertEqual(read_samples(voice.scale_wav(make_wav(), 100)), [1000, -1000, 2000, -2000])

    def test_mute_clears_the_queue_and_stops_the_player(self):
        self.player.release.clear()
        self.assertTrue(self.voice.speak('Première.'))
        self.assertTrue(wait_until(self.player.started.is_set))
        self.assertTrue(self.voice.speak('Deuxième.'))
        self.voice.stop()
        self.player.release.set()
        self.assertTrue(wait_until(lambda: len(self.player.played) == 1))
        time.sleep(0.1)
        self.assertEqual(len(self.player.played), 1)     # the queued sentence was dropped
        self.assertGreaterEqual(self.player.stops, 1)

    def test_alert_sentences_follow_the_saved_language(self):
        self.voice.set_settings({'lang': 'en'})
        alerts = [{'say': {'fr': 'Bonjour.', 'en': 'Hello.'}, 'text': {'fr': 'Bonjour.', 'en': 'Hello.'}}]
        self.assertTrue(self.voice.speak_alerts(alerts))
        self.assertTrue(wait_until(lambda: len(self.player.played) == 1))
        self.assertEqual(self.voice.status()['last_text'], 'Hello.')
        self.assertEqual(self.voice.status()['last_lang'], 'en')

    def test_only_one_process_owns_the_speaker(self):
        self.voice.set_settings({'auto': True})
        second_player = FakePlayer()
        second = voice.VoicePlayer(config_path=self.path, synth=self.synth, player=second_player)
        try:
            self.assertFalse(second.status()['owner'])
            self.assertFalse(second.speak('Deuxième processus.'))
            self.assertTrue(self.voice.speak('Premier processus.'))
            self.assertTrue(wait_until(lambda: len(self.player.played) == 1))
            self.assertEqual(second_player.played, [])
        finally:
            second.close()

    def test_a_settings_change_from_another_process_is_seen(self):
        self.assertTrue(self.voice.status()['owner'])
        self.voice.set_settings({'enabled': True, 'auto': False})
        # Another server writes the same file: the mute must win before the next sentence, not at restart.
        stored = voice.load_config(self.path)
        stored['enabled'] = False
        voice.save_config(stored, self.path)
        self.assertFalse(self.voice.speak('Ne doit pas sortir.'))
        self.assertEqual(self.player.played, [])
        self.assertFalse(self.voice.status()['enabled'])

    def test_a_mute_is_seen_even_when_the_file_keeps_its_timestamp(self):
        """Windows moves a file time in steps of ~16 ms: two writes in one step share the same stamp."""
        self.voice.set_settings({'enabled': True, 'auto': False})
        stamp = self.path.stat().st_mtime_ns
        stored = voice.load_config(self.path)
        stored['enabled'] = False
        voice.save_config(stored, self.path)
        os.utime(self.path, ns=(stamp, stamp))          # the file reads as untouched
        self.assertFalse(self.voice.speak('Ne doit pas sortir.'))
        self.assertEqual(self.player.played, [])
        self.assertFalse(self.voice.status()['enabled'])

    def test_a_muted_owner_releases_the_speaker(self):
        self.voice.set_settings({'enabled': False})
        self.assertFalse(self.voice.status()['owner'])
        second_player = FakePlayer()
        second = voice.VoicePlayer(config_path=self.path, synth=self.synth, player=second_player)
        try:
            self.assertFalse(second.status()['owner'])          # muted at startup: no lease
            second.set_settings({'enabled': True})
            self.assertTrue(second.status()['owner'])           # unmuting takes the free lease
            self.voice.set_settings({'enabled': True})
            self.assertFalse(self.voice.status()['owner'])      # no stealing from the live owner
            self.assertFalse(self.voice.speak('Ne doit pas sortir.'))
        finally:
            second.close()
        self.assertTrue(self.voice.status()['owner'] is False)
        self.assertTrue(self.voice.speak('Après la libération.'))
        self.assertTrue(wait_until(lambda: len(self.player.played) == 1))

    def test_another_servers_settings_write_keeps_the_mute(self):
        self.voice.set_settings({'enabled': False})
        second = voice.VoicePlayer(config_path=self.path, synth=self.synth, player=FakePlayer())
        try:
            second.set_settings({'volume': 50})
            self.assertFalse(voice.load_config(self.path)['enabled'])
            self.assertFalse(second.status()['enabled'])
            self.assertFalse(second.status()['owner'])
        finally:
            second.close()

    def test_settings_wait_for_a_lock_held_by_another_server(self):
        root = Path(__file__).resolve().parents[2]
        script = (
            "import sys, time\n"
            "sys.path.insert(0, %r)\n"
            "from src import voice\n"
            "lock = voice.SettingsLock(voice.settings_lock_path(%r))\n"
            "assert lock.acquire(), 'lock not acquired'\n"
            "print('held', flush=True)\n"
            "time.sleep(0.8)\n"
            "lock.release()\n"
        ) % (str(root), str(self.path))
        proc = subprocess.Popen([sys.executable, '-c', script], cwd=str(root), stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True)
        try:
            self.assertEqual(proc.stdout.readline().strip(), 'held')
            started = time.monotonic()
            self.voice.set_settings({'volume': 45})
            self.assertGreaterEqual(time.monotonic() - started, 0.4)
            self.assertEqual(voice.load_config(self.path)['volume'], 45)
        finally:
            proc.wait(timeout=5)
            stderr = proc.stderr.read()
            proc.stdout.close()
            proc.stderr.close()
            if proc.returncode != 0:
                self.fail(stderr)

    def test_two_servers_cannot_lose_the_mute(self):
        second = voice.VoicePlayer(config_path=self.path, synth=self.synth, player=FakePlayer())
        errors = []
        try:
            for _ in range(20):
                self.voice.set_settings({'enabled': True})
                barrier = threading.Barrier(2)

                def mute():
                    try:
                        barrier.wait(timeout=5)
                        self.voice.set_settings({'enabled': False})
                    except Exception as error:  # noqa: BLE001 - reported below
                        errors.append(error)

                def change_volume():
                    try:
                        barrier.wait(timeout=5)
                        second.set_settings({'volume': 55})
                    except Exception as error:  # noqa: BLE001 - reported below
                        errors.append(error)

                threads = [threading.Thread(target=mute), threading.Thread(target=change_volume)]
                for thread in threads:
                    thread.start()
                for thread in threads:
                    thread.join(10)
                stored = voice.load_config(self.path)
                self.assertFalse(stored['enabled'], 'the mute was overwritten')
                self.assertEqual(stored['volume'], 55)
            self.assertEqual(errors, [])
        finally:
            second.close()

    def test_two_writer_processes_keep_the_mute(self):
        root = Path(__file__).resolve().parents[2]
        script = (
            "import json, sys\n"
            "sys.path.insert(0, %r)\n"
            "from src import voice\n"
            "class P:\n"
            "    name = 'none'\n"
            "    def available(self): return False\n"
            "    def play(self, wav): pass\n"
            "    def stop(self): pass\n"
            "p = voice.VoicePlayer(config_path=%r, "
            "synth=lambda *a: {'wav': b'', 'engine': 'piper'}, player=P())\n"
            "try:\n"
            "    p.set_settings(json.loads(%r))\n"
            "finally:\n"
            "    p.close()\n"
        )

        def launch(patch):
            code = script % (str(root), str(self.path), json.dumps(patch))
            return subprocess.Popen([sys.executable, '-c', code], cwd=str(root),
                                    stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)

        for _ in range(5):
            self.voice.set_settings({'enabled': True})
            mute = launch({'enabled': False})
            volume = launch({'volume': 55})
            _, mute_error = mute.communicate(timeout=20)
            _, volume_error = volume.communicate(timeout=20)
            self.assertEqual(mute.returncode, 0, mute_error)
            self.assertEqual(volume.returncode, 0, volume_error)
            stored = voice.load_config(self.path)
            self.assertFalse(stored['enabled'], 'the mute was overwritten by another process')
            self.assertEqual(stored['volume'], 55)

    def test_save_config_retries_a_transient_replace_refusal(self):
        real_replace = os.replace
        calls = []

        def flaky(src, dst):
            calls.append(1)
            if len(calls) <= 2:
                raise PermissionError(13, 'Access is denied')
            return real_replace(src, dst)

        with mock.patch('os.replace', flaky):
            written = voice.save_config({'volume': 42}, path=self.path)
        self.assertEqual(written['volume'], 42)
        self.assertEqual(voice.load_config(self.path)['volume'], 42)
        self.assertEqual(len(calls), 3)

    def test_save_config_still_fails_after_persistent_refusal(self):
        def always_refused(src, dst):
            raise PermissionError(13, 'Access is denied')

        with mock.patch('os.replace', always_refused):
            with self.assertRaises(OSError):
                voice.save_config({'volume': 42}, path=self.path)

    @unittest.skipUnless(_HAS_PIPER_FR, 'Piper French voice is not installed')
    def test_the_server_path_really_uses_piper(self):
        _use_real_voices.start()
        self.addCleanup(_use_real_voices.stop)
        real_path = Path(self.folder.name) / 'real.json'
        voice.save_config({'lang': 'fr'}, path=real_path)   # pin French: the default now follows the PC locale
        real = voice.VoicePlayer(config_path=real_path, player=self.player)
        try:
            self.assertTrue(real.speak('Bonjour.'))
            self.assertTrue(wait_until(lambda: real.status()['last_engine'] is not None, timeout=15))
            self.assertEqual(real.status()['last_engine'], 'piper')
            self.assertEqual(real.status()['last_voice'], 'fr_FR-siwis-medium')
        finally:
            real.close()

    def test_status_reports_the_synthesis_engine(self):
        self.assertTrue(self.voice.speak('Bonjour.'))
        self.assertTrue(wait_until(lambda: self.voice.status()['last_text'] == 'Bonjour.'))
        self.assertEqual(self.voice.status()['last_engine'], 'piper')
        self.assertEqual(self.voice.status()['last_voice'], 'fr_FR-siwis-medium')

    def test_mute_during_synthesis_drops_the_sentence(self):
        class BlockingSynth(FakeSynth):
            def __init__(self):
                super().__init__()
                self.started = threading.Event()
                self.release = threading.Event()

            def __call__(self, text, lang):
                self.started.set()
                self.release.wait(3)
                return super().__call__(text, lang)

        synth = BlockingSynth()
        player = FakePlayer()
        player_voice = voice.VoicePlayer(config_path=Path(self.folder.name) / 'mute.json', synth=synth, player=player)
        try:
            self.assertTrue(player_voice.speak('Bonjour.'))
            self.assertTrue(synth.started.wait(2))
            player_voice.set_settings({'enabled': False})
            synth.release.set()
            time.sleep(0.2)
            self.assertEqual(player.played, [])       # no sound after the mute, even mid-synthesis
        finally:
            synth.release.set()
            player_voice.close()

    def test_no_audio_output_is_reported_not_raised(self):
        class Silent(FakePlayer):
            def available(self):
                return False

            def play(self, wav):
                raise RuntimeError('no audio player on this system')

        player = Silent()
        voice_player = voice.VoicePlayer(config_path=Path(self.folder.name) / 'silent.json',
                                         synth=self.synth, player=player)
        try:
            self.assertFalse(voice_player.status()['available'])
            self.assertTrue(voice_player.speak('Bonjour.'))
            self.assertTrue(wait_until(lambda: voice_player.status()['error'] is not None))
            self.assertIn('no audio player', voice_player.status()['error'])
        finally:
            voice_player.close()


class _FakeWinsound:
    SND_MEMORY = 1
    SND_ASYNC = 2

    def __init__(self):
        self.calls = []

    def PlaySound(self, sound, flags):
        self.calls.append((sound, flags))


def _fake_winsound_player():
    player = voice.SystemPlayer()
    fake = _FakeWinsound()
    player._winsound, player._command = fake, None
    return player, fake


class SystemPlayerTests(unittest.TestCase):
    def test_available_backend_is_named(self):
        player = voice.SystemPlayer()
        if not player.available():
            self.skipTest('no local audio backend in this environment')
        self.assertIn(player.name, ('winsound', 'afplay', 'paplay', 'aplay', 'ffplay'))

    def test_stop_interrupts_async_playback_promptly(self):
        player, fake = _fake_winsound_player()
        wav = make_wav(samples=[1000] * (8000 * 3), rate=8000)  # 3 s of audio
        thread = threading.Thread(target=player.play, args=(wav,), daemon=True)
        thread.start()
        self.assertTrue(wait_until(lambda: any(f == _FakeWinsound.SND_ASYNC for _s, f in fake.calls)))
        started = time.monotonic()
        player.stop()
        thread.join(timeout=2)
        self.assertFalse(thread.is_alive(), 'play() kept waiting after stop()')
        self.assertLess(time.monotonic() - started, 2)  # interrupted, not the full 3 s + tail
        self.assertIn((None, 0), fake.calls)
        path = next(s for s, f in fake.calls if f == _FakeWinsound.SND_ASYNC)
        self.assertFalse(os.path.exists(path), 'temp WAV must be cleaned up')

    def test_natural_end_waits_the_duration_and_never_stops(self):
        player, fake = _fake_winsound_player()
        started = time.monotonic()
        player.play(make_wav(samples=[1000] * (8000 // 5), rate=8000))  # 0.2 s
        self.assertGreaterEqual(time.monotonic() - started, 0.18)
        self.assertEqual(len(fake.calls), 1)
        sound, flags = fake.calls[0]
        self.assertEqual(flags, _FakeWinsound.SND_ASYNC)
        self.assertFalse(os.path.exists(sound))

    def test_unparsable_wav_falls_back_to_sync_memory(self):
        player, fake = _fake_winsound_player()
        player.play(b'not a wav')
        self.assertEqual(fake.calls, [(b'not a wav', _FakeWinsound.SND_MEMORY)])

    def test_stop_when_idle_does_not_swallow_the_next_play(self):
        player, fake = _fake_winsound_player()
        player.stop()
        player.play(make_wav(samples=[1000] * 800, rate=8000))
        self.assertTrue(any(f == _FakeWinsound.SND_ASYNC for _s, f in fake.calls))


class PageIsOnlyTheRemoteTests(unittest.TestCase):
    def test_page_never_plays_or_synthesises_audio_itself(self):
        # The requirement: the PC speaks without the page. No browser audio path may come back.
        root = Path(__file__).resolve().parents[2]
        source = (root / 'src' / 'ui' / 'airquality.js').read_text(encoding='utf-8')
        for token in ('new Audio', 'AudioContext', 'speechSynthesis'):
            self.assertNotIn(token, source)
        self.assertNotIn("postJson('/api/tts'", source)   # voice download (/api/tts/install) is not playback
        self.assertIn('/api/voice', source)
        self.assertIn('/api/voice/say', source)
        # A test must use the server's spoken sentence ("Test. …"), never the unlabeled written one.
        self.assertIn('/api/voice/test', source)
        self.assertIn('alert.say', source)
        self.assertNotIn('alert.text', source)


class StatusShapeTests(unittest.TestCase):
    def test_status_carries_the_page_contract(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'voice.json'
            player = voice.VoicePlayer(config_path=path, synth=FakeSynth(), player=FakePlayer())
            try:
                status = player.status()
                for key in ('enabled', 'auto', 'volume', 'lang', 'configured', 'available', 'backend',
                            'speaking', 'last_text', 'last_at', 'error'):
                    self.assertIn(key, status)
                self.assertIsInstance(status['voices'], dict)
            finally:
                player.close()


class VoiceInstallStatusTests(unittest.TestCase):
    """Voice install/change is pilotable from OpenBridge: async install, visible progress, live status."""

    def _player(self, folder):
        return voice.VoicePlayer(config_path=Path(folder) / 'voice.json',
                                 synth=FakeSynth(), player=FakePlayer())

    @staticmethod
    def _wait_until(predicate, timeout=3.0):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if predicate():
                return True
            time.sleep(0.02)
        return predicate()

    def test_status_exposes_install_state_and_default_lang(self):
        with tempfile.TemporaryDirectory() as folder:
            player = self._player(folder)
            try:
                status = player.status()
                self.assertEqual(status['installing'], [])
                self.assertEqual(status['install_errors'], {})
                self.assertEqual(status['default_lang'], tts.detect_default_lang())
            finally:
                player.close()

    def test_status_reloads_external_settings_change(self):
        with tempfile.TemporaryDirectory() as folder:
            player = self._player(folder)
            try:
                other = 'en' if tts.detect_default_lang() == 'fr' else 'fr'
                voice.save_config({**player.config, 'lang': other}, player.config_path)
                self.assertEqual(player.status()['lang'], other)
            finally:
                player.close()

    def test_install_voice_background_dedupes_and_clears(self):
        started = threading.Event()
        release = threading.Event()
        calls = []

        def fake_ensure(lang):
            calls.append(lang)
            started.set()
            release.wait(5.0)
            return True

        with tempfile.TemporaryDirectory() as folder:
            player = self._player(folder)
            try:
                with mock.patch.object(tts, 'ensure_voice', side_effect=fake_ensure):
                    status = player.install_voice('fr')
                    self.assertTrue(started.wait(2.0))
                    self.assertIn('fr', status['installing'])
                    again = player.install_voice('fr')   # already installing: no second thread
                    self.assertIn('fr', again['installing'])
                    release.set()
                    self.assertTrue(self._wait_until(
                        lambda: 'fr' not in player.status()['installing']))
                self.assertEqual(calls, ['fr'])
                final = player.status()
                self.assertNotIn('fr', final['install_errors'])
            finally:
                release.set()
                player.close()

    def test_install_voice_failure_is_recorded(self):
        with tempfile.TemporaryDirectory() as folder:
            player = self._player(folder)
            try:
                with mock.patch.object(tts, 'ensure_voice', return_value=False):
                    player.install_voice('fr')
                    self.assertTrue(self._wait_until(
                        lambda: 'fr' not in player.status()['installing']))
                errors = player.status()['install_errors']
                self.assertIn('fr', errors)
                self.assertTrue(errors['fr'])
            finally:
                player.close()

    def test_install_voice_rejects_unknown_lang(self):
        with tempfile.TemporaryDirectory() as folder:
            player = self._player(folder)
            try:
                with self.assertRaises(ValueError):
                    player.install_voice('de')
            finally:
                player.close()

    def test_sapi_fallback_caches_under_sapi_key_not_piper(self):
        with tempfile.TemporaryDirectory() as folder:
            cache_dir = Path(folder) / 'cache'
            with mock.patch.object(tts, 'cache_dir', return_value=cache_dir), \
                    mock.patch.object(tts.sys, 'platform', 'win32'), \
                    mock.patch.object(tts, 'piper_available', return_value=True), \
                    mock.patch.object(tts._PIPER, 'wav', side_effect=RuntimeError('model broken')), \
                    mock.patch.object(tts, '_sapi_wav', return_value=b'RIFFfake') as sapi:
                result = tts.synthesize('Bonjour le monde.', 'fr')
            self.assertEqual(result['engine'], 'sapi')
            self.assertTrue(sapi.called)
            self.assertTrue((cache_dir / (tts._cache_key('Bonjour le monde.', 'fr', 'sapi')
                                            + '.wav')).exists())
            self.assertFalse((cache_dir / (tts._cache_key('Bonjour le monde.', 'fr', 'piper')
                                             + '.wav')).exists())


def make_silence_pcm(duration_ms=32, rate=16000):
    count = int(rate * duration_ms / 1000)
    return array.array('h', [0] * count).tobytes()


def make_tone_pcm(freq=440.0, amplitude=12000, duration_ms=32, rate=16000):
    count = int(rate * duration_ms / 1000)
    samples = array.array(
        'h',
        (int(amplitude * math.sin(2.0 * math.pi * freq * i / rate)) for i in range(count)),
    )
    if sys.byteorder == 'big':
        samples.byteswap()
    return samples.tobytes()


def make_nyquist_noise_pcm(amplitude=12000, duration_ms=32, rate=16000):
    count = int(rate * duration_ms / 1000)
    samples = array.array('h', (amplitude if i % 2 == 0 else -amplitude for i in range(count)))
    if sys.byteorder == 'big':
        samples.byteswap()
    return samples.tobytes()


class SileroVadTests(unittest.TestCase):
    def test_fallback_detects_speech_and_rejects_silence_and_nyquist_noise(self):
        vad = SileroVad(sample_rate=16000, backend='fallback', threshold=0.5)
        self.assertEqual(vad.backend, 'fallback')
        self.assertFalse(vad.is_speech(make_silence_pcm()))
        self.assertTrue(vad.is_speech(make_tone_pcm(freq=440.0, amplitude=12000)))
        self.assertFalse(vad.is_speech(make_nyquist_noise_pcm(amplitude=12000)))

    def test_turn_taking_emits_start_frames_and_end_after_silence_ms(self):
        vad = SileroVad(
            sample_rate=16000,
            backend='fallback',
            threshold=0.5,
            min_speech_ms=64.0,
            silence_ms=160.0,
        )
        silence = make_silence_pcm(32)
        speech = make_tone_pcm(freq=440.0, amplitude=12000, duration_ms=32)
        stream = [silence] * 2 + [speech] * 4 + [silence] * 6 + [speech] * 3 + [silence] * 5
        events = list(vad.process_stream(stream))
        types = [event.type for event in events]
        self.assertEqual(types.count('speech_start'), 2)
        self.assertEqual(types.count('speech_end'), 2)
        self.assertGreaterEqual(types.count('speech_frame'), 7)
        ends = [event for event in events if event.type == 'speech_end']
        self.assertTrue(all(len(event.speech_audio) > 0 for event in ends))
        self.assertGreaterEqual(ends[0].duration_ms, 120.0)


class WakeWordDetectorTests(unittest.TestCase):
    def test_pluggable_scorer_triggers_and_enforces_cooldown(self):
        now = [10.0]
        scores = iter([0.2, 0.9, 0.95, 0.92])
        detector = WakeWordDetector(
            wake_words=('hey openbridge',),
            threshold=0.5,
            cooldown_s=2.0,
            scorer=lambda _chunk: next(scores, 0.0),
            clock=lambda: now[0],
        )
        chunk = make_tone_pcm()
        self.assertIsNone(detector.process_chunk(chunk))
        hit = detector.process_chunk(chunk)
        self.assertIsNotNone(hit)
        self.assertEqual(hit.wake_word, 'hey openbridge')
        self.assertTrue(hit.confirmed)

        # Within cooldown window: suppressed
        now[0] = 11.0
        self.assertIsNone(detector.process_chunk(chunk))
        self.assertEqual(detector.cooldown_suppressed_count, 1)

        # After cooldown expires: triggers again
        now[0] = 12.5
        second = detector.process_chunk(chunk)
        self.assertIsNotNone(second)
        self.assertEqual(detector.detections_count, 2)

    def test_second_opinion_filters_tv_radio_false_positives(self):
        now = [1.0]
        verdicts = iter([False, True])
        seen_windows = []

        def verifier(audio_window, candidate):
            seen_windows.append((len(audio_window), candidate.wake_word))
            return next(verdicts)

        detector = WakeWordDetector(
            wake_words=('openbridge',),
            threshold=0.5,
            cooldown_s=3.0,
            scorer=lambda _chunk: 0.85,
            second_opinion=verifier,
            clock=lambda: now[0],
        )
        chunk = make_tone_pcm()
        # First hit rejected as TV/radio false positive (must not start cooldown)
        self.assertIsNone(detector.process_chunk(chunk))
        self.assertEqual(detector.rejected_count, 1)
        self.assertEqual(detector.detections_count, 0)

        # Immediate genuine hit confirmed by second opinion
        now[0] = 1.2
        confirmed = detector.process_chunk(chunk)
        self.assertIsNotNone(confirmed)
        self.assertTrue(confirmed.confirmed)
        self.assertEqual(confirmed.second_opinion_score, 1.0)
        self.assertEqual(len(seen_windows), 2)
        self.assertTrue(all(size > 0 for size, _ in seen_windows))

    def test_fallback_energy_and_keyword_text_detection(self):
        now = [5.0]
        detector = WakeWordDetector(
            wake_words=('hey openbridge',),
            backend='fallback',
            threshold=0.5,
            cooldown_s=1.0,
            clock=lambda: now[0],
        )
        self.assertEqual(detector.backend, 'fallback')
        self.assertIsNone(detector.process_chunk(make_silence_pcm()))
        hit = detector.process_chunk(make_tone_pcm(amplitude=14000))
        self.assertIsNotNone(hit)
        now[0] = 7.0
        text_hit = detector.detect_text('Hey OpenBridge, quelle est la qualité de l air ?')
        self.assertIsNotNone(text_hit)
        self.assertEqual(text_hit.wake_word, 'hey openbridge')


class StreamingTTSTests(unittest.TestCase):
    def test_split_clauses_handles_sentences_and_long_clauses(self):
        clauses = tts.split_clauses('Bonjour ! Voici une alerte. Tout va bien ?')
        self.assertEqual(clauses, ['Bonjour !', 'Voici une alerte.', 'Tout va bien ?'])
        long_text = (
            'Première partie assez longue pour dépasser la limite configurée, '
            'deuxième partie également assez longue pour forcer un découpage propre'
        )
        split = tts.split_clauses(long_text, max_chunk_chars=70)
        self.assertGreaterEqual(len(split), 2)
        self.assertTrue(all(len(part) <= 70 for part in split))
        with self.assertRaises(tts.TTSError):
            tts.split_clauses('   ')

    def test_synthesize_stream_is_lazy_and_supports_pluggable_backend(self):
        calls = []

        def fake_backend(clause, lang):
            calls.append((clause, lang))
            return {'wav': make_wav(), 'engine': 'mock_kokoro', 'lang': lang, 'text': clause, 'cached': False}

        tts.register_backend('mock_kokoro', fake_backend, available_fn=lambda _lang: True)
        try:
            stream = tts.synthesize_stream(
                'Première phrase. Deuxième phrase ! Troisième phrase ?',
                lang='fr',
                backend='mock_kokoro',
            )
            first = next(stream)
            self.assertEqual(len(calls), 1)
            self.assertEqual(first['index'], 0)
            self.assertEqual(first['total'], 3)
            self.assertFalse(first['final'])
            self.assertEqual(first['engine'], 'mock_kokoro')
            self.assertEqual(first['text'], 'Première phrase.')

            rest = list(stream)
            self.assertEqual(len(rest), 2)
            self.assertTrue(rest[-1]['final'])
            self.assertEqual([c['text'] for c in [first] + rest],
                             ['Première phrase.', 'Deuxième phrase !', 'Troisième phrase ?'])
        finally:
            tts.unregister_backend('mock_kokoro')


class LanguageDetectionTests(unittest.TestCase):
    """The default voice language follows the PC, so a French PC speaks French with nothing to configure."""

    def _detect(self, lang_value, windows_primary=''):
        env = {'LC_ALL': '', 'LC_MESSAGES': '', 'LANG': lang_value, 'LANGUAGE': ''}
        with mock.patch.dict(os.environ, env, clear=False), \
                mock.patch.object(tts, '_windows_primary_lang', return_value=windows_primary), \
                mock.patch('locale.getlocale', return_value=(None, None)):
            return tts.detect_default_lang()

    def test_french_locale_defaults_to_french(self):
        self.assertEqual(self._detect('fr_FR.UTF-8'), 'fr')
        self.assertEqual(self._detect('fr-FR'), 'fr')

    def test_english_locale_defaults_to_english(self):
        self.assertEqual(self._detect('en_US.UTF-8'), 'en')
        self.assertEqual(self._detect('en-GB'), 'en')

    def test_unknown_locale_falls_back_to_french(self):
        self.assertEqual(self._detect('de_DE.UTF-8'), 'fr')
        self.assertEqual(self._detect(''), 'fr')

    def test_windows_ui_language_is_used_without_env(self):
        self.assertEqual(self._detect('', windows_primary='fr'), 'fr')
        self.assertEqual(self._detect('', windows_primary='en'), 'en')
        self.assertEqual(self._detect('', windows_primary='de'), 'fr')

    def test_neutral_c_locale_falls_through_to_windows(self):
        # Git Bash, MSYS2, CI and services often run with LANG=C: that is "no opinion", not French.
        self.assertEqual(self._detect('C', windows_primary='en'), 'en')
        self.assertEqual(self._detect('C.UTF-8', windows_primary='fr'), 'fr')
        self.assertEqual(self._detect('POSIX', windows_primary='en'), 'en')

    def test_windows_full_locale_names_are_mapped(self):
        # locale.getlocale() on Windows returns 'English_United States', not 'en_US'.
        env = {'LC_ALL': '', 'LC_MESSAGES': '', 'LANG': '', 'LANGUAGE': ''}
        with mock.patch.dict(os.environ, env, clear=False), \
                mock.patch.object(tts, '_windows_primary_lang', return_value=''), \
                mock.patch('locale.getlocale', return_value=('English_United States', 'cp1252')):
            self.assertEqual(tts.detect_default_lang(), 'en')
        with mock.patch.dict(os.environ, env, clear=False), \
                mock.patch.object(tts, '_windows_primary_lang', return_value=''), \
                mock.patch('locale.getlocale', return_value=('French_France', 'cp1252')):
            self.assertEqual(tts.detect_default_lang(), 'fr')

    def test_load_config_defaults_to_the_pc_language(self):
        with tempfile.TemporaryDirectory() as folder:
            missing = Path(folder) / 'voice.json'
            base = {'LC_ALL': '', 'LC_MESSAGES': '', 'LANGUAGE': ''}
            with mock.patch.dict(os.environ, dict(base, LANG='en_US.UTF-8'), clear=False):
                self.assertEqual(voice.load_config(missing)['lang'], 'en')
            with mock.patch.dict(os.environ, dict(base, LANG='fr_FR.UTF-8'), clear=False):
                self.assertEqual(voice.load_config(missing)['lang'], 'fr')


class EnsureVoiceTests(unittest.TestCase):
    """A missing Piper voice is downloaded automatically; an offline PC fails soft, never loud."""

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.model = Path(self.folder.name) / 'voice.onnx'
        self.config = Path(self.folder.name) / 'voice.onnx.json'
        patcher = mock.patch.object(tts, 'voice_paths', return_value=(self.model, self.config))
        patcher.start()
        self.addCleanup(patcher.stop)
        bytes_patcher = mock.patch.dict(tts.VOICES['fr'], {'bytes': 1000})
        bytes_patcher.start()
        self.addCleanup(bytes_patcher.stop)
        self.addCleanup(self.folder.cleanup)

    def _write_voice(self, model_bytes=2000):
        self.model.write_bytes(b'x' * model_bytes)
        self.config.write_text('{"audio": {}, "phoneme_id_map": {}}', encoding='utf-8')

    def test_present_voice_is_not_downloaded_again(self):
        self._write_voice()
        with mock.patch.object(tts, 'download_voice', side_effect=AssertionError('must not download')):
            self.assertTrue(tts.ensure_voice('fr'))

    def test_missing_voice_is_downloaded(self):
        def fake_download(lang, timeout=240):
            self._write_voice()
            return {'lang': lang, 'voice': 'fake', 'bytes': 100}

        with mock.patch.object(tts, 'download_voice', side_effect=fake_download):
            self.assertTrue(tts.ensure_voice('fr'))
        self.assertTrue(self.model.exists())

    def test_download_failure_returns_false_instead_of_raising(self):
        with mock.patch.object(tts, 'download_voice', side_effect=tts.TTSError('offline')):
            self.assertFalse(tts.ensure_voice('fr'))

    def test_unknown_language_is_refused(self):
        self.assertFalse(tts.ensure_voice('de'))

    def test_poisoned_model_is_redownloaded(self):
        # A captive-portal HTML page saved as the .onnx must not be trusted because it is non-empty.
        self.model.write_text('<html>portal sign-in</html>', encoding='utf-8')
        self.config.write_text('{"audio": {}, "phoneme_id_map": {}}', encoding='utf-8')
        calls = []

        def fake_download(lang, timeout=240):
            calls.append(lang)
            self._write_voice()
            return {'lang': lang, 'voice': 'fake', 'bytes': 2000}

        with mock.patch.object(tts, 'download_voice', side_effect=fake_download):
            self.assertTrue(tts.ensure_voice('fr'))
        self.assertEqual(calls, ['fr'])

    def test_download_promotes_nothing_when_the_config_is_invalid(self):
        # Both files are fetched and validated first; a portal page must leave no half-installed voice.
        folder = Path(self.folder.name)

        class PortalResponse:
            status = 200

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def __init__(self):
                self._sent = False

            def read(self, size=-1):
                if self._sent:
                    return b''
                self._sent = True
                return b'<html>portal</html>'

        with mock.patch.object(tts, 'voices_dir', return_value=folder), \
                mock.patch('urllib.request.urlopen', return_value=PortalResponse()):
            with self.assertRaises(tts.TTSError):
                tts.download_voice('fr')
        self.assertFalse(self.model.exists())
        self.assertFalse(self.config.exists())
        self.assertEqual(list(folder.glob('*.part')), [])

    def test_truncated_model_is_not_available_and_is_redownloaded(self):
        # Valid config but a model stopped at 10% of its size: NOT available, and ensure repairs it.
        self.model.write_bytes(b'x' * 100)
        self.config.write_text('{"audio": {}, "phoneme_id_map": {}}', encoding='utf-8')
        self.assertFalse(tts.piper_available('fr'))
        calls = []

        def fake_download(lang, timeout=240):
            calls.append(lang)
            self._write_voice()
            return {'lang': lang, 'voice': 'fake', 'bytes': 2000}

        with mock.patch.object(tts, 'download_voice', side_effect=fake_download):
            self.assertTrue(tts.ensure_voice('fr'))
        self.assertEqual(calls, ['fr'])

    def test_piper_available_rejects_a_corrupt_config(self):
        self.model.write_bytes(b'x' * 2000)
        self.config.write_text('<html>portal</html>', encoding='utf-8')
        self.assertFalse(tts.piper_available('fr'))

    def test_corrupt_config_json_is_repaired_by_redownload(self):
        # A captive-portal error page saved as the voice config must not be trusted forever.
        self.model.write_bytes(b'x' * 100)
        self.config.write_text('<html>sign in</html>', encoding='utf-8')
        calls = []

        def fake_download(lang, timeout=240):
            calls.append(lang)
            self._write_voice()
            return {'lang': lang, 'voice': 'fake', 'bytes': 100}

        with mock.patch.object(tts, 'download_voice', side_effect=fake_download):
            self.assertTrue(tts.ensure_voice('fr'))
        self.assertEqual(calls, ['fr'])   # the corrupt config was actually re-downloaded, not trusted

    def test_download_failure_is_logged(self):
        with mock.patch.object(tts, 'download_voice', side_effect=tts.TTSError('offline')), \
                self.assertLogs('openbridge.tts', level='WARNING'):
            self.assertFalse(tts.ensure_voice('fr'))

    def test_concurrent_installs_are_serialized_per_language(self):
        # The automatic warm download and a manual POST /api/tts/install must never fetch at once.
        active = {'now': 0, 'peak': 0}
        guard = threading.Lock()

        def slow_fetch(lang, timeout=240):
            with guard:
                active['now'] += 1
                active['peak'] = max(active['peak'], active['now'])
            time.sleep(0.2)
            self._write_voice()
            with guard:
                active['now'] -= 1
            return {'lang': lang, 'voice': 'fake', 'bytes': 100}

        with mock.patch.object(tts, '_download_voice_locked', side_effect=slow_fetch):
            threads = [threading.Thread(target=tts.ensure_voice, args=('fr',)) for _ in range(4)]
            threads += [threading.Thread(target=tts.download_voice, args=('fr',))]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(10)
        self.assertEqual(active['peak'], 1)

    def test_voice_player_retries_the_install_until_the_network_is_up(self):
        attempts = []

        def flaky_ensure(lang):
            attempts.append(lang)
            return len(attempts) >= 3

        with mock.patch.object(voice, 'VOICE_INSTALL_RETRY_DELAYS', (0, 0)), \
                mock.patch.object(tts, 'ensure_voice', side_effect=flaky_ensure), \
                mock.patch.object(tts, 'warm', return_value='piper'):
            player = voice.VoicePlayer(config_path=Path(self.folder.name) / 'retry.json', player=FakePlayer())
            try:
                self.assertTrue(wait_until(lambda: len(attempts) == 3))
            finally:
                player.close()

    def test_install_aborts_promptly_when_the_player_closes(self):
        attempts = []

        def always_fail(lang):
            attempts.append(lang)
            return False

        with mock.patch.object(voice, 'VOICE_INSTALL_RETRY_DELAYS', (30, 120)), \
                mock.patch.object(tts, 'ensure_voice', side_effect=always_fail), \
                mock.patch.object(tts, 'warm', return_value='piper'):
            player = voice.VoicePlayer(config_path=Path(self.folder.name) / 'close.json', player=FakePlayer())
            try:
                self.assertTrue(wait_until(lambda: len(attempts) == 1))
                player.close()
                warm_threads = lambda: [t for t in threading.enumerate() if t.name == 'openbridge-voice-warm' and t.is_alive()]
                self.assertTrue(wait_until(lambda: not warm_threads(), timeout=3))
            finally:
                player.close()
        self.assertEqual(len(attempts), 1)   # no download attempt on a closed player

    def test_install_aborts_the_old_language_when_the_user_switches(self):
        attempts = []

        def always_fail(lang):
            attempts.append(lang)
            return False

        with mock.patch.object(voice, 'VOICE_INSTALL_RETRY_DELAYS', (30, 120)), \
                mock.patch.object(tts, 'ensure_voice', side_effect=always_fail), \
                mock.patch.object(tts, 'warm', return_value='piper'):
            player = voice.VoicePlayer(config_path=Path(self.folder.name) / 'switch.json', player=FakePlayer())
            try:
                self.assertTrue(wait_until(lambda: attempts == ['fr'] or attempts == ['en']))
                first_lang = attempts[0]
                other = 'en' if first_lang == 'fr' else 'fr'
                player.set_settings({'lang': other})
                self.assertTrue(wait_until(lambda: other in attempts))
                # The old language's thread must stop retrying promptly, not after its 30 s backoff.
                time.sleep(0.3)
                self.assertEqual(attempts.count(first_lang), 1)
            finally:
                player.close()

    def test_the_voice_player_installs_then_warms_its_language(self):
        calls = []
        with mock.patch.object(tts, 'ensure_voice', side_effect=lambda lang: calls.append(('ensure', lang)) or True), \
                mock.patch.object(tts, 'warm', side_effect=lambda lang: calls.append(('warm', lang)) or 'piper'):
            player = voice.VoicePlayer(config_path=Path(self.folder.name) / 'v.json', player=FakePlayer())
            try:
                language = player.config['lang']
                self.assertTrue(wait_until(lambda: len(calls) == 2))
            finally:
                player.close()
        self.assertEqual(calls, [('ensure', language), ('warm', language)])


class BargeInTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.path = Path(self.folder.name) / 'voice.json'
        self.player = FakePlayer()
        self.synth = FakeSynth()
        self.voice = voice.VoicePlayer(config_path=self.path, synth=self.synth, player=self.player)

    def tearDown(self):
        self.voice.close()
        self.folder.cleanup()

    def test_listen_with_barge_in_cuts_active_playback_on_speech_start(self):
        self.player.release.clear()
        self.assertTrue(self.voice.speak('Première phrase en cours de lecture.'))
        self.assertTrue(wait_until(self.player.started.is_set))
        self.assertTrue(self.voice.speak('Deuxième phrase en attente.'))

        vad = SileroVad(sample_rate=16000, backend='fallback', min_speech_ms=32.0, silence_ms=96.0)
        barge_ins = []
        mic_chunks = [make_silence_pcm(32)] * 2 + [make_tone_pcm(duration_ms=32)] * 3 + [make_silence_pcm(32)] * 4
        events = self.voice.listen_with_barge_in(mic_chunks, vad=vad, on_barge_in=barge_ins.append)

        self.assertEqual(len(barge_ins), 1)
        self.assertEqual(barge_ins[0].type, 'speech_start')
        self.assertGreaterEqual(self.player.stops, 1)
        self.assertEqual(self.voice.status()['barge_ins'], 1)
        self.assertIn('speech_end', [ev.type for ev in events])
        time.sleep(0.1)
        self.assertEqual(len(self.player.played), 1)

    def test_speak_with_barge_in_interrupts_streaming_tts(self):
        self.player.release.clear()
        vad = SileroVad(sample_rate=16000, backend='fallback', min_speech_ms=32.0, silence_ms=96.0)
        mic_chunks = [make_silence_pcm(32)] * 2 + [make_tone_pcm(duration_ms=32)] * 3 + [make_silence_pcm(32)] * 4

        result = self.voice.speak_with_barge_in(
            'Première phrase. Deuxième phrase. Troisième phrase.',
            mic_chunks,
            vad=vad,
            stream=True,
        )
        self.assertTrue(result['spoken'])
        self.assertTrue(result['interrupted'])
        self.assertIsNotNone(result['barge_in_event'])
        self.assertEqual(result['barge_in_event'].type, 'speech_start')
        self.assertGreaterEqual(self.player.stops, 1)
        time.sleep(0.1)
        self.assertLessEqual(len(self.player.played), 1)


if __name__ == '__main__':
    unittest.main()
