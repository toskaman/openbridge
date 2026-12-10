#!/usr/bin/env python3
"""Permanent consistency gate for the partner dossier in docs/partners/sellable/.

Checks:
* every Markdown file and link in the pack;
* the canonical prices, options, VAT and validity periods;
* the evidence counters, document count, contract articles and DPA annexes;
* the entity, licence, language and security mentions that the pack promises.

Run from the repository root:

    python scripts/check_partner_pack.py
"""
import json
import re
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / 'docs' / 'partners' / 'sellable'
PUBLIC = (
    'README.md', 'ENTITY.md', 'PRICING.md', 'ORDER_FORM.md', 'CONTRACT.md',
    'DPA.md', 'SLA.md', 'SECURITY.md', 'CONTINUITY.md',
)
INTERNAL = ('_FACTS.md', '_REVIEW.md')
EXPECTED_FILES = set(PUBLIC + INTERNAL)
VERSION = 'Version 1.0 — 8 décembre 2026'
WARNING = re.compile(r'Modèle.*relire par un juriste', re.I)
LINK = re.compile(r'\[[^\]]*\]\(([^)]+)\)')
URL = re.compile(r'https?://[^\s`<>)]+')
REF = re.compile(r'`([^`]+\.md)`')
AMOUNT = re.compile(r'(?<![\d])[0-9][0-9\s\xa0\u202f.,]*\s*€')
HEADING = re.compile(r'^#{1,6}\s+(.+)$', re.M)

PRICE_LABELS = (
    ('Support P1', {'2 500'}),
    ('Option P1', {'2 500'}),
    ('P1', {'2 500'}),
    ('Royalty', {'0,40'}),
    ('Famille de produits supplémentaire', {'7 500'}),
    ('Branche LTS', {'5 000'}),
    ("Jour d'intégration", {'1 200'}),
    ("Audit d'API", {'5 500'}),
    ('Benchmark appareil', {'4 500'}),
    ('Co-marketing', {'3 500'}),
    ('Intervention sur site', {'1 500'}),
    ('Pilote', {'7 500'}),
    ('Partenaire', {'14 900'}),
    ('OEM', {'39 900'}),
)
FORMULA_PRICES = {'7 500', '14 900', '39 900'}
EXAMPLE_TOTALS = {'4 000'}
EXPLICIT_ANCHOR = re.compile(r'<a\s+id=["\']([^"\']+)', re.I)


def read(path):
    return path.read_text(encoding='utf-8')


def text_of(path):
    return read(path)


def normalize(text):
    return re.sub(r'\s+', ' ', text.replace('\xa0', ' ').replace('\u202f', ' ')).strip()


def amount_re(amount):
    """Match a canonical amount with flexible thousands spaces and decimals."""
    integer, _, decimal = amount.partition(',')
    integer_re = r'\s*'.join(re.escape(char) for char in integer)
    decimal_re = r'[,.]' + decimal if decimal else r'(?:[,.]00)?'
    return re.compile(r'(?<![\d])' + integer_re + decimal_re + r'\s*€')


def has_amount(text, amount):
    return bool(amount_re(amount).search(normalize(text)))


def amounts_in(line):
    found = set()
    for raw in AMOUNT.findall(normalize(line)):
        value = raw.replace('€', '').replace('\xa0', ' ').replace('\u202f', ' ').strip()
        value = re.sub(r'\s+', ' ', value)
        value = re.sub(r'[,.]00$', '', value)
        found.add(value)
    return found


