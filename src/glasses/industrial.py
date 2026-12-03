"""Industrial Light AR on ENGO glasses: machine alarms, proximity alerts and hands-free procedures.

    PLC (Modbus TCP) --+
    MQTT broker -------+--> HUD messages (openbridge.hud/1) --> Industrial engine --> glasses screens
    HTTP webhook ------+                                              |
    control port ------+                                              +--> acks and reports (MQTT / webhook / log)

Any system on the site sends small JSON messages (schema below, full reference in docs/INDUSTRIAL_HUD.md); the
engine keeps the state (active alarms, nearby vehicles, the procedure in progress) and decides which screen the wearer
sees. The wearer answers with the only input the ENGO 3 has: a double tap on the temple (or the phone / watch buttons,
or the voice). Every acknowledgement and every procedure step is time-stamped and sent back to the source.

Message types (``"schema": "openbridge.hud/1"`` is optional; unknown fields are ignored, oversized ones refused):

    {"type": "alarm", "id": "press-7/oil-temp", "severity": "critical", "title": "Press 7 overheating",
     "value": 92.4, "unit": "°C", "limit": 85, "location": "Line B - Station 3", "source": "plc-line-b"}
    {"type": "clear", "id": "press-7/oil-temp"}
    {"type": "proximity", "id": "forklift-12", "label": "Forklift 12", "distance_m": 4.2, "bearing_deg": -60}
    {"type": "procedure", "id": "loto-press-7", "title": "Lockout press 7",
     "steps": [{"text": "Stop the press", "check": "STOP button pressed"}, ...]}
    {"type": "info", "id": "shift", "title": "Shift change in 10 min", "text": "Hand-over at station 3"}

Safety position, written on purpose: this is an information layer. It never replaces a certified safety function
(machine guarding, emergency stop, anti-collision systems). A vehicle that stops reporting while it was in the danger
zone is shown as "signal lost", never silently cleared.
"""
from __future__ import annotations

import json
import math
import threading
import time
from dataclasses import dataclass, field

from src.glasses import icons as I
from src.glasses.panel import Panel, ascii_fold, fit, text_width, wrap
from src.glasses.ui import (HINT_Y, VIS_CX, VIS_W, VIS_X0, VIS_X1, VIS_Y1, Action, ListScreen, Screen, banner,
                            hint, status_bar, text_fit)

SCHEMA = 'openbridge.hud/1'
SEVERITIES = ('critical', 'warning', 'info')
SEVERITY_TONE = {'critical': 'alert', 'warning': 'warn', 'info': 'accent'}
MAX_MESSAGE_BYTES = 16 * 1024
MAX_ALARMS = 64
MAX_STEPS = 40
MAX_TEXT = 160
MAX_LOG = 500

# Proximity: distances in metres. Danger and caution radii can be overridden per message.
DANGER_M, CAUTION_M = 3.0, 8.0
PROXIMITY_STALE_S = 3.0          # no update for this long: the reading is no longer trusted
PROXIMITY_FORGET_S = 30.0        # a stale reading that was not in danger is dropped after this
SEEN_MUTE_S = 10.0               # a tap on a proximity alert hides it this long, unless it gets closer


class HudMessageError(ValueError):
    """A HUD message that cannot be accepted (bad type, missing id, oversized...)."""


def _txt(v, limit=MAX_TEXT):
    s = ' '.join(str(v if v is not None else '').split())
    return s[:limit]


def _num(v, name):
    if v is None or v == '':
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        raise HudMessageError('%s must be a number' % name) from None
    if math.isnan(f) or math.isinf(f):
        raise HudMessageError('%s must be finite' % name)
    return f


