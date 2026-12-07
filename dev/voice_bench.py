"""Baseline bench of the deterministic voice pipeline (no model, no network).

Measures, over tests/voice/corpus_audio_fr/manifest.json transcripts:
  * fold / repair / detect_lang / compile_intent / quick_intent latency (p50/p95/mean)
  * WAV validity: 16 kHz PCM16 mono, <= 15 s, speech energy present (VAD proxy)
  * peak RSS of the bench process

Same script = same protocol on PC and later on tablet (compare numbers, not
machines). STT/LLM model numbers (WER, RTF, NLU exact-match) plug in later
beside this baseline: STT = faster-whisper tiny vs base on the WAVs,
NLU = intent.gguf candidates on the transcripts.

Usage:  python -m dev.voice_bench [--out artifacts/voice_bench.json]
"""
import json
import os
import statistics
import sys
import time
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.ai import voice_normalize as VN  # noqa: E402
from src.ai.voice_intent import compile_intent  # noqa: E402

CORPUS = ROOT / 'tests' / 'voice' / 'corpus_audio_fr' / 'manifest.json'
MIN_RMS = 300  # silence floor proxy: Hortense synth is ~2000-3000


def timeit(fn, *args, **kw):
    t0 = time.perf_counter()
    out = fn(*args, **kw)
    return out, (time.perf_counter() - t0) * 1000.0


def wav_stats(path):
    with wave.open(str(path), 'rb') as w:
        assert (w.getframerate(), w.getsampwidth(), w.getnchannels()) == (16000, 2, 1), path
        n = w.getnframes()
        assert n <= 16000 * 15, f'{path}: over the 15 s STT clip cap'
        import math
        import struct
        raw = w.readframes(n)
        rms = math.sqrt(sum(x * x for x in struct.unpack('<%dh' % n, raw)) / n)
    return {'seconds': round(n / 16000, 2), 'rms': int(rms), 'speech': rms >= MIN_RMS}


def main():
    out = None
    args = sys.argv[1:]
    if '--out' in args:
        out = Path(args[args.index('--out') + 1])
    items = json.loads(CORPUS.read_text(encoding='utf-8-sig'))
    lat = {'fold': [], 'detect_lang': [], 'compile_intent': []}
    outcomes, audio = {}, []
    for it in items:
        text = it['transcript']
        _, dt = timeit(VN.fold, text)
        lat['fold'].append(dt)
        if hasattr(VN, 'repair'):
            _, dt = timeit(VN.repair, VN.fold(text))
            lat.setdefault('repair', []).append(dt)
        lang, dt = (timeit(VN.detect_lang, text) if hasattr(VN, 'detect_lang') else (None, 0.0))
        lat['detect_lang'].append(dt)
        doc, dt = timeit(compile_intent, text, lang_hint='fr')
        lat['compile_intent'].append(dt)
        outcomes[doc.get('outcome')] = outcomes.get(doc.get('outcome'), 0) + 1
        st = wav_stats(CORPUS.parent / it['file'])
        st['file'] = it['file']
        audio.append(st)
    rep = {
        'corpus': str(CORPUS), 'phrases': len(items),
        'latency_ms': {k: {'p50': round(statistics.median(v), 3), 'p95': round(v_sorted[int(0.95 * (len(v) - 1))], 3)
                              if (v_sorted := sorted(v)) else 0, 'mean': round(statistics.mean(v), 3)} for k, v in lat.items()},
        'outcomes': outcomes,
        'audio': {'files': len(audio), 'all_speech': all(a['speech'] for a in audio),
                  'total_s': round(sum(a['seconds'] for a in audio), 1)},
    }
    try:
        import resource
        rep['peak_rss_mb'] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)
    except Exception:  # Windows has no resource module
        rep['peak_rss_mb'] = None
    text = json.dumps(rep, indent=2, ensure_ascii=False)
    print(text)
    if out:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding='utf-8')
        print(f'wrote {out}', file=sys.stderr)


if __name__ == '__main__':
    sys.exit(main())
