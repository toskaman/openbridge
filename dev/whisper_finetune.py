"""LoRA fine-tune of whisper-tiny on FR voice commands (+ Common Voice FR grounding).

Train: tests/voice/corpus_audio_fr (16/20 clips, held-out 02/10/15/19) x4
augmented (speed 0.9/1.1, noise, gain) + N Common Voice FR clips streamed.
Eval: WER (fold-normalized, like the intent layer sees) on the 4 held-out
clips, before vs after, with transformers generate().

Usage: python -m dev.whisper_finetune --steps 300 --cv 400 --out runs/wtiny-fr
"""
import argparse
import json
import random
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / 'tests' / 'voice' / 'corpus_audio_fr' / 'manifest.json'
HELD_OUT = {'02.wav', '10.wav', '15.wav', '19.wav'}


def load_wav(path):
    with wave.open(str(path), 'rb') as w:
        assert (w.getframerate(), w.getsampwidth(), w.getnchannels()) == (16000, 2, 1)
        n = w.getnframes()
        return np.frombuffer(w.readframes(n), dtype=np.int16).astype(np.float32) / 32768.0


def augment(pcm, rng):
    out = [pcm]
    for rate in (0.9, 1.1):  # resample via linear interp
        idx = np.clip((np.arange(int(len(pcm) / rate)) * rate).astype(int), 0, len(pcm) - 1)
        out.append(pcm[idx])
    sig = float(np.mean(pcm ** 2)) + 1e-9
    for snr_db in (20, 10, 5):  # noisy rooms: model must hold to snr10
        noise = rng.normal(0, 1, len(pcm)).astype(np.float32)
        noise *= np.sqrt(sig / (10 ** (snr_db / 10) * float(np.mean(noise ** 2))))
        out.append(np.clip(pcm + noise, -1, 1).astype(np.float32))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--steps', type=int, default=300)
    ap.add_argument('--cv', type=int, default=400)
    ap.add_argument('--cmd_repeat', type=int, default=1)
    ap.add_argument('--out', default='runs/wtiny-fr')
    args = ap.parse_args()

    import torch
    from datasets import Audio, Dataset
    from peft import LoraConfig, get_peft_model
    from transformers import (Seq2SeqTrainer, Seq2SeqTrainingArguments,
                              WhisperForConditionalGeneration, WhisperProcessor)

    rng = np.random.default_rng(7)
    model_id = 'openai/whisper-tiny'
    processor = WhisperProcessor.from_pretrained(model_id, language='fr', task='transcribe')
    items = json.loads(CORPUS.read_text(encoding='utf-8-sig'))
    train_rows, held_rows = [], []
    for it in items:
        pcm = load_wav(CORPUS.parent / it['file'])
        (held_rows if it['file'] in HELD_OUT else train_rows).append(
            {'audio': {'array': pcm, 'sampling_rate': 16000}, 'text': it['transcript']})
    aug = []
    for r in train_rows:
        for v in augment(r['audio']['array'], rng):
            aug.append({'audio': {'array': v.astype(np.float32), 'sampling_rate': 16000},
                        'text': r['text']})
    print(f'corpus train clips: {len(train_rows)} -> augmented {len(aug)}, held-out {len(held_rows)}',
          flush=True)
    ground = ROOT / 'tests' / 'voice' / 'corpus_finetune' / 'manifest.json'
    if args.cv > 0 and ground.exists():
        gitems = json.loads(ground.read_text(encoding='utf-8-sig'))[:args.cv]
        for it in gitems:
            aug.append({'audio': {'array': load_wav(ground.parent / it['file']),
                                  'sampling_rate': 16000}, 'text': it['transcript']})
        print(f'grounding clips: {len(gitems)} (paraphrases + general FR)', flush=True)
    elif args.cv > 0:
        print('no grounding corpus found; training on commands only', flush=True)
    if args.cmd_repeat > 1:
        n_cmd = len(aug) - (len(json.loads(ground.read_text(encoding='utf-8-sig'))[:args.cv])
                            if args.cv > 0 and ground.exists() else 0)
        aug = aug[:n_cmd] * args.cmd_repeat + aug[n_cmd:]
        print(f'command rows repeated x{args.cmd_repeat}', flush=True)
    print(f'total train rows: {len(aug)}', flush=True)

    def prep(batch):
        audio = batch['audio']
        feats = processor.feature_extractor(audio['array'], sampling_rate=16000).input_features[0]
        labels = processor.tokenizer(batch['text']).input_ids
        return {'input_features': feats, 'labels': labels}

    ds = Dataset.from_list(aug)
    ds = ds.map(prep, remove_columns=['audio', 'text'])
    model = WhisperForConditionalGeneration.from_pretrained(model_id)
    model.config.forced_decoder_ids = None
    model.config.suppress_tokens = []
    peft_cfg = LoraConfig(r=8, lora_alpha=16, target_modules=['q_proj', 'v_proj'],
                          lora_dropout=0.05, bias='none')
    model = get_peft_model(model, peft_cfg)
    model.print_trainable_parameters()
    def collator(batch):
        feats = [torch.tensor(b['input_features']) for b in batch]
        labs = [torch.tensor(b['labels']) for b in batch]
        input_features = torch.nn.utils.rnn.pad_sequence(
            [f.transpose(0, 1) for f in feats], batch_first=True,
            padding_value=0.0).transpose(1, 2)
        labels = torch.nn.utils.rnn.pad_sequence(labs, batch_first=True, padding_value=-100)
        labels[labels == processor.tokenizer.pad_token_id] = -100
        return {'input_features': input_features, 'labels': labels}
    targs = Seq2SeqTrainingArguments(
        output_dir=args.out, per_device_train_batch_size=8, gradient_accumulation_steps=2,
        learning_rate=1e-4, warmup_steps=25, max_steps=args.steps, fp16=torch.cuda.is_available(),
        logging_steps=25, save_steps=args.steps, save_total_limit=1, report_to='none',
        remove_unused_columns=False, label_names=['labels'])
    trainer = Seq2SeqTrainer(args=targs, model=model, train_dataset=ds,
                             data_collator=collator, processing_class=processor)
    trainer.train()
    trainer.save_model(args.out)
    processor.save_pretrained(args.out)
    print(f'saved {args.out}', flush=True)

    # Before/after WER on held-out (fold-normalized).
    import sys
    sys.path.insert(0, str(ROOT))
    from src.ai import voice_normalize as VN
    import jiwer
    base = WhisperForConditionalGeneration.from_pretrained(model_id).to(
        'cuda' if torch.cuda.is_available() else 'cpu')
    tuned = WhisperForConditionalGeneration.from_pretrained(
        args.out).to('cuda' if torch.cuda.is_available() else 'cpu')
    for name, m in (('base-tiny', base), ('tuned', tuned)):
        m.eval()
        refs, hyps = [], []
        for r in held_rows:
            feats = processor.feature_extractor(r['audio']['array'], sampling_rate=16000,
                                                return_tensors='pt').input_features.to(m.device)
            with torch.no_grad():
                ids = m.generate(feats, language='fr', task='transcribe')
            hyps.append(VN.fold(processor.tokenizer.decode(ids[0], skip_special_tokens=True)))
            refs.append(VN.fold(r['text']))
        print(f'{name}: WER {jiwer.wer(refs, hyps):.4f}', flush=True)
        for h in held_rows:
            print(f'  ref: {h["text"]}', flush=True)
        print(f'  hyps: {hyps}', flush=True)


if __name__ == '__main__':
    main()
