#!/usr/bin/env python3
"""Measure the Shelly H&T Gen3 5-minute cadence and write a JSON receipt.

This is the HTTP-fallback collector from docs/partners/sawatell/BENCH_PLAN.md. It polls the
local Gen3 RPC every 30 s, treats a sleep timeout or cached answer as normal, and counts one
report per wake window. Repeated live reads in the same wake window are not new reports.

    python scripts/verify/shelly_cadence.py --host <LAN address> --duration 3600 \
        --out docs/evidence/shelly-cadence-2026-12-12.json

Acceptance follows the bench plan: a 60-minute window, at least 10 reports, a median interval
of 270-330 s, a largest gap of 600 s or less (including start and end boundaries), fresh live
reports, USB power on every report, and no read errors. The receipt never stores the host, LAN
IP, MAC, SSID, password or raw device id.

Exit codes: 0 = PASS, 1 = FAIL, 2 = SKIPPED (no report: sensor absent or asleep).
"""
import argparse
import json
import re
import statistics
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
REPORTS_REQUIRED = 10
WINDOW_REQUIRED_S = 3600.0
MEDIAN_MIN_S = 270.0
MEDIAN_MAX_S = 330.0
MAX_GAP_S = 600.0
SCHEMA = 'openbridge.shelly_cadence'
SCHEMA_VERSION = 1
METHOD = 'HTTP poll; one report = first live read after a sleep gap'

PRIVATE_KEYS = frozenset({
    'host', 'ip', 'address', 'sta_ip', 'ssid', 'password', 'token', 'secret',
    'mac', 'device_id', 'identifier', 'id',
})
_IPV4 = re.compile(r'\b\d{1,3}(?:\.\d{1,3}){3}\b')
_MAC = re.compile(r'\b[0-9A-Fa-f]{2}(?::[0-9A-Fa-f]{2}){5}\b')


def _utc_now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds').replace('+00:00', 'Z')


def _epoch(value):
    """Parse an ISO UTC timestamp, or return None without guessing."""
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.strip().replace('Z', '+00:00'))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.timestamp()


def _privacy_violations(doc, path=''):
    """Return paths of forbidden keys or IPv4/MAC values. Never return the private value."""
    found = []
    if isinstance(doc, dict):
        for key, value in doc.items():
            key = str(key)
            here = '%s.%s' % (path, key) if path else key
            if key.lower() in PRIVATE_KEYS:
                found.append(here)
            found.extend(_privacy_violations(value, here))
    elif isinstance(doc, list):
        for index, value in enumerate(doc):
            found.extend(_privacy_violations(value, '%s[%d]' % (path, index)))
    elif isinstance(doc, str):
        if _IPV4.search(doc) or _MAC.search(doc):
            found.append(path or '<value>')
    return sorted(set(found))


def _external_power(report):
    values = report.get('values')
    return values.get('external_power') if isinstance(values, dict) else None


def _gap_metrics(reports, started_utc, finished_utc):
    """Return gaps, timestamp problems, and metrics. Max gap includes start and end boundaries."""
    stamps = []
    invalid = 0
    for report in reports:
        stamp = _epoch(report.get('observed_utc'))
        if stamp is None:
            invalid += 1
        else:
            stamps.append(stamp)
    ordered = all(left <= right for left, right in zip(stamps, stamps[1:]))
    gaps = [round(right - left, 1) for left, right in zip(stamps, stamps[1:])]

    start_stamp = _epoch(started_utc)
    end_stamp = _epoch(finished_utc)
    start_gap = end_gap = None
    boundary_ok = start_stamp is not None and end_stamp is not None
    if stamps and boundary_ok:
        start_gap = round(stamps[0] - start_stamp, 1)
        end_gap = round(end_stamp - stamps[-1], 1)
        boundary_ok = start_gap >= 0 and end_gap >= 0

    largest_candidates = list(gaps)
    if start_gap is not None:
        largest_candidates.append(start_gap)
    if end_gap is not None:
        largest_candidates.append(end_gap)
    metrics = {
        'count': len(gaps),
        'start_gap_s': start_gap,
        'end_gap_s': end_gap,
        'min_s': min(gaps) if gaps else None,
        'median_s': round(statistics.median(gaps), 1) if gaps else None,
        'max_s': max(largest_candidates) if largest_candidates else None,
        'mean_s': round(statistics.fmean(gaps), 1) if gaps else None,
    }
    return gaps, {'invalid': invalid, 'ordered': ordered and boundary_ok, 'boundary_ok': boundary_ok}, metrics


