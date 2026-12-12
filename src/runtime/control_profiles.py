"""Custom control profiles: owner-made button sets for each Companion screen.

A profile is a named list of buttons the owner builds by hand (or copies from
what an AI proposal installed) for one paired Companion screen: a TV, a watch
or a phone. Each screen can keep several profiles ("Movie night", "Cleaning")
and switch between them.

What a profile stores, per button: the text shown on the screen, the typed
skill it runs, the device it acts on and scalar params. Since layout v3 a
button can also be a switch (an "off" action on the same device) or a slider
(one integer option moved within a range), and carries its look: section
(usually the device name), icon, color and size. A profile can set the number
of columns. Up to 32 buttons per profile; a Companion without layout v3 is
asked to update before it shows switches, sliders or more than 12 buttons.
Devices are stored by
their label (stable across discoveries) with the last known key as a hint;
keys rotate every discovery, so the live key is resolved when the profile is
sent to the screen.

Trust model: saving a profile installs nothing. Sending it to a screen goes
through RemoteControls.set_controls with consent: true, the same owner path as
every other install (skill catalog, label limits, params schema, grant
generation, relay-key binding). ``pc_run`` is never bindable to a button.
Profiles live in runtime-state.json under ``control_profiles``.
"""
import copy
import hashlib
import json
import secrets
import time

from src.fabric import relay as fabric_relay

MAX_PROFILES = 16            # per screen
MAX_SCREENS = 64
MAX_NAME = 40
MAX_LABEL = 40
MAX_BUTTONS = fabric_relay.MAX_CONTROLS_V3
NEVER_BIND = frozenset({'pc_run', 'ui_generate'})   # a screen button never regenerates (and saves) screens
BUTTON_KEYS = frozenset({'label', 'skill_id', 'device', 'device_key', 'params', 'kind', 'page', 'section', 'icon', 'color',
                         'size', 'slider', 'off'})
LOOK_KEYS = ('page', 'section', 'icon', 'color', 'size')
_SCALAR = (str, int, float, bool)


class ProfileError(ValueError):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def _clean_text(value, what, limit):
    if not isinstance(value, str):
        raise ProfileError(f'{what} must be text')
    value = ' '.join(value.split())
    if not 0 < len(value) <= limit:
        raise ProfileError(f'{what} must be 1-{limit} characters')
    if any(ord(ch) < 32 or ord(ch) == 0x7f for ch in value):
        raise ProfileError(f'{what} must not contain control characters')
    return value


def _relay_id(value):
    if not isinstance(value, str) or not 0 < len(value) <= 96:
        raise ProfileError('relay_id is required')
    return value


def digest(buttons, layout=None):
    """Fingerprint of what a profile puts on a screen (order matters)."""
    rows = []
    for b in buttons:
        row = [b['label'], b['skill_id'], b.get('device'), b.get('params') or {}]
        extra = {k: b[k] for k in ('kind',) + LOOK_KEYS + ('slider', 'off') if b.get(k) not in (None, 'button')}
        if extra:                                   # v1 profiles keep the digest they always had
            row.append(extra)
        rows.append(row)
    if layout:
        rows.append({'layout': layout})
    return hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()[:16]


def check_layout(layout):
    """{columns: 1-3, theme?: {accent, background, radius, density}} or None."""
    if layout is None or layout == {}:
        return None
    if not isinstance(layout, dict) or set(layout) - {'columns', 'theme'}:
        raise ProfileError('layout takes {columns: 1-3, theme}')
    cols = layout.get('columns', 1)
    if isinstance(cols, bool) or not isinstance(cols, int) or not 1 <= cols <= fabric_relay.MAX_COLUMNS:
        raise ProfileError(f'Columns must be 1-{fabric_relay.MAX_COLUMNS}')
    out = {'columns': cols}
    if layout.get('theme'):
        try:
            fabric_relay.check_theme(layout['theme'])
        except fabric_relay.RelayError as e:
            raise ProfileError(str(e)) from None
        out['theme'] = dict(layout['theme'])
    return out


