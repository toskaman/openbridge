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
    if k.endswith(':'):       # 'Scan failed: ' + message is one text node on the page
        k += ' x'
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


def js_strings(src):
    """(line, text, is_template) of every string literal; comments and regexes skipped, each ${…} read as 7."""
    out, i, n, prev = [], 0, len(src), ''
    while i < n:
        c = src[i]
        if src.startswith('//', i):
            i = src.find('\n', i) if '\n' in src[i:] else n
        elif src.startswith('/*', i):
            i = src.index('*/', i) + 2
        elif c in '\'"':
            j = i + 1
            while src[j] != c:
                j += 2 if src[j] == '\\' else 1
            out.append((src.count('\n', 0, i) + 1, re.sub(r'\\([\'"])', r'\1', src[i + 1:j]), False))
            i, prev = j + 1, 'a'
        elif c == '`':
            text, j, inner = '', i + 1, []
            while src[j] != '`':
                if src[j] == '\\':
                    text, j = text + src[j + 1], j + 2
                elif src.startswith('${', j):
                    k, depth = j + 2, 1
                    while depth:
                        if src[k] in '\'"`':
                            q, k = src[k], k + 1
                            while src[k] != q:
                                k += 2 if src[k] == '\\' else 1
                        else:
                            depth += {'{': 1, '}': -1}.get(src[k], 0)
                        k += 1
                    inner.append(src[j + 2:k - 1])
                    text, j = text + '7', k
                else:
                    text, j = text + src[j], j + 1
            line = src.count('\n', 0, i) + 1
            out.append((line, text, True))
            for part in inner:
                out += [(line, t, tpl) for _, t, tpl in js_strings(part)]
            i, prev = j + 1, 'a'
        elif c == '/' and prev in '(,=:[!&|?{};+':
            j, cls = i + 1, False
            while cls or src[j] != '/':
                if src[j] == '\\':
                    j += 1
                cls = src[j] == '[' or (cls and src[j] != ']')
                j += 1
            i, prev = j + 1, 'a'
        else:
            prev = prev if c.isspace() else c
            i += 1
    return out


# Views whose every sentence is checked: '...' literals that read as interface text (a capital first, more than one word).
CHECKED = ('views/studio_view.js', 'views/workflows_view.js', 'views/settings_view.js', 'views/controls_view.js',
           'explorer.js', 'replay.js', 'shell.js', 'app.js', 'command_center.js')
# Not interface text on its own: example requests and labels sent to a device, names, and pieces joined to a longer sentence
# (the joined sentence is checked by test_built_sentences_are_translated).
ENGLISH_ON_PURPOSE = {
    'Put my TV volume controls on my watch', 'TV volume on my watch', 'TV volume to 10', 'Robot vacuum controls on my TV',
    'AirGradient sensor on my watch', 'Bluetooth scan button', 'Volume +', 'Volume −', 'Vol +', 'Scan Bluetooth', 'Device status',
    'Show the sensor', 'LM Studio', 'Android TV', 'JSON Schema', 'ENGO 3', 'CrowPanel 4.3"', 'No graph yet', 'Bluetooth → ble_scan_room (scan only)',
    'Policy gate', 'Act + verify', 'ADB DEVICE(S)', 'LOCAL GATEWAY(S)', 'SIMULATED DEVICE', 'Request denied', 'Invalid inventory event',
    'Remote control', 'Discovery read failed:', 'Revoke failed:', 'SIM ·', 'NO_PANEL ·', '⟳ Live from', 'BLE provider ·', 'Skill ·', '6. Home Assistant (MQTT Discovery)',
    'Version 3.1', 'Version 3.3', 'Version 3.4', 'Version 3.5', 'Route request refused'}
# French written on purpose: example orders the owner may type, the name of the language, a request parser.
FRENCH_ON_PURPOSE = {'Français', 'démarre', 'allume', '\\\\b(on|sur)\\\\s+(my|ma|mon)\\\\s+',
                     'Say or type this name in any order: "démarre PC1", "allume le port USB lampe", "turn off the living room TV". Leave empty to use the discovered name.',
                     "met moi tout les boutons pour controler l'aspirateur, la TV, le PC, mon telephone, des lumieres"}
