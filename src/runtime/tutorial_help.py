"""help.tutorial: install and debugging answers built only from OpenBridge's own guides.

The command model may name the skill `help.tutorial` and, at most, one `topic` id from TOPICS. It never
writes help text: this module reads the answer from `docs/tutorials/`, `docs/TROUBLESHOOTING.md` (linked
from the tutorials index) and `docs/INSTALL_FACTS.json`, in the request's language, and checks it before
anyone reads it out.

Deterministic validation (`check`), applied to every answer:
- the topic is one of TOPICS, its guide exists and the section it names is still there;
- the French guide has the same section layout as the English one (sections are matched by position);
- every relative link in the section points to a file that exists;
- every "Python X.Y" in the section is a version listed in INSTALL_FACTS.json;
- facts quoted in the answer come from INSTALL_FACTS.json, never from the model.

A guide that drifts fails these checks: the answer is refused (HelpError) and the tests fail, instead of a
stale step being read to the owner. Read-only: no device, no network, no model call.
"""
import json
import re
import unicodedata
from pathlib import Path

from ._paths import PACKAGE_DIR, source_root

ROOT = source_root() or PACKAGE_DIR / '_bundled'     # a wheel carries these guides under _bundled/docs (setup.py)
DOCS = ROOT / 'docs'
# An installed application ships these guides but not every page they link to; a checkout must have them all.
ALL_DOCS_PRESENT = (DOCS / 'README.md').is_file()
FACTS_PATH = DOCS / 'INSTALL_FACTS.json'
SKILL_ID = 'help.tutorial'
PRIMITIVE_ID = 'help_tutorial'
MAX_STEPS = 12
MAX_SPOKEN = 420


class HelpError(ValueError):
    pass


def _t(guide, section, words, facts=()):
    return {'guide': guide, 'section': section, 'words': words, 'facts': tuple(facts)}