def _check_params(server, skill, params, label):
    from src.runtime.api_v2 import router
    from src.runtime.routing import RouteError
    if not isinstance(params, dict) or any(not isinstance(v, _SCALAR) for v in params.values()):
        raise ProfileError(f'"{label}": options must be simple values')
    try:
        router(server)._validate_input(skill, params)
    except RouteError as e:
        raise ProfileError(f'"{label}": {e}') from None


def check_buttons(server, buttons):
    """Validate and normalize a button list. Returns the clean list."""
    from src.runtime.routing import SKILLS
    if not isinstance(buttons, list):
        raise ProfileError('buttons must be a list')
    if len(buttons) > MAX_BUTTONS:
        raise ProfileError(f'A screen shows at most {MAX_BUTTONS} buttons')
    out, seen = [], set()
    for i, b in enumerate(buttons, 1):
        if not isinstance(b, dict) or set(b) - BUTTON_KEYS:
            raise ProfileError(f'Button {i}: expected {{label, skill_id, device, device_key, params}} '
                               '(and optionally kind, section, icon, color, size, slider, off)')
        label = _clean_text(b.get('label'), f'Button {i} text', MAX_LABEL)
        if label.casefold() in seen:
            raise ProfileError(f'Two buttons are called "{label}"; give each button its own text')
        seen.add(label.casefold())
        skill = b.get('skill_id')
        if skill not in SKILLS or skill in NEVER_BIND:
            raise ProfileError(f'"{label}": this action cannot be put on a button')
        kind = b.get('kind') or 'button'
        if kind not in ('button', 'confirm', 'toggle', 'slider'):
            raise ProfileError(f'"{label}": unknown button type')
        params = b.get('params') or {}
        rec = {'label': label, 'skill_id': skill}
        if kind == 'slider':
            s = b.get('slider')
            if not isinstance(s, dict) or set(s) - {'param', 'min', 'max', 'step'}:
                raise ProfileError(f'"{label}": a slider needs a range')
            prop = ((SKILLS[skill].get('input') or {}).get('properties') or {}).get(s.get('param'))
            if not isinstance(prop, dict) or prop.get('type') != 'integer':
                raise ProfileError(f'"{label}": this action has no number to slide')
            lo, hi, step = s.get('min', prop.get('minimum')), s.get('max', prop.get('maximum')), s.get('step', 1)
            if not all(isinstance(v, int) and not isinstance(v, bool) for v in (lo, hi, step)) or not lo < hi \
                    or not 1 <= step <= hi - lo or lo < prop.get('minimum', lo) or hi > prop.get('maximum', hi):
                raise ProfileError(f'"{label}": choose a range inside {prop.get("minimum")}-{prop.get("maximum")}')
            params = {k: v for k, v in params.items() if k != s['param']}
            _check_params(server, skill, dict(params, **{s['param']: lo}), label)
            rec['slider'] = {'param': s['param'], 'min': lo, 'max': hi, 'step': step}
        else:
            if b.get('slider') is not None:
                raise ProfileError(f'"{label}": only sliders take a range')
            _check_params(server, skill, params, label)
        if kind == 'toggle':
            off = b.get('off')
            if not isinstance(off, dict) or set(off) - {'skill_id', 'params'}:
                raise ProfileError(f'"{label}": a switch needs an "off" action')
            off_skill, off_params = off.get('skill_id'), off.get('params') or {}
            if off_skill not in SKILLS or off_skill in NEVER_BIND:
                raise ProfileError(f'"{label}": this "off" action cannot be put on a switch')
            if SKILLS[off_skill]['targeted'] != SKILLS[skill]['targeted']:
                raise ProfileError(f'"{label}": "on" and "off" must act on the same device')
            _check_params(server, off_skill, off_params, label + ' (off)')
            rec['off'] = {'skill_id': off_skill, 'params': copy.deepcopy(off_params)}
        elif b.get('off') is not None:
            raise ProfileError(f'"{label}": only switches take an "off" action')
        device = b.get('device')
        key = b.get('device_key')
        if SKILLS[skill]['targeted']:
            device = _clean_text(device, f'"{label}": device', 80) if device is not None else None
            if key is not None and (not isinstance(key, str) or not 0 < len(key) <= 96):
                raise ProfileError(f'"{label}": bad device reference')
            if device is None and key is None:
                raise ProfileError(f'"{label}": choose the device this button controls')
        else:
            device, key = None, None
        rec.update(device=device, device_key=key, params=copy.deepcopy(params))
        if kind != 'button':
            rec['kind'] = kind
        for k in ('page', 'section'):
            if b.get(k) is not None:
                rec[k] = _clean_text(b[k], f'"{label}": {k}', fabric_relay.MAX_SECTION)
        for k, allowed in (('icon', fabric_relay.CONTROL_ICONS), ('color', fabric_relay.CONTROL_COLORS),
                           ('size', fabric_relay.CONTROL_SIZES)):
            if b.get(k) is not None:
                if b[k] not in allowed:
                    raise ProfileError(f'"{label}": unknown {k}')
                if not (k == 'size' and b[k] == 'normal'):
                    rec[k] = b[k]
        out.append(rec)
    if len({b.get('page') for b in out}) > fabric_relay.MAX_PAGES:
        raise ProfileError(f'At most {fabric_relay.MAX_PAGES} pages per screen')
    return out


