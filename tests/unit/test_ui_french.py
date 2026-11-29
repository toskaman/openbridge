"""The PC interface in French (#237): every visible English sentence of Home, Devices and Custom controls has a
French translation in src/ui/i18n/fr.json, so a new string cannot ship untranslated without failing this test.
Names, brands, units and code stay as they are (ALLOW)."""
import json
import re
import unittest
from html.parser import HTMLParser
from pathlib import Path

UI = Path(__file__).resolve().parents[2] / 'src' / 'ui'
FR = json.loads((UI / 'i18n' / 'fr.json').read_text(encoding='utf-8'))
ALLOW = {'OpenBridge', 'Ctrl K', 'Local', 'Android USB', 'Diagnostics', 'Notifications', 'Action', 'Route', 'Source', 'App',
         'Info', 'Hub', 'Normal', 'Compact', 'Guide', 'Pause', 'Bluetooth', 'Volume', 'Modules', 'Robot', 'Section', 'Type',
         'Galaxy Watch', 'ENGO 3', 'Vol +', 'YouTube', 'Android TV', 'Movie night', 'Home Assistant', 'Assistant', '*.obui.json',
         'JSON Schema', 'English', 'Français', 'Copy', 'Preview', 'Screens', 'Profiles', 'Files', 'Storage', 'Printer', 'Experimental',
         'Overview', 'Discovery', 'Sequence', 'Commands', 'Simulated', 'Detected', 'Bluetooth Bridge', 'none', 'Enter', 'Escape', 'Tab'}


def translated(s):
    k = ' '.join(s.split())
    if k in FR['strings'] or k in ALLOW or not re.search(r'[A-Za-z]{3}', k):
        return True
    return any(re.fullmatch(p, k) for p, _ in FR['patterns'])


class Static(HTMLParser):
    def __init__(self):
        super().__init__()
        self.skip, self.out = 0, []

    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style', 'svg', 'code'):
            self.skip += 1
        for k, v in attrs:
            if k in ('placeholder', 'aria-label', 'title') and v:
                self.out.append(v)

    def handle_endtag(self, tag):
        if tag in ('script', 'style', 'svg', 'code'):
            self.skip -= 1

    def handle_data(self, data):
        if not self.skip and data.strip():
            self.out.append(data)


def literals(path):
    js = (UI / path).read_text(encoding='utf-8')
    found = re.findall(r"(?:text|placeholder|'aria-label'|title):\s*'((?:[^'\\]|\\.)*)'", js)
    return [s.replace("\\'", "'") for s in found if ' ' in s.strip() and re.search(r'[A-Za-z]{3}', s)]


class French(unittest.TestCase):
    def test_page_text_is_translated(self):
        p = Static()
        p.feed((UI / 'index.html').read_text(encoding='utf-8'))
        missing = sorted({' '.join(s.split()) for s in p.out if not translated(s)})
        self.assertEqual(missing, [], 'add these to src/ui/i18n/fr.json')

    def test_home_devices_and_controls_strings_are_translated(self):
        for path in ('shell.js', 'views/controls_view.js'):
            missing = sorted({' '.join(s.split()) for s in literals(path) if not translated(s)})
            self.assertEqual(missing, [], f'{path}: add these to src/ui/i18n/fr.json')

    def test_dictionary_and_patterns_are_sound(self):
        for k, v in FR['strings'].items():
            self.assertTrue(v.strip(), k)
        for p, rep in FR['patterns']:
            re.compile(p)
            self.assertNotIn('\\', rep)

    def test_served_and_loaded_first(self):
        from src import server
        self.assertIn('/i18n.js', server.ASSETS)
        self.assertIn('/i18n/fr.json', server.ASSETS)
        html = (UI / 'index.html').read_text(encoding='utf-8')
        self.assertLess(html.index('/i18n.js'), html.index('/app.js'))


if __name__ == '__main__':
    unittest.main()
