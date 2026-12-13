"""The PC voice player: settings, volume scaling, queue and the local speaker call (no audio hardware)."""
import array
import io
import json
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

from src import voice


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
        self.assertEqual(status['lang'], 'fr')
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
        real_replace = Path.replace
        calls = []

        def flaky(self_path, target):
            calls.append(1)
            if len(calls) <= 2:
                raise PermissionError(13, 'Access is denied')
            return real_replace(self_path, target)

        with mock.patch.object(Path, 'replace', flaky):
            written = voice.save_config({'volume': 42}, path=self.path)
        self.assertEqual(written['volume'], 42)
        self.assertEqual(voice.load_config(self.path)['volume'], 42)
        self.assertEqual(len(calls), 3)

    def test_save_config_still_fails_after_persistent_refusal(self):
        def always_refused(self_path, target):
            raise PermissionError(13, 'Access is denied')

        with mock.patch.object(Path, 'replace', always_refused):
            with self.assertRaises(OSError):
                voice.save_config({'volume': 42}, path=self.path)

    @unittest.skipUnless(voice.tts.piper_available('fr'), 'Piper French voice is not installed')
    def test_the_server_path_really_uses_piper(self):
        real = voice.VoicePlayer(config_path=Path(self.folder.name) / 'real.json', player=self.player)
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


if __name__ == '__main__':
    unittest.main()
