"""Drive the CrowPanel ESP32 agent (Wi-Fi/TCP, agent_id CROWPANEL-43) from the
server's generic WindowsBridge master.

Composition, not subclassing: the master stays a plain WindowsBridge (its
FLATTEN_PARAMS wire format is what PC agents expect). Panel RPCs go through a
thin shim that reuses the CrowPanel adapter validators and sends nested
params via bridge._send — the firmware reads the params object, exactly as in
the December USB bench where the generic WindowsBridge drove panel.set_tiles.

PanelLoop binds tiles to live fabric state: initial push on connect, tap
events executed through the Executor (panel-originated actions use
consent=True, same precedent as the ESPHome hub bridge: physical possession
of the panel; note the shared-PSK trust boundary), state refresh every 5 s.
The supervisor restarts the loop when the connected device loses the panel,
when the loop thread dies (capped exponential backoff), or when the selected
device set changes (3-tick debounce). It never runs two loops at once.
"""
import logging
import re
import threading
import time
import unicodedata

from ..adapters.crowpanel import (
    MAX_DEVICES,
    MAX_TILES,
    PanelLoop,
    _validate_devices,
    _validate_state,
    _validate_status,
    _validate_tile_id,
    _validate_tiles,
    _validate_title,
)
from ..adapters.windows_bridge import CALL_TIMEOUT, BridgeUnavailable
from .crowpanel_bridge import _device_actions, _normalize_devices, _normalize_exec_result

_log = logging.getLogger(__name__)

PANEL_AGENT_IDS = ('CROWPANEL-43',)
TITLE = 'OpenBridge'
REFRESH_S = 5.0

# Tap actions allowed from the physical panel: fast, bounded, reversible
# controls only. Scans/reports/host actions are deliberately excluded.
TAP_PRIMITIVES = frozenset({'ha_set', 'fan_speed', 'tv_wake', 'tv_sleep',
                            'esphome_light_setting', 'media_command', 'tuya_command'})
_OFF_PARAMS = {'off', 'turn_off', 'stop', 'pause', 'sleep'}
_ON_PARAMS = {'on', 'turn_on', 'play', 'open', 'wake'}


class _PanelShim:
    """PanelLoop-facing facade over the generic WindowsBridge (_send, nested params)."""

    def __init__(self, bridge):
        self._bridge = bridge

    def set_tiles(self, title, tiles):
        return self._bridge._send('panel.set_tiles', {
            'title': _validate_title(title),
            'tiles': _validate_tiles(tiles),
        }, CALL_TIMEOUT)

    def set_state(self, tile_id, state, state_class=None, meta=None):
        params = {
            'id': _validate_tile_id(tile_id),
            'state': _validate_state(state),
        }
        if state_class is not None:
            params['state_class'] = state_class
        if meta is not None:
            params['meta'] = meta
        return self._bridge._send('panel.set_state', params, CALL_TIMEOUT)

    def poll(self):
        res = self._bridge._send('panel.poll', {}, CALL_TIMEOUT)
        events = res.get('events') if isinstance(res, dict) else None
        return [e for e in events if isinstance(e, dict)] if isinstance(events, list) else []

    def status(self, text):
        return self._bridge._send('panel.status', {'text': _validate_status(text)}, CALL_TIMEOUT)

    def set_devices(self, title, devices):
        return self._bridge._send('panel.set_devices', {
            'title': _validate_title(title),
            'devices': _validate_devices(devices),
        }, CALL_TIMEOUT)

    def info(self):
        return self._bridge._send('panel.info', {}, CALL_TIMEOUT)


