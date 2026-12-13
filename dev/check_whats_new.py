"""CI gate and local pre-commit hook: every change adds a "What's new" entry (AGENTS.md, non-negotiable).

A change must add at least one new dated line inside the README.md "What's new" block, the same entry in
README.fr.md, and touch CHANGELOG.md. tests/unit/test_whats_new.py already checks the format, order and language
match; this gate checks that the entry exists at all, so it cannot be forgotten.

    python -m dev.check_whats_new --base origin/main      # what CI runs on pull requests
    python -m dev.check_whats_new --staged                # what the pre-commit hook runs on a local commit
    python -m dev.check_whats_new --fix                   # trim both README blocks to the 3 newest dated entries
"""
import argparse
import re
import subprocess
import sys
from pathlib import Path

ENTRY = re.compile(r'^- `\d{4}-\d{2}-\d{2} \d{2}:\d{2}` \*\*')
STAMP = re.compile(r'^- `(\d{4}-\d{2}-\d{2} \d{2}:\d{2})` ')
START, END = '<!-- whatsnew:start', '<!-- whatsnew:end'
READMES = ('README.md', 'README.fr.md')
MAX_ITEMS = 3


def entries(text):
    """Dated entries of the What's new block."""
    if START not in text:
        return set()
    block = text[text.index(START):text.index(END) if END in text else len(text)]
    return {line.strip() for line in block.splitlines() if ENTRY.match(line.strip())}


def items(text):
    """Every item of the What's new block, dated or not."""
    if START not in text:
        return []
    block = text[text.index(START):text.index(END) if END in text else len(text)]
    return [line.strip() for line in block.splitlines() if line.strip().startswith('- ')]


def missing(base_files, head_files, changed):
    """Problems for a change set. base_files/head_files: {path: text}; changed: changed paths."""
    if not changed:
        return []
    out = []
    for path in READMES:
        head = head_files.get(path, '')
        if not entries(head) - entries(base_files.get(path, '')):
            out.append(f'{path}: add a dated "What\'s new" entry for this change (see AGENTS.md)')
        if len(items(head)) > MAX_ITEMS:
            out.append(f'{path}: keep the "What\'s new" block at {MAX_ITEMS} items, '
                       f'got {len(items(head))}; older ones go to CHANGELOG.md')
    if 'CHANGELOG.md' not in changed:
        out.append('CHANGELOG.md: add the matching line under "## Unreleased"')
    return out


def trim_block(text, keep=MAX_ITEMS):
    """Rebuild one README text so its What's new block holds only the `keep` newest dated
    entries, newest first. Older entries and undated lines are dropped: the dated record
    lives in CHANGELOG.md (AGENTS.md)."""
    lines = text.splitlines()
    starts = [i for i, line in enumerate(lines) if START in line]
    ends = [i for i, line in enumerate(lines) if END in line]
    if not starts or not ends or ends[0] <= starts[0]:
        return text
    stamped = [line for line in lines[starts[0] + 1:ends[0]] if line.strip() and STAMP.match(line)]
    stamped.sort(key=lambda line: STAMP.match(line).group(1), reverse=True)
    rebuilt = lines[:starts[0] + 1] + [''] + stamped[:keep] + [''] + lines[ends[0]:]
    return '\n'.join(rebuilt) + ('\n' if text.endswith('\n') else '')


def fix_readmes(root=Path('.')):
    """Trim both README blocks in place. Returns the paths rewritten."""
    changed = []
    for name in READMES:
        path = root / name
        if not path.exists():
            continue
        old = path.read_text(encoding='utf-8')
        new = trim_block(old)
        if new != old:
            path.write_text(new, encoding='utf-8')
            changed.append(name)
    return changed


def _git(*args):
    return subprocess.run(['git', *args], capture_output=True, text=True, encoding='utf-8', check=True).stdout


def _show(ref, path):
    """Text of path at ref; '' when it does not exist there. ref '' means the index."""
    done = subprocess.run(['git', 'show', f'{ref}:{path}'], capture_output=True, text=True, encoding='utf-8')
    return done.stdout if done.returncode == 0 else ''


def for_base(base):
    """Problems for the commits between base and HEAD (pull request check)."""
    merge_base = _git('merge-base', base, 'HEAD').strip()
    changed = {x for x in _git('diff', '--name-only', merge_base, 'HEAD').splitlines() if x}
    return missing({p: _show(merge_base, p) for p in READMES}, {p: _show('HEAD', p) for p in READMES}, changed)


def for_staged():
    """Problems for what is staged now, HEAD against the index (pre-commit hook)."""
    changed = {x for x in _git('diff', '--cached', '--name-only').splitlines() if x}
    return missing({p: _show('HEAD', p) for p in READMES}, {p: _show('', p) for p in READMES}, changed)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument('--base', help='base ref, e.g. origin/main (pull request check)')
    g.add_argument('--staged', action='store_true', help='check what is staged now (pre-commit hook)')
    g.add_argument('--fix', action='store_true',
                   help='rewrite both README blocks keeping only the 3 newest dated entries')
    a = p.parse_args(argv)

    if a.fix:
        changed = fix_readmes()
        for name in READMES:
            print(('trimmed ' if name in changed else 'already trimmed ') + name)
        return 0
    try:
        problems = for_staged() if a.staged else for_base(a.base)
    except subprocess.CalledProcessError as exc:
        print('check_whats_new: git failed:', (exc.stderr or '').strip() or exc.returncode)
        return 2
    for line in problems:
        print('MISSING', line)
    if problems:
        print("Every change updates \"What's new\" in README.md and README.fr.md, and CHANGELOG.md (AGENTS.md).")
        print('One-off bypass: git commit --no-verify (or OPENBRIDGE_SKIP_WHATS_NEW=1).')
        return 1
    print("What's new updated:", a.base or 'staged change')
    return 0


if __name__ == '__main__':
    sys.exit(main())