class ProfileStore:
    """Profiles persisted in the runtime state file, grouped by relay (screen)."""

    def __init__(self, state_store, clock=time.time):
        self._s, self.clock = state_store, clock

    def _all(self):
        try:
            d = self._s.load()
        except Exception:  # noqa: BLE001 - an unreadable store reads as empty, writes still fail loudly
            return {}
        data = d.get('control_profiles')
        return copy.deepcopy(data) if isinstance(data, dict) else {}

    def all(self):
        return self._all()

    def screen(self, relay_id):
        s = self._all().get(relay_id) or {}
        return {'active': s.get('active'), 'applied': s.get('applied'), 'profiles': list(s.get('profiles') or [])}

    def device_edit(self, relay_id):
        """Whether the Companion may edit its own layout (on by default, the owner can turn it off)."""
        return (self._all().get(relay_id) or {}).get('device_edit', True) is not False

    def set_device_edit(self, relay_id, allowed):
        relay_id = _relay_id(relay_id)

        def fn(data):
            s = data.setdefault(relay_id, {'active': None, 'applied': None, 'profiles': []})
            if allowed:
                s.pop('device_edit', None)
            else:
                s['device_edit'] = False
            return True
        return self._mutate(fn)

    def get(self, relay_id, pid):
        for p in self.screen(relay_id)['profiles']:
            if p['id'] == pid:
                return p
        raise ProfileError('Unknown profile', 404)

    def _mutate(self, fn):
        def change(d):
            data = d.setdefault('control_profiles', {})
            if not isinstance(data, dict):
                data = d['control_profiles'] = {}
            return fn(data)
        box = {}

        def wrapped(d):
            try:
                box['r'] = change(d)
            except ProfileError as e:      # aborts the write; the store would rewrap it as a state error
                box['err'] = e
                raise
        try:
            self._s._mutate(wrapped)
        except Exception as e:  # noqa: BLE001 - store errors surface as profile errors
            if 'err' in box:
                raise box['err'] from None
            raise ProfileError(f'Could not save: {e}', 409) from None
        return box.get('r')

    def save(self, relay_id, name, buttons, pid=None, layout=None):
        """Create (no pid) or update a profile. buttons must come from check_buttons, layout from check_layout."""
        relay_id = _relay_id(relay_id)
        name = _clean_text(name, 'Profile name', MAX_NAME)
        now = int(self.clock())

        def fn(data):
            if relay_id not in data and len(data) >= MAX_SCREENS:
                raise ProfileError(f'At most {MAX_SCREENS} screens keep profiles')
            s = data.setdefault(relay_id, {'active': None, 'applied': None, 'profiles': []})
            profiles = s.setdefault('profiles', [])
            if any(p['name'].casefold() == name.casefold() and p['id'] != pid for p in profiles):
                raise ProfileError(f'A profile called "{name}" already exists on this screen')
            if pid is None:
                if len(profiles) >= MAX_PROFILES:
                    raise ProfileError(f'At most {MAX_PROFILES} profiles per screen')
                rec = {'id': 'p-' + secrets.token_hex(4), 'name': name, 'buttons': buttons,
                       'created_at': now, 'updated_at': now}
                if layout:
                    rec['layout'] = layout
                profiles.append(rec)
                return copy.deepcopy(rec)
            for p in profiles:
                if p['id'] == pid:
                    p.update(name=name, buttons=buttons, updated_at=now)
                    if layout:
                        p['layout'] = layout
                    else:
                        p.pop('layout', None)
                    return copy.deepcopy(p)
            raise ProfileError('Unknown profile', 404)
        return self._mutate(fn)

    def delete(self, relay_id, pid):
        relay_id = _relay_id(relay_id)

        def fn(data):
            s = data.get(relay_id) or {}
            profiles = s.get('profiles') or []
            if not any(p['id'] == pid for p in profiles):
                raise ProfileError('Unknown profile', 404)
            s['profiles'] = [p for p in profiles if p['id'] != pid]
            if s.get('active') == pid:
                s['active'] = None
            if not s['profiles'] and not s.get('active') and s.get('device_edit') is not False:
                data.pop(relay_id, None)
            return True
        return self._mutate(fn)

    def mark_applied(self, relay_id, pid, dig):
        def fn(data):
            s = data.setdefault(relay_id, {'active': None, 'applied': None, 'profiles': []})
            s['active'] = pid
            s['applied'] = {'profile_id': pid, 'digest': dig, 'at': int(self.clock())} if pid else None
            return True
        return self._mutate(fn)

    def link_file(self, relay_id, pid, file, mtime, error=None):
        """Remember which custom UI file a profile comes from (custom_ui.py) and the file state last read."""
        def fn(data):
            for p in (data.get(relay_id) or {}).get('profiles') or []:
                if p['id'] == pid:
                    p.update(file=file, file_mtime=mtime)
                    if error:
                        p['file_error'] = error
                    else:
                        p.pop('file_error', None)
                    return copy.deepcopy(p)
            raise ProfileError('Unknown profile', 404)
        return self._mutate(fn)

    def set_live(self, relay_id, pid, live):
        def fn(data):
            for p in (data.get(relay_id) or {}).get('profiles') or []:
                if p['id'] == pid:
                    if live:
                        p['live'] = True
                    else:
                        p.pop('live', None)
                    return copy.deepcopy(p)
            raise ProfileError('Unknown profile', 404)
        return self._mutate(fn)

    def pending(self):
        """Relay ids with an active profile (fresh-boot restore candidates)."""
        return sorted(rid for rid, s in self._all().items() if isinstance(s, dict) and s.get('active'))