def parse_message(raw):
    """bytes / str / dict -> validated dict (or a list of them). Raises HudMessageError."""
    if isinstance(raw, (bytes, bytearray)):
        if len(raw) > MAX_MESSAGE_BYTES:
            raise HudMessageError('message larger than %d bytes' % MAX_MESSAGE_BYTES)
        try:
            raw = json.loads(raw.decode('utf-8'))
        except (UnicodeDecodeError, ValueError):
            raise HudMessageError('not JSON') from None
    elif isinstance(raw, str):
        if len(raw.encode('utf-8')) > MAX_MESSAGE_BYTES:
            raise HudMessageError('message larger than %d bytes' % MAX_MESSAGE_BYTES)
        try:
            raw = json.loads(raw)
        except ValueError:
            raise HudMessageError('not JSON') from None
    if isinstance(raw, list):
        if len(raw) > 50:
            raise HudMessageError('at most 50 messages per batch')
        return [parse_message(m) for m in raw]
    if not isinstance(raw, dict):
        raise HudMessageError('a message is a JSON object')
    schema = raw.get('schema')
    if schema not in (None, SCHEMA):
        raise HudMessageError('unsupported schema %r (expected %s)' % (schema, SCHEMA))
    kind = raw.get('type')
    if kind not in ('alarm', 'clear', 'proximity', 'procedure', 'info', 'ack_request'):
        raise HudMessageError('type must be alarm, clear, proximity, procedure or info')
    mid = _txt(raw.get('id'), 80)
    if not mid:
        raise HudMessageError('id is required')
    out = {'type': kind, 'id': mid, 'source': _txt(raw.get('source'), 60)}
    if kind == 'alarm':
        sev = str(raw.get('severity', 'warning')).lower()
        if sev not in SEVERITIES:
            raise HudMessageError('severity must be critical, warning or info')
        title = _txt(raw.get('title'))
        if not title:
            raise HudMessageError('an alarm needs a title')
        out.update(severity=sev, title=title, detail=_txt(raw.get('detail')), value=_num(raw.get('value'), 'value'),
                   unit=_txt(raw.get('unit'), 12), limit=_num(raw.get('limit'), 'limit'),
                   location=_txt(raw.get('location'), 60),
                   requires_ack=bool(raw.get('requires_ack', sev != 'info')))
    elif kind == 'proximity':
        d = _num(raw.get('distance_m'), 'distance_m')
        if d is None or d < 0:
            raise HudMessageError('distance_m is required and >= 0')
        b = _num(raw.get('bearing_deg'), 'bearing_deg')
        out.update(label=_txt(raw.get('label') or mid, 40), distance_m=d,
                   bearing_deg=None if b is None else ((b + 180.0) % 360.0) - 180.0,
                   speed_kmh=_num(raw.get('speed_kmh'), 'speed_kmh'),
                   danger_m=_num(raw.get('danger_m'), 'danger_m') or DANGER_M,
                   caution_m=_num(raw.get('caution_m'), 'caution_m') or CAUTION_M)
    elif kind == 'procedure':
        steps = raw.get('steps')
        if not isinstance(steps, list) or not steps:
            raise HudMessageError('a procedure needs a non-empty steps list')
        if len(steps) > MAX_STEPS:
            raise HudMessageError('at most %d steps' % MAX_STEPS)
        clean = []
        for s in steps:
            s = {'text': s} if isinstance(s, str) else s
            if not isinstance(s, dict) or not _txt(s.get('text')):
                raise HudMessageError('each step needs a text')
            clean.append({'text': _txt(s['text']), 'check': _txt(s.get('check')),
                          'warning': _txt(s.get('warning'))})
        out.update(title=_txt(raw.get('title') or mid, 60), steps=clean, open=bool(raw.get('open', True)))
    elif kind == 'info':
        out.update(title=_txt(raw.get('title')), text=_txt(raw.get('text')), ttl_s=_num(raw.get('ttl_s'), 'ttl_s') or 8)
    return out


@dataclass
class Alarm:
    id: str
    severity: str
    title: str
    detail: str = ''
    value: float | None = None
    unit: str = ''
    limit: float | None = None
    location: str = ''
    source: str = ''
    requires_ack: bool = True
    raised_at: float = 0.0
    updated_at: float = 0.0
    severity_at: float = 0.0          # when the current severity started (reaction time is measured from here)
    acked_at: float | None = None
    acked_via: str = ''

    @property
    def rank(self):
        return SEVERITIES.index(self.severity)

    @property
    def pending(self):
        return self.requires_ack and self.acked_at is None

    def as_dict(self):
        return {k: getattr(self, k) for k in ('id', 'severity', 'title', 'detail', 'value', 'unit', 'limit',
                                              'location', 'source', 'raised_at', 'severity_at', 'acked_at',
                                              'acked_via')}


@dataclass
class Track:
    id: str
    label: str
    distance_m: float
    bearing_deg: float | None
    speed_kmh: float | None
    danger_m: float
    caution_m: float
    seen_at: float
    source: str = ''
    muted_until: float = 0.0
    muted_at_m: float = 0.0

    def zone(self):
        if self.distance_m <= self.danger_m:
            return 'danger'
        if self.distance_m <= self.caution_m:
            return 'caution'
        return 'clear'


@dataclass
class Procedure:
    id: str
    title: str
    steps: list
    source: str = ''
    started_at: float = 0.0
    step: int = 0
    done_at: list = field(default_factory=list)      # time each step was confirmed
    finished_at: float | None = None

    def report(self):
        t0 = self.started_at
        return {'id': self.id, 'title': self.title, 'source': self.source, 'started_at': t0,
                'finished_at': self.finished_at, 'steps': [
                    {'n': i + 1, 'text': s['text'], 'done_at': self.done_at[i] if i < len(self.done_at) else None,
                     'took_s': round((self.done_at[i] - (self.done_at[i - 1] if i else t0)), 1)
                     if i < len(self.done_at) else None}
                    for i, s in enumerate(self.steps)],
                'total_s': round(self.finished_at - t0, 1) if self.finished_at else None}


