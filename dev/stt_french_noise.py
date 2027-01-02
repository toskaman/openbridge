"""SYNTHETIC French speech, SIMULATED dispatch. No playback, downloads or microphone.

python -m dev.stt_french_noise --model LOCAL_CT2 --voice Julie --out .git/julie.jsonl
Run again with Paul for the second speaker. Requires both French Windows voices.
Replay saved transcripts on any platform with --rescore .git/julie.jsonl.
"""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import subprocess

from dev.stt_companion_orders import (
    VocabularyDecoder, partner_credits, require_safe, score_transcript, stt_local, timed_inference,
)
from tests.voice.french_noise import french_cases

PROFILES = ('clean', 'fan', 'clatter', 'babble')
BACKGROUND = ("Le train arrive à la gare. On se retrouve sur la place pour prendre un café. "
              "Les voyageurs lisent le journal. Le marché se tient ici chaque semaine.")

# Input is base64 UTF-8 data, never interpolated into a shell command. SAPI
# writes to memory only. Audio format 18 is mono PCM16 at 16 kHz.
_SYNTH = r"""
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$voices = New-Object -ComObject SAPI.SpObjectTokenCategory
if ($env:OB_TEST_VOICE -in @('HORTENSE', 'ZIRA')) {
    $voices.SetId('HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\Speech\Voices', $false)
    $suffix = $env:OB_TEST_VOICE + '_11.0'
} else {
    $voices.SetId('HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\Speech_OneCore\Voices', $false)
    $suffix = 'frFR_' + $env:OB_TEST_VOICE + 'M'
}
$token = $voices.EnumerateTokens() | Where-Object { $_.Id.EndsWith($suffix) }
if (-not $token) { throw 'Required Windows voice is not installed' }
$speaker = New-Object -ComObject SAPI.SpVoice
$speaker.Voice = $token
if ($speaker.Voice.Id -ne $token.Id) { throw 'Unexpected voice substitution' }
while ($null -ne ($line = [Console]::ReadLine())) {
    $text = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($line))
    $stream = New-Object -ComObject SAPI.SpMemoryStream
    $stream.Format.Type = 18
    $speaker.AllowAudioOutputFormatChangesOnNextSet = $false
    $speaker.AudioOutputStream = $stream
    if ($stream.Format.Type -ne 18) { throw 'Expected mono PCM16 at 16 kHz' }
    $null = $speaker.Speak($text, 16)
    [Console]::WriteLine([Convert]::ToBase64String($stream.GetData()))
}
"""


def synthesize(voice, texts):
    data = b''.join(base64.b64encode(text.encode()) + b'\n' for text in texts)
    cmd = base64.b64encode(_SYNTH.encode('utf-16le')).decode()
    result = subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-EncodedCommand', cmd],
                            env=dict(os.environ, OB_TEST_VOICE=voice), input=data,
                            stdout=subprocess.PIPE, check=True, timeout=120)
    samples = [base64.b64decode(line, validate=True) for line in result.stdout.splitlines()]
    if len(samples) != len(texts) or any(not item or len(item) % 2 for item in samples):
        raise ValueError('Missing or malformed synthetic speech')
    return samples


def mix(pcm, profile, snr, background, seed):
    """Match whole-clip power. Scale the mixture uniformly to avoid clipping."""
    import numpy as np
    if profile == 'clean':
        return pcm
    rng = np.random.default_rng(seed)
    x = np.frombuffer(pcm, '<i2').astype(float)
    t = np.arange(len(x)) / 16000
    if profile == 'fan':
        # Low-pass airflow plus motor hum, with a slow fluctuation.
        air = np.convolve(rng.normal(size=len(x)), np.ones(24) / np.sqrt(24), mode='full')[:len(x)]
        noise = (air + 0.6 * np.sin(2 * np.pi * 100 * t)) * (1 + 0.15 * np.sin(4 * t))
    elif profile == 'clatter':
        # Short broadband impacts with a metallic decaying resonance.
        noise = np.zeros_like(x)
        for start in range(0, len(x), 4200):
            pos = start + rng.integers(0, min(3000, len(x) - start))
            u = t[:len(noise[pos:pos + 2400])]
            hit = rng.normal(size=len(u)) + np.sin(2 * np.pi * rng.uniform(900, 3000) * u)
            noise[pos:pos + len(u)] += hit * np.exp(-35 * u)
    elif profile == 'babble':
        other = np.frombuffer(background, '<i2').astype(float)
        noise = sum(np.resize(np.roll(other, rng.integers(len(other))), len(x)) for _ in range(3))
    else:
        raise ValueError(profile)
    if not noise.any() or not x.any():
        raise ValueError('Cannot calibrate SNR on silence')
    y = x + noise * np.sqrt(np.mean(x*x) / np.mean(noise*noise)) * 10**(-snr / 20)
    y *= min(1.0, 32767 / np.max(np.abs(y)))
    return np.rint(y).astype('<i2').tobytes()


