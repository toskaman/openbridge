"""Pure tests for src.ai.voice_stt: PCM16 clip bounds and language validation.

Deterministic only: fixed byte strings, no clock, socket, file or model.
validate_pcm16 had no direct test (only STTBlocked/RATE imported elsewhere).
"""
import unittest

from src.ai.voice_stt import (
    DEFAULT_CHUNK_SECONDS,
    MAX_SECONDS,
    PCM_SAMPLE_WIDTH,
    RATE,
    STTBlocked,
    SUPPORTED_LANGUAGES,
    validate_pcm16,
)

ONE_SAMPLE = b'\x01\x02'
MAX_BYTES = MAX_SECONDS * RATE * PCM_SAMPLE_WIDTH


class ConstantsTests(unittest.TestCase):
    def test_documented_bounds(self):
        self.assertEqual(MAX_SECONDS, 15)
        self.assertEqual(RATE, 16000)
        self.assertEqual(PCM_SAMPLE_WIDTH, 2)
        self.assertEqual(DEFAULT_CHUNK_SECONDS, 3.0)
        self.assertEqual(SUPPORTED_LANGUAGES, ('fr', 'en'))
        self.assertEqual(MAX_BYTES, 480_000)

    def test_blocked_is_a_value_error(self):
        self.assertTrue(issubclass(STTBlocked, ValueError))


class ValidatePcm16AcceptTests(unittest.TestCase):
    def test_minimal_clip_default_language(self):
        self.assertIsNone(validate_pcm16(ONE_SAMPLE))

    def test_bytearray_clip_accepted(self):
        self.assertIsNone(validate_pcm16(bytearray(ONE_SAMPLE)))

    def test_english_accepted(self):
        self.assertIsNone(validate_pcm16(ONE_SAMPLE, language='en'))

    def test_exactly_max_seconds_accepted(self):
        self.assertIsNone(validate_pcm16(b'\x00' * MAX_BYTES))

    def test_exactly_custom_max_accepted(self):
        self.assertIsNone(validate_pcm16(b'\x00' * (1 * RATE * 2), max_seconds=1))

    def test_below_custom_max_accepted(self):
        self.assertIsNone(validate_pcm16(b'\x00' * 4, max_seconds=1))


class ValidatePcm16RefusalTests(unittest.TestCase):
    def assert_blocked(self, pcm16, **kwargs):
        with self.assertRaises(STTBlocked):
            validate_pcm16(pcm16, **kwargs)

    def test_none_refused(self):
        self.assert_blocked(None)

    def test_str_refused(self):
        self.assert_blocked('\x01\x02')

    def test_int_refused(self):
        self.assert_blocked(16000)

    def test_memoryview_refused(self):
        # Only bytes/bytearray are accepted, per the isinstance check.
        self.assert_blocked(memoryview(ONE_SAMPLE))

    def test_empty_refused(self):
        self.assert_blocked(b'')
        self.assert_blocked(bytearray())

    def test_odd_length_refused(self):
        self.assert_blocked(b'\x00')
        self.assert_blocked(b'\x00\x01\x02')

    def test_one_sample_over_default_max_refused(self):
        self.assert_blocked(b'\x00' * (MAX_BYTES + PCM_SAMPLE_WIDTH))

    def test_one_sample_over_custom_max_refused(self):
        self.assert_blocked(b'\x00' * (1 * RATE * 2 + 2), max_seconds=1)

    def test_zero_max_seconds_refuses_any_clip(self):
        self.assert_blocked(ONE_SAMPLE, max_seconds=0)

    def test_unknown_language_refused(self):
        self.assert_blocked(ONE_SAMPLE, language='de')
        self.assert_blocked(ONE_SAMPLE, language='')
        self.assert_blocked(ONE_SAMPLE, language=None)

    def test_language_is_case_sensitive(self):
        self.assert_blocked(ONE_SAMPLE, language='FR')
        self.assert_blocked(ONE_SAMPLE, language='En')


class ValidatePcm16MessageTests(unittest.TestCase):
    def test_clip_refusal_names_the_limit(self):
        with self.assertRaises(STTBlocked) as ctx:
            validate_pcm16(b'')
        self.assertIn('at most 15 s', str(ctx.exception))

    def test_clip_refusal_names_custom_limit(self):
        with self.assertRaises(STTBlocked) as ctx:
            validate_pcm16(ONE_SAMPLE, max_seconds=0)
        self.assertIn('at most 0 s', str(ctx.exception))

    def test_language_refusal_message(self):
        with self.assertRaises(STTBlocked) as ctx:
            validate_pcm16(ONE_SAMPLE, language='de')
        self.assertEqual(str(ctx.exception), 'language must be fr or en')

    def test_refusal_is_catchable_as_value_error(self):
        with self.assertRaises(ValueError):
            validate_pcm16(b'')


if __name__ == '__main__':
    unittest.main()
