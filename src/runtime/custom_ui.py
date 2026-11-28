"""Custom UI files: a Companion screen described in one readable JSON file, plus "Generate my UI".

Developers (and anyone comfortable with a text editor) can build a full screen for a paired Companion
without touching the editor: pages (tabs on the Companion), sections inside each page, controls inside each
section, a theme and a column count. A file looks like this:

    {
      "openbridge_ui": 1,
      "name": "Living room",
      "theme": {"accent": "violet", "background": "glass", "radius": 18, "density": "normal"},
      "columns": 2,
      "pages": [
        {"name": "TV", "sections": [
          {"name": "Living room TV", "controls": [
            {"label": "Screen", "type": "switch", "action": "tv_wake", "off": {"action": "tv_sleep"}, "device": "Android TV"},
            {"label": "Volume", "type": "slider", "action": "tv_volume_set", "slide": "value", "min": 0, "max": 60,
             "step": 5, "device": "Android TV", "icon": "volume"}
          ]}
        ]}
      ]
    }

"sections" or "controls" at the top level are accepted as a single page / single section. The JSON Schema
(``schema()``, published as docs/schemas/openbridge-ui.schema.json and at /api/v2/custom_ui/schema) gives
editors completion and checks.

Files live in one folder (``ui_dir``: OPENBRIDGE_CUSTOM_UI_DIR, else ``custom-ui`` next to runtime-state.json)
as ``<name>.obui.json``. Importing a file makes it a profile of one screen, linked to the file. With live
reload switched on for that profile (an explicit owner choice, recorded with consent), every save of the file
updates the profile and, when the profile is the one on the screen, sends it again.

Trust model: a file is data. It can only name actions from the OpenBridge skill catalog (``pc_run`` never),
every control goes through control_profiles.check_buttons and RemoteControls.set_controls exactly like the
editor, and nothing reaches a device without the owner's Send (or the live-reload consent above).
"""
import json
import os
import re
import threading
import time
from pathlib import Path

from src.fabric import relay as fabric_relay
from src.runtime import plain_text as PT
from src.runtime import control_profiles as CP

FORMAT = 1
SUFFIX = '.obui.json'
MAX_FILE_BYTES = 256 * 1024
MAX_FILES = 200
MAX_DESCRIPTION = 200
TYPES = {'button': 'button', 'confirm': 'confirm', 'switch': 'toggle', 'slider': 'slider'}
KINDS_TO_TYPES = {v: k for k, v in TYPES.items()}
FILE_NAME = re.compile(r'^[A-Za-z0-9][A-Za-z0-9 _.-]{0,79}\.obui\.json$')
RELOAD_EVERY_S = 1.0
_reload_lock = threading.Lock()
_last_reload = {}


class UIError(CP.ProfileError):
    pass


# ---------- folder ----------

def ui_dir(server):
    env = os.environ.get('OPENBRIDGE_CUSTOM_UI_DIR')
    if env:
        return Path(env)
    from src.runtime.state_store import StateStore
    st = StateStore.for_server(server)
    if st is None:
        raise UIError('No state store on this server', 409)
    return st.path.with_name('custom-ui')


def _safe_name(name):
    if not isinstance(name, str) or not FILE_NAME.match(name) or name != Path(name).name:
        raise UIError('File names are letters, digits, spaces, dot, dash or underscore, ending in .obui.json')
    return name


def file_name_for(title):
    base = re.sub(r'[^A-Za-z0-9 _-]+', '', str(title or '')).strip().replace(' ', '-').lower()[:60] or 'my-ui'
    return base + SUFFIX


def read_file(server, name):
    path = ui_dir(server) / _safe_name(name)
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        raise UIError(f'{name} is not in the custom UI folder', 404) from None
    if len(raw) > MAX_FILE_BYTES:
        raise UIError(f'{name} is larger than {MAX_FILE_BYTES // 1024} KB')
    try:
        return json.loads(raw.decode('utf-8-sig'))
    except (ValueError, RecursionError) as e:
        raise UIError(f'{name} is not valid JSON: {e}') from None


def write_file(server, name, doc):
    folder = ui_dir(server)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / _safe_name(name)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    os.replace(tmp, path)
    return path


def list_files(server):
    try:
        folder = ui_dir(server)
    except UIError:
        return None, []
    out = []
    if folder.is_dir():
        for p in sorted(folder.glob('*' + SUFFIX))[:MAX_FILES]:
            row = {'file': p.name, 'modified': int(p.stat().st_mtime)}
            try:
                doc = read_file(server, p.name)
                name, buttons, layout = from_file(doc)
                row.update(name=name, valid=True, controls=len(buttons),
                           pages=len({b.get('page') for b in buttons}), description=doc.get('description'))
            except (UIError, CP.ProfileError) as e:
                row.update(valid=False, error=str(e))
            out.append(row)
    return str(folder), out


# ---------- file format <-> profile ----------