def check_price_lines():
    errors = []
    for name in sorted(EXPECTED_FILES):
        for number, line in enumerate(text_of(PACK / name).splitlines(), 1):
            actual = amounts_in(line)
            if not actual:
                continue
            # Price tables, headings, list items and bold price labels only.
            # Prose examples (service credits, liability caps) are not prices.
            lower = line.lower()
            labels = [label for label, _ in PRICE_LABELS if label.lower() in lower]
            stripped = line.lstrip()
            prose_price = any(
                re.search(r'%s\s*[:—–-]\s*[0-9]' % re.escape(label), line, re.I)
                for label in labels)
            if not (stripped.startswith(('|', '#', '-', '*')) or
                    (stripped.startswith('**') and labels) or prose_price):
                continue
            if not labels and 'prix' in lower and '|' in line:
                allowed = set(FORMULA_PRICES)
            else:
                allowed = set().union(*(values for label, values in PRICE_LABELS if label in labels))
            if not allowed:
                continue
            if name == 'PRICING.md' and 'royalty' in lower and '|' in line:
                allowed |= EXAMPLE_TOTALS
            extra = actual - allowed
            if extra:
                errors.append('%s:%d: unexpected price %s' % (name, number, ', '.join(sorted(extra))))
    return errors


def slug(text):
    text = re.sub(r'<[^>]+>', '', text).strip().lower()
    text = re.sub(r'[^\w\s-]', '', text, flags=re.UNICODE)
    return re.sub(r'\s+', '-', text)


def anchors(path):
    text = re.sub(r'```.*?```', '', read(path), flags=re.S)
    found = {slug(match.group(1)) for match in HEADING.finditer(text)}
    found.update(EXPLICIT_ANCHOR.findall(text))
    return found


def check_files():
    errors = []
    actual = {path.name for path in PACK.glob('*.md')}
    for name in sorted(EXPECTED_FILES - actual):
        errors.append('missing pack file: %s' % name)
    for name in sorted(actual - EXPECTED_FILES):
        errors.append('unlisted pack file: %s' % name)
    return errors


def check_links():
    errors = []
    anchor_cache = {}
    for name in sorted(EXPECTED_FILES):
        page = PACK / name
        text = re.sub(r'```.*?```', '', read(page), flags=re.S)
        for raw in REF.findall(text):
            if raw.startswith('../'):
                destination = (page.parent / raw).resolve()
                if not destination.exists():
                    errors.append('%s: broken source reference %s' % (name, raw))
        for raw in URL.findall(text):
            parsed = urlsplit(raw)
            if not parsed.netloc:
                errors.append('%s: invalid URL %s' % (name, raw))
        for raw in LINK.findall(text):
            target = raw.strip().strip('<>')
            if target.startswith(('http://', 'https://', 'mailto:', 'tel:')):
                if target.startswith(('http://', 'https://')):
                    parsed = urlsplit(target)
                    if not parsed.netloc:
                        errors.append('%s: invalid URL %s' % (name, target))
                continue
            path, _, fragment = target.partition('#')
            path = path.split('?', 1)[0]
            if not path:
                destination = page
            else:
                destination = (page.parent / unquote(path)).resolve()
            if not destination.exists():
                errors.append('%s: broken link %s' % (name, target))
                continue
            if fragment and destination.suffix.lower() == '.md':
                known = anchor_cache.setdefault(destination, anchors(destination))
                if fragment not in known:
                    errors.append('%s: broken anchor %s' % (name, target))
    return errors


def check_readme_index():
    errors = []
    readme = text_of(PACK / 'README.md')
    for name in PUBLIC[1:]:
        if '](%s)' % name not in readme:
            errors.append('README.md: missing document link %s' % name)
    facts = text_of(PACK / '_FACTS.md')
    for name in sorted(EXPECTED_FILES):
        if name not in facts:
            errors.append('_FACTS.md: missing document entry %s' % name)
    return errors


