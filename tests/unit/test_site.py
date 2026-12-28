"""The project website builds from the repository alone, and every page is fully translated."""
import contextlib
import io
import json
import re
import sys
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path
from unittest import mock
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts' / 'site'))
import build_assets  # noqa: E402
import build_brief  # noqa: E402
import build_site  # noqa: E402
import build_social  # noqa: E402
import check_brief  # noqa: E402
import check_social  # noqa: E402
import evidence_facts  # noqa: E402
import install_facts  # noqa: E402

PAGES = ('index.html', 'try.html', 'compatibility.html', 'benchmarks.html', 'integrate.html', 'tuya-local.html')
LOCAL_LINK_TAGS = {'a': 'href', 'link': 'href', 'script': 'src', 'img': 'src'}


class _SitePage(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links = []
        self.anchors = set()

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if values.get('id'):
            self.anchors.add(values['id'])
        if tag == 'a' and values.get('name'):
            self.anchors.add(values['name'])
        if tag in LOCAL_LINK_TAGS and values.get(LOCAL_LINK_TAGS[tag]):
            self.links.append(values[LOCAL_LINK_TAGS[tag]])

    handle_startendtag = handle_starttag


def local_link_errors(out: Path) -> list[str]:
    out = out.resolve()
    pages = {page: _SitePage() for page in sorted(out.rglob('*.html'))}
    for page, parser in pages.items():
        parser.feed(page.read_text(encoding='utf-8'))
        parser.close()
    errors = []
    for page, parser in pages.items():
        for href in parser.links:
            href = href.strip()
            if not href:
                continue
            parts = urlsplit(href)
            if parts.scheme or parts.netloc:
                continue
            path, fragment = unquote(parts.path), unquote(parts.fragment)
            if not path:
                target = page
            elif path.startswith('/'):
                target = (out / path.lstrip('/')).resolve()
            else:
                target = (page.parent / path).resolve()
            try:
                target.relative_to(out)
            except ValueError:
                errors.append(f'{page.relative_to(out)}: local link leaves the site: {href}')
                continue
            if target.is_dir():
                target = target / 'index.html'
            if not target.is_file():
                errors.append(f'{page.relative_to(out)}: broken local link: {href}')
                continue
            if fragment and target.suffix.lower() == '.html':
                target_parser = pages.get(target)
                if target_parser is None:
                    target_parser = _SitePage()
                    target_parser.feed(target.read_text(encoding='utf-8'))
                    target_parser.close()
                if fragment not in target_parser.anchors:
                    errors.append(f'{page.relative_to(out)}: broken anchor: {href}')
    return errors


class SiteBuildTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = build_site.build(Path(cls.tmp.name) / '_site')

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_pages_and_assets_are_present(self):
        for name in PAGES + ('OpenBridge-Partner-Brief.pdf', 'social-preview.png', 'css/site.css', 'js/i18n.js',
                             'js/integrate-core.js', 'data/integrate-kit.json', 'data/openapi-example.json',
                             'assets/readme/demo-poster.jpg', 'assets/hud_studio_overview.png', '.nojekyll'):
            self.assertTrue((self.out / name).is_file(), name)

    def test_built_site_local_links_and_anchors(self):
        errors = local_link_errors(self.out)
        self.assertEqual(errors, [])

    def test_link_checker_reports_broken_local_link_and_anchor(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'index.html').write_text(
                '<a href="missing.html">missing page</a>'
                '<a href="#missing-anchor">missing anchor</a>',
                encoding='utf-8',
            )
            errors = local_link_errors(root)
        self.assertTrue(any('broken local link' in error for error in errors), errors)
        self.assertTrue(any('broken anchor' in error for error in errors), errors)

    def test_compatibility_data_covers_the_whole_registry(self):
        registry = evidence_facts.read_records()
        counts = evidence_facts.load(registry)
        data = json.loads((self.out / 'data' / 'compatibility.json').read_text(encoding='utf-8'))
        self.assertEqual(data['verified_runs'], counts['total'])
        runs = sum(len(d['runs']) for d in data['devices'])
        self.assertEqual(runs, counts['total'])
        self.assertEqual({d['id'] for d in data['devices'] if d['runs']},
                         {r['public_device_id'] for r in registry if r['status'] == 'VERIFIED'})
        emulated = [d for d in data['devices'] if d['level'] == 'emulated']
        self.assertTrue(all(not d['runs'] for d in emulated), 'emulated devices must never carry verified runs')

    def test_benchmark_data_matches_the_committed_results(self):
        data = json.loads((self.out / 'data' / 'benchmarks.json').read_text(encoding='utf-8'))
        routes = {r['route']: r for r in data['agent_planning']['routes']}
        self.assertEqual(set(routes), {'rules', 'llama3b', 'glimmer'})
        for name, r in routes.items():
            raw = json.loads((ROOT / 'docs' / 'benchmark' / ('agent-benchmark-%s.json' % name)).read_text(encoding='utf-8'))
            self.assertEqual(r['correct_pct'], raw['decision_correct_pct'])
            self.assertEqual(r['unsafe_proposed'], raw['unsafe_proposals'])
        self.assertEqual(sum(data['evidence']['by_level'].values()), data['evidence']['verified_runs'])

    def test_asset_build_renders_both_html_sources(self):
        out = Path(self.tmp.name) / 'asset-build'
        with mock.patch.object(build_site, 'build', return_value=out) as site_build, \
             mock.patch.object(build_brief, 'render') as brief, \
             mock.patch.object(build_social, 'render', return_value=out / 'social-preview.png') as social, \
             mock.patch.object(build_assets.shutil, 'copy2') as copy:
            build_assets.build(out)
        site_build.assert_called_once_with(out)
        brief.assert_called_once_with(out, out / 'OpenBridge-Partner-Brief.pdf')
        social.assert_called_once_with(ROOT / 'site' / 'social.html', out / 'social-preview.png',
                                       ROOT / 'docs' / 'assets' / 'readme' / 'social-preview.png')
        copy.assert_called_once_with(out / 'social-preview.png',
                                     out / 'assets' / 'readme' / 'social-preview.png')

    def test_brief_pdf_is_current_and_has_no_old_promise(self):
        check_brief.check(ROOT / 'site' / 'OpenBridge-Partner-Brief.pdf')
        with self.assertRaises(ValueError):
            check_brief.assert_no_old_promises(
                'Interoperability with TVs, watches, phones, routers, robots and PCs from other brands.')
        with self.assertRaises(ValueError):
            check_brief.assert_no_old_promises('Works with any brand.')

    def test_social_preview_is_current(self):
        check_social.check()
        check_social.check(ROOT / 'docs' / 'assets' / 'readme' / 'social-preview.png')

    def test_heltec_note_matches_the_earned_badge(self):
        home = (ROOT / 'site' / 'index.html').read_text(encoding='utf-8')
        french = (ROOT / 'site' / 'js' / 'i18n.js').read_text(encoding='utf-8')
        self.assertNotIn('is sending', home)
        self.assertIn('Verified by OpenBridge badge earned 21 Dec 2026', home)
        self.assertIn('badge Verified by OpenBridge obtenu le 21 déc. 2026', french)
        self.assertNotIn('badge is pending', home)
        self.assertNotIn('badge Verified by OpenBridge reste en attente', french)

    def test_public_evidence_counts_match_the_registry(self):
        counts = evidence_facts.load()
        total, real, vms, emulators = counts['total'], counts['real'], counts['vm'], counts['emulators']
        english = {
            'README.md': (ROOT / 'README.md').read_text(encoding='utf-8'),
            'docs/KNOWN_LIMITATIONS.md': (ROOT / 'docs' / 'KNOWN_LIMITATIONS.md').read_text(encoding='utf-8'),
            'CHANGELOG.md': (ROOT / 'CHANGELOG.md').read_text(encoding='utf-8'),
        }
        french = {
            'README.fr.md': (ROOT / 'README.fr.md').read_text(encoding='utf-8'),
            'docs/KNOWN_LIMITATIONS.fr.md': (ROOT / 'docs' / 'KNOWN_LIMITATIONS.fr.md').read_text(encoding='utf-8'),
            'CHANGELOG.fr.md': (ROOT / 'CHANGELOG.fr.md').read_text(encoding='utf-8'),
        }
        for name, text in english.items():
            self.assertIn('%d verified entries' % total, text, name)
        for name, text in french.items():
            self.assertIn('%d entrées vérifiées' % total, text, name)
        for name, text in list(english.items()) + list(french.items()):
            for stale in ('49/39', '49 verified entries', '39 real hardware', '49 rows',
                          '49 entrées vérifiées', '49 lignes'):
                self.assertNotIn(stale, text, name)

    def test_support_status_is_explicit_and_broad_claims_are_gone(self):
        home = (ROOT / 'site' / 'index.html').read_text(encoding='utf-8')
        french = (ROOT / 'site' / 'js' / 'i18n.js').read_text(encoding='utf-8')
        self.assertIn('id="status"', home)
        self.assertIn('class="status-table"', home)
        self.assertIn('<caption class="sr"', home)
        self.assertIn('home.status.today.list', home)
        self.assertIn('home.status.test.list', home)
        self.assertIn('home.status.not.list', home)
        today = re.search(r'data-i18n="home.status.today.list">([^<]+)<', home).group(1)
        for family in ('Android TV', 'Wear OS', 'Android phones', 'Windows PCs',
                       'Tuya', 'Freebox Delta', 'ENGO 3'):
            self.assertIn(family, today)
        self.assertNotIn('CrowPanel', today)
        self.assertIn('Home Assistant: demo only, no hardware run', home)
        for key in ('home.status.today', 'home.status.test', 'home.status.not',
                    'home.status.today.list', 'home.status.test.list', 'home.status.not.list',
                    'home.status.caption'):
            self.assertIn("'%s'" % key, french)
        corpus = '\n'.join((ROOT / 'site' / name).read_text(encoding='utf-8')
                           for name in PAGES + ('brief.html', 'social.html')) + '\n' + french
        for phrase in ('from other brands', 'any brand', 'every brand', 'all brands', 'all robots',
                       'with everything else', 'robots and PCs',
                       'verified on the real device', 'across your devices',
                       'toutes les marques', 'toutes vos marques', 'avec tout le reste'):
            self.assertNotIn(phrase.lower(), corpus.lower())
        counts = evidence_facts.load()
        real, vms, emulators, total = counts['real'], counts['vm'], counts['emulators'], counts['total']
        self.assertIn('{{evidence.real}} runs on real hardware in the registry', home)
        self.assertIn('VMs and emulators: {{evidence.vm}} + {{evidence.emulators}} runs', home)
        self.assertIn('verified entries: {{evidence.real}} real hardware, {{evidence.vm}} VM, {{evidence.emulators}} emulators', home)
        self.assertIn('<b>{{evidence.total}}</b>', home)
        self.assertIn("'home.status.today.ev': '{{evidence.real}} exécutions sur matériel réel au registre'", french)
        self.assertIn("'home.status.test.ev': 'Home Assistant : démo uniquement, aucune exécution matérielle · VM et émulateurs : {{evidence.vm}} + {{evidence.emulators}} exécutions'", french)
        self.assertIn("'home.f2': 'entrées vérifiées : {{evidence.real}} sur matériel réel, {{evidence.vm}} VM, {{evidence.emulators}} émulateurs'", french)
        built = (self.out / 'index.html').read_text(encoding='utf-8')
        built_fr = (self.out / 'js' / 'i18n.js').read_text(encoding='utf-8')
        brief_source = (ROOT / 'site' / 'brief.html').read_text(encoding='utf-8')
        self.assertIn('{{evidence.total}} verified entries', brief_source)
        self.assertIn('<b>{{evidence.real}}</b>', brief_source)
        self.assertIn('{{evidence.vm}} VMs, {{evidence.emulators}} emulators', brief_source)
        brief = (self.out / 'brief.html').read_text(encoding='utf-8')
        for text in (built, built_fr, brief):
            self.assertNotIn('{{evidence.', text)
        self.assertIn('%d runs on real hardware in the registry' % real, built)
        self.assertIn('VMs and emulators: %d + %d runs' % (vms, emulators), built)
        self.assertIn('verified entries: %d real hardware, %d VM, %d emulators' % (real, vms, emulators), built)
        self.assertIn('<b>%d</b>' % total, built)
        self.assertIn('%d exécutions sur matériel réel au registre' % real, built_fr)
        self.assertIn('VM et émulateurs : %d + %d exécutions' % (vms, emulators), built_fr)
        self.assertIn('%d verified entries' % total, brief)
        self.assertIn('<b>%d</b>' % real, brief)
        self.assertIn('%d VMs, %d emulators' % (vms, emulators), brief)
        png = (ROOT / 'site' / 'social-preview.png').read_bytes()
        self.assertEqual(png[:8], b'\x89PNG\r\n\x1a\n')
        self.assertEqual(int.from_bytes(png[16:20], 'big'), 1280)
        self.assertEqual(int.from_bytes(png[20:24], 'big'), 640)

    def test_install_facts_are_shared_by_the_site_and_both_readmes(self):
        facts = install_facts.load()
        self.assertEqual(facts['python']['demo']['linux_macos_minimum'], '3.12')
        self.assertEqual(facts['python']['full']['display_version'], '3.12+')
        self.assertFalse(facts['trained_model']['demo'])
        self.assertTrue(facts['trained_model']['full'])
        self.assertFalse(facts['trained_model']['full_bundled'])

        site_en = install_facts.site_values('en')
        site_fr = install_facts.site_values('fr')
        self.assertEqual(site_en, {
            'sim.python': 'None', 'sim.model': 'No',
            'demo.python': '3.12+ (3.14 included on Windows; 3.14 in Docker)',
            'demo.model': 'No — public models only',
            'full.python': '3.12+ (standard library only)',
            'full.model': 'Yes, if installed (not bundled)',
        })
        self.assertEqual(site_fr, {
            'sim.python': 'Aucun', 'sim.model': 'Non',
            'demo.python': '3.12+ (3.14 inclus sous Windows ; 3.14 dans Docker)',
            'demo.model': 'Non — modèles publics uniquement',
            'full.python': '3.12+ (bibliothèque standard uniquement)',
            'full.model': 'Oui, si installé (non fourni)',
        })
        html = (self.out / 'index.html').read_text(encoding='utf-8')
        french = (self.out / 'js' / 'i18n.js').read_text(encoding='utf-8')
        self.assertNotIn('{{install.', html)
        self.assertNotIn('{{install.', french)
        for value in site_en.values():
            self.assertIn(value, html)
        for value in site_fr.values():
            self.assertIn(value, french)
        for language, path in install_facts.README_PATHS.items():
            self.assertIn(install_facts.readme_block(language), path.read_text(encoding='utf-8'))
        self.assertEqual(install_facts.check_readmes(), [])

    def test_install_facts_drive_both_renderers(self):
        facts = install_facts.load()
        facts['python']['demo']['windows_bundle'] = '9.9'
        facts['python']['demo']['linux_macos_minimum'] = '9.8'
        facts['python']['demo']['docker'] = '9.7'
        facts['python']['full']['display_version'] = '9.6'
        facts['trained_model']['demo'] = True
        facts['trained_model']['full_bundled'] = True
        with mock.patch.object(install_facts, 'load', return_value=facts):
            self.assertEqual(install_facts.site_values('en')['demo.python'],
                             '9.8+ (9.9 included on Windows; 9.7 in Docker)')
            self.assertEqual(install_facts.site_values('en')['full.model'], 'Yes (bundled)')
            readme = install_facts.readme_block('en')
            self.assertIn('Windows: 9.9 included · Linux/macOS: 9.8+ · Docker: 9.7', readme)
            self.assertIn('**Yes (bundled)**', readme)
            self.assertIn('9.6', readme)
            self.assertIn('9.8+ (9.9 included on Windows; 9.7 in Docker)',
                          install_facts.render_site('{{install.demo.python}}', 'en'))
            self.assertEqual(len(install_facts.check_readmes()), 2)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(install_facts.main(['--check']), 1)

    def test_install_facts_source_tokens_are_still_present(self):
        for token in ('sim.python', 'sim.model', 'demo.python', 'demo.model', 'full.python', 'full.model'):
            self.assertIn('{{install.%s}}' % token, (ROOT / 'site' / 'index.html').read_text(encoding='utf-8'))
            self.assertIn('{{install.%s}}' % token, (ROOT / 'site' / 'js' / 'i18n.js').read_text(encoding='utf-8'))

    def test_tuya_local_page_has_title_meta_and_source_links(self):
        page = (ROOT / 'site' / 'tuya-local.html').read_text(encoding='utf-8')
        self.assertIn('<title data-i18n="tuya.title">', page)
        self.assertIn('name="description"', page)
        self.assertIn('data-i18n-attr="content:tuya.meta"', page)
        self.assertIn('id="profile"', page)
        self.assertIn('id="dump"', page)
        self.assertEqual(len(re.findall(r'data-i18n="tuya\.dp\.\d+\.note"', page)), 12)
        self.assertEqual(len(re.findall(r'data-i18n="tuya\.cmd\.[^.]+\.note"', page)), 12)
        self.assertIn('src/adapters/tuya_local.py', page)
        self.assertIn('tests/fabric/test_tuya_local.py', page)

    def test_tuya_local_page_matches_adapter(self):
        from src.adapters import tuya_local as t
        import html as html_lib
        page = (ROOT / 'site' / 'tuya-local.html').read_text(encoding='utf-8')
        rows = []
        for raw in re.findall(r'<tr>(.*?)</tr>', page, re.S):
            cells = re.findall(r'<td[^>]*>(.*?)</td>', raw, re.S)
            if cells:
                rows.append(cells)

        def text(cell):
            return html_lib.unescape(re.sub(r'<[^>]+>', '', cell)).strip()

        def codes(cell):
            return [text(item) for item in re.findall(r'<code>(.*?)</code>', cell, re.S)]

        for dp, name in t.READ_DPS.items():
            row = next((r for r in rows if text(r[0]) == str(dp) and text(r[1]) == name), None)
            self.assertIsNotNone(row, 'site: missing DP %s / %s' % (dp, name))
            self.assertEqual(text(row[2]), t.UNITS.get(name, '—'), 'site: wrong unit for %s' % name)
        for setting, (dp, values) in t.WRITABLE.items():
            row = next((r for r in rows if text(r[0]) == setting and text(r[1]) == str(dp)), None)
            self.assertIsNotNone(row, 'site: missing reversible setting %s' % setting)
            self.assertEqual(set(codes(row[2])), set(values), 'site: wrong values for %s' % setting)
        for command, (dp, values) in t.COMMANDS.items():
            row = next((r for r in rows if text(r[0]) == command and text(r[1]) == str(dp)), None)
            self.assertIsNotNone(row, 'site: missing command %s' % command)
            rendered = {'true' if value is True else 'false' if value is False else str(value)
                        for value in values}
            self.assertEqual(set(codes(row[2])), rendered, 'site: wrong values for %s' % command)
        self.assertIn('python -m dev.tuya_link --config', page)

    def test_every_page_string_has_a_french_translation(self):
        french = set(re.findall(r"'([a-z0-9_]+(?:\.[a-z0-9_]+)+)':", (ROOT / 'site' / 'js' / 'i18n.js').read_text(encoding='utf-8')))
        for page in PAGES:
            html = (ROOT / 'site' / page).read_text(encoding='utf-8')
            keys = set(re.findall(r'data-i18n="([^"]+)"', html))
            for attrs in re.findall(r'data-i18n-attr="([^"]+)"', html):
                keys |= {pair.split(':')[1].strip() for pair in attrs.split(';')}
            missing = sorted(keys - french)
            self.assertEqual(missing, [], '%s: untranslated keys %s' % (page, missing))

    def test_simulation_form_styles_are_scoped(self):
        site_css = (ROOT / 'site' / 'css' / 'site.css').read_text(encoding='utf-8')
        try_css = (ROOT / 'site' / 'css' / 'try.css').read_text(encoding='utf-8')
        self.assertIn('.ask{display:grid;grid-template-columns:1fr 1fr;gap:64px}', site_css)
        self.assertNotIn('.ask{display:flex;gap:8px}', site_css)
        self.assertIn('.tp .ask{display:flex;gap:8px}', try_css)

    def test_localized_engo_case_study_and_compact_nav(self):
        home = (ROOT / 'site' / 'index.html').read_text(encoding='utf-8')
        french = (ROOT / 'site' / 'js' / 'i18n.js').read_text(encoding='utf-8')
        self.assertIn('data-i18n-attr="href:home.case.link.href"', home)
        self.assertIn("'home.case.link.href': 'https://github.com/toskaman/openbridge/blob/main/docs/partners/ENGO.fr.md'", french)
        self.assertTrue((ROOT / 'docs' / 'partners' / 'ENGO.fr.md').is_file())
        self.assertIn("'nav.cta_short': 'Partenaire'", french)
        for page in PAGES:
            html = (ROOT / 'site' / page).read_text(encoding='utf-8')
            self.assertIn('class="cta-long" data-i18n="nav.cta"', html, page)
            self.assertIn('class="cta-short" data-i18n="nav.cta_short"', html, page)

    def test_every_page_links_its_home_screen_icon_and_manifest(self):
        data = json.loads((ROOT / 'site' / 'manifest.webmanifest').read_text(encoding='utf-8'))
        self.assertEqual(data['theme_color'], '#070b1a')
        self.assertEqual(data['start_url'], './')
        for icon in data['icons']:
            self.assertTrue((ROOT / 'docs' / icon['src']).is_file(), icon['src'])
        self.assertTrue((ROOT / 'docs' / 'assets' / 'brand' / 'mark-180.png').is_file())
        for page in PAGES:
            html = (ROOT / 'site' / page).read_text(encoding='utf-8')
            self.assertIn('<link rel="apple-touch-icon" href="assets/brand/mark-180.png">', html, page)
            self.assertIn('<link rel="manifest" href="manifest.webmanifest">', html, page)


if __name__ == '__main__':
    unittest.main()
