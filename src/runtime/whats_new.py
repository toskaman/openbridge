"""The "What's new" log, inside the app: the dated entries of README.md / README.fr.md, newest first.

The README block is the single source (AGENTS.md: every change adds one entry in both languages). This reads it
as plain text for the PC's Home page: date, title, sentence; markdown links keep their text and their URL.
"""
import re
from pathlib import Path

from ._paths import resolve_data

ROOT = Path(__file__).resolve().parents[2]
ENTRY = re.compile(r'^- `(\d{4}-\d{2}-\d{2}) (\d{2}:\d{2})` \*\*(.+?):?\*\*:?\s*(.*)$')
LINK = re.compile(r'\[([^\]]+)\]\(([^)\s]+)\)')


def _plain(text):
    links = [{'text': t, 'url': u if re.match(r'^https?://', u) else 'https://github.com/toskaman/openbridge/blob/main/' + u.lstrip('./')}
             for t, u in LINK.findall(text)]
    return LINK.sub(r'\1', text).replace('`', '').strip(), links


def entries(lang='en', limit=5, root=ROOT):
    name = 'README.fr.md' if lang == 'fr' else 'README.md'
    path = resolve_data(name, root) if (root is None or Path(root) == ROOT) else Path(root) / name
    try:
        text = path.read_text(encoding='utf-8')
    except OSError:
        return []
    if '<!-- whatsnew:start' not in text:
        return []
    block = text[text.index('<!-- whatsnew:start'):text.index('<!-- whatsnew:end') if '<!-- whatsnew:end' in text else len(text)]
    out = []
    for line in block.splitlines():
        m = ENTRY.match(line.strip())
        if not m:
            continue
        body, links = _plain(m.group(4))
        title, _ = _plain(m.group(3))
        out.append({'date': m.group(1), 'time': m.group(2), 'title': title.rstrip(':').strip(),
                    'text': body[:1].upper() + body[1:], 'links': links})
        if len(out) >= limit:
            break
    return out


def api(query):
    lang = (query.get('lang') or ['en'])[0] if isinstance(query, dict) else 'en'
    try:
        n = max(1, min(20, int((query.get('n') or ['5'])[0])))
    except (ValueError, TypeError):
        n = 5
    return {'lang': 'fr' if lang == 'fr' else 'en', 'entries': entries('fr' if lang == 'fr' else 'en', n)}