class Industrial:
    """State of the site as the wearer should see it. Thread-safe; feeds call ingest(), the hub calls sync_menu()."""

    def __init__(self, clock=time.time, operator='glasses'):
        self.clock, self.operator = clock, operator
        self.alarms: dict[str, Alarm] = {}
        self.tracks: dict[str, Track] = {}
        self.procedure: Procedure | None = None
        self.info: dict | None = None
        self.log: list[dict] = []                  # audit trail: received, acked, cleared, step, finished
        self.listeners = []                         # fn(record) for acks / steps / reports (MQTT, webhook...)
        self.counts = {'received': 0, 'refused': 0}
        self._lock = threading.RLock()
        self._auto = None                           # screen the engine pushed itself (popped when no longer needed)
        self.want_procedure = False

    # ---------------------------------------------------------------- inputs
    def ingest(self, raw):
        """Accept one message (or a batch). Returns {'accepted': n} or raises HudMessageError."""
        try:
            msgs = parse_message(raw)
        except HudMessageError:
            self.counts['refused'] += 1
            raise
        msgs = msgs if isinstance(msgs, list) else [msgs]
        with self._lock:
            for m in msgs:
                self._apply(m)
            self.counts['received'] += len(msgs)
        return {'accepted': len(msgs)}

    def _apply(self, m):
        now = self.clock()
        kind, mid = m['type'], m['id']
        if kind == 'alarm':
            old = self.alarms.get(mid)
            same = old is not None and old.severity == m['severity']
            a = Alarm(mid, m['severity'], m['title'], m['detail'], m['value'], m['unit'], m['limit'], m['location'],
                      m['source'], m['requires_ack'], raised_at=old.raised_at if old else now, updated_at=now,
                      severity_at=old.severity_at if same else now)
            if old and old.acked_at is not None and old.rank <= a.rank:
                a.acked_at, a.acked_via = old.acked_at, old.acked_via     # same or lower severity: stays acked
            self.alarms[mid] = a
            while len(self.alarms) > MAX_ALARMS:
                worst = max(self.alarms.values(), key=lambda x: (not x.pending, x.rank, -x.updated_at))
                self.alarms.pop(worst.id)
            if old is None:
                self._record('raised', mid, severity=a.severity, title=a.title, value=a.value, source=a.source)
            elif not same:
                self._record('severity', mid, previous=old.severity, severity=a.severity, value=a.value,
                             source=a.source, needs_ack=a.pending)
        elif kind == 'clear':
            if self.alarms.pop(mid, None) is not None:
                self._record('cleared', mid, source=m['source'])
            if self.tracks.pop(mid, None) is not None:
                self._record('track_cleared', mid, source=m['source'])
        elif kind == 'proximity':
            old = self.tracks.get(mid)
            t = Track(mid, m['label'], m['distance_m'], m['bearing_deg'], m['speed_kmh'], m['danger_m'],
                      m['caution_m'], now, m['source'])
            if old:
                t.muted_until, t.muted_at_m = old.muted_until, old.muted_at_m
                if old.zone() != t.zone():
                    self._record('zone', mid, zone=t.zone(), distance_m=t.distance_m, source=t.source)
            elif t.zone() != 'clear':
                self._record('zone', mid, zone=t.zone(), distance_m=t.distance_m, source=t.source)
            self.tracks[mid] = t
        elif kind == 'procedure':
            self.procedure = Procedure(mid, m['title'], m['steps'], m['source'], started_at=now)
            self.want_procedure = m['open']
            self._record('procedure_started', mid, title=m['title'], steps=len(m['steps']), source=m['source'])
        elif kind == 'info':
            self.info = dict(m, until=now + float(m['ttl_s']))

    def _record(self, event, ref, **kw):
        rec = dict(kw, schema=SCHEMA, event=event, id=ref, at=round(self.clock(), 3), by=self.operator)
        self.log.append(rec)
        del self.log[:-MAX_LOG]
        for fn in list(self.listeners):
            try:
                fn(rec)
            except Exception:                         # noqa: BLE001 - a dead feed never blocks the wearer
                pass
        return rec

    # ---------------------------------------------------------------- wearer actions
    def ack(self, alarm_id=None, via='double tap'):
        """Acknowledge one alarm (default: the one on screen). Returns the record or None."""
        with self._lock:
            a = self.alarms.get(alarm_id) if alarm_id else self.top_alarm()
            if a is None or not a.pending:
                return None
            a.acked_at, a.acked_via = self.clock(), via
            return self._record('acked', a.id, severity=a.severity, title=a.title, via=via, source=a.source,
                                reaction_s=round(a.acked_at - a.severity_at, 2))

    def seen(self, track_id=None, via='double tap'):
        """The wearer saw a proximity alert: mute it for SEEN_MUTE_S unless the vehicle gets closer."""
        with self._lock:
            t = self.tracks.get(track_id) if track_id else self.top_track()
            if t is None:
                return None
            t.muted_until, t.muted_at_m = self.clock() + SEEN_MUTE_S, t.distance_m
            return self._record('seen', t.id, distance_m=t.distance_m, via=via, source=t.source)

    def step_done(self, via='double tap'):
        with self._lock:
            p = self.procedure
            if p is None or p.finished_at is not None:
                return None
            now = self.clock()
            p.done_at.append(now)
            rec = self._record('step_done', p.id, step=p.step + 1, of=len(p.steps), text=p.steps[p.step]['text'],
                               via=via, source=p.source)
            p.step += 1
            if p.step >= len(p.steps):
                p.finished_at = now
                self._record('procedure_finished', p.id, report=p.report(), source=p.source)
            return rec

    def step_back(self):
        with self._lock:
            p = self.procedure
            if p is None or p.finished_at is not None or p.step == 0:
                return None
            p.step -= 1
            p.done_at.pop()
            return self._record('step_undone', p.id, step=p.step + 1, source=p.source)

    def info_active(self):
        return self.info is not None and self.info.get('until', 0) > self.clock()

    def dismiss_info(self, via='double tap'):
        with self._lock:
            if not self.info_active():
                return None
            i, self.info = self.info, None
            return self._record('info_seen', i['id'], via=via, source=i.get('source', ''))

    def close_procedure(self):
        with self._lock:
            self.procedure, self.want_procedure = None, False

    # ---------------------------------------------------------------- what to show
    def top_alarm(self):
        pend = [a for a in self.alarms.values() if a.pending]
        return min(pend, key=lambda a: (a.rank, a.raised_at)) if pend else None

    def active_alarms(self):
        return sorted(self.alarms.values(), key=lambda a: (not a.pending, a.rank, -a.updated_at))

    def track_state(self, t):
        """'danger' | 'caution' | 'clear' | 'lost' (stale while in danger or caution)."""
        if self.clock() - t.seen_at > PROXIMITY_STALE_S:
            return 'lost' if t.zone() != 'clear' else 'clear'
        return t.zone()

    def top_track(self):
        """The vehicle that must be on screen: closest one in danger / lost / caution, unless muted."""
        now = self.clock()
        best = None
        for t in list(self.tracks.values()):
            st = self.track_state(t)
            if st == 'clear':
                if now - t.seen_at > PROXIMITY_FORGET_S:
                    self.tracks.pop(t.id, None)
                continue
            if t.muted_until > now and t.distance_m >= t.muted_at_m - 0.5 and st != 'lost':
                continue
            rank = {'danger': 0, 'lost': 1, 'caution': 2}[st]
            if best is None or (rank, t.distance_m) < best[0]:
                best = ((rank, t.distance_m), t)
        return best[1] if best else None

    def interrupt(self):
        """Which screen must take over now: 'proximity' > 'alarm' > 'procedure' > None."""
        with self._lock:
            t = self.top_track()
            if t is not None and self.track_state(t) in ('danger', 'lost'):
                return 'proximity'
            if self.top_alarm() is not None:
                return 'alarm'
            if t is not None:
                return 'proximity'
            if self.want_procedure and self.procedure is not None:
                return 'procedure'
            return None

    def sync_menu(self, menu):
        """Push the screen the site needs on top of the wearer's menus; take it away when it is no longer needed."""
        want = self.interrupt()
        top = menu.screen
        cls = INTERRUPT_SCREENS.get(want)
        if cls is not None and not isinstance(top, cls):
            if self._auto is not None and self._auto is top:
                menu.stack.pop()
            scr = cls()
            menu.stack.append(scr)
            self._auto = scr
        elif cls is None and self._auto is not None:
            if top is self._auto:
                menu.stack.pop()
            elif self._auto in menu.stack:
                menu.stack.remove(self._auto)
            self._auto = None
        if want == 'procedure':
            self.want_procedure = False                # shown once; it stays open until the wearer leaves it
            self._auto = None

    def summary(self):
        with self._lock:
            return {'alarms': [a.as_dict() for a in self.active_alarms()],
                    'tracks': [dict(id=t.id, label=t.label, distance_m=t.distance_m, bearing_deg=t.bearing_deg,
                                    state=self.track_state(t)) for t in self.tracks.values()],
                    'procedure': self.procedure.report() if self.procedure else None,
                    'counts': dict(self.counts), 'log': self.log[-20:]}


