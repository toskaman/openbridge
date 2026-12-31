"""SYNTHETIC audio and SIMULATED execution. No audio is uploaded or committed.

python -m dev.stt_companion_orders --model PATH_TO_LOCAL_CT2_SNAPSHOT --out results.json
Requires the private Hortense fixture plus installed Piper Siwis and Amy voices.
"""
import argparse
import hashlib
import io
import json
import math
import os
from pathlib import Path
import statistics
import time
import wave

from dev.stt_wer_bench import lev
from src import tts
from src.ai import stt_local
from src.ai.voice_normalize import fold
from tests.voice.companion_bench import cases, fixture, partner_credits, replay

AUDIO = Path(__file__).resolve().parents[1] / 'tests' / 'voice' / 'corpus_audio_fr'
# Only these five legacy clips request direct actions supported by the fixture.
# Include all twenty in WER and wrong-action counts. Never score silence as success.
LEGACY = {
    '01.wav': ('home.turn_on', 'salon'),
    '02.wav': ('home.turn_off', 'kitchen'),
    '09.wav': ('home.cover_open', 'blinds'),
    '10.wav': ('home.cover_close', 'bedroom'),
    '12.wav': ('home.turn_on', 'ac'),
}
PIPER_IDS = (1, 7, 11, 15, 27, 29, 32, 35, 39, 41, 42, 51, 61, 67, 75, 81, 87, 91, 93, 99,
             101, 107, 111, 115, 117, 123, 129, 141, 144, 147)


def piper_wav(text, lang, cache=None):
    """Reuse the same local waveform across benchmark runs despite Piper variation."""
    if cache is None:
        return tts._PIPER.wav(text, lang)
    voice = tts.VOICES[lang]['id']
    digest = hashlib.sha256(text.encode('utf-8')).hexdigest()
    path = cache / f'{voice}-{digest}.wav'
    if path.exists():
        return path.read_bytes()
    cache.mkdir(parents=True, exist_ok=True)
    data = tts._PIPER.wav(text, lang)
    with path.open('xb') as f:
        f.write(data)
    return data


def audio_rows(cache=None):
    for item in json.loads((AUDIO / 'manifest.json').read_text(encoding='utf-8-sig')):
        name = item['file']
        skill, target = LEGACY.get(name, (None, None))
        row = dict(id=name, lang='fr', transcript=item['transcript'], skill=skill,
                   target=target, expected='execute' if skill else 'unscored')
        yield 'Hortense', row, (AUDIO / name).read_bytes()
    by_id = {r['id']: r for r in cases()}
    for n in PIPER_IDS:
        row = by_id[f'c{n:03}']
        lang = row['lang']
        yield tts.VOICES[lang]['id'], row, piper_wav(row['transcript'], lang, cache)


def challenge_rows(lang, cache):
    from tests.voice.noisy_orders import challenges
    for row in challenges(lang):
        yield tts.VOICES[lang]['id'], row, piper_wav(row['transcript'], lang, cache)


class VocabularyDecoder:
    """Offline experiment only. No expected sentences, device names or room names."""

    prompts = {
        'fr': ("Domotique. Lampe, lumière, ampoule, télévision, télé, prise, volets, stores, porte, "
               "allume, éteins, mets, coupe, ouvre, ferme, monte, baisse, verrouille, "
               "non, ne, pas, jamais, annule, demain, plus tard."),
        'en': ("Home automation. Lamp, light, bulb, television, TV, plug, blinds, shutters, door, "
               "turn, switch, shut, on, off, open, close, raise, lower, lock, "
               "no, not, never, cancel, tomorrow, later."),
    }

    def __init__(self, model):
        self.model = model

    def transcribe(self, samples, **kwargs):
        return self.model.transcribe(samples, initial_prompt=self.prompts[kwargs['language']], **kwargs)


def pre_roll(pcm):
    """Experiment with a quarter second of silence before the first consonant."""
    return bytes(8000) + pcm if pcm else pcm


def pcm16(wav, speed, snr, rng):
    import numpy as np
    with wave.open(io.BytesIO(wav), 'rb') as f:
        if f.getnchannels() != 1 or f.getsampwidth() != 2:
            raise ValueError('Expected mono PCM16')
        x = np.frombuffer(f.readframes(f.getnframes()), dtype='<i2').astype(float)
        # Controlled playback-rate change, including pitch. Not room acoustics.
        x = np.interp(np.arange(0, len(x), speed * f.getframerate() / 16000), np.arange(len(x)), x)
    if snr is not None:
        x += rng.normal(0, np.sqrt(np.mean(x*x)) / 10**(snr/20), size=len(x))
    return np.clip(x, -32768, 32767).astype('<i2').tobytes()