def check_prices():
    errors = []
    canonical = (
        ('7 500', ('README.md', 'PRICING.md', 'ORDER_FORM.md', '_FACTS.md', '_REVIEW.md')),
        ('14 900', ('README.md', 'PRICING.md', 'ORDER_FORM.md', '_FACTS.md', '_REVIEW.md')),
        ('39 900', ('README.md', 'PRICING.md', 'ORDER_FORM.md', '_FACTS.md', '_REVIEW.md')),
        ('0,40', ('README.md', 'PRICING.md', 'ORDER_FORM.md', '_FACTS.md', '_REVIEW.md')),
        ('2 500', ('README.md', 'PRICING.md', 'ORDER_FORM.md', 'SLA.md', '_FACTS.md', '_REVIEW.md')),
        ('5 000', ('PRICING.md', 'ORDER_FORM.md', '_FACTS.md')),
        ('1 200', ('PRICING.md', 'ORDER_FORM.md', '_FACTS.md')),
        ('5 500', ('PRICING.md', 'ORDER_FORM.md', '_FACTS.md')),
        ('4 500', ('PRICING.md', 'ORDER_FORM.md', '_FACTS.md')),
        ('3 500', ('PRICING.md', 'ORDER_FORM.md', '_FACTS.md')),
        ('1 500', ('PRICING.md', 'ORDER_FORM.md', '_FACTS.md')),
    )
    for amount, required in canonical:
        for name in required:
            if not has_amount(text_of(PACK / name), amount):
                errors.append('%s: missing canonical price %s €' % (name, amount))
    errors.extend(check_price_lines())

    for name in ('README.md', 'PRICING.md', 'ORDER_FORM.md', '_FACTS.md', '_REVIEW.md'):
        text = normalize(text_of(PACK / name))
        if not re.search(r'60\s+jours', text, re.I):
            errors.append('%s: missing 60-day Pilot credit' % name)
    for name in ('README.md', 'PRICING.md', 'ORDER_FORM.md', '_FACTS.md'):
        text = normalize(text_of(PACK / name))
        if not re.search(r'90\s+jours', text, re.I):
            errors.append('%s: missing 90-day price validity' % name)
        if not re.search(r'20\s*%', text):
            errors.append('%s: missing 20%% VAT mention' % name)
    for name in ('README.md', 'PRICING.md', 'ORDER_FORM.md', '_FACTS.md', 'CONTRACT.md'):
        if not re.search(r'25\s*000', normalize(text_of(PACK / name))):
            errors.append('%s: missing 25 000 unit threshold' % name)

    stale = ('2 400', '9 900', '19 900', '29 900', '49 900', '12 000')
    for name in sorted(EXPECTED_FILES):
        text = normalize(text_of(PACK / name))
        for amount in stale:
            if amount_re(amount).search(text):
                errors.append('%s: stale price %s €' % (name, amount))
    return errors


def check_counters():
    errors = []
    sys.path.insert(0, str(ROOT))
    from dev.device_registry import summary
    records = json.loads((ROOT / 'docs' / 'DEVICE_EVIDENCE.json').read_text(encoding='utf-8'))
    counts = summary(records)
    readme = normalize(text_of(PACK / 'README.md'))
    expected = ('%d entrées vérifiées : %d sur matériel réel, %d en machine virtuelle '
                'et %d sur émulateur officiel' % (
                    counts['total'], counts['real'], counts['vm'], counts['emulators']))
    if expected not in readme:
        errors.append('README.md: evidence counters are not %d/%d/%d/%d' % (
            counts['total'], counts['real'], counts['vm'], counts['emulators']))
    review = normalize(text_of(PACK / '_REVIEW.md'))
    review_expected = '%d entrées, %d matériel réel, %d VM, %d émulateurs' % (
        counts['total'], counts['real'], counts['vm'], counts['emulators'])
    if review_expected not in review:
        errors.append('_REVIEW.md: evidence counters are not %s' % review_expected)

    contract = text_of(PACK / 'CONTRACT.md')
    articles = [int(value) for value in re.findall(r'^## Article (\d+)\b', contract, re.M)]
    if articles != list(range(1, 26)):
        errors.append('CONTRACT.md: expected 25 numbered articles, found %d' % len(articles))
    if 'Annexe 8 — Projet OEM' not in contract:
        errors.append('CONTRACT.md: missing Annexe 8 — Projet OEM')
    dpa = text_of(PACK / 'DPA.md')
    dpa_articles = [int(value) for value in re.findall(r'^## Article (\d+)\b', dpa, re.M)]
    if dpa_articles != list(range(1, 16)):
        errors.append('DPA.md: expected 15 numbered articles, found %d' % len(dpa_articles))
    for annex in 'ABCD':
        if '## Annexe %s —' % annex not in dpa:
            errors.append('DPA.md: missing Annexe %s' % annex)
    if '25 articles + annexe 8 OEM' not in review:
        errors.append('_REVIEW.md: contract article count is stale')
    if 'annexes A-D' not in review:
        errors.append('_REVIEW.md: DPA annex count is stale')
    if len(PUBLIC) != 9:
        errors.append('internal checker: PUBLIC should contain 9 files')
    for name in ('README.md', 'PRICING.md'):
        if 'Les trois formules' not in text_of(PACK / name):
            errors.append('%s: missing the three-formula offer' % name)
    return errors


