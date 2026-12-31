"""Synthetic-only tests for paired offline model comparisons."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from dev import stt_companion_orders as bench


class PairedSpeech(unittest.TestCase):
    def test_repeat_runs_reuse_the_same_waveform_per_voice_and_sentence(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(
                bench.tts._PIPER, 'wav', side_effect=[b'one', b'two', b'three']) as synth:
            cache = Path(directory)
            self.assertEqual(bench.piper_wav('stop', 'fr', cache), b'one')
            self.assertEqual(bench.piper_wav('stop', 'fr', cache), b'one')
            self.assertEqual(bench.piper_wav('stop', 'en', cache), b'two')
            self.assertEqual(bench.piper_wav('start', 'en', cache), b'three')
            self.assertEqual(synth.call_count, 3)

    def test_default_does_not_cache_audio(self):
        with patch.object(bench.tts._PIPER, 'wav', side_effect=[b'one', b'two']):
            self.assertEqual(bench.piper_wav('stop', 'fr'), b'one')
            self.assertEqual(bench.piper_wav('stop', 'fr'), b'two')

    def test_inference_timing_excludes_synthesis_and_replay(self):
        with patch.object(bench.stt_local, '_run_whisper_inference', return_value={'transcript': 'stop'}) as model, \
                patch('time.perf_counter', side_effect=[10.0, 10.25]):
            heard, timing = bench.timed_inference('fixture', 'fr', bytes(16000))
        model.assert_called_once_with('fixture', 'int8', 'fr', bytes(16000))
        self.assertEqual(heard, 'stop')
        self.assertEqual(timing, {'inference_ms': 250.0, 'audio_ms': 500.0})

    def test_isolated_controls_complete_the_speed_noise_matrix(self):
        default = bench.conditions()
        self.assertEqual(default, ((1.0, None), (0.9, 20), (1.15, 10)))
        controls = bench.conditions(controls_only=True)
        self.assertEqual(controls, ((1.0, 10), (1.15, None)))
        self.assertFalse(set(default) & set(controls))

class SyntheticNoiseTests(unittest.TestCase):
    def setUp(self):
        try:
            import numpy as np
        except ImportError:
            self.skipTest('Optional local speech benchmark requires NumPy')
        self.np = np

    def test_silence_and_short_clips_are_unchanged(self):
        for pcm in (b'', bytes(32000), b'\x11\x01' * 100):
            self.assertEqual(bench.reduce_noise(pcm), pcm)
        with self.assertRaises(ValueError):
            bench.reduce_noise(b'x')

    def test_attenuates_stationary_noise_without_cutting_the_signal(self):
        np = self.np
        rng = np.random.default_rng(728)
        samples = rng.normal(0, 1000, 16037)
        tone = 5000 * np.sin(2 * np.pi * 440 * np.arange(8000) / 16000)
        samples[4000:12000] += tone
        raw = samples.astype('<i2').tobytes()
        filtered = bench.reduce_noise(raw)
        self.assertEqual(filtered, bench.reduce_noise(raw))
        self.assertEqual(len(filtered), len(raw))
        clean = np.frombuffer(filtered, dtype='<i2').astype(float)
        self.assertLess(clean[:3500].std(), 0.6 * samples[:3500].std())
        self.assertGreater(np.dot(clean[4000:12000], tone) / np.dot(tone, tone), 0.9)
