"""Real-speech WER for the repo STT path (faster-whisper, local cache only).

Transcribes up to 8 short real-speech samples through the true production
path (src/ai/stt_local.transcribe_pcm with OB_STT_BACKEND=faster-whisper and
an explicit OB_STT_WHISPER_MODEL snapshot of the local base model) and
scores the mean word error rate against the reference transcripts.
Generous bound: mean WER < 0.45 (literature reports about 37% WER for
whisper-tiny on FLEURS fr, so base should do better). The test measures
more than it judges; the printed WER is the signal. A seeded white-noise
SNR degradation curve (20, 10, 0 dB) on the first usable sample is printed
and asserted monotone at the extreme: WER(0 dB) >= WER(clean).

Sample sources, in order, all local (no download ever; offline env is forced):
1. PRIORITY: the google/fleurs fr_fr parquet already in the HF hub cache
   (snapshots/*/parquet-data/fr_fr/test-*.parquet), read with pyarrow in
   batches (columns transcription+audio only, at most 60 rows scanned,
   audio bytes decoded to PCM16 16 kHz mono by an ffmpeg subprocess).
   The offline datasets route below fails on this machine because config
   resolution needs metadata the cache does not carry, even though the
   parquet itself is present; this route closes that hole directly.
2. Raw audio files with a paired transcript inside the HF hub snapshots of
   datasets--google--fleurs / datasets--mozilla-foundation--common_voice_17_0.
3. The datasets library reading its local cache offline (fleurs fr_fr,
   common_voice_17_0 fr), first row whose clip fits the 15 s repo limit.

The repo corpora under tests/voice/ are deliberately NOT used: they are
synthetic Hortense (Windows SAPI) fixtures, not real speech (see
docs/EDGE_VOICE_PLAN.md and dev/stt_wer_bench.py). Scoring them here would
mislabel a TTS result as real-speech WER.

CPU only: stt_local._load_whisper passes no device, so CTranslate2 'auto'
would pick the GPU. CUDA_VISIBLE_DEVICES=-1 hides it (empty string does not),
which makes the unchanged repo path run on CPU with compute_type int8.

WER normalization (documented, deliberately simple): casefold, drop every
character that is not a letter/digit/apostrophe (punctuation acts as a
separator), collapse whitespace. Accents are kept. Word distance is plain
Levenshtein DP over tokens; WER = distance / reference token count.

Skip-guarded for CI: missing faster_whisper, missing local base/tiny model
snapshot, missing pyarrow, missing ffmpeg, or no real sample in cache each
skip with their own reason.
"""
import importlib.util
import json
import math
import os
import random
import re
import shutil
import subprocess
import unittest
import wave
from array import array
from pathlib import Path
from unittest.mock import patch

from src.ai import stt_local
from src.ai.voice_stt import RATE, STTBlocked

MAX_WER = 0.45             # mean-WER bound over the collected samples (assumed, wide)
MAX_SAMPLE_S = 15          # repo clip limit (voice_stt.MAX_SECONDS)
N_SAMPLES = 8              # usable samples collected from the priority parquet route
MAX_SCAN_ROWS = 60         # bounded parquet scan for the priority route
SNR_LEVELS_DB = (20, 10, 0)
SNR_SEED = 1234
TOKEN_RE = re.compile(r"[^\W_]+(?:['’][^\W_]+)*", re.UNICODE)
AUDIO_SUFFIXES = {".wav", ".flac", ".mp3", ".ogg", ".opus"}


def normalize_tokens(text):
    """Documented normalization: casefold, punctuation dropped, accents kept."""
    return TOKEN_RE.findall(str(text).casefold())


def word_distance(ref_tokens, hyp_tokens):
    """Levenshtein distance over word tokens (two-row DP, stdlib only)."""
    prev = list(range(len(hyp_tokens) + 1))
    for i, ref_tok in enumerate(ref_tokens, 1):
        cur = [i]
        for j, hyp_tok in enumerate(hyp_tokens, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ref_tok != hyp_tok)))
        prev = cur
    return prev[-1]


def wer(ref_text, hyp_text):
    ref_tokens = normalize_tokens(ref_text)
    if not ref_tokens:
        raise ValueError("reference transcript normalizes to zero tokens")
    return word_distance(ref_tokens, normalize_tokens(hyp_text)) / len(ref_tokens)


