"""Write docs/partners/engo/21_FEATURE_TRACEABILITY_MATRIX.md from feature_registry.json (the single source).

    python dev/engo_feature_matrix.py            # regenerate
    python dev/engo_feature_matrix.py --check    # exit 1 if the Markdown is out of date (used by the tests)
"""
import json
import sys
from collections import Counter
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REG = ROOT / 'docs' / 'partners' / 'engo' / 'feature_registry.json'
EVIDENCE = ROOT / 'docs' / 'DEVICE_EVIDENCE.json'
OUT = ROOT / 'docs' / 'partners' / 'engo' / '21_FEATURE_TRACEABILITY_MATRIX.md'
PHONE_PATH_INTEGRATION = 'NATIVE_COMPANION'
GROUPS = [('HUD', 'Core HUD'), ('CONN', 'Connection and maintenance'), ('NAV', 'GPS and navigation'), ('RUN', 'Running'),
          ('TRAIL', 'Trail and ultra'), ('BIKE', 'Cycling'), ('GHOST', 'Ghost Competition'), ('SENSOR', 'Sensors'),
          ('AI', 'AI coach'), ('RULE', 'Rules'), ('VOICE', 'Voice'), ('PHONE', 'Phone as sensor proxy'),
          ('SAFE', 'Safety and SOS'), ('ENV', 'Weather'), ('HEALTH', 'Recovery'), ('INT', 'Integrations'),
          ('PC', 'PC and simulators'), ('SPORT', 'Other sports'), ('GOLF', 'Golf'), ('PRO', 'Professional'),
          ('SOC', 'Community'), ('PRIV', 'Privacy'), ('EXT', 'Extensions'), ('OBH', 'OpenBridge home on the glasses'),
          ('I18N', 'Français / English'), ('F', 'HUD Studio feature catalogue F01-F38')]


class EvidenceError(RuntimeError):
    """The evidence registry is missing, unreadable or not usable.

    Callers must stop and report this error. Do not catch it and continue with an empty registry,
    because that would turn unknown evidence into a false negative claim.
    """


def load_evidence():
    """Load the public evidence registry, or fail closed with a clear error."""
    try:
        records = json.loads(EVIDENCE.read_text(encoding='utf-8'))
    except OSError as exc:
        raise EvidenceError('Evidence registry is missing or unreadable: %s' % EVIDENCE) from exc
    except ValueError as exc:
        raise EvidenceError('Evidence registry is not valid JSON: %s' % EVIDENCE) from exc
    if not isinstance(records, list) or not all(isinstance(record, dict) for record in records):
        raise EvidenceError('Evidence registry must be a JSON list of records: %s' % EVIDENCE)
    return records


def phone_path_runs(records):
    """Select the only records that count as phone-path: real, verified ENGO 3 Companion runs."""
    return [r for r in records if r.get('environment') == 'REAL_HARDWARE'
            and r.get('status') == 'VERIFIED'
            and r.get('integration') == PHONE_PATH_INTEGRATION
            and 'ENGO 3' in str(r.get('device_alias', ''))]


def _validation_prefix(c):
    return 'No feature is `VALIDATED_REAL` yet. ' if not c.get('VALIDATED_REAL') else ''


def _real_hardware_note(c):
    engo = phone_path_runs(load_evidence())
    if not engo:
        return (f'> **{_validation_prefix(c)}No {PHONE_PATH_INTEGRATION} REAL_HARDWARE run for the '
                'ENGO 3 is recorded in the evidence registry.**')
    try:
        days = sorted({date.fromisoformat(r['test_utc'][:10]) for r in engo if r.get('test_utc')})
    except (TypeError, ValueError) as exc:
        raise EvidenceError('Evidence registry has an invalid ENGO 3 test date: %s' % EVIDENCE) from exc
    if len(days) == 1:
        when = days[0].strftime('%d %b %Y').lstrip('0')
    elif len(days) > 1 and len({(d.year, d.month) for d in days}) == 1:
        when = f"{days[0].day}–{days[-1].day} {days[-1].strftime('%b %Y')}"
    elif days:
        when = ', '.join(d.strftime('%d %b %Y').lstrip('0') for d in days)
    else:
        when = 'dates recorded in the registry'
    runs = f"{len(engo)} VERIFIED phone-path run{'s' if len(engo) != 1 else ''}"
    prefix = _validation_prefix(c)
    return f'> **{prefix}{runs} on the real ENGO 3 ({when}); PC-Bluetooth validation remains pending.**'


def render(reg):
    feats = reg['features']
    c = Counter(f['status'] for f in feats)
    lines = ['# ENGO feature traceability matrix', '',
             '> Generated from [`feature_registry.json`](feature_registry.json) by `python dev/engo_feature_matrix.py`.',
             '> Do not edit by hand. Statuses: ' + ', '.join('`%s`' % s for s in reg['statuses']) + '.',
             '> Evidence categories never merge: ' + ', '.join('`%s`' % s for s in reg['evidence_categories']) + '.',
             _real_hardware_note(c), '',
             '| Status | Count |', '|---|---:|']
    lines += ['| %s | %d |' % (s, c.get(s, 0)) for s in reg['statuses']]
    lines += ['| **Total** | **%d** |' % len(feats), '']
    for prefix, title in GROUPS:
        rows = [f for f in feats if f['feature_id'].split('-')[0] == prefix or (prefix == 'F' and f['feature_id'][:1] == 'F' and '-' not in f['feature_id'])]
        if not rows:
            continue
        lines += ['## %s' % title, '', '| ID | Feature | Status | Code | Tests | Evidence | Limits |', '|---|---|---|---|---|---|---|']
        for f in rows:
            tests = '<br>'.join('`%s`' % Path(t).name for t in f['tests'])
            lines.append('| %s | %s | %s | %s | %s | %s | %s |' % (
                f['feature_id'], f['name'].replace('|', '/'), f['status'], ('`%s`' % f['owner_module']) if f['owner_module'] else '',
                tests, ', '.join(f['evidence_refs']), (f['limitations'] or '').replace('|', '/')))
        lines.append('')
    return '\n'.join(lines)


def main():
    reg = json.loads(REG.read_text(encoding='utf-8'))
    try:
        text = render(reg)
    except EvidenceError as exc:
        print('engo_feature_matrix: %s' % exc, file=sys.stderr)
        return 1
    if '--check' in sys.argv:
        return 0 if OUT.exists() and OUT.read_text(encoding='utf-8') == text else 1
    OUT.write_text(text, encoding='utf-8', newline='\n')
    print('%d features -> %s' % (len(reg['features']), OUT))
    return 0


if __name__ == '__main__':
    sys.exit(main())