def _text(v, what, limit):
    if not isinstance(v, str) or not 0 < len(v.strip()) <= limit:
        raise UIError(f'{what} must be 1-{limit} characters')
    return ' '.join(v.split())


def _control(c, where):
    """One file control -> one profile button (shape only; check_buttons does the catalog checks)."""
    allowed = {'label', 'action', 'device', 'options', 'type', 'icon', 'color', 'size', 'off', 'slide', 'min', 'max', 'step'}
    if not isinstance(c, dict):
        raise UIError(f'{where}: each control is an object')
    if set(c) - allowed:
        raise UIError(f'{where}: unknown field "{sorted(set(c) - allowed)[0]}"')
    label = _text(c.get('label'), f'{where}: label', CP.MAX_LABEL)
    where = f'{where} "{label}"'
    kind = TYPES.get(c.get('type', 'button'))
    if kind is None:
        raise UIError(f'{where}: type is one of {", ".join(TYPES)}')
    b = {'label': label, 'skill_id': c.get('action'), 'params': c.get('options') or {}}
    if not isinstance(b['skill_id'], str):
        raise UIError(f'{where}: "action" names what the control does (for example tv_volume_step)')
    if c.get('device') is not None:
        b['device'] = c['device']
    if kind != 'button':
        b['kind'] = kind
    for k in ('icon', 'color', 'size'):
        if c.get(k) is not None:
            b[k] = c[k]
    if kind == 'slider':
        if not isinstance(c.get('slide'), str):
            raise UIError(f'{where}: a slider names the option it moves in "slide"')
        b['slider'] = {'param': c['slide']}
        for k in ('min', 'max', 'step'):
            if c.get(k) is not None:
                b['slider'][k] = c[k]
    elif {'slide', 'min', 'max', 'step'} & set(c):
        raise UIError(f'{where}: only sliders take slide, min, max and step')
    if kind == 'toggle':
        off = c.get('off')
        if not isinstance(off, dict) or set(off) - {'action', 'options'} or not isinstance(off.get('action'), str):
            raise UIError(f'{where}: a switch needs "off": {{"action": ...}}')
        b['off'] = {'skill_id': off['action'], 'params': off.get('options') or {}}
    elif c.get('off') is not None:
        raise UIError(f'{where}: only switches take "off"')
    return b


def from_file(doc):
    """Parse a UI file. Returns (name, buttons, layout): buttons still need CP.check_buttons."""
    if not isinstance(doc, dict):
        raise UIError('A UI file is a JSON object')
    if doc.get('openbridge_ui') != FORMAT:
        raise UIError(f'Add "openbridge_ui": {FORMAT} at the top of the file')
    extra = set(doc) - {'openbridge_ui', '$schema', 'name', 'description', 'theme', 'columns', 'pages', 'sections', 'controls'}
    if extra:
        raise UIError(f'Unknown top-level field "{sorted(extra)[0]}"')
    name = _text(doc.get('name'), 'name', CP.MAX_NAME)
    if doc.get('description') is not None:
        _text(doc['description'], 'description', MAX_DESCRIPTION)
    shapes = [k for k in ('pages', 'sections', 'controls') if k in doc]
    if len(shapes) != 1:
        raise UIError('Give exactly one of "pages", "sections" or "controls"')
    pages = doc.get('pages')
    if 'sections' in doc:
        pages = [{'sections': doc['sections']}]
    elif 'controls' in doc:
        pages = [{'sections': [{'controls': doc['controls']}]}]
    if not isinstance(pages, list) or not 0 < len(pages) <= fabric_relay.MAX_PAGES:
        raise UIError(f'"pages" holds 1-{fabric_relay.MAX_PAGES} pages')
    buttons = []
    for pi, page in enumerate(pages, 1):
        if not isinstance(page, dict) or set(page) - {'name', 'icon', 'sections'}:
            raise UIError(f'Page {pi}: expected {{name, sections}}')
        pname = _text(page['name'], f'Page {pi} name', fabric_relay.MAX_SECTION) if page.get('name') is not None else None
        if len(pages) > 1 and pname is None:
            raise UIError(f'Page {pi}: give each page a name (it is the tab title)')
        sections = page.get('sections')
        if not isinstance(sections, list) or not sections:
            raise UIError(f'Page {pi}: "sections" is a non-empty list')
        for si, sec in enumerate(sections, 1):
            if not isinstance(sec, dict) or set(sec) - {'name', 'controls'}:
                raise UIError(f'Page {pi}, section {si}: expected {{name, controls}}')
            sname = _text(sec['name'], f'Page {pi}, section {si} name', fabric_relay.MAX_SECTION) if sec.get('name') is not None else None
            controls = sec.get('controls')
            if not isinstance(controls, list) or not controls:
                raise UIError(f'Page {pi}, section {si}: "controls" is a non-empty list')
            for ci, c in enumerate(controls, 1):
                b = _control(c, f'Page {pi}, section {si}, control {ci}')
                if pname:
                    b['page'] = pname
                if sname:
                    b['section'] = sname
                buttons.append(b)
    if len(buttons) > CP.MAX_BUTTONS:
        raise UIError(f'A screen shows at most {CP.MAX_BUTTONS} controls (this file has {len(buttons)})')
    layout = {}
    if doc.get('columns') is not None:
        layout['columns'] = doc['columns']
    if doc.get('theme') is not None:
        layout['theme'] = doc['theme']
    if layout and 'columns' not in layout:
        layout['columns'] = 1
    return name, buttons, CP.check_layout(layout)