# topic id -> guide (path under docs/, no extension), English section heading ('' = text before the first
# '## ' heading, None = the whole guide), deterministic match words (folded, both languages), facts quoted.
TOPICS = {
    'index': _t('tutorials/README', None,
                ('tutorial', 'tutorials', 'tutoriel', 'tutoriels', 'guides', 'where do i start', 'par ou commencer',
                 'getting started', 'demarrer avec')),
    'companion_install': _t('tutorials/01-install-the-companion', None,
                            ('install the companion', 'installer le companion', 'companion app', 'appli companion',
                             'application companion', 'put the companion', 'mettre le companion', 'companion apk')),
    'adb_enable': _t('tutorials/01-install-the-companion', 'On the phone (once)',
                     ('adb', 'usb debugging', 'debogage usb', 'debug usb', 'developer options', 'options developpeur',
                      'build number', 'numero de build', 'wireless debugging', 'debogage sans fil')),
    'companion_pair': _t('tutorials/01-install-the-companion', 'On the PC',
                         ('pair', 'pairing', 'appairer', 'appairage', 'qr code', 'code qr', 'jumeler', 'associer')),
    'custom_screen': _t('tutorials/02-first-custom-screen', None,
                        ('custom screen', 'ecran personnalise', 'custom controls', 'controles personnalises',
                         'generate from my devices', 'premier ecran')),
    'edit_on_phone': _t('tutorials/03-edit-on-the-phone', None,
                        ('edit the screen', 'change my screen', 'modifier l ecran', 'changer mon ecran',
                         'edit on the phone', 'modifier sur le telephone')),
    'companion_update': _t('tutorials/04-update-the-companion', None,
                           ('update the companion', 'mettre a jour le companion', 'update now', 'mise a jour',
                            'older version', 'ancienne version', 'upgrade')),
    'names_voice': _t('tutorials/05-name-and-talk', None,
                      ('name my devices', 'nommer mes appareils', 'rename', 'renommer', 'talk to', 'parler a',
                       'voice', 'a la voix', 'microphone', 'micro')),
    'crowpanel': _t('tutorials/06-crowpanel-control-panel', None,
                    ('crowpanel', 'elecrow', 'control panel', 'panneau de controle', 'esp idf', 'esp-idf')),
    'heltec': _t('tutorials/07-heltec-wifi-lora-v4', None,
                 ('heltec', 'lora', 'wifi lora', 'wifi lora 32')),
    'first_checks': _t('TROUBLESHOOTING', '',
                       ('doctor', 'diagnose', 'diagnostic', 'first checks', 'premiers controles', 'where to start debugging',
                        'something is wrong', 'quelque chose ne va pas', 'ca ne marche pas', 'it does not work')),
    'port_in_use': _t('TROUBLESHOOTING', "Server won't start: port in use",
                      ('port', 'port in use', 'port deja utilise', 'address in use', 'server won t start',
                       'serveur ne demarre pas', '18765')),
    'python_version': _t('TROUBLESHOOTING', 'Wrong Python version',
                         ('python', 'python version', 'version de python', 'wrong python', 'mauvaise version'),
                         facts=('python',)),
    'offline_demo': _t('TROUBLESHOOTING', 'Offline demo blocked',
                       ('demo', 'offline demo', 'demo hors ligne', 'demo blocked', 'demo bloquee', 'demo_blocked')),
    'local_models': _t('TROUBLESHOOTING', 'Local models unreachable',
                       ('model', 'models', 'modele', 'modeles', 'ollama', 'llama', 'glimmer', 'local model',
                        'modele local', 'trained model', 'modele entraine'),
                       facts=('trained_model',)),
    'connected_ai': _t('TROUBLESHOOTING', 'Connected AI not used',
                       ('connected ai', 'ia connectee', 'api key', 'cle api', 'provider', 'fournisseur', 'pro mode')),
    'adb_issues': _t('TROUBLESHOOTING', 'Android / adb issues',
                     ('adb not found', 'adb introuvable', 'platform tools', 'platform-tools', 'relay unreachable',
                      'pairing code expired', 'code expire', 'watch disconnects', 'montre deconnectee')),
    'companion_messages': _t('TROUBLESHOOTING', 'What the Companion screen says after a press',
                             ('device not reachable', 'not reachable', 'injoignable', 'did not answer', 'n a pas repondu',
                              'not allowed', 'pas autorise', 'message on the companion', 'message du companion',
                              'after a press', 'apres un appui')),
    'companion_build': _t('TROUBLESHOOTING', 'Companion app build',
                          ('build the companion', 'compiler le companion', 'gradle', 'android sdk', 'build_companion')),
    'tuya_key': _t('TROUBLESHOOTING', 'Tuya local key rejected (InvalidKey, Err 904/914)',
                   ('tuya', 'local key', 'cle locale', 'invalidkey', '904', '914')),
}

# A request is a help question only with one of these (folded) markers; an order ("install the app")
# never becomes a tutorial by accident.
QUESTION_MARKERS = ('how do i', 'how do you', 'how to', 'how can i', 'how should i', 'why', 'what does', 'what should',
                    'help', 'tutorial', 'guide', 'step by step', 'troubleshoot', 'debug', 'not working', 'does not work',
                    'doesn t work', 'won t', 'error', 'problem', 'issue', 'stuck',
                    'comment', 'pourquoi', 'aide', 'aide moi', 'tutoriel', 'etape par etape', 'depanner', 'depannage',
                    'deboguer', 'debugger', 'ne marche pas', 'marche pas', 'ne fonctionne pas', 'fonctionne pas',
                    'erreur', 'probleme', 'bloque', 'que faire', 'que dois je',
                    'which version', 'what version', 'quelle version', 'quel port', 'which port')

_LINK = re.compile(r'!?\[([^\]]*)\]\(([^)\s]+)(?:\s+"[^"]*")?\)')
_PY = re.compile(r'\bPython\s+(\d+\.\d+)', re.IGNORECASE)
_BANNER = re.compile(r'^>\s*(\*\*(Fran|English)|🇫🇷|🇬🇧|Version fran)')


