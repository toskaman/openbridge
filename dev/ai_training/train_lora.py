"""LoRA fine-tuning of a small local model on the OpenBridge command dataset.

The model sees exactly the production conversation (system line + build_prompt) and learns to answer with the
compact JSON the router expects. Loss is computed on the answer only. Everything is written under --out (E:).

    python dev/ai_training/train_lora.py --base E:/OpenBridgeAI/models/qwen2.5-1.5b-instruct \
        --data E:/OpenBridgeAI/data --out E:/OpenBridgeAI/runs/qwen1.5b
"""
import argparse
import hashlib
import json
import math
import random
import shutil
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


def save_state(model, tok, folder, state, save_optimizer=None):
    """Write the adapter, the current step and (when given) the optimizer state under `folder`.

    A run writes `adapter/` and `train_meta.json` only when it finishes: the v5 run on this PC lost 12 hours of
    work to a power cut at step 500 of 593, with nothing left to score or to continue. `folder` holds the adapter
    as it stands, `state.json` (step, of, elapsed, log, remaining examples, generators) and, through
    `save_optimizer`, `optimizer.pt` (optimizer and scheduler). `--resume` continues from there. Everything goes
    to a temporary folder first, so an interrupted save never replaces the last good checkpoint with a
    half-written one.
    """
    folder = Path(folder)
    tmp = folder.with_name(folder.name + '.tmp')
    previous = folder.with_name(folder.name + '.old')
    if tmp.exists():
        shutil.rmtree(tmp)
    (tmp / 'adapter').mkdir(parents=True)
    model.save_pretrained(tmp / 'adapter')
    tok.save_pretrained(tmp / 'adapter')
    (tmp / 'state.json').write_text(json.dumps(state, indent=1), encoding='utf-8')
    if save_optimizer is not None:
        save_optimizer(tmp / 'optimizer.pt')
    if previous.exists():
        shutil.rmtree(previous)
    if folder.exists():
        folder.replace(previous)          # a crash here still leaves the older checkpoint in .old
    tmp.replace(folder)
    if previous.exists():
        shutil.rmtree(previous)


def file_sha256(path):
    """SHA-256 of a text file read as UTF-8 (newlines normalized), or None when it cannot be read.

    The checkpoint pins the corpus with this: a corpus rebuilt and restamped between save and resume keeps the
    same example count, so the count alone cannot tell a resume it would replay old indices on new examples.
    Normalizing newlines keeps the pin equal to the builder manifest hash for the same content, whichever
    line endings the file was copied with.
    """
    try:
        return hashlib.sha256(Path(path).read_text(encoding='utf-8').encode('utf-8')).hexdigest()
    except (OSError, ValueError):
        return None


def promote_stranded_checkpoint(folder):
    """Recover the newest complete checkpoint when a crash cut the swap in save_state.

    save_state renames checkpoint to .old, then .tmp to checkpoint: a crash between the two renames leaves no
    checkpoint at all, with .old (the last good point) and .tmp (the newer complete save, fully written before
    either rename) beside it. Resume promotes .tmp first, then .old. A candidate counts only when both
    state.json and optimizer.pt are present, mirroring the resume check itself.
    """
    folder = Path(folder)
    if (folder / 'state.json').is_file():
        return
    for suffix in ('.tmp', '.old'):
        cand = folder.with_name(folder.name + suffix)
        if (cand / 'state.json').is_file() and (cand / 'optimizer.pt').is_file():
            if folder.exists():
                shutil.rmtree(folder)
            cand.replace(folder)
            return


def checkpoint_state(step, total_steps, elapsed_s, base, max_len, examples, running, log, order, i, rng,
                     corpus_sha256=None, system=None, no_think=False):
    """The JSON part of a checkpoint: where the run is, and what it must do next.

    `remaining` is the example order from the next example on, so a resume replays the same sequence instead of
    rebuilding the shuffle from a seed. `running` keeps the partial loss sum that the next ten-step line would
    have added, so the logged curve stays continuous. `rng` carries the three generators: dropout then keeps
    the same dynamics instead of restarting from a fresh seed.
    """
    return {'step': step, 'of': total_steps, 'elapsed_s': round(elapsed_s), 'base': base, 'max_len': max_len,
            'examples': examples, 'running': running, 'log': log, 'remaining': list(order[i + 1:]), 'rng': rng,
            'corpus_sha256': corpus_sha256, 'system': system, 'no_think': bool(no_think)}