def to_file(profile, description=None):
    """A saved profile as a UI file document (pages and sections rebuilt from the buttons, order kept)."""
    pages = []
    for b in profile.get('buttons') or []:
        pname, sname = b.get('page'), b.get('section')
        if not pages or pages[-1]['_key'] != pname:
            pages.append({'_key': pname, 'sections': []})
        secs = pages[-1]['sections']
        if not secs or secs[-1]['_key'] != sname:
            secs.append({'_key': sname, 'controls': []})
        c = {'label': b['label'], 'action': b['skill_id']}
        if b.get('kind', 'button') != 'button':
            c['type'] = KINDS_TO_TYPES[b['kind']]
        if b.get('device'):
            c['device'] = b['device']
        if b.get('params'):
            c['options'] = dict(b['params'])
        if b.get('slider'):
            c['slide'] = b['slider']['param']
            c.update({k: b['slider'][k] for k in ('min', 'max', 'step') if k in b['slider']})
        if b.get('off'):
            c['off'] = {'action': b['off']['skill_id']}
            if b['off'].get('params'):
                c['off']['options'] = dict(b['off']['params'])
        for k in ('icon', 'color', 'size'):
            if b.get(k):
                c[k] = b[k]
        secs[-1]['controls'].append(c)
    for p in pages:
        if p['_key']:
            p['name'] = p['_key']
        for s in p['sections']:
            if s['_key']:
                s['name'] = s['_key']
            del s['_key']
        del p['_key']
        p['sections'] = [{k: s[k] for k in ('name', 'controls') if k in s} for s in p['sections']]
    doc = {'$schema': 'https://raw.githubusercontent.com/toskaman/openbridge/main/docs/schemas/openbridge-ui.schema.json',
           'openbridge_ui': FORMAT, 'name': profile['name']}
    if description:
        doc['description'] = description
    layout = profile.get('layout') or {}
    if layout.get('theme'):
        doc['theme'] = dict(layout['theme'])
    if layout.get('columns'):
        doc['columns'] = layout['columns']
    doc['pages'] = [{k: p[k] for k in ('name', 'sections') if k in p} for p in pages] or [{'sections': []}]
    return doc


def validate(server, doc):
    """Full check of a document (shape + catalog). Returns {ok, name, buttons, layout} or {ok: False, error}."""
    try:
        name, buttons, layout = from_file(doc)
        buttons = CP.check_buttons(server, buttons)
    except CP.ProfileError as e:
        return {'ok': False, 'error': str(e)}
    return {'ok': True, 'name': name, 'buttons': buttons, 'layout': layout,
            'pages': [p for p in dict.fromkeys(b.get('page') for b in buttons)]}


# ---------- API ----------

def state(server):
    folder, files = list_files(server)
    return {'folder': folder, 'files': files, 'format': FORMAT, 'suffix': SUFFIX, 'schema': '/api/v2/custom_ui/schema'}


def api_validate(server, body):
    if not isinstance(body, dict) or set(body) != {'doc'}:
        raise UIError('Expected {doc}')
    return validate(server, body['doc'])


def api_import(server, body):
    """{relay_id, file | doc, profile_id?}: create (or update) a profile from a file or a pasted document.
    From a file the profile stays linked to it (live reload can then be switched on)."""
    if not isinstance(body, dict) or set(body) - {'relay_id', 'file', 'doc', 'profile_id'} or ('file' in body) == ('doc' in body):
        raise UIError('Expected {relay_id, file or doc, profile_id?}')
    doc = read_file(server, body['file']) if 'file' in body else body['doc']
    name, buttons, layout = from_file(doc)
    buttons = CP.check_buttons(server, buttons)
    store = CP._store(server)
    rid = CP._relay_id(body.get('relay_id'))
    pid = body.get('profile_id')
    if pid is None and 'file' in body:          # re-importing a linked file updates its profile
        pid = next((p['id'] for p in store.screen(rid)['profiles'] if p.get('file') == body['file']), None)
    prof = store.save(rid, name, buttons, pid, layout)
    if 'file' in body:
        prof = store.link_file(rid, prof['id'], body['file'], _mtime(server, body['file']))
    prof['digest'] = CP.digest(prof['buttons'], prof.get('layout'))
    return {'profile': prof}