# ====================================================================== screens

def _value_text(a: Alarm):
    if a.value is None:
        return ''
    v = ('%.1f' % a.value).rstrip('0').rstrip('.') if abs(a.value) < 1000 else '%d' % round(a.value)
    unit = a.unit.replace('°', '').strip()
    return (v + ' ' + unit).strip()


def _limit_text(a: Alarm, ctx):
    if a.limit is None:
        return ''
    v = ('%.1f' % a.limit).rstrip('0').rstrip('.')
    return ctx.tr('ind.limit', v=v)


class AlarmScreen(Screen):
    """One alarm at a time, the most severe first. Double tap (next) or ok = acknowledge."""
    hint_key = 'ind.hint.ack'

    def _engine(self, ctx):
        return ctx.industrial

    def on(self, ev, ctx):
        eng = self._engine(ctx)
        if ev in ('next', 'ok') and eng is not None:
            return ('act', Action('industrial', 'ack', params={'op': 'ack'}))
        if ev == 'home':
            return ('home',)
        return None

    def render(self, p: Panel, ctx):
        eng = self._engine(ctx)
        a = eng.top_alarm() if eng else None
        status_bar(p, ctx)
        if a is None:
            I.check(p, VIS_CX, 110, 22, 'ok')
            p.text_center(VIS_CX, 150, ctx.tr('ind.alarms.none'), 1, 'ok', width=VIS_W)
            banner(p, ctx)
            return
        tone = SEVERITY_TONE[a.severity]
        pending = [x for x in eng.alarms.values() if x.pending]
        # severity badge (blinks for a critical alarm), count on the right
        label = ctx.tr('ind.sev.' + a.severity)
        w = text_width(label, 1) + 20
        p.round_rect(VIS_X0, 34, VIS_X0 + w, 62, 10, tone)
        p.text(VIS_X0 + 10, 36, label, 1, tone)
        if a.severity == 'critical' and int(ctx.clock() * 2) % 2 == 0:       # critical: the frame pulses
            p.round_rect(VIS_X0 + 2, 36, VIS_X0 + w - 2, 60, 9, tone)
            p.rect(VIS_X0 - 8, 34, VIS_X0 - 4, VIS_Y1, tone, True)
            p.rect(VIS_X1 + 4, 34, VIS_X1 + 8, VIS_Y1, tone, True)
        if len(pending) > 1:
            p.text_right(VIS_X1, 36, '1/%d' % len(pending), 1, 'muted')
        elif a.source:
            p.text_right(VIS_X1, 40, fit(a.source, 0, VIS_W - w - 12), 0, 'muted')
        # title: large font on one line, else up to two smaller lines
        if text_width(ascii_fold(' '.join(a.title.split())), 2) <= VIS_W:
            p.text(VIS_X0, 68, a.title, 2, 'primary')
            y = 108
        else:
            lines = wrap(a.title, 1, VIS_W, 2)
            for i, ln in enumerate(lines):
                p.text(VIS_X0, 70 + i * 24, ln, 1, 'primary')
            y = 72 + 24 * len(lines)
        value = _value_text(a)
        if value:
            vw = text_fit(p, VIS_X0, y + 30, value, (3, 2), 180, tone)
            lim = _limit_text(a, ctx)
            if lim:
                p.text(VIS_X0 + vw + 12, y + 18, fit(lim, 1, VIS_W - vw - 12), 1, 'secondary')
            y += 64
        sub = a.location or a.detail
        if sub:
            p.text(VIS_X0, min(y, 172), fit(sub, 1, VIS_W), 1, 'secondary')
        p.round_rect(VIS_X0, HINT_Y - 6, VIS_X1, VIS_Y1, 10, 'accent')
        p.text_center(VIS_CX, HINT_Y - 2, ctx.tr(self.hint_key + ('.tap' if ctx.input == 'tap' else '')), 1,
                      'accent', width=VIS_W - 10)
        banner(p, ctx)


