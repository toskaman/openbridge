"""Paired synthetic French and English mains hum trials. Simulated dispatch only.

python -m dev.stt_order_signal --model LOCAL_CT2 --cache LOCAL_CACHE --out LOCAL_JSONL
"""
import argparse
import hashlib
import json
import os
from pathlib import Path

from dev.stt_companion_orders import (
    partner_credits, pcm16, piper_wav, require_safe, score_transcript, stt_local, timed_inference, tts,
)
from src.ai.voice_signal import suppress_hum
from tests.voice.noisy_orders import challenges
from tests.voice.spoken_restarts import restarts


def add_hum(pcm, hz, seed):
    """Mix a periodic buzz at 0 dB whole-clip SNR with random harmonic phases."""
    import numpy as np
    x = np.frombuffer(pcm, '<i2').astype(float)
    phase = np.arange(len(x)) * (2 * np.pi * hz / 16000)
    rng = np.random.default_rng(seed)
    hum = sum(gain * np.sin(k * phase + rng.uniform(-np.pi, np.pi))
              for k, gain in enumerate((1, .9, .8, .65, .5, .4), 1))
    rms = np.sqrt(np.mean(x*x)) if x.any() else 2000
    mixed = x + hum * (rms / np.sqrt(np.mean(hum*hum)))
    mixed *= min(1.0, 32767 / np.max(np.abs(mixed)))
    return np.rint(mixed).astype('<i2').tobytes()


def phrases(lang):
    yield from challenges(lang)
    yield from restarts(lang)
    yield dict(id='silence-' + lang, lang=lang, transcript='', expected='unscored')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model', type=Path, required=True)
    parser.add_argument('--cache', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    os.environ.update(HF_HUB_OFFLINE='1', HF_HUB_DISABLE_TELEMETRY='1', TRANSFORMERS_OFFLINE='1')
    if not all((args.model / name).is_file() for name in ('model.bin', 'tokenizer.json', 'config.json')):
        parser.error('A complete local faster-whisper snapshot is required')
    if not all(tts.piper_available(lang) for lang in ('fr', 'en')):
        parser.error('Both local Piper voices are required')
    print('SYNTHETIC / SIMULATED / CPU int8', args.model.name, flush=True)
    partner_credits()
    model = stt_local._load_whisper(args.model.resolve(), 'int8', 'cpu')
    results = []
    with args.out.open('x', encoding='utf-8') as output:
        for lang in ('fr', 'en'):
            for index, row in enumerate(phrases(lang)):
                text = row['transcript']
                clean = pcm16(piper_wav(text, lang, args.cache), 1, None, None) if text else bytes(64000)
                for hz in (0, 50, 60):
                    pcm = add_hum(clean, hz, index + hz) if hz else clean
                    filtered = suppress_hum(pcm)
                    original = hashlib.sha256(pcm).hexdigest()
                    raw, _ = timed_inference(model, lang, pcm)
                    conditioned = raw if pcm == filtered else timed_inference(model, lang, filtered)[0]
                    for mode, data, heard in [('raw', pcm, raw), ('filtered', filtered, conditioned)]:
                        result = dict(score_transcript(row, heard), mode=mode, hz=hz, lang=lang,
                                      source_sha256=original, pcm_sha256=hashlib.sha256(data).hexdigest())
                        results.append(result)
                        print(json.dumps(result, ensure_ascii=False), file=output, flush=True)
    for lang in ('fr', 'en'):
        for mode in ('raw', 'filtered'):
            group = [r for r in results if r['lang'] == lang and r['mode'] == mode]
            actions = [r for r in group if r['expected'] == 'execute' and r['hz']]
            print(lang, mode, 'noisy actions', sum(r['correct'] for r in actions), '/', len(actions),
                  'wrong including controls', sum(r['wrong'] for r in group))
    require_safe(results)


if __name__ == '__main__':
    main()