def _store(server):
    from src.runtime.state_store import StateStore
    st = StateStore.for_server(server)
    if st is None:
        raise ProfileError('No state store on this server', 409)
    return ProfileStore(st)


def _snapshot_devices(server):
    snap = getattr(server, 'fabric_snapshot', None)
    return snap.get('devices', []) if isinstance(snap, dict) else []


def _resolve(server, b):
    """Live device key for a saved button, or a ProfileError naming the device."""
    from src.runtime.api_v2 import router
    from src.runtime.routing import RouteError
    keys = {d.get('key') for d in _snapshot_devices(server)}
    for ref in (b.get('device'), b.get('device_key')):
        if not ref:
            continue
        if ref in keys:
            return ref
        try:
            return router(server).resolve_target(ref)
        except RouteError:
            continue
    raise ProfileError(f'"{b["label"]}": {b.get("device") or "its device"} is not found right now. '
                       'Run Discover on the Devices page, then send again.', 409)


def to_controls(server, buttons):
    from src.runtime.routing import SKILLS
    out = []
    for b in buttons:
        c = {'label': b['label'], 'skill_id': b['skill_id'], 'params': copy.deepcopy(b['params'])}
        target = _resolve(server, b) if SKILLS[b['skill_id']]['targeted'] else None
        if target:
            c['target'] = target
        if b.get('kind', 'button') != 'button':
            c['kind'] = b['kind']
        for k in LOOK_KEYS:
            if b.get(k) is not None:
                c[k] = b[k]
        if b.get('slider'):
            c['slider'] = dict(b['slider'])
        if b.get('off'):
            c['off'] = {'skill_id': b['off']['skill_id'], 'params': copy.deepcopy(b['off']['params'])}
            if SKILLS[b['off']['skill_id']]['targeted']:
                c['off']['target'] = target
        out.append(c)
    return out


