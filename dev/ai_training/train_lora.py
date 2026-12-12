"""LoRA fine-tuning of a small local model on the OpenBridge command dataset.

The model sees exactly the production conversation (system line + build_prompt) and learns to answer with the
compact JSON the router expects. Loss is computed on the answer only. Everything is written under --out (E:).

    python dev/ai_training/train_lora.py --base E:/OpenBridgeAI/models/qwen2.5-1.5b-instruct \
        --data E:/OpenBridgeAI/data --out E:/OpenBridgeAI/runs/qwen1.5b
"""
import argparse
import json
import math
import random
import sys
import time
from pathlib import Path

SYSTEM = 'Reply in English only as compact JSON matching the schema.'


def answer(reply):
    return json.dumps(reply, ensure_ascii=False, separators=(', ', ': '))


def pieces(tok, row, system=None, no_think=False):
    """(prompt ids, answer ids) of one row, exactly as the model sees them in production."""
    msgs = [{'role': 'system', 'content': system or SYSTEM}, {'role': 'user', 'content': row['prompt']}]
    kw = {'enable_thinking': False} if no_think else {}
    prefix = tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True, **kw)
    if no_think and not prefix.rstrip().endswith('</think>'):
        prefix += '<think>\n\n</think>\n\n'      # what the phone sends (Qwen3 / 3.5: answer directly, no reasoning)
    p_ids = tok(prefix, add_special_tokens=False)['input_ids']
    a_ids = tok(answer(row['reply']) + tok.eos_token, add_special_tokens=False)['input_ids']
    return p_ids, a_ids


def encode(tok, row, max_len, system=None, no_think=False):
    p_ids, a_ids = pieces(tok, row, system, no_think)
    ids = (p_ids + a_ids)[:max_len]
    labels = ([-100] * len(p_ids) + a_ids)[:max_len]
    return ids, labels


