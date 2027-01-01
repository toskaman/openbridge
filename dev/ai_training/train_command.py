"""LoRA training of the v6 command model: short prompt, one-line answer, batched (src/ai/command_codec.py).

Rows are {"prompt", "answer", ...}. Prompts are 30 to 300 tokens instead of 3 100, so whole batches fit on a 16 GB card:
about 6 examples per second on an RTX 4060 Ti against 0.15 for train_lora.py on the v5 corpus. Loss is computed on the
answer only, and logits only where there is an answer. The run writes <out>/checkpoint every --save-every steps and
--resume continues it, because a power cut lost the whole v5 run.

    python dev/ai_training/train_command.py --base E:/OpenBridgeAI/models/llama-3.2-3b-instruct \
        --data E:/OpenBridgeAI/data_v6 --out E:/OpenBridgeAI/runs/llama3b_v6 --epochs 2
"""
import argparse
import functools
import json
import math
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from src.ai.command_codec import SYSTEM  # noqa: E402
from train_lora import file_sha256, promote_stranded_checkpoint, restore_rng, rng_state, save_state  # noqa: E402

TARGETS = ['q_proj', 'k_proj', 'v_proj', 'o_proj', 'gate_proj', 'up_proj', 'down_proj']


@functools.lru_cache(maxsize=4)
def _is_llama(tok):
    return tok.convert_tokens_to_ids('<|start_header_id|>') not in (None, tok.unk_token_id)


def render(tok, prompt, system=SYSTEM):
    """The conversation up to the answer, exactly as the served model reads it.

    Llama: written out, because the Hugging Face template adds dates that the Ollama template does not.
    Other models: their own template, thinking turned off."""
    if _is_llama(tok):
        head = '<|start_header_id|>%s<|end_header_id|>\n\n'
        return ('<|begin_of_text|>' + head % 'system' + system + '<|eot_id|>' + head % 'user' + prompt + '<|eot_id|>'
                + head % 'assistant')
    return tok.apply_chat_template([{'role': 'system', 'content': system}, {'role': 'user', 'content': prompt}],
                                   tokenize=False, add_generation_prompt=True, enable_thinking=False)


def end_token(tok):
    return '<|eot_id|>' if _is_llama(tok) else tok.eos_token


def encode_row(tok, row):
    p = tok(render(tok, row['prompt']), add_special_tokens=False)['input_ids']
    return p, tok(row['answer'] + end_token(tok), add_special_tokens=False)['input_ids']