def _resample_linear(samples, src_rate, dst_rate=RATE):
    """Linear-interpolation resample of a mono sample list to RATE Hz."""
    if src_rate == dst_rate or not samples:
        return list(samples)
    n_out = max(1, round(len(samples) * dst_rate / src_rate))
    out = []
    last = len(samples) - 1
    for i in range(n_out):
        pos = i * src_rate / dst_rate
        j = int(pos)
        if j >= last:
            out.append(float(samples[last]))
        else:
            frac = pos - j
            out.append(samples[j] * (1.0 - frac) + samples[j + 1] * frac)
    return out


def _floats_to_pcm16(samples):
    """Float samples in [-1, 1] (or int16-range ints) -> PCM16 mono bytes."""
    vals = array("h")
    for s in samples:
        v = float(s)
        if -1.5 <= v <= 1.5:            # normalized float audio
            v *= 32767.0
        vals.append(max(-32768, min(32767, round(v))))
    if vals.itemsize == 2 and __import__("sys").byteorder == "big":
        vals.byteswap()
    return vals.tobytes()


def _wav_to_pcm16(path):
    """Read a PCM16 wav (stdlib wave), downmix to mono, resample to 16 kHz.

    Returns (pcm16_bytes, seconds) or None when not stdlib-decodable PCM16.
    """
    try:
        with wave.open(str(path), "rb") as handle:
            channels, width, rate, frames = (
                handle.getnchannels(), handle.getsampwidth(),
                handle.getframerate(), handle.getnframes())
            if width != 2 or frames == 0:
                return None
            raw = handle.readframes(frames)
    except (wave.Error, OSError, EOFError):
        return None
    vals = array("h")
    vals.frombytes(raw[: len(raw) - len(raw) % 2])
    if vals.itemsize != 2:
        return None
    if __import__("sys").byteorder == "big":
        vals.byteswap()
    if channels > 1:                    # average interleaved channels
        mono = [0.0] * (len(vals) // channels)
        for i, v in enumerate(vals):
            mono[i // channels] += v / channels
        vals = array("h", [round(x) for x in mono])
    samples = _resample_linear(list(vals), rate)
    return _floats_to_pcm16(samples), len(samples) / RATE


def _hub_roots():
    """Candidate HF hub dirs. stt_local appends 'hub' to each candidate home,
    and its default home already ends in 'hub', so both shapes are tried."""
    roots, seen = [], set()
    candidates = [Path.home() / ".cache" / "huggingface" / "hub"]
    for home in stt_local._candidate_homes():
        candidates += [Path(home) / "hub", Path(home)]
    for cand in candidates:
        if str(cand) not in seen:
            seen.add(str(cand))
            roots.append(cand)
    return roots


def _find_whisper_snapshot():
    """Newest local Systran faster-whisper base (else tiny) snapshot, or None."""
    searched = []
    for size in ("base", "tiny"):
        best = None
        for root in _hub_roots():
            searched.append(str(root))
            snaps = root / f"models--Systran--faster-whisper-{size}" / "snapshots"
            if not snaps.is_dir():
                continue
            for snap in snaps.iterdir():
                if (snap / "model.bin").is_file() and (
                        best is None or snap.stat().st_mtime > best.stat().st_mtime):
                    best = snap
        if best is not None:
            return str(best), searched
    return None, searched


def _paired_transcripts(audio_path, notes):
    """Reference text paired with an audio file by the repo's own conventions:
    same-stem .txt/.json, a manifest.json list, or a .tsv/.csv index column."""
    folder = audio_path.parent
    for suffix in (".txt", ".json"):
        sibling = audio_path.with_suffix(suffix)
        if sibling.is_file() and sibling.stat().st_size:
            try:
                data = json.loads(sibling.read_text(encoding="utf-8-sig")) \
                    if suffix == ".json" else sibling.read_text(encoding="utf-8-sig")
            except (OSError, ValueError, UnicodeDecodeError) as error:
                notes.append(f"{sibling}: unreadable transcript: {type(error).__name__}")
                data = None
            if isinstance(data, dict):
                for key in ("transcript", "text", "sentence"):
                    if str(data.get(key, "")).strip():
                        return str(data[key]).strip()
            elif isinstance(data, str) and data.strip():
                return data.strip()
    for index_name in ("manifest.json",):
        index = folder / index_name
        if index.is_file():
            try:
                rows = json.loads(index.read_text(encoding="utf-8-sig"))
            except (OSError, ValueError, UnicodeDecodeError) as error:
                notes.append(f"{index}: unreadable manifest: {type(error).__name__}")
                rows = []
            for row in rows if isinstance(rows, list) else []:
                if isinstance(row, dict) and row.get("file") == audio_path.name \
                        and str(row.get("transcript", "")).strip():
                    return str(row["transcript"]).strip()
    for suffix in (".tsv", ".csv"):
        for index in folder.glob(f"*{suffix}"):
            try:
                lines = index.read_text(encoding="utf-8-sig").splitlines()
            except (OSError, UnicodeDecodeError) as error:
                notes.append(f"{index}: unreadable index: {type(error).__name__}")
                lines = []
            if not lines:
                continue
            delim = "\t" if suffix == ".tsv" else ","
            header = [h.strip().lower() for h in lines[0].split(delim)]
            path_col = next((i for i, h in enumerate(header)
                             if h in ("path", "file", "filename", "audio")), None)
            text_col = next((i for i, h in enumerate(header)
                             if h in ("transcript", "sentence", "text")), None)
            if path_col is None or text_col is None:
                continue
            for line in lines[1:]:
                parts = line.split(delim)
                if len(parts) > max(path_col, text_col) \
                        and Path(parts[path_col].strip()).name == audio_path.name \
                        and parts[text_col].strip():
                    return parts[text_col].strip()
    return None


def _find_fleurs_parquets(notes):
    """Local google/fleurs fr_fr test parquets in the HF hub cache, sorted."""
    found, seen = [], set()
    for root in _hub_roots():
        snaps = root / "datasets--google--fleurs" / "snapshots"
        if not snaps.is_dir():
            continue
        for parquet in sorted(snaps.glob("*/parquet-data/fr_fr/test-*.parquet")):
            if parquet.is_file() and str(parquet) not in seen:
                seen.add(str(parquet))
                found.append(parquet)
    notes.append(f"fleurs parquet glob in hub roots: {len(found)} file(s) "
                 f"({', '.join(str(p) for p in found) or 'none'})")
    return found


def _decode_audio_bytes_to_pcm16(raw, ffmpeg):
    """Encoded audio bytes (wav/mp3/...) -> PCM16 16 kHz mono via ffmpeg, or None."""
    if not raw:
        return None
    try:
        cp = subprocess.run(
            [ffmpeg, "-v", "error", "-i", "pipe:0",
             "-f", "s16le", "-ac", "1", "-ar", str(RATE), "-"],
            input=bytes(raw), capture_output=True, timeout=60, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if cp.returncode != 0 or not cp.stdout:
        return None
    return cp.stdout[: len(cp.stdout) - len(cp.stdout) % 2]


def _collect_fleurs_parquet_samples(notes):
    """Up to N_SAMPLES usable samples from the cached fleurs fr_fr parquet.

    Priority route: pyarrow iter_batches over columns transcription+audio
    only (never the whole file in RAM at once), scan bounded to
    MAX_SCAN_ROWS rows, each audio blob decoded by ffmpeg. Returns [] with
    the skip reason recorded in notes when pyarrow/ffmpeg/parquet is absent.
    """
    if importlib.util.find_spec("pyarrow") is None:
        notes.append("pyarrow not importable; fleurs parquet route unavailable")
        return []
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        notes.append("ffmpeg not on PATH; fleurs parquet route unavailable "
                     "(audio bytes cannot be decoded to PCM16)")
        return []
    parquets = _find_fleurs_parquets(notes)
    if not parquets:
        return []
    import pyarrow.parquet as pq

    samples, scanned = [], 0
    for parquet in parquets:
        if scanned >= MAX_SCAN_ROWS or len(samples) >= N_SAMPLES:
            break
        try:
            pf = pq.ParquetFile(str(parquet))
        except Exception as error:  # noqa: BLE001 - unreadable cache file is a skip reason
            notes.append(f"{parquet}: pyarrow cannot open parquet: "
                         f"{type(error).__name__}: {str(error)[:200]}")
            continue
        columns = list(pf.schema_arrow.names)
        if "transcription" not in columns or "audio" not in columns:
            notes.append(f"{parquet}: parquet lacks transcription/audio columns "
                         f"(has {columns})")
            continue
        try:
            batches = pf.iter_batches(batch_size=8, columns=["transcription", "audio"])
            for batch in batches:
                if scanned >= MAX_SCAN_ROWS or len(samples) >= N_SAMPLES:
                    break
                for row in batch.to_pylist():
                    if scanned >= MAX_SCAN_ROWS or len(samples) >= N_SAMPLES:
                        break
                    scanned += 1
                    ref = str(row.get("transcription") or "").strip()
                    if not ref or not normalize_tokens(ref):
                        continue
                    audio = row.get("audio")
                    raw = audio.get("bytes") if isinstance(audio, dict) else None
                    pcm = _decode_audio_bytes_to_pcm16(raw, ffmpeg)
                    if pcm is None:
                        notes.append(f"{parquet} row {scanned}: ffmpeg could not "
                                     "decode audio bytes to PCM16 16 kHz mono")
                        continue
                    seconds = len(pcm) / 2 / RATE
                    if not (0 < seconds <= MAX_SAMPLE_S):
                        continue
                    samples.append({
                        "pcm": pcm, "lang": "fr", "ref": ref,
                        "source": f"fleurs parquet {parquet} row={scanned} "
                                  f"({seconds:.2f} s, pyarrow+ffmpeg)",
                    })
        except Exception as error:  # noqa: BLE001 - corrupt batch is a skip reason
            notes.append(f"{parquet}: pyarrow batch iteration failed after "
                         f"{scanned} row(s): {type(error).__name__}: {str(error)[:200]}")
            continue
        notes.append(f"{parquet}: scanned {scanned} row(s) in total, "
                     f"{len(samples)} usable sample(s) <= {MAX_SAMPLE_S} s so far")
    return samples


def _add_white_noise(pcm, snr_db, rng):
    """Add seeded gaussian white noise at snr_db (power over the PCM signal)."""
    vals = array("h")
    vals.frombytes(pcm[: len(pcm) - len(pcm) % 2])
    if vals.itemsize != 2 or not vals:
        return bytes(pcm)
    if __import__("sys").byteorder == "big":
        vals.byteswap()
    signal_power = sum(float(v) * float(v) for v in vals) / len(vals)
    if signal_power <= 0:
        return bytes(pcm)
    noise_std = math.sqrt(signal_power / (10.0 ** (float(snr_db) / 10.0)))
    out = array("h")
    for v in vals:
        noisy = float(v) + rng.gauss(0.0, noise_std)
        out.append(max(-32768, min(32767, round(noisy))))
    if out.itemsize == 2 and __import__("sys").byteorder == "big":
        out.byteswap()
    return out.tobytes()


def _find_snapshot_pair(notes):
    """Real sample from raw files in the two dataset hub snapshots, or None."""
    for repo in ("datasets--google--fleurs", "datasets--mozilla-foundation--common_voice_17_0"):
        for root in _hub_roots():
            snaps = root / repo / "snapshots"
            if not snaps.is_dir():
                continue
            audios = sorted(p for p in snaps.rglob("*")
                            if p.is_file() and p.suffix.lower() in AUDIO_SUFFIXES)
            notes.append(f"{snaps}: {len(audios)} raw audio file(s)")
            for audio in audios:
                if audio.suffix.lower() != ".wav":
                    continue          # stdlib wave only; see datasets route below
                ref = _paired_transcripts(audio, notes)
                if not ref:
                    continue
                decoded = _wav_to_pcm16(audio)
                if decoded is None:
                    notes.append(f"{audio}: not decodable PCM16 wav")
                    continue
                pcm, seconds = decoded
                if 0 < seconds <= MAX_SAMPLE_S and normalize_tokens(ref):
                    return {"pcm": pcm, "lang": "fr", "ref": ref,
                            "source": f"{audio} ({seconds:.2f} s, hub snapshot pair)"}
    return None


def _audio_dict_to_pcm16(audio):
    """datasets Audio dict {array, sampling_rate} -> (pcm16, seconds) or None."""
    try:
        rate = int(audio.get("sampling_rate") or 0)
        values = audio.get("array")
        if not rate or values is None or len(values) == 0:
            return None
        first = values[0]
        if isinstance(first, (list, tuple)) or hasattr(first, "__len__"):   # (channels, n)
            n_ch = len(values)
            mono = [sum(float(ch[i]) for ch in values) / n_ch for i in range(len(first))]
        else:
            mono = [float(v) for v in values]
    except (TypeError, ValueError, IndexError, KeyError, AttributeError):
        return None
    samples = _resample_linear(mono, rate)
    return _floats_to_pcm16(samples), len(samples) / RATE


def _find_via_datasets(notes):
    """First fitting row from the local datasets cache, strictly offline."""
    if importlib.util.find_spec("datasets") is None:
        notes.append("datasets library not importable; cache route unavailable")
        return None
    from datasets import load_dataset

    attempts = [
        ("google/fleurs", "fr_fr", "test", "transcription"),
        ("mozilla-foundation/common_voice_17_0", "fr", "train", "sentence"),
    ]
    for name, config, split, text_key in attempts:
        try:
            dataset = load_dataset(name, config, split=split)
        except Exception as error:  # noqa: BLE001 - offline/cache miss is a skip reason, not a crash
            notes.append(f"load_dataset({name!r}, {config!r}, split={split!r}) "
                         f"failed offline: {type(error).__name__}: {str(error)[:200]}")
            dataset = None
        for row in list(dataset or [])[:200]:
            audio = row.get("audio") if isinstance(row, dict) else None
            ref = str(row.get(text_key, "")).strip() if isinstance(row, dict) else ""
            if not isinstance(audio, dict) or not ref or not normalize_tokens(ref):
                continue
            decoded = _audio_dict_to_pcm16(audio)
            if decoded is None:
                continue
            pcm, seconds = decoded
            if 0 < seconds <= MAX_SAMPLE_S:
                return {"pcm": pcm, "lang": "fr", "ref": ref,
                        "source": f"datasets cache {name} ({config}, {split}) "
                                  f"path={audio.get('path')!r} ({seconds:.2f} s)"}
        notes.append(f"{name} ({config}): no row <= {MAX_SAMPLE_S} s in first 200 rows")
    return None


def _find_real_sample():
    """(sample, notes): raw snapshot pairs first, then the offline datasets cache."""
    notes = []
    sample = _find_snapshot_pair(notes)
    if sample is None:
        sample = _find_via_datasets(notes)
    return sample, notes


def _find_real_samples():
    """(samples, notes): priority fleurs parquet route, then legacy routes as [sample]."""
    notes = []
    samples = _collect_fleurs_parquet_samples(notes)
    if samples:
        return samples, notes
    sample, legacy_notes = _find_real_sample()
    notes.extend(legacy_notes)
    return ([sample] if sample is not None else []), notes


class RealSpeechWER(unittest.TestCase):
    def setUp(self):
        self._env = patch.dict(os.environ, {
            stt_local.BACKEND_ENV: "faster-whisper",
            stt_local.WHISPER_COMPUTE_ENV: "int8",
            "CUDA_VISIBLE_DEVICES": "-1",       # CPU only; see module docstring
            "HF_HUB_OFFLINE": "1",              # no download, ever
            "HF_DATASETS_OFFLINE": "1",
            "TRANSFORMERS_OFFLINE": "1",
        }, clear=False)
        self._env.start()
        os.environ.pop(stt_local.WHISPER_MODEL_ENV, None)
        self.addCleanup(self._env.stop)
        self.addCleanup(stt_local.shutdown)
        stt_local._failures.clear()             # no cooldown inherited from sibling tests

    def _transcribe(self, pcm, language):
        try:
            result = stt_local.transcribe_pcm(pcm, language)
        except STTBlocked as error:
            if "free RAM" in str(error):
                self.skipTest(f"host RAM admission refused local STT: {error}")
            raise
        self.assertEqual(result["backend"], "local-faster-whisper")
        self.assertEqual(result["compute_type"], "int8")
        return result

    def test_real_speech_wer_through_repo_stt_path(self):
        if importlib.util.find_spec("faster_whisper") is None:
            self.skipTest("faster_whisper not importable in this interpreter; "
                          "live WER needs it and nothing is installed/downloaded")

        model_ref, searched_roots = _find_whisper_snapshot()
        if model_ref is None:
            self.skipTest("no local Systran faster-whisper tiny/base snapshot in cache "
                          f"(searched: {', '.join(searched_roots)}); downloads disabled")
        os.environ[stt_local.WHISPER_MODEL_ENV] = model_ref

        # The resolved backend must be exactly faster-whisper with this model:
        # a silent fall back to MMS would invalidate the measurement.
        self.assertEqual(stt_local.resolve_backend(), ("faster-whisper", model_ref))

        samples, notes = _find_real_samples()
        if not samples:
            self.skipTest(
                "no real-speech sample with reference transcript in local HF caches "
                f"(searched: {'; '.join(notes)}); downloads disabled; repo corpora "
                "under tests/voice/ excluded (synthetic Hortense fixtures)")

        print(f"\n[stt_real_wer] model={model_ref}")
        print("[stt_real_wer] backend=local-faster-whisper compute=int8 "
              "device=cpu (CUDA_VISIBLE_DEVICES=-1)")
        scores = []
        for index, sample in enumerate(samples, 1):
            pcm, ref_text, language = sample["pcm"], sample["ref"], sample["lang"]
            seconds = len(pcm) / 2 / RATE
            self.assertLessEqual(seconds, MAX_SAMPLE_S)
            self.assertTrue(normalize_tokens(ref_text),
                            "reference normalizes to zero tokens")
            result = self._transcribe(pcm, language)
            hyp_text = result["transcript"]
            score = wer(ref_text, hyp_text)
            self.assertTrue(math.isfinite(score), f"WER not finite: {score!r}")
            scores.append(score)
            print(f"[stt_real_wer] sample {index}/{len(samples)} "
                  f"source={sample['source']} lang={language} seconds={seconds:.2f}")
            print(f"[stt_real_wer] ref={ref_text!r}")
            print(f"[stt_real_wer] hyp={hyp_text!r}")
            print(f"[stt_real_wer] WER={score!r} (exact float)")

        mean_wer = sum(scores) / len(scores)
        self.assertTrue(math.isfinite(mean_wer), f"mean WER not finite: {mean_wer!r}")
        print(f"[stt_real_wer] n={len(samples)} WER_mean={mean_wer!r} "
              f"(exact float; bound < {MAX_WER})")

        # SNR degradation curve on the first usable sample: seeded gaussian
        # white noise at 20/10/0 dB, signal power computed on the clean PCM.
        first = samples[0]
        clean_pcm, clean_ref, clean_lang = first["pcm"], first["ref"], first["lang"]
        clean_wer = scores[0]
        self.assertTrue(math.isfinite(clean_wer))
        rng = random.Random(1234)
        print(f"[stt_real_wer] snr_curve seed=1234 sample={first['source']}")
        print(f"[stt_real_wer] SNR=clean (inf dB) WER={clean_wer!r}")
        snr_wers = {}
        for snr_db in SNR_LEVELS_DB:
            noisy_pcm = _add_white_noise(clean_pcm, snr_db, rng)
            noisy_result = self._transcribe(noisy_pcm, clean_lang)
            noisy_hyp = noisy_result["transcript"]
            noisy_score = wer(clean_ref, noisy_hyp)
            self.assertTrue(math.isfinite(noisy_score),
                            f"WER at SNR {snr_db} dB not finite: {noisy_score!r}")
            snr_wers[snr_db] = noisy_score
            print(f"[stt_real_wer] SNR={snr_db} dB WER={noisy_score!r} hyp={noisy_hyp!r}")
        curve = ", ".join(f"{db} dB: {snr_wers[db]!r}" for db in SNR_LEVELS_DB)
        print(f"[stt_real_wer] snr_curve clean={clean_wer!r}, {curve}")
        self.assertGreaterEqual(
            snr_wers[0], clean_wer,
            f"WER(0 dB) {snr_wers[0]!r} < WER(clean) {clean_wer!r} "
            f"on sample {first['source']!r}")

        self.assertLess(mean_wer, MAX_WER,
                        f"mean WER {mean_wer!r} >= {MAX_WER} over {len(samples)} "
                        f"sample(s); scores={scores!r}")


if __name__ == "__main__":
    unittest.main()
