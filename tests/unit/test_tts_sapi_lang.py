# SPDX-License-Identifier: AGPL-3.0-only
"""Unit tests for Windows SAPI language enforcement in src.tts."""
from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from src import tts


class TestSapiLanguageSelection(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.cache = Path(self._tmp.name) / 'cache'
        self.voices = Path(self._tmp.name) / 'voices'
        self.cache.mkdir(parents=True, exist_ok=True)
        self.voices.mkdir(parents=True, exist_ok=True)
        self._saved_missing = set(tts._SAPI_MISSING_LANGS)
        tts._SAPI_MISSING_LANGS.clear()

        self._patches = [
            mock.patch.object(tts, 'cache_dir', return_value=self.cache),
            mock.patch.object(tts, 'voices_dir', return_value=self.voices),
            mock.patch.object(tts.sys, 'platform', 'win32'),
        ]
        for p in self._patches:
            p.start()

    def tearDown(self) -> None:
        for p in reversed(self._patches):
            p.stop()
        tts._SAPI_MISSING_LANGS.clear()
        tts._SAPI_MISSING_LANGS.update(self._saved_missing)
        self._tmp.cleanup()

    def test_ps1_script_refuses_silent_fallback_and_matches_lang_prefix(self) -> None:
        missing = subprocess.CompletedProcess(
            args=['powershell.exe'], returncode=3, stdout=b'', stderr=b'NO_SAPI_VOICE:fr-FR\n'
        )
        with mock.patch.object(tts.subprocess, 'run', return_value=missing) as run_mock:
            with self.assertRaises(tts.TTSError):
                tts._sapi_wav('Alerte incendie', 'fr')

        script = (self.cache / 'sapi' / 'sapi.ps1').read_text(encoding='utf-8')
        self.assertIn('-eq $Culture', script)
        self.assertIn('-like "$lang-*"', script)
        self.assertLess(script.index('-eq $Culture'), script.index('-like "$lang-*"'))
        self.assertIn('if (-not $pick)', script)
        self.assertIn('NO_SAPI_VOICE:$Culture', script)
        self.assertIn('exit 3', script)
        self.assertIn('$s.SelectVoice($pick)', script)
        self.assertNotIn('if ($pick) { $s.SelectVoice($pick) }', script)

        cmd = run_mock.call_args.args[0]
        culture_idx = cmd.index('-Culture')
        self.assertEqual(cmd[culture_idx + 1], 'fr-FR')

    def test_missing_sapi_voice_raises_explicit_tts_error(self) -> None:
        missing = subprocess.CompletedProcess(
            args=['powershell.exe'], returncode=3, stdout=b'', stderr=b'NO_SAPI_VOICE:fr-FR'
        )
        with mock.patch.object(tts.subprocess, 'run', return_value=missing):
            with self.assertRaises(tts.TTSError) as ctx:
                tts._sapi_wav('Bonjour', 'fr')

        msg = str(ctx.exception)
        self.assertIn('fr-FR', msg)
        self.assertIn('Piper', msg)
        self.assertIn(tts.VOICES['fr']['id'], msg)
        self.assertIn('browser', msg)
        self.assertIn('fr', tts._SAPI_MISSING_LANGS)

    def test_available_fr_voice_returns_wav_bytes(self) -> None:
        expected_wav = b'RIFF' + b'\x11' * 2048

        def fake_run(cmd, **_kwargs):
            out_path = Path(cmd[cmd.index('-OutFile') + 1])
            out_path.write_bytes(expected_wav)
            return subprocess.CompletedProcess(args=cmd, returncode=0, stdout=b'', stderr=b'')

        tts._SAPI_MISSING_LANGS.add('fr')
        with mock.patch.object(tts.subprocess, 'run', side_effect=fake_run):
            result = tts._sapi_wav('Bonjour', 'fr')

        self.assertEqual(result, expected_wav)
        self.assertNotIn('fr', tts._SAPI_MISSING_LANGS)

    def test_synthesize_and_status_when_piper_and_sapi_missing_lang(self) -> None:
        missing = subprocess.CompletedProcess(
            args=['powershell.exe'], returncode=3, stdout=b'', stderr=b'NO_SAPI_VOICE:fr-FR'
        )
        with mock.patch.object(tts, 'piper_available', return_value=False), \
             mock.patch.object(tts, 'voice_paths', side_effect=lambda l: (self.voices / f'{l}.onnx', self.voices / f'{l}.onnx.json')), \
             mock.patch.object(tts.subprocess, 'run', return_value=missing):
            with self.assertRaises(tts.TTSError) as ctx:
                tts.synthesize('Bonjour tout le monde', lang='fr')

            msg = str(ctx.exception)
            self.assertIn('fr-FR', msg)
            self.assertIn('Piper', msg)
            self.assertIn('browser', msg)
            self.assertEqual(list(self.cache.glob('*.wav')), [])

            st = tts.status()

        self.assertEqual(set(st.keys()), {'languages', 'cache', 'voices', 'cache_files', 'cache_bytes'})
        self.assertEqual(set(st['languages']['fr'].keys()), {'voice', 'label', 'installed', 'bytes', 'engine'})
        self.assertEqual(st['languages']['fr']['engine'], 'none')
        self.assertEqual(st['languages']['en']['engine'], 'sapi')


if __name__ == '__main__':
    unittest.main()
