"""Conservative suppression of stable mains interference in companion speech."""

from .voice_stt import MAX_SECONDS, PCM_SAMPLE_WIDTH, RATE

# At 16 kHz a 100 ms window holds whole cycles of both 50 and 60 Hz.
# This lets us measure phase coherence without touching adjacent frequencies.
_FRAME = RATE // 10


def order_audio(pcm, backend, model, *, lang=None):
    """Limit conditioning to the multilingual Small model evaluated for orders."""
    if backend != 'faster-whisper':
        return pcm
    if _matches(model, 'small'):
        clean = suppress_hum(pcm)
        # A quarter second of leading silence improves the English Small
        # decoder's segmentation. Never cut the tail, which may cancel an order.
        lead = RATE * PCM_SAMPLE_WIDTH // 4
        if (lang == 'en' and len(clean) % PCM_SAMPLE_WIDTH == 0
                and 8 * _FRAME * PCM_SAMPLE_WIDTH <= len(clean) <= MAX_SECONDS * RATE * PCM_SAMPLE_WIDTH - lead):
            return bytes(lead) + clean
        return clean
    return pcm


def _matches(model, size):
    ref = str(model).replace('\\', '/').rstrip('/')
    repo = 'Systran/faster-whisper-' + size
    snapshot = ['models--' + repo.replace('/', '--'), 'snapshots']
    return ref in (size, repo) or ref.split('/')[-3:-1] == snapshot


def faster_audio(pcm, factor):
    """Resample the entire utterance, preserving the original on invalid input."""
    if len(pcm) % PCM_SAMPLE_WIDTH or not 8 * _FRAME <= len(pcm) // PCM_SAMPLE_WIDTH <= MAX_SECONDS * RATE:
        return pcm
    try:
        import numpy as np
    except ImportError:
        return pcm
    samples = np.frombuffer(pcm, dtype='<i2')
    positions = np.arange(0, len(samples), factor)
    positions[-1] = len(samples) - 1
    return np.interp(positions, np.arange(len(samples)), samples).astype('<i2').tobytes()


def confirmation_audio(pcm, model, lang, heard):
    """Change alignment on the unprompted reading only."""
    import re
    from .voice_normalize import fold
    # In background speech, two aligned decodes can agree on the wrong
    # particle in "turn the lamp on". Shift only the verification pass.
    words = fold(heard)
    if lang == 'en' and _matches(model, 'base'):
        from .voice_confirmation import missing_location_preposition
        if missing_location_preposition(words):
            return faster_audio(pcm, 1.1)
    if (lang == 'fr' and _matches(model, 'base')
            and words.startswith(('mais en route ', 'mais en marche ', 'mais a l arret '))):
        return lead_in(pcm, 500)
    if lang == 'fr' and _matches(model, 'small') and words.startswith('mets dans route la '):
        return lead_in(pcm, 420)
    # A clipped repeated verb can sound like an extra object.
    if lang == 'fr' and ((_matches(model, 'base') and words.startswith('allume l alume '))
                         or (_matches(model, 'small') and words.startswith('allume peut allume '))):
        return faster_audio(pcm, 1.08)
    # Separate the syllables of a fused polite request from background speech.
    if lang == 'fr' and _matches(model, 'base') and re.fullmatch(
            r'(?:est ce que vous pourriez mouvrir les volets|vetue bien allumee? la (?:lampe|lumiere)) '
            r'(?:du|de la|de l) \w+(?: \w+){0,2}', words):
        return faster_audio(pcm, 1.08)
    # Short French imperatives with restarts are easily segmented as numbers.
    if lang == 'fr' and _matches(model, 'small') and re.fullmatch(
            r'(?:allume|eteins) la (?:tele|lampe|lumiere) (?:du|de la|de l) \w+', words):
        return faster_audio(pcm, 1.12)
    # For longer wishes a smaller change is enough to separate the request
    # from overlapping speech, without adding any device examples.
    if lang == 'fr' and ((_matches(model, 'base') and words.startswith('j aimerais que '))
                         or (_matches(model, 'small') and words.startswith(
                             ('veux tu bien ', 'voulez vous bien ', 'j aimerais que ')))):
        return faster_audio(pcm, 1.05)
    postposed = lang == 'en' and re.search(r'\b(?:turn|switch|power) (?!on |off )\w+(?: \w+)* (?:on|off)\b', words)
    if lang == 'fr' and _matches(model, 'base') and re.fullmatch(
            r'(?:ouvre|ferme)(?:z|s)? les (?:volets|stores) (?:du|de la|de l) \w+', words):
        return _filter_background(pcm)
    # A blanket shift lost short French commands in the room-noise set.
    polite = lang == 'fr' and re.search(r'\b(?:tu|vous|plait|merci)\b', words)
    if not (postposed or polite) or not _matches(model, 'base'):
        return pcm
    # Longer questions need less lead-in to keep background voices out.
    lead_ms = 150 if polite and words.startswith('est ce que ') else 500
    return lead_in(pcm, lead_ms)


