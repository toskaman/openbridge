"""Micro-benchmarks with absolute ceilings (standard library only).

Measures the hot paths that must stay instant on a modest PC, and fails when
one exceeds its ceiling (a gross regression or an asphyxiated machine, not a
5% wobble: ceilings sit ~10x above a typical laptop so CI stays green across
runners).

    python scripts/verify/bench.py              # measure and check ceilings
    python scripts/verify/bench.py --save       # also write bench-baseline.json (git-ignored)
    python scripts/verify/bench.py --compare    # fail when 3x slower than the saved baseline

CI runs the plain form (see .github/workflows/verify.yml, job "bench").
"""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))

BASELINE = ROOT / 'bench-baseline.json'

# name -> (repeats, ceiling seconds for the whole batch)
# Tightened from 5-10s multi-second placeholders to realistic sub-second regression ceilings (~15-40x typical laptop).
PLAN = {'skill_validate': (200, 0.5),
        'pack_validate_all': (20, 0.5),
        'cpace_handshake': (1, 0.25),
        'x25519_op': (3, 0.15),
        'skill_match': (200, 0.25),
        'library_run': (20, 0.25),
        'tlv_roundtrip': (200, 0.25),
        'mqtt_codec': (200, 0.25),
        'sealed_frame': (50, 0.5),
        'state_claim': (50, 1.5)}


def bench_skill_validate(n):
    from src.runtime import skill_library as SL
    recipe = {'name': 'Bench', 'description': '',
              'trigger': {'kind': 'state', 'device': 'dev_tv', 'state': 'playing'},
              'steps': [{'device': 'dev_lamp', 'primitive': 'ha_set',
                         'params': {'action': 'set_brightness', 'value': 20}}]}
    for _ in range(n):
        SL.validate(recipe)
        SL.fingerprint(recipe)


def bench_pack_validate_all(n):
    from src.runtime import skill_packs as SP
    packs = SP.available()
    assert packs, 'no pinned packs found'
    devices = {'tv1': {'category': 'media_player', 'label': 'TV'},
               'rb1': {'category': 'robot', 'label': 'Robot'},
               'lt1': {'category': 'light', 'label': 'Lamp'},
               'pl1': {'category': 'plug', 'label': 'Plug'},
               'th1': {'category': 'thermostat', 'label': 'Heat'},
               'cv1': {'category': 'cover', 'label': 'Blind'},
               'lk1': {'category': 'lock', 'label': 'Lock'}}
    for _ in range(n):
        for p in packs:
            SP.validate(p)
            mapping, _, _ = SP.auto_map(p, devices)
            if len(mapping) == len(p['roles']):
                SP.resolve(p, devices, mapping)


def bench_cpace_handshake(n):
    from src.fabric import cpace as C
    for _ in range(n):
        g = C.generator(b'654321', b'bench-relay', bytes(range(64)))
        ya, Ya = C.share(g)
        yb, Yb = C.share(g)
        assert C.isk(ya, Yb, bytes(range(64)), Ya, Yb) == C.isk(yb, Ya, bytes(range(64)), Ya, Yb)


def bench_x25519_op(n):
    from src.fabric.cpace import x25519
    k, u = bytes(range(32)), bytes([9] + [0] * 31)
    for _ in range(n):
        x25519(k, u)


