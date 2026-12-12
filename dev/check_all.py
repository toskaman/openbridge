"""Every local gate in one command, before you push (AGENTS.md).

Each gate is a separate process, so one failure never hides the next. The exit code is 1 when any gate
fails. ``--tests`` also runs the documentation and "What's new" unit tests.

    python -m dev.check_all
    python -m dev.check_all --tests
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable


def gates(with_tests: bool) -> list[tuple[str, list[str]]]:
    out = [
        ('Documentation: pairs, links, images, defaults', [PY, '-m', 'dev.check_docs']),
        ("What's new: entry for every change", [PY, '-m', 'dev.check_whats_new', '--base', 'origin/main']),
        ('README install blocks match INSTALL_FACTS.json', [PY, 'scripts/site/install_facts.py', '--check']),
        ('README hardware rows match docs/DEVICE_ROWS.json', [PY, 'scripts/site/device_rows.py', '--check']),
        ('Website theme compiled assets', [PY, '-m', 'dev.build_web_theme', '--check']),
        ('README media bytes', [PY, 'dev/check_readme_media.py']),
        ('Site icons', [PY, '-m', 'dev.build_brand_icons', '--check']),
        ('Hardware registry and test matrix', [PY, '-m', 'dev.device_registry', '--check']),
    ]
    if with_tests:
        out.append((
            'Unit tests: docs, what\'s new, partner commitments',
            [PY, '-m', 'unittest', 'tests.unit.test_docs_bilingual', 'tests.unit.test_whats_new',
             'tests.unit.test_partner_commitments'],
        ))
    return out


def has_origin_main() -> bool:
    done = subprocess.run(['git', 'rev-parse', '--verify', '--quiet', 'origin/main'],
                          cwd=ROOT, capture_output=True, text=True)
    return done.returncode == 0


def hook_installed() -> bool:
    """True when .git/hooks/pre-commit is the "What's new" hook from scripts/git-hooks/."""
    done = subprocess.run(['git', 'rev-parse', '--git-path', 'hooks/pre-commit'],
                          cwd=ROOT, capture_output=True, text=True)
    if done.returncode != 0:
        return True
    path = (ROOT / done.stdout.strip()).resolve()
    try:
        return 'check_whats_new' in path.read_text(encoding='utf-8', errors='replace')
    except OSError:
        return False


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--tests', action='store_true', help='also run the unit tests named above')
    args = parser.parse_args(argv)

    failed = 0
    origin_main = has_origin_main()
    for name, command in gates(args.tests):
        if 'origin/main' in command and not origin_main:
            print(f'SKIP  {name}  (no origin/main ref here)')
            continue
        done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True,
                              encoding='utf-8', errors='replace')
        tail = [line for line in (done.stdout or '').splitlines() if line.strip()][-3:]
        if done.returncode == 0:
            print(f'OK    {name}' + (f'  ({tail[-1]})' if tail else ''))
            continue
        failed += 1
        print(f'FAIL  {name}')
        for line in tail + [line for line in (done.stderr or '').splitlines() if line.strip()][-5:]:
            print('      ' + line)
    if not hook_installed():
        print('NOTE  The pre-commit hook is not installed: sh scripts/git-hooks/install.sh')
    print('All gates passed.' if not failed else f'{failed} gate(s) failed.')
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
