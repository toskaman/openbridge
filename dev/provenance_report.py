"""Provenance figures from git metadata, for a lawyer or an acquirer's due diligence.

Counts commits (merges excluded) by canonical author (.mailmap), commits that carry an
AI co-author trailer, and commits whose message names another AI tool. Git metadata only:
treat the AI figures as a lower bound (an assistant that left no trailer is not counted).

    python -m dev.provenance_report            # markdown on stdout
    python -m dev.provenance_report --json
"""
from __future__ import annotations

import argparse
import collections
import json
import re
import subprocess
import sys

_TRAILER = re.compile(r'^co-authored-by:\s*(.+?)\s*<', re.IGNORECASE | re.MULTILINE)
_TOOLS = re.compile(r'\b(gemini|neon|codex|copilot|cursor|chatgpt)\b', re.IGNORECASE)
_AI_NAME = re.compile(r'\b(claude|muse|gpt|gemini|copilot|codex)\b|\(ai agent\)', re.IGNORECASE)


def collect(rev='HEAD'):
    out = subprocess.run(['git', 'log', '--use-mailmap', '--no-merges', '--format=%H%x00%aN%x00%B%x01', rev],
                         capture_output=True, text=True, check=True).stdout
    total = 0
    authors = collections.Counter()
    trailers = collections.Counter()
    with_ai_trailer = 0
    tool_mentions = 0
    ai_authored = 0
    for record in out.split('\x01'):
        record = record.strip('\n')
        if not record:
            continue
        _sha, author, body = record.split('\x00', 2)
        total += 1
        authors[author] += 1
        if _AI_NAME.search(author):
            ai_authored += 1
        names = {re.sub(r'\s+\d+(\.\d+)*$', '', n).strip() for n in _TRAILER.findall(body)}
        ai_names = {n for n in names if _AI_NAME.search(n)}
        if ai_names:
            with_ai_trailer += 1
            trailers.update(ai_names)
        if _TOOLS.search(body):
            tool_mentions += 1
    return {'commits': total, 'authors': dict(authors.most_common()), 'ai_authored_commits': ai_authored,
            'commits_with_ai_coauthor_trailer': with_ai_trailer, 'ai_coauthors': dict(trailers.most_common()),
            'commits_naming_another_ai_tool': tool_mentions}


def markdown(r):
    pct = lambda n: f'{100 * n / r["commits"]:.0f} %' if r['commits'] else '-'
    lines = ['# Provenance (git metadata, lower bound for AI involvement)', '',
             f'- Commits (merges excluded): {r["commits"]}',
             f'- Commits authored under an AI agent identity: {r["ai_authored_commits"]} ({pct(r["ai_authored_commits"])})',
             f'- Commits with an AI co-author trailer: {r["commits_with_ai_coauthor_trailer"]} '
             f'({pct(r["commits_with_ai_coauthor_trailer"])})',
             f'- Commits whose message names another AI tool: {r["commits_naming_another_ai_tool"]}', '',
             '| Author (.mailmap) | Commits |', '| --- | --- |']
    lines += [f'| {a} | {n} |' for a, n in r['authors'].items()]
    lines += ['', '| AI co-author trailer | Commits |', '| --- | --- |']
    lines += [f'| {a} | {n} |' for a, n in r['ai_coauthors'].items()]
    return '\n'.join(lines) + '\n'


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--json', action='store_true')
    ap.add_argument('--rev', default='HEAD')
    args = ap.parse_args(argv)
    r = collect(args.rev)
    sys.stdout.write(json.dumps(r, indent=2) + '\n' if args.json else markdown(r))
    return 0


if __name__ == '__main__':
    sys.exit(main())
