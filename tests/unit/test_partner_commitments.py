"""Promises made to hardware partners must survive every rewrite.

Source of truth: docs/partners/partners.json. See docs/partners/COMMITMENTS.md.
"""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PARTNERS = json.loads((ROOT / 'docs' / 'partners' / 'partners.json').read_text(encoding='utf8'))['partners']


def read(rel):
    return (ROOT / rel).read_text(encoding='utf8')


class PartnerCommitments(unittest.TestCase):
    def test_partner_pages_exist(self):
        for p in PARTNERS:
            self.assertTrue((ROOT / p['page']).is_file(), p['page'])

    def test_partner_credited_with_link(self):
        for p in PARTNERS:
            for rel in p.get('credit_required_in', []):
                with self.subTest(partner=p['id'], file=rel):
                    self.assertTrue(p['url'].split('://', 1)[1].removeprefix('www.') in read(rel),
                                  f"{p['name']} credit (link to {p['url']}) missing from {rel}")

    def test_product_links_kept(self):
        for p in PARTNERS:
            urls = [x['url'] for x in p['products'] if x.get('url')]
            for rel in p.get('product_link_required_in', []):
                text = read(rel)
                for url in urls:
                    with self.subTest(partner=p['id'], file=rel, url=url):
                        self.assertTrue(url in text, f"{p['name']} product link missing from {rel}")

    def test_promised_deliverables_exist(self):
        for p in PARTNERS:
            for d in p.get('deliverables', []):
                with self.subTest(partner=p['id'], deliverable=d['id']):
                    self.assertTrue((ROOT / d['file']).is_file(), d['file'])

    # A deliverable marked done/delivered/ready must not still carry a template
    # banner: file existence alone once let planned reports pass CI as finished
    # (DAY_14 template, DAY_30 "pending hardware delivery" on a production host).
    # Matching is deliberately loose (bold or not, spacing, case): an adversarial
    # review probed 11 banner spellings, 8 of which slipped an exact-match guard.
    _TEMPLATE_BANNERS = ('this is the template', 'this is a template', 'pending hardware delivery',
                         'nothing run yet', 'todo template', 'report template', 'lorem ipsum',
                         'en attente de livraison', 'ceci est un modèle', 'ceci est le modèle')
    _BANNER_RE = None  # compiled lazily in _delivered_banner_violations
    _BANNER_FR_RE = None
    _CLAIMED_RE = None

    @classmethod
    def _delivered_banner_violations(cls, partners):
        import re

        if cls._BANNER_RE is None:
            cls._BANNER_RE = re.compile(
                r'(?m)^\s*>?\s*(?:\*\*|__)?\s*status\s*(?:\*\*|__)?\s*[:\-—–]?\s*(?:\*\*|__)?\s*planned',
                re.IGNORECASE)
            cls._BANNER_FR_RE = re.compile(
                r'(?m)^\s*>?\s*(?:\*\*|__)?\s*statut\s*(?:\*\*|__)?\s*[:\-—–]?\s*(?:\*\*|__)?\s*(prévu|planifié)',
                re.IGNORECASE)
            cls._CLAIMED_RE = re.compile(r'\b(done|delivered|ready|completed|finished)\b', re.IGNORECASE)
        violations = []
        for p in partners:
            for d in p.get('deliverables', []):
                if not cls._CLAIMED_RE.search(str(d.get('status', ''))):
                    continue
                text = read(d['file'])
                if cls._BANNER_RE.search(text):
                    violations.append(f"{d['file']} marked {d['status']!r} still carries a 'Status: planned' banner")
                if cls._BANNER_FR_RE.search(text):
                    violations.append(f"{d['file']} marked {d['status']!r} still carries a 'Statut : prévu' banner")
                # Normalise before marker matching: strip markdown emphasis and
                # unify '-'/'_' separators so '**template**' and
                # 'pending-hardware-delivery' cannot slip through.
                flat = ' '.join(text.lower().translate({ord(c): ' ' for c in '*_`~'}).replace('-', ' ').split())
                for marker in cls._TEMPLATE_BANNERS:
                    if marker in flat:
                        violations.append(f"{d['file']} marked {d['status']!r} still says {marker!r}")
        return violations

    def test_delivered_deliverables_carry_no_template_banner(self):
        for violation in self._delivered_banner_violations(PARTNERS):
            with self.subTest(violation=violation):
                self.fail(violation)

    def test_template_banner_guard_catches_banner_variants(self):
        # Adversarial spellings probed during review: bold/no-bold, spacing, case,
        # 'done ✅' statuses — every one must be flagged when claimed finished.
        import tempfile

        variants = [
            ('Status: planned\n', 'done'),
            ('**Status:** planned\n', 'done ✅'),
            ('**Status : planned**\n', 'delivered (2026-12-21)'),
            ('__Status: planned__\n', 'ready'),
            ('This is a template.\n', 'done'),
            ('**Status**: planned\n', 'done ✅'),
            ('Status — planned\n', '**done**'),
            ('This is a **template**.\n', '✓ done'),
            ('pending-hardware-delivery\n', '(done) 2026-12-21'),
            ('TODO template report\n', '✅ done'),
            ('Nothing run yet.\n', 'delivered'),
            ('Statut : prévu\n', 'done'),
            ('Ceci est un modèle.\n', '✓ done'),
            ('En attente de livraison du matériel.\n', '(done) 2026-12-21'),
        ]
        for content, status in variants:
            with tempfile.NamedTemporaryFile(
                    'w', suffix='.md', delete=False, dir=ROOT / 'docs' / 'partners' / 'chinapc',
                    encoding='utf8') as tmp:
                tmp.write('# Report\n' + content)
            try:
                rel = tmp.name.replace('\\', '/').split('OpenBridge/')[-1]
                fake = [{'id': 'audit-synthetic', 'deliverables': [
                    {'id': 'fake-variant', 'file': rel, 'status': status}]}]
                violations = self._delivered_banner_violations(fake)
                self.assertTrue(violations, (content.strip(), status))
            finally:
                Path(tmp.name).unlink(missing_ok=True)

    def test_template_banner_guard_catches_a_finished_template(self):
        # Synthetic claim: a template file marked 'done' must be flagged. The real
        # DAY_14 template was rewritten 2026-12-21, so the fixture is a temp file
        # carrying the exact old banner shapes.
        import tempfile

        content = ('# Report\n\n> **Status: planned / pending hardware delivery.** '
                   'This is the template. Nothing run yet.\n')
        with tempfile.NamedTemporaryFile(
                'w', suffix='.md', delete=False, dir=ROOT / 'docs' / 'partners' / 'chinapc',
                encoding='utf8') as tmp:
            tmp.write(content)
        try:
            rel = tmp.name.replace('\\', '/').split('OpenBridge/')[-1]
            fake = [{'id': 'audit-synthetic', 'deliverables': [
                {'id': 'fake-template', 'file': rel, 'status': 'done'}]}]
            violations = self._delivered_banner_violations(fake)
            self.assertTrue(violations, 'guard missed a template banner marked done')
            self.assertTrue(any('Status: planned' in v for v in violations), violations)
        finally:
            Path(tmp.name).unlink(missing_ok=True)

    def test_media_permission_recorded_on_partner_page(self):
        for p in PARTNERS:
            if p.get('media_permission', {}).get('granted'):
                self.assertTrue('Media authorization' in read(p['page']), p['page'])

    def test_readme_partner_section_lists_every_partner(self):
        readme = read('README.md')
        self.assertTrue('<!-- partners:start' in readme and '<!-- partners:end -->' in readme,
                        'README partner strip markers (<!-- partners:start ... --> / <!-- partners:end -->) are missing')
        section = readme.split('<!-- partners:start', 1)[1].split('<!-- partners:end -->', 1)[0]
        for p in PARTNERS:
            self.assertTrue(p['name'] in section, f"{p['name']} missing from the README partner strip")

    def test_partner_names_logged_for_ci(self):
        # Emit explicit partner company & product names so they always appear in GitHub CI / test logs.
        names = [p['name'] for p in PARTNERS]
        self.assertTrue(all(isinstance(n, str) and n.strip() for n in names))
        for p in PARTNERS:
            products = ', '.join(x['name'] for x in p.get('products', []))
            print(f"[partner-ci] {p['name']} ({p['url']}) -> {products}", flush=True)
        wf = read('.github/workflows/verify.yml')
        self.assertIn('partners.json', wf)
        self.assertIn('test_partner_commitments', wf)


if __name__ == '__main__':
    unittest.main()
