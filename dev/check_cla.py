"""CLA gate for pull requests (docs/CLA.md).

An external pull request is mergeable only when every commit it adds carries a
`Signed-off-by: Name <email>` trailer whose email matches the commit author, and
its description contains the sentence `I agree to the OpenBridge CLA`. Pull
requests opened by the repository owner or by a bot are not asked for it.

CI passes the pull request through the environment (never through the shell):
PR_AUTHOR, PR_BODY, REPO_OWNER.

    python -m dev.check_cla --base origin/main
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys

AGREEMENT = 'I agree to the OpenBridge CLA'
_SIGNOFF = re.compile(r'^Signed-off-by:\s*(.+?)\s*<([^<>\s]+)>\s*$', re.IGNORECASE | re.MULTILINE)


def check(commits, author, owner, body):
    """commits: [(sha, author_email, message)]. Returns a list of problems (empty = OK)."""
    login = (author or '').strip()
    if not login:
        return ['pull request author unknown']
    if login.lower() == (owner or '').strip().lower() or login.endswith('[bot]'):
        return []
    problems = []
    if AGREEMENT.lower() not in (body or '').lower():
        problems.append(f'the pull request description must contain "{AGREEMENT} (docs/CLA.md)"')
    for sha, email, message in commits:
        signers = {m.group(2).lower() for m in _SIGNOFF.finditer(message or '')}
        if not signers:
            problems.append(f'{sha[:10]}: no "Signed-off-by:" line (commit with `git commit -s`)')
        elif (email or '').lower() not in signers:
            problems.append(f'{sha[:10]}: Signed-off-by email does not match the author email {email}')
    return problems


def _commits(base):
    out = subprocess.run(['git', 'log', '--no-merges', '--format=%H%x00%ae%x00%B%x01', f'{base}..HEAD'],
                         capture_output=True, text=True, check=True).stdout
    commits = []
    for record in out.split('\x01'):
        record = record.strip('\n')
        if record:
            sha, email, message = record.split('\x00', 2)
            commits.append((sha, email, message))
    return commits


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--base', required=True)
    args = ap.parse_args(argv)
    problems = check(_commits(args.base), os.environ.get('PR_AUTHOR'), os.environ.get('REPO_OWNER'),
                     os.environ.get('PR_BODY'))
    if problems:
        print('CLA check failed (see docs/CLA.md):')
        for p in problems:
            print(' -', p)
        return 1
    print('CLA check passed.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