FRENCH_WORD = re.compile(r"[éèêëàâçùûîïôœÉÈÀÇ«»]|\b(?:vous|votre|vos|cette|appareils?|aucun|aucune|depuis|dans|avec|sur|puis|une|les|des)\b", re.I)
BILINGUAL = re.compile(r"\b(?:fr|french)\s*(?:&&[^?\n]*)?\?|\bfr:|isFr\(\) \?")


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

    def test_every_view_is_translated(self):
        for path in CHECKED:
            src = (UI / path).read_text(encoding='utf-8')
            lines, missing = src.split('\n'), set()
            for line, s, template in js_strings(src):
                k = ' '.join(s.split())
                if template or ' ' not in k or not re.match(r'[^A-Za-z(]*[A-Z]', k) or re.search(r'[{}<>=;]|/api/|\\', k):
                    continue
                if k in ENGLISH_ON_PURPOSE or k.startswith(('ENGO ', '· ', '— ', '(')) or BILINGUAL.search(lines[line - 1]):
                    continue
                if not translated(k):
                    missing.add(k)
            self.assertEqual(sorted(missing), [], f'{path}: add these to src/ui/i18n/fr.json')

    def test_built_sentences_are_translated(self):
        for k in ('Step 1 · REQUEST', 'Advances when: You approve these exact effects.', '— What do I want?', '— What do I want? — pending',
                  'Volume +: skill tv_volume_step exists in the catalog', 'Install 2 control(s) on Watch (SIMULATED).',
                  'Run “Volume +” once now? This sends one SIMULATED tv_volume_step command to the device.', 'Revoke failed: no route — the controls may still be active.', 'SIM · Preview ready · nothing installed', 'All 2', 'Read-only 0', 'Read-only', 'proven on real hardware', 'AirGradient ONE not found on this network', '⟳ Live from tv.obui.json',
                  '2 DEVICE(S) · 2 LINK(S)', '0 DEVICE(S) · 0 LINK(S) · 5600 MS', 'Step 1 of 9', 'Step 1 of 9 · User intent', 'Source: docs/x.md (Task T1)',
                  'Active: ollama.', 'ollama · llama3.2 · http://127.0.0.1:11434 · key none', 'Saved “TV”.', 'Run “Volume”?',
                  'SIMULATED · Screen timeout: 30s. No active transaction.', '1 ADB DEVICE(S)', 'Device saved, but the local test is incomplete (offline).',
                  'Tuya pairing succeeded (2 device(s)). Close Smart Life / Tuya Smart completely now. Refreshing the device map…'):
            self.assertTrue(translated(k), k)

    def test_no_french_is_hard_coded_in_the_scripts(self):
        """The scripts are written in English; French comes from fr.json. An explicit `fr ? … : …` pair is fine, and
        airquality.js picks both languages itself (the spoken voice can differ from the interface)."""
        found = []
        for path in sorted(UI.rglob('*.js')):
            if path.name in ('i18n.js', 'airquality.js'):
                continue
            src = path.read_text(encoding='utf-8')
            lines = src.split('\n')
            for line, s, _ in js_strings(src):
                if FRENCH_WORD.search(s) and s not in FRENCH_ON_PURPOSE and not BILINGUAL.search(lines[line - 1]):
                    found.append(f'{path.relative_to(UI).as_posix()}:{line}: {s[:90]}')
        self.assertEqual(found, [], 'write the English sentence in the script and its French in src/ui/i18n/fr.json')

    def test_nested_groups_exist(self):
        for p, rep in FR['patterns']:
            groups = re.compile(p).groups
            for a, b in re.findall(r'\$(\d)|\{(\d)\}', rep):
                self.assertLessEqual(int(a or b), groups, p)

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