def resume_mismatch(state, base, examples, max_len, total_steps, corpus_sha256=None, system=None, no_think=False):
    """(field, this run's value) for the first setting that differs from the checkpoint, or None.

    A resume that changed the corpus, the window or the number of steps would silently train on another job, so
    the run stops before loading the GPU instead. The corpus fingerprint pins train.jsonl itself: a corpus
    rebuilt and restamped at the same example count would otherwise replay old indices on new examples. A
    checkpoint written before the fingerprint existed carries no pin, so it mismatches whenever this run
    provides one; the system line and the think block are pinned the same way.
    """
    for key, mine in (('base', base), ('examples', examples), ('max_len', max_len), ('of', total_steps)):
        if state.get(key) != mine:
            return key, mine
    if corpus_sha256 is not None or 'corpus_sha256' in state:
        if state.get('corpus_sha256') != corpus_sha256:
            return 'corpus_sha256', corpus_sha256
    if state.get('system') != system:
        return 'system', system
    if bool(state.get('no_think', False)) != bool(no_think):
        return 'no_think', bool(no_think)
    return None


def corpus_problem(data, check=None):
    """Why the corpus folder cannot be trusted, or None when it matches what the builder writes today.

    A long run must not start on a folder built by another version of the builder, copied by hand or edited
    after the build: the v5 campaign trained on a `data_v5` that carried no manifest, and both `data_v5` and
    `data_v5b` now fail `make_dataset_v5.py --check` because the runtime they are built from has changed since.
    Two layers, both cheap next to a training run:

    - `manifest.json` (one SHA-256 per file plus a fingerprint over them, written by `--write-manifest`) must
      describe the files on disk, which catches an edit, a hand copy or a missing manifest in a moment;
    - the builder rebuilds the corpus in a temporary folder and compares it, which catches a folder that is
      internally consistent but no longer what today's code writes.

    `check` replaces the second layer in tests. A builder that cannot run proves nothing, so its error is
    reported as a problem rather than crashing the run.
    """
    folder = Path(data)
    if not folder.is_dir():
        return '%s is not a folder' % folder
    manifest_path = folder / 'manifest.json'
    if not manifest_path.is_file():
        return '%s is missing: nothing proves where this corpus comes from' % manifest_path
    try:
        manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    except ValueError as exc:
        return '%s is unreadable JSON (%s)' % (manifest_path, exc)
    if not isinstance(manifest, dict):
        return '%s is not a JSON object' % manifest_path
    if check is None:
        try:
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            import make_dataset_v5
            fingerprint, files = make_dataset_v5.fingerprint(folder)
        except Exception as exc:                   # a builder that cannot run proves nothing
            return 'the builder could not check this folder (%s: %s)' % (type(exc).__name__, exc)
        recorded = manifest.get('files') if isinstance(manifest.get('files'), dict) else {}
        if manifest.get('fingerprint') != fingerprint:
            changed = sorted(n for n in set(files) | set(recorded) if files.get(n) != recorded.get(n))
            return '%s does not describe this folder: %s changed after the build' % (
                manifest_path, ', '.join(changed) or 'its files')
        check = make_dataset_v5.check_folder
    try:
        problems = check(folder)
    except Exception as exc:                       # a builder that cannot run proves nothing
        return 'the builder could not check this folder (%s: %s)' % (type(exc).__name__, exc)
    if problems:
        return 'the builder writes a different corpus today (%d difference(s), first: %s)' % (
            len(problems), problems[0])
    return None


