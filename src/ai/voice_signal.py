"""Conservative suppression of stable mains interference in companion speech."""

from .voice_stt import MAX_SECONDS, PCM_SAMPLE_WIDTH, RATE

# At 16 kHz a 100 ms window holds whole cycles of both 50 and 60 Hz.
# This lets us measure phase coherence without touching adjacent frequencies.
_FRAME = RATE // 10


def order_audio(pcm, backend, model, *, lang=None):
    """Limit conditioning to the multilingual Small model evaluated for orders."""
    if backend != 'faster-whisper':
        return pcm
    ref = str(model).replace('\\', '/').rstrip('/')
    parts = ref.split('/')
    snapshot = len(parts) >= 3 and parts[-3:-1] == ['models--Systran--faster-whisper-small', 'snapshots']
    if ref in ('small', 'Systran/faster-whisper-small') or snapshot:
        clean = suppress_hum(pcm)
        # A quarter second of leading silence improves the English Small
        # decoder's segmentation. Never cut the tail, which may cancel an order.
        lead = RATE * PCM_SAMPLE_WIDTH // 4
        if (lang == 'en' and len(clean) % PCM_SAMPLE_WIDTH == 0
                and 8 * _FRAME * PCM_SAMPLE_WIDTH <= len(clean) <= MAX_SECONDS * RATE * PCM_SAMPLE_WIDTH - lead):
            return bytes(lead) + clean
        return clean
    return pcm


def confirmation_audio(pcm, model, lang, heard):
    """Shift the second Base reading for evaluated request forms, never trim speech."""
    import re
    from .voice_normalize import fold
    # In background speech, two aligned decodes can agree on the wrong
    # particle in "turn the lamp on". Shift only the verification pass.
    words = fold(heard)
    postposed = lang == 'en' and re.search(r'\b(?:turn|switch|power) (?!on |off )\w+(?: \w+)* (?:on|off)\b', words)
    # A blanket shift lost short French commands in the room-noise set.
    polite = lang == 'fr' and re.search(r'\b(?:tu|vous|plait|merci)\b', words)
    if not (postposed or polite):
        return pcm
    ref = str(model).replace('\\', '/').rstrip('/')
    snapshot = ref.split('/')[-3:-1] == ['models--Systran--faster-whisper-base', 'snapshots']
    if not snapshot and ref not in ('base', 'Systran/faster-whisper-base'):
        return pcm
    lead = RATE * PCM_SAMPLE_WIDTH // 2
    if (len(pcm) % PCM_SAMPLE_WIDTH or len(pcm) < 8 * _FRAME * PCM_SAMPLE_WIDTH
            or len(pcm) + lead > MAX_SECONDS * RATE * PCM_SAMPLE_WIDTH):
        return pcm
    return bytes(lead) + pcm


def suppress_hum(pcm):
    """Remove only a strong, phase-locked harmonic series. Preserve clip timing."""
    count, remainder = divmod(len(pcm), PCM_SAMPLE_WIDTH)
    if remainder or not 8 * _FRAME <= count <= MAX_SECONDS * RATE:
        return pcm
    try:
        import numpy as np
    except ImportError:
        return pcm

    samples = np.frombuffer(pcm, dtype='<i2')
    whole = len(samples) // _FRAME * _FRAME
    frames = samples[:whole].reshape(-1, _FRAME)
    spectrum = np.fft.rfft(frames)
    for fundamental in (5, 6):
        bins = fundamental * np.array([1, 2, 3, 4, 5, 6])
        bands = spectrum[:, bins]
        # Estimate on the least energetic frames, where voiced harmonics
        # are less likely to overlap the hum. Require confirmation across
        # the whole recording, including frames outside the quiet subset.
        if np.median(np.abs(bands[:, 0])) < 64 * _FRAME:
            continue
        energy = np.mean(frames.astype(float)**2, axis=1)
        quiet = bands[np.argsort(energy)[:max(4, len(bands) // 3)]]
        center = np.median(quiet.real, axis=0) + 1j * np.median(quiet.imag, axis=0)
        amplitude = np.abs(center)
        if amplitude[0] < 64 * _FRAME:
            continue
        stable = np.mean(np.abs(bands - center) < .25 * amplitude, axis=0) >= .7
        stable &= amplitude >= 32 * _FRAME
        # A single periodic tone can belong to the speaker. Require the
        # fundamental and at least one other sustained harmonic.
        if not stable[0] or stable.sum() < 2:
            continue
        consistent = np.mean(np.abs(quiet - center) < .15 * amplitude, axis=0) >= .7
        stable |= consistent & (amplitude >= 32 * _FRAME)
        pattern = np.zeros(spectrum.shape[1], dtype=complex)
        pattern[bins[stable]] = center[stable]
        period = np.fft.irfft(pattern, n=_FRAME)
        if np.mean(period**2) < .12 * np.mean(samples.astype(float)**2):
            continue
        clean = samples - np.resize(period, len(samples))
        return np.clip(np.rint(clean), -32768, 32767).astype('<i2').tobytes()
    return pcm