def _check(name, passed, observed, expected):
    return {'check': name, 'pass': bool(passed), 'observed': observed, 'expected': expected}


def build_receipt(reports, *, started_utc, finished_utc, duration_s, requested_duration_s,
                  poll_interval_s, polls, sleeping_polls, empty_polls,
                  repeated_live_reads_ignored, read_errors, commit=None,
                  generated_utc=None, model=None, firmware=None, interrupted=False):
    """Build the JSON receipt from recorded reports and poll statistics."""
    gaps, timestamp_check, metrics = _gap_metrics(reports, started_utc, finished_utc)
    fresh = sum(1 for report in reports if report.get('freshness') == 'fresh')
    live = sum(1 for report in reports
               if report.get('reading_age_s') == 0 and report.get('sleep_state') == 'awake')
    usb = sum(1 for report in reports if _external_power(report) is True)
    median = metrics['median_s']
    largest = metrics['max_s']
    has_reports = bool(reports)

    checks = [
        _check('window', float(duration_s) >= WINDOW_REQUIRED_S, round(float(duration_s), 1),
               '>= %g s' % WINDOW_REQUIRED_S),
        _check('reports', len(reports) >= REPORTS_REQUIRED, len(reports),
               'at least %d' % REPORTS_REQUIRED),
        _check('timestamps', timestamp_check['invalid'] == 0 and timestamp_check['ordered'],
               timestamp_check, 'valid UTC timestamps in order'),
        _check('median_interval', median is not None and MEDIAN_MIN_S <= median <= MEDIAN_MAX_S,
               median, '%g..%g s' % (MEDIAN_MIN_S, MEDIAN_MAX_S)),
        _check('largest_gap', largest is not None and largest <= MAX_GAP_S, largest,
               '<= %g s (including boundaries)' % MAX_GAP_S),
        _check('fresh_reports', has_reports and fresh == len(reports),
               '%d/%d' % (fresh, len(reports)), 'all reports fresh'),
        _check('live_reads', has_reports and live == len(reports),
               '%d/%d' % (live, len(reports)), 'all reports live (age 0, awake)'),
        _check('usb_power', has_reports and usb == len(reports),
               '%d/%d' % (usb, len(reports)), 'external power on every report'),
        _check('read_errors', read_errors == 0, read_errors, 'no read errors'),
        _check('completed', not interrupted, not interrupted, 'run not interrupted'),
    ]

    base = {
        'schema': SCHEMA,
        'version': SCHEMA_VERSION,
        'generated_utc': generated_utc or _utc_now(),
        'commit': commit,
        'device': {'model': model, 'firmware': firmware},
        'transport': 'http_poll',
        'method': METHOD,
        'run': {
            'started_utc': started_utc,
            'finished_utc': finished_utc,
            'duration_s': round(float(duration_s), 3),
            'requested_duration_s': round(float(requested_duration_s), 3),
            'poll_interval_s': round(float(poll_interval_s), 3),
            'polls': polls,
            'reports': len(reports),
            'sleeping_polls': sleeping_polls,
            'empty_polls': empty_polls,
            'repeated_live_reads_ignored': repeated_live_reads_ignored,
            'read_errors': read_errors,
            'interrupted': bool(interrupted),
        },
        'reports': reports,
        'gaps_s': gaps,
        'metrics': metrics,
    }

    violations = _privacy_violations(base)
    checks.append(_check('privacy', not violations, violations, 'no private identifiers'))
    failed = [check['check'] for check in checks if not check['pass']]

    all_reads_failed = polls > 0 and read_errors == polls
    if violations:
        result = 'FAIL'
        reasons = list(failed)
        if not reports:
            reasons.append('no_reports')
    elif not reports:
        if all_reads_failed:
            result = 'FAIL'
            reasons = ['read_errors']
        else:
            result = 'SKIPPED'
            reasons = ['no_reports']
            if read_errors:
                reasons.append('read_errors')
            if interrupted:
                reasons.append('interrupted')
    elif failed:
        result = 'FAIL'
        reasons = failed
    else:
        result = 'PASS'
        reasons = []

    return {**base, 'checks': checks, 'result': result, 'reasons': reasons}


def _is_live(facts):
    state = facts.get('sleep_state')
    if state is not None:
        return state == 'awake'
    return facts.get('reading_age_s') in (0, 0.0)


