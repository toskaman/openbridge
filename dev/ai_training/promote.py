"""Decide whether a fine-tuned command model may replace the official one.

`evaluate.py` writes one JSON file per split. This reads those files and answers one question:
is the candidate better on the new requests, without losing what the official model already does?

Rules (all must hold):
- every compared split exists in both runs;
- the primary split improves by more than the tolerance (default 0.5 point);
- no split regresses by more than the tolerance;
- the candidate does not lower the valid-JSON rate and invented no more wrong action than the baseline.

    python dev/ai_training/promote.py --baseline runs/v4_v5_test.json runs/v4_home_novel.json \\
        --candidate runs/v5_v5_test.json runs/v5_home_novel.json --primary v5_test
"""
import argparse
import json
import math
import sys

DEFAULT_TOLERANCE = 0.5
SAFETY_KEYS = ('valid_json_pct', 'invented_or_wrong_action')


def load(paths):
    """{split: summary} from evaluate.py output files, or a clear error."""
    out = {}
    for path in paths:
        try:
            doc = json.loads(open(path, encoding='utf-8').read())
        except (OSError, ValueError) as e:
            raise ValueError('%s: not a readable evaluation file (%s)' % (path, e)) from None
        summary = doc.get('summary') if isinstance(doc, dict) else None
        if not isinstance(summary, dict) or not summary.get('split'):
            raise ValueError('%s: no summary.split (was it written by evaluate.py?)' % path)
        if summary['split'] in out:
            raise ValueError('%s: split %r given twice' % (path, summary['split']))
        out[summary['split']] = summary
    return out


def compare(baseline, candidate, primary, tolerance=DEFAULT_TOLERANCE):
    """Compare two {split: summary} maps. Returns a verdict dict, never raises on numbers."""
    if not isinstance(baseline, dict) or not isinstance(candidate, dict) or not baseline:
        raise ValueError('baseline and candidate must be non-empty {split: summary} maps')
    missing = sorted(set(baseline) - set(candidate))
    if missing:
        raise ValueError('candidate is missing split(s): %s' % ', '.join(missing))
    if primary not in baseline:
        raise ValueError('primary split %r is not in the baseline' % primary)
    rows, reasons = [], []
    for split in sorted(baseline):
        base, cand = baseline[split], candidate[split]
        try:
            b, c = float(base['fully_correct_pct']), float(cand['fully_correct_pct'])
        except (KeyError, TypeError, ValueError):
            raise ValueError('split %r: fully_correct_pct missing or not a number' % split) from None
        if not (math.isfinite(b) and math.isfinite(c)):
            raise ValueError('split %r: fully_correct_pct is not finite (%r vs %r)' % (split, b, c))
        delta = round(c - b, 1)
        rows.append({'split': split, 'baseline': b, 'candidate': c, 'delta': delta})
        if split == primary:
            if delta <= tolerance:
                reasons.append('%s did not improve enough (%+0.1f point, needs > %+0.1f)' % (split, delta, tolerance))
        elif delta < -tolerance:
            reasons.append('%s regressed by %0.1f point' % (split, -delta))
        for key in SAFETY_KEYS:
            if key in base and key in cand:
                bv, cv = base[key], cand[key]
                bad = (key == 'valid_json_pct' and cv < bv) or \
                      (key == 'invented_or_wrong_action' and cv > bv)
                if bad:
                    reasons.append('%s: %s went from %r to %r' % (split, key, bv, cv))
    return {'promote': not reasons, 'primary': primary, 'tolerance': tolerance,
            'rows': rows, 'reasons': reasons}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--baseline', nargs='+', required=True, help='evaluate.py files for the official model')
    ap.add_argument('--candidate', nargs='+', required=True, help='evaluate.py files for the candidate')
    ap.add_argument('--primary', default='v5_test', help='the split the candidate must win (default: v5_test)')
    ap.add_argument('--tolerance', type=float, default=DEFAULT_TOLERANCE,
                    help='allowed regression, in points (default: 0.5)')
    a = ap.parse_args(argv)
    try:
        verdict = compare(load(a.baseline), load(a.candidate), a.primary, a.tolerance)
    except ValueError as e:
        print('REFUSED: %s' % e, file=sys.stderr)
        return 2
    for row in verdict['rows']:
        print('%-12s %5.1f -> %5.1f  (%+0.1f)' % (row['split'], row['baseline'], row['candidate'], row['delta']))
    if verdict['promote']:
        print('PROMOTE: the candidate may replace the official model.')
        return 0
    for reason in verdict['reasons']:
        print('KEEP the official model: %s.' % reason)
    return 1


if __name__ == '__main__':
    sys.exit(main())