_TOGGLE_PRIMS = frozenset({'ha_set', 'tuya_command', 'esphome_light_setting', 'fan_speed'})
_GENERIC_NOISE = frozenset({'ble advertiser', 'unknown', 'unknown device', 'ble device'})
_KIND_FR = {
    'light': 'Lumière', 'lamp': 'Lumière', 'switch': 'Interrupteur', 'plug': 'Prise',
    'tv': 'TV', 'media': 'Média', 'media_player': 'Média', 'sensor': 'Capteur',
    'router': 'Routeur', 'phone': 'Téléphone', 'android': 'Téléphone', 'pc': 'PC',
    'vacuum': 'Aspirateur', 'robot': 'Aspirateur', 'climate': 'Thermostat',
    'thermostat': 'Thermostat', 'fan': 'Ventilateur', 'cover': 'Volet',
    'ble': 'Bluetooth', 'iot': 'Appareil', 'unknown': 'Appareil', '': 'Appareil',
}
_SOURCE_FR = [
    ('tuya', 'Tuya'), ('home_assistant', 'Home Assistant'), ('zigbee', 'Zigbee'),
    ('esphome', 'ESPHome'), ('upnp', 'UPnP'), ('ssdp', 'UPnP'), ('freebox', 'Freebox'),
    ('android', 'Android'), ('mdns', 'Réseau local'),
]
_CAT_BONUS = {'light': 8, 'switch': 8, 'plug': 8, 'lamp': 8, 'tv': 7, 'vacuum': 6,
              'robot': 6, 'media': 5, 'media_player': 5, 'sensor': 4, 'router': 3,
              'phone': 3, 'android': 3, 'pc': 3, 'iot': 1, 'ble': 0, 'unknown': 0}


def _fold_name(name):
    text = unicodedata.normalize('NFKD', str(name or ''))
    text = ''.join(c for c in text if not unicodedata.combining(c))
    text = re.sub(r'[^a-z0-9]+', ' ', text.lower()).strip()
    return re.sub(r'\s+', ' ', text)


def _rep_name(dev):
    return str(dev.get('name') or dev.get('label') or _device_key(dev))


def _fact_map(dev):
    """Fact/observation name (lowercase) -> raw value, from facts dict or observations list."""
    out = {}
    facts = dev.get('facts')
    if isinstance(facts, dict):
        for k, v in facts.items():
            out[str(k).lower()] = v.get('value', v.get('state')) if isinstance(v, dict) else v
    obs = dev.get('observations')
    if isinstance(obs, (list, tuple)):
        for o in obs:
            if isinstance(o, dict):
                k = str(o.get('finding') or o.get('key') or o.get('name') or '').lower()
                if k and k not in out:
                    out[k] = o.get('value', o.get('state'))
    return out


_SENSOR_SPECS = [
    (('temp',), '°C', 1),
    (('co2',), ' ppm', 0),
    (('pm2.5', 'pm25', 'pm_25'), ' µg/m³', 0),
    (('humid',), ' % HR', 0),
    (('power', 'watt'), ' W', 0),
    (('batter',), ' %', 0),
]


def _sensor_measures(dev):
    """Formatted sensor measures, best first (e.g. ['21.5 °C', '48 % HR'])."""
    facts = _fact_map(dev)
    out = []
    for needles, unit, dec in _SENSOR_SPECS:
        for k, v in facts.items():
            if any(nd in k for nd in needles) and isinstance(v, (int, float)) and not isinstance(v, bool):
                out.append(f"{float(v):.{dec}f}{unit}")
                break
    return out


def _strong_ids(dev):
    out = set()
    raw = dev.get('identifiers')
    if isinstance(raw, dict):
        for k, v in raw.items():
            if v:
                out.add((str(k).lower(), str(v).strip().lower()))
    for field in ('identifier', 'upnp_udn', 'mac', 'serial', 'tuya_id', 'ha_entity_id', 'ha_entity'):
        v = dev.get(field)
        if v:
            out.add((field, str(v).strip().lower()))
    return out


def _is_noise_entry(dev):
    cat = str(dev.get('category') or dev.get('kind') or '').lower()
    if cat != 'ble' and _fold_name(_rep_name(dev)) not in _GENERIC_NOISE:
        return False
    prims = {a.get('primitive_id') for a in _device_actions(dev)}
    return not (prims & TAP_PRIMITIVES)


def _dedupe_groups(devices):
    """Group duplicate fabric entries: possibly_same_as union-find, shared strong
    identifiers, then anonymous BLE noise folded by normalized name."""
    n = len(devices)
    parent = list(range(n))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    by_key = {}
    for i, d in enumerate(devices):
        k = _device_key(d)
        if k:
            by_key[k] = i
    seen_ids = {}
    for i, d in enumerate(devices):
        for other in (d.get('possibly_same_as') or []):
            j = by_key.get(str(other).strip())
            if j is not None:
                union(i, j)
        for ident in _strong_ids(d):
            if ident in seen_ids:
                union(i, seen_ids[ident])
            else:
                seen_ids[ident] = i
    groups = {}
    for i in range(n):
        groups.setdefault(find(i), []).append(devices[i])
    merged = []
    noise = {}
    for g in groups.values():
        if len(g) > 1 or not _is_noise_entry(g[0]):
            merged.append(g)
        else:
            noise.setdefault(_fold_name(_rep_name(g[0])), []).append(g[0])
    for members in noise.values():
        merged.append(members)
    return merged