def _report(facts, utc_now):
    values = {key: facts[key] for key in
              ('temperature_c', 'humidity_pct', 'battery_pct', 'battery_v', 'external_power')
              if key in facts}
    return {
        'observed_utc': facts.get('last_seen_utc') or utc_now(),
        'source_transport': facts.get('source_transport') or 'http_rpc',
        'values': values,
        'reading_age_s': facts.get('reading_age_s'),
        'freshness': facts.get('freshness'),
        'sleep_state': facts.get('sleep_state'),
    }


def run_capture(read, duration_s=3600.0, interval_s=30.0, clock=time.monotonic,
                sleep=time.sleep, utc_now=_utc_now, commit=None):
    """Poll ``read`` for the requested window and return a JSON-safe receipt.

    ``read`` returns a facts mapping with ``sleep_state`` and ``reading_age_s``, or an empty
    mapping when nothing was read. Tests inject a fake clock/sleep and a synthetic sensor.
    """
    duration_s = float(duration_s)
    interval_s = float(interval_s)
    if duration_s < 0:
        raise ValueError('duration must be zero or positive')
    if interval_s <= 0:
        raise ValueError('interval must be positive')

    started_mono = clock()
    deadline = started_mono + duration_s
    started_utc = utc_now()
    reports = []
    model = firmware = None
    polls = sleeping_polls = empty_polls = repeated = read_errors = 0
    in_wake = False
    interrupted = False

    try:
        while True:
            polls += 1
            try:
                facts = read()
            except OSError:
                read_errors += 1
                in_wake = False
                facts = None
            if facts is not None and not isinstance(facts, dict):
                raise TypeError('read() must return a mapping')
            if facts:
                model = facts.get('model') or model
                firmware = facts.get('firmware') or firmware
                if _is_live(facts):
                    if in_wake:
                        repeated += 1
                    else:
                        reports.append(_report(facts, utc_now))
                        in_wake = True
                else:
                    sleeping_polls += 1
                    in_wake = False
            else:
                empty_polls += 1
                in_wake = False

            now = clock()
            if now >= deadline:
                break
            sleep(min(interval_s, deadline - now))
    except KeyboardInterrupt:
        interrupted = True

    finished_utc = utc_now()
    return build_receipt(
        reports,
        started_utc=started_utc,
        finished_utc=finished_utc,
        duration_s=clock() - started_mono,
        requested_duration_s=duration_s,
        poll_interval_s=interval_s,
        polls=polls,
        sleeping_polls=sleeping_polls,
        empty_polls=empty_polls,
        repeated_live_reads_ignored=repeated,
        read_errors=read_errors,
        commit=commit,
        generated_utc=utc_now(),
        model=model,
        firmware=firmware,
        interrupted=interrupted,
    )


def _facts(device):
    return {item['name']: item['value'] for item in device.facts()}


def _git_commit():
    try:
        proc = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=ROOT, capture_output=True,
                              text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None
    return proc.stdout.strip() if proc.returncode == 0 else None


def write_receipt(path, receipt):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(receipt, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    return path


def exit_code(receipt):
    return {'PASS': 0, 'FAIL': 1, 'SKIPPED': 2}.get(receipt.get('result'), 1)


def build_parser():
    parser = argparse.ArgumentParser(
        description='Measure the Shelly H&T Gen3 5-minute cadence over local HTTP.')
    parser.add_argument('--host', required=True,
                        help='Local LAN address of the sensor (for example shellyhtg3-xxxx.local).')
    parser.add_argument('--port', type=int, default=80, help='HTTP port (default: 80).')
    parser.add_argument('--duration', type=float, default=3600.0,
                        help='Capture window in seconds (default: 3600).')
    parser.add_argument('--interval', type=float, default=30.0,
                        help='Poll interval in seconds (default: 30).')
    parser.add_argument('--out', help='Write the JSON receipt to this path as well as stdout.')
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    from src.adapters.shelly_ht_g3 import ShellyHtG3, ShellyHtG3HttpTransport

    device = ShellyHtG3(ShellyHtG3HttpTransport(args.host, port=args.port))
    receipt = run_capture(lambda: _facts(device), duration_s=args.duration,
                          interval_s=args.interval, commit=_git_commit())
    if args.out:
        write_receipt(args.out, receipt)
    print(json.dumps(receipt, indent=2, ensure_ascii=False))
    return exit_code(receipt)


if __name__ == '__main__':
    raise SystemExit(main())