class ProximityScreen(Screen):
    """Radar view from above: the wearer at the bottom centre, rings at danger and caution distances."""
    CX, CY, R = VIS_CX, 232, 118

    def on(self, ev, ctx):
        if ev in ('next', 'ok') and ctx.industrial is not None:
            return ('act', Action('industrial', 'seen', params={'op': 'seen'}))
        if ev == 'home':
            return ('home',)
        return None

    def render(self, p: Panel, ctx):
        eng = ctx.industrial
        t = eng.top_track() if eng else None
        status_bar(p, ctx)
        if t is None:
            I.check(p, VIS_CX, 110, 22, 'ok')
            p.text_center(VIS_CX, 150, ctx.tr('ind.prox.clear'), 1, 'ok', width=VIS_W)
            return
        st = eng.track_state(t)
        tone = {'danger': 'alert', 'lost': 'alert', 'caution': 'warn'}.get(st, 'accent')
        # header: what, how far, which side
        p.text(VIS_X0, 34, fit(t.label.upper(), 1, 150), 1, tone)
        # Kept 12 px clear of the flashing side bar: on the real ENGO 3 (3 Dec 2026) the glyphs run a little wider than
        # the estimate and the bar cut the last letter ("DANGEF").
        p.text_right(VIS_X1 - 12, 34, ctx.tr('ind.prox.' + st), 1, tone)
        if st == 'lost':
            for i, ln in enumerate(wrap(ctx.tr('ind.prox.lost_detail'), 1, VIS_W, 2)):
                p.text(VIS_X0, 60 + i * 24, ln, 1, 'primary')
            dist = ctx.tr('ind.prox.last', d=('%.1f' % t.distance_m))
            p.text(VIS_X0, 110, fit(dist, 1, VIS_W), 1, 'secondary')
        else:
            dtxt = ('%.1f m' % t.distance_m) if t.distance_m < 10 else ('%d m' % round(t.distance_m))
            dw = text_fit(p, VIS_X0, 92, dtxt, (3, 2), 170, tone)
            side = self._side(t.bearing_deg, ctx)
            if side:
                p.text(VIS_X0 + dw + 10, 66, fit(side, 1, VIS_W - dw - 10), 1, 'primary')
            if t.speed_kmh:
                p.text(VIS_X0 + dw + 10, 92, fit('%d km/h' % round(t.speed_kmh), 1, VIS_W - dw - 10), 1, 'secondary')
        # radar: caution ring, danger ring, the wearer, the vehicle
        scale = self.R / max(t.caution_m, 1.0)
        p.arc(self.CX, self.CY, int(self.R), 180, 360, 'warn' if st == 'caution' else 'faint')
        p.arc(self.CX, self.CY, int(t.danger_m * scale), 180, 360, 'alert')
        p.line(self.CX - self.R, self.CY, self.CX + self.R, self.CY, 'faint')
        p.line(self.CX, self.CY - 6, self.CX - 7, self.CY + 2, 'primary')
        p.line(self.CX, self.CY - 6, self.CX + 7, self.CY + 2, 'primary')
        if t.bearing_deg is not None:
            d = min(t.distance_m, t.caution_m) * scale
            ang = math.radians(t.bearing_deg)
            ox, oy = self.CX + d * math.sin(ang), self.CY - d * math.cos(ang)
            oy = min(oy, self.CY - 6)
            p.circle(ox, oy, 7, tone, fill=st != 'lost')
            if st != 'lost':
                p.circle(ox, oy, 11, tone)
        if st == 'danger' and int(ctx.clock() * 2) % 2 == 0:
            p.rect(VIS_X0 - 8, 30, VIS_X0 - 4, VIS_Y1, 'alert', True)
            p.rect(VIS_X1 + 4, 30, VIS_X1 + 8, VIS_Y1, 'alert', True)

    @staticmethod
    def _side(bearing, ctx):
        if bearing is None:
            return ''
        b = bearing
        if -25 <= b <= 25:
            return ctx.tr('ind.dir.ahead')
        if 25 < b < 155:
            return ctx.tr('ind.dir.right')
        if -155 < b < -25:
            return ctx.tr('ind.dir.left')
        return ctx.tr('ind.dir.behind')