def _rep_score(dev):
    prims = {a.get('primitive_id') for a in _device_actions(dev)}
    score = 0
    if prims & _TOGGLE_PRIMS:
        score += 40
    if prims & {'tv_wake', 'tv_sleep'}:
        score += 30
    if 'media_command' in prims:
        score += 20
    if _sensor_measures(dev):
        score += 10
    cat = str(dev.get('category') or dev.get('kind') or '').lower()
    name = _rep_name(dev)
    descriptive = len(name) + (0 if (name.isupper() and len(name) <= 6) else 4)
    return (score, _CAT_BONUS.get(cat, 2), descriptive)


def _group_representative(group):
    best = max(group, key=_rep_score)
    merged = dict(best)
    merged['_members'] = list(group)
    facts = {}
    verified = {}
    for member in sorted(group, key=_rep_score, reverse=True):
        raw = member.get('facts')
        if isinstance(raw, dict):
            for k, v in raw.items():
                if k not in facts:
                    facts[k] = v
                if isinstance(v, dict) and v.get('verified') and k not in verified:
                    verified[k] = v
    facts.update(verified)
    if facts:
        merged['facts'] = facts
    return merged


def _group_actions(group):
    """[(action, target_key)] union over members, representative first."""
    out = []
    seen = set()
    ordered = sorted(group, key=_rep_score, reverse=True)
    for member in ordered:
        mkey = _device_key(member)
        for act in _device_actions(member):
            sig = (act.get('primitive_id'), mkey, str(sorted((act.get('params') or {}).items())))
            if sig not in seen:
                seen.add(sig)
                out.append((act, mkey))
    return out


def _group_tier(rep):
    group = rep.get('_members') or [rep]
    prims = {a.get('primitive_id') for a, _k in _group_actions(group)}
    if prims & _TOGGLE_PRIMS:
        return 0
    if prims & {'tv_wake', 'tv_sleep', 'media_command'}:
        return 1
    cat = str(rep.get('category') or rep.get('kind') or '').lower()
    if cat == 'sensor' or _sensor_measures(rep):
        return 2
    if cat in ('router', 'phone', 'android', 'pc'):
        return 3
    if _is_noise_entry(rep):
        return 5
    return 4


def _read_snapshot(server):
    """Prefer live fabric_registry.snapshot(), falling back to cached fabric_snapshot."""
    reg = getattr(server, 'fabric_registry', None)
    snap_fn = getattr(reg, 'snapshot', None)
    if callable(snap_fn):
        lock = getattr(server, 'fabric_lock', None)
        reg_snap = None
        try:
            if lock is not None:
                if lock.acquire(blocking=True, timeout=1.0):
                    try:
                        reg_snap = snap_fn()
                    finally:
                        lock.release()
            else:
                reg_snap = snap_fn()
        except Exception:
            _log.debug('crowpanel registry snapshot read failed; using fallback', exc_info=True)
            reg_snap = None
        if _normalize_devices(reg_snap):
            return reg_snap
    return getattr(server, 'fabric_snapshot', None)


def _refresh_server_snapshot(server):
    """Sync server.fabric_snapshot from fabric_registry after state-changing actions."""
    reg = getattr(server, 'fabric_registry', None)
    snap_fn = getattr(reg, 'snapshot', None)
    if not callable(snap_fn):
        return
    lock = getattr(server, 'fabric_lock', None)
    try:
        if lock is not None:
            if not lock.acquire(blocking=True, timeout=1.0):
                return
            try:
                snap = snap_fn()
                if snap:
                    server.fabric_snapshot = snap
            finally:
                lock.release()
        else:
            snap = snap_fn()
            if snap:
                server.fabric_snapshot = snap
    except Exception:
        _log.debug('crowpanel snapshot refresh failed', exc_info=True)


def _fresh_group(server, rep_key):
    devices = _normalize_devices(_read_snapshot(server))
    for group in _dedupe_groups(devices):
        if any(_device_key(m) == rep_key for m in group):
            return _group_representative(group)
    return None