def rng_state(torch):
    """The Python, torch and CUDA generators as plain JSON values."""
    version, internal, gauss = random.getstate()
    return {'python': [version, list(internal), gauss], 'torch': torch.get_rng_state().tolist(),
            'cuda': [raw.tolist() for raw in torch.cuda.get_rng_state_all()]}


def restore_rng(torch, state):
    """Put the three generators back where the checkpoint was written."""
    version, internal, gauss = state['python']
    random.setstate((version, tuple(internal), gauss))
    torch.set_rng_state(torch.tensor(state['torch'], dtype=torch.uint8))
    torch.cuda.set_rng_state_all([torch.tensor(raw, dtype=torch.uint8) for raw in state['cuda']])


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
    ap.add_argument('--resume', action='store_true',
                    help='continue the run in <out>/checkpoint: adapter, step, example order, optimizer, scheduler '
                         'and generators. Stop and restart with the same base, corpus, window and epochs.')
    ap.add_argument('--max-minutes', type=float, default=0, help='stop (and save) after this long')
    ap.add_argument('--save-every', type=int, default=50,
                    help='every N steps, write the adapter, the optimizer and the current step to '
                         '<out>/checkpoint, so a crash does not lose the run; 0 turns it off')
    ap.add_argument('--limit', type=int, default=0, help='train on the first N examples only (smoke runs)')
    ap.add_argument('--allow-unfingerprinted', action='store_true',
                    help='train even when the corpus folder has no valid manifest.json; only for a corpus that '
                         'does not come from make_dataset_v5.py')
    ap.add_argument('--system', default=None, help='system line the model will see in production (default: the PC router)')
    ap.add_argument('--no-think', action='store_true', help='Qwen3 / 3.5: train with the empty reasoning block')
    ap.add_argument('--vram-fraction', type=float, default=0,
                    help='cap PyTorch at this share of the GPU (e.g. 0.72); on Windows, going past the card spills into '
                         'shared RAM and a step becomes 3-8x slower')
    a = ap.parse_args(argv)

    problem = None if a.allow_unfingerprinted else corpus_problem(a.data)
    if problem:
        sys.exit('refusing to train on this corpus: %s\n'
                 'Rebuild and stamp it, then check it: python dev/ai_training/make_dataset_v5.py --out %s, '
                 'then --check --out %s\n'
                 'A corpus that does not come from the builder needs --allow-unfingerprinted.'
                 % (problem, a.data, a.data))

    out = Path(a.out)
    ckpt = out / 'checkpoint'
    resume = None
    if a.resume and a.init_adapter:
        sys.exit('--resume and --init-adapter both continue a run: keep one of them')
    if a.resume:
        promote_stranded_checkpoint(ckpt)
        for name in ('state.json', 'optimizer.pt'):
            if not (ckpt / name).is_file():
                sys.exit('nothing to resume: %s is missing. Run without --resume to start from the base model.'
                         % (ckpt / name))
        resume = json.loads((ckpt / 'state.json').read_text(encoding='utf-8'))
    out.mkdir(parents=True, exist_ok=True)

    import torch
    from peft import LoraConfig, get_peft_model
    from transformers import AutoModelForCausalLM, AutoTokenizer

    if a.vram_fraction:
        torch.cuda.set_per_process_memory_fraction(a.vram_fraction, 0)
    torch.manual_seed(7)
    random.seed(7)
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
    total_steps = math.ceil(len(data) * a.epochs / a.accum)
    if resume:
        bad = resume_mismatch(resume, a.base, len(data), a.max_len, total_steps,
                              corpus_sha256=file_sha256(Path(a.data) / 'train.jsonl'), system=a.system,
                              no_think=a.no_think)
        if bad:
            sys.exit('the checkpoint in %s was written with %s=%r, this run has %r: resume with the same base, '
                     'corpus, window and epochs, or start a new run in another --out'
                     % (ckpt, bad[0], resume.get(bad[0]), bad[1]))
    model = AutoModelForCausalLM.from_pretrained(a.base, dtype=torch.bfloat16, device_map={'': 0})
    model.gradient_checkpointing_enable()
    model.enable_input_require_grads()
    if resume or a.init_adapter:
        from peft import PeftModel
        model = PeftModel.from_pretrained(model, str(ckpt / 'adapter') if resume else a.init_adapter,
                                          is_trainable=True)
    else:
        model = get_peft_model(model, LoraConfig(r=a.rank, lora_alpha=2 * a.rank, lora_dropout=0.05, task_type='CAUSAL_LM',
                                                 target_modules=['q_proj', 'k_proj', 'v_proj', 'o_proj', 'gate_proj', 'up_proj', 'down_proj']))
    trainable = sum(p.numel() for p in model.parameters() if p.requires_grad)
    opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=a.lr, weight_decay=0.0)
    warm = max(1, total_steps // 20)
    sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: min(1.0, (s + 1) / warm) * max(0.05, 0.5 * (1 + math.cos(math.pi * min(1.0, s / total_steps)))))
    model.train()
    log, step, seen, running = [], 0, 0, 0.0
    elapsed_before, t0, order = 0.0, time.time(), []
    if resume:
        saved = torch.load(ckpt / 'optimizer.pt', map_location='cuda')
        opt.load_state_dict(saved['optimizer'])
        sched.load_state_dict(saved['scheduler'])
        restore_rng(torch, resume['rng'])
        step, log, running = resume['step'], list(resume['log']), resume['running']
        elapsed_before = resume['elapsed_s']
        order = list(resume['remaining'])
        print(json.dumps({'resumed_at_step': step, 'of': total_steps, 'examples_left': len(order)}), flush=True)
    else:
        while len(order) < len(data) * a.epochs:
            idx = list(range(len(data)))
            random.shuffle(idx)
            order += idx
        order = order[:int(len(data) * a.epochs)]
    corpus_sha256 = file_sha256(Path(a.data) / 'train.jsonl')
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
                       'lr': sched.get_last_lr()[0], 'elapsed_s': round(elapsed_before + time.time() - t0)}
                print(json.dumps(row), flush=True)
                log.append(row)
                running = 0.0
            if a.save_every and step % a.save_every == 0 and step < total_steps:
                state = checkpoint_state(step=step, total_steps=total_steps, elapsed_s=elapsed_before + time.time() - t0,
                                         base=a.base, max_len=a.max_len, examples=len(data), running=running, log=log,
                                         order=order, i=i, rng=rng_state(torch), corpus_sha256=corpus_sha256,
                                         system=a.system, no_think=a.no_think)
                save_state(model, tok, ckpt, state,
                           save_optimizer=lambda p: torch.save({'optimizer': opt.state_dict(),
                                                                'scheduler': sched.state_dict()}, p))
                print(json.dumps({'checkpoint': str(ckpt), 'step': step, 'of': total_steps}), flush=True)
            if a.max_minutes and elapsed_before + time.time() - t0 > a.max_minutes * 60:
                print(json.dumps({'stopped_early_at_step': step, 'of': total_steps}), flush=True)
                break
    model.save_pretrained(out / 'adapter')
    tok.save_pretrained(out / 'adapter')
    meta = {'base': a.base, 'examples': len(data), 'epochs': a.epochs, 'lr': a.lr, 'rank': a.rank, 'accum': a.accum,
            'max_len': a.max_len, 'save_every': a.save_every, 'resumed_from': resume['step'] if resume else None,
            'trainable_params': trainable, 'steps': step,
            'train_seconds': round(elapsed_before + time.time() - t0),
            'gpu': torch.cuda.get_device_name(0), 'vram_fraction': a.vram_fraction or None, 'peak_vram_gb': round(torch.cuda.max_memory_allocated() / 2 ** 30, 2)}
    (out / 'train_meta.json').write_text(json.dumps(meta, indent=1), encoding='utf-8')
    (out / 'train_log.json').write_text(json.dumps(log), encoding='utf-8')
    print(json.dumps(meta))


if __name__ == '__main__':
    main()