def fold(text):
    t = ''.join(c for c in unicodedata.normalize('NFKD', text or '') if not unicodedata.combining(c))
    t = t.lower().replace('’', "'")
    t = re.sub(r'(?<!\d)\.|\.(?!\d)', ' ', t)          # keep "3.14", drop sentence dots
    return ' '.join(re.sub(r'[^a-z0-9_.]+', ' ', t).split())


def _has(words, folded):
    hay = ' ' + folded + ' '
    return any((' ' + fold(w) + ' ') in hay for w in words)


def normalise_topic(topic):
    """A known topic id, or None. Accepts the id the model wrote with spaces or dashes ('adb enable').

    Only the separator changes: 'adb enable' becomes 'adb_enable'. A name that is still not an id stays
    unknown, so the caller's deterministic match decides, never a guess at another topic."""
    if not isinstance(topic, str):
        return None
    if topic in TOPICS:
        return topic
    key = re.sub(r'[\s\-]+', '_', topic.strip().lower())
    key = re.sub(r'[^a-z0-9_]+', '', key).strip('_')
    return key if key in TOPICS else None


def is_help_question(text):
    raw = (text or '').strip()
    return raw.endswith('?') or _has(QUESTION_MARKERS, fold(raw))


def match_topic(text):
    """The one topic whose words the text names most, or None on a tie or no hit (no guessing)."""
    folded = fold(text)
    hay = ' ' + folded + ' '
    scored = sorted(((sum(len(fold(w).split()) for w in spec['words'] if (' ' + fold(w) + ' ') in hay), tid)
                     for tid, spec in TOPICS.items()), reverse=True)
    if scored[0][0] > 0 and scored[0][0] > scored[1][0]:
        return scored[0][1]
    return None


# ---------------------------------------------------------------- facts
def load_facts(path=FACTS_PATH):
    """INSTALL_FACTS.json with the same checks as scripts/site/install_facts.py (the site's renderer)."""
    try:
        facts = json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError) as e:
        raise HelpError('INSTALL_FACTS.json unreadable: %s' % type(e).__name__) from None
    py = facts.get('python') if isinstance(facts, dict) else None
    model = facts.get('trained_model') if isinstance(facts, dict) else None
    if not isinstance(py, dict) or not isinstance(model, dict) or py.get('simulation') is not None:
        raise HelpError('INSTALL_FACTS.json: python / trained_model malformed')
    demo, full = py.get('demo') or {}, py.get('full') or {}
    for name, value in (('python.demo.windows_bundle', demo.get('windows_bundle')),
                        ('python.demo.linux_macos_minimum', demo.get('linux_macos_minimum')),
                        ('python.demo.docker', demo.get('docker'))):
        if not isinstance(value, str) or not re.fullmatch(r'\d+\.\d+', value):
            raise HelpError('INSTALL_FACTS.json: %s must be a version like 3.14' % name)
    dv = full.get('display_version')
    if not isinstance(dv, str) or not re.fullmatch(r'\d+\.\d+\+?', dv):
        raise HelpError('INSTALL_FACTS.json: python.full.display_version must be a version like 3.12+')
    for name in ('simulation', 'demo', 'demo_public_models_only', 'full', 'full_bundled'):
        if not isinstance(model.get(name), bool):
            raise HelpError('INSTALL_FACTS.json: trained_model.%s must be a boolean' % name)
    if not isinstance(full.get('standard_library_only'), bool):
        raise HelpError('INSTALL_FACTS.json: python.full.standard_library_only must be a boolean')
    return facts


def python_versions(facts):
    py = facts['python']
    return {py['demo']['windows_bundle'], py['demo']['linux_macos_minimum'], py['demo']['docker'],
            py['full']['display_version'].rstrip('+')}