def _selected_devices(server, limit=MAX_TILES, for_tiles=True):
    snap = _read_snapshot(server)
    devices = _normalize_devices(snap)
    reps = []
    for group in _dedupe_groups(devices):
        rep = _group_representative(group)
        if len(group) > 1 and all(_is_noise_entry(m) for m in group):
            rep = dict(rep)
            rep['name'] = f"{_rep_name(rep)} (×{len(group)})"[:36]
            rep['_members'] = group
        reps.append(rep)
    reps.sort(key=lambda r: (_group_tier(r), _fold_name(_rep_name(r)), _device_key(r)))
    if for_tiles:
        reps = [r for r in reps if _group_tier(r) < 5]
    return reps[:limit]


def _device_key(dev):
    return str(dev.get('key') or dev.get('device_key') or dev.get('id') or '').strip()


def _find_device(server, key):
    for dev in _normalize_devices(_read_snapshot(server)):
        if _device_key(dev) == key:
            return dev
    return None


_TILE_FR = {
    'on': 'ALLUMÉ', 'online': 'ALLUMÉ', 'active': 'ALLUMÉ',
    'off': 'ÉTEINT', 'offline': 'ÉTEINT',
    'busy': 'EN COURS...', 'pending': 'EN COURS...',
    'error': 'ERREUR', 'ready': 'PRÊT', 'unknown': 'INCONNU',
    'playing': 'EN LECTURE', 'play': 'EN LECTURE',
    'open': 'OUVERT', 'closed': 'FERMÉ',
    'locked': 'VERROUILLÉ', 'unlocked': 'DÉVERROUILLÉ',
}


def _class_of(text):
    t = str(text or '').strip()
    if t in ('ALLUMÉ', 'EN LECTURE', 'OUVERT', 'DÉVERROUILLÉ'):
        return 'on'
    if t in ('ÉTEINT', 'EN VEILLE', 'FERMÉ', 'VERROUILLÉ', 'HORS LIGNE'):
        return 'off'
    if t.startswith('EN COURS'):
        return 'busy'
    if t in ('ERREUR', 'INJOIGNABLE'):
        return 'error'
    if t in ('INCONNU', ''):
        return 'unknown'
    return 'info'


def _device_display_state(dev):
    """(text, state_class): real state from verified facts first, never a fake default."""
    if not isinstance(dev, dict):
        return 'INCONNU', 'unknown'
    cat = str(dev.get('category') or dev.get('kind') or '').lower()
    facts = _fact_map(dev)
    for fk in ('switch_1', 'power', 'playing', 'ha_state', 'state', 'on'):
        if fk not in facts:
            continue
        v = facts[fk]
        if isinstance(v, bool):
            if fk == 'playing':
                return ('EN LECTURE', 'on') if v else ('EN PAUSE', 'info')
            return ('ALLUMÉ', 'on') if v else ('ÉTEINT', 'off')
        sv = str(v).strip().lower()
        if sv in ('true', '1'):
            return ('ALLUMÉ', 'on')
        if sv in ('false', '0'):
            return ('ÉTEINT', 'off')
        if sv in _TILE_FR and sv != 'ready':
            text = _TILE_FR[sv]
            return text, _class_of(text)
    measures = _sensor_measures(dev)
    if measures:
        return measures[0][:20], 'info'
    raw = str(dev.get('status') or dev.get('state') or '').replace('\x00', '').strip()
    if raw and raw.lower() != 'ready':
        text = _TILE_FR.get(raw.lower(), raw[:20])
        return text, _class_of(text)
    if cat in ('router', 'phone', 'android', 'pc'):
        return 'EN LIGNE', 'info'
    return 'INCONNU', 'unknown'


def _tile_state(server, key, dev=None):
    if dev is None:
        dev = _find_device(server, key)
    if dev is None:
        return 'INCONNU'
    return _device_display_state(dev)[0]


def _canonical_state(raw):
    # Legacy helper kept for compatibility: maps a raw/FR word to a device-row class.
    if isinstance(raw, dict):
        return _device_display_state(raw)[1]
    return _class_of(_TILE_FR.get(str(raw or '').strip().lower(), str(raw or '')))


def _kind_fr(dev):
    cat = str(dev.get('category') or dev.get('kind') or '').lower()
    return _KIND_FR.get(cat, 'Appareil')


