"""Render install facts from docs/INSTALL_FACTS.json into the site and both READMEs.

The JSON file is the only source of the Python versions and trained-model values.
The site build replaces tokens in the built HTML and French i18n bundle. The
READMEs contain generated table blocks; run this module with --write after a fact
change, and --check in CI or tests to catch stale blocks.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / 'docs' / 'INSTALL_FACTS.json'
README_PATHS = {'en': ROOT / 'README.md', 'fr': ROOT / 'README.fr.md'}
START = '<!-- install-facts:start -->'
END = '<!-- install-facts:end -->'
TOKEN_RE = re.compile(r'\{\{install\.([a-z_.]+)\}\}')


def _text(value, name):
    if not isinstance(value, str) or not value.strip():
        raise ValueError('INSTALL_FACTS.json: %s must be a non-empty string' % name)
    return value


def _bool(value, name):
    if not isinstance(value, bool):
        raise ValueError('INSTALL_FACTS.json: %s must be a boolean' % name)
    return value


def load():
    facts = json.loads(SOURCE.read_text(encoding='utf-8'))
    python = facts.get('python', {})
    demo = python.get('demo', {})
    full = python.get('full', {})
    model = facts.get('trained_model', {})
    if python.get('simulation') is not None:
        raise ValueError('INSTALL_FACTS.json: python.simulation must be null')
    _text(demo.get('windows_bundle'), 'python.demo.windows_bundle')
    _text(demo.get('linux_macos_minimum'), 'python.demo.linux_macos_minimum')
    _text(demo.get('docker'), 'python.demo.docker')
    _text(full.get('display_version'), 'python.full.display_version')
    _bool(full.get('standard_library_only'), 'python.full.standard_library_only')
    for name in ('simulation', 'demo', 'demo_public_models_only', 'full', 'full_bundled'):
        _bool(model.get(name), 'trained_model.' + name)
    return facts


def _pick(language, english, french):
    return english if language == 'en' else french


def _site_model(model, path, language):
    if path == 'simulation':
        return _pick(language, 'No', 'Non')
    if path == 'demo':
        if model['demo']:
            return _pick(language, 'Yes', 'Oui')
        if model['demo_public_models_only']:
            return _pick(language, 'No — public models only', 'Non — modèles publics uniquement')
        return _pick(language, 'No', 'Non')
    if not model['full']:
        return _pick(language, 'No', 'Non')
    if model['full_bundled']:
        return _pick(language, 'Yes (bundled)', 'Oui (fourni)')
    return _pick(language, 'Yes, if installed (not bundled)', 'Oui, si installé (non fourni)')


def _readme_model(model, path, language):
    if path == 'simulation':
        return '—'
    if path == 'demo':
        if model['demo']:
            return _pick(language, '**Yes**', '**Oui**')
        if model['demo_public_models_only']:
            return _pick(language, '**No** — public models only', '**Non** — modèles publics uniquement')
        return _pick(language, '**No**', '**Non**')
    if not model['full']:
        return _pick(language, '**No**', '**Non**')
    if model['full_bundled']:
        return _pick(language, '**Yes (bundled)**', '**Oui (fourni)**')
    return _pick(language, '**Yes, if installed (not bundled)**', '**Oui, si installé (non fourni)**')


def _site_python(python, path, language):
    if path == 'simulation':
        return _pick(language, 'None', 'Aucun')
    if path == 'demo':
        demo = python['demo']
        if language == 'en':
            return '%s+ (%s included on Windows; %s in Docker)' % (
                demo['linux_macos_minimum'], demo['windows_bundle'], demo['docker'])
        return '%s+ (%s inclus sous Windows ; %s dans Docker)' % (
            demo['linux_macos_minimum'], demo['windows_bundle'], demo['docker'])
    full = python['full']
    suffix = 'standard library only' if language == 'en' else 'bibliothèque standard uniquement'
    return full['display_version'] + (' (' + suffix + ')' if full['standard_library_only'] else '')


def _readme_python(python, path, language):
    if path == 'simulation':
        return '—'
    if path == 'demo':
        demo = python['demo']
        if language == 'en':
            return 'Windows: %s included · Linux/macOS: %s+ · Docker: %s' % (
                demo['windows_bundle'], demo['linux_macos_minimum'], demo['docker'])
        return 'Windows : %s inclus · Linux/macOS : %s+ · Docker : %s' % (
            demo['windows_bundle'], demo['linux_macos_minimum'], demo['docker'])
    full = python['full']
    suffix = 'standard library only' if language == 'en' else 'bibliothèque standard uniquement'
    return full['display_version'] + (' · ' + suffix if full['standard_library_only'] else '')


def site_values(language):
    if language not in ('en', 'fr'):
        raise ValueError('language must be en or fr')
    facts = load()
    python = facts['python']
    model = facts['trained_model']
    return {
        'sim.python': _site_python(python, 'simulation', language),
        'sim.model': _site_model(model, 'simulation', language),
        'demo.python': _site_python(python, 'demo', language),
        'demo.model': _site_model(model, 'demo', language),
        'full.python': _site_python(python, 'full', language),
        'full.model': _site_model(model, 'full', language),
    }


def readme_values(language):
    if language not in ('en', 'fr'):
        raise ValueError('language must be en or fr')
    facts = load()
    python = facts['python']
    model = facts['trained_model']
    return {
        'sim.python': _readme_python(python, 'simulation', language),
        'sim.model': _readme_model(model, 'simulation', language),
        'demo.python': _readme_python(python, 'demo', language),
        'demo.model': _readme_model(model, 'demo', language),
        'full.python': _readme_python(python, 'full', language),
        'full.model': _readme_model(model, 'full', language),
    }


def readme_block(language):
    values = readme_values(language)
    if language == 'en':
        table = '''| Path | Python | OpenBridge trained model |
|---|---|---|
| **Simulation** — [open in your browser](https://toskaman.github.io/openbridge/try.html) · no install, no device, no model | %s | %s |
| **Demo edition** — [one command](#demo-edition-one-command), Windows zip or Docker | %s | %s |
| **Full edition** — [from source](#full-edition-from-source): `git clone`, then `python -m src.server` | %s | %s |''' % (
            values['sim.python'], values['sim.model'], values['demo.python'], values['demo.model'],
            values['full.python'], values['full.model'])
    else:
        table = '''| Parcours | Python | Modèle entraîné OpenBridge |
|---|---|---|
| **Simulation** — [ouvrir dans le navigateur](https://toskaman.github.io/openbridge/try.html) · rien à installer, aucun appareil, aucun modèle | %s | %s |
| **Édition démo** — [une commande](#édition-démo-une-commande), zip Windows ou Docker | %s | %s |
| **Édition complète** — [depuis les sources](#édition-complète-depuis-les-sources) : `git clone`, puis `python -m src.server` | %s | %s |''' % (
            values['sim.python'], values['sim.model'], values['demo.python'], values['demo.model'],
            values['full.python'], values['full.model'])
    return '%s\n\n%s\n\n%s' % (START, table, END)


def _blank_line(text):
    return '\r\n' if '\r\n' in text else '\n'


def _read_text(path):
    return path.read_bytes().decode('utf-8')


def _block_for(path, language):
    text = _read_text(path)
    block = readme_block(language).replace('\n', _blank_line(text))
    start = text.find(START)
    end = text.find(END, start)
    if start < 0 or end < 0:
        raise ValueError('%s: add %s and %s around the install table' % (path, START, END))
    return text, block, start, end + len(END)


def check_readmes():
    stale = []
    for language, path in README_PATHS.items():
        text, block, start, end = _block_for(path, language)
        if text[start:end].replace('\r\n', '\n') != block.replace('\r\n', '\n'):
            stale.append(str(path.relative_to(ROOT)))
    return stale


def write_readmes():
    updated = []
    for language, path in README_PATHS.items():
        text, block, start, end = _block_for(path, language)
        new_text = text[:start] + block + text[end:]
        if new_text != text:
            path.write_bytes(new_text.encode('utf-8'))
            updated.append(str(path.relative_to(ROOT)))
    return updated


def _js_escape(value):
    return value.replace('\\', '\\\\').replace("'", "\\'")


def render_site(text, language, javascript=False):
    values = site_values(language)

    def replace(match):
        key = match.group(1)
        if key not in values:
            raise ValueError('unknown install token: {{install.%s}}' % key)
        value = values[key]
        return _js_escape(value) if javascript else value

    rendered = TOKEN_RE.sub(replace, text)
    if TOKEN_RE.search(rendered):
        raise ValueError('unexpanded install token remains')
    return rendered


def render_site_dir(out):
    out = Path(out)
    for relative, language, javascript in (
            ('index.html', 'en', False),
            ('js/i18n.js', 'fr', True)):
        path = out / relative
        text = _read_text(path)
        rendered = render_site(text, language, javascript=javascript)
        if rendered != text:
            path.write_bytes(rendered.encode('utf-8'))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--check', action='store_true', help='fail if either README block is stale')
    group.add_argument('--write', action='store_true', help='rewrite both README blocks')
    args = parser.parse_args(argv)
    if args.write:
        updated = write_readmes()
        print('README install blocks updated: %s' % (', '.join(updated) if updated else 'none'))
        return 0
    stale = check_readmes()
    if stale:
        print('stale README install blocks: %s' % ', '.join(stale))
        print('Run: python scripts/site/install_facts.py --write')
        return 1
    print('README install blocks are in sync.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
