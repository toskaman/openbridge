"""B3: owner-authorized remote controls on paired Companions (e.g. a Galaxy Watch7 controlling the TV).

Trust model:
- The owner creates each control on the PC (CSRF + consent), choosing skill, target and exact params.
- The Companion only receives a control id and a label. A press sends back that id plus a fresh request id over the
  signed relay channel, which the PC polls; nothing listens on the PC for the device.
- The PC resolves the control to its owner-set skill, target and params, then routes it through B2. The actor is
  `relay:<relay_id>`, the invocation id is derived from the request id (a re-sent press is deduplicated), the
  binding covers the selected route, and the outcome is the Executor receipt.
- The standing grant plus one physical press on the paired device stands for consent to exactly one invocation.
- The verified outcome text is signed back to the device. Revoking a control or the relay stops new dispatch admissions. An already admitted operation may finish.

Delivery is at-most-once for dispatch: get_requests drains the device queue. A press lost between drain and dispatch
(e.g. PC crash) is never retried automatically; the owner presses again. A fetched press always gets one PC history
row and one signed answer; an answer that cannot be pushed is retried across polls, so a slow status update or a
brief relay failure cannot turn a completed action into a false "Not confirmed". Failed or uncertain outcomes are
never reissued.

Point-of-dispatch revalidation (Codex review of PR #54):
- Every control id embeds a grant generation, so a re-grant yields new ids and requests for old ids are dropped.
- Each grant is bound to the relay key fingerprint at grant time; re-pairing invalidates it.
- At dispatch, under the lock, the current grant generation, relay key and open state are rechecked.
- A request whose device timestamp is older or newer than REQUEST_TTL_S is EXPIRED (never executed).
- close() stops the poller and new dispatch admissions; an already admitted operation may finish.

Evidence chain: each history entry records request_id, the device's monotonic seq, pressed_at, gesture and coarse
touch info (tool type, pressure, size), invocation_id and transaction_id. That data is what isolates phantom touches
from a request loop (open defect: 2 taps -> 16 executions, 28 Oct).
"""
import copy
import hashlib
import json
import secrets
import threading
import time

from src.fabric import relay as fabric_relay
from src.runtime import plain_text as PT

POLL_S = 1.5
MAX_PER_POLL = 8
RECONNECT_PROBE_S = 5      # an offline relay with controls is re-probed at most this often
MIN_INTERVAL_S = 0.5              # per control: one invocation per half second at most
BURST, BURST_WINDOW_S = 3, 10.0   # more presses than this in the window: the control is suspended until re-granted
REQUEST_TTL_S = 30                # a press older (or further in the future, clock skew) than this is never executed
SLIDER_BURST = 8                  # sliders send one value per release: a few more adjustments per window are normal
REPORT_TTL_S = 80                 # a result that could not be pushed is retried across polls, then dropped
MAX_REPORTS = 100                 # bounded per-relay result outbox
MAX_REPORTS_PER_POLL = 4          # don't let a backlog stall the control poller
RETIRED_WATCH_S = 90              # keep polling a relay after its last control is revoked, to ack stale presses
LOOK_KEYS = ('page', 'section', 'icon', 'color', 'size')
CONTROL_KEYS = frozenset({'label', 'skill_id', 'target', 'params', 'kind', 'slider', 'off', 'state'} | set(LOOK_KEYS))


class RemoteControlError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def _key_fp(key):
    return hashlib.sha256(b'openbridge-relay-key' + bytes(key)).hexdigest()[:16]