def _set(server, rc, rid, controls, layout):
    body = {'relay_id': rid, 'controls': controls, 'consent': True}
    if layout:
        body['layout'] = layout
    return rc.set_controls(body)


def _forget_dashboard(server, relay_id):
    """The owner's latest choice wins on reconnect: stop restoring an older dashboard on this screen."""
    from src.runtime.state_store import StateStore
    st = StateStore.for_server(server)
    if st is None:
        return

    def change(d):
        last = (d.get('dashboards') or {}).get('last')
        if isinstance(last, dict):
            last.pop(relay_id, None)
    try:
        st._mutate(change)
    except Exception:  # noqa: BLE001 - best effort; the profile is already on the screen
        pass


def live_buttons(server, rc, relay_id):
    """What the screen shows now, as editable buttons when they are plain typed controls."""
    names = {d.get('key'): d.get('label') for d in _snapshot_devices(server)}
    rows = []
    for cid, c in (rc.grants.get(relay_id) or {}).items():
        editable = c.get('kind') not in ('manifest', 'skill')
        row = {'control_id': cid, 'label': c['label'], 'skill_id': c.get('skill_id'), 'editable': editable,
               'source': c.get('kind') or 'button'}
        if editable:
            key = c.get('target')
            row.update(device=names.get(key) or key, device_key=key, params=copy.deepcopy(c.get('params') or {}))
            if c.get('ui_kind', 'button') != 'button':
                row['kind'] = c['ui_kind']
            row.update({k: v for k, v in (c.get('look') or {}).items() if k in LOOK_KEYS})
            if c.get('slider'):
                row['slider'] = dict(c['slider'])
                row['params'].pop(c['slider']['param'], None)
            if c.get('off'):
                row['off'] = {'skill_id': c['off']['skill_id'], 'params': copy.deepcopy(c['off']['params'])}
        rows.append(row)
    return rows


# ---------- API ----------

def state(server):
    from src.runtime.api_v2 import remote_controls
    from src.runtime.routing import SKILLS
    store = _store(server)
    rc = remote_controls(server)
    screens = {}
    for rid, s in store.all().items():
        if isinstance(s, dict):
            screens[rid] = {'active': s.get('active'), 'applied': s.get('applied'), 'profiles': s.get('profiles') or [],
                            'device_edit': s.get('device_edit', True) is not False}
    for rid in set(rc.grants) | set(screens):
        screens.setdefault(rid, {'active': None, 'applied': None, 'profiles': [], 'device_edit': True})
    out = {}
    for rid, s in screens.items():
        live = live_buttons(server, rc, rid)
        for p in s['profiles']:
            p['digest'] = digest(p['buttons'], p.get('layout'))
        relay = (getattr(getattr(server, 'relays', None), 'relays', {}) or {}).get(rid) or {}
        out[rid] = dict(s, live=live, layout_v3=fabric_relay.CONTROLS_V3 in (relay.get('capabilities') or ()),
                        live_layout=rc.v3.get(rid))
    bindable = sorted(k for k in SKILLS if k not in NEVER_BIND)
    return {'screens': out, 'max_buttons': MAX_BUTTONS, 'max_buttons_legacy': fabric_relay.MAX_CONTROLS,
            'max_profiles': MAX_PROFILES, 'bindable_skills': bindable,
            'look': {'icons': list(fabric_relay.CONTROL_ICONS), 'colors': list(fabric_relay.CONTROL_COLORS),
                     'sizes': list(fabric_relay.CONTROL_SIZES), 'max_columns': fabric_relay.MAX_COLUMNS,
                     'max_section': fabric_relay.MAX_SECTION, 'max_pages': fabric_relay.MAX_PAGES,
                     'backgrounds': list(fabric_relay.THEME_BACKGROUNDS), 'densities': list(fabric_relay.THEME_DENSITIES),
                     'radius': list(fabric_relay.THEME_RADIUS)}}


