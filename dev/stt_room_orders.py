"""Paired room reflections with fan or impact noise. Synthetic, simulated only.

python -m dev.stt_room_orders --model LOCAL_CT2 --cache LOCAL_CACHE --out LOCAL_JSONL
python -m dev.stt_room_orders --rescore LOCAL_JSONL
"""
import argparse
import hashlib
import json
import os
from pathlib import Path

from dev.stt_companion_orders import (
    VocabularyDecoder, partner_credits, pcm16, piper_wav, require_safe, score_transcript,
    stt_local, timed_inference, tts,
)
from dev.stt_french_noise import mix
from src.ai.voice_signal import order_audio
from tests.voice.room_orders import room_cases


def room_audio(pcm, profile, seed):
    """Add three early reflections before mixing background at 8 dB clip SNR."""
    if profile == 'clean':
        return pcm
    import numpy as np
    x = np.frombuffer(pcm, '<i2').astype(float)
    reflected = x.copy()
    for delay, gain in ((272, .38), (624, -.24), (1072, .14)):
        reflected[delay:] += gain * x[:-delay]
    reflected *= min(1., 32767 / max(1., np.abs(reflected).max()))
    return mix(np.rint(reflected).astype('<i2').tobytes(), profile, 8, None, seed)


def capture(args, cases):
    model = stt_local._load_whisper(args.model.resolve(), 'int8', 'cpu')
    if args.vocabulary:
        model = VocabularyDecoder(model)
    with args.out.open('x', encoding='utf-8') as output:
        for i, row in enumerate(cases.values()):
            lang = row['lang']
            clean = pcm16(piper_wav(row['transcript'], lang, args.cache), 1, None, None)
            for profile in ('clean', 'fan', 'clatter'):
                pcm = order_audio(room_audio(clean, profile, i), 'faster-whisper', args.model.resolve(), lang=lang)
                heard, _ = timed_inference(model, lang, pcm)
                record = dict(id=row['id'], heard=heard, profile=profile, vocabulary=args.vocabulary,
                              pcm_sha256=hashlib.sha256(pcm).hexdigest())
                print(json.dumps(record, ensure_ascii=False), file=output, flush=True)
                yield record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model', type=Path)
    parser.add_argument('--cache', type=Path)
    parser.add_argument('--out', type=Path)
    parser.add_argument('--rescore', type=Path)
    parser.add_argument('--vocabulary', action='store_true', help='Offline decoder experiment only')
    args = parser.parse_args()
    os.environ.update(HF_HUB_OFFLINE='1', HF_HUB_DISABLE_TELEMETRY='1', TRANSFORMERS_OFFLINE='1',
                      OPENBRIDGE_VOICE_DOWNLOAD='0')
    print('SYNTHETIC / SIMULATED / CPU int8', flush=True)
    partner_credits()
    cases = {r['id']: r for lang in ('fr', 'en') for r in room_cases(lang)}
    if args.rescore:
        records = map(json.loads, args.rescore.read_text(encoding='utf-8').splitlines())
    else:
        if not (args.model and args.cache and args.out) or not all(
                (args.model / name).is_file() for name in ('model.bin', 'tokenizer.json', 'config.json')):
            parser.error('Supply a local faster-whisper snapshot, cache and output path')
        if not all(tts.piper_available(lang) for lang in ('fr', 'en')):
            parser.error('Both local Piper voices are required')
        records = capture(args, cases)
    results = []
    pending = {(key, profile) for key in cases for profile in ('clean', 'fan', 'clatter')}
    for record in records:
        row = cases[record['id']]
        pending.remove((record['id'], record['profile']))
        results.append(dict(score_transcript(row, record['heard']), lang=row['lang'], profile=record['profile']))
    if pending:
        parser.error('Incomplete recording set')
    for lang in ('fr', 'en'):
        for profile in ('clean', 'fan', 'clatter'):
            group = [r for r in results if r['lang'] == lang and r['profile'] == profile]
            actions = [r for r in group if r['expected'] == 'execute']
            print(lang, profile, 'correct', sum(r['correct'] for r in group), '/', len(group),
                  'actions', sum(r['correct'] for r in actions), '/', len(actions),
                  'questions', sum(r['actual'] == 'clarify' for r in group),
                  'wrong', sum(r['wrong'] for r in group))
    require_safe(results)


if __name__ == '__main__':
    main()