def _meta_for(dev, controllable):
    measures = _sensor_measures(dev)
    if len(measures) > 1:
        return measures[1][:20]
    hay = ' '.join(str(dev.get(k) or '') for k in ('adapter', 'protocol', 'source', 'profile')).lower()
    for needle, label in _SOURCE_FR:
        if needle in hay:
            return label
    return '' if controllable else 'Info'


def _device_rows(server, devices):
    rows = []
    seen = set()
    for dev in devices:
        key = _device_key(dev)
        try:
            tid = _validate_tile_id(key)
        except Exception:
            continue
        if tid in seen:
            continue
        seen.add(tid)
        group = dev.get('_members') or [dev]
        controllable = any(a.get('primitive_id') in TAP_PRIMITIVES for a, _k in _group_actions(group))
        text, cls = _device_display_state(dev)
        meta = _meta_for(dev, controllable)
        kind_text = _kind_fr(dev) + (f' · {meta}' if meta else '')
        rows.append({
            'id': tid,
            'name': _rep_name(dev).replace('\x00', '')[:36],
            'kind': kind_text[:40],
            'detail': text[:48],
            'state': cls,
            'meta': meta[:24],
            'controllable': controllable,
        })
    return rows


def _tap_marker(action):
    params = action.get('params') or {}
    return str(params.get('action') or params.get('command') or params.get('value') or '').strip().lower()


def _choose_tap_entry(pairs, current_state):
    candidates = [(a, k) for a, k in pairs if a.get('primitive_id') in TAP_PRIMITIVES]
    if not candidates:
        return None
    tv = [e for e in candidates if e[0].get('primitive_id') in ('tv_wake', 'tv_sleep')]
    if tv:
        candidates = tv
    cur = str(current_state or '').strip().lower()

    def _wants_off(entry):
        a = entry[0]
        return a.get('primitive_id') == 'tv_sleep' or _tap_marker(a) in _OFF_PARAMS

    def _wants_on(entry):
        a = entry[0]
        return a.get('primitive_id') == 'tv_wake' or _tap_marker(a) in _ON_PARAMS

    if cur in ('on', 'online', 'playing', 'open', 'unlocked',
               'allumé', 'en ligne', 'en lecture', 'ouvert', 'déverrouillé'):
        for e in candidates:
            if _wants_off(e):
                return e
    else:
        for e in candidates:
            if _wants_on(e):
                return e
    return candidates[0]


def _choose_tap_action(actions, current_state):
    chosen = _choose_tap_entry([(a, None) for a in actions], current_state)
    return chosen[0] if chosen else None


def _default_tap_executor(server):
    from . import api_v2
    return api_v2.executor(server)


def _verified_exec_display(raw):
    """Extract (text, state_class) from a VERIFIED executor 'after' payload, or None."""
    if isinstance(raw, dict):
        state = str(raw.get('state') or '').upper()
        after = raw.get('after')
    else:
        state = str(getattr(raw, 'state', '') or '').upper()
        after = getattr(raw, 'after', None)
    if state != 'VERIFIED' or after is None:
        return None
    if isinstance(after, bool):
        return ('ALLUMÉ', 'on') if after else ('ÉTEINT', 'off')
    if isinstance(after, dict):
        for fk in ('switch_1', 'power', 'playing', 'ha_state', 'state', 'on', 'value'):
            if fk not in after:
                continue
            v = after[fk]
            if isinstance(v, dict):
                v = v.get('value', v.get('state'))
            if isinstance(v, bool):
                if fk == 'playing':
                    return ('EN LECTURE', 'on') if v else ('EN PAUSE', 'info')
                return ('ALLUMÉ', 'on') if v else ('ÉTEINT', 'off')
            sv = str(v).strip().lower()
            if sv in ('true', '1'):
                return ('ALLUMÉ', 'on')
            if sv in ('false', '0'):
                return ('ÉTEINT', 'off')
            if sv in _TILE_FR and sv != 'ready':
                text = _TILE_FR[sv]
                return text, _class_of(text)
    return None


