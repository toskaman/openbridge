> **Français** · [English](EDGE_VOICE_PLAN.md)
> Version française. En cas d’écart, la version anglaise fait foi.
> Note : la source `EDGE_VOICE_PLAN.md` est déjà rédigée en français ; cette copie est la version française de référence.

# OpenBridge voix sans PC — protocole edge (tablette récente 4 Go+, ARM64)

Cible figée : tablette récente, 4 Go RAM min, Android API 26+, 100 % offline.
Corpus : `tests/voice/corpus_audio_fr` (20 phrases FR, 48,8 s, voix Hortense 16 kHz)
+ `tests/voice/corpus_voice_flow.json` (cas texte FR/EN).

## 1. Mesures du 3 déc 2026 (PC, CPU)

| STT (FR) | WER | CER | RTF CPU | Accord e2e hyp→intent | Mauvaise action |
|---|---|---|---|---|---|
| prod `facebook/mms-1b-all` | 0,215 | 0,057 | 0,36 | 17/20 | 0/20 |
| whisper tiny int8 (+prompt métier) | 0,323 | — | 0,14 | 13/20 | 0/20 |
| whisper tiny int8 (sans prompt) | 0,430 | 0,171 | 0,14 | 13/20 | 0/20 |
| whisper base int8 | 0,344 | 0,184 | 0,23 | 14/20 | 0/20 |
| **tiny-fr4 (LoRA, CHOISI)** | **0,086** | 0,026 | 0,14 | **18/20, 4/4 + 4/4 par canal** | 0/20 |

Fine-tune (`python -m dev.whisper_finetune`, LoRA r8, GPU) :
corpus 16 clips ×4 augmentés + 98 clips grounding (paraphrases + FR général,
`tests/voice/corpus_finetune`), commandes ×3, 600 steps. Held-out 0,40→0,25,
inédits 0,17→0,13 (run1 sans grounding overfittait : inédits 0,26).

** Choisi : tiny-fr4 ** : même recette + bruit SNR 20/10/5 dans
l'augmentation (×6 par clip). Inédits 0,17→**0,087**, clean 0,086,
SNR10 0,129 (run3 : 0,409). Modèle : `runs/wtiny-fr4-merged`
(+ `runs/wtiny-fr4-ct2` int8 : `--model runs/wtiny-fr4-ct2`).

Robustesse bruit (`python -m dev.stt_noise_bench`, `artifacts/stt_noise.json`) :

| Modèle | clean | SNR20 | SNR10 | SNR5 |
|---|---|---|---|---|
| tiny-fr4 | 0,086 | 0,086 | 0,129 | 0,204 |
| tiny-fr3 | 0,086 | 0,097 | 0,409 | 0,602 |
| tiny stock | 0,430 | 0,484 | 0,871 | 1,011 |

Pipeline déterministe : `fold` p50 0,016 ms, `compile_intent` p50 0,058 ms
(`python -m dev.voice_bench`). Négligeable devant STT/LLM, OK tablette.

Rejouer : `python -m dev.stt_wer_bench --backend mms --out artifacts/stt_wer_mms.json`
(`--backend whisper --model tiny|base`). Rapports dans `artifacts/`.

Frictions restantes (prod STT) : verbe détruit par STT (`éteins`→`étant`),
proposition `discover` au lieu de clarification ciblée (14), clarification
au lieu de proposition (19, two-pass voulu). Aucune ne déclenche une
mauvaise action : le fail-closed tient sur 60/60 essais.

## 2. Stack recommandée tablette (RAM totale < 1,5 Go)

- STT : whisper **tiny-fr4** (LoRA FR commandes + bruit, ~40 Mo en q5_0)
  via whisper.cpp, `initial_prompt` vocabulaire métier en plus. WER 0,086
  sur commandes, 4/4 + 4/4 par canal e2e, SNR10 0,129. Base (~145 Mo) inutile.
