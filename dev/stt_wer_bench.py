"""STT benchmark: faster-whisper model vs the FR synthetic corpus (WER/CER/RTF).

Transcribes every WAV in tests/voice/corpus_audio_fr with the requested model
(tiny, base, ...) and scores against manifest.json transcripts. Text is folded
with the production voice_normalize.fold (lowercase, no accents) so the score
measures what the intent layer actually sees.

Usage:  python -m dev.stt_wer_bench --model tiny [--out artifacts/stt_wer_tiny.json]
"""
import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.ai import voice_normalize as VN  # noqa: E402

CORPUS = ROOT / 'tests' / 'voice' / 'corpus_audio_fr' / 'manifest.json'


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
    ap.add_argument('--model', default='tiny')
    ap.add_argument('--backend', default='whisper', choices=('whisper', 'mms'))
    ap.add_argument('--out', default=None)
    args = ap.parse_args()
    if args.backend == 'whisper':
        from faster_whisper import WhisperModel
        model = WhisperModel(args.model, device='cpu', compute_type='int8')  # CPU: WER identique au GPU ; RTF tablette mesuré sur appareil
    else:
        from src.ai import stt_local
        model = None
    items = json.loads(CORPUS.read_text(encoding='utf-8-sig'))
    tot_w = tot_we = tot_c = tot_ce = tot_audio = tot_t = 0
    rows = []
    import wave
    import numpy as np
    for it in items:
        p = CORPUS.parent / it['file']
        with wave.open(str(p), 'rb') as w:
            n, dur = w.getnframes(), w.getnframes() / w.getframerate()
            pcm = np.frombuffer(w.readframes(n), dtype=np.int16).astype(np.float32) / 32768.0
        t0 = time.perf_counter()
        if args.backend == 'whisper':
            segs, _info = model.transcribe(pcm, language='fr', beam_size=1)
            hyp = ' '.join(s.text for s in segs)
        else:
            hyp = stt_local.transcribe_pcm((pcm * 32768.0).astype(np.int16).tobytes(), 'fr')['transcript']
        dt = time.perf_counter() - t0
        ref_n, hyp_n = VN.fold(it['transcript']), VN.fold(hyp)
        rw, hw = ref_n.split(), hyp_n.split()
        we, ce = lev(rw, hw), lev(ref_n, hyp_n)
        tot_w += len(rw)
        tot_we += we
        tot_c += len(ref_n)
        tot_ce += ce
        tot_audio += dur
        tot_t += dt
        rows.append({'file': it['file'], 'ref': it['transcript'], 'hyp': hyp.strip(),
                     'wer': round(we / max(1, len(rw)), 3), 'seconds': round(dur, 2),
                     'rtf': round(dt / dur, 3)})
    rep = {'model': args.model if args.backend == 'whisper' else 'facebook/mms-1b-all', 'files': len(rows),
           'wer': round(tot_we / max(1, tot_w), 4), 'cer': round(tot_ce / max(1, tot_c), 4),
           'rtf_mean': round(tot_t / tot_audio, 3), 'audio_s': round(tot_audio, 1),
           'rows': rows}
    text = json.dumps(rep, indent=2, ensure_ascii=False)
    print(text)
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding='utf-8')


if __name__ == '__main__':
    sys.exit(main())
