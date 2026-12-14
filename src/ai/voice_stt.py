"""Shared speech-to-text types, audio bounds, and validation helpers.

Transcription runs on this PC only (src/ai/stt_local.py: faster-whisper CTranslate2
int8 with facebook/mms-1b-all fallback). The paid hosted client (Meta "Muse Voice
Transcribe") was removed: no audio leaves the PC.
"""


class STTBlocked(ValueError):
    """Transcription refused or unavailable (model missing, worker failure, invalid clip)."""


MAX_SECONDS = 15           # longest push-to-talk clip accepted
RATE = 16000               # PCM16 mono sample rate
PCM_SAMPLE_WIDTH = 2       # 16-bit signed little-endian mono PCM
DEFAULT_CHUNK_SECONDS = 3.0
SUPPORTED_LANGUAGES = ('fr', 'en')


def validate_pcm16(pcm16, language='fr', max_seconds=MAX_SECONDS):
    """Validate raw 16 kHz PCM16 mono bytes and language code. Raises STTBlocked."""
    if (
        not isinstance(pcm16, (bytes, bytearray))
        or not pcm16
        or len(pcm16) > max_seconds * RATE * PCM_SAMPLE_WIDTH
        or len(pcm16) % PCM_SAMPLE_WIDTH
    ):
        raise STTBlocked(f'push-to-talk clip must be 16 kHz PCM16 mono, at most {max_seconds} s')
    if language not in SUPPORTED_LANGUAGES:
        raise STTBlocked('language must be fr or en')
