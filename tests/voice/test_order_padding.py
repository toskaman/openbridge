"""Verify the PCM reaching the local worker without using a microphone."""
import unittest
from unittest.mock import patch

from src.ai import stt_local
from src.ai.voice_signal import order_audio
from src.ai.voice_stt import MAX_SECONDS, PCM_SAMPLE_WIDTH, RATE
from src.runtime import command_drain


class EnglishPadding(unittest.TestCase):
    def test_only_small_english_orders(self):
        pcm = b'\xf0\x01' * RATE
        padded = bytes(RATE * PCM_SAMPLE_WIDTH // 4) + pcm
        for model, lang, order, expected in (
                ('small', 'en', True, padded),
                ('models--Systran--faster-whisper-small/snapshots/abc', 'en', True, padded),
                ('small', 'en', False, pcm), ('small', 'fr', True, pcm),
                ('small.en', 'en', True, pcm), ('base', 'en', True, pcm)):
            with self.subTest(model=model, lang=lang, order=order), \
                    patch.object(stt_local, 'resolve_backend', return_value=('faster-whisper', model)), \
                    patch.object(stt_local, 'transcribe_pcm', return_value={'transcript': 'wait'}) as worker:
                self.assertEqual(command_drain._transcribe(pcm, lang, None, True, order=order), 'wait')
                self.assertEqual(len(worker.call_args.args[0]), len(expected))
                self.assertEqual(worker.call_args.args, (expected, lang))
                worker.assert_called_once()

    def test_no_truncation_or_invalid_clip_repair(self):
        maximum = RATE * MAX_SECONDS * PCM_SAMPLE_WIDTH
        for size in (0, 1, 200, 32001, maximum, maximum + 2):
            pcm = b'a' * size
            self.assertEqual(order_audio(pcm, 'faster-whisper', 'small', lang='en'), pcm)
        clip = b'a' * (maximum - RATE * PCM_SAMPLE_WIDTH // 4)
        padded = order_audio(clip, 'faster-whisper', 'small', lang='en')
        self.assertEqual(len(padded), maximum)
        self.assertTrue(padded.endswith(clip))
