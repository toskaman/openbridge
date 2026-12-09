"""Check the partner brief PDF against its HTML source and public promises."""
import re
import sys
from pathlib import Path

from asset_stamp import digest, pdf_source_digest, pdf_text
from evidence_facts import load

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PDF = ROOT / 'site' / 'OpenBridge-Partner-Brief.pdf'
DEFAULT_SOURCE = ROOT / 'site' / 'brief.html'

# These claims were removed from the brief. A stale PDF that still carries
# one of them must fail, even if its page count or evidence figures look right.
OLD_PROMISES = (
    'from other brands',
    'any brand',
    'every brand',
    'all brands',
    'all robots',
    'with everything else',
    'robots and pcs',
    'verified on the real device',
    'across your devices',
    'de toutes les marques',
    'toutes les marques',
    'toutes vos marques',
    'avec tout le reste',
    'n’importe quelle marque',
    "n'importe quelle marque",
    'tous les appareils',
    'sans limite',
)


def assert_no_old_promises(text):
    normalized = ' '.join(text.lower().replace('’', "'").split())
    for phrase in OLD_PROMISES:
        if phrase in normalized:
            raise ValueError('partner brief still contains an old promise: %r' % phrase)


def check(pdf=DEFAULT_PDF, source=DEFAULT_SOURCE):
    counts = load()
    text = pdf_text(pdf)
    stamped = pdf_source_digest(pdf)
    if stamped != digest(source):
        raise ValueError('partner brief is stale: regenerate it from %s' % source)
    assert_no_old_promises(text)
    checks = (
        (r'\b%d\b\s+runs\s+on\s+real\s+hardware' % counts['real'], 'real-hardware runs'),
        (r'\b%d\b\s+verified\s+entries' % counts['total'], 'verified entries'),
        (r'\b%d\b\s+VMs,\s*\b%d\b\s+emulators' % (counts['vm'], counts['emulators']),
         'VM and emulator runs'),
    )
    for pattern, label in checks:
        if not re.search(pattern, text, re.S):
            raise ValueError('partner brief is stale: missing %s' % label)
    print('partner brief PDF matches %s and the registry' % source)


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    check(Path(args[0]) if args else DEFAULT_PDF)
    return 0


if __name__ == '__main__':
    sys.exit(main())
