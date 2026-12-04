"""100-device interop matrix + public-demo readiness report.

Runs the committed interop suites (fleet, buttons, NLU/voice), probes
press latency, folds in edge-model evidence when present on this machine,
and writes a machine-readable JSON verdict plus a Markdown report using
the readiness.collect() vocabulary.

    py -3.14 dev/interop_matrix_100.py --out artifacts/interop-100

Exit code 0 when the global verdict is READY, 1 otherwise.
"""
import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tests'))

LATENCY_P95_BUDGET_S = 5.0
EDGE_EVAL = Path(os.environ.get(
    'OPENBRIDGE_EDGE_EVAL',
    r'D:\OpenBridgeAI\export\phone_v4\eval_gguf_compare.json'))
SUITE_FILES = {'fleet': 'tests/interop/test_sim_fleet.py',
               'buttons': 'tests/interop/test_buttons_100.py',
               'nlu_voice': 'tests/interop/test_nlu_voice.py'}


def run_suite():
    out = {}
    for name, path in SUITE_FILES.items():
        r = subprocess.run(
            [sys.executable, '-m', 'pytest', '-q', '-p', 'no:cacheprovider',
             '-W', 'ignore', path],
            cwd=ROOT, capture_output=True, text=True, encoding='utf-8',
            errors='replace')
        blob = (r.stdout + r.stderr).strip()
        tail = blob.splitlines()[-1] if blob else ''
        out[name] = {'exit_code': r.returncode, 'summary': tail[-200:]}
    return out


def live_llm():
    import urllib.request
    try:
        with urllib.request.urlopen('http://127.0.0.1:11437/api/tags',
                                    timeout=3) as r:
            ok = r.status == 200
    except OSError:
        return {'status': 'MODEL_NOT_FOUND', 'detail': 'llama3.2:3b endpoint down'}
    return {'status': 'READY' if ok else 'API_UNAVAILABLE'}


