"""Promises made to hardware partners must survive every rewrite.

Source of truth: docs/partners/partners.json. See docs/partners/COMMITMENTS.md.
"""
import json
import re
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
                    # The tracking suffix differs between GitHub pages and the website (?ref=...).
                    self.assertTrue(p['url'].split('://', 1)[1].removeprefix('www.').split('?')[0] in read(rel),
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


# Wording that says a partner's hardware is not here yet.
_NOT_HERE_YET = re.compile(
    r"pending (?:hardware )?(?:arrival|delivery)|awaiting (?:arrival|delivery)|on (?:its|their) way|in transit"
    r"|\bis sending\b|sending OpenBridge|shipping (?:pending|in progress|dec)|scheduled shipment"
    r"|(?:upon|once|after) (?:the )?[^.|]{0,60}\barriv(?:al|es)\b|delivery is still pending|template \(ready\)"
    r"|en attente (?:d.arriv|de r[ée]ception|de livraison)|en transit|(?<!mise )en route|nous envoie|envoie à OpenBridge"
    r"|(?:à|dès) r[ée]ception d|en cours d.(?:acheminement|exp[ée]dition)|exp[ée]dition (?:pr[ée]vue|en cours|d[ée]c)",
    re.IGNORECASE)

# Shared pages: only the part of the text that names the partner is checked.
_SHARED_PAGES = (
    'README.md', 'README.fr.md', 'site/index.html', 'site/compatibility.html', 'site/js/i18n.js',
    'docs/HARDWARE_TEST_MATRIX.md', 'docs/DEVICE_ROWS.json', 'docs/QUICKSTART.md', 'docs/QUICKSTART.fr.md',
    'docs/HOME_ASSISTANT.md', 'docs/HOME_ASSISTANT.fr.md', 'docs/MQTT.md', 'docs/MQTT.fr.md',
    'docs/KNOWN_LIMITATIONS.md', 'docs/KNOWN_LIMITATIONS.fr.md',
    *(f'docs/partners/{name}{lang}.md' for name in ('README', 'COMMITMENTS', 'CO_MARKETING', 'HARDWARE_PARTNERS')
      for lang in ('', '.fr')),
)


def short_name(partner):
    """'SSK Technology' -> 'SSK': pages use the short brand name too."""
    return partner['name'].split(' ')[0]


def stale_shipment_claims(partner, text, own_page):
    """Passages that still call this partner's hardware pending. On a shared page a passage is a line, a
    sentence or an item between two middle dots, and only those that name the partner count."""
    if own_page:
        passages = text.splitlines()
    else:
        text = re.sub(r'data-i18n="home\.pa\.[a-z]+"', '', text)
        passages = [p for p in re.split(r'\n|\s·\s|(?<=\.)\s', text) if short_name(partner).lower() in p.lower()]
    return [p.strip()[:160] for p in passages if _NOT_HERE_YET.search(p)]


class ReceivedHardware(unittest.TestCase):
    """Once partners.json says "received", no current page may say the hardware is still coming."""

    def received(self):
        return [p for p in PARTNERS if p.get('shipment', {}).get('status') == 'received']

    def test_every_hardware_partner_states_where_the_hardware_is(self):
        for p in PARTNERS:
            if p['id'] in ('activelook', 'esphome'):     # a platform and a protocol: nothing is shipped
                continue
            with self.subTest(partner=p['id']):
                self.assertIn(p.get('shipment', {}).get('status'), ('received', 'shipment_created', 'not_received'))
        self.assertGreaterEqual(len(self.received()), 10)

    def test_received_hardware_is_never_called_pending(self):
        for p in self.received():
            page = p['page']
            banner = f"docs/assets/readme/partner-{p['id']}.svg"
            own = [page, page.replace('.md', '.fr.md'), banner]
            own += [f.relative_to(ROOT).as_posix() for f in sorted((ROOT / 'docs/partners' / p['id']).glob('*.md'))
                    if p['id'] != 'engo']                # ENGO's folder is a design dossier, not a status page
            for rel in own:
                with self.subTest(partner=p['id'], file=rel):
                    self.assertEqual(stale_shipment_claims(p, read(rel), True), [])
            for rel in _SHARED_PAGES:
                with self.subTest(partner=p['id'], file=rel):
                    self.assertEqual(stale_shipment_claims(p, read(rel), False), [])

    def test_guard_catches_the_wordings_that_were_published(self):
        kalea = {'id': 'kalea', 'name': 'Kalea Informatique'}
        for text in ("Kalea Informatique: a 7-port USB hub, hardware on its way",
                     "Kalea Informatique is sending OpenBridge a **7-port USB hub**",
                     "Kalea monitor (<a href='x'>pending arrival</a>)",
                     "Kalea (in transit via a carrier)",
                     "Kalea : un hub USB, matériel en route",
                     "Kalea Informatique nous envoie un **hub USB 7 ports**",
                     "Kalea : hub USB (en attente d'arrivée)", "Kalea : hub USB (en attente d’arrivée)",
                     "Kalea (prêt R&D, expédition en cours)", "Kalea : en attente de réception"):
            self.assertTrue(stale_shipment_claims(kalea, text, False), text)
        for text in ("Kalea 7-port USB hub (on the bench) · RetroGear handhelds (pending arrival)",
                     "Kalea hub received. RetroGear is sending handhelds"):
            self.assertEqual(stale_shipment_claims(kalea, text, False), [], text)

    def test_no_parcel_order_or_ticket_number_is_published(self):
        number = re.compile(r'\b[A-Z]{2}\d{9}[A-Z]{2}\b|\bYT\d{16}\b|\bFR\d{10}\b|#AG-[A-Z]{4,}|[Tt]icket `#\d+')
        pages = {*_SHARED_PAGES, 'docs/partners/partners.json', 'CHANGELOG.md', 'CHANGELOG.fr.md',
                 *(f.relative_to(ROOT).as_posix() for f in (ROOT / 'docs/partners').rglob('*.md')),
                 *(f.relative_to(ROOT).as_posix() for f in (ROOT / 'docs/assets/readme').glob('partner-*.svg'))}
        for rel in sorted(pages):
            with self.subTest(file=rel):
                self.assertEqual(number.findall(read(rel)), [])
        for p in PARTNERS:
            self.assertFalse({'tracking_number', 'order_id', 'support_ticket'} & set(p.get('shipment', {})), p['id'])


if __name__ == '__main__':
    unittest.main()