def api_export(server, body):
    """{relay_id, profile_id, file?}: write the profile as a UI file in the folder and link the profile to it."""
    if not isinstance(body, dict) or set(body) - {'relay_id', 'profile_id', 'file'}:
        raise UIError('Expected {relay_id, profile_id, file?}')
    rid = CP._relay_id(body.get('relay_id'))
    store = CP._store(server)
    prof = store.get(rid, body.get('profile_id'))
    name = _safe_name(body.get('file') or prof.get('file') or file_name_for(prof['name']))
    doc = to_file(prof)
    path = write_file(server, name, doc)
    store.link_file(rid, prof['id'], name, int(path.stat().st_mtime_ns))
    return {'file': name, 'path': str(path), 'doc': doc}


def api_live(server, body):
    """{relay_id, profile_id, live, consent: true}: owner choice to let saves of the linked file reach the screen."""
    if not isinstance(body, dict) or set(body) - {'relay_id', 'profile_id', 'live', 'consent'} or not isinstance(body.get('live'), bool):
        raise UIError('Expected {relay_id, profile_id, live: true|false, consent}')
    if body['live'] and body.get('consent') is not True:
        raise UIError('consent: true is required to turn live reload on')
    rid = CP._relay_id(body.get('relay_id'))
    store = CP._store(server)
    prof = store.get(rid, body.get('profile_id'))
    if body['live'] and not prof.get('file'):
        raise UIError('Link this profile to a file first (Export or Import from the folder)')
    return {'profile': store.set_live(rid, prof['id'], body['live'])}


def _mtime(server, name):
    try:
        return (ui_dir(server) / _safe_name(name)).stat().st_mtime_ns
    except OSError:
        return None


def reload_tick(server, rc=None, force=False):
    """Live reload: profiles with live on follow their file. Called from the remote-controls poller.
    Returns the ids of profiles that were updated. Never raises."""
    now = time.monotonic()
    key = id(server)
    with _reload_lock:
        if not force and now - _last_reload.get(key, 0) < RELOAD_EVERY_S:
            return []
        _last_reload[key] = now
    done = []
    try:
        store = CP._store(server)
        for rid, s in store.all().items():
            if not isinstance(s, dict):
                continue
            for p in s.get('profiles') or []:
                if not p.get('live') or not p.get('file'):
                    continue
                m = _mtime(server, p['file'])
                if m is None or m == p.get('file_mtime'):
                    continue
                try:
                    name, buttons, layout = from_file(read_file(server, p['file']))
                    buttons = CP.check_buttons(server, buttons)
                    store.save(rid, name, buttons, p['id'], layout)
                    store.link_file(rid, p['id'], p['file'], m, error=None)
                    if s.get('active') == p['id']:
                        CP.apply(server, {'relay_id': rid, 'profile_id': p['id'], 'consent': True})
                    done.append(p['id'])
                except Exception as e:  # noqa: BLE001 - a broken save shows on the profile; the screen keeps the last good version
                    store.link_file(rid, p['id'], p['file'], m, error=str(e)[:200])
    except Exception:  # noqa: BLE001
        return done
    return done


# ---------- Generate my UI ----------

_TV_APPS = (('YouTube', 'com.google.android.youtube.tv'), ('Netflix', 'com.netflix.ninja'))


def _recipes(category):
    """Suggested controls per device category: (label, skill, params, extra) in display order."""
    if category == 'tv':
        return [('Screen', 'tv_wake', {}, {'kind': 'toggle', 'off': {'skill_id': 'tv_sleep', 'params': {}}, 'icon': 'power', 'size': 'wide'}),
                ('Volume', 'tv_volume_set', {}, {'kind': 'slider', 'slider': {'param': 'value', 'min': 0, 'max': 100, 'step': 5}, 'icon': 'volume', 'size': 'wide'}),
                ('Vol +', 'tv_volume_step', {'direction': 'up'}, {'icon': 'plus'}),
                ('Vol −', 'tv_volume_step', {'direction': 'down'}, {'icon': 'minus'})] + \
               [(n, 'app_launch', {'package': pkg}, {'icon': 'app'}) for n, pkg in _TV_APPS]
    if category in ('phone', 'tablet', 'android', 'watch'):
        return [('Volume', 'tv_volume_set', {}, {'kind': 'slider', 'slider': {'param': 'value', 'min': 0, 'max': 15, 'step': 1}, 'icon': 'volume', 'size': 'wide'}),
                ('Vol +', 'tv_volume_step', {'direction': 'up'}, {'icon': 'plus'}),
                ('Vol −', 'tv_volume_step', {'direction': 'down'}, {'icon': 'minus'}),
                ('Open OpenBridge', 'companion_foreground', {}, {'icon': 'app'})]
    if category == 'vacuum':
        return [('Start', 'vacuum_command', {'command': 'start'}, {'icon': 'play', 'color': 'green'}),
                ('Pause', 'vacuum_command', {'command': 'pause'}, {'icon': 'pause', 'color': 'amber'}),
                ('Dock', 'vacuum_command', {'command': 'dock'}, {'icon': 'dock'}),
                ('Find', 'vacuum_command', {'command': 'seek'}, {'icon': 'search', 'color': 'grey'})]
    return []


