"""Device profiles: what "Generate from my devices" proposes for each kind of device, as JSON files.

A profile says which devices it fits (category, and optionally a model or manufacturer pattern) and lists controls
in the same shape as a custom UI file control (label, action, options, type, icon, color, size, off, slide, min,
max, step). Built-in profiles ship in src/runtime/device_profiles/; your own go in the "device-profiles" folder next
to the custom UI folder (or OPENBRIDGE_DEVICE_PROFILES_DIR). The most specific matching profile wins: model match >
manufacturer match > category only; a user profile beats a built-in one at the same level. Nothing here can grant
anything: every proposed control is still checked against the catalog and needs a ready route on that device.

    {"openbridge_device": 1, "name": "Android TV", "match": {"category": ["tv"]},
     "controls": [{"label": "Screen", "action": "tv_wake", "type": "switch", "off": {"action": "tv_sleep"}, ...}]}
"""
import json
import os
import re
from pathlib import Path

from ._paths import resolve_data

FORMAT = 1
SUFFIX = '.obdev.json'
BUILTIN_DIR = Path(__file__).resolve().parent / 'device_profiles'
SCHEMA_PATH = resolve_data('docs/schemas/openbridge-device.schema.json', Path(__file__).resolve().parents[2])
MAX_FILES, MAX_BYTES, MAX_CONTROLS = 200, 64 * 1024, 24
CATEGORIES = ('tv', 'phone', 'tablet', 'android', 'watch', 'vacuum', 'computer', 'light', 'plug', 'fan', 'media_player',
              'thermostat', 'cover', 'lock', 'robot', 'appliance', 'media', 'router', 'glasses', 'iot')


class ProfileFileError(ValueError):
    pass


def user_dir(server=None):
    env = os.environ.get('OPENBRIDGE_DEVICE_PROFILES_DIR')
    if env:
        return Path(env)
    if server is not None:
        from ..runtime import custom_ui
        return Path(custom_ui.ui_dir(server)).parent / 'device-profiles'
    return None


def check(doc, where='profile'):
    """Validate one profile document; returns it normalised. Raises ProfileFileError with a readable reason."""
    from ..runtime import custom_ui as UI
    if not isinstance(doc, dict) or doc.get('openbridge_device') != FORMAT:
        raise ProfileFileError(f'{where}: "openbridge_device": {FORMAT} is required')
    extra = set(doc) - {'$schema', 'openbridge_device', 'name', 'description', 'match', 'controls'}
    if extra:
        raise ProfileFileError(f'{where}: unknown field "{sorted(extra)[0]}"')
    name = doc.get('name')
    if not isinstance(name, str) or not 0 < len(name.strip()) <= 60:
        raise ProfileFileError(f'{where}: name is 1-60 characters')
    m = doc.get('match')
    if not isinstance(m, dict) or set(m) - {'category', 'model', 'manufacturer'}:
        raise ProfileFileError(f'{where}: match is {{category, model?, manufacturer?}}')
    cats = m.get('category')
    if not isinstance(cats, list) or not cats or any(c not in CATEGORIES for c in cats):
        raise ProfileFileError(f'{where}: match.category is a list of {", ".join(CATEGORIES)}')
    for k in ('model', 'manufacturer'):
        if m.get(k) is not None:
            if not isinstance(m[k], str) or len(m[k]) > 120:
                raise ProfileFileError(f'{where}: match.{k} is a pattern (text)')
            try:
                re.compile(m[k], re.I)
            except re.error as e:
                raise ProfileFileError(f'{where}: match.{k} is not a valid pattern ({e})') from None
    controls = doc.get('controls')
    if not isinstance(controls, list) or not 0 < len(controls) <= MAX_CONTROLS:
        raise ProfileFileError(f'{where}: 1-{MAX_CONTROLS} controls')
    buttons = []
    for i, c in enumerate(controls):
        try:
            buttons.append(UI._control(c, f'{where} control {i + 1}'))
        except UI.UIError as e:
            raise ProfileFileError(str(e)) from None
    return {'name': name.strip(), 'match': {k: v for k, v in m.items() if v is not None}, 'buttons': buttons,
            'description': str(doc.get('description') or '')[:200]}


def _read(path, where):
    if path.stat().st_size > MAX_BYTES:
        raise ProfileFileError(f'{where}: larger than {MAX_BYTES // 1024} KB')
    try:
        doc = json.loads(path.read_text(encoding='utf-8'))
    except ValueError as e:
        raise ProfileFileError(f'{where}: not valid JSON ({e.msg}, line {e.lineno})') from None
    return check(doc, where)