def check_mentions():
    errors = []
    # Every public document starts with the same version and the legal-review warning.
    for name in PUBLIC:
        head = text_of(PACK / name)[:1200]
        if VERSION not in head:
            errors.append('%s: missing %s' % (name, VERSION))
        if not WARNING.search(head):
            errors.append('%s: missing legal-review warning' % name)

    required = {
        'README.md': ('CoopConnexion', '824 395 396', '824 395 396 00016',
                      'FR92 824 395 396', 'LE PC PRO', 'CAPE', 'AGPL-3.0',
                      'Apache-2.0', '20 %', 'pas de certification ISO 27001',
                      "pas de test d'intrusion externe complet"),
        'ENTITY.md': ('CoopConnexion', '824 395 396', '824 395 396 00016',
                      'FR92 824 395 396', 'LE PC PRO', 'CAPE', 'Luc MARONI'),
        'ORDER_FORM.md': ('CoopConnexion', '824 395 396', '824 395 396 00016',
                          'FR92 824 395 396', 'TVA de 20 %'),
        'CONTRACT.md': ('CoopConnexion', '824 395 396', '824 395 396 00016',
                        'FR92 824 395 396', 'LE PC PRO', 'CAPE', 'AGPL-3.0',
                        'Apache 2.0', 'droit français', 'Arras'),
        'DPA.md': ('CoopConnexion', '824 395 396', '824 395 396 00016',
                   'FR92 824 395 396', 'LE PC PRO', 'CAPE', 'droit français', 'Arras'),
        'SLA.md': ('CoopConnexion',),
        'SECURITY.md': ('CoopConnexion', 'LE PC PRO', 'AGPL-3.0', 'Apache-2.0',
                        'ISO 27001', 'SOC 2'),
        'CONTINUITY.md': ('CoopConnexion', 'LE PC PRO', 'AGPL-3.0'),
    }
    for name, needles in required.items():
        text = text_of(PACK / name).replace('’', "'")
        for needle in needles:
            if needle.replace('’', "'") not in text:
                errors.append('%s: missing key mention %r' % (name, needle))

    facts = text_of(PACK / '_FACTS.md')
    for needle in ('LPC PRO', '991 455 791', 'entité distincte'):
        if needle not in facts:
            errors.append('_FACTS.md: missing entity warning %r' % needle)
    review = text_of(PACK / '_REVIEW.md')
    for needle in ('LPC PRO', '991 455 791'):
        if needle not in review:
            errors.append('_REVIEW.md: missing entity warning %r' % needle)
    return errors


def check_all():
    return check_files() + check_links() + check_readme_index() + check_prices() + check_counters() + check_mentions()


def main():
    errors = check_all()
    if errors:
        print('Partner pack checks failed:')
        for error in errors:
            print(' -', error)
        return 1
    print('Partner pack OK: %d files, 3 formulas, 25 contract articles, '
          '15 DPA articles + 4 annexes, evidence counters and prices checked.'
          % len(EXPECTED_FILES))
    return 0


if __name__ == '__main__':
    sys.exit(main())
