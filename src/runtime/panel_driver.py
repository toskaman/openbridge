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
import threading
import time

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
from .crowpanel_bridge import _device_actions, _device_priority, _normalize_devices, _normalize_exec_result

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

    def set_state(self, tile_id, state):
        return self._bridge._send('panel.set_state', {
            'id': _validate_tile_id(tile_id),
            'state': _validate_state(state),
        }, CALL_TIMEOUT)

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


def _selected_devices(server, limit=MAX_TILES):
    snap = getattr(server, 'fabric_snapshot', None)
    devices = _normalize_devices(snap)
    devices.sort(key=_device_priority)
    return devices[:limit]


def _device_key(dev):
    return str(dev.get('key') or dev.get('device_key') or dev.get('id') or '').strip()


def _find_device(server, key):
    for dev in _normalize_devices(getattr(server, 'fabric_snapshot', None)):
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


def _tile_state(server, key):
    dev = _find_device(server, key)
    if dev is None:
        return 'INCONNU'
    raw = str(dev.get('status') or dev.get('state') or 'ready').replace('\x00', '')
    return _TILE_FR.get(raw.strip().lower(), raw[:16])


def _canonical_state(raw):
    word = str(raw or '').strip().lower()
    if word in ('on', 'online', 'active', 'playing', 'play', 'open', 'ready', 'unlocked'):
        return 'online'
    if word in ('off', 'offline', 'closed', 'locked'):
        return 'offline'
    if word in ('busy', 'pending'):
        return 'busy'
    if word == 'error':
        return 'error'
    return 'unknown'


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
        raw_status = str(dev.get('status') or dev.get('state') or '')
        rows.append({
            'id': tid,
            'name': str(dev.get('name') or dev.get('label') or key).replace('\x00', '')[:24],
            'kind': str(dev.get('category') or dev.get('kind') or '').replace('\x00', '')[:12],
            'detail': _tile_state(server, key),
            'state': _canonical_state(raw_status),
        })
    return rows


def _choose_tap_action(actions, current_state):
    candidates = [a for a in actions if a.get('primitive_id') in TAP_PRIMITIVES]
    if not candidates:
        return None
    cur = str(current_state or '').strip().lower()

    def _wants_off(a):
        params = a.get('params') or {}
        marker = str(params.get('action') or params.get('value') or '').strip().lower()
        return a.get('primitive_id') == 'tv_sleep' or marker in _OFF_PARAMS

    def _wants_on(a):
        params = a.get('params') or {}
        marker = str(params.get('action') or params.get('value') or '').strip().lower()
        return a.get('primitive_id') == 'tv_wake' or marker in _ON_PARAMS

    if cur in ('on', 'online', 'playing', 'open', 'unlocked',
               'allumé', 'en ligne', 'en lecture', 'ouvert', 'déverrouillé', 'prêt'):
        for a in candidates:
            if _wants_off(a):
                return a
    else:
        for a in candidates:
            if _wants_on(a):
                return a
    return candidates[0]


def _default_tap_executor(server):
    from . import api_v2
    return api_v2.executor(server)


def build_bindings(server, devices, tap_executor=None):
    bindings = []
    for dev in devices:
        key = _device_key(dev)
        if not key:
            continue
        try:
            tid = _validate_tile_id(key)
        except Exception:
            continue
        label = str(dev.get('name') or dev.get('label') or key).replace('\x00', '')[:24]

        def get_state(k=key):
            return _tile_state(server, k)

        def on_tap(k=key):
            current = _find_device(server, k)
            if current is None:
                return None
            action = _choose_tap_action(_device_actions(current), _tile_state(server, k))
            if action is None:
                return None
            ex = tap_executor if tap_executor is not None else _default_tap_executor(server)
            res = _normalize_exec_result(
                ex.execute(action['primitive_id'], k, action.get('params') or {}, consent=True))
            text = (res.get('message') or res.get('state') or '').strip()
            return text[:16] or None

        bindings.append({'id': tid, 'label': label, 'get_state': get_state, 'on_tap': on_tap})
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
        while not self._stop.wait(self.tick_s):
            try:
                self._tick()
            except Exception:
                _log.debug('crowpanel panel driver tick failed', exc_info=True)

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
            return

        if time.monotonic() < self._backoff_until:
            return
        self._start_loop()

    def _request_loop_stop(self):
        if self._loop_stop is not None:
            self._loop_stop.set()

    def _start_loop(self):
        devices = _selected_devices(self.server)
        bindings = build_bindings(self.server, devices, tap_executor=self._tap_executor)
        if not bindings:
            self._backoff_until = time.monotonic() + 2.0
            return
        shim = _PanelShim(self.bridge)
        try:
            shim.set_devices('Appareils', _device_rows(
                self.server, _selected_devices(self.server, limit=MAX_DEVICES)))
        except BridgeUnavailable:
            _log.debug('crowpanel set_devices push failed (loop will retry on restart)', exc_info=True)
        loop = PanelLoop(shim, TITLE, bindings, refresh_s=REFRESH_S)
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