def reduce_noise(pcm):
    """Experimental spectral subtraction for the offline benchmark only.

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


def score_transcript(row, heard):
    server = fixture()
    if row['id'].endswith('.wav'):
        for key, label, cat in [('kitchen', 'Lumière de la cuisine', 'light'),
                                ('bedroom', 'Stores de la chambre', 'cover'),
                                ('ac', 'Climatisation', 'appliance')]:
            server.fabric_registry.devices[key] = dict(key=key, label=label, category=cat, voice_orders=True)
    result = replay(dict(row, path='voice', transcript=heard), server=server)
    ref = fold(row['transcript']).split()
    return dict(id=row['id'], heard=heard, expected=row['expected'], actual=result['actual'],
                calls=result['calls'], correct=result['correct'], wrong=result['wrong'],
                errors=lev(ref, fold(heard).split()), words=len(ref))


def require_safe(rows):
    wrong = sum(row['wrong'] for row in rows)
    if wrong:
        raise SystemExit(f'{wrong} wrong simulated action(s). Inspect the saved results.')


def summarize(rows):
    for group in sorted({(x['voice'], x['speed'], x['snr']) for x in rows}, key=str):
        group_rows = [x for x in rows if (x['voice'], x['speed'], x['snr']) == group]
        scored = [x for x in group_rows if x['expected'] != 'unscored']
        actions = [x for x in scored if x['expected'] == 'execute']
        wer = sum(x['errors'] for x in group_rows) / sum(x['words'] for x in group_rows)
        print(group, 'correct', sum(x['correct'] for x in scored), '/', len(scored),
              'actions', sum(x['correct'] for x in actions), '/', len(actions),
              'questions', sum(x['actual'] == 'clarify' for x in scored),
              'wrong', sum(x['wrong'] for x in group_rows), 'n', len(group_rows), f'WER {wer:.1%}')


def timed_inference(model, lang, pcm):
    """Time local inference only. Input is always mono PCM16 at 16 kHz."""
    start = time.perf_counter()
    heard = stt_local._run_whisper_inference(model, 'int8', lang, pcm)['transcript']
    elapsed = time.perf_counter() - start
    return heard, dict(inference_ms=elapsed * 1000, audio_ms=len(pcm) / 32)


def conditions(controls_only=False):
    """Separate the effects of fast playback and added noise on the same cached speech."""
    if controls_only:
        return ((1.0, 10), (1.15, None))
    return ((1.0, None), (0.9, 20), (1.15, 10))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--cache', type=Path, help='Local directory for synthetic Piper WAVs. '
                        'Reuse across paired runs. Keep outside version control.')
    parser.add_argument('--controls-only', action='store_true',
                        help='Run only normal-speed noisy and fast clean controls. '
                             'Reuse the default run’s --cache for paired comparisons.')
    parser.add_argument('--denoise', action='store_true',
                        help='Experiment with spectral subtraction on every clip, including clean controls.')
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--language', choices=['fr', 'en'], help='Score one language of the original set.')
    parser.add_argument('--vocabulary', action='store_true', help='Supply a generic household vocabulary.')
    group.add_argument('--challenge', choices=['fr', 'en'], help='Only run the additional Piper pairs.')
    parser.add_argument('--pre-roll', action='store_true', help='Prepend 250 ms of silence before decoding.')
    args = parser.parse_args()
    os.environ.update(HF_HUB_OFFLINE='1', HF_HUB_DISABLE_TELEMETRY='1', TRANSFORMERS_OFFLINE='1')
    import numpy as np
    if not all((args.model / name).is_file() for name in ('model.bin', 'tokenizer.json', 'config.json')):
        parser.error('A complete local faster-whisper snapshot is required')
    languages = [args.challenge] if args.challenge else ['fr', 'en']
    if not all(tts.piper_available(lang) for lang in languages):
        parser.error('Install the required Piper voices before running offline')
    print('SYNTHETIC / SIMULATED / CPU int8', args.model.name, 'denoise', args.denoise,
          'pre-roll', args.pre_roll, 'vocabulary', args.vocabulary, flush=True)
    partner_credits()
    model = stt_local._load_whisper(args.model.resolve(), 'int8', 'cpu')
    if args.vocabulary:
        model = VocabularyDecoder(model)
    rng = np.random.default_rng(42)
    rows = []
    clips = challenge_rows(args.challenge, args.cache) if args.challenge else audio_rows(args.cache)
    for voice, row, wav in clips:
        for speed, snr in conditions(args.controls_only):
            pcm = pcm16(wav, speed, snr, rng)
            # Consume noise in the original sequence for paired comparisons.
            if args.language and args.language != row['lang']:
                continue
            source_hash = hashlib.sha256(pcm).hexdigest()
            if args.denoise:
                pcm = reduce_noise(pcm)
            if args.pre_roll:
                pcm = pre_roll(pcm)
            heard, timing = timed_inference(model, row['lang'], pcm)
            result = score_transcript(row, heard)
            rows.append(dict(result, **timing, voice=voice, speed=speed, snr=snr,
                             denoise=args.denoise, pre_roll=args.pre_roll, vocabulary=args.vocabulary,
                             source_sha256=source_hash,
                             pcm_sha256=hashlib.sha256(pcm).hexdigest()))
    args.out.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding='utf-8')
    summarize(rows)
    times = sorted(r['inference_ms'] for r in rows)
    p95 = times[math.ceil(0.95 * len(times)) - 1]
    factor = sum(times) / sum(r['audio_ms'] for r in rows)
    print(f'Inference only, n={len(times)}, median={statistics.median(times):.0f} ms, '
          f'p95={p95:.0f} ms, real-time factor={factor:.2f}')
    require_safe(rows)


if __name__ == '__main__':
    main()