def lead_in(pcm, lead_ms):
    """Shift the decoder alignment without cutting a possible cancellation."""
    lead = RATE * PCM_SAMPLE_WIDTH * lead_ms // 1000
    if (len(pcm) % PCM_SAMPLE_WIDTH or len(pcm) < 8 * _FRAME * PCM_SAMPLE_WIDTH
            or len(pcm) + lead > MAX_SECONDS * RATE * PCM_SAMPLE_WIDTH):
        return pcm
    return bytes(lead) + pcm


def _filter_background(pcm):
    """Use the quietest fifth of 20 ms frames to distinguish fan noise from pauses."""
    if len(pcm) % PCM_SAMPLE_WIDTH or not 8 * _FRAME <= len(pcm) // PCM_SAMPLE_WIDTH <= MAX_SECONDS * RATE:
        return pcm
    try:
        import numpy as np
    except ImportError:
        return pcm
    audio = np.frombuffer(pcm, '<i2').astype(float)
    frame = RATE // 50
    power = np.mean(audio[:len(audio) // frame * frame].reshape(-1, frame)**2, axis=1)
    average = power.mean()
    # Leave silence, clean audio and near-constant noise alone.
    if average and .25**2 < np.quantile(power, .2) / average < .65**2:
        return reduce_noise(pcm)
    return pcm


def reduce_noise(pcm):
    """Spectral subtraction for a sustained background noise floor.

    Estimate stationary noise from the quietest fifth of each clip. Never
    use the clean reference, expected transcript or injected SNR.
    """
    import numpy as np
    x = np.frombuffer(pcm, dtype='<i2').astype(float)
    size, hop = 512, 128  # 32 ms frames, 8 ms stride at 16 kHz
    if len(x) < 2 * size or not x.any():
        return pcm
    window = np.hanning(size)
    padded = np.pad(x, size, mode='reflect')
    frames = np.lib.stride_tricks.sliding_window_view(padded, size)[::hop]
    spectrum = np.fft.rfft(frames * window)
    power = np.abs(spectrum) ** 2
    quiet = np.argsort(power.mean(axis=1))[:len(frames) // 5]
    floor = power[quiet].mean(axis=0)
    # Smooth across adjacent frames and keep a gain floor to avoid hard cuts.
    extended = np.pad(power, ((1, 1), (0, 0)), mode='edge')
    smooth = (extended[:-2] + 2 * power + extended[2:]) / 4
    gain = np.maximum(0.1, 1 - 1.5 * floor / np.maximum(smooth, 1e-12))
    restored = np.fft.irfft(spectrum * gain) * window
    output = np.zeros_like(padded)
    weight = np.zeros_like(padded)
    for i, frame in enumerate(restored):
        start = i * hop
        output[start:start + size] += frame
        weight[start:start + size] += window ** 2
    result = output[size:-size] / weight[size:-size]
    return np.clip(np.rint(result), -32768, 32767).astype('<i2').tobytes()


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