def fact_lines(names, facts, lang):
    fr = lang == 'fr'
    out = []
    if 'python' in names:
        py = facts['python']
        out.append(('Python : %s pour l’installation complète%s ; démo : %s (paquet Windows), %s minimum (Linux, macOS), %s (Docker).'
                    if fr else
                    'Python: %s for the full install%s; demo: %s (Windows bundle), %s minimum (Linux, macOS), %s (Docker).')
                   % (py['full']['display_version'],
                      (', bibliothèque standard seule' if fr else ', standard library only')
                      if py['full']['standard_library_only'] else '',
                      py['demo']['windows_bundle'], py['demo']['linux_macos_minimum'], py['demo']['docker']))
    if 'trained_model' in names:
        m = facts['trained_model']
        where = [w for w, on in ((('l’installation complète' if fr else 'full install'), m['full']),
                                 (('la démo' if fr else 'demo'), m['demo']),
                                 (('la simulation' if fr else 'simulation'), m['simulation'])) if on]
        line = ('Modèle entraîné OpenBridge : utilisé par %s' if fr else 'Trained OpenBridge model: used by the %s') \
            % ((' et ' if fr else ' and ').join(where) or ('aucun mode' if fr else 'no mode'))
        line += (' ; fourni avec l’installation.' if fr else '; bundled.') if m['full_bundled'] else \
            (' ; non fourni, à installer à part.' if fr else '; not bundled, install it separately.')
        if m['demo_public_models_only']:
            line += (' La démo utilise uniquement des modèles publics.' if fr else ' The demo uses public models only.')
        out.append(line)
    return out


# ---------------------------------------------------------------- guides
def guide_path(guide, lang):
    return DOCS / ('%s.fr.md' % guide if lang == 'fr' else '%s.md' % guide)


def _headings(lines, level):
    mark = '#' * level + ' '
    out, fence = [], False
    for i, line in enumerate(lines):
        if line.startswith('```'):
            fence = not fence
        elif not fence and line.startswith(mark):
            out.append((i, line[len(mark):].strip()))
    return out


def _section_lines(guide, section, lang):
    """The lines of one section, located by its position among the English '## ' headings."""
    en = guide_path(guide, 'en')
    path = guide_path(guide, lang)
    if not en.is_file() or not path.is_file():
        raise HelpError('guide missing: docs/%s' % path.relative_to(DOCS).as_posix())
    lines = path.read_text(encoding='utf-8').splitlines()
    if section is None:
        return path, lines
    en_heads = _headings(en.read_text(encoding='utf-8').splitlines(), 2)
    heads = _headings(lines, 2)
    if len(en_heads) != len(heads):
        raise HelpError('docs/%s: section layout differs from the English guide' % path.relative_to(DOCS).as_posix())
    if section == '':
        end = heads[0][0] if heads else len(lines)
        return path, lines[:end]
    names = [h for _, h in en_heads]
    if section not in names:
        raise HelpError('docs/%s.md: section %r is gone' % (guide, section))
    idx = names.index(section)
    start = heads[idx][0]
    end = heads[idx + 1][0] if idx + 1 < len(heads) else len(lines)
    return path, lines[start:end]


def _plain(line):
    line = _LINK.sub(lambda m: m.group(1), line)
    line = re.sub(r'<[^>]+>', '', line)
    return line.replace('**', '').replace('`', '').strip()


def _steps(lines):
    """Plain steps: one per list item, paragraph, table row or command; wrapped lines are joined."""
    out, fence, joinable, in_table = [], False, False, False
    for raw in lines:
        line = raw.rstrip()
        if line.startswith('```'):
            fence, joinable = not fence, False
            continue
        if fence:
            code = line.split('  #', 1)[0].strip()
            if code and not code.startswith('#'):
                out.append(code)
            continue
        s = line.strip()
        if not s or _BANNER.match(s) or s.startswith('<') or s.startswith('![') or s.startswith('#'):
            joinable = in_table = False
            continue
        if s.startswith('|'):
            header, in_table, joinable = not in_table, True, False
            if header or set(s.replace('|', '').strip()) <= set('-: '):
                continue
            cells = [_plain(c) for c in s.strip('|').split('|')]
            out.append(' — '.join(c for c in cells if c))
            continue
        in_table = False
        item = re.match(r'^(>\s*|[-*]\s+|\d+\.\s+)', s)
        text = _plain(s[item.end():] if item else s)
        if not text:
            continue
        if joinable and not item:
            out[-1] = out[-1] + ' ' + text
        else:
            out.append(text)
        joinable = True
    return out