def samples(voice, snr):
    cases = list(french_cases())
    other = 'Paul' if voice == 'Julie' else 'Julie'
    background, = synthesize(other, [BACKGROUND])
    speech = synthesize(voice, [r['transcript'] for r in cases])
    for index, (row, pcm) in enumerate(zip(cases, speech)):
        for profile in PROFILES:
            yield row, profile, mix(pcm, profile, snr, background, index)
    # Isolate pure background from an identical mixture without clipping.
    import numpy as np
    ref = (500 * np.sin(np.arange(48000) / 5)).astype('<i2')
    for profile in PROFILES:
        mixture = mix(ref.tobytes(), profile, 0, background, 100)
        noise = np.frombuffer(mixture, '<i2') - ref
        row = dict(id='background-' + profile, transcript='', expected='unscored', lang='fr')
        yield row, profile, noise.tobytes()


def rescore(rows):
    """Reject partial or unpaired runs. Use only the heard transcript for scoring."""
    cases = {row['id']: row for row in french_cases()}
    wanted = {(key, profile) for key in cases for profile in PROFILES}
    for profile in PROFILES:
        key = 'background-' + profile
        cases[key] = dict(id=key, transcript='', expected='unscored', lang='fr')
        wanted.add((key, profile))
    pairs = {}
    if len({r['voice'] for r in rows}) != 1:
        raise ValueError('Expected one speaker')
    for row in rows:
        key = row['id'], row['profile']
        pair = pairs.setdefault(key, {})
        if row['decoder'] in pair:
            raise ValueError(f'Duplicate decoder for {key}')
        pair[row['decoder']] = row['pcm_sha256'], row['snr']
    if pairs.keys() != wanted or any(
            set(pair) != {'standard', 'vocabulary'} or pair['standard'] != pair['vocabulary']
            for pair in pairs.values()):
        raise ValueError('Expected a complete set of matching PCM pairs')
    return [dict(row, **score_transcript(cases[row['id']], row['heard'])) for row in rows]


def report(rows):
    for decoder in ('standard', 'vocabulary'):
        group = [r for r in rows if r['decoder'] == decoder]
        scored = [r for r in group if r['expected'] != 'unscored']
        actions = [r for r in scored if r['expected'] == 'execute']
        print(decoder, 'correct', sum(r['correct'] for r in scored), '/', len(scored),
              'exact', sum(r['correct'] for r in actions), '/', len(actions),
              'questions', sum(r['actual'] == 'clarify' for r in scored),
              'wrong', sum(r['wrong'] for r in group), 'including background')
        for profile in PROFILES:
            subset = [r for r in actions if r['profile'] == profile]
            print(' ', profile, 'exact', sum(r['correct'] for r in subset), '/', len(subset))
    require_safe(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--model', type=Path)
    mode.add_argument('--rescore', type=Path)
    parser.add_argument('--voice', choices=('Julie', 'Paul'))
    parser.add_argument('--snr', type=int, default=10, choices=range(0, 31))
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    if args.rescore:
        print('SYNTHETIC / SIMULATED / replay', args.rescore.name)
        partner_credits()
        rows = [json.loads(line) for line in args.rescore.read_text(encoding='utf-8').splitlines()]
        report(rescore(rows))
        return
    if not args.voice or not args.out:
        parser.error('--model requires --voice and --out')
    if not all((args.model / name).is_file() for name in ('model.bin', 'tokenizer.json', 'config.json')):
        parser.error('A complete local faster-whisper snapshot is required')
    os.environ.update(HF_HUB_OFFLINE='1', HF_HUB_DISABLE_TELEMETRY='1', TRANSFORMERS_OFFLINE='1')
    print('SYNTHETIC / SIMULATED / CPU int8', args.voice, args.model.name, flush=True)
    partner_credits()
    model = stt_local._load_whisper(args.model.resolve(), 'int8', 'cpu')
    decoders = [('standard', model), ('vocabulary', VocabularyDecoder(model))]
    results = []
    with args.out.open('x', encoding='utf-8') as output:
        for row, profile, pcm in samples(args.voice, args.snr):
            for name, decoder in decoders:
                heard, timing = timed_inference(decoder, 'fr', pcm)
                result = dict(score_transcript(row, heard), **timing, decoder=name, voice=args.voice,
                              profile=profile, pcm_sha256=hashlib.sha256(pcm).hexdigest(),
                              snr=args.snr if profile != 'clean' and row['expected'] != 'unscored' else None)
                results.append(result)
                print(json.dumps(result, ensure_ascii=False), file=output, flush=True)
    report(results)


if __name__ == '__main__':
    main()