def _measured(server, key, slider):
    """A volume slider spans the range the device reported (read-only probe, e.g. 0-15 on a phone, 0-100 on a TV),
    with about 15 steps, instead of a guess."""
    from src.runtime.api_v2 import executor
    rng = (((getattr(executor(server), 'probes', {}) or {}).get(key) or {}).get('ranges') or {}).get('media_volume')
    if not (isinstance(rng, (list, tuple)) and len(rng) == 2 and all(isinstance(x, int) for x in rng) and rng[0] < rng[1]):
        return slider
    lo, hi = rng
    lo, hi = max(lo, fabric_relay.SLIDER_RANGE[0]), min(hi, fabric_relay.SLIDER_RANGE[1])
    step = max(1, (hi - lo) // 15)
    return dict(slider, min=lo, max=hi, step=step)


FORM_LAYOUTS = {'watch': {'columns': 1, 'theme': {'density': 'compact', 'background': 'dark'}},
                'tv': {'columns': 3, 'theme': {'density': 'large', 'background': 'glass'}},
                'phone': {'columns': 2, 'theme': {'density': 'normal', 'background': 'glass'}}}


def _ready(server, skill, key):
    from src.runtime.api_v2 import router
    from src.runtime.routing import RouteError
    try:
        return bool(router(server).skill_routes(skill, key)['selected_route_id'])
    except (RouteError, KeyError):
        return False


def generate(server, body):
    """{relay_id, form_factor?: phone|tv|watch, devices?: [key], name?, save?}: a full screen proposal from the devices
    OpenBridge found. Only actions with a ready route are proposed; switches and sliders fall back to buttons when the
    Companion has no layout v3. Nothing is sent; with save: true the proposal is stored as a profile."""
    if not isinstance(body, dict) or set(body) - {'relay_id', 'form_factor', 'devices', 'name', 'save'}:
        raise UIError('Expected {relay_id, form_factor?, devices?, name?, save?}')
    rid = CP._relay_id(body.get('relay_id'))
    form = body.get('form_factor') or 'phone'
    if form not in FORM_LAYOUTS:
        raise UIError('form_factor is phone, tv or watch')
    relay = (getattr(getattr(server, 'relays', None), 'relays', {}) or {}).get(rid) or {}
    v3 = fabric_relay.CONTROLS_V3 in (relay.get('capabilities') or ())
    limit = CP.MAX_BUTTONS if v3 else fabric_relay.MAX_CONTROLS
    want = body.get('devices')
    if want is not None and (not isinstance(want, list) or not all(isinstance(k, str) for k in want)):
        raise UIError('devices is a list of device keys')
    devices = [d for d in CP._snapshot_devices(server) if d.get('key') and (want is None or d['key'] in want)]
    per_device = []
    for d in devices:
        label = str(d.get('label') or d['key'])[:fabric_relay.MAX_SECTION].strip() or d['key'][:fabric_relay.MAX_SECTION]
        rows, seen = [], set()
        for text, skill, params, extra in _recipes(d.get('category')):
            if not v3 and extra.get('kind') in ('toggle', 'slider'):
                continue
            checks = [skill] + ([extra['off']['skill_id']] if extra.get('off') else [])
            if not all(_ready(server, s, d['key']) for s in checks):
                continue
            if text in seen:
                continue
            seen.add(text)
            b = {'label': text, 'skill_id': skill, 'device': d.get('label') or d['key'], 'device_key': d['key'],
                 'params': dict(params), 'section': label}
            b.update({k: (dict(v) if isinstance(v, dict) else v) for k, v in extra.items() if v3 or k not in ('icon', 'color', 'size')})
            if b.get('slider') and skill == 'tv_volume_set':
                b['slider'] = _measured(server, d['key'], b['slider'])
            if not v3:
                b.pop('section', None)
            rows.append(b)
        if rows:
            per_device.append((label, rows))
    buttons, labels = [], set()
    paged = v3 and sum(len(r) for _, r in per_device) > (6 if form == 'watch' else 12) and len(per_device) > 1
    for label, rows in per_device[:fabric_relay.MAX_PAGES if paged else len(per_device)]:
        for b in rows:
            if len(buttons) >= limit:
                break
            if b['label'].casefold() in labels:              # two TVs: "Vol +" becomes "Vol + (Bedroom TV)"
                b['label'] = f"{b['label']} ({label})"[:CP.MAX_LABEL]
            labels.add(b['label'].casefold())
            if paged:
                b['page'] = label
            buttons.append(b)
    if not buttons:
        raise UIError('No device with ready controls was found. Run Discover on the Devices page, then try again.', 409)
    buttons = CP.check_buttons(server, buttons)
    layout = CP.check_layout(FORM_LAYOUTS[form]) if v3 else None
    name = body.get('name') or 'My devices'
    out = {'name': name, 'buttons': buttons, 'layout': layout, 'layout_v3': v3,
           'devices': [label for label, _ in per_device]}
    if body.get('save'):
        prof = CP._store(server).save(rid, name, buttons, None, layout)
        prof['digest'] = CP.digest(prof['buttons'], prof.get('layout'))
        out['profile'] = prof
    return out


# ---------- on-device editing (layout v3 Companions) ----------

MAX_EDIT_BYTES = 480         # one edit fits in a typed command (relay MAX_COMMAND_TEXT is 500)


def _palette_id(b):
    import hashlib
    key = json.dumps([b['label'], b['skill_id'], b.get('device'), b.get('params') or {}, b.get('kind'), b.get('slider'), b.get('off')],
                     sort_keys=True)
    return 'pal-' + hashlib.sha256(key.encode()).hexdigest()[:12]


def palette(server, rid, form_factor='phone'):
    """Controls this screen may add by itself: the "Generate from my devices" proposal, by palette id."""
    try:
        prop = generate(server, {'relay_id': rid, 'form_factor': form_factor})
    except CP.ProfileError:
        return {}
    out = {}
    for b in prop['buttons']:
        out.setdefault(_palette_id(b), b)
        if len(out) >= fabric_relay.MAX_PALETTE:
            break
    return out


def editing_allowed(server, rid):
    try:
        return CP._store(server).device_edit(rid)
    except CP.ProfileError:
        return False


def _offered(server):
    """Palette last sent to each screen. "Add" picks from it: a device whose route went stale since then (USB lease,
    TV asleep) still adds the control the owner saw; the control is checked again when the layout is applied."""
    if not isinstance(getattr(server, 'custom_ui_palette', None), dict):
        server.custom_ui_palette = {}
    return server.custom_ui_palette


def push_palette(server, rid):
    """Send the palette and whether editing is allowed to a v3 Companion. Never raises."""
    try:
        relay = server.relays.relays.get(rid) or {}
        if fabric_relay.CONTROLS_V3 not in (relay.get('capabilities') or ()):
            return False
        allowed = editing_allowed(server, rid)
        items = []
        offered = palette(server, rid, _form(relay)) if allowed else {}
        _offered(server)[rid] = offered
        if allowed:
            for pid, b in offered.items():
                i = {'palette_id': pid, 'label': b['label']}
                for k in ('section', 'icon', 'kind'):
                    if b.get(k):
                        i[k] = b[k]
                items.append(i)
        from src.runtime.api_v2 import remote_controls
        remote_controls(server)._send(rid, 'set_palette', {'items': items, 'editable': allowed})
        return True
    except Exception:  # noqa: BLE001 - the screen keeps working without a palette
        return False


def _form(relay):
    d = relay.get('declared') or {}
    f = relay.get('form_factor') or d.get('form_factor')
    return f if f in FORM_LAYOUTS else ('watch' if d.get('watch') else 'tv' if d.get('television') else 'phone')


def _working_buttons(server, rid):
    """(profile or None, buttons) the edit starts from: the active profile when the screen shows it unchanged,
    otherwise what the screen shows now."""
    from src.runtime.api_v2 import remote_controls
    store = CP._store(server)
    s = store.screen(rid)
    prof = next((p for p in s['profiles'] if p['id'] == s.get('active')), None)
    if prof is not None:
        dig = CP.digest(prof['buttons'], prof.get('layout'))
        if (s.get('applied') or {}).get('digest') == dig:
            return prof, [dict(b) for b in prof['buttons']]
    live = [b for b in CP.live_buttons(server, remote_controls(server), rid) if b['editable']]
    return prof, [{k: b[k] for k in CP.BUTTON_KEYS if b.get(k) is not None} for b in live]


def device_edit(server, rid, payload):
    """One edit made on the Companion screen itself. Returns (status, text) for report_command.

    payload (JSON, <= 480 bytes): {"op": "move", "id": control_id, "to": index} | {"op": "remove", "id"} |
    {"op": "look", "id", "icon"?, "color"?, "size"?, "section"?, "page"?} ("" clears) | {"op": "add", "palette": id}
    | {"op": "generate"} | {"op": "columns", "n": 1-3}. Control ids are the ones on the screen now; added controls
    come only from the palette this PC sent. The result is saved in the screen's active profile and sent back."""
    from src.runtime.api_v2 import remote_controls
    if not isinstance(payload, str) or len(payload.encode()) > MAX_EDIT_BYTES:
        return 'unsupported', 'Edit too large'
    try:
        e = json.loads(payload)
    except ValueError:
        return 'unsupported', 'Malformed edit'
    lang = PT.lang_of(server, rid)
    if not isinstance(e, dict) or e.get('op') not in ('move', 'remove', 'look', 'add', 'generate', 'columns'):
        return 'unsupported', 'Unknown edit'
    relay = (getattr(getattr(server, 'relays', None), 'relays', {}) or {}).get(rid)
    if relay is None or fabric_relay.CONTROLS_V3 not in (relay.get('capabilities') or ()):
        return 'unsupported', 'This screen cannot edit its layout'
    if not editing_allowed(server, rid):
        return 'escalation_required', PT.say(lang, 'edit_off')
    rc = remote_controls(server)
    store = CP._store(server)
    try:
        prof, buttons = _working_buttons(server, rid)
        layout = dict((prof or {}).get('layout') or rc.v3.get(rid) or {})
        order = list((rc.grants.get(rid) or {}).keys())
        op = e['op']
        if op in ('move', 'remove', 'look'):
            cid = e.get('id')
            if cid not in order:
                return 'unsupported', PT.say(lang, 'edit_gone')
            label = rc.grants[rid][cid]['label']
            i = next((n for n, b in enumerate(buttons) if b['label'] == label), None)
            if i is None:
                return 'unsupported', 'That control cannot be edited here'
            if op == 'move':
                to = e.get('to')
                if not isinstance(to, int) or isinstance(to, bool):
                    return 'unsupported', 'Malformed move'
                b = buttons.pop(i)
                buttons.insert(max(0, min(len(buttons), to)), b)
            elif op == 'remove':
                buttons.pop(i)
            else:
                for k in ('icon', 'color', 'size', 'section', 'page'):
                    if k in e:
                        if e[k] in ('', None):
                            buttons[i].pop(k, None)
                        else:
                            buttons[i][k] = e[k]
        elif op == 'add':
            b = (_offered(server).get(rid) or {}).get(e.get('palette')) or palette(server, rid, _form(relay)).get(e.get('palette'))
            if b is None:
                return 'unsupported', PT.say(lang, 'edit_not_offered')
            if any(x['label'].casefold() == b['label'].casefold() for x in buttons):
                return 'unsupported', PT.say(lang, 'edit_already', label=b['label'])
            b = dict(b)
            page = e.get('page')                  # the tab shown on the screen; else the first tab, if any
            if not isinstance(page, str) or not page.strip():
                page = next((x['page'] for x in buttons if x.get('page')), None)
            if page:
                b['page'] = page.strip()[:fabric_relay.MAX_SECTION]
            else:
                b.pop('page', None)
            buttons.append(b)
        elif op == 'generate':
            prop = generate(server, {'relay_id': rid, 'form_factor': _form(relay)})
            buttons, layout = prop['buttons'], dict(prop.get('layout') or {})
        else:
            n = e.get('n')
            if not isinstance(n, int) or isinstance(n, bool) or not 1 <= n <= fabric_relay.MAX_COLUMNS:
                return 'unsupported', 'Columns are 1-3'
            layout = dict(layout, columns=n)
        buttons = CP.check_buttons(server, buttons)
        layout = CP.check_layout(layout or None)
        name = prof['name'] if prof else 'My screen'
        if prof is None and any(p['name'].casefold() == name.casefold() for p in store.screen(rid)['profiles']):
            name = 'My screen (edited)'
        saved = store.save(rid, name, buttons, prof['id'] if prof else None, layout)
        CP.apply(server, {'relay_id': rid, 'profile_id': saved['id'], 'consent': True})
    except CP.ProfileError as err:
        return 'unsupported', str(err)[:150]
    except Exception as err:  # noqa: BLE001 - reported to the screen, never left hanging
        return 'escalation_required', f'Could not apply the edit: {type(err).__name__}'
    return 'resolved', PT.say(lang, 'edit_' + op)


def handle_command(server, rid, text):
    """Hook for the Companion command drains: (status, text) for a layout edit token, else None."""
    if not isinstance(text, str) or not text.startswith(fabric_relay.LAYOUT_EDIT_TOKEN):
        return None
    return device_edit(server, rid, text[len(fabric_relay.LAYOUT_EDIT_TOKEN):])


def api_device_edit(server, body):
    """{relay_id, allowed}: let (or stop) a screen edit its own layout from the Companion."""
    if not isinstance(body, dict) or set(body) - {'relay_id', 'allowed'} or not isinstance(body.get('allowed'), bool):
        raise UIError('Expected {relay_id, allowed: true|false}')
    rid = CP._relay_id(body.get('relay_id'))
    CP._store(server).set_device_edit(rid, body['allowed'])
    push_palette(server, rid)
    return {'relay_id': rid, 'device_edit': body['allowed']}


# ---------- JSON Schema ----------

def schema():
    """JSON Schema (draft 2020-12) of a UI file, built from the protocol constants."""
    from src.runtime.routing import SKILLS
    actions = sorted(k for k in SKILLS if k not in CP.NEVER_BIND)
    name = {'type': 'string', 'minLength': 1, 'maxLength': fabric_relay.MAX_SECTION}
    options = {'type': 'object', 'additionalProperties': {'type': ['string', 'number', 'integer', 'boolean']},
               'description': 'Options of the action (see /api/v2/skills for each action\'s fields).'}
    control = {
        'type': 'object', 'required': ['label', 'action'], 'additionalProperties': False,
        'properties': {
            'label': {'type': 'string', 'minLength': 1, 'maxLength': CP.MAX_LABEL, 'description': 'Text on the control.'},
            'action': {'enum': actions, 'description': 'What the control does (an OpenBridge action).'},
            'device': {'type': 'string', 'maxLength': 80, 'description': 'Device name as shown on the Devices page.'},
            'options': options,
            'type': {'enum': list(TYPES), 'default': 'button',
                     'description': 'button; confirm (asks first); switch (on = action, off = "off"); slider (moves one number option).'},
            'icon': {'enum': list(fabric_relay.CONTROL_ICONS)},
            'color': {'enum': list(fabric_relay.CONTROL_COLORS)},
            'size': {'enum': list(fabric_relay.CONTROL_SIZES), 'default': 'normal'},
            'off': {'type': 'object', 'required': ['action'], 'additionalProperties': False,
                    'properties': {'action': {'enum': actions}, 'options': options}},
            'slide': {'type': 'string', 'description': 'Slider: the number option it moves (for example "value").'},
            'min': {'type': 'integer'}, 'max': {'type': 'integer'}, 'step': {'type': 'integer', 'minimum': 1},
        },
    }
    section = {'type': 'object', 'required': ['controls'], 'additionalProperties': False,
               'properties': {'name': name, 'controls': {'type': 'array', 'minItems': 1, 'items': {'$ref': '#/$defs/control'}}}}
    page = {'type': 'object', 'required': ['sections'], 'additionalProperties': False,
            'properties': {'name': name, 'icon': {'enum': list(fabric_relay.CONTROL_ICONS)},
                           'sections': {'type': 'array', 'minItems': 1, 'items': {'$ref': '#/$defs/section'}}}}
    return {
        '$schema': 'https://json-schema.org/draft/2020-12/schema',
        '$id': 'https://raw.githubusercontent.com/toskaman/openbridge/main/docs/schemas/openbridge-ui.schema.json',
        'title': 'OpenBridge custom UI',
        'description': 'One screen for a paired OpenBridge Companion: pages (tabs), sections, controls, theme. '
                       'Generated by src/runtime/custom_ui.py; see docs/CUSTOM_CONTROLS.md.',
        'type': 'object', 'required': ['openbridge_ui', 'name'], 'additionalProperties': False,
        'properties': {
            '$schema': {'type': 'string'},
            'openbridge_ui': {'const': FORMAT},
            'name': {'type': 'string', 'minLength': 1, 'maxLength': CP.MAX_NAME},
            'description': {'type': 'string', 'maxLength': MAX_DESCRIPTION},
            'columns': {'type': 'integer', 'minimum': 1, 'maximum': fabric_relay.MAX_COLUMNS},
            'theme': {'type': 'object', 'additionalProperties': False, 'properties': {
                'accent': {'enum': list(fabric_relay.CONTROL_COLORS)},
                'background': {'enum': list(fabric_relay.THEME_BACKGROUNDS)},
                'radius': {'type': 'integer', 'minimum': fabric_relay.THEME_RADIUS[0], 'maximum': fabric_relay.THEME_RADIUS[1]},
                'density': {'enum': list(fabric_relay.THEME_DENSITIES)}}},
            'pages': {'type': 'array', 'minItems': 1, 'maxItems': fabric_relay.MAX_PAGES, 'items': {'$ref': '#/$defs/page'}},
            'sections': {'type': 'array', 'minItems': 1, 'items': {'$ref': '#/$defs/section'}},
            'controls': {'type': 'array', 'minItems': 1, 'maxItems': CP.MAX_BUTTONS, 'items': {'$ref': '#/$defs/control'}},
        },
        'oneOf': [{'required': ['pages']}, {'required': ['sections']}, {'required': ['controls']}],
        '$defs': {'control': control, 'section': section, 'page': page},
    }


SCHEMA_PATH = Path(__file__).resolve().parents[2] / 'docs' / 'schemas' / 'openbridge-ui.schema.json'


def render_schema():
    return json.dumps(schema(), indent=2, ensure_ascii=False) + '\n'


if __name__ == '__main__':      # python -m src.runtime.custom_ui  (re)writes docs/schemas/openbridge-ui.schema.json
    SCHEMA_PATH.parent.mkdir(parents=True, exist_ok=True)
    SCHEMA_PATH.write_text(render_schema(), encoding='utf-8')
    print('wrote', SCHEMA_PATH)
