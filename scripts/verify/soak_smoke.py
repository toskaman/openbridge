"""Scheduled soak smoke: the real loopback server under steady local load.

Spawns `python -m src.server` with an isolated LOCALAPPDATA temp dir, waits
until GET / answers 200 (the server only answers the loopback Host, see
host_allowed in src/server.py), then hammers /, /api/v2/whats_new?lang=en and
lang=fr with two worker threads for --duration-s seconds. Child RSS is sampled
from /proc where available. The child is always terminated in a finally block.

Assertions: zero 5xx responses, zero connection errors after the ready phase
(and an error rate below 1%), RSS growth below 150 MiB when samples exist, a
200 on the final GET /, and a clean terminate. Summary JSON and the server log
tail land in $OPENBRIDGE_SOAK_EVIDENCE (or a fresh temp dir).

    python scripts/verify/soak_smoke.py --duration-s 60
"""
import argparse
import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

MAX_DURATION_S = 1800
READY_BUDGET_S = 30
REQUEST_TIMEOUT_S = 10
READY_TIMEOUT_S = 2
WORKERS = 2
REQUEST_PAUSE_S = 0.05
RSS_SAMPLE_INTERVAL_S = 30
RSS_GROWTH_BUDGET_MIB = 150
TERMINATE_WAIT_S = 10
PATHS = ('/', '/api/v2/whats_new?n=3&lang=en', '/api/v2/whats_new?n=3&lang=fr')


def ephemeral_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


def fetch(path, port, timeout):
    """GET one loopback path; (status, None) on a response, (None, error) otherwise."""
    request = urllib.request.Request(
        f'http://127.0.0.1:{port}{path}', headers={'Host': f'127.0.0.1:{port}'})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            response.read()
            return response.status, None
    except urllib.error.HTTPError as error:
        try:
            error.read()
        except Exception:
            pass
        return error.code, None
    except Exception as error:
        return None, error


def sample_rss_mib(pid) -> float | None:
    try:
        text = Path(f'/proc/{pid}/status').read_text(encoding='utf-8')
    except OSError:
        return None
    for line in text.splitlines():
        if line.startswith('VmRSS:'):
            parts = line.split()
            try:
                return int(parts[1]) / 1024
            except (IndexError, ValueError):
                return None
    return None


def log_tail(log_path, max_chars=8000) -> str:
    try:
        text = Path(log_path).read_text(encoding='utf-8', errors='replace')
    except OSError:
        return '(server log unavailable)'
    if not text:
        return '(server log empty)'
    return text[-max_chars:]


def terminate_child(proc) -> bool:
    """Terminate with a kill fallback; True only when terminate alone sufficed."""
    if proc is None or proc.poll() is not None:
        return False
    try:
        proc.terminate()
    except OSError:
        pass
    try:
        proc.wait(timeout=TERMINATE_WAIT_S)
        return True
    except subprocess.TimeoutExpired:
        pass
    try:
        proc.kill()
        proc.wait(timeout=TERMINATE_WAIT_S)
    except (OSError, subprocess.TimeoutExpired):
        pass
    return False


def worker(port, deadline, counts, lock):
    while time.monotonic() < deadline:
        for path in PATHS:
            if time.monotonic() >= deadline:
                break
            status, error = fetch(path, port, REQUEST_TIMEOUT_S)
            with lock:
                counts['requests'] += 1
                if error is not None:
                    counts['errors'] += 1
                    counts['connection_errors'] += 1
                else:
                    counts['status_counts'][status] = counts['status_counts'].get(status, 0) + 1
                    if 500 <= status < 600:
                        counts['five_xx'] += 1
            time.sleep(REQUEST_PAUSE_S)


def rss_sampler(pid, samples, lock, stop_event):
    value = sample_rss_mib(pid)
    if value is not None:
        with lock:
            samples.append(value)
    while not stop_event.wait(RSS_SAMPLE_INTERVAL_S):
        value = sample_rss_mib(pid)
        if value is not None:
            with lock:
                samples.append(value)


