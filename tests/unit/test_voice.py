"""The PC voice player: settings, volume scaling, queue and the local speaker call (no audio hardware)."""
import array
import io
import tempfile
import threading
import time
import unittest
import wave
from pathlib import Path
from types import SimpleNamespace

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
        return {'wav': self.wav, 'engine': 'fake', 'lang': lang, 'text': text, 'cached': False}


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


class SystemPlayerTests(unittest.TestCase):
    def test_available_backend_is_named(self):
        player = voice.SystemPlayer()
        if not player.available():
            self.skipTest('no local audio backend in this environment')
        self.assertIn(player.name, ('winsound', 'afplay', 'paplay', 'aplay', 'ffplay'))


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