def build_bindings(server, devices, tap_executor=None, shim=None):
    bindings = []
    for dev in devices:
        key = _device_key(dev)
        if not key:
            continue
        try:
            tid = _validate_tile_id(key)
        except Exception:
            continue
        label = _rep_name(dev).replace('\x00', '')[:36]
        group0 = dev.get('_members') or [dev]
        controllable = any(a.get('primitive_id') in TAP_PRIMITIVES for a, _k in _group_actions(group0))

        def _fresh(k=key, fallback=dev):
            return _fresh_group(server, k) or fallback

        def get_state(k=key, fallback=dev):
            return _device_display_state(_fresh(k, fallback))[0]

        def get_state_class(k=key, fallback=dev):
            return _device_display_state(_fresh(k, fallback))[1]

        def on_tap(k=key, tid=tid, shim=shim, tap_executor=tap_executor, fallback=dev):
            current = _fresh(k, fallback)
            group = current.get('_members') or [current]
            cur_text, _cur_class = _device_display_state(current)
            chosen = _choose_tap_entry(_group_actions(group), cur_text)
            if chosen is None:
                return cur_text
            action, target_key = chosen
            if shim is not None:
                try:
                    shim.set_state(tid, 'EN COURS...', state_class='busy')
                except Exception:
                    _log.debug('crowpanel busy indicator failed', exc_info=True)
            ex = tap_executor if tap_executor is not None else _default_tap_executor(server)
            raw = ex.execute(action['primitive_id'], target_key or k,
                             action.get('params') or {}, consent=True)
            res = _normalize_exec_result(raw)
            exec_state = str(res.get('state') or '').upper()
            if not res.get('ok') or exec_state == 'REVERTED':
                return 'ERREUR'
            _refresh_server_snapshot(server)
            after_text, _after_class = _device_display_state(_fresh(k, fallback))
            verified = _verified_exec_display(raw)
            if after_text != cur_text and after_text != 'INCONNU':
                return after_text
            if verified is not None:
                return verified[0]
            if exec_state == 'EXECUTED_UNVERIFIED':
                return after_text
            if after_text != 'INCONNU':
                return after_text
            prim = action.get('primitive_id') or ''
            marker = _tap_marker(action)
            if prim == 'tv_sleep' or marker in ('turn_off', 'off', 'sleep', 'stop'):
                return 'ÉTEINT'
            if prim == 'tv_wake' or marker in ('turn_on', 'on', 'wake', 'open', 'play'):
                return 'ALLUMÉ'
            if marker == 'pause':
                return 'EN PAUSE'
            return cur_text

        bindings.append({
            'id': tid, 'label': label, 'get_state': get_state,
            'get_state_class': get_state_class, 'on_tap': on_tap,
            'kind': _kind_fr(dev)[:16],
            'meta': _meta_for(dev, controllable)[:20],
            'controllable': controllable,
        })
    return bindings


