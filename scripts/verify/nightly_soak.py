#!/usr/bin/env python3
"""Run a reproducible long-duration OpenBridge test campaign.

Starts the F90 simulated-fabric endurance harness for the requested wall-clock
duration, and concurrently runs the high-value interop/CLI/UI suites in cycles,
with a full pytest pass at the start and periodically. Every cycle is logged;
the summary records start/end UTC, exit codes and the F90 resource metrics.

This is a SIMULATED campaign: no physical device, network scan or model call is
performed. Each pytest cycle is bounded by ``--cycle-timeout`` (30 min by
default); a timeout is recorded as a failed cycle and its process tree is
killed. ``PASS`` requires no failed cycles, a graceful F90 shutdown whose
``config.wall_s`` covers the requested duration, and a campaign at least that
long. Use ``--hours 9`` for the overnight run. A short smoke run is useful
before committing a machine to it:

    python -m scripts.verify.nightly_soak --hours 0.01 --out /tmp/ob-soak
"""
import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TARGETED = [
    'tests/unit/test_cli_surface.py',
    'tests/unit/test_cli_read_only.py',
    'tests/unit/test_cli_read_only_matrix.py',
    'tests/unit/test_docs_bilingual.py',
    'tests/integration/test_nightly_soak_cycle.py',
    'tests/unit/test_e2e_smoke_runner.py',
    'tests/runtime/test_ui_generation_matrix.py',
    'tests/interop',
    'tests/runtime/test_custom_ui.py',
    'tests/runtime/test_composer.py',
    'tests/runtime/test_composer_controls.py',
    'tests/runtime/test_composer_envelope.py',
    'tests/runtime/test_composer_robust.py',
    'tests/runtime/test_composer_v3.py',
    'tests/runtime/test_control_layout_v3.py',
    'tests/runtime/test_dashboards.py',
    'tests/runtime/test_dashboards_api.py',
    'tests/runtime/test_command_center.py',
    'tests/runtime/test_overnight_stress.py',
    'tests/fabric/test_f90_failure_matrix.py',
    'tests/fabric/test_f90_endurance.py',
    'tests/fabric/test_chaos_network.py',
    'tests/partners',
]


def utc_now():
    return datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')


def full_cycle_due(n, now, last_full, interval, no_initial_full):
    """Whether cycle ``n`` is a full pass; a skipped initial full resets the clock."""
    if n == 0:
        return not no_initial_full
    return now - last_full >= interval


def campaign_status(failures, f90_exit, f90_metrics, requested_s, actual_s):
    """A campaign only passes with complete F90 evidence and enough wall time."""
    wall_s = f90_wall_seconds(f90_metrics)
    shutdown = f90_metrics.get('shutdown') if isinstance(f90_metrics, dict) else None
    f90_complete = (f90_exit == 0 and wall_s is not None and wall_s >= requested_s
                    and isinstance(shutdown, dict) and shutdown.get('graceful') is True)
    return 'PASS' if not failures and f90_complete and actual_s >= requested_s else 'FAIL'


def f90_wall_seconds(metrics):
    """Read ``config.wall_s`` without trusting the JSON shape."""
    config = metrics.get('config') if isinstance(metrics, dict) else None
    wall_s = config.get('wall_s') if isinstance(config, dict) else None
    return wall_s if isinstance(wall_s, (int, float)) and not isinstance(wall_s, bool) else None


def stop_process_tree(proc, log):
    """Kill a timed-out pytest tree, returning any cleanup problem."""
    problems = []
    if os.name == 'nt':
        taskkill = shutil.which('taskkill')
        if taskkill:
            try:
                result = subprocess.run(
                    [taskkill, '/F', '/T', '/PID', str(proc.pid)],
                    stdout=log, stderr=subprocess.STDOUT, check=False, timeout=30)
                if result.returncode != 0:
                    problems.append('taskkill exit %s' % result.returncode)
            except subprocess.TimeoutExpired:
                problems.append('taskkill timeout')
            except OSError as exc:
                problems.append('taskkill error: %s' % exc)
        else:
            problems.append('taskkill unavailable')
    else:
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        except ProcessLookupError:
            pass
        except OSError as exc:
            problems.append('killpg error: %s' % exc)
    if proc.poll() is None:
        try:
            proc.kill()
        except OSError as exc:
            problems.append('direct kill error: %s' % exc)
    return '; '.join(problems) or None


