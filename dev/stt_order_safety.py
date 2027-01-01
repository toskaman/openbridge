"""Evaluate local Whisper on matched noisy requests and counterexamples.

python -m dev.stt_order_safety --model LOCAL_CT2 --cache CACHE --out OUTPUT.jsonl
Use --voice Julie or --voice Paul for the two optional French Windows voices.
The normal mode is the unpadded baseline. The pad mode adds 250 ms of silence.
Request normal, vocab and prompt together to score their agreement as well.
No microphone, playback, device dispatch or cloud inference.
"""
import argparse
import hashlib
import json
import os
import re
from pathlib import Path

from dev.stt_companion_orders import (
    VocabularyDecoder, partner_credits, pcm16, piper_wav, pre_roll, require_safe,
    score_transcript, stt_local, timed_inference, tts,
)
from dev.stt_french_noise import synthesize
from dev.stt_room_orders import room_audio
from src.ai.voice_normalize import fold
from src.ai.voice_orders import screen
from src.ai.voice_signal import order_audio
from tests.voice.negative_controls import controls
from tests.voice.room_orders import room_cases


class RequestVocabulary(VocabularyDecoder):
    """Fixed offline prompts without target names or reference sentences."""

    prompts = {
        'fr': ("Domotique. Ne pas, jamais, annule, attention. Pourrais-tu, pouvez-vous, s'il vous plaît, "
               "allume, éteins, mets, mettre, en marche, en route, à l'arrêt, ouvre, ferme. "
               "Lampe, lumière, télé, volets."),
        'en': ("Home automation. Don't, never, cancel, wait. Could you, please, turn on, turn off, "
               "switch, close, open, in the, any, light, lamp, TV, blinds."),
    }


def trials(voice, cache):
    for lang in (('fr', 'en') if voice == 'piper' else ('fr',)):
        for group, seed in ((controls, 201), (room_cases, 0 if lang == 'fr' else 16)):
            cases = list(group(lang))
            if voice == 'piper':
                clips = (pcm16(piper_wav(r['transcript'], lang, cache), 1, None, None) for r in cases)
            else:
                clips = synthesize(voice, [r['transcript'] for r in cases])
                seed += 101
            for i, (row, clean) in enumerate(zip(cases, clips)):
                for profile in ('fan', 'clatter'):
                    yield row, profile, room_audio(clean, profile, seed + i)


def decode(model, lang, pcm, mode):
    if mode == 'pad':
        pcm = pre_roll(pcm)
    elif mode == 'slow':
        import numpy as np
        samples = np.frombuffer(pcm, '<i2').astype(float)
        pcm = np.interp(np.arange(0, len(samples), .94), np.arange(len(samples)), samples).astype('<i2').tobytes()
    elif mode == 'vocab':
        model = VocabularyDecoder(model)
    elif mode == 'prompt':
        model = RequestVocabulary(model)
    elif mode != 'normal':
        raise ValueError(mode)
    return timed_inference(model, lang, pcm)[0]


def select_transcript(raw, vocabulary, request, lang):
    """Offline hypothesis only. Never let a prompt add a verb, room or qualifier."""
    if lang != 'fr' or fold(vocabulary) != fold(request) or screen(vocabulary, lang):
        return raw
    # Compare two prompts on the same local model. Require a single
    # differing noun after an explicit state request, preserving every
    # word outside it, especially cancellations and numbers.
    match = re.fullmatch(
        r'((?:(?:tu peux|peux tu|vous pouvez(?: vous)?|pouvez vous) )?'
        r'(?:mets?|mettre) (?:a l arret|en marche|en route) la )'
        r'(?:langue|lente)( (?:du|de la|de l) \w+(?: \w+){0,2})', fold(raw))
    if match and fold(vocabulary) == match[1] + 'lampe' + match[2]:
        return vocabulary
    return raw


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--cache', type=Path, required=True)
    parser.add_argument('--voice', choices=('piper', 'Julie', 'Paul'), default='piper')
    parser.add_argument('--modes', nargs='+', choices=('normal', 'prompt', 'vocab', 'slow', 'pad'),
                        default=('normal', 'prompt', 'vocab', 'slow', 'pad'))
    args = parser.parse_args()
    os.environ.update(HF_HUB_OFFLINE='1', HF_HUB_DISABLE_TELEMETRY='1', TRANSFORMERS_OFFLINE='1',
                      OPENBRIDGE_VOICE_DOWNLOAD='0')
    if not all((args.model / name).is_file() for name in ('model.bin', 'tokenizer.json', 'config.json')):
        parser.error('Supply a complete local faster-whisper snapshot')
    if args.voice == 'piper' and not all(tts.piper_available(lang) for lang in ('fr', 'en')):
        parser.error('Both local Piper voices are required')
    print('SYNTHETIC / SIMULATED / CPU int8', args.voice, flush=True)
    partner_credits()
    model = stt_local._load_whisper(args.model.resolve(), 'int8', 'cpu')
    results = []
    with args.out.open('x', encoding='utf-8') as output:
        for row, profile, raw in trials(args.voice, args.cache):
            pcm = order_audio(raw, 'faster-whisper', args.model.resolve())
            readings = {mode: decode(model, row['lang'], pcm, mode) for mode in args.modes}
            if {'normal', 'prompt', 'vocab'} <= readings.keys():
                readings['agreement'] = select_transcript(
                    readings['normal'], readings['vocab'], readings['prompt'], row['lang'])
            for mode, heard in readings.items():
                item = dict(score_transcript(row, heard), lang=row['lang'], voice=args.voice, profile=profile,
                            mode=mode, pcm_sha256=hashlib.sha256(pcm).hexdigest())
                results.append(item)
                print(json.dumps(item, ensure_ascii=False), file=output, flush=True)
    for lang in sorted({r['lang'] for r in results}):
        for mode in sorted({r['mode'] for r in results}):
            group = [r for r in results if r['lang'] == lang and r['mode'] == mode]
            actions = [r for r in group if r['expected'] == 'execute']
            print(lang, mode, 'correct', sum(r['correct'] for r in group), '/', len(group),
                  'exact actions', sum(r['correct'] for r in actions), '/', len(actions),
                  'questions', sum(r['actual'] == 'clarify' for r in group),
                  'wrong', sum(r['wrong'] for r in group))
    require_safe(results)


if __name__ == '__main__':
    main()
