> **English (canonical)** · [Français](EDGE_VOICE_PLAN.fr.md)
> English is the default documentation language. If the French and English texts differ, this English text prevails.

# OpenBridge voice without a PC — edge protocol (recent tablet, 4 GB+, ARM64)

Frozen target: recent tablet, 4 GB RAM minimum, Android API 26+, 100% offline.
Corpus: `tests/voice/corpus_audio_fr` (20 French sentences, 48.8 s, Hortense voice 16 kHz)
+ `tests/voice/corpus_voice_flow.json` (French/English text cases).

## 1. Measurements from 3 Dec 2026 (PC, CPU)

| STT (FR) | WER | CER | CPU RTF | End-to-end agreement hyp→intent | Wrong action |
|---|---|---|---|---|---|
| prod `facebook/mms-1b-all` | 0.215 | 0.057 | 0.36 | 17/20 | 0/20 |
| whisper tiny int8 (+ domain prompt) | 0.323 | — | 0.14 | 13/20 | 0/20 |
| whisper tiny int8 (without prompt) | 0.430 | 0.171 | 0.14 | 13/20 | 0/20 |
| whisper base int8 | 0.344 | 0.184 | 0.23 | 14/20 | 0/20 |
| **tiny-fr4 (LoRA, CHOSEN)** | **0.086** | 0.026 | 0.14 | **18/20, 4/4 + 4/4 per channel** | 0/20 |

Fine-tune (`python -m dev.whisper_finetune`, LoRA r8, GPU):
corpus 16 clips ×4 augmented + 98 grounding clips (paraphrases + general French,
`tests/voice/corpus_finetune`), commands ×3, 600 steps. Held-out 0.40→0.25,
unseen 0.17→0.13 (run1 without grounding overfit: unseen 0.26).

** Chosen: tiny-fr4 **: same recipe + SNR 20/10/5 noise in
the augmentation (×6 per clip). Unseen 0.17→**0.087**, clean 0.086,
SNR10 0.129 (run3: 0.409). Model: `runs/wtiny-fr4-merged`
(+ `runs/wtiny-fr4-ct2` int8: `--model runs/wtiny-fr4-ct2`).

Noise robustness (`python -m dev.stt_noise_bench`, `artifacts/stt_noise.json`):

| Model | clean | SNR20 | SNR10 | SNR5 |
|---|---|---|---|---|
| tiny-fr4 | 0.086 | 0.086 | 0.129 | 0.204 |
| tiny-fr3 | 0.086 | 0.097 | 0.409 | 0.602 |
| tiny stock | 0.430 | 0.484 | 0.871 | 1.011 |

Deterministic pipeline: `fold` p50 0.016 ms, `compile_intent` p50 0.058 ms
(`python -m dev.voice_bench`). Negligible compared with STT/LLM, OK for a tablet.

Replay: `python -m dev.stt_wer_bench --backend mms --out artifacts/stt_wer_mms.json`
(`--backend whisper --model tiny|base`). Reports in `artifacts/`.

Remaining frictions (prod STT): verb destroyed by STT (`éteins`→`étant`),
`discover` proposal instead of targeted clarification (14), clarification
instead of proposal (19, intentional two-pass). None triggers a
wrong action: fail-closed holds on 60/60 trials.

## 2. Recommended tablet stack (total RAM < 1.5 GB)

- STT: whisper **tiny-fr4** (FR command LoRA + noise, ~40 MB in q5_0)
  via whisper.cpp, plus a domain-vocabulary `initial_prompt`. WER 0.086
  on commands, 4/4 + 4/4 per channel end to end, SNR10 0.129. Base (~145 MB) unnecessary.
- NLU: keep `intent.gguf` Qwen3.5-0.8B + deterministic fallback
  `voice_intent` (0 RAM). Fallback if RAM < 4 GB: Qwen2.5-0.5B-Q4.
- General chat: current Qwen3.5-2B-Q4 (~1.3 GB).
- TTS (new, nothing today): Piper ONNX fr_FR voice via sherpa-onnx.
- Existing VAD kept (`VadRecorder`).

## 3. Phone NLU (Qwen3.5-0.8B): v4 at 184/184, Q4_K_M chosen

v3: 0.935 on the frozen 184-prompt test (`eval_phone.py`), 12 errors in
4 clusters: `begin the ride`→profile/bike (3), `go home`→profile/home (3),
`switch on the living room light`→module instead of ask (5),
`euh moins lumineux`→luma/on instead of down (1, FR).

v4 (3 Dec 2026): `dev/ai_training/make_phone_v4.py` = train v3 + 128 lines
from 16 new templates (frozen test, anti-leak assertion), 1 epoch from
the v3 adapter (`train_lora.py --init-adapter .../phone_v3/adapter --no-think
--vram-fraction 0.72`, 337 steps, ~24 min, RTX 4060 Ti).
Evaluation on the same frozen test: HF+adapter **184/184**; GGUF q8_0 **184/184**
(774 MB); GGUF Q4_K_M **184/184** (510 MB, converted from f16 — re-quantizing
from q8_0 is refused by `llama-quantize`). Comparison in the same harness
(`/completion`, exact HF prompts with an empty ` thinking` block):
no loss at Q4_K_M → tablet `intent.gguf` = **Q4_K_M**.
Artifacts (dev machine, not versioned): `runs/phone_v4/adapter`,
`export/phone_v4/intent.gguf`, `intent-q4_K_M.gguf`, `eval_gguf_compare.json`.
Note: `make_phone_v4.py` is not merged yet (author session); in the meantime,
the artifacts above are the reference.

## 4. Training (existing scripts, nothing to reinvent)

```bash
# Phone dataset FR/EN from the families + corpus
python dev/ai_training/make_phone_dataset.py
# LoRA intent (Qwen3: --no-think), 1-2 epochs, lr 1e-4
python dev/ai_training/train_lora.py --base <qwen-0.8b> --data <data_phone> --out <run> --no-think
# GGUF export: compare q4_K_M vs q8_0 (size vs exact-match)
python dev/ai_training/export_gguf.py --run <run>
# Exact-match JSON evaluation per family + fr dialect
python dev/ai_training/eval_phone.py --run <run>
```

STT: stock first. If tiny WER is insufficient after the domain prompt,
fine-tune whisper tiny FR (Common Voice FR + extended `corpus_audio_fr`),
then re-bench `stt_wer_bench` + end-to-end agreement (target: ≥ 19/20, 0 wrong action).

## 5. Remaining work (user resources required — checked 3 Dec 2026)

1. RTF/latency/RAM **on the tablet**: `adb devices` only shows
   `emulator-5554 offline`. Connect the tablet (USB debugging),
   then port the protocol (`voice_bench`, `stt_wer_bench`)
   via `dev/companion_bench.py`.
2. Piper TTS: no Android NDK/SDK on this machine
   (`ANDROID_NDK` empty, no `ndk-build`). Install the NDK,
   add the sherpa-onnx AAR in `companion/android`, put the
   `fr_FR` voice in `files/models`, wire it in `LocalAi.java`.
3. Extend `corpus_audio_fr` (noise, distances, 2nd voice) for robust WER.
4. Replay this protocol via the Neon bridge as soon as its MCP is re-exposed
   (sessions `openbridge/voice-tests`, `openbridge/edge-models`),
   or type `retry` in the Neon Thorium chat.