- NLU : garder `intent.gguf` Qwen3.5-0.8B + fallback déterministe
  `voice_intent` (0 RAM). Repli si RAM < 4 Go : Qwen2.5-0.5B-Q4.
- Chat général : Qwen3.5-2B-Q4 actuel (~1,3 Go).
- TTS (nouveau, rien aujourd'hui) : Piper ONNX voix fr_FR via sherpa-onnx.
- VAD existant conservé (`VadRecorder`).

## 3. NLU phone (Qwen3.5-0.8B) : v4 à 184/184, Q4_K_M choisi

v3 : 0,935 sur test gelé 184 prompts (`eval_phone.py`), 12 erreurs en
4 clusters : `begin the ride`→profile/bike (3), `go home`→profile/home (3),
`switch on the living room light`→module au lieu de ask (5),
`euh moins lumineux`→luma/on au lieu de down (1, FR).

v4 (3 déc 2026) : `dev/ai_training/make_phone_v4.py` = train v3 + 128 lignes
de 16 nouveaux templates (test gelé, assertion anti-fuite), 1 époque depuis
l'adapter v3 (`train_lora.py --init-adapter .../phone_v3/adapter --no-think
--vram-fraction 0.72`, 337 pas, ~24 min, RTX 4060 Ti).
Éval sur le même test gelé : HF+adapter **184/184** ; GGUF q8_0 **184/184**
(774 Mo) ; GGUF Q4_K_M **184/184** (510 Mo, converti depuis f16 — le
re-quantize depuis q8_0 est refusé par `llama-quantize`). Comparatif dans le
même harnais (`/completion`, prompts HF exacts avec bloc `<think>` vide) :
aucune perte à Q4_K_M → `intent.gguf` tablette = **Q4_K_M**.
Artefacts (machine de dev, non versionnés) : `runs/phone_v4/adapter`,
`export/phone_v4/intent.gguf`, `intent-q4_K_M.gguf`, `eval_gguf_compare.json`.
Note : `make_phone_v4.py` n'est pas encore mergé (session auteur) ; en
attendant, les artefacts ci-dessus font référence.

## 4. Entraînement (scripts existants, rien à réinventer)

```bash
# Dataset téléphone FR/EN depuis les familles + corpus
python dev/ai_training/make_phone_dataset.py
# LoRA intent (Qwen3 : --no-think), 1-2 époques, lr 1e-4
python dev/ai_training/train_lora.py --base <qwen-0.8b> --data <data_phone> --out <run> --no-think
# Export GGUF : comparer q4_K_M vs q8_0 (taille vs exact-match)
python dev/ai_training/export_gguf.py --run <run>
# Éval exact-match JSON par famille + dialecte fr
python dev/ai_training/eval_phone.py --run <run>
```

STT : stock d'abord. Si WER tiny insuffisant après prompt métier,
fine-tuner whisper tiny FR (Common Voice FR + `corpus_audio_fr` étendu),
puis re-bench `stt_wer_bench` + accord e2e (objectif : ≥ 19/20, 0 mauvaise action).

## 5. Reste à faire (ressources utilisateur requises — vérifié le 3 déc 2026)

1. RTF/latence/RAM **sur tablette** : `adb devices` ne montre que
   `emulator-5554 offline`. Brancher la tablette (USB debugging),
   puis porter le protocole (`voice_bench`, `stt_wer_bench`)
   via `dev/companion_bench.py`.
2. TTS Piper : aucun NDK/SDK Android sur cette machine
   (`ANDROID_NDK` vide, pas de `ndk-build`). Installer le NDK,
   ajouter le AAR sherpa-onnx dans `companion/android`, voix
   `fr_FR` dans `files/models`, câbler dans `LocalAi.java`.
3. Étendre `corpus_audio_fr` (bruit, distances, 2e voix) pour un WER robuste.
4. Rejouer ce protocole via le bridge Neon dès son MCP réexposé
   (sessions `openbridge/voice-tests`, `openbridge/edge-models`),
   ou taper `retry` dans le chat Neon Thorium.