def reap_process(proc, log):
    """Stop and wait for a failed child, returning cleanup problems."""
    if proc is None:
        return None
    problems = []
    cleanup = stop_process_tree(proc, log)
    if cleanup:
        problems.append(cleanup)
    try:
        proc.wait(timeout=30)
    except subprocess.TimeoutExpired:
        try:
            proc.kill()
            proc.wait(timeout=30)
        except (OSError, subprocess.TimeoutExpired) as exc:
            problems.append('reap error: %s' % exc)
    except OSError as exc:
        problems.append('wait error: %s' % exc)
    return '; '.join(problems) or None


def cycle_record(n, full, started_utc, elapsed_s, rc, log_path, timed_out=False):
    """A cycle record keeps the start time captured before pytest ran."""
    return {'n': n, 'kind': 'full' if full else 'targeted',
            'started_utc': started_utc, 'exit_code': rc, 'timed_out': timed_out,
            'elapsed_s': elapsed_s, 'log': str(log_path)}


def run_cycle(n, full, out, campaign, persist, timeout, *, command=None,
              popen=None, clock=None):
    """Run one bounded pytest cycle, record it and return its exit code.

    ``clock`` is called before ``Popen`` so the recorded timestamp never moves
    past the process start. ``command`` and ``popen`` are injectable for the
    integration tests; production uses pytest and ``subprocess.Popen``.
    """
    out = Path(out)
    label = 'full' if full else 'targeted'
    log_path = out / ('cycle-%03d-%s.log' % (n, label))
    if command is None:
        selected = ['tests'] if full else TARGETED
        command = [sys.executable, '-m', 'pytest', *selected, '-q']
    started_utc = (clock or utc_now)()
    t0 = time.time()
    timed_out = False
    error = None
    proc = None
    spawn = popen or subprocess.Popen
    with open(log_path, 'w', encoding='utf-8') as log:
        try:
            proc = spawn(command, cwd=str(ROOT), stdout=log,
                         stderr=subprocess.STDOUT,
                         start_new_session=os.name != 'nt')
            try:
                proc.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                rc = 124
                timed_out = True
                log.write('\nCYCLE TIMEOUT after %ss\n' % timeout)
                log.flush()
                cleanup_error = reap_process(proc, log)
                if cleanup_error:
                    error = cleanup_error
            else:
                rc = proc.returncode
        except Exception as exc:
            rc = 1
            error = repr(exc)
            cleanup_error = reap_process(proc, log)
            if cleanup_error:
                error = '%s; cleanup: %s' % (error, cleanup_error)
            log.write('\nCYCLE ERROR: %s\n' % error)
            log.flush()
    rec = cycle_record(n, full, started_utc, round(time.time() - t0, 1),
                       rc, log_path, timed_out)
    if error:
        rec['error'] = error
    campaign['cycles'].append(rec)
    if rc != 0:
        campaign['failures'].append(rec)
    persist()
    return rc


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--hours', type=float, default=9.0,
                    help='minimum campaign duration in hours (default: 9)')
    ap.add_argument('--out', default=None,
                    help='evidence directory (default: artifacts/nightly-soak-<UTC>)')
    ap.add_argument('--cycle-seconds', type=int, default=900,
                    help='delay between targeted test cycles (default: 15 min)')
    ap.add_argument('--full-every-seconds', type=int, default=4 * 3600,
                    help='full pytest pass interval (default: 4 h)')
    ap.add_argument('--no-initial-full', action='store_true',
                    help='skip the full pytest pass at cycle 0 (smoke runs)')
    ap.add_argument('--cycle-timeout', type=int, default=30 * 60,
                    help='maximum seconds for one pytest cycle (default: 1800)')
    ap.add_argument('--rate', type=float, default=2.0, help='F90 cycles per second')
    ap.add_argument('--workers', type=int, default=4)
    ap.add_argument('--devices', type=int, default=120)
    ap.add_argument('--relays', type=int, default=8)
    ap.add_argument('--seed', type=int, default=20261208)
    args = ap.parse_args(argv)
    if args.cycle_timeout <= 0:
        ap.error('--cycle-timeout must be positive')

    requested_s = max(1, int(args.hours * 3600))
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    out = Path(args.out) if args.out else ROOT / 'artifacts' / ('nightly-soak-' + stamp)
    out.mkdir(parents=True, exist_ok=True)

    f90_json = out / 'f90.json'
    f90_log = open(out / 'f90.log', 'w', encoding='utf-8')
    f90_cmd = [sys.executable, '-m', 'dev.f90_endurance',
               '--duration', str(requested_s), '--rate', str(args.rate),
               '--workers', str(args.workers), '--devices', str(args.devices),
               '--relays', str(args.relays), '--seed', str(args.seed),
               '--json-out', str(f90_json)]
    started = time.time()
    f90 = subprocess.Popen(f90_cmd, cwd=str(ROOT), stdout=f90_log, stderr=subprocess.STDOUT)
    stop = threading.Event()
    heartbeat_path = out / 'heartbeat.jsonl'
    heartbeat = open(heartbeat_path, 'w', encoding='utf-8')

    def beat():
        while not stop.wait(60):
            row = {'utc': utc_now(), 'elapsed_s': round(time.time() - started, 1),
                   'f90_pid': f90.pid, 'f90_alive': f90.poll() is None,
                   'threads': threading.active_count()}
            heartbeat.write(json.dumps(row) + '\n')
            heartbeat.flush()

    hb = threading.Thread(target=beat, daemon=True)
    hb.start()
    campaign = {'started_utc': utc_now(), 'requested_s': requested_s,
                'started_epoch': started, 'f90_pid': f90.pid,
                'f90_command': f90_cmd, 'f90_json': str(f90_json),
                'cycles': [], 'failures': [], 'status': 'RUNNING'}
    meta_path = out / 'campaign.json'

    def persist():
        try:
            meta_path.write_text(json.dumps(campaign, indent=2) + '\n', encoding='utf-8')
        except OSError as exc:
            campaign.setdefault('write_errors', []).append(repr(exc))

    persist()

    deadline = started + requested_s
    n = 0
    # With --no-initial-full, the first full pass is due one full interval
    # after the campaign starts, not immediately at cycle 1.
    last_full = started if args.no_initial_full else 0.0
    try:
        while time.time() < deadline:
            full = full_cycle_due(n, time.time(), last_full,
                                  args.full_every_seconds, args.no_initial_full)
            if full and deadline - time.time() < 20 * 60:
                full = False                       # do not start a 13-minute full pass at the end
            try:
                run_cycle(n, full, out, campaign, persist, args.cycle_timeout)
            except Exception as exc:
                rec = cycle_record(n, full, utc_now(), 0.0, 1,
                                   out / ('cycle-%03d-%s.log' % (n, 'full' if full else 'targeted')),
                                   False)
                rec['error'] = repr(exc)
                campaign['cycles'].append(rec)
                campaign['failures'].append(rec)
                persist()
            if full:
                last_full = time.time()
            n += 1
            remaining = deadline - time.time()
            if remaining > 0:
                time.sleep(min(args.cycle_seconds, remaining))
    except Exception as exc:
        campaign['campaign_error'] = repr(exc)
        persist()
    finally:
        stop.set()
        hb.join(timeout=2)
        heartbeat.close()
        try:
            f90.wait(timeout=max(60, min(600, requested_s - (time.time() - started) + 120)))
        except subprocess.TimeoutExpired:
            f90.terminate()
            try:
                f90.wait(timeout=30)
            except subprocess.TimeoutExpired:
                f90.kill()
                f90.wait(timeout=30)
        f90_log.close()

    actual_s = round(time.time() - started, 1)
    f90_metrics = None
    try:
        f90_metrics = json.loads(f90_json.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        pass
    f90_wall_s = f90_wall_seconds(f90_metrics)
    campaign.update({
        'ended_utc': utc_now(), 'actual_s': actual_s, 'f90_exit': f90.returncode,
        'f90_metrics': f90_metrics, 'f90_wall_s': f90_wall_s,
        'heartbeat': str(heartbeat_path),
        'status': campaign_status(campaign['failures'], f90.returncode, f90_metrics,
                                  requested_s, actual_s),
    })
    persist()
    print(json.dumps({'status': campaign['status'], 'actual_s': actual_s,
                      'cycles': len(campaign['cycles']), 'failures': len(campaign['failures']),
                      'f90_exit': f90.returncode, 'out': str(out)}))
    return 0 if campaign['status'] == 'PASS' else 1


if __name__ == '__main__':
    sys.exit(main())
