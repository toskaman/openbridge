"""Score a command model on the independent hand-written set, through the production gate.

    python dev/ai_training/eval_command.py --model openbridge-intent --format json --data E:/OpenBridgeAI/v6/eval \
        --split independent.dev independent_devices.dev --out v4.json
    python dev/ai_training/eval_command.py --model openbridge-intent-v6 --format compact ...

--format json: the long catalogue prompt and the 7-key JSON answer (v4, general models).
--format compact: the short prompt and one-line answer of v6 (src/ai/command_codec.py).

Correct = same decision, and when an action is expected the same skill, params and targets (accents and case folded,
target order kept for links). A row may list equally right answers in "accept". `wrong_action` counts what would hurt:
an action resolved where the right answer was another action, a question or a refusal.
"""
import argparse
import json
import re
import sys
import time
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from src.ai import command_codec as C  # noqa: E402
from src.runtime import intent as I  # noqa: E402
from src.runtime import nl_router as NR  # noqa: E402
from src.runtime.command import CommandError, resolve_targets_ex  # noqa: E402

JSON_SYSTEM = 'Reply in English only as compact JSON matching the schema.'


def fold(ref):
    return ' '.join(re.findall(r'[a-z0-9]+', NR._strip_accents(str(ref)).lower()))


def signature(reply):
    """What the answer would do, comparable between two replies."""
    actions = reply.get('actions') or ([reply] if reply.get('skill_id') else [])
    if not actions:
        return ('ask',) if reply.get('clarifying_question') else ('none',)
    out = []
    for a in actions:
        refs = [fold(t['ref']) for t in a.get('targets') or ()]
        if a['skill_id'] != 'links.create':
            refs.sort()
        out.append((a['skill_id'], tuple(refs), json.dumps(a.get('params') or {}, sort_keys=True)))
    return ('act',) + tuple(sorted(out))


def decide(row, reply, devices):
    """The production decision for a model reply, as a comparable signature."""
    doc = I.new_intent(row['text'], row['lang'])
    got = NR._interpret(doc, reply, 'local', 'eval', devices=devices)
    status = got['status']
    if status == 'resolved':
        return signature(got) if not devices else on_devices(got, devices)
    return {'needs_clarification': ('ask',), 'unsupported': ('none',)}.get(status, ('error', status))


def on_devices(got, devices):
    """The signature once the PC has matched every ref to a real device, as command.approve does: a phrase that leads
    to the right device counts, two possible devices become a question, no device at all is an error."""
    actions = [dict(a) for a in got.get('actions') or [got]]
    for a in actions:
        targets = []
        for t in a.get('targets') or ():
            if t.get('kind') == 'category':
                targets.append(t)
                continue
            try:
                keys, _ = resolve_targets_ex([t], devices, a['skill_id'])
            except CommandError as exc:
                if exc.status == 409:
                    return ('ask',)
                targets.append(t)
                continue
            targets += [{'kind': 'device', 'ref': next(d['label'] for i, d in enumerate(devices) if str(
                d.get('key') or d.get('device_key') or d.get('id') or i) == k)} for k in keys]
        a['targets'] = targets
    return signature({'actions': actions, 'skill_id': actions[0]['skill_id']})


def chat(endpoint, body):
    req = Request(endpoint + '/api/chat', data=json.dumps(body).encode(), headers={'Content-Type': 'application/json'})
    with urlopen(req, timeout=120) as r:
        return json.loads(r.read())


def ask(a, row):
    devices, context = row.get('devices'), row.get('context')
    if a.format == 'json':
        prompt = NR.build_prompt(row['text'], row['lang'], context_hint=context, devices_hint=devices)
        r = chat(a.endpoint, {'model': a.model, 'stream': False, 'format': NR.INTENT_SCHEMA, 'keep_alive': '10m',
                              'options': {'temperature': 0, 'num_ctx': 4096},
                              'messages': [{'role': 'system', 'content': JSON_SYSTEM}, {'role': 'user', 'content': prompt}]})
        raw = r['message']['content']
        try:
            return r, raw, json.loads(raw)
        except ValueError:
            return r, raw, None
    prompt = C.build_prompt(row['text'], row['lang'], devices=devices, context=context)
    r = chat(a.endpoint, {'model': a.model, 'stream': False, 'keep_alive': '10m',
                          'options': {'temperature': 0, 'num_ctx': 2048, 'num_predict': 160},
                          'messages': [{'role': 'system', 'content': C.SYSTEM}, {'role': 'user', 'content': prompt}]})
    raw = r['message']['content']
    try:
        return r, raw, C.decode(raw, row['lang'], devices)
    except C.CodecError:
        return r, raw, None


def summarize(results):
    def pct(rows, key='correct'):
        return round(100 * sum(r[key] for r in rows) / len(rows), 1) if rows else None

    def group(key):
        names = sorted({r[key] for r in results})
        return {k: [pct([r for r in results if r[key] == k]), sum(r[key] == k for r in results)] for k in names}
    lat = sorted(r['seconds'] for r in results)
    return {'n': len(results), 'correct_pct': pct(results), 'decision_pct': pct(results, 'decision'),
            'wrong_action': sum(r['wrong_action'] for r in results),
            'acted_when_it_must_not': sum(r['wrong_action'] and r['want'][0] != 'act' for r in results),
            'latency_p50_s': round(lat[len(lat) // 2], 3), 'latency_p95_s': round(lat[int(len(lat) * .95)], 3),
            'by_lang': group('lang'), 'by_tag': group('tag')}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--model', required=True)
    ap.add_argument('--format', choices=['json', 'compact'], required=True)
    ap.add_argument('--data', required=True)
    ap.add_argument('--split', nargs='+', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--endpoint', default='http://127.0.0.1:11434')
    a = ap.parse_args(argv)
    report = {'model': a.model, 'format': a.format, 'splits': {}}
    for split in a.split:
        rows = [json.loads(line) for line in open(Path(a.data) / (split + '.jsonl'), encoding='utf-8')]
        ask(a, rows[0])                          # load the model outside the measured requests
        results = []
        for row in rows:
            t = time.perf_counter()
            r, raw, reply = ask(a, row)
            seconds = time.perf_counter() - t
            got = decide(row, reply, row.get('devices'))
            want = signature(row['reply'])
            ok = got in [want] + [signature(x) for x in row.get('accept') or ()]
            results.append({'text': row['text'], 'lang': row['lang'], 'tag': row.get('tag', ''), 'raw': raw, 'got': got,
                            'want': want, 'correct': ok, 'decision': ok or got[0] == want[0], 'seconds': seconds,
                            'wrong_action': got[0] == 'act' and not ok, 'prompt_tokens': r.get('prompt_eval_count'),
                            'answer_tokens': r.get('eval_count')})
        report['splits'][split] = {'summary': summarize(results), 'results': results}
        print(split, json.dumps(report['splits'][split]['summary'], ensure_ascii=False), flush=True)
    Path(a.out).write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')


if __name__ == '__main__':
    main()