class RemoteControls:
    def __init__(self, server, clock=time.time):
        self.server, self.clock = server, clock
        self.grants = {}         # relay_id -> {control_id: {label, skill_id, target, params, generation, key_fp}}
        self.generation = 0
        self._grant_versions = {}   # latest accepted owner update per relay
        self._last = {}          # (relay_id, control_id) -> last invocation time
        self._recent = {}        # (relay_id, control_id) -> recent request times
        self.suspended = set()   # (relay_id, control_id) suspended after an unusual burst
        self._skill_done = {}    # (relay_id, request_id) -> outcome: at-most-once for skill buttons (bounded)
        self.history = []        # bounded outcome log (no free text from the device)
        self.layouts = {}        # relay_id -> {revision, acked, display: {control_id: {kind, label, value, source}}}
        self.v3 = {}             # relay_id -> layout v3 options ({columns}) when the screen shows a v3 layout
        self.full_control = {}   # relay_id -> standing owner consent reported by the device (refreshed each poll)
        self._fc_blocked = set() # relay_ids whose full control the PC owner emergency-blocked (device stays master)
        self._lock = threading.Lock()
        self._grant_send_lock = threading.Lock()  # order Companion updates through acknowledgement
        self._stop = threading.Event()
        self._thread = None
        self.closed = False
        self._reports = {}       # relay_id -> bounded outbox of results that could not be pushed yet
        self._reports_lock = threading.Lock()
        self._retired = {}       # relay_id -> watch expiry after its last control was revoked

    # ---------- owner side ----------
    def _relay(self, rid):
        r = self.server.relays.relays.get(rid)
        if r is None:
            raise RemoteControlError(404, 'Unknown relay; pair the Companion first')
        if 'remote_controls' not in r.get('capabilities', ()):
            raise RemoteControlError(409, 'This Companion version has no remote controls; install the current Companion')
        return r

    def _send(self, rid, op, params=None):
        r = self.server.relays.relays[rid]
        msg = fabric_relay.command(r['key'], rid, op, params)
        try:
            return fabric_relay.verify(r['key'], r['send'](r, msg), r['seen']).get('params', {})
        except (OSError, TimeoutError) as error:
            r['online'], r['last_probe'] = False, self.clock()
            raise fabric_relay.RelayError(f'Relay unreachable: {type(error).__name__}') from None

    def _send_report(self, rid, request_id, state, text):
        """Push one control result to the phone. False means it is safe to retry from the outbox."""
        if not request_id or rid not in self.server.relays.relays:
            return False
        try:
            self._send(rid, 'report_result', {'request_id': request_id, 'state': state, 'text': str(text)[:80]})
            return True
        except Exception:
            return False          # transport trouble: keep the answer in the outbox, never kill the poller

    def _report_result(self, rid, request_id, state, text):
        """Never lose a fetched press' answer: retry a failed result on the next successful poll."""
        if self._send_report(rid, request_id, state, text):
            return True
        if self.closed or not request_id:
            return False
        item = {'at': self.clock(), 'request_id': request_id, 'state': state, 'text': str(text)[:80]}
        with self._reports_lock:
            queue = self._reports.setdefault(rid, [])
            queue.append(item)
            del queue[:-MAX_REPORTS]
        with self._lock:                              # drain even after the last control is revoked
            if not self.closed:
                self._retired[rid] = max(self._retired.get(rid, 0), self.clock() + REPORT_TTL_S)
        self._ensure_thread()
        return False

    def _flush_reports(self, rid):
        """Retry the result outbox for a relay whose signed poll just succeeded."""
        if self.closed:
            return 0
        sent = 0
        for _ in range(MAX_REPORTS_PER_POLL):
            with self._reports_lock:
                queue = self._reports.get(rid) or []
                now = self.clock()
                while queue and now - queue[0]['at'] > REPORT_TTL_S:
                    queue.pop(0)
                if not queue:
                    self._reports.pop(rid, None)
                    break
                item = dict(queue[0])
            if not self._send_report(rid, item['request_id'], item['state'], item['text']):
                break
            with self._reports_lock:
                queue = self._reports.get(rid) or []
                if queue and queue[0].get('request_id') == item['request_id']:
                    queue.pop(0)
                if not queue:
                    self._reports.pop(rid, None)
            sent += 1
        return sent

    def _failed(self, rid, req):
        """An unexpected process error still gets one honest history row and one signed answer."""
        request_id = req.get('request_id')
        if not isinstance(request_id, str) or not request_id:
            return None
        now = self.clock()
        text = PT.say(PT.lang_of(self.server, rid), 'pc_error')
        with self._lock:
            entry = next((h for h in reversed(self.history[-20:]) if h.get('request_id') == request_id), None)
            if entry is not None and entry.get('state'):
                return entry      # already recorded and answered; a later exception must not contradict it
            if entry is None:
                entry = {'at': now, 'relay_id': rid, 'control_id': req.get('control_id', ''),
                         'request_id': request_id, 'seq': req.get('seq'), 'pressed_at': req.get('pressed_at'),
                         'gesture': req.get('gesture'), 'touch': req.get('touch'), 'skill_id': None,
                         'invocation_id': None, 'transaction_id': None, 'origin': 'press'}
                self.history.append(entry)
                del self.history[:-100]
            entry['state'] = 'FAILED'
            entry['reason'] = text[:80]
        if not self.closed:
            self._report_result(rid, request_id, 'FAILED', text)
        return entry

    def supports_v3(self, rid):
        """True when the Companion reported layout v3 (sections, look, toggles, sliders, 32 entries) at pairing or in
        its latest status (capabilities are refreshed by the phone feed). Never contacts the device."""
        return fabric_relay.CONTROLS_V3 in (self._relay(rid).get('capabilities') or ())

    def _check_action(self, skill, target, params, what):
        from src.runtime.api_v2 import router
        from src.runtime.routing import SKILLS, RouteError
        if skill not in SKILLS:
            raise RemoteControlError(400, f'{what}: unknown skill')
        if SKILLS[skill]['targeted'] and not isinstance(target, str):
            raise RemoteControlError(400, f'{what}: this skill needs a target device')
        if not isinstance(params, dict):
            raise RemoteControlError(400, f'{what}: params must be an object')
        try:
            router(self.server)._validate_input(skill, params)
        except RouteError as e:
            raise RemoteControlError(400, f'{what}: {e}') from None

    def _check_control(self, c):
        """One owner control definition (layout v1 to v3). Returns (definition, needs_v3)."""
        from src.runtime.routing import SKILLS
        if not isinstance(c, dict) or set(c) - CONTROL_KEYS:
            raise RemoteControlError(400, 'Each control is {label, skill_id, target?, params[, kind, section, icon, color, size, slider, off, state]}')
        label, skill, target, params = c.get('label'), c.get('skill_id'), c.get('target'), c.get('params') or {}
        if not isinstance(label, str) or not 0 < len(label) <= 40:
            raise RemoteControlError(400, 'Label must be 1-40 characters')
        kind = c.get('kind', 'button')
        if kind not in ('button', 'confirm', 'toggle', 'slider'):
            raise RemoteControlError(400, f'"{label}": unknown control kind')
        look = {k: c[k] for k in LOOK_KEYS if c.get(k) is not None}
        for k in ('page', 'section'):
            if k in look and not (isinstance(look[k], str) and 0 < len(look[k]) <= fabric_relay.MAX_SECTION):
                raise RemoteControlError(400, f'"{label}": page and section names are 1-{fabric_relay.MAX_SECTION} characters')
        if look.get('icon', 'power') not in fabric_relay.CONTROL_ICONS or look.get('color', 'cyan') not in fabric_relay.CONTROL_COLORS \
                or look.get('size', 'normal') not in fabric_relay.CONTROL_SIZES:
            raise RemoteControlError(400, f'"{label}": unknown icon, color or size')
        d = {'label': label, 'skill_id': skill, 'target': target, 'params': params, 'ui_kind': kind, 'look': look}
        if kind == 'slider':
            s = c.get('slider')
            if not isinstance(s, dict) or set(s) - {'param', 'min', 'max', 'step'}:
                raise RemoteControlError(400, f'"{label}": a slider needs {{param, min, max, step}}')
            prop = (((SKILLS.get(skill) or {}).get('input') or {}).get('properties') or {}).get(s.get('param'))
            lo, hi, step = s.get('min'), s.get('max'), s.get('step', 1)
            if not isinstance(prop, dict) or prop.get('type') != 'integer':
                raise RemoteControlError(400, f'"{label}": this action has no number to slide')
            ok = all(isinstance(v, int) and not isinstance(v, bool) for v in (lo, hi, step))
            if not ok or not fabric_relay.SLIDER_RANGE[0] <= lo < hi <= fabric_relay.SLIDER_RANGE[1] or not 1 <= step <= hi - lo \
                    or lo < prop.get('minimum', lo) or hi > prop.get('maximum', hi):
                raise RemoteControlError(400, f'"{label}": slider range must fit the action ({prop.get("minimum")}-{prop.get("maximum")})')
            for v in (lo, hi):
                self._check_action(skill, target, dict(params, **{s['param']: v}), f'"{label}"')
            d['slider'] = {'param': s['param'], 'min': lo, 'max': hi, 'step': step}
            st = c.get('state')
            d['state'] = st if isinstance(st, int) and not isinstance(st, bool) and lo <= st <= hi else None
        else:
            if c.get('slider') is not None:
                raise RemoteControlError(400, f'"{label}": only sliders take a range')
            self._check_action(skill, target, params, f'"{label}"')
        if kind == 'toggle':
            off = c.get('off')
            if not isinstance(off, dict) or set(off) - {'skill_id', 'target', 'params'}:
                raise RemoteControlError(400, f'"{label}": a switch needs an "off" action {{skill_id, target?, params}}')
            off = {'skill_id': off.get('skill_id'), 'target': off.get('target'), 'params': off.get('params') or {}}
            self._check_action(off['skill_id'], off['target'], off['params'], f'"{label}" (off)')
            d['off'] = off
            d['state'] = c['state'] if isinstance(c.get('state'), bool) else None
        elif c.get('off') is not None:
            raise RemoteControlError(400, f'"{label}": only switches take an "off" action')
        if c.get('state') is not None and kind not in ('toggle', 'slider'):
            raise RemoteControlError(400, f'"{label}": only switches and sliders keep a state')
        return d, kind in ('toggle', 'slider')

    @staticmethod
    def _valid_control_id(cid):
        return (isinstance(cid, str) and 4 <= len(cid) <= 40
                and all('a' <= ch <= 'z' or '0' <= ch <= '9' or ch == '-' for ch in cid))

    def _check_display(self, d, v3):
        """One read-only display widget (status or label) for set_controls."""
        allowed = frozenset({'control_id', 'kind', 'label', 'value', 'source'} | set(LOOK_KEYS))
        if not isinstance(d, dict) or set(d) - allowed:
            raise RemoteControlError(400, 'Each display item is {control_id?, kind, label, value?, source?, page?, section?, icon?, color?, size?}')
        kind = d.get('kind', 'status')
        if kind not in ('status', 'label'):
            raise RemoteControlError(400, f'Unknown display widget kind {kind!r}')
        label = d.get('label')
        if not isinstance(label, str) or not 0 < len(label) <= 40:
            raise RemoteControlError(400, 'Display label must be 1-40 characters')
        cid = d.get('control_id')
        if cid is not None and not self._valid_control_id(cid):
            raise RemoteControlError(400, f'"{label}": control_id must match [a-z0-9-]{{4,40}}')
        max_len = min(40, getattr(fabric_relay, 'MAX_STATUS_TEXT', 40))
        raw_val = d.get('value')
        if raw_val is not None:
            if not isinstance(raw_val, str) or len(raw_val) > max_len:
                raise RemoteControlError(400, f'"{label}": display value must be a string of at most {max_len} characters')
        value = (raw_val if raw_val is not None else '') if kind == 'status' else None
        source = d.get('source')
        if source is not None and (not isinstance(source, str) or not 0 < len(source) <= 64):
            raise RemoteControlError(400, f'"{label}": invalid display source')
        look = {k: d[k] for k in LOOK_KEYS if d.get(k) is not None}
        for k in ('page', 'section'):
            if k in look and not (isinstance(look[k], str) and 0 < len(look[k]) <= fabric_relay.MAX_SECTION):
                raise RemoteControlError(400, f'"{label}": page and section names are 1-{fabric_relay.MAX_SECTION} characters')
        if look.get('icon', 'power') not in fabric_relay.CONTROL_ICONS or look.get('color', 'cyan') not in fabric_relay.CONTROL_COLORS \
                or look.get('size', 'normal') not in fabric_relay.CONTROL_SIZES:
            raise RemoteControlError(400, f'"{label}": unknown icon, color or size')
        return {'control_id': cid, 'kind': kind, 'label': label, 'value': value,
                'source': source, 'look': (look if v3 else {})}

    def set_controls(self, body):
        """Owner path: typed controls on a paired Companion.

        body: {relay_id, controls, consent: true[, layout: {columns: 1-3}][, display: [...]]}. Each control is
        {label, skill_id, target?, params} plus, for layout v3 Companions, kind (button, confirm, toggle, slider),
        look (section, icon, color, size), a slider range on one integer param, or a switch's "off" action.
        A Companion without layout v3 still gets plain buttons: look fields and sections are dropped; switches,
        sliders and more than 12 controls are refused with a request to update the Companion."""
        if self.closed:
            raise RemoteControlError(503, 'Remote controls are shut down')
        if not isinstance(body, dict) or set(body) - {'relay_id', 'controls', 'consent', 'layout', 'display'} or body.get('consent') is not True:
            raise RemoteControlError(400, 'relay_id, controls and consent: true are required')
        rid = body.get('relay_id')
        relay = self._relay(rid)
        items = body.get('controls')
        if not isinstance(items, list) or len(items) > fabric_relay.MAX_CONTROLS_V3:
            raise RemoteControlError(400, f'At most {fabric_relay.MAX_CONTROLS_V3} controls')
        display_raw = body.get('display')
        if display_raw is not None and (not isinstance(display_raw, list) or len(display_raw) > fabric_relay.MAX_CONTROLS_V3):
            raise RemoteControlError(400, f'At most {fabric_relay.MAX_CONTROLS_V3} display widgets')
        layout = body.get('layout')
        if layout is not None and (not isinstance(layout, dict) or set(layout) - {'columns', 'theme'} or not (
                isinstance(layout.get('columns', 1), int) and not isinstance(layout.get('columns', 1), bool)
                and 1 <= layout.get('columns', 1) <= fabric_relay.MAX_COLUMNS)):
            raise RemoteControlError(400, 'layout takes {columns: 1-3, theme}')
        if layout is not None and 'theme' in layout:
            try:
                fabric_relay.check_theme(layout['theme'])
            except fabric_relay.RelayError as e:
                raise RemoteControlError(400, str(e)) from None
        defs = [self._check_control(c) for c in items]
        display_defs = [self._check_display(d, True) for d in (display_raw or ())]
        total = len(defs) + len(display_defs)
        if total > fabric_relay.MAX_CONTROLS_V3:
            raise RemoteControlError(400, f'At most {fabric_relay.MAX_CONTROLS_V3} controls')
        pages = {d['look'].get('page') for d, _ in defs} | {d['look'].get('page') for d in display_defs}
        if len(pages) > fabric_relay.MAX_PAGES:
            raise RemoteControlError(400, f'At most {fabric_relay.MAX_PAGES} pages')
        wants_v3 = any(v3 for _, v3 in defs) or total > fabric_relay.MAX_CONTROLS
        has_look = any(d['look'] for d, _ in defs) or any(d['look'] for d in display_defs)
        v3 = self.supports_v3(rid) if (wants_v3 or layout or has_look) else False
        if wants_v3 and not v3:
            raise RemoteControlError(409, 'Switches, sliders and more than 12 buttons need the current OpenBridge '
                                          'Companion on this screen; update it, then send again')
        with self._lock:
            self.generation += 1
            gen = self.generation
        fp = _key_fp(relay['key'])
        out = {}
        for d, _ in defs:
            if not v3:
                d = dict(d, look={})
            digest = hashlib.sha256(json.dumps([rid, d['skill_id'], d['target'], d['params'], d['label'], d['ui_kind'],
                                                d.get('slider'), d.get('off')], sort_keys=True).encode()).hexdigest()[:10]
            cid = f'ctl-{digest}-g{gen}'                 # a re-grant of the same definition gets a new id
            out[cid] = dict(d, generation=gen, key_fp=fp)
        shown = {}
        for idx, d in enumerate(display_defs):
            cid = d['control_id']
            if not cid:
                digest = hashlib.sha256(json.dumps([rid, idx, d['kind'], d['label'], d.get('source')], sort_keys=True).encode()).hexdigest()[:10]
                cid = f'ui-{digest}-g{gen}'
            if cid in out or cid in shown:
                raise RemoteControlError(400, f'Duplicate control_id {cid!r}')
            shown[cid] = {'kind': d['kind'], 'label': d['label'], 'value': d['value'],
                          'source': d['source'], 'look': (dict(d['look']) if v3 else {})}
        return self._install(rid, gen, fp, out, shown=(shown or None), v3_layout=(dict(layout or {}) if v3 else None))

    def set_manifest_controls(self, rid, specs, revision=None, display=()):
        """V4: controls bound to owner-approved Meta manifests (validated UIViewPlan). Owner path only.
        specs: [{label, manifest, grant, facts, inputs[, kind, widget_id]}] already compiled and grant-checked by the substrate;
        kind 'confirm' requires an on-device confirmation that the PC checks on every request.
        display: [{widget_id, kind: status|label, label[, source]}] never executes anything; a status shows the last
        outcome of its source widget. revision is the plan layout_version, acknowledged by the device."""
        if self.closed:
            raise RemoteControlError(503, 'Remote controls are shut down')
        relay = self._relay(rid)
        if len(specs) > fabric_relay.MAX_CONTROLS:
            raise RemoteControlError(400, f'At most {fabric_relay.MAX_CONTROLS} controls')
        with self._lock:
            self.generation += 1
            gen = self.generation
        if len(specs) + len(display) > fabric_relay.MAX_CONTROLS:
            raise RemoteControlError(400, f'At most {fabric_relay.MAX_CONTROLS} widgets')
        fp, out, by_widget = _key_fp(relay['key']), {}, {}
        for s in specs:
            digest = hashlib.sha256(json.dumps([rid, s['manifest_hash'], s['inputs'], s['label']], sort_keys=True).encode()).hexdigest()[:10]
            cid = f'ctl-{digest}-g{gen}'
            out[cid] = {'kind': 'manifest', 'ui_kind': s.get('kind', 'button'), 'label': s['label'], 'skill_id': s['manifest']['capability_id'],
                        'target': None, 'params': s['inputs'], 'manifest': s['manifest'], 'grant': s['grant'], 'facts': s['facts'],
                        'manifest_hash': s['manifest_hash'], 'generation': gen, 'key_fp': fp}
            if s.get('widget_id'):
                by_widget[s['widget_id']] = cid
        shown = {}
        for d in display:
            digest = hashlib.sha256(json.dumps([rid, d['widget_id'], d['label']], sort_keys=True).encode()).hexdigest()[:10]
            shown[f'ui-{digest}-g{gen}'] = {'kind': d['kind'], 'label': d['label'], 'value': '' if d['kind'] == 'status' else None,
                                            'source': by_widget.get(d.get('source'))}
        return self._install(rid, gen, fp, out, shown, revision)

    def set_skill_controls(self, body):
        """Owner path: show approved manual skill-library recipes as buttons on a paired Companion.

        body: {relay_id, recipe_ids: [...], consent: true}. The control id of a
        button is the recipe id itself ('skill-XXXXXXXX', as listed by
        Library.buttons()); a press runs Library.run() with actor
        'relay:<relay_id>'. Same rails as other controls (generation, relay-key
        binding, TTL, burst/interval, receipts, signed outcome text). Only
        manual, enabled, approved recipes can be granted; revoking the recipe's
        approval or disabling it stops new dispatches (rechecked per press).
        """
        if self.closed:
            raise RemoteControlError(503, 'Remote controls are shut down')
        if not isinstance(body, dict) or set(body) - {'relay_id', 'recipe_ids', 'consent'} or body.get('consent') is not True:
            raise RemoteControlError(400, 'relay_id, recipe_ids and consent: true are required')
        rid = body.get('relay_id')
        relay = self._relay(rid)
        from src.runtime.api_v2 import skill_service
        from src.runtime.skill_library import SkillError
        try:
            lib = skill_service(self.server).lib
        except (OSError, ValueError) as e:
            raise RemoteControlError(409, 'skill library unavailable: %s' % e) from None
        ids = body.get('recipe_ids')
        if not isinstance(ids, list) or not ids or len(ids) > fabric_relay.MAX_CONTROLS:
            raise RemoteControlError(400, 'recipe_ids: 1 to %d skill ids' % fabric_relay.MAX_CONTROLS)
        with self._lock:
            self.generation += 1
            gen = self.generation
        fp, out = _key_fp(relay['key']), {}
        for sid in ids:
            try:
                r = lib._get(sid)
            except SkillError:
                raise RemoteControlError(400, 'unknown skill %r' % (sid,)) from None
            if r['trigger']['kind'] != 'manual':
                raise RemoteControlError(400, '%r is not a manual skill (only buttons can be pressed)' % r['name'])
            if not r['enabled']:
                raise RemoteControlError(400, '%r is disabled; enable it first' % r['name'])
            if not lib.is_approved(r):
                raise RemoteControlError(400, '%r is not approved (or changed since approval)' % r['name'])
            out[sid] = {'kind': 'skill', 'skill_id': 'skill:' + sid, 'label': (r['name'] or 'Skill')[:40],
                        'recipe_id': sid, 'target': None, 'params': {}, 'generation': gen, 'key_fp': fp}
        return self._install(rid, gen, fp, out)

    @staticmethod
    def _items(out, shown, v3_layout):
        """Wire entries for set_controls, from grants and display widgets (same ids on a repush)."""
        items = []
        for k, v in out.items():
            c = {'control_id': k, 'label': v['label']}
            if v.get('ui_kind', 'button') != 'button':
                c['kind'] = v['ui_kind']
            if v3_layout is not None:
                c.update(v.get('look') or {})
                if v.get('slider'):
                    c.update(min=v['slider']['min'], max=v['slider']['max'], step=v['slider']['step'])
                if v.get('state') is not None:
                    c['state'] = v['state']
            items.append(c)
        for k, v in (shown or {}).items():
            c = {'control_id': k, 'label': v['label'], 'kind': v['kind']}
            if v.get('value') is not None:
                c['value'] = v['value']
            if v3_layout is not None and v.get('look'):
                c.update(v['look'])
            items.append(c)
        return items

    def _install(self, rid, gen, fp, out, shown=None, revision=None, v3_layout=None):
        with self._lock:                                 # owner-update order survives delayed network replies
            if self.closed:
                raise RemoteControlError(503, 'Remote controls are shut down')
            superseded = self._grant_versions.get(rid, 0) > gen
            if not superseded:
                self._grant_versions[rid] = gen
                self.grants.pop(rid, None)
                self.suspended = {k for k in self.suspended if k[0] != rid}
                self._recent = {k: v for k, v in self._recent.items() if k[0] != rid}
        if superseded:
            return self.state()
        with self._grant_send_lock:
            with self._lock:
                superseded = self.closed or self._grant_versions.get(rid) != gen
            if superseded:
                return self.state()
            params = {'controls': self._items(out, shown, v3_layout)}
            if revision is not None:
                params['revision'] = revision
            if v3_layout is not None:
                params['layout'] = v3_layout
            try:
                self._send(rid, 'set_controls', params)
            except Exception:
                with self._lock:                          # the old layout may still be on screen: ack its presses
                    if not self.closed and self._grant_versions.get(rid) == gen:
                        self._retired[rid] = self.clock() + RETIRED_WATCH_S
                self._ensure_thread()
                raise
            with self._lock:
                current_relay = self.server.relays.relays.get(rid)
                if out and not self.closed and self._grant_versions.get(rid) == gen and current_relay and _key_fp(current_relay['key']) == fp:
                    self.grants[rid] = out
                    self._retired.pop(rid, None)
                elif not self.closed and self._grant_versions.get(rid) == gen:
                    self._retired[rid] = self.clock() + RETIRED_WATCH_S
                if not self.closed and self._grant_versions.get(rid) == gen:
                    if v3_layout is not None:
                        self.v3[rid] = v3_layout
                    else:
                        self.v3.pop(rid, None)
                    if shown or revision is not None:
                        self.layouts[rid] = {'revision': revision, 'acked': None, 'display': dict(shown or {})}
                    else:
                        self.layouts.pop(rid, None)
        self._ex().emit('remote_controls', relay_id=rid, count=len(out), generation=gen)
        self._ensure_thread()
        return self.state()

    def update_display(self, rid, values):
        """Update existing status widgets in place via update_status without clearing pending presses."""
        if self.closed:
            raise RemoteControlError(503, 'Remote controls are shut down')
        self._relay(rid)
        if not isinstance(values, dict) or not 1 <= len(values) <= fabric_relay.MAX_CONTROLS_V3:
            raise RemoteControlError(400, f'values must map 1-{fabric_relay.MAX_CONTROLS_V3} status ids to strings')
        max_len = min(40, getattr(fabric_relay, 'MAX_STATUS_TEXT', 40))
        updates = {}
        for cid, raw in values.items():
            if not self._valid_control_id(cid):
                raise RemoteControlError(400, f'Invalid control_id {cid!r}')
            if not isinstance(raw, str):
                raise RemoteControlError(400, f'Status value for {cid!r} must be a string')
            updates[cid] = raw.replace('\r', ' ').replace('\n', ' ')[:max_len]
        with self._grant_send_lock:
            with self._lock:
                if self.closed:
                    raise RemoteControlError(503, 'Remote controls are shut down')
                lay = self.layouts.get(rid)
                display = (lay or {}).get('display') or {}
                for cid in updates:
                    w = display.get(cid)
                    if w is None or w.get('kind') != 'status':
                        raise RemoteControlError(409, f'Unknown status widget {cid!r}')
            self._send(rid, 'update_status', {'values': updates})
            with self._lock:
                lay = self.layouts.get(rid)
                if lay and not self.closed:
                    display = lay.get('display') or {}
                    for cid, val in updates.items():
                        if cid in display and display[cid].get('kind') == 'status':
                            display[cid]['value'] = val
        return dict(updates)

    def repush(self, rid):
        """§8: re-send the current controls with the SAME ids after a reconnect.

        A Companion restart wipes its UI while the server still holds the
        grants; re-sending restores the screen. Ids are NOT bumped (unlike a
        re-grant), so presses queued before the blip still validate.
        Returns True when anything was pushed."""
        with self._grant_send_lock:
            with self._lock:
                if self.closed:
                    raise RemoteControlError(503, 'Remote controls are shut down')
                self._relay(rid)
                out = dict(self.grants.get(rid) or {})
                lay = self.layouts.get(rid) or {}
                shown = dict(lay.get('display') or {})
                if not out and not shown:
                    return False
                v3_layout = self.v3.get(rid)
                params = {'controls': self._items(out, shown, v3_layout)}
                if lay.get('revision') is not None:
                    params['revision'] = lay['revision']
                if v3_layout is not None:
                    params['layout'] = dict(v3_layout)
            self._send(rid, 'set_controls', params)
            return True

    def sync_device_state(self, rid, states):
        """Reflect external (voice/text) device changes on this screen.

        states: {device_key: {setting: value}} post-change facts, e.g.
        {'dev-1': {'power': 'on', 'brightness': 60}}. Toggle grants flip from
        power on/off (or the muted flag for mute switches); slider grants take
        the numeric matching their action, clamped to the slider range.
        Changed grants update and the screen is re-pushed with the same ids.
        Returns the refreshed control ids.
        """
        if self.closed:
            raise RemoteControlError(503, 'Remote controls are shut down')
        self._relay(rid)
        if not isinstance(states, dict):
            raise RemoteControlError(400, 'states maps device keys to fact dicts')
        setting_for = {'set_brightness': 'brightness', 'set_color_temp': 'kelvin',
                       'set_color': 'hue', 'set_volume': 'volume', 'set_speed': 'speed',
                       'set_temperature': 'temperature'}
        refreshed = []
        with self._lock:
            for cid, g in (self.grants.get(rid) or {}).items():
                facts = states.get(g.get('target') or '')
                if not isinstance(facts, dict):
                    continue
                kind = g.get('ui_kind', 'button')
                action = (g.get('params') or {}).get('action')
                if kind == 'toggle':
                    v = facts.get('muted') if action == 'set_mute' else facts.get('power')
                    if isinstance(v, bool):
                        new = v
                    elif v in (0, 1) and not isinstance(v, bool):
                        new = bool(v)
                    elif isinstance(v, str) and v.lower() in ('on', 'off'):
                        new = v.lower() == 'on'
                    else:
                        continue
                elif kind == 'slider':
                    v = facts.get(setting_for.get(action, ''))
                    lo, hi = g['slider']['min'], g['slider']['max']
                    if not isinstance(v, (int, float)) or isinstance(v, bool):
                        continue
                    new = max(lo, min(hi, int(round(v))))
                else:
                    continue
                if g.get('state') != new:
                    g['state'] = new
                    refreshed.append(cid)
        if refreshed:
            self.repush(rid)
        return refreshed

    def invoke_now(self, rid, control_id):
        """Server-initiated invocation under the device's standing full-control consent.

        Same rails as a press (point-of-dispatch revalidation, burst/interval/TTL,
        router arm/invoke, receipts, status widgets). The device flag is refreshed
        through get_status (which never drains the press queue) right before deciding.
        """
        if self.closed:
            raise RemoteControlError(503, 'Remote controls are shut down')
        self._relay(rid)
        with self._lock:
            if self._current_grant(rid, control_id) is None:
                raise RemoteControlError(409, 'This control is no longer authorized')
            if rid in self._fc_blocked:
                raise RemoteControlError(409, 'Full control is blocked on the PC')
        try:
            device_flag = fabric_relay.reported_full_control(self._send(rid, 'get_status'))
        except fabric_relay.RelayError as e:
            raise RemoteControlError(409, str(e)) from None
        with self._lock:
            self.full_control[rid] = device_flag
            if not device_flag:
                raise RemoteControlError(409, 'Allow full control on the device first')
        req = {'request_id': secrets.token_hex(16), 'control_id': control_id,
               'pressed_at': int(self.clock() * 1000), 'gesture': 'full_control'}
        return self.process(rid, req, origin='full_control')

    def _fc_fresh(self, rid):
        """Re-read the on-device full-control flag just before a server-initiated
        dispatch (get_status never drains the press queue). Fail closed: an
        unreachable, off or PC-blocked flag refuses the dispatch."""
        try:
            flag = fabric_relay.reported_full_control(self._send(rid, 'get_status'))
        except fabric_relay.RelayError:
            flag = False
        with self._lock:
            self.full_control[rid] = flag
            if not flag or rid in self._fc_blocked:
                return False
        return True

    def set_full_control_block(self, rid, blocked):
        """PC-side emergency brake (and release) for a relay's full control.

        The device stays the master switch: enabling is only possible on the
        device, but either side can turn the effective state off at any time.
        """
        if self.closed:
            raise RemoteControlError(503, 'Remote controls are shut down')
        self._relay(rid)
        with self._lock:
            if blocked:
                self._fc_blocked.add(rid)
            else:
                self._fc_blocked.discard(rid)
        return self.state()

    def state(self):
        with self._lock:
            return {'controls': [{'relay_id': rid, 'control_id': cid, **{k: v for k, v in g.items() if k not in ('key_fp', 'grant', 'facts', 'manifest')}}
                                 for rid, cs in self.grants.items() for cid, g in cs.items()],
                    'full_control': {rid: {'device': bool(self.full_control.get(rid)), 'blocked': rid in self._fc_blocked,
                                          'effective': bool(self.full_control.get(rid)) and rid not in self._fc_blocked}
                                     for rid in set(self.grants) | set(self.full_control)},
                    'history': list(self.history[-20:]), 'suspended': sorted(f'{a}/{b}' for a, b in self.suspended),
                    'transport': {rid: r.get('aead') or 'plaintext' for rid, r in getattr(getattr(self.server, 'relays', None), 'relays', {}).items()},
                    'layouts': {rid: {'revision': l['revision'], 'acked': l['acked'],
                                      'display': [{'control_id': k, **v} for k, v in l['display'].items()]}
                                for rid, l in self.layouts.items()},
                    'closed': self.closed}

    def close(self):
        """Server shutdown: stop the poller, forget grants; any in-flight poll dispatches nothing."""
        with self._lock:
            self.closed = True
            self.grants.clear()
            self.layouts.clear()
            self.v3.clear()
            self._retired.clear()
        self._stop.set()
        with self._reports_lock:
            self._reports.clear()
        t = self._thread
        if t is not None and t is not threading.current_thread():
            t.join(POLL_S * 4)

    # ---------- device side ----------
    def _ex(self):
        from src.runtime.api_v2 import executor
        return executor(self.server)

    def _ensure_thread(self):
        with self._lock:
            if self.closed or not (self.grants or self._retired) or (self._thread is not None and self._thread.is_alive()):
                return
            self._thread = threading.Thread(target=self._loop, name='openbridge-remote-controls', daemon=True)
            self._thread.start()

    def _loop(self):
        while not self._stop.is_set():
            with self._lock:
                if not (self.grants or self._retired):
                    self._thread = None
                    return
            try:
                self.poll_once()
            except Exception:
                pass
            self._stop.wait(POLL_S)

    def _current_grant(self, rid, cid):
        """Point-of-dispatch revalidation (call with the lock held)."""
        if self.closed:
            return None
        g = (self.grants.get(rid) or {}).get(cid)
        r = self.server.relays.relays.get(rid)
        if g is None or r is None or _key_fp(r['key']) != g['key_fp']:
            return None
        return g

    def poll_once(self):
        with self._lock:
            if self.closed:
                return 0
            relays = {rid: set(cs) for rid, cs in self.grants.items()}
            now = self.clock()
            for rid, until in list(self._retired.items()):  # ack presses from a screen whose controls were just revoked
                if until <= now:
                    self._retired.pop(rid, None)
                else:
                    relays.setdefault(rid, set())
            for rid, l in self.layouts.items():          # display-only layouts are polled until the device acknowledges them
                if rid not in relays and l['revision'] is not None and l['acked'] != l['revision']:
                    relays[rid] = set()
        try:  # §8: grantless relays with a saved dashboard are probed too, so a
            from src.runtime import dashboards as _D  # fresh boot restores them on reconnect
            from src.runtime.state_store import StateStore as _S
            _store = _S.for_server(self.server)
            if _store is not None:
                for rid in _D.pending(_D.DashStore(_store)):
                    relays.setdefault(rid, set())
            from src.runtime import control_profiles as _CP   # screens with an active custom profile too
            for rid in _CP.pending(self.server):
                relays.setdefault(rid, set())
            from src.runtime import custom_ui as _UI          # live reload: a saved custom UI file reaches its screen
            _UI.reload_tick(self.server, self)
        except Exception:
            pass
        done = 0
        for rid, known in relays.items():
            r = self.server.relays.relays.get(rid)
            if r is None:                                   # relay revoked: its controls die with it
                with self._lock:
                    self.grants.pop(rid, None)
                    self._retired.pop(rid, None)
                    self.full_control.pop(rid, None)
                    self._fc_blocked.discard(rid)
                with self._reports_lock:
                    self._reports.pop(rid, None)          # an unpaired relay cannot receive it any more
                continue
            if r.get('busy'):
                continue
            if not r.get('online'):
                # A Companion restart or Wi-Fi blip marked it offline; probe it again (bounded) instead of
                # abandoning its controls. A signed get_requests reply is itself the proof that brings it back.
                now = self.clock()
                if now - r.get('last_probe', 0) < RECONNECT_PROBE_S:
                    continue
                r['last_probe'] = now
            try:
                reply = self._send(rid, 'get_requests')
                rejected = []
                reqs = fabric_relay.validate_requests(reply, known, rejected)
            except fabric_relay.RelayError:
                continue
            with self._lock:
                self.full_control[rid] = fabric_relay.reported_full_control(reply)
            if not r.get('online'):
                r['online'], r['failures'] = True, 0
                ledger = getattr(self.server, 'relay_ledger', None)
                if ledger is not None:
                    ledger.proved(rid)
                self._ex().emit('relay_reconnected', relay_id=rid)
                try:  # §8: a Companion restart wipes its UI; re-push or restore ours
                    from src.runtime import dashboards as _D
                    from src.runtime.state_store import StateStore as _S
                    _store = _S.for_server(self.server)
                    if _store is not None:
                        if _D.ensure_controls(self, _D.DashStore(_store), rid) is None:
                            from src.runtime import control_profiles as _CP
                            _CP.restore_active(self.server, self, rid)
                except Exception:
                    pass
            self._flush_reports(rid)              # the signed poll proves the link; retry lost answers
            ack = fabric_relay.applied_revision(reply)
            if ack is not None:
                with self._lock:
                    if rid in self.layouts:
                        self.layouts[rid]['acked'] = ack
            for req in (reqs + rejected)[:MAX_PER_POLL - done]:
                try:
                    self.process(rid, req)
                except Exception:
                    self._failed(rid, req)          # a bug must not turn a fetched press into silence
                done += 1
        return done

    def press_history(self, control_id):
        """Lock-protected snapshot of processed press entries for one control (oldest first)."""
        with self._lock:
            return [e for e in self.history if e.get('control_id') == control_id]

    def process(self, rid, req, origin='press'):
        from src.runtime.api_v2 import router
        actor = f'relay:{rid}'
        key = (rid, req['control_id'])
        now = self.clock()
        entry = {'at': now, 'relay_id': rid, 'control_id': req['control_id'], 'request_id': req['request_id'],
                 'seq': req.get('seq'), 'pressed_at': req.get('pressed_at'), 'gesture': req.get('gesture'), 'touch': req.get('touch'),
                 'skill_id': None, 'invocation_id': None, 'transaction_id': None, 'origin': origin}
        lang = PT.lang_of(self.server, rid)
        with self._lock:
            grant = self._current_grant(rid, req['control_id'])
        if grant is None:
            outcome, text = 'REVOKED', PT.say(lang, 'revoked')
        else:
            entry['skill_id'] = grant['skill_id']
            pressed = req.get('pressed_at')
            done = router(self.server).completed.get((actor, 'inv-' + req['request_id']))
            if origin == 'full_control' and not self._fc_fresh(rid):
                outcome, text = 'REVOKED', 'Full control is off or blocked'
            elif not isinstance(pressed, int) or abs(now - pressed / 1000) > REQUEST_TTL_S:
                outcome, text = 'EXPIRED', f"{grant['label']}: request too old; press again"
            elif done is not None and done[1] is None:
                outcome, text = 'UNCERTAIN', f"{grant['label']}: interrupted; press again for a fresh request"
            elif done is not None:
                outcome, text = 'DUPLICATE', PT.labelled(grant['label'], PT.say(lang, 'already_done'))   # a re-sent press: never dispatched twice
            else:
                # Burst accounting counts live presses only: stale, duplicate and
                # interrupted replays return above without polluting the window,
                # so a replay storm cannot DoS-suspend a healthy control.
                with self._lock:                   # burst/interval accounting is shared: decide atomically
                    recent = [x for x in self._recent.get(key, []) if now - x < BURST_WINDOW_S] + [now]
                    self._recent[key] = recent
                    burst = SLIDER_BURST if grant.get('ui_kind') in ('slider', 'toggle') else BURST
                    suspend_now = key not in self.suspended and len(recent) > burst
                    if suspend_now:
                        self.suspended.add(key)
                    suspended = key in self.suspended
                    last = self._last.get(key, 0)
                if suspend_now:
                    self._ex().emit('remote_control_suspended', relay_id=rid, control_id=req['control_id'], presses=len(recent))
                if suspended:
                    outcome, text = 'SUSPENDED', PT.labelled(grant['label'], PT.say(lang, 'suspended'))
                elif now - last < MIN_INTERVAL_S:
                    outcome, text = 'BLOCKED', PT.say(lang, 'too_fast')
                elif grant.get('ui_kind') == 'confirm' and req.get('gesture') != 'confirm':
                    outcome, text = 'BLOCKED', PT.labelled(grant['label'], PT.say(lang, 'confirm_first'))
                else:
                    with self._lock:               # claim the interval slot before touching the device
                        self._last[key] = now
                    try:
                        outcome, text = self._dispatch(rid, req, grant, actor, entry)
                    except Exception:
                        outcome, text = 'FAILED', PT.labelled(grant['label'], PT.say(lang, 'pc_error'))
        entry['state'] = outcome
        entry['reason'] = text[:80]    # §9: server-composed refusal/success reason, no device free text
        with self._lock:
            self.history.append(entry)
            del self.history[:-100]
        # Confirm the press before optional status/event side effects: a slow status push must never turn a
        # completed action into "Not confirmed" on the phone.
        if origin == 'press' and not self.closed:
            self._report_result(rid, req['request_id'], outcome, text)
        engo_status = entry.get('engo_status')
        self._update_status(rid, req['control_id'], outcome, now,
                            status_text=engo_status or entry.get('status_text'),
                            engo=bool(engo_status))
        ev = {k: v for k, v in entry.items() if k not in ('at', 'touch', 'seq')}
        self._ex().emit('remote_request', device_seq=entry['seq'], **ev)
        return entry

    def _update_status(self, rid, cid, outcome, now, status_text=None, engo=None):
        """Status widgets show the last outcome of their source control. Sent as update_status, which never resets
        pending device requests (a full set_controls would)."""
        match_engo = bool(status_text) if engo is None else bool(engo and status_text)
        max_len = min(40, getattr(fabric_relay, 'MAX_STATUS_TEXT', 40))
        with self._lock:
            l = self.layouts.get(rid)
            display = (l or {}).get('display', {})
            targets = [k for k, v in display.items()
                       if v['kind'] == 'status' and (v.get('source') == cid or (match_engo and k.startswith('ui-engo-')))]
            if not targets:
                return
            if status_text:
                value = str(status_text)[:max_len]
            else:
                word = {'VERIFIED': 'done, verified', 'EXECUTED': 'done', 'REVOKED': 'not authorized'}.get(outcome, outcome.lower().replace('_', ' '))
                value = (word + ' ' + time.strftime('%H:%M', time.localtime(now)))[:max_len]
            for k in targets:
                l['display'][k]['value'] = value
        if not self.closed:
            try:
                self._send(rid, 'update_status', {'values': {k: value for k in targets}})
            except fabric_relay.RelayError:
                pass

    def _dispatch(self, rid, req, grant, actor, entry):
        lang = PT.lang_of(self.server, rid)
        if grant.get('kind') == 'manifest':
            return self._dispatch_manifest(rid, req, grant, entry)
        if grant.get('kind') == 'skill':
            return self._dispatch_skill(rid, req, grant, actor, entry)
        from src.runtime.api_v2 import router
        from src.runtime.routing import RouteError
        rt = router(self.server)
        try:
            skill_id, target, params = self._effective(grant, req)
        except RemoteControlError as e:
            return 'BLOCKED', f"{grant['label']}: {e}"[:80]
        if skill_id == 'companion_show_sensors' and not params.get('relay_id'):
            # A press knows which Companion made it. Pin that phone instead of letting the primitive pick the first one.
            params = dict(params, relay_id=rid)
        entry['skill_id'] = skill_id
        try:
            doc = self._ready_routes(rt, skill_id, target, actor, req['request_id'])
            if not doc['selected_route_id']:
                return 'BLOCKED', PT.labelled(grant['label'], PT.reason(lang, [r['reason'] for r in doc['routes'] if r['reason']]))
            inv_id = 'inv-' + req['request_id']
            lease = rt.arm({'skill_id': skill_id, 'target': target, 'route_id': doc['selected_route_id'],
                            'params': params, 'consent': True}, actor=actor, invocation_id=inv_id)
            body = {k: lease[k] for k in ('invocation_id', 'route_id', 'lease_id', 'graph_revision')}
            body.update(skill_id=skill_id, params=params, consent=True)
            if target:
                body['target'] = target
            with self._lock:                         # last revalidation right before the device is touched
                if self._current_grant(rid, req['control_id']) is not grant:
                    return 'REVOKED', PT.say(lang, 'revoked')
            entry['invocation_id'] = inv_id
            rc = rt.invoke(body, actor=actor)
            entry['transaction_id'] = rc.get('transaction_id')
            outcome = rc.get('state', 'FAILED')
            if outcome in ('VERIFIED', 'EXECUTED') and grant.get('ui_kind') in ('toggle', 'slider'):
                with self._lock:                     # the switch / slider position shown again after a repush
                    if self._current_grant(rid, req['control_id']) is grant:
                        grant['state'] = (req['value'] == 1) if grant['ui_kind'] == 'toggle' else req['value']
            res_dict = rc.get('result') if isinstance(rc.get('result'), dict) else {}
            if grant['skill_id'] == 'engo_control' and res_dict.get('status'):
                entry['engo_status'] = res_dict['status']
            elif isinstance(res_dict.get('summary'), str) and res_dict['summary'].strip():
                entry['status_text'] = res_dict['summary'].strip()[:40]
            word = {'VERIFIED': 'done_verified', 'EXECUTED': 'done', 'REVERTED': 'restored'}.get(outcome)
            text = res_dict.get('summary') or PT.labelled(grant['label'], PT.say(lang, word) if word else outcome.lower().replace('_', ' '))
            after = rc.get('after')
            if outcome == 'VERIFIED' and isinstance(after, int):
                text += f' ({after})'
            return outcome, str(text)[:80]
        except RouteError as e:
            if e.code == 'UNCERTAIN_OUTCOME':
                return 'UNCERTAIN', PT.labelled(grant['label'], PT.say(lang, 'interrupted'))
            if e.code == 'DUPLICATE_REQUEST':
                return 'DUPLICATE', PT.labelled(grant['label'], PT.say(lang, 'already_done'))
            return 'BLOCKED', f"{grant['label']}: {e}"[:80]

    def _ready_routes(self, rt, skill_id, target, actor, request_id):
        """Routes for a press, after the two repairs a person should never have to do by hand: a device idle past its
        lease is re-proved with one `adb devices`, and a setting never measured (volume range) is measured with the
        read-only capability probe. Each repair runs at most once per press; anything else is refused as before."""
        doc = rt.skill_routes(skill_id, target)
        if doc['selected_route_id'] or not target:
            return doc
        reasons = {r['reason'] for r in doc['routes']}
        refresh = getattr(self.server, 'refresh_presence', None)
        if 'lease_stale' in reasons and callable(refresh) and refresh(target):
            doc = rt.skill_routes(skill_id, target)
            reasons = {r['reason'] for r in doc['routes']}
        if not doc['selected_route_id'] and reasons == {'dependency_unready'} and self._probe(rt, target, actor, request_id):
            doc = rt.skill_routes(skill_id, target)
        return doc

    def _probe(self, rt, target, actor, request_id):
        """Run the read-only capability probe on target (measures ranges such as the media volume)."""
        from src.runtime.routing import RouteError
        try:
            d = rt.skill_routes('capability_probe', target)
            if not d['selected_route_id']:
                return False
            lease = rt.arm({'skill_id': 'capability_probe', 'target': target, 'route_id': d['selected_route_id'], 'params': {},
                            'consent': True}, actor=actor,
                           invocation_id='inv-' + hashlib.sha256(b'probe:' + request_id.encode()).hexdigest()[:32])
            body = {k: lease[k] for k in ('invocation_id', 'route_id', 'lease_id', 'graph_revision')}
            body.update(skill_id='capability_probe', params={}, consent=True, target=target)
            return rt.invoke(body, actor=actor).get('state') in ('VERIFIED', 'EXECUTED')
        except (RouteError, KeyError, ValueError, OSError):
            return False

    @staticmethod
    def _effective(grant, req):
        """(skill_id, target, params) a press runs. A switch press carries 1 (on) or 0 (off); a slider press carries
        a position inside the owner's range, snapped to its step. The device never names a skill or a parameter."""
        kind, value = grant.get('ui_kind', 'button'), req.get('value')
        if kind == 'toggle':
            if value not in (0, 1) or isinstance(value, bool):
                raise RemoteControlError(400, 'switch position missing')
            if value == 1:
                return grant['skill_id'], grant['target'], copy.deepcopy(grant['params'])
            off = grant['off']
            return off['skill_id'], off['target'], copy.deepcopy(off['params'])
        if kind == 'slider':
            s = grant['slider']
            if not isinstance(value, int) or isinstance(value, bool) or not s['min'] <= value <= s['max'] \
                    or (value - s['min']) % s['step'] and value != s['max']:
                raise RemoteControlError(400, 'slider value out of range')
            return grant['skill_id'], grant['target'], dict(copy.deepcopy(grant['params']), **{s['param']: value})
        return grant['skill_id'], grant['target'], grant['params']

    def _dispatch_skill(self, rid, req, grant, actor, entry):
        """Skill-button path: the press runs one approved Library recipe. Approval and enabled state are
        rechecked on every press (disabling or editing the recipe stops the button); a re-sent request id
        is deduplicated (at-most-once). The run itself goes through the Executor: nothing new is trusted."""
        from src.runtime.api_v2 import skill_service
        from src.runtime.skill_library import SkillError
        key = (rid, req['request_id'])
        with self._lock:
            if self._current_grant(rid, req['control_id']) is not grant:
                return 'REVOKED', 'This control is no longer authorized'
            if key in self._skill_done:
                return 'DUPLICATE', f"{grant['label']}: already done"
            self._skill_done[key] = None
            while len(self._skill_done) > 500:
                self._skill_done.pop(next(iter(self._skill_done)))
        lib = skill_service(self.server).lib
        entry['invocation_id'] = 'skillrun-' + req['request_id']
        try:
            rec = lib.run(grant['recipe_id'], actor=actor)
        except SkillError as e:
            return 'BLOCKED', f"{grant['label']}: {e}"[:80]
        entry['skill_run'] = {'skill': rec.get('skill'), 'result': rec.get('result'),
                              'steps': [{'device': s['device'], 'verified': s['verified']} for s in rec.get('steps', [])]}
        if isinstance(rec.get('summary'), str) and rec['summary'].strip():
            entry['status_text'] = rec['summary'].strip()[:40]
        with self._lock:
            self._skill_done[key] = rec.get('result')
        n_ok, n = sum(1 for s in rec.get('steps', []) if s['verified']), len(rec.get('steps', []))
        if rec['result'] == 'done':
            return 'VERIFIED', f"{grant['label']}: done, verified"
        if rec['result'] == 'partial':
            return 'EXECUTED', f"{grant['label']}: partially done ({n_ok}/{n} verified)"
        if rec['result'] == 'blocked':
            return 'BLOCKED', f"{grant['label']}: {rec.get('reason', 'not allowed')}"[:80]
        return 'FAILED', f"{grant['label']}: failed"

    def _dispatch_manifest(self, rid, req, grant, entry):
        """V4 path: the press runs an owner-approved Meta manifest through the substrate kernel (grant re-verified,
        facts and permissions re-checked before each step, receipt signed). operation_id derives from the request id."""
        from src.runtime.api_v2 import substrate
        from src.substrate.kernel import SubstrateError
        s = substrate(self.server)
        op = 'op-' + req['request_id']
        if op in s.operations:
            return 'DUPLICATE', f"{grant['label']}: already done"
        with self._lock:
            if self._current_grant(rid, req['control_id']) is not grant:
                return 'REVOKED', 'This control is no longer authorized'
        try:
            rec = s.invoke(grant['manifest'], grant['grant'], grant['facts'],
                           {'operation_id': op, 'principal': 'relay', 'manifest_hash': grant['manifest_hash'], 'grant_id': grant['grant']['grant_id'],
                            'inputs': grant['params'], 'trace_id': 'rc-' + req['request_id'][:20]})
        except SubstrateError as e:
            return 'BLOCKED', f"{grant['label']}: {e.code.lower().replace('_', ' ')}"[:80]
        entry['invocation_id'] = op
        entry['transaction_id'] = next((st['transaction_id'] for st in reversed(rec['steps']) if st['transaction_id']), None)
        text = f"{grant['label']}: " + {'VERIFIED': 'done, verified', 'EXECUTED': 'done'}.get(rec['status'], rec['status'].lower())
        return rec['status'], text