def window_for(tok, rows, system=None, no_think=False, step=64):
    """The token window that keeps every prompt and its answer whole, rounded up to `step`.

    Measured on the rows this run loads, never announced: the prompt carries the whole skill catalog, so
    it grows with every registered skill (the v5 catalog, with the 20 topic ids of `help.tutorial`, made
    lines longer than the 3 072 the guide announced). A window that is too small cuts answers, and an
    answer cut before its end is worse than no answer. 0 when there is no row."""
    longest = max((len(p) + len(a) for p, a in (pieces(tok, r, system, no_think) for r in rows)), default=0)
    return -(-longest // step) * step


def unsupervised(rows, eos_id=None):
    """Indices of encoded examples whose answer the window cut, fully or partly.

    `encode` truncates prompt and answer together. When the prompt alone fills the window, every label is
    -100: the run trains on nothing (the loss is NaN), so a 5-hour job would be wasted. v5 prompts fill
    most of the window already, so the fixed 2 560 cut every answer; the window is measured from the data
    (window_for) unless --max-len sets it by hand. A partly cut answer is worse than none: it teaches
    half a JSON object. Such a row always loses the
    end-of-sequence token, so a row whose last supervised token is not EOS was cut.
    """
    lost = []
    for i, (_, labels) in enumerate(rows):
        kept = [t for t in labels if t != -100]
        if not kept or (eos_id is not None and kept[-1] != eos_id):
            lost.append(i)
    return lost


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--base', required=True)
    ap.add_argument('--data', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--epochs', type=float, default=2.0)
    ap.add_argument('--lr', type=float, default=2e-4)
    ap.add_argument('--rank', type=int, default=16)
    ap.add_argument('--accum', type=int, default=8)
    ap.add_argument('--max-len', type=int, default=0,
                    help='token window; 0 (default) measures it from the corpus: the longest prompt plus its '
                         'answer, rounded up to 64')
    ap.add_argument('--init-adapter', default=None, help='continue training an existing LoRA adapter')
    ap.add_argument('--max-minutes', type=float, default=0, help='stop (and save) after this long')
    ap.add_argument('--limit', type=int, default=0, help='train on the first N examples only (smoke runs)')
    ap.add_argument('--system', default=None, help='system line the model will see in production (default: the PC router)')
    ap.add_argument('--no-think', action='store_true', help='Qwen3 / 3.5: train with the empty reasoning block')
    ap.add_argument('--vram-fraction', type=float, default=0,
                    help='cap PyTorch at this share of the GPU (e.g. 0.72); on Windows, going past the card spills into '
                         'shared RAM and a step becomes 3-8x slower')
    a = ap.parse_args(argv)

    import torch
    from peft import LoraConfig, get_peft_model
    from transformers import AutoModelForCausalLM, AutoTokenizer

    if a.vram_fraction:
        torch.cuda.set_per_process_memory_fraction(a.vram_fraction, 0)
    torch.manual_seed(7)
    random.seed(7)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    tok = AutoTokenizer.from_pretrained(a.base)
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token
    rows = [json.loads(l) for l in open(Path(a.data) / 'train.jsonl', encoding='utf-8')]
    if a.limit:
        rows = rows[:a.limit]
    if not a.max_len:
        a.max_len = window_for(tok, rows, a.system, a.no_think)
        print(json.dumps({'max_len_measured': a.max_len, 'examples': len(rows)}), flush=True)
    data = [encode(tok, r, a.max_len, a.system, a.no_think) for r in rows]
    lost = unsupervised(data, tok.eos_token_id)
    if lost:
        sys.exit('%d/%d examples have a cut answer at --max-len %d: the prompt fills the window. Raise --max-len, '
                 'or leave it at 0 to measure the window from the data.' % (len(lost), len(data), a.max_len))
    model = AutoModelForCausalLM.from_pretrained(a.base, dtype=torch.bfloat16, device_map={'': 0})
    model.gradient_checkpointing_enable()
    model.enable_input_require_grads()
    if a.init_adapter:
        from peft import PeftModel
        model = PeftModel.from_pretrained(model, a.init_adapter, is_trainable=True)
    else:
        model = get_peft_model(model, LoraConfig(r=a.rank, lora_alpha=2 * a.rank, lora_dropout=0.05, task_type='CAUSAL_LM',
                                                 target_modules=['q_proj', 'k_proj', 'v_proj', 'o_proj', 'gate_proj', 'up_proj', 'down_proj']))
    trainable = sum(p.numel() for p in model.parameters() if p.requires_grad)
    opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=a.lr, weight_decay=0.0)
    total_steps = math.ceil(len(data) * a.epochs / a.accum)
    warm = max(1, total_steps // 20)
    sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: min(1.0, (s + 1) / warm) * max(0.05, 0.5 * (1 + math.cos(math.pi * min(1.0, s / total_steps)))))
    model.train()
    log, step, seen, t0, running = [], 0, 0, time.time(), 0.0
    order = []
    while len(order) < len(data) * a.epochs:
        idx = list(range(len(data)))
        random.shuffle(idx)
        order += idx
    order = order[:int(len(data) * a.epochs)]
    for i, k in enumerate(order):
        ids, labels = data[k]
        x = torch.tensor([ids], device='cuda')
        y = torch.tensor([labels], device='cuda')
        loss = model(input_ids=x, labels=y).loss / a.accum
        loss.backward()
        running += loss.item()
        seen += 1
        if seen % a.accum == 0 or i == len(order) - 1:
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
            sched.step()
            opt.zero_grad(set_to_none=True)
            step += 1
            if step % 10 == 0 or step == total_steps:
                row = {'step': step, 'of': total_steps, 'loss': round(running / 10 if step % 10 == 0 else running, 4),
                       'lr': sched.get_last_lr()[0], 'elapsed_s': round(time.time() - t0)}
                print(json.dumps(row), flush=True)
                log.append(row)
                running = 0.0
            if a.max_minutes and time.time() - t0 > a.max_minutes * 60:
                print(json.dumps({'stopped_early_at_step': step, 'of': total_steps}), flush=True)
                break
    model.save_pretrained(out / 'adapter')
    tok.save_pretrained(out / 'adapter')
    meta = {'base': a.base, 'examples': len(data), 'epochs': a.epochs, 'lr': a.lr, 'rank': a.rank, 'accum': a.accum,
            'max_len': a.max_len,
            'trainable_params': trainable, 'steps': step, 'train_seconds': round(time.time() - t0),
            'gpu': torch.cuda.get_device_name(0), 'vram_fraction': a.vram_fraction or None, 'peak_vram_gb': round(torch.cuda.max_memory_allocated() / 2 ** 30, 2)}
    (out / 'train_meta.json').write_text(json.dumps(meta, indent=1), encoding='utf-8')
    (out / 'train_log.json').write_text(json.dumps(log), encoding='utf-8')
    print(json.dumps(meta))


if __name__ == '__main__':
    main()