def save(server, body):
    if not isinstance(body, dict) or set(body) - {'relay_id', 'profile_id', 'name', 'buttons', 'layout'}:
        raise ProfileError('Expected {relay_id, profile_id?, name, buttons, layout?}')
    buttons = check_buttons(server, body.get('buttons') or [])
    layout = check_layout(body.get('layout'))
    pid = body.get('profile_id')
    if pid is not None and not isinstance(pid, str):
        raise ProfileError('profile_id must be text')
    prof = _store(server).save(body.get('relay_id'), body.get('name'), buttons, pid, layout)
    prof['digest'] = digest(prof['buttons'], prof.get('layout'))
    return {'profile': prof}


def delete(server, body):
    if not isinstance(body, dict):
        raise ProfileError('Expected {relay_id, profile_id}')
    _store(server).delete(body.get('relay_id'), body.get('profile_id'))
    return {'deleted': body.get('profile_id')}


def apply(server, body):
    """Send a saved profile to its screen (owner consent required)."""
    from src.runtime.api_v2 import remote_controls
    if not isinstance(body, dict) or body.get('consent') is not True:
        raise ProfileError('consent: true is required')
    rid = _relay_id(body.get('relay_id'))
    store = _store(server)
    prof = store.get(rid, body.get('profile_id'))
    buttons = check_buttons(server, prof['buttons'])     # the catalog may have changed since saving
    layout = check_layout(prof.get('layout'))
    controls = to_controls(server, buttons)
    result = _set(server, remote_controls(server), rid, controls, layout)
    store.mark_applied(rid, prof['id'], digest(buttons, layout))
    _forget_dashboard(server, rid)
    from src.runtime import custom_ui
    custom_ui.push_palette(server, rid)         # what the screen may add in its own editor
    return {'applied': prof['id'], 'name': prof['name'], 'buttons': len(controls), 'state': result}


def capture(server, body):
    """Copy what the screen shows now (for example controls an AI proposal installed) into a new profile."""
    from src.runtime.api_v2 import remote_controls
    if not isinstance(body, dict):
        raise ProfileError('Expected {relay_id, name}')
    rid = _relay_id(body.get('relay_id'))
    live = live_buttons(server, remote_controls(server), rid)
    if not live:
        raise ProfileError('This screen shows no buttons right now')
    plain = [b for b in live if b['editable']]
    if not plain:
        raise ProfileError('The buttons on this screen come from an approved plan or a saved skill and cannot be copied; '
                           'build a profile with the same actions instead')
    buttons = check_buttons(server, [{k: b[k] for k in BUTTON_KEYS if b.get(k) is not None} for b in plain])
    rc = remote_controls(server)
    layout = check_layout(rc.v3.get(rid))
    prof = _store(server).save(rid, body.get('name') or 'On screen now', buttons, layout=layout)
    prof['digest'] = digest(prof['buttons'], prof.get('layout'))
    return {'profile': prof, 'skipped': len(live) - len(plain)}


def clear(server, body):
    """Remove every button from a screen. Saved profiles stay."""
    from src.runtime.api_v2 import remote_controls
    if not isinstance(body, dict) or body.get('consent') is not True:
        raise ProfileError('consent: true is required')
    rid = _relay_id(body.get('relay_id'))
    result = remote_controls(server).set_controls({'relay_id': rid, 'controls': [], 'consent': True})
    try:
        _store(server).mark_applied(rid, None, None)
    except ProfileError:
        pass
    _forget_dashboard(server, rid)
    return {'cleared': rid, 'state': result}


def restore_active(server, rc, relay_id):
    """Reconnect hook: a screen with no buttons gets its active profile back. Never raises."""
    try:
        if rc.grants.get(relay_id):
            return None
        store = _store(server)
        s = store.screen(relay_id)
        if not s['active']:
            return None
        prof = store.get(relay_id, s['active'])
        controls = to_controls(server, check_buttons(server, prof['buttons']))
        _set(server, rc, relay_id, controls, check_layout(prof.get('layout')))
        from src.runtime import custom_ui
        custom_ui.push_palette(server, relay_id)
        return prof['id']
    except Exception:  # noqa: BLE001 - a failed restore leaves the screen empty, the owner re-sends
        return None


def pending(server):
    try:
        return _store(server).pending()
    except Exception:  # noqa: BLE001
        return []