def main() -> int:
    parser = argparse.ArgumentParser(description='Loopback server soak smoke')
    parser.add_argument('--duration-s', type=int, default=600,
                        help='load duration in seconds, clamped to 1800 (default: 600)')
    parser.add_argument('--port', type=int, default=None,
                        help='loopback port (default: ephemeral)')
    args = parser.parse_args()
    if args.duration_s <= 0:
        parser.error('--duration-s must be positive')
    duration_s = min(args.duration_s, MAX_DURATION_S)
    port = args.port or ephemeral_port()

    evidence = Path(os.environ.get('OPENBRIDGE_SOAK_EVIDENCE')
                    or tempfile.mkdtemp(prefix='openbridge-soak-'))
    evidence.mkdir(parents=True, exist_ok=True)
    log_path = evidence / 'server.log'

    env = dict(os.environ)
    env['LOCALAPPDATA'] = tempfile.mkdtemp(prefix='openbridge-soak-localappdata-')

    counts = {'requests': 0, 'errors': 0, 'connection_errors': 0,
              'status_counts': {}, 'five_xx': 0}
    counts_lock = threading.Lock()
    rss_samples = []
    rss_lock = threading.Lock()
    failures_so_far = []
    spawn_error = None
    ready = False
    final_status = None
    clean_terminate = False
    proc = None
    log_file = None
    started = time.monotonic()
    try:
        log_file = open(log_path, 'w', encoding='utf-8')
        proc = subprocess.Popen(
            [sys.executable, '-m', 'src.server', '--port', str(port)],
            cwd=str(ROOT), env=env, stdout=log_file, stderr=subprocess.STDOUT)
        ready_deadline = time.monotonic() + READY_BUDGET_S
        while time.monotonic() < ready_deadline:
            if proc.poll() is not None:
                break
            status, _error = fetch('/', port, READY_TIMEOUT_S)
            if status == 200:
                ready = True
                break
            time.sleep(0.25)
        if not ready:
            log_file.flush()
            tail = log_tail(log_path)
            print('server log tail:')
            print(tail)
        else:
            deadline = time.monotonic() + duration_s
            stop_event = threading.Event()
            sampler = threading.Thread(
                target=rss_sampler, args=(proc.pid, rss_samples, rss_lock, stop_event),
                daemon=True)
            sampler.start()
            threads = [threading.Thread(
                target=worker, args=(port, deadline, counts, counts_lock), daemon=True)
                for _ in range(WORKERS)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
            stop_event.set()
            sampler.join(timeout=2)
            final_status, _error = fetch('/', port, REQUEST_TIMEOUT_S)
    except Exception as error:
        spawn_error = repr(error)
        failures_so_far.append(f'failed to run soak: {error}')
    finally:
        clean_terminate = terminate_child(proc)
        if log_file is not None:
            log_file.close()
    elapsed_s = time.monotonic() - started

    requests = counts['requests']
    errors = counts['errors']
    error_rate = errors / requests if requests else 1.0
    rss_first = rss_samples[0] if rss_samples else None
    rss_last = rss_samples[-1] if rss_samples else None
    rss_growth_mib = (rss_last - rss_first) if rss_samples else None
    assertions = {
        'ready': ready,
        'final_get_200': final_status == 200,
        'zero_5xx': counts['five_xx'] == 0,
        'all_responses_200': set(counts['status_counts']) == {200},
        'connection_error_rate_lt_1pct': error_rate < 0.01,
        'zero_connection_errors_after_ready': counts['connection_errors'] == 0,
        'rss_growth_lt_150mib': rss_growth_mib is None or rss_growth_mib < RSS_GROWTH_BUDGET_MIB,
        'clean_terminate': clean_terminate,
    }
    failures = list(failures_so_far)
    if spawn_error is None and not ready:
        failures.append(f'server never became ready within {READY_BUDGET_S}s on port {port}')
    if ready and final_status != 200:
        failures.append(f'final GET / returned {final_status}, expected 200')
    if counts['five_xx']:
        failures.append(f"{counts['five_xx']} responses were 5xx, expected zero")
    if set(counts['status_counts']) != {200}:
        failures.append(f"non-200 responses seen: {counts['status_counts']}, expected only 200")
    if not assertions['connection_error_rate_lt_1pct']:
        failures.append(f"connection-error rate {error_rate:.2%} is not below 1% ({errors}/{requests})")
    if counts['connection_errors']:
        failures.append(
            f"{counts['connection_errors']} connection errors after the ready phase, expected zero")
    if rss_growth_mib is not None and rss_growth_mib >= RSS_GROWTH_BUDGET_MIB:
        failures.append(
            f'RSS grew {rss_growth_mib:.1f} MiB ({rss_first:.1f} -> {rss_last:.1f}), '
            f'budget is {RSS_GROWTH_BUDGET_MIB} MiB')
    if not clean_terminate:
        failures.append('child server did not terminate cleanly (kill fallback needed or already exited)')

    summary = {
        'status': 'FAIL' if failures else 'OK',
        'duration_s_requested': args.duration_s,
        'duration_s': duration_s,
        'port': port,
        'pid': proc.pid if proc is not None else None,
        'requests': requests,
        'errors': errors,
        'connection_errors': counts['connection_errors'],
        'error_rate': error_rate,
        'status_counts': {str(code): n for code, n in sorted(counts['status_counts'].items())},
        'five_xx': counts['five_xx'],
        'rss_samples_mib': rss_samples,
        'rss_first_mib': rss_first,
        'rss_last_mib': rss_last,
        'rss_growth_mib': rss_growth_mib,
        'elapsed_s': round(elapsed_s, 1),
        'final_status': final_status,
        'ready': ready,
        'clean_terminate': clean_terminate,
        'exit_code': proc.returncode if proc is not None else None,
        'spawn_error': spawn_error,
        'assertions': assertions,
        'failures': failures,
        'evidence_dir': str(evidence),
        'server_log': str(log_path),
        'localappdata': env['LOCALAPPDATA'],
    }
    try:
        (evidence / 'soak-summary.json').write_text(
            json.dumps(summary, indent=2) + '\n', encoding='utf-8')
        (evidence / 'server.log.tail.txt').write_text(
            log_tail(log_path) + '\n', encoding='utf-8')
    except OSError as write_error:
        failures.append(f'failed to write evidence: {write_error}')
        summary['status'] = 'FAIL'
        summary['failures'] = failures

    if rss_first is not None:
        rss_text = f'{rss_first:.1f}->{rss_last:.1f}'
    else:
        rss_text = 'n/a->n/a'
    print(f'soak: {requests} requests, {errors} errors, RSS {rss_text} MiB, {elapsed_s:.1f}s')
    for failure in failures:
        print('FAIL:', failure)
    if failures:
        return 1
    print('soak smoke OK: no 5xx, no connection errors after ready, RSS growth within budget, '
          f'clean terminate; evidence: {evidence}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
