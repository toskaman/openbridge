"""STT noise robustness: WER vs additive noise SNR on corpus_audio_fr.

Mixes white noise at several SNR levels into every clip and scores each
faster-whisper model (local ct2 dir or HF id). Proves the command model
holds up in noisy rooms, not just clean TTS.

Usage: python -m dev.stt_noise_bench --models runs/wtiny-fr3-ct2,tiny
"""
import argparse
import json
import sys
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.ai import voice_normalize as VN  # noqa: E402

CORPUS = ROOT / 'tests' / 'voice' / 'corpus_audio_fr' / 'manifest.json'
SNRS = (None, 20, 10, 5)


def lev(a, b):
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--models', default='runs/wtiny-fr3-ct2,tiny')
    args = ap.parse_args()
    from faster_whisper import WhisperModel
    items = json.loads(CORPUS.read_text(encoding='utf-8-sig'))
    wavs = []
    for it in items:
        with wave.open(str(CORPUS.parent / it['file']), 'rb') as w:
            n = w.getnframes()
            pcm = np.frombuffer(w.readframes(n), dtype=np.int16).astype(np.float32) / 32768.0
        wavs.append((it['transcript'], pcm))
    rng = np.random.default_rng(3)
    rep = {}
    for mid in args.models.split(','):
        model = WhisperModel(mid, device='cpu', compute_type='int8')
        row = {}
        for snr in SNRS:
            tw = te = 0
            for ref, pcm in wavs:
                x = pcm
                if snr is not None:
                    sig = np.mean(pcm ** 2)
                    noise = rng.normal(0, 1, len(pcm)).astype(np.float32)
                    noise *= np.sqrt(sig / (10 ** (snr / 10) * np.mean(noise ** 2)))
                    x = np.clip(pcm + noise, -1, 1)
                segs, _ = model.transcribe(x, language='fr', beam_size=1)
                hyp = VN.fold(' '.join(s.text for s in segs))
                rw = VN.fold(ref).split()
                tw += len(rw)
                te += lev(rw, hyp.split())
            row['clean' if snr is None else f'snr{snr}'] = round(te / max(1, tw), 4)
        rep[mid] = row
        print(mid, json.dumps(row), flush=True)
    Path('artifacts/stt_noise.json').write_text(json.dumps(rep, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