def batches_for_epoch(lengths, max_tokens, max_batch, rng):
    """Indices grouped by similar length, each batch within max_tokens once padded, in random order."""
    order = sorted(range(len(lengths)), key=lambda i: (lengths[i], rng.random()))
    out, cur = [], []
    for i in order:
        if cur and (len(cur) >= max_batch or lengths[i] * (len(cur) + 1) > max_tokens):
            out.append(cur)
            cur = []
        cur.append(i)
    if cur:
        out.append(cur)
    rng.shuffle(out)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--base', required=True)
    ap.add_argument('--data', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--epochs', type=int, default=2)
    ap.add_argument('--lr', type=float, default=2e-4)
    ap.add_argument('--rank', type=int, default=16)
    ap.add_argument('--batch', type=int, default=16)
    ap.add_argument('--max-tokens', type=int, default=4096, help='padded tokens per batch')
    ap.add_argument('--init-adapter', default=None)
    ap.add_argument('--resume', action='store_true')
    ap.add_argument('--save-every', type=int, default=100)
    ap.add_argument('--max-steps', type=int, default=0, help='stop here and keep the checkpoint (smoke runs)')
    ap.add_argument('--limit', type=int, default=0)
    ap.add_argument('--vram-fraction', type=float, default=0.62)
    a = ap.parse_args(argv)

    import torch
    import torch.nn.functional as F
    from peft import LoraConfig, PeftModel, get_peft_model
    from transformers import AutoModelForCausalLM, AutoTokenizer

    out, ckpt = Path(a.out), Path(a.out) / 'checkpoint'
    out.mkdir(parents=True, exist_ok=True)
    pin = {'base': a.base, 'corpus': file_sha256(Path(a.data) / 'train.jsonl'), 'epochs': a.epochs, 'batch': a.batch,
           'max_tokens': a.max_tokens, 'lr': a.lr, 'limit': a.limit}
    resume = None
    if a.resume:
        promote_stranded_checkpoint(ckpt)
        resume = json.loads((ckpt / 'state.json').read_text(encoding='utf-8'))
        if resume['pin'] != pin:
            sys.exit('the checkpoint belongs to another run: %s' % json.dumps(resume['pin']))
    torch.cuda.set_per_process_memory_fraction(a.vram_fraction, 0)
    torch.manual_seed(7)
    tok = AutoTokenizer.from_pretrained(a.base)
    rows = [json.loads(line) for line in open(Path(a.data) / 'train.jsonl', encoding='utf-8')]
    rows = rows[:a.limit] if a.limit else rows
    data = [encode_row(tok, r) for r in rows]
    lengths = [len(p) + len(y) for p, y in data]
    if max(lengths) > a.max_tokens:
        sys.exit('the longest row has %d tokens: raise --max-tokens' % max(lengths))
    plan = []
    for epoch in range(a.epochs):           # the whole plan is fixed by the seed, so a resume replays it exactly
        plan += batches_for_epoch(lengths, a.max_tokens, a.batch, random.Random(1000 + epoch))
    total = len(plan)
    print(json.dumps({'examples': len(data), 'steps': total, 'tokens_p50': sorted(lengths)[len(lengths) // 2],
                      'tokens_max': max(lengths)}), flush=True)

    model = AutoModelForCausalLM.from_pretrained(a.base, dtype=torch.bfloat16, device_map={'': 0})
    model.gradient_checkpointing_enable({'use_reentrant': False})
    model.enable_input_require_grads()
    if resume or a.init_adapter:
        model = PeftModel.from_pretrained(model, str(ckpt / 'adapter') if resume else a.init_adapter, is_trainable=True)
    else:
        model = get_peft_model(model, LoraConfig(r=a.rank, lora_alpha=2 * a.rank, lora_dropout=0.05,
                                                 task_type='CAUSAL_LM', target_modules=TARGETS))
    params = [p for p in model.parameters() if p.requires_grad]
    opt = torch.optim.AdamW(params, lr=a.lr, weight_decay=0.0, fused=True)
    warm = max(1, total // 20)
    sched = torch.optim.lr_scheduler.LambdaLR(
        opt, lambda s: min(1.0, (s + 1) / warm) * max(0.05, 0.5 * (1 + math.cos(math.pi * min(1.0, s / total)))))
    step, log, before = 0, [], 0.0
    if resume:
        saved = torch.load(ckpt / 'optimizer.pt', map_location='cuda')
        opt.load_state_dict(saved['optimizer'])
        sched.load_state_dict(saved['scheduler'])
        restore_rng(torch, resume['rng'])
        step, log, before = resume['step'], resume['log'], resume['elapsed_s']
        print(json.dumps({'resumed_at_step': step, 'of': total}), flush=True)
    model.train()
    inner = model.base_model.model
    t0, window = time.time(), []

    def checkpoint():
        save_state(model, tok, ckpt, {'step': step, 'of': total, 'pin': pin, 'log': log, 'rng': rng_state(torch),
                                      'elapsed_s': before + time.time() - t0},
                   save_optimizer=lambda p: torch.save({'optimizer': opt.state_dict(), 'scheduler': sched.state_dict()}, p))

    for batch in plan[step:]:
        width = max(lengths[i] for i in batch)
        ids = torch.zeros((len(batch), width), dtype=torch.long)
        labels = torch.full((len(batch), width), -100, dtype=torch.long)
        mask = torch.zeros((len(batch), width), dtype=torch.long)
        for r, i in enumerate(batch):
            p, y = data[i]
            ids[r, :lengths[i]] = torch.tensor(p + y)
            labels[r, len(p):lengths[i]] = torch.tensor(y)
            mask[r, :lengths[i]] = 1
        ids, labels, mask = ids.cuda(), labels.cuda(), mask.cuda()
        hidden = inner.model(input_ids=ids, attention_mask=mask, use_cache=False).last_hidden_state[:, :-1]
        keep = labels[:, 1:] != -100
        loss = F.cross_entropy(inner.lm_head(hidden[keep]).float(), labels[:, 1:][keep])
        loss.backward()
        torch.nn.utils.clip_grad_norm_(params, 1.0)
        opt.step()
        sched.step()
        opt.zero_grad(set_to_none=True)
        step += 1
        window.append(loss.item())
        if step % 20 == 0 or step == total:
            log.append({'step': step, 'of': total, 'loss': round(sum(window) / len(window), 4),
                        'elapsed_s': round(before + time.time() - t0)})
            print(json.dumps(log[-1]), flush=True)
            window = []
        if a.save_every and step % a.save_every == 0 and step < total:
            checkpoint()
        if a.max_steps and step >= a.max_steps and step < total:
            checkpoint()
            print(json.dumps({'stopped_at_step': step, 'of': total}), flush=True)
            return
    model.save_pretrained(out / 'adapter')
    tok.save_pretrained(out / 'adapter')
    meta = {**pin, 'examples': len(data), 'rank': a.rank, 'steps': step, 'train_seconds': round(before + time.time() - t0),
            'gpu': torch.cuda.get_device_name(0), 'peak_vram_gb': round(torch.cuda.max_memory_reserved() / 2 ** 30, 2)}
    (out / 'train_meta.json').write_text(json.dumps(meta, indent=1), encoding='utf-8')
    (out / 'train_log.json').write_text(json.dumps(log), encoding='utf-8')
    print(json.dumps(meta), flush=True)


if __name__ == '__main__':
    main()
