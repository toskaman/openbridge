"""CrowPanel speaker and microphone methods, against the emulator (no hardware)."""
import math
import time
import unittest
from unittest import mock

from src.adapters.crowpanel import CrowPanel
from src.adapters.crowpanel_emulator import PanelEmulator
from src.adapters.windows_bridge import BridgeUnavailable

TEST_PSK = 'crowpanel-test-preshared-key-0123456789'


class TestAudio(unittest.TestCase):
    def setUp(self):
        self.panel = CrowPanel(TEST_PSK, '127.0.0.1', port=0).start()
        self.emu = PanelEmulator('127.0.0.1', self.panel._listener.getsockname()[1], TEST_PSK).start()
        deadline = time.monotonic() + 3
        while not self.panel.connected() and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertTrue(self.panel.connected())

    def tearDown(self):
        self.emu.close()
        self.panel.close()

    def test_tone(self):
        self.assertEqual(self.panel.tone(880, 200, 30), {'ok': True, 'freq': 880, 'ms': 200, 'volume': 30})
        self.assertEqual(self.emu.tones, [(880, 200, 30)])

    def test_level_silence_and_signal(self):
        self.assertEqual(self.panel.mic_level(200)['dbfs'], -120.0)
        self.emu.mic_signal = lambda t: 0.5 * math.sin(2 * math.pi * 440 * t)
        res = self.panel.mic_level(200)
        self.assertEqual(res['samples'], 3200)
        self.assertAlmostEqual(res['dbfs'], -9.0, delta=0.3)   # 0.5 amplitude sine = -6 dBFS peak, -9 dBFS RMS

    def test_record_is_reassembled_from_chunks(self):
        self.emu.mic_signal = lambda t: 0.25 * math.sin(2 * math.pi * 1000 * t)
        pcm = self.panel.record(500)
        self.assertEqual(len(pcm), 16000)          # 500 ms * 16 kHz * 2 bytes, read in 2048-byte chunks
        samples = [int.from_bytes(pcm[i:i + 2], 'little', signed=True) for i in range(0, len(pcm), 2)]
        self.assertEqual(max(samples), int(0.25 * 32767))

    def test_out_of_range_refused_before_send(self):
        with mock.patch.object(self.panel, '_send') as send:
            for method, params in [('audio.tone', {'freq': 50}), ('audio.tone', {'ms': 5000}),
                                   ('audio.level', {'ms': 99}), ('audio.record', {'ms': 6000}),
                                   ('audio.read', {'len': 2049}), ('audio.tone', {'gain': 3}),
                                   ('audio.tone', {'volume': True})]:
                with self.assertRaises(BridgeUnavailable):
                    self.panel.call(method, params)
            send.assert_not_called()


if __name__ == '__main__':
    unittest.main()
