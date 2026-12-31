"""Run the browser smoke scripts under a per-script timeout.

The default mode is ``hermetic``: it starts no hardware or owner-server check.
Use ``--mode hardware`` or ``--mode manual`` explicitly, or ``--mode all`` for an
operator-run sweep. Each script runs in its own process; a timed-out script's
process tree is killed and its cycle is recorded as a failure. Results and logs
are written under ``--out`` (``artifacts/e2e-smokes-<UTC>`` by default).

    python -m tests.e2e.run_smokes --list
    python -m tests.e2e.run_smokes --mode hermetic --timeout 300
"""
import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from scripts.verify.nightly_soak import reap_process
from tests.e2e.smoke_manifest import MODES, ROOT, SMOKES

TIMEOUT_RC = 124
DEFAULT_TIMEOUT_S = 300


def utc_now():
    return datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')


def select(mode):
    """The manifest entries selected by a CLI mode."""
    if mode == 'all':
        return list(SMOKES)
    return [smoke for smoke in SMOKES if smoke.mode == mode]


def build_summary(mode, timeout_s, records, started_utc, ended_utc, out_dir):
    """A run passes only when every selected script exited cleanly."""
    failures = [record['name'] for record in records if not record['ok']]
    return {
        'mode': mode,
        'started_utc': started_utc,
        'ended_utc': ended_utc,
        'timeout_s': timeout_s,
        'selected': len(records),
        'status': 'PASS' if records and not failures else 'FAIL',
        'failures': failures,
        'scripts': records,
        'out': str(out_dir),
    }


def run_command(name, command, timeout_s, out_dir, cwd=None):
    """Run one command, bounded by ``timeout_s``, and return its record."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    workdir = Path(cwd) if cwd is not None else ROOT
    env = os.environ.copy()
    env['PYTHONPATH'] = str(ROOT) + (os.pathsep + env['PYTHONPATH']
                                    if env.get('PYTHONPATH') else '')
    log_path = out_dir / (name + '.log')
    started_utc = utc_now()
    started = time.monotonic()
    rc = 1
    timed_out = False
    error = None
    proc = None
    with log_path.open('w', encoding='utf-8') as log:
        try:
            proc = subprocess.Popen(
                command, cwd=str(workdir), env=env, stdout=log,
                stderr=subprocess.STDOUT, start_new_session=os.name != 'nt')
        except OSError as exc:
            rc = 1
            error = str(exc)
            log.write('\nSMOKE START ERROR: %s\n' % error)
        else:
            try:
                proc.wait(timeout=timeout_s)
            except subprocess.TimeoutExpired:
                rc = TIMEOUT_RC
                timed_out = True
                log.write('\nSMOKE TIMEOUT after %ss\n' % timeout_s)
                log.flush()
                # taskkill can emit local-codepage bytes; keep the smoke log UTF-8.
                cleanup = reap_process(proc, subprocess.DEVNULL)
                if cleanup:
                    error = cleanup
            except KeyboardInterrupt:
                # Ctrl-C must stop the campaign, but not leave the child behind.
                reap_process(proc, subprocess.DEVNULL)
                raise
            except Exception as exc:
                rc = 1
                error = repr(exc)
                # wait() can fail after a successful spawn: never leak that child.
                cleanup = reap_process(proc, subprocess.DEVNULL)
                if cleanup:
                    error = '%s; cleanup: %s' % (error, cleanup)
                log.write('\nSMOKE ERROR: %s\n' % error)
            else:
                rc = proc.returncode
    record = {
        'name': name,
        'started_utc': started_utc,
        'exit_code': rc,
        'timed_out': timed_out,
        'elapsed_s': round(time.monotonic() - started, 1),
        'log': str(log_path),
    }
    if error:
        record['error'] = error
    record['ok'] = rc == 0 and not timed_out and error is None
    return record


def run_smoke(smoke, timeout_s, out_dir, cwd=None):
    """Run one manifest entry as an importable module from the chosen workdir."""
    if not smoke.path.is_file():
        raise FileNotFoundError('missing smoke script: %s' % smoke.path)
    return run_command(smoke.name, [sys.executable, '-m', smoke.module],
                       timeout_s, out_dir, cwd=cwd)


def run_selected(smokes, timeout_s, out_dir, cwd=None):
    """Run entries sequentially so local ports and browser resources do not race."""
    return [run_smoke(smoke, timeout_s, out_dir, cwd=cwd) for smoke in smokes]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--mode', choices=MODES + ('all',), default='hermetic',
                        help='scripts to run (default: hermetic)')
    parser.add_argument('--timeout', type=int, default=DEFAULT_TIMEOUT_S,
                        help='seconds allowed for each script (default: 300)')
    parser.add_argument('--out', default=None,
                        help='evidence directory (default: artifacts/e2e-smokes-<UTC>)')
    parser.add_argument('--workdir', default=None,
                        help='working directory for each script (default: current directory)')
    parser.add_argument('--list', action='store_true',
                        help='list the manifest and exit without running anything')
    args = parser.parse_args(argv)
    if args.timeout <= 0:
        parser.error('--timeout must be positive')

    if args.mode == 'hermetic':
        from tests import _profile  # noqa: F401 - the owner's real devices must not appear in a hermetic run
    selected = select(args.mode)
    if args.list:
        for smoke in selected:
            print('%-31s %-8s %-8s browser=%s' % (
                smoke.name, smoke.mode, smoke.server, str(smoke.browser).lower()))
        return 0

    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    out_dir = Path(args.out) if args.out else ROOT / 'artifacts' / ('e2e-smokes-' + stamp)
    out_dir.mkdir(parents=True, exist_ok=True)
    workdir = Path(args.workdir).expanduser() if args.workdir else Path.cwd()
    if not workdir.is_dir():
        parser.error('--workdir must be an existing directory')
    started_utc = utc_now()
    records = run_selected(selected, args.timeout, out_dir, cwd=workdir)
    summary = build_summary(args.mode, args.timeout, records, started_utc,
                            utc_now(), out_dir)
    summary_path = out_dir / 'summary.json'
    summary_path.write_text(json.dumps(summary, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'status': summary['status'], 'selected': summary['selected'],
                      'failures': summary['failures'], 'out': str(out_dir)}))
    return 0 if summary['status'] == 'PASS' else 1


if __name__ == '__main__':
    sys.exit(main())