def bench_skill_match(n):
    from src.runtime import skills as S
    for q in ('allume la lampe', 'dim the lights', 'start vacuum', 'verrouille la porte',
              'suggest ideas', 'volume up tv', 'ouvre les volets', 'undo'):
        for _ in range(max(1, n // 8)):
            S.match(q)


class _Ex:
    def execute(self, primitive, device, params, consent=False):
        return {'state': 'VERIFIED', 'verified': True, 'errors': [], 'transaction_id': 'tx-bench'}


def bench_library_run(n):
    from src.runtime.skill_library import Library
    lib = Library(_Ex(), persist=False)
    r = lib.add({'name': 'Bench', 'description': '',
                 'trigger': {'kind': 'manual'},
                 'steps': [{'device': 'd1', 'primitive': 'ha_set', 'params': {'action': 'turn_on'}},
                           {'device': 'd2', 'primitive': 'ha_set', 'params': {'action': 'turn_off'}}]})
    lib.approve(r['id'])
    for _ in range(n):
        out = lib.run(r['id'], actor='bench')
        assert out['result'] == 'done', out


def bench_tlv_roundtrip(n):
    from src.fabric import matter_tlv as T
    doc = {1: 'kitchen', 2: [1, True, None, 3.5], 3: {4: b'\x01\x02'}}
    for _ in range(n):
        raw = T.encode(doc)
        assert T.decode_all(raw)[0] is None


def bench_mqtt_codec(n):
    from src.adapters import mqtt as M
    for i in range(n):
        pkt = M.encode_publish('a/b', b'x' * 64, qos=i % 2, pktid=(i % 60000) + 1)
        ln, end = M._decode_remaining(pkt, 1)
        t, p, q, _ = M.decode_publish(pkt[end:end + ln], pkt[0] & 0x0F)
        assert (t, p) == ('a/b', b'x' * 64)


def bench_sealed_frame(n):
    from src.fabric import sealed as S
    psk, agent = bytes(range(32)), b'bench'
    sa, m1 = S.hello_a(psk)
    sb, m2 = S.answer_b(psk, agent, m1)
    A, m3 = S.finish_a(psk, agent, sa, m2)
    B = S.finish_b(psk, agent, sb, m3)
    for i in range(n):
        assert B.open(A.seal(b'frame-%d' % i)) == b'frame-%d' % i


def bench_state_claim(n):
    import tempfile
    from src.runtime.state_store import StateStore
    with tempfile.TemporaryDirectory() as d:
        store = StateStore(Path(d) / 'runtime-state.json')
        for i in range(n):
            claimed, _ = store.claim_invocation('bench', f'inv-{i}', 1000.0 + i)
            assert claimed


BENCHES = {'skill_validate': bench_skill_validate, 'pack_validate_all': bench_pack_validate_all,
           'cpace_handshake': bench_cpace_handshake, 'x25519_op': bench_x25519_op,
           'skill_match': bench_skill_match, 'library_run': bench_library_run,
           'tlv_roundtrip': bench_tlv_roundtrip, 'mqtt_codec': bench_mqtt_codec,
           'sealed_frame': bench_sealed_frame, 'state_claim': bench_state_claim}


def run():
    results = {}
    for name, (repeats, ceiling) in PLAN.items():
        t0 = time.perf_counter()
        BENCHES[name](repeats)
        dt = time.perf_counter() - t0
        results[name] = {'repeats': repeats, 'seconds': round(dt, 3),
                         'per_op_ms': round(dt / repeats * 1000, 3), 'ceiling': ceiling,
                         'ok': dt <= ceiling}
    return results


def main(argv):
    results = run()
    for name, r in results.items():
        print('%-20s %7.3fs / %4d ops (%8.3f ms/op) ceiling %5.1fs  %s'
              % (name, r['seconds'], r['repeats'], r['per_op_ms'], r['ceiling'],
                 'OK' if r['ok'] else 'OVER CEILING'))
    failed = [n for n, r in results.items() if not r['ok']]
    if '--save' in argv:
        BASELINE.write_text(json.dumps({'results': results}, indent=1), encoding='utf-8')
        print('baseline saved to %s' % BASELINE.name)
    if '--compare' in argv:
        if not BASELINE.exists():
            print('no baseline file; run with --save first')
            return 2
        base = json.loads(BASELINE.read_text(encoding='utf-8'))['results']
        for name, r in results.items():
            old = base.get(name, {}).get('seconds')
            if old and r['seconds'] > max(0.5, 3 * old):
                print('%s regressed: %.3fs vs baseline %.3fs' % (name, r['seconds'], old))
                failed.append(name + ' (vs baseline)')
    if failed:
        print('BENCH FAILED: %s' % ', '.join(failed))
        return 1
    print('BENCH OK (%d measures within ceiling)' % len(results))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
