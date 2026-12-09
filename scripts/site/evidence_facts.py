"""Render evidence registry counts into the built site and partner brief."""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REGISTRY = ROOT / 'docs' / 'DEVICE_EVIDENCE.json'
FILES = ('index.html', 'js/i18n.js', 'brief.html')
TOKEN = re.compile(r'\{\{evidence\.(total|real|vm|emulators)\}\}')

sys.path.insert(0, str(ROOT))
from dev.device_registry import summary  # noqa: E402


def read_records():
    return json.loads(REGISTRY.read_text(encoding='utf-8'))


def load(records=None):
    return summary(records if records is not None else read_records())


def render(text, counts=None):
    values = counts or load()

    def replace(match):
        return str(values[match.group(1)])

    return TOKEN.sub(replace, text)


def render_site_dir(out, counts=None):
    values = counts or load()
    for relative in FILES:
        path = Path(out) / relative
        text = path.read_text(encoding='utf-8')
        if '{{evidence.' not in text:
            raise ValueError('%s has no evidence tokens' % relative)
        rendered = render(text, values)
        if '{{evidence.' in rendered:
            raise ValueError('%s has an unknown evidence token' % relative)
        path.write_text(rendered, encoding='utf-8')
    return values