class ProcedureScreen(Screen):
    """Hands-free procedure: one step at a time. Double tap = step done; voice / phone 'back' = previous step."""

    def on(self, ev, ctx):
        eng = ctx.industrial
        p = eng.procedure if eng else None
        if p is None:
            return ('pop',) if ev in ('back', 'ok', 'next') else None
        if p.finished_at is not None:
            if ev in ('next', 'ok', 'back'):
                return ('act', Action('industrial', 'close', params={'op': 'close'}))
            return None
        if ev in ('next', 'ok'):
            return ('act', Action('industrial', 'step', params={'op': 'step'}))
        if ev in ('prev', 'up'):
            return ('act', Action('industrial', 'step_back', params={'op': 'step_back'}))
        if ev == 'back':
            return ('pop',)
        if ev == 'home':
            return ('home',)
        return None

    def render(self, p: Panel, ctx):
        eng = ctx.industrial
        proc = eng.procedure if eng else None
        status_bar(p, ctx)
        if proc is None:
            p.text_center(VIS_CX, 120, ctx.tr('ind.proc.none'), 1, 'muted', width=VIS_W)
            return
        n = len(proc.steps)
        if proc.finished_at is not None:
            I.check(p, VIS_CX, 84, 26, 'ok')
            p.circle(VIS_CX, 84, 36, 'ok')
            text_fit(p, VIS_CX, 146, ctx.tr('ind.proc.done'), (2, 1), VIS_W, 'ok', 'center')
            total = int(round(proc.finished_at - proc.started_at))
            took = '%d min %02d s' % (total // 60, total % 60) if total >= 60 else '%d s' % total
            p.text_center(VIS_CX, 170, ctx.tr('ind.proc.summary', n=n, t=took), 1, 'secondary', width=VIS_W)
            p.text_center(VIS_CX, HINT_Y - 4, ctx.tr('ind.proc.sent'), 1, 'muted', width=VIS_W)
            return
        step = proc.steps[proc.step]
        sw = p.text(VIS_X0, 34, ctx.tr('ind.proc.step', i=proc.step + 1, n=n), 1, 'accent')
        p.text(VIS_X0 + sw + 12, 34, fit(proc.title, 1, VIS_W - sw - 12), 1, 'secondary')
        p.rect(VIS_X0, 62, VIS_X1, 65, 'faint', True)
        p.rect(VIS_X0, 62, VIS_X0 + int(VIS_W * proc.step / n), 65, 'accent', True)
        y = 74
        if step.get('warning'):
            p.text(VIS_X0, y, fit('! ' + step['warning'], 1, VIS_W), 1, 'warn')
            y += 28
        bottom = (176 if step.get('check') else HINT_Y - 8)
        big = wrap(step['text'], 2, VIS_W, 9)
        if y + 38 * len(big) <= bottom:
            font, lh, lines = 2, 38, big
        else:
            font, lh = 1, 26
            lines = wrap(step['text'], 1, VIS_W, max(1, (bottom - y) // 26))
        for i, ln in enumerate(lines):
            p.text(VIS_X0, y + i * lh, ln, font, 'primary')
        if step.get('check'):
            p.text(VIS_X0, 178, fit(ctx.tr('ind.proc.check', c=step['check']), 1, VIS_W), 1, 'ok')
        p.round_rect(VIS_X0, HINT_Y - 6, VIS_X1, VIS_Y1, 10, 'accent')
        p.text_center(VIS_CX, HINT_Y - 2, ctx.tr('ind.hint.step' + ('.tap' if ctx.input == 'tap' else '')), 1,
                      'accent', width=VIS_W - 10)
        banner(p, ctx)


class IndustrialHome(ListScreen):
    """Site menu (Home -> Site): alarms, procedure, nearby vehicles."""

    def title(self, ctx):
        return ctx.tr('ind.menu')

    def items(self, ctx):
        eng = ctx.industrial
        if eng is None:
            return []
        n = len(eng.alarms)
        proc = eng.procedure
        near = len([t for t in eng.tracks.values() if eng.track_state(t) != 'clear'])
        return [(ctx.tr('ind.menu.alarms', n=n), 'alarm'),
                (ctx.tr('ind.menu.procedure') if proc is None else fit(proc.title, 1, 200), 'procedure'),
                (ctx.tr('ind.menu.vehicles', n=near), 'proximity')]

    def select(self, item, ctx):
        return ('push', {'alarm': AlarmScreen, 'procedure': ProcedureScreen, 'proximity': ProximityScreen}[item[1]]())


def info_card(p: Panel, ctx):
    """A short site message (shift change, work order, visitor...) over the top of the current screen."""
    eng = ctx.industrial
    if eng is None or not eng.info_active() or isinstance(getattr(ctx, '_top_screen', None), (AlarmScreen, ProximityScreen)):
        return
    i = eng.info
    p.erase(VIS_X0 - 4, 28, VIS_X1 + 4, 142)
    p.round_rect(VIS_X0, 34, VIS_X1, 128, 14, 'accent')
    I.bell(p, VIS_X1 - 13, 52, 6, 'accent')
    p.text(VIS_X0 + 10, 40, fit(i.get('title') or i['id'], 1, VIS_W - 30), 1, 'primary')
    for n, line in enumerate(wrap(i.get('text', ''), 1, VIS_W - 20, 2)):
        p.text(VIS_X0 + 10, 68 + n * 26, line, 1, 'secondary')


def wants_tap(menu):
    """True when a tap should dismiss the site message rather than go to the screen underneath."""
    eng = menu.ctx.industrial
    return eng is not None and eng.info_active() and not isinstance(menu.screen, (AlarmScreen, ProximityScreen))


INTERRUPT_SCREENS = {'alarm': AlarmScreen, 'proximity': ProximityScreen, 'procedure': ProcedureScreen}


def run_action(engine: Industrial, action, hub=None):
    """What the hub does with an Action('industrial', ...). Returns the audit record (or None)."""
    op = (action.params or {}).get('op')
    if op == 'ack':
        rec = engine.ack()
        if rec and hub is not None:
            hub.ctx.banner = {'ok': True, 'text': hub.tr('ind.acked', s=rec['reaction_s']), 'until': hub.clock() + 2.5}
        return rec
    if op == 'seen':
        return engine.seen()
    if op == 'step':
        return engine.step_done()
    if op == 'step_back':
        return engine.step_back()
    if op == 'close':
        engine.close_procedure()
        if hub is not None and isinstance(hub.menu.screen, ProcedureScreen) and len(hub.menu.stack) > 1:
            hub.menu.stack.pop()
        return None
    return None


# ====================================================================== preview

def preview_frames(lang='fr', model='ENGO 3', clock=None):
    """Representative screens (for docs, tests and the demo kit): name -> ActiveLook frame bytes."""
    from src.glasses import ui
    now = clock or 1_765_000_000.0
    eng = Industrial(clock=lambda: now)
    ctx = ui.Context(clock=lambda: now, lang=lang, linked=True, glasses_battery=82)
    ctx.industrial = eng
    ctx.input = 'tap'
    out = {}

    def shot(name, screen):
        p = Panel(colour='3' in model).begin()
        screen.render(p, ctx)
        out[name] = p.end().to_bytes()

    eng.ingest({'type': 'alarm', 'id': 'press-7/oil', 'severity': 'critical',
                'title': 'Surchauffe presse 7' if lang == 'fr' else 'Press 7 overheating',
                'value': 92.4, 'unit': '°C', 'limit': 85,
                'location': 'Ligne B - Poste 3' if lang == 'fr' else 'Line B - Station 3'})
    shot('alarm_critical', AlarmScreen())
    eng.ingest({'type': 'alarm', 'id': 'comp-2/pressure', 'severity': 'warning',
                'title': 'Pression basse' if lang == 'fr' else 'Low pressure', 'value': 5.8, 'unit': 'bar',
                'limit': 6.5, 'location': 'Compresseur 2' if lang == 'fr' else 'Compressor 2'})
    eng.ack('press-7/oil')
    shot('alarm_warning', AlarmScreen())
    eng.ingest({'type': 'proximity', 'id': 'fl-12', 'label': 'Chariot 12' if lang == 'fr' else 'Forklift 12',
                'distance_m': 6.4, 'bearing_deg': 55, 'speed_kmh': 9})
    shot('proximity_caution', ProximityScreen())
    eng.ingest({'type': 'proximity', 'id': 'fl-12', 'label': 'Chariot 12' if lang == 'fr' else 'Forklift 12',
                'distance_m': 2.1, 'bearing_deg': -40, 'speed_kmh': 7})
    shot('proximity_danger', ProximityScreen())
    steps_fr = [{'text': 'Arreter la presse au pupitre', 'check': 'Voyant MARCHE eteint'},
                {'text': 'Couper le sectionneur general Q1', 'check': 'Poignee sur 0'},
                {'text': 'Poser votre cadenas personnel sur Q1', 'warning': 'Un cadenas par intervenant'},
                {'text': 'Verifier l absence de tension', 'check': 'VAT : 0 V sur les 3 phases'}]
    steps_en = [{'text': 'Stop the press at the console', 'check': 'RUN light off'},
                {'text': 'Open main isolator Q1', 'check': 'Handle on 0'},
                {'text': 'Fit your personal padlock on Q1', 'warning': 'One padlock per person'},
                {'text': 'Verify there is no voltage', 'check': 'Tester: 0 V on all 3 phases'}]
    eng.ingest({'type': 'procedure', 'id': 'loto-p7',
                'title': 'Consignation presse 7' if lang == 'fr' else 'Lockout press 7',
                'steps': steps_fr if lang == 'fr' else steps_en})
    eng.step_done()
    eng.step_done()
    shot('procedure_step', ProcedureScreen())
    eng.step_done()
    eng.step_done()
    shot('procedure_done', ProcedureScreen())
    return out


def main(argv=None):
    """python -m src.glasses.industrial --preview captures/industrial [--lang en]"""
    import argparse
    from pathlib import Path
    ap = argparse.ArgumentParser(description=main.__doc__)
    ap.add_argument('--preview', default='captures/industrial')
    ap.add_argument('--lang', default='fr', choices=['fr', 'en'])
    ap.add_argument('--model', default='ENGO 3')
    a = ap.parse_args(argv)
    from src.glasses.preview import to_image
    out = Path(a.preview)
    out.mkdir(parents=True, exist_ok=True)
    names = []
    for name, frame in preview_frames(a.lang, a.model).items():
        to_image(frame, a.model, 'lens', 3).save(out / ('%s_%s.png' % (name, a.lang)))
        names.append(name)
    print(json.dumps({'out': str(out), 'screens': names, 'note': 'rendered by the HUD Studio emulator (SIMULATED)'}))


if __name__ == '__main__':
    main()