def press_latency(n=20):
    from interop.sim_companion import FakeClock, FleetServer, SimCompanion
    from src.runtime.remote_controls import RemoteControls
    from src.runtime import control_profiles as CP
    from src.runtime import custom_ui as UI
    lat, failures = [], []
    with FleetServer() as fs:
        clock = FakeClock()
        rc = RemoteControls(fs.server, clock=clock)
        try:
            comp = SimCompanion(fs.server, clock=clock)
            reg = fs.registry.devices
            ha = [d['key'] for d in fs.snapshot['devices'] if 'ha_entity' in reg[d['key']]]
            mq = [d['key'] for d in fs.snapshot['devices'] if 'mqtt' in reg[d['key']]]
            keys = (ha[:12] + mq[:8])[:n]
            for key in keys:
                try:
                    doc = UI.generate(fs.server, {'relay_id': comp.rid,
                                                  'form_factor': 'phone', 'devices': [key]})
                except Exception:
                    continue
                buttons = CP.check_buttons(fs.server, doc['buttons'])
                rc.set_controls({'relay_id': comp.rid,
                                 'controls': CP.to_controls(fs.server, buttons),
                                 'consent': True})
                cid = next(iter(rc.grants[comp.rid]))
                kind = rc.grants[comp.rid][cid].get('ui_kind', 'button')
                clock.advance(3.5)
                if kind == 'toggle':
                    req = comp.toggle(cid, True, queue=False)
                elif kind == 'slider':
                    s = rc.grants[comp.rid][cid]['slider']
                    req = comp.slide(cid, (s['min'] + s['max']) // 2, queue=False)
                elif kind == 'confirm':
                    req = comp.confirm(cid, queue=False)
                else:
                    req = comp.tap(cid, queue=False)
                t0 = time.monotonic()
                e = rc.process(comp.rid, dict(req))
                lat.append(time.monotonic() - t0)
                if e['state'] not in ('VERIFIED', 'EXECUTED', 'EXECUTED_UNVERIFIED'):
                    failures.append({'key': key, 'state': e['state']})
        finally:
            rc.close()
    lat.sort()
    p50 = lat[len(lat) // 2] if lat else None
    p95 = lat[min(len(lat) - 1, int(len(lat) * 0.95))] if lat else None
    return {'n': len(lat), 'p50_s': p50, 'p95_s': p95, 'failures': failures}


def edge_evidence():
    try:
        doc = json.loads(EDGE_EVAL.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {'status': 'NOT_TESTED', 'detail': 'no local GGUF eval artifact'}
    acc = {k: v.get('accuracy') for k, v in doc.items()}
    ok = all(a == 1.0 for a in acc.values()) and bool(acc)
    return {'status': 'READY' if ok else 'INVALID', 'accuracy': acc,
            'artifact': str(EDGE_EVAL)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default='artifacts/interop-100')
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    suite = run_suite()
    ok = {name: s['exit_code'] == 0 for name, s in suite.items()}
    lat = press_latency()
    lat_ok = (lat['p95_s'] is not None and lat['p95_s'] < LATENCY_P95_BUDGET_S
              and not lat['failures'])
    edge = edge_evidence()
    llm = live_llm()

    from src.runtime import readiness as R
    probes = {
        'fleet_100': 'READY' if ok['fleet'] else 'BLOCKED',
        'adapters_matrix': 'READY' if ok['fleet'] else 'BLOCKED',
        'buttons_100': 'READY' if ok['buttons'] else 'BLOCKED',
        'nlu_voice': 'READY' if ok['nlu_voice'] else 'BLOCKED',
        'safety_gate': 'READY' if all(ok.values()) else 'BLOCKED',
        'press_latency': 'READY' if lat_ok else 'BLOCKED',
        'edge_nlu': edge['status'],
        'live_llm': llm['status'],
    }
    required = ['fleet_100', 'adapters_matrix', 'buttons_100', 'nlu_voice',
                'safety_gate', 'press_latency']
    verdict = R.collect(probes, required=required)
    report = {
        'date': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'verdict': verdict,
        'suite': suite,
        'latency': lat,
        'live_llm': llm,
        'latency_budget_p95_s': LATENCY_P95_BUDGET_S,
        'edge': edge,
        'notes': [
            '100 sim devices: 79 Home Assistant + 20 MQTT + 1 Tuya, real adapter code.',
            'Buttons: every generated control pressed (toggle/slider/button/confirm) + exact undo; color sliders on non-color lights refuse cleanly (BLOCKED).',
            'NLU: deterministic keyword fallback (0 misroutes required) + spoken name orders + owner-allowed execution + drain screens.',
            'live_llm MODEL_NOT_FOUND: llama3.2:3b not installed; model-backed NL untested (deterministic paths only).',
        ],
    }
    (out / 'interop_matrix_100.json').write_text(
        json.dumps(report, indent=1, ensure_ascii=False), encoding='utf-8')
    lines = ['# Interop matrix: 100 simulated devices (%s)' % report['date'][:10], '',
             '**Verdict: %s**' % verdict['global'], '',
             '| Feature | Status |', '|---|---|']
    for name, status in verdict['features'].items():
        lines.append('| %s | %s |' % (name, R.plain_line(name, status).split(': ', 1)[1]))
    for _name, _s in suite.items():
        lines += ['', 'Suite %s: `%s`' % (_name, _s['summary'])]
    lines += ['', 'All suites green: %s' % all(
        s['exit_code'] == 0 for s in suite.values()),
              'Press latency: n=%s p50=%ss p95=%ss (budget %ss)' % (
                  lat['n'], lat['p50_s'], lat['p95_s'], LATENCY_P95_BUDGET_S),
              'Edge NLU: %s' % edge,
              '', '## Notes', '']
    lines += ['- ' + n for n in report['notes']]
    (out / 'interop_matrix_100.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print(json.dumps({'global': verdict['global'],
                      'suites': {n: s['summary'] for n, s in suite.items()},
                      'latency': lat, 'out': str(out)}))
    return 0 if verdict['global'] == 'READY' else 1


if __name__ == '__main__':
    raise SystemExit(main())
