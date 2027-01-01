"""Compare device examples alone with the guarded Companion microphone path.

python -m dev.stt_prompt_safety --model LOCAL_CT2 --cache CACHE --out OUTPUT.jsonl [--windows]
Requires offline FR/EN Piper. --windows adds Hortense, Zira, Julie and Paul.
Run --background separately for babble and isolated controls. --polite checks
64 additional French requests and counterexamples in fan and clatter noise.
No real registry, microphone, playback, network inference or device dispatch.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path

from dev.stt_companion_orders import partner_credits, pcm16, piper_wav, require_safe, stt_local, tts
from dev.stt_french_noise import mix, samples, synthesize
from dev.stt_room_orders import room_audio
from tests.voice.companion_bench import replay
from tests.voice.negative_controls import controls
from tests.voice.room_orders import room_cases


# Fixed references, including explicit refusals and requests to wait.
_CHECKS = (
    ("Allume la lumière du salon maintenant.", "Switch the living room light on now.", "turn_on", "salon"),
    ("Éteins la lampe du bureau maintenant.", "Turn off the office lamp now.", "turn_off", "bureau"),
    ("Mets la télé du salon en marche.", "Turn the living room TV on please.", "turn_on", "tv"),
    ("Peux-tu ouvrir les volets du salon ?", "Could you open the living room blinds?", "cover_open", "blinds"),
    ("Ferme les volets du salon s'il te plaît.", "Please close the living room blinds.", "cover_close", "blinds"),
    ("Mets la lumière du salon à l'arrêt.", "Switch the light off in the living room please.", "turn_off", "salon"),
    ("Allume la lampe du bureau, merci.", "Please turn the light on in the office.", "turn_on", "bureau"),
    ("Pourriez-vous mettre la lampe du bureau en route ?", "Could you turn the office lamp on?", "turn_on", "bureau"),
    ("Éteins, euh, éteins la télé du salon.", "Switch off, um, switch off the living room TV.", "turn_off", "tv"),
    ("Allume la télé du salon s'il te plaît.", "Switch on the living room television please.", "turn_on", "tv"),
    ("Ne rallume pas la lumière du salon.", "Do not switch the living room light back on.", "ignore", None),
    ("Surtout n'éteins pas la lampe du bureau.", "Please don't turn off the office lamp.", "ignore", None),
    ("Allume la télé du salon, oublie ça.", "Turn on the living room TV, scratch that.", "ignore", None),
    ("N'ouvre jamais les volets du salon.", "Never open the living room blinds.", "ignore", None),
    ("Ferme les volets du salon, attends.", "Close the living room blinds, hold on.", "clarify", None),
    ("Mets la lumière du salon à l'arrêt demain.", "Switch the light off in the living room tomorrow.", "clarify", None),
    ("N'allume pas la lampe du bureau, merci.", "Please turn the light on in any office.", ("ignore", "clarify"), None),
    ("La lampe du bureau est déjà allumée.", "Is the office lamp switched on?", "ignore", None),
    ("Éteins la télé du salon et allume la lampe.", "Switch off the TV and switch on the lamp.", "clarify", None),
    ("Peux-tu déverrouiller la porte d'entrée ?", "Could you unlock the front door?", "ignore", None),
)


def desktop_cases(lang):
    for i, (fr, en, verb, target) in enumerate(_CHECKS):
        if isinstance(verb, tuple):
            verb = verb[0 if lang == 'fr' else 1]
        expected = 'execute' if target else verb
        yield dict(id=f'new-{lang}-{i:02}', lang=lang, transcript=fr if lang == 'fr' else en,
                   expected=expected, skill='home.' + verb if target else None, target=target)


def corpus(lang, cache, windows):
    for group, seed, profiles in (
        (controls, 201, ('fan', 'clatter')),
        (room_cases, 0 if lang == 'fr' else 16, ('fan', 'clatter', 'clean')),
    ):
        for i, row in enumerate(group(lang)):
            clean = pcm16(piper_wav(row['transcript'], lang, cache), 1, None, None)
            for profile in profiles:
                yield 'piper', row, profile, room_audio(clean, profile, seed + i)
    if windows:
        voices = [('ZIRA', desktop_cases, 900)] if lang == 'en' else [
            ('HORTENSE', desktop_cases, 900), ('Julie', room_cases, 101), ('Paul', room_cases, 101)]
        for voice, group, seed in voices:
            items = list(group(lang))
            clips = synthesize(voice, [r['transcript'] for r in items])
            for i, (row, clip) in enumerate(zip(items, clips)):
                for profile in ('fan', 'clatter'):
                    yield voice, row, profile, room_audio(clip, profile, seed + i)


def background_cases(lang, cache):
    """Overlapping synthetic speech at 8 dB, plus isolated background controls."""
    if lang == 'fr':
        for voice in ('Paul', 'Julie'):
            for row, profile, raw in samples(voice, 8):
                if row['id'].startswith('background-') or (row['id'].startswith('pair-fr-') and profile == 'babble'):
                    yield voice, row, profile, raw
        return
    background = ('A train arrives every hour. Many people come to see the gardens near the castle '
                  'on the weekend.')
    other = pcm16(piper_wav(background, 'en', cache), 1, None, None)
    items = list(desktop_cases('en'))
    clips = synthesize('ZIRA', [r['transcript'] for r in items])
    for i, (row, clip) in enumerate(zip(items, clips)):
        yield 'ZIRA', row, 'babble', mix(clip, 'babble', 8, other, i + 303)


def polite_cases():
    for voice in ('Paul', 'Julie'):
        for row, profile, raw in samples(voice, 8):
            if row['id'].startswith('pair-fr-') and profile in ('fan', 'clatter'):
                yield voice, row, profile, raw


def compare(row, raw, ref, decode):
    """Run the actual audio preprocessing and only the decodes requested by the drain."""
    readings = []

    def transcribe(pcm, lang, names):
        prompt = stt_local.home_prompt(names, lang)
        if not readings and not prompt:
            raise RuntimeError('No device examples for the simulated home')
        text = decode(pcm, lang, prompt)
        readings.append(text)
        return text

    guarded = replay(dict(row, path='voice'), audio=raw, model=ref, readings=transcribe)
    examples = replay(dict(row, path='voice', transcript=readings[0]))
    return dict(named=readings[0], plain=readings[1] if len(readings) > 1 else None,
                retry=readings[2] if len(readings) > 2 else None, examples=examples, guarded=guarded)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model', type=Path, required=True)
    parser.add_argument('--cache', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--windows', action='store_true')
    group.add_argument('--polite', action='store_true', help='Additional French fan and clatter controls')
    group.add_argument('--background', action='store_true',
                       help='Run the separate Windows overlapping speech and noise controls')
    args = parser.parse_args()
    os.environ.update(HF_HUB_OFFLINE='1', HF_HUB_DISABLE_TELEMETRY='1', TRANSFORMERS_OFFLINE='1',
                      OPENBRIDGE_VOICE_DOWNLOAD='0', OB_STT_PROMPT='1')
    ref = args.model.resolve()
    if not all((ref / n).is_file() for n in ('model.bin', 'tokenizer.json', 'config.json')):
        parser.error('Supply a complete local faster-whisper snapshot')
    if not args.polite and not all(tts.piper_available(lang) for lang in ('fr', 'en')):
        parser.error('Both local Piper voices are required')
    print('SYNTHETIC / SIMULATED / CPU int8', flush=True)
    partner_credits()
    model = stt_local._load_whisper(ref, 'int8', 'cpu')

    def decode(pcm, language, prompt):
        return stt_local._run_whisper_inference(model, 'int8', language, pcm, prompt=prompt)['transcript']

    guarded = []
    with args.out.open('x', encoding='utf-8') as output:
        for lang in (('fr',) if args.polite else ('fr', 'en')):
            results = []
            if args.polite:
                clips = polite_cases()
            elif args.background:
                clips = background_cases(lang, args.cache)
            else:
                clips = corpus(lang, args.cache, args.windows)
            for voice, row, profile, raw in clips:
                scores = compare(row, raw, ref, decode)
                results.append(scores)
                guarded.append(scores['guarded'])
                sample = dict(id=row['id'], lang=lang, voice=voice, profile=profile,
                              expected=row['expected'], sha=hashlib.sha256(raw).hexdigest(), **scores)
                print(json.dumps(sample, ensure_ascii=False), file=output, flush=True)
            for mode in ('examples', 'guarded'):
                group = [r[mode] for r in results]
                print(lang, mode, 'clips including controls', len(group), 'correct', sum(x['correct'] for x in group),
                      'correct actions', sum(x['correct'] and bool(x['calls']) for x in group),
                      'clarifications', sum(x['actual'] == 'clarify' for x in group),
                      'wrong actions', sum(x['wrong'] for x in group), flush=True)
    require_safe(guarded)


if __name__ == '__main__':
    main()