def load(server=None):
    """[(profile, source)] built-in first, then the user's; files with an error are skipped and listed separately."""
    out, errors = [], []
    folders = [('builtin', BUILTIN_DIR)]
    ud = user_dir(server)
    if ud is not None and ud.is_dir():
        folders.append(('user', ud))
    for source, folder in folders:
        for path in sorted(folder.glob('*' + SUFFIX))[:MAX_FILES]:
            try:
                out.append((_read(path, path.name), source, path.name))
            except (ProfileFileError, OSError) as e:
                errors.append({'file': path.name, 'source': source, 'error': str(e)[:200]})
    return out, errors


def _fact(d, field):
    v = ((d.get('facts') or {}).get(field) or {}).get('value')
    return str(v) if v is not None else ''


def best(device, profiles):
    """The most specific profile for a snapshot device, or None."""
    cat = device.get('category')
    scored = []
    for order, (p, source, _) in enumerate(profiles):
        m = p['match']
        if cat not in m['category']:
            continue
        score = 1
        if m.get('manufacturer'):
            if not re.search(m['manufacturer'], _fact(device, 'manufacturer') or '', re.I):
                continue
            score = 2
        if m.get('model'):
            if not re.search(m['model'], (_fact(device, 'model') or device.get('label') or ''), re.I):
                continue
            score = 3
        scored.append((score, source == 'user', order, p))
    return max(scored, key=lambda s: s[:3])[3] if scored else None


def recipes(device, profiles):
    """(label, skill, params, extra) rows for custom_ui.generate, from the best profile."""
    p = best(device, profiles)
    rows = []
    for b in (p or {}).get('buttons', []):
        extra = {k: (dict(v) if isinstance(v, dict) else v) for k, v in b.items() if k not in ('label', 'skill_id', 'params', 'device')}
        if 'slider' in extra:
            extra['slider'] = dict({'min': 0, 'max': 100, 'step': 1}, **extra['slider'])
        rows.append((b['label'], b['skill_id'], dict(b.get('params') or {}), extra))
    return rows


def api_state(server):
    profiles, errors = load(server)
    ud = user_dir(server)
    return {'folder': str(ud) if ud else None, 'errors': errors,
            'profiles': [{'name': p['name'], 'match': p['match'], 'controls': len(p['buttons']), 'source': s, 'file': f}
                         for p, s, f in profiles]}


def schema():
    from ..runtime import custom_ui as UI
    ui = UI.schema()
    return {
        '$schema': 'https://json-schema.org/draft/2020-12/schema',
        '$id': 'https://raw.githubusercontent.com/toskaman/openbridge/main/docs/schemas/openbridge-device.schema.json',
        'title': 'OpenBridge device profile',
        'description': 'What "Generate from my devices" proposes for a kind of device. Generated by '
                       'src/runtime/device_profiles.py; see docs/DEVICE_PROFILES.md.',
        'type': 'object', 'required': ['openbridge_device', 'name', 'match', 'controls'], 'additionalProperties': False,
        'properties': {
            '$schema': {'type': 'string'},
            'openbridge_device': {'const': FORMAT},
            'name': {'type': 'string', 'minLength': 1, 'maxLength': 60},
            'description': {'type': 'string', 'maxLength': 200},
            'match': {'type': 'object', 'required': ['category'], 'additionalProperties': False, 'properties': {
                'category': {'type': 'array', 'minItems': 1, 'items': {'enum': list(CATEGORIES)}},
                'model': {'type': 'string', 'maxLength': 120, 'description': 'Regular expression on the model (case-insensitive).'},
                'manufacturer': {'type': 'string', 'maxLength': 120, 'description': 'Regular expression on the manufacturer.'}}},
            'controls': {'type': 'array', 'minItems': 1, 'maxItems': MAX_CONTROLS, 'items': ui['$defs']['control']},
        },
    }


def render_schema():
    return json.dumps(schema(), indent=2, ensure_ascii=False) + '\n'


if __name__ == '__main__':      # python -m src.runtime.device_profiles  (re)writes docs/schemas/openbridge-device.schema.json
    SCHEMA_PATH.parent.mkdir(parents=True, exist_ok=True)
    SCHEMA_PATH.write_text(render_schema(), encoding='utf-8')
    print('wrote', SCHEMA_PATH)