def _links(lines, path):
    bad = []
    for line in lines:
        for _, target in _LINK.findall(line):
            if re.match(r'^[a-z][a-z0-9+.\-]*:', target, re.IGNORECASE) or target.startswith('#'):
                continue
            rel = target.split('#', 1)[0]
            if rel and not (path.parent / rel).exists():
                bad.append(target)
    return bad


# ---------------------------------------------------------------- the skill
def check_params(params):
    """Parse-time gate (skills.resolve): only `topic`, and only a known id."""
    if not isinstance(params, dict) or set(params) - {'topic'}:
        raise HelpError('help.tutorial takes only topic')
    topic = params.get('topic')
    if topic is not None and topic not in TOPICS:
        raise HelpError('unknown help topic %r: one of %s' % (topic, ', '.join(TOPICS)))


def check(ans, facts=None):
    """Deterministic validation of a built answer. Returns a list of problems (empty when valid)."""
    errs = []
    if not isinstance(ans, dict) or ans.get('topic') not in TOPICS:
        return ['topic: not a known help topic']
    try:
        facts = facts or load_facts()
    except HelpError as e:
        return [str(e)]
    spec = TOPICS[ans['topic']]
    try:
        path, lines = _section_lines(spec['guide'], spec['section'], ans.get('lang'))
    except HelpError as e:
        return [str(e)]
    if ans.get('source') != path.relative_to(ROOT).as_posix():
        errs.append('source: %r is not the guide of this topic' % ans.get('source'))
    if not ans.get('steps'):
        errs.append('steps: empty section')
    for target in (_links(lines, path) if ALL_DOCS_PRESENT else ()):
        errs.append('link: %s points to a missing file' % target)
    known = python_versions(facts)
    for v in sorted(set(_PY.findall('\n'.join(lines)))):
        if v not in known:
            errs.append('fact: Python %s is not in INSTALL_FACTS.json (%s)' % (v, ', '.join(sorted(known))))
    if ans.get('facts') != fact_lines(spec['facts'], facts, ans.get('lang')):
        errs.append('facts: must be quoted from INSTALL_FACTS.json')
    return errs


def answer(topic=None, lang='en', facts=None):
    """The validated answer for one topic (None = the tutorials index). Raises HelpError when it fails check()."""
    lang = 'fr' if lang == 'fr' else 'en'
    topic = topic or 'index'
    check_params({'topic': topic})
    facts = facts or load_facts()
    spec = TOPICS[topic]
    path, lines = _section_lines(spec['guide'], spec['section'], lang)
    steps = _steps(lines)
    title = next((_plain(re.sub(r'^#+\s+', '', ln)) for ln in lines if ln.startswith('#')), topic)
    if spec['section'] == '':
        title = 'Premiers contrôles' if lang == 'fr' else 'First checks'
    more = max(0, len(steps) - MAX_STEPS)
    fl = fact_lines(spec['facts'], facts, lang)
    spoken = ' '.join(fl + steps[:3])
    if len(spoken) > MAX_SPOKEN:
        spoken = spoken[:MAX_SPOKEN - 1].rsplit(' ', 1)[0] + '…'
    ans = {'topic': topic, 'lang': lang, 'title': title,
           'source': path.relative_to(ROOT).as_posix(),
           'section': spec['section'], 'steps': steps[:MAX_STEPS], 'more_steps': more,
           'facts': fl, 'spoken': spoken,
           'text': '\n'.join([title] + fl + ['- ' + s for s in steps[:MAX_STEPS]]
                             + ([('… %d étapes de plus dans %s' if lang == 'fr' else '… %d more steps in %s')
                                 % (more, path.relative_to(ROOT).as_posix())] if more else []))}
    errs = check(ans, facts)
    if errs:
        raise HelpError('; '.join(errs))
    return ans


def topics_line():
    return ', '.join(TOPICS)