class PanelDriver:
    """Supervisor: keeps one PanelLoop running while the panel holds the bridge slot."""

    def __init__(self, server, bridge, tick_s=1.0, panel_agent_ids=PANEL_AGENT_IDS, tap_executor=None):
        self.server = server
        self.bridge = bridge
        self.tick_s = float(tick_s)
        self._panel_ids = frozenset(panel_agent_ids or ())
        self._tap_executor = tap_executor
        self._stop = threading.Event()
        self._thread = None
        self._loop_thread = None
        self._loop_stop = None
        self._loop_keys = None
        self._pending_keys = None
        self._pending_ticks = 0
        self._backoff_until = 0.0
        self._backoff_s = 1.0
        self._shim = None
        self._row_tap = {}
        self._rows_sig = None

    def start(self):
        if self._thread is not None and self._thread.is_alive():
            return self
        self._stop.clear()
        self._thread = threading.Thread(target=self._supervise, daemon=True, name='crowpanel-panel-driver')
        self._thread.start()
        return self

    def stop(self):
        self._stop.set()
        self._request_loop_stop()
        t = self._thread
        if t is not None and t is not threading.current_thread():
            t.join(timeout=5.0)

    # -- supervisor ------------------------------------------------------
    def _supervise(self):
        last_warn_at = None
        while not self._stop.wait(self.tick_s):
            try:
                self._tick()
                last_warn_at = None
            except Exception:
                now = time.monotonic()
                if last_warn_at is None or (now - last_warn_at) >= 60.0:
                    _log.warning('crowpanel panel driver tick failed', exc_info=True)
                    last_warn_at = now

    def _panel_present(self):
        hello = getattr(self.bridge, 'hello', None)   # snapshot once per tick (TOCTOU-safe)
        if not hello:
            return False
        try:
            connected = bool(self.bridge.connected())
        except Exception:
            return False
        return connected and str(hello.get('agent_id') or '') in self._panel_ids

    def _current_keys(self):
        try:
            return tuple(_device_key(d) for d in _selected_devices(self.server) if _device_key(d))
        except Exception:
            return None

    def _tick(self):
        loop_alive = self._loop_thread is not None and self._loop_thread.is_alive()
        if not self._panel_present():
            self._pending_keys = None
            self._pending_ticks = 0
            self._backoff_s = 1.0
            if loop_alive:
                self._request_loop_stop()
            elif self._loop_thread is not None:
                self._loop_thread = None
                self._loop_stop = None
                self._loop_keys = None
            return

        if self._loop_thread is not None and not loop_alive:
            self._loop_thread = None
            self._loop_stop = None
            self._loop_keys = None

        if loop_alive:
            keys = self._current_keys()
            if keys is not None and keys != self._loop_keys:
                if keys == self._pending_keys:
                    self._pending_ticks += 1
                else:
                    self._pending_keys = keys
                    self._pending_ticks = 1
                if self._pending_ticks >= 3:
                    self._pending_keys = None
                    self._pending_ticks = 0
                    self._loop_keys = None
                    self._request_loop_stop()
            else:
                self._pending_keys = None
                self._pending_ticks = 0
                self._push_rows_if_changed()
            return

        if time.monotonic() < self._backoff_until:
            return
        self._start_loop()

    def _request_loop_stop(self):
        if self._loop_stop is not None:
            self._loop_stop.set()

    def _start_loop(self):
        devices = _selected_devices(self.server)
        rows_devices = _selected_devices(self.server, limit=MAX_DEVICES, for_tiles=False)
        shim = _PanelShim(self.bridge)
        self._shim = shim
        try:
            rows = _device_rows(self.server, rows_devices)
            shim.set_devices('Appareils', rows)
            self._rows_sig = tuple((r['id'], r['state'], r['detail'], r['kind']) for r in rows)
        except BridgeUnavailable:
            _log.debug('crowpanel set_devices push failed (loop will retry on restart)', exc_info=True)
        row_bindings = build_bindings(self.server, rows_devices,
                                      tap_executor=self._tap_executor, shim=shim)
        self._row_tap = {b['id']: b['on_tap'] for b in row_bindings}
        bindings = build_bindings(self.server, devices, tap_executor=self._tap_executor, shim=shim)
        if not bindings:
            self._backoff_until = time.monotonic() + 2.0
            return
        loop = PanelLoop(shim, TITLE, bindings, refresh_s=REFRESH_S,
                         device_handler=self._on_device_tap)
        stop = threading.Event()
        self._loop_stop = stop
        self._loop_keys = tuple(b['id'] for b in bindings)
        self._pending_keys = None
        self._pending_ticks = 0
        t = threading.Thread(target=self._run_loop, args=(loop, stop), daemon=True,
                             name='crowpanel-panel-loop')
        self._loop_thread = t
        t.start()
        _log.info('crowpanel panel driver: pushing %d device tiles', len(bindings))

    def _on_device_tap(self, tid):
        fn = (self._row_tap or {}).get(tid)
        if fn is None:
            return
        try:
            returned = fn()
        except Exception:
            _log.debug('crowpanel device tap failed', exc_info=True)
            return
        if returned and self._shim is not None:
            try:
                self._shim.set_state(tid, returned, state_class=_class_of(returned))
            except Exception:
                _log.debug('crowpanel result indicator failed', exc_info=True)

    def _push_rows_if_changed(self):
        if self._shim is None:
            return
        try:
            rows = _device_rows(self.server, _selected_devices(
                self.server, limit=MAX_DEVICES, for_tiles=False))
        except Exception:
            return
        sig = tuple((r['id'], r['state'], r['detail'], r['kind']) for r in rows)
        if sig == self._rows_sig:
            return
        try:
            self._shim.set_devices('Appareils', rows)
            self._rows_sig = sig
        except BridgeUnavailable:
            _log.debug('crowpanel set_devices refresh failed', exc_info=True)

    def _run_loop(self, loop, stop):
        try:
            loop.run(stop)
        except BridgeUnavailable:
            pass
        except Exception:
            _log.debug('crowpanel panel loop ended with error', exc_info=True)
        if stop.is_set():
            self._backoff_s = 1.0
            self._backoff_until = 0.0
        else:
            _log.warning('crowpanel panel loop ended unexpectedly: %s', loop.last_error)
            self._backoff_until = time.monotonic() + self._backoff_s
            self._backoff_s = min(15.0, self._backoff_s * 2)
