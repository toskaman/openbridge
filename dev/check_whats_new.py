"""CI gate: every pull request adds a "What's new" entry (AGENTS.md, non-negotiable).

A pull request must add at least one new dated line inside the README.md "What's new" block, the same entry in
README.fr.md, and touch CHANGELOG.md. tests/unit/test_whats_new.py already checks the format, order and language
match; this gate checks that the entry exists at all, so it cannot be forgotten.

    python -m dev.check_whats_new --base origin/main      # what CI runs on pull requests
"""
import argparse
import re
import subprocess
import sys

ENTRY = re.compile(r'^- `\d{4}-\d{2}-\d{2} \d{2}:\d{2}` \*\*')
START, END = '<!-- whatsnew:start', '<!-- whatsnew:end'


def entries(text):
    """Dated entries of the What's new block (visible and older ones)."""
    if START not in text:
        return set()
    block = text[text.index(START):text.index(END) if END in text else len(text)]
    return {line.strip() for line in block.splitlines() if ENTRY.match(line.strip())}


def missing(base_files, head_files, changed):
    """Problems for a change set. base_files/head_files: {path: text}; changed: changed paths."""
    if not changed:
        return []
    out = []
    for path in ('README.md', 'README.fr.md'):
        if not entries(head_files.get(path, '')) - entries(base_files.get(path, '')):
            out.append(f'{path}: add a dated "What\'s new" entry for this change (see AGENTS.md)')
    if 'CHANGELOG.md' not in changed:
        out.append('CHANGELOG.md: add the matching line under "## Unreleased"')
    return out


def _git(*args):
    return subprocess.run(['git', *args], capture_output=True, text=True, encoding='utf-8', check=True).stdout


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('--base', required=True, help='base ref, e.g. origin/main')
    a = p.parse_args(argv)
    merge_base = _git('merge-base', a.base, 'HEAD').strip()
    changed = {x for x in _git('diff', '--name-only', merge_base, 'HEAD').splitlines() if x}

    def show(ref, path):
        try:
            return _git('show', f'{ref}:{path}')
        except subprocess.CalledProcessError:
            return ''
    paths = ('README.md', 'README.fr.md')
    problems = missing({x: show(merge_base, x) for x in paths}, {x: show('HEAD', x) for x in paths}, changed)
    for line in problems:
        print('MISSING', line)
    if problems:
        print("Every change updates \"What's new\" in README.md and README.fr.md, and CHANGELOG.md (AGENTS.md).")
        return 1
    print("What's new updated:", len(changed), 'changed file(s).')
    return 0


if __name__ == '__main__':
    sys.exit(main())
