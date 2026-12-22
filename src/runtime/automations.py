"""Event-driven automation engine with blueprints, undo/rollback, and durable traces.

Pure stdlib implementation inspired by OpenBridge runtime conventions:
- Triggers: state_change (with optional for_seconds), numeric_threshold (above/below),
  schedule (cron, interval_seconds, at), and device_event.
- Conditions: composable and / or / not, time_window (UTC, overnight-safe), and state.
- Actions: ordered steps, delay_seconds, debounced timers, dry_run, executor callback,
  and LIFO run-level undo/rollback.
- Blueprints: typed parameter schemas + built-in templates (motion_light,
  energy_peak_shed, away_eco_mode).
- Traces: persistent JSON (atomic write) or SQLite (WAL) journal inspectable by
  run_id or automation_id.
"""
from __future__ import annotations

import copy
from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import tempfile
import threading
import time
from typing import Any, Callable
import uuid

MAX_TRACES = 2048
_ID_RE = re.compile(r'[A-Za-z0-9_.-]{1,96}')
_TIME_RE = re.compile(r'^(\d{1,2}):(\d{2})(?::(\d{2}))?$')
_PLACEHOLDER_EXACT_RE = re.compile(r'^\{\{\s*([A-Za-z0-9_]+)\s*\}\}$')
_PLACEHOLDER_INLINE_RE = re.compile(r'\{\{\s*([A-Za-z0-9_]+)\s*\}\}')

_WEEKDAY_MAP = {
    'mon': 0, 'monday': 0,
    'tue': 1, 'tuesday': 1,
    'wed': 2, 'wednesday': 2,
    'thu': 3, 'thursday': 3,
    'fri': 4, 'friday': 4,
    'sat': 5, 'saturday': 5,
    'sun': 6, 'sunday': 6,
}

_PARAM_TYPES: dict[str, type | tuple[type, ...]] = {
    'str': str,
    'int': int,
    'float': (int, float),
    'bool': bool,
    'list': list,
    'dict': dict,
}


class AutomationError(ValueError):
    """Raised on invalid automation, blueprint, schedule, or rollback operations."""


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).isoformat()


def _new_run_id() -> str:
    return 'run-' + uuid.uuid4().hex[:16]


def _is_finite_number(val: Any) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(val)


def _parse_hhmmss(raw: str) -> tuple[int, int, int, bool]:
    """Parse HH:MM or HH:MM:SS -> (hour, minute, second, has_seconds)."""
    if not isinstance(raw, str):
        raise AutomationError(f'invalid time string: {raw!r}')
    m = _TIME_RE.match(raw.strip())
    if not m:
        raise AutomationError(f'invalid time format (expected HH:MM[:SS]): {raw!r}')
    hh, mm = int(m.group(1)), int(m.group(2))
    ss = int(m.group(3)) if m.group(3) is not None else 0
    if not (0 <= hh <= 23 and 0 <= mm <= 59 and 0 <= ss <= 59):
        raise AutomationError(f'time out of range: {raw!r}')
    return hh, mm, ss, m.group(3) is not None


def _normalize_days(days: Any) -> set[int]:
    if not isinstance(days, (list, tuple, set)):
        raise AutomationError(f'days must be a list of weekdays: {days!r}')
    out: set[int] = set()
    for d in days:
        if isinstance(d, int) and not isinstance(d, bool) and 0 <= d <= 6:
            out.add(d)
        elif isinstance(d, str) and d.strip().lower() in _WEEKDAY_MAP:
            out.add(_WEEKDAY_MAP[d.strip().lower()])
        else:
            raise AutomationError(f'invalid weekday: {d!r}')
    return out


def _parse_cron_field(expr: str, lo: int, hi: int, *, is_dow: bool = False) -> set[int]:
    values: set[int] = set()
    for token in expr.split(','):
        token = token.strip()
        if not token:
            raise AutomationError(f'empty cron token in {expr!r}')
        step = 1
        if '/' in token:
            base, step_str = token.split('/', 1)
            if not step_str.isdigit() or int(step_str) <= 0:
                raise AutomationError(f'invalid cron step in {token!r}')
            step = int(step_str)
        else:
            base = token
        if base == '*':
            start, end = lo, hi
        elif '-' in base:
            a, b = base.split('-', 1)
            if not (a.isdigit() and b.isdigit()):
                raise AutomationError(f'invalid cron range in {token!r}')
            start, end = int(a), int(b)
            if is_dow and end == 7:
                end = 7
            if start > end or start < lo or end > (7 if is_dow else hi):
                raise AutomationError(f'cron range out of bounds: {token!r}')
        elif base.isdigit():
            val = int(base)
            if val < lo or val > (7 if is_dow else hi):
                raise AutomationError(f'cron value out of bounds: {token!r}')
            start = val
            end = (7 if is_dow else hi) if '/' in token else val
        else:
            raise AutomationError(f'invalid cron expression: {token!r}')
        for v in range(start, end + 1, step):
            values.add(0 if (is_dow and v == 7) else v)
    return values


def _parse_cron(expr: str) -> tuple[set[int], set[int], set[int], set[int], set[int]]:
    if not isinstance(expr, str):
        raise AutomationError(f'cron must be a string: {expr!r}')
    parts = expr.strip().split()
    if len(parts) != 5:
        raise AutomationError(f'cron must have 5 fields (min hour dom month dow): {expr!r}')
    return (
        _parse_cron_field(parts[0], 0, 59),
        _parse_cron_field(parts[1], 0, 23),
        _parse_cron_field(parts[2], 1, 31),
        _parse_cron_field(parts[3], 1, 12),
        _parse_cron_field(parts[4], 0, 6, is_dow=True),
    )


def _cron_matches(parsed: tuple[set[int], set[int], set[int], set[int], set[int]], dt: datetime) -> bool:
    mins, hours, doms, months, dows = parsed
    cron_dow = (dt.weekday() + 1) % 7  # 0=Sunday, 1=Monday .. 6=Saturday
    return (
        dt.minute in mins
        and dt.hour in hours
        and dt.day in doms
        and dt.month in months
        and cron_dow in dows
    )


def _subset_match(payload: Any, expected: dict[str, Any]) -> bool:
    if not isinstance(payload, dict):
        return False
    for key, val in expected.items():
        if key not in payload:
            return False
        if isinstance(val, dict):
            if not _subset_match(payload[key], val):
                return False
        elif payload[key] != val:
            return False
    return True


def _extract_numeric(state: Any, attribute: str | None = None) -> float | None:
    val = state.get(attribute) if (attribute and isinstance(state, dict)) else state
    if _is_finite_number(val):
        return float(val)
    if isinstance(val, str):
        try:
            parsed = float(val)
            return parsed if math.isfinite(parsed) else None
        except ValueError:
            return None
    return None


@dataclass
class AutomationTrace:
    """Execution trace for a single automation run."""

    run_id: str
    automation_id: str
    triggered_at: float
    trigger_type: str
    trigger_payload: dict[str, Any]
    dry_run: bool = False
    status: str = 'running'
    finished_at: float | None = None
    condition_results: list[dict[str, Any]] = field(default_factory=list)
    steps: list[dict[str, Any]] = field(default_factory=list)
    rollback_steps: list[dict[str, Any]] = field(default_factory=list)
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            'run_id': self.run_id,
            'automation_id': self.automation_id,
            'triggered_at': self.triggered_at,
            'triggered_at_iso': _iso(self.triggered_at),
            'finished_at': self.finished_at,
            'finished_at_iso': _iso(self.finished_at) if self.finished_at is not None else None,
            'trigger_type': self.trigger_type,
            'trigger_payload': copy.deepcopy(self.trigger_payload),
            'dry_run': self.dry_run,
            'status': self.status,
            'condition_results': copy.deepcopy(self.condition_results),
            'steps': copy.deepcopy(self.steps),
            'rollback_steps': copy.deepcopy(self.rollback_steps),
            'error': self.error,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AutomationTrace:
        return cls(
            run_id=data['run_id'],
            automation_id=data['automation_id'],
            triggered_at=float(data['triggered_at']),
            trigger_type=data['trigger_type'],
            trigger_payload=copy.deepcopy(data.get('trigger_payload') or {}),
            dry_run=bool(data.get('dry_run', False)),
            status=data.get('status', 'completed'),
            finished_at=float(data['finished_at']) if data.get('finished_at') is not None else None,
            condition_results=copy.deepcopy(data.get('condition_results') or []),
            steps=copy.deepcopy(data.get('steps') or []),
            rollback_steps=copy.deepcopy(data.get('rollback_steps') or []),
            error=data.get('error'),
        )


class TraceStore:
    """Thread-safe persistent trace journal supporting memory, atomic JSON, or SQLite WAL."""

    def __init__(self, path: str | Path | None = None, *, max_traces: int = MAX_TRACES) -> None:
        self._lock = threading.RLock()
        self._max_traces = max(1, int(max_traces))
        self.path = Path(path).resolve() if path is not None else None
        self._backend = 'memory'
        self._memory: dict[str, dict[str, Any]] = {}
        self._conn: sqlite3.Connection | None = None

        if self.path is not None:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            if self.path.suffix.lower() in ('.db', '.sqlite', '.sqlite3'):
                self._backend = 'sqlite'
                self._conn = sqlite3.connect(
                    str(self.path),
                    timeout=5.0,
                    check_same_thread=False,
                )
                self._conn.execute('PRAGMA journal_mode=WAL')
                self._conn.execute('PRAGMA synchronous=NORMAL')
                self._conn.execute('PRAGMA busy_timeout=5000')
                self._conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS automation_traces (
                        run_id TEXT PRIMARY KEY,
                        automation_id TEXT NOT NULL,
                        triggered_at REAL NOT NULL,
                        payload TEXT NOT NULL
                    )
                    """
                )
                self._conn.execute(
                    """
                    CREATE INDEX IF NOT EXISTS idx_traces_auto_ts
                    ON automation_traces (automation_id, triggered_at DESC)
                    """
                )
                self._conn.commit()
            else:
                self._backend = 'json'

    def close(self) -> None:
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None

    def _read_json(self) -> list[dict[str, Any]]:
        assert self.path is not None
        if not self.path.exists():
            return []
        raw = self.path.read_text(encoding='utf-8')
        data = json.loads(raw)
        if not isinstance(data, dict) or not isinstance(data.get('traces'), list):
            raise AutomationError('corrupt trace journal')
        return data['traces']

    def _write_json(self, traces: list[dict[str, Any]]) -> None:
        assert self.path is not None
        payload = json.dumps({'version': 1, 'traces': traces}, sort_keys=True, allow_nan=False).encode('utf-8')
        tmp_name: str | None = None
        try:
            with tempfile.NamedTemporaryFile(
                dir=self.path.parent,
                prefix=self.path.name + '.',
                suffix='.tmp',
                delete=False,
            ) as handle:
                tmp_name = handle.name
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_name, self.path)
        finally:
            if tmp_name and os.path.exists(tmp_name):
                os.unlink(tmp_name)

    def save(self, trace: AutomationTrace) -> None:
        doc = trace.to_dict()
        with self._lock:
            if self._backend == 'memory':
                self._memory[trace.run_id] = doc
                if len(self._memory) > self._max_traces:
                    oldest = next(iter(self._memory))
                    del self._memory[oldest]
            elif self._backend == 'json':
                rows = [r for r in self._read_json() if r.get('run_id') != trace.run_id]
                rows.append(doc)
                if len(rows) > self._max_traces:
                    rows = rows[-self._max_traces:]
                self._write_json(rows)
            else:
                assert self._conn is not None
                raw = json.dumps(doc, sort_keys=True, allow_nan=False)
                self._conn.execute(
                    """
                    INSERT INTO automation_traces (run_id, automation_id, triggered_at, payload)
                    VALUES (?, ?, ?, ?)
                    ON CONFLICT(run_id) DO UPDATE SET
                        automation_id=excluded.automation_id,
                        triggered_at=excluded.triggered_at,
                        payload=excluded.payload
                    """,
                    (trace.run_id, trace.automation_id, trace.triggered_at, raw),
                )
                self._conn.execute(
                    """
                    DELETE FROM automation_traces
                    WHERE run_id NOT IN (
                        SELECT run_id FROM automation_traces
                        ORDER BY triggered_at DESC, rowid DESC
                        LIMIT ?
                    )
                    """,
                    (self._max_traces,),
                )
                self._conn.commit()

    def get(self, run_id: str) -> AutomationTrace | None:
        with self._lock:
            if self._backend == 'memory':
                doc = self._memory.get(run_id)
                return AutomationTrace.from_dict(doc) if doc else None
            if self._backend == 'json':
                for row in self._read_json():
                    if row.get('run_id') == run_id:
                        return AutomationTrace.from_dict(row)
                return None
            assert self._conn is not None
            cur = self._conn.execute(
                'SELECT payload FROM automation_traces WHERE run_id = ?',
                (run_id,),
            )
            row = cur.fetchone()
            return AutomationTrace.from_dict(json.loads(row[0])) if row else None

    def list(self, automation_id: str | None = None, *, limit: int = 50) -> list[AutomationTrace]:
        limit = max(1, int(limit))
        with self._lock:
            if self._backend == 'memory':
                rows = list(self._memory.values())
                if automation_id is not None:
                    rows = [r for r in rows if r['automation_id'] == automation_id]
                rows.sort(key=lambda r: r['triggered_at'], reverse=True)
                return [AutomationTrace.from_dict(r) for r in rows[:limit]]
            if self._backend == 'json':
                rows = self._read_json()
                if automation_id is not None:
                    rows = [r for r in rows if r.get('automation_id') == automation_id]
                rows.sort(key=lambda r: r.get('triggered_at', 0.0), reverse=True)
                return [AutomationTrace.from_dict(r) for r in rows[:limit]]
            assert self._conn is not None
            if automation_id is not None:
                cur = self._conn.execute(
                    """
                    SELECT payload FROM automation_traces
                    WHERE automation_id = ?
                    ORDER BY triggered_at DESC, rowid DESC
                    LIMIT ?
                    """,
                    (automation_id, limit),
                )
            else:
                cur = self._conn.execute(
                    """
                    SELECT payload FROM automation_traces
                    ORDER BY triggered_at DESC, rowid DESC
                    LIMIT ?
                    """,
                    (limit,),
                )
            return [AutomationTrace.from_dict(json.loads(r[0])) for r in cur.fetchall()]


@dataclass(frozen=True)
class BlueprintParam:
    """Typed parameter specification for a reusable automation Blueprint."""

    param_type: str
    required: bool = True
    default: Any = None
    description: str = ''
    min_value: float | None = None
    max_value: float | None = None
    choices: tuple[Any, ...] | None = None

    def validate(self, name: str, value: Any) -> Any:
        if self.param_type not in _PARAM_TYPES:
            raise AutomationError(f'unsupported blueprint parameter type {self.param_type!r}')
        expected = _PARAM_TYPES[self.param_type]
        if self.param_type in ('int', 'float') and isinstance(value, bool):
            raise AutomationError(f'parameter {name!r} expects {self.param_type}, got bool')
        if not isinstance(value, expected):
            raise AutomationError(
                f'parameter {name!r} expects {self.param_type}, got {type(value).__name__}'
            )
        if self.param_type == 'float':
            value = float(value)
            if not math.isfinite(value):
                raise AutomationError(f'parameter {name!r} must be finite')
        if self.min_value is not None and value < self.min_value:
            raise AutomationError(f'parameter {name!r} must be >= {self.min_value}')
        if self.max_value is not None and value > self.max_value:
            raise AutomationError(f'parameter {name!r} must be <= {self.max_value}')
        if self.choices is not None and value not in self.choices:
            raise AutomationError(f'parameter {name!r} must be one of {self.choices!r}')
        return value


@dataclass(frozen=True)
class Blueprint:
    """Reusable automation template with typed parameters."""

    blueprint_id: str
    name: str
    description: str
    parameters: dict[str, BlueprintParam]
    triggers: list[dict[str, Any]]
    conditions: list[dict[str, Any]] = field(default_factory=list)
    actions: list[dict[str, Any]] = field(default_factory=list)

    def resolve_inputs(self, inputs: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(inputs, dict):
            raise AutomationError('blueprint inputs must be a dict')
        unknown = set(inputs) - set(self.parameters)
        if unknown:
            raise AutomationError(f'unknown blueprint parameter(s): {sorted(unknown)}')
        resolved: dict[str, Any] = {}
        for pname, spec in self.parameters.items():
            if pname in inputs:
                resolved[pname] = spec.validate(pname, inputs[pname])
            elif not spec.required:
                resolved[pname] = spec.validate(pname, copy.deepcopy(spec.default))
            else:
                raise AutomationError(f'missing required blueprint parameter {pname!r}')
        return resolved


def _render_template(node: Any, params: dict[str, Any]) -> Any:
    if isinstance(node, str):
        exact = _PLACEHOLDER_EXACT_RE.match(node)
        if exact:
            key = exact.group(1)
            if key not in params:
                raise AutomationError(f'unresolved blueprint placeholder {key!r}')
            return copy.deepcopy(params[key])

        def repl(match: re.Match[str]) -> str:
            key = match.group(1)
            if key not in params:
                raise AutomationError(f'unresolved blueprint placeholder {key!r}')
            return str(params[key])

        return _PLACEHOLDER_INLINE_RE.sub(repl, node)
    if isinstance(node, list):
        return [_render_template(item, params) for item in node]
    if isinstance(node, dict):
        return {k: _render_template(v, params) for k, v in node.items()}
    return copy.deepcopy(node)


BUILTIN_BLUEPRINTS: dict[str, Blueprint] = {
    'motion_light': Blueprint(
        blueprint_id='motion_light',
        name='Motion Activated Light',
        description='Turns on a light on motion within a time window and schedules auto-off.',
        parameters={
            'motion_entity': BlueprintParam('str', required=True),
            'light_entity': BlueprintParam('str', required=True),
            'off_delay_seconds': BlueprintParam('int', required=False, default=300, min_value=0),
            'brightness': BlueprintParam('int', required=False, default=100, min_value=1, max_value=100),
            'after_time': BlueprintParam('str', required=False, default='00:00'),
            'before_time': BlueprintParam('str', required=False, default='23:59'),
        },
        triggers=[
            {'type': 'state_change', 'entity_id': '{{motion_entity}}', 'to_state': 'on'},
        ],
        conditions=[
            {'type': 'time_window', 'after': '{{after_time}}', 'before': '{{before_time}}'},
        ],
        actions=[
            {
                'action': 'light.turn_on',
                'target': '{{light_entity}}',
                'params': {'brightness': '{{brightness}}'},
                'undo': {'action': 'light.turn_off', 'target': '{{light_entity}}', 'params': {}},
            },
            {
                'type': 'timer',
                'timer_id': 'motion_off_{{light_entity}}',
                'duration_seconds': '{{off_delay_seconds}}',
                'action': {'action': 'light.turn_off', 'target': '{{light_entity}}', 'params': {}},
            },
        ],
    ),
    'energy_peak_shed': Blueprint(
        blueprint_id='energy_peak_shed',
        name='Energy Peak Load Shedding',
        description='Sheds a non-essential load when power draw crosses a watt threshold.',
        parameters={
            'power_entity': BlueprintParam('str', required=True),
            'peak_watts': BlueprintParam('float', required=True, min_value=0.0),
            'shed_entity': BlueprintParam('str', required=True),
            'for_seconds': BlueprintParam('int', required=False, default=0, min_value=0),
        },
        triggers=[
            {
                'type': 'numeric_threshold',
                'entity_id': '{{power_entity}}',
                'above': '{{peak_watts}}',
                'for_seconds': '{{for_seconds}}',
            },
        ],
        actions=[
            {
                'action': 'switch.turn_off',
                'target': '{{shed_entity}}',
                'params': {'reason': 'peak_shed'},
                'undo': {'action': 'switch.turn_on', 'target': '{{shed_entity}}', 'params': {}},
            },
        ],
    ),
    'away_eco_mode': Blueprint(
        blueprint_id='away_eco_mode',
        name='Away Eco Mode',
        description='Sets eco HVAC temperature and turns off lights after everyone leaves.',
        parameters={
            'presence_entity': BlueprintParam('str', required=True),
            'climate_entity': BlueprintParam('str', required=True),
            'eco_temp': BlueprintParam('float', required=False, default=17.0, min_value=5.0, max_value=30.0),
            'for_seconds': BlueprintParam('int', required=False, default=300, min_value=0),
            'lights_entity': BlueprintParam('str', required=False, default='group.all_lights'),
        },
        triggers=[
            {
                'type': 'state_change',
                'entity_id': '{{presence_entity}}',
                'to_state': 'away',
                'for_seconds': '{{for_seconds}}',
            },
        ],
        actions=[
            {
                'action': 'climate.set_temperature',
                'target': '{{climate_entity}}',
                'params': {'temperature': '{{eco_temp}}'},
                'undo': {'action': 'climate.restore_preset', 'target': '{{climate_entity}}', 'params': {}},
            },
            {
                'action': 'light.turn_off',
                'target': '{{lights_entity}}',
                'params': {},
                'undo': {'action': 'light.turn_on', 'target': '{{lights_entity}}', 'params': {}},
            },
        ],
    ),
}


@dataclass
class Automation:
    """Validated automation definition."""

    automation_id: str
    triggers: list[dict[str, Any]]
    actions: list[dict[str, Any]]
    conditions: list[dict[str, Any]] = field(default_factory=list)
    name: str = ''
    enabled: bool = True
    dry_run: bool = False
    rollback_on_error: bool = False
    blueprint_id: str | None = None


def _validate_trigger(trigger: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(trigger, dict):
        raise AutomationError('trigger must be a dict')
    ttype = trigger.get('type')
    t = copy.deepcopy(trigger)
    if ttype == 'state_change':
        if not isinstance(t.get('entity_id'), str) or not t['entity_id']:
            raise AutomationError('state_change trigger requires non-empty entity_id')
        for_s = t.get('for_seconds', 0)
        if not _is_finite_number(for_s) or for_s < 0:
            raise AutomationError('for_seconds must be a non-negative number')
        t['for_seconds'] = float(for_s)
    elif ttype == 'numeric_threshold':
        if not isinstance(t.get('entity_id'), str) or not t['entity_id']:
            raise AutomationError('numeric_threshold trigger requires non-empty entity_id')
        if t.get('above') is None and t.get('below') is None:
            raise AutomationError('numeric_threshold trigger requires above and/or below')
        for bound in ('above', 'below'):
            if t.get(bound) is not None and not _is_finite_number(t[bound]):
                raise AutomationError(f'numeric_threshold {bound} must be numeric')
        for_s = t.get('for_seconds', 0)
        if not _is_finite_number(for_s) or for_s < 0:
            raise AutomationError('for_seconds must be a non-negative number')
        t['for_seconds'] = float(for_s)
    elif ttype == 'schedule':
        modes = [k for k in ('cron', 'interval_seconds', 'at') if t.get(k) is not None]
        if len(modes) != 1:
            raise AutomationError('schedule trigger requires exactly one of cron, interval_seconds, at')
        if 'cron' in modes:
            _parse_cron(t['cron'])
        elif 'interval_seconds' in modes:
            iv = t['interval_seconds']
            if not _is_finite_number(iv) or iv <= 0:
                raise AutomationError('interval_seconds must be > 0')
            t['interval_seconds'] = float(iv)
        elif 'at' in modes:
            _parse_hhmmss(t['at'])
            if t.get('days') is not None:
                _normalize_days(t['days'])
    elif ttype == 'device_event':
        if not isinstance(t.get('event_type'), str) or not t['event_type']:
            raise AutomationError('device_event trigger requires non-empty event_type')
        if t.get('match') is not None and not isinstance(t['match'], dict):
            raise AutomationError('device_event match must be a dict')
    else:
        raise AutomationError(f'unsupported trigger type: {ttype!r}')
    return t


def _validate_condition(cond: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(cond, dict):
        raise AutomationError('condition must be a dict')
    ctype = cond.get('type')
    c = copy.deepcopy(cond)
    if ctype in ('and', 'or'):
        subs = c.get('conditions')
        if not isinstance(subs, list) or not subs:
            raise AutomationError(f'{ctype} condition requires non-empty conditions list')
        c['conditions'] = [_validate_condition(sub) for sub in subs]
    elif ctype == 'not':
        if 'condition' in c:
            c['condition'] = _validate_condition(c['condition'])
        elif isinstance(c.get('conditions'), list) and c['conditions']:
            c['conditions'] = [_validate_condition(sub) for sub in c['conditions']]
        else:
            raise AutomationError('not condition requires condition or non-empty conditions')
    elif ctype == 'time_window':
        if c.get('after') is None and c.get('before') is None and c.get('days') is None:
            raise AutomationError('time_window requires after, before, or days')
        if c.get('after') is not None:
            _parse_hhmmss(c['after'])
        if c.get('before') is not None:
            _parse_hhmmss(c['before'])
        if c.get('days') is not None:
            _normalize_days(c['days'])
    elif ctype == 'state':
        if not isinstance(c.get('entity_id'), str) or not c['entity_id']:
            raise AutomationError('state condition requires non-empty entity_id')
        checks = ('equals', 'state', 'not_equals', 'above', 'below', 'in')
        if not any(k in c for k in checks):
            raise AutomationError(f'state condition requires one of {checks}')
    else:
        raise AutomationError(f'unsupported condition type: {ctype!r}')
    return c


def _validate_action(action: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(action, dict):
        raise AutomationError('action must be a dict')
    a = copy.deepcopy(action)
    if a.get('type') == 'delay' or ('delay_seconds' in a and 'action' not in a and a.get('type') != 'timer'):
        d = a.get('delay_seconds')
        if not _is_finite_number(d) or d < 0:
            raise AutomationError('delay_seconds must be a non-negative number')
        a['type'] = 'delay'
        a['delay_seconds'] = float(d)
    elif a.get('type') == 'timer':
        dur = a.get('duration_seconds')
        if not _is_finite_number(dur) or dur < 0:
            raise AutomationError('timer duration_seconds must be a non-negative number')
        if not isinstance(a.get('action'), dict):
            raise AutomationError('timer requires a nested action dict')
        a['duration_seconds'] = float(dur)
        a['action'] = _validate_action(a['action'])
    else:
        if not isinstance(a.get('action'), str) or not a['action']:
            raise AutomationError('action step requires non-empty action name')
    return a


def _validate_automation(auto: Automation) -> Automation:
    if not isinstance(auto.automation_id, str) or not _ID_RE.fullmatch(auto.automation_id):
        raise AutomationError(f'invalid automation_id: {auto.automation_id!r}')
    if not auto.triggers:
        raise AutomationError('automation requires at least one trigger')
    if not auto.actions:
        raise AutomationError('automation requires at least one action')
    return Automation(
        automation_id=auto.automation_id,
        triggers=[_validate_trigger(t) for t in auto.triggers],
        actions=[_validate_action(a) for a in auto.actions],
        conditions=[_validate_condition(c) for c in auto.conditions],
        name=auto.name,
        enabled=bool(auto.enabled),
        dry_run=bool(auto.dry_run),
        rollback_on_error=bool(auto.rollback_on_error),
        blueprint_id=auto.blueprint_id,
    )


def instantiate_blueprint(
    blueprint: Blueprint | str,
    automation_id: str,
    inputs: dict[str, Any],
    *,
    name: str | None = None,
    enabled: bool = True,
    dry_run: bool = False,
    rollback_on_error: bool = False,
    registry: dict[str, Blueprint] | None = None,
) -> Automation:
    """Instantiate a Blueprint into a validated Automation."""
    if isinstance(blueprint, str):
        pool = registry if registry is not None else BUILTIN_BLUEPRINTS
        if blueprint not in pool:
            raise AutomationError(f'unknown blueprint {blueprint!r}')
        bp = pool[blueprint]
    else:
        bp = blueprint
    resolved = bp.resolve_inputs(inputs)
    auto = Automation(
        automation_id=automation_id,
        name=name or bp.name,
        triggers=_render_template(bp.triggers, resolved),
        conditions=_render_template(bp.conditions, resolved),
        actions=_render_template(bp.actions, resolved),
        enabled=enabled,
        dry_run=dry_run,
        rollback_on_error=rollback_on_error,
        blueprint_id=bp.blueprint_id,
    )
    return _validate_automation(auto)


class AutomationEngine:
    """Thread-safe event-driven automation runtime."""

    def __init__(
        self,
        executor: Callable[[dict[str, Any], dict[str, Any]], Any] | None = None,
        *,
        trace_path: str | Path | None = None,
        trace_store: TraceStore | None = None,
        clock: Callable[[], float] = time.time,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self._lock = threading.RLock()
        self._executor = executor or (lambda action, ctx: {'ok': True, 'action': action.get('action')})
        self._clock = clock
        self._sleep = sleep_fn
        self._traces = trace_store if trace_store is not None else TraceStore(trace_path)
        self._automations: dict[str, Automation] = {}
        self._blueprints: dict[str, Blueprint] = dict(BUILTIN_BLUEPRINTS)
        self._states: dict[str, Any] = {}
        # Threshold edge-tracking: (automation_id, trigger_idx) -> bool (currently active)
        self._threshold_active: dict[tuple[str, int], bool] = {}
        # Pending for_seconds triggers: (automation_id, trigger_idx) -> dict
        self._pending_for: dict[tuple[str, int], dict[str, Any]] = {}
        # Schedule deduplication & interval state: (automation_id, trigger_idx) -> Any
        self._schedule_state: dict[tuple[str, int], Any] = {}
        # Compiled cron cache: (automation_id, trigger_idx) -> parsed cron tuple
        self._cron_cache: dict[tuple[str, int], tuple[set[int], set[int], set[int], set[int], set[int]]] = {}
        # Pending deferred timers: timer_id -> dict
        self._timers: dict[str, dict[str, Any]] = {}

    def close(self) -> None:
        self._traces.close()

    def register_blueprint(self, blueprint: Blueprint) -> None:
        with self._lock:
            self._blueprints[blueprint.blueprint_id] = blueprint

    def list_blueprints(self) -> list[Blueprint]:
        with self._lock:
            return list(self._blueprints.values())

    def instantiate_blueprint(
        self,
        blueprint_id: str,
        automation_id: str,
        inputs: dict[str, Any],
        *,
        register: bool = True,
        name: str | None = None,
        enabled: bool = True,
        dry_run: bool = False,
        rollback_on_error: bool = False,
    ) -> Automation:
        with self._lock:
            auto = instantiate_blueprint(
                blueprint_id,
                automation_id,
                inputs,
                name=name,
                enabled=enabled,
                dry_run=dry_run,
                rollback_on_error=rollback_on_error,
                registry=self._blueprints,
            )
            if register:
                self.register_automation(auto)
            return auto

    def register_automation(self, automation: Automation) -> Automation:
        validated = _validate_automation(automation)
        now = self._clock()
        with self._lock:
            aid = validated.automation_id
            self._clear_runtime_state_for(aid)
            self._automations[aid] = validated
            for idx, trig in enumerate(validated.triggers):
                key = (aid, idx)
                if trig['type'] == 'schedule':
                    if trig.get('cron') is not None:
                        self._cron_cache[key] = _parse_cron(trig['cron'])
                    elif trig.get('interval_seconds') is not None:
                        self._schedule_state[key] = now
        return validated

    def remove_automation(self, automation_id: str) -> bool:
        with self._lock:
            existed = self._automations.pop(automation_id, None) is not None
            self._clear_runtime_state_for(automation_id)
            return existed

    def _clear_runtime_state_for(self, automation_id: str) -> None:
        for store in (self._threshold_active, self._pending_for, self._schedule_state, self._cron_cache):
            for key in [k for k in store if k[0] == automation_id]:
                del store[key]

    def set_state(self, entity_id: str, state: Any) -> None:
        """Seed or update entity state without firing triggers."""
        with self._lock:
            self._states[entity_id] = copy.deepcopy(state)

    def get_state(self, entity_id: str, default: Any = None) -> Any:
        with self._lock:
            return copy.deepcopy(self._states.get(entity_id, default))

    def emit_state(
        self,
        entity_id: str,
        new_state: Any,
        *,
        ts: float | None = None,
        dry_run: bool | None = None,
    ) -> list[AutomationTrace]:
        """Update entity state and evaluate state_change and numeric_threshold triggers."""
        now = self._clock() if ts is None else float(ts)
        traces: list[AutomationTrace] = []
        with self._lock:
            old_state = self._states.get(entity_id)
            self._states[entity_id] = copy.deepcopy(new_state)
            automations = list(self._automations.values())
            for auto in automations:
                if not auto.enabled:
                    continue
                for idx, trig in enumerate(auto.triggers):
                    ttype = trig['type']
                    if ttype == 'state_change' and trig['entity_id'] == entity_id:
                        trace = self._handle_state_change(auto, idx, trig, old_state, new_state, now, dry_run)
                        if trace is not None:
                            traces.append(trace)
                    elif ttype == 'numeric_threshold' and trig['entity_id'] == entity_id:
                        trace = self._handle_numeric_threshold(auto, idx, trig, old_state, new_state, now, dry_run)
                        if trace is not None:
                            traces.append(trace)
        return traces

    def emit_event(
        self,
        event_type: str,
        *,
        entity_id: str | None = None,
        device_id: str | None = None,
        payload: dict[str, Any] | None = None,
        ts: float | None = None,
        dry_run: bool | None = None,
    ) -> list[AutomationTrace]:
        """Dispatch a device_event to matching automations."""
        now = self._clock() if ts is None else float(ts)
        event_payload = copy.deepcopy(payload or {})
        traces: list[AutomationTrace] = []
        with self._lock:
            for auto in list(self._automations.values()):
                if not auto.enabled:
                    continue
                for trig in auto.triggers:
                    if trig['type'] != 'device_event' or trig['event_type'] != event_type:
                        continue
                    if trig.get('entity_id') is not None and trig['entity_id'] != entity_id:
                        continue
                    if trig.get('device_id') is not None and trig['device_id'] != device_id:
                        continue
                    if trig.get('match') is not None and not _subset_match(event_payload, trig['match']):
                        continue
                    trace = self._execute_automation(
                        auto,
                        trigger_type='device_event',
                        trigger_payload={
                            'event_type': event_type,
                            'entity_id': entity_id,
                            'device_id': device_id,
                            'payload': event_payload,
                        },
                        now=now,
                        dry_run=dry_run,
                    )
                    traces.append(trace)
        return traces

    def tick(self, now: float | None = None, *, dry_run: bool | None = None) -> list[AutomationTrace]:
        """Advance scheduler, pending for_seconds triggers, and deferred timers."""
        ts = self._clock() if now is None else float(now)
        dt = datetime.fromtimestamp(ts, timezone.utc)
        traces: list[AutomationTrace] = []
        with self._lock:
            # 1. Pending for_seconds triggers
            due_pending = [
                (key, entry)
                for key, entry in list(self._pending_for.items())
                if ts >= entry['due_ts']
            ]
            for key, entry in due_pending:
                del self._pending_for[key]
                auto = self._automations.get(key[0])
                if auto is None or not auto.enabled:
                    continue
                traces.append(
                    self._execute_automation(
                        auto,
                        trigger_type=entry['trigger_type'],
                        trigger_payload=entry['trigger_payload'],
                        now=ts,
                        dry_run=dry_run if dry_run is not None else entry['dry_run'],
                    )
                )

            # 2. Schedule triggers
            for auto in list(self._automations.values()):
                if not auto.enabled:
                    continue
                for idx, trig in enumerate(auto.triggers):
                    if trig['type'] != 'schedule':
                        continue
                    if self._schedule_due(auto.automation_id, idx, trig, ts, dt):
                        traces.append(
                            self._execute_automation(
                                auto,
                                trigger_type='schedule',
                                trigger_payload={'schedule': copy.deepcopy(trig), 'tick_ts': ts},
                                now=ts,
                                dry_run=dry_run,
                            )
                        )

            # 3. Deferred timer actions
            due_timers = [
                (tid, entry)
                for tid, entry in list(self._timers.items())
                if ts >= entry['due_ts']
            ]
            for tid, entry in due_timers:
                del self._timers[tid]
                traces.append(self._execute_timer(tid, entry, ts, dry_run))

        return traces

    def _handle_state_change(
        self,
        auto: Automation,
        idx: int,
        trig: dict[str, Any],
        old_state: Any,
        new_state: Any,
        now: float,
        dry_run: bool | None,
    ) -> AutomationTrace | None:
        key = (auto.automation_id, idx)
        has_from = 'from_state' in trig and trig['from_state'] is not None
        has_to = 'to_state' in trig and trig['to_state'] is not None
        from_ok = (not has_from) or (old_state == trig['from_state'])
        to_ok = (not has_to) or (new_state == trig['to_state'])

        if not to_ok:
            self._pending_for.pop(key, None)
            return None
        if not from_ok or old_state == new_state:
            return None

        payload = {
            'entity_id': trig['entity_id'],
            'from_state': copy.deepcopy(old_state),
            'to_state': copy.deepcopy(new_state),
        }
        if trig['for_seconds'] > 0:
            self._pending_for[key] = {
                'due_ts': now + trig['for_seconds'],
                'trigger_type': 'state_change',
                'trigger_payload': payload,
                'dry_run': dry_run,
            }
            return None
        return self._execute_automation(
            auto,
            trigger_type='state_change',
            trigger_payload=payload,
            now=now,
            dry_run=dry_run,
        )

    def _handle_numeric_threshold(
        self,
        auto: Automation,
        idx: int,
        trig: dict[str, Any],
        old_state: Any,
        new_state: Any,
        now: float,
        dry_run: bool | None,
    ) -> AutomationTrace | None:
        key = (auto.automation_id, idx)
        val = _extract_numeric(new_state, trig.get('attribute'))
        if val is None:
            self._threshold_active[key] = False
            self._pending_for.pop(key, None)
            return None

        above = trig.get('above')
        below = trig.get('below')
        in_range = True
        if above is not None and not (val > float(above)):
            in_range = False
        if below is not None and not (val < float(below)):
            in_range = False

        was_active = self._threshold_active.get(key, False)
        self._threshold_active[key] = in_range
        if not in_range:
            self._pending_for.pop(key, None)
            return None
        if was_active:
            return None

        payload = {
            'entity_id': trig['entity_id'],
            'value': val,
            'above': above,
            'below': below,
            'previous': copy.deepcopy(old_state),
        }
        if trig['for_seconds'] > 0:
            self._pending_for[key] = {
                'due_ts': now + trig['for_seconds'],
                'trigger_type': 'numeric_threshold',
                'trigger_payload': payload,
                'dry_run': dry_run,
            }
            return None
        return self._execute_automation(
            auto,
            trigger_type='numeric_threshold',
            trigger_payload=payload,
            now=now,
            dry_run=dry_run,
        )

    def _schedule_due(
        self,
        automation_id: str,
        idx: int,
        trig: dict[str, Any],
        ts: float,
        dt: datetime,
    ) -> bool:
        key = (automation_id, idx)
        if trig.get('cron') is not None:
            parsed = self._cron_cache[key]
            slot = (dt.year, dt.month, dt.day, dt.hour, dt.minute)
            if _cron_matches(parsed, dt) and self._schedule_state.get(key) != slot:
                self._schedule_state[key] = slot
                return True
            return False
        if trig.get('interval_seconds') is not None:
            last = self._schedule_state.get(key)
            if last is None:
                self._schedule_state[key] = ts
                return False
            if ts - last >= trig['interval_seconds']:
                self._schedule_state[key] = ts
                return True
            return False
        if trig.get('at') is not None:
            hh, mm, ss, has_sec = _parse_hhmmss(trig['at'])
            if trig.get('days') is not None and dt.weekday() not in _normalize_days(trig['days']):
                return False
            matched = (
                dt.hour == hh
                and dt.minute == mm
                and (not has_sec or dt.second == ss)
            )
            slot = (dt.year, dt.month, dt.day, dt.hour, dt.minute, dt.second if has_sec else 0)
            if matched and self._schedule_state.get(key) != slot:
                self._schedule_state[key] = slot
                return True
            return False
        return False

    def evaluate_condition(self, cond: dict[str, Any], now: float | None = None) -> tuple[bool, dict[str, Any]]:
        ts = self._clock() if now is None else float(now)
        ctype = cond['type']
        if ctype == 'and':
            children = [self.evaluate_condition(c, ts) for c in cond['conditions']]
            passed = all(ok for ok, _ in children)
            return passed, {'type': 'and', 'passed': passed, 'children': [d for _, d in children]}
        if ctype == 'or':
            children = [self.evaluate_condition(c, ts) for c in cond['conditions']]
            passed = any(ok for ok, _ in children)
            return passed, {'type': 'or', 'passed': passed, 'children': [d for _, d in children]}
        if ctype == 'not':
            if 'condition' in cond:
                ok, detail = self.evaluate_condition(cond['condition'], ts)
                return (not ok), {'type': 'not', 'passed': not ok, 'child': detail}
            children = [self.evaluate_condition(c, ts) for c in cond['conditions']]
            passed = not all(ok for ok, _ in children)
            return passed, {'type': 'not', 'passed': passed, 'children': [d for _, d in children]}
        if ctype == 'time_window':
            dt = datetime.fromtimestamp(ts, timezone.utc)
            passed = True
            if cond.get('days') is not None:
                passed = passed and (dt.weekday() in _normalize_days(cond['days']))
            cur_sec = dt.hour * 3600 + dt.minute * 60 + dt.second
            after_sec = None
            before_sec = None
            if cond.get('after') is not None:
                h, m, s, _ = _parse_hhmmss(cond['after'])
                after_sec = h * 3600 + m * 60 + s
            if cond.get('before') is not None:
                h, m, s, _ = _parse_hhmmss(cond['before'])
                before_sec = h * 3600 + m * 60 + s
            if after_sec is not None and before_sec is not None:
                if after_sec <= before_sec:
                    passed = passed and (after_sec <= cur_sec <= before_sec)
                else:
                    passed = passed and (cur_sec >= after_sec or cur_sec <= before_sec)
            elif after_sec is not None:
                passed = passed and (cur_sec >= after_sec)
            elif before_sec is not None:
                passed = passed and (cur_sec <= before_sec)
            return passed, {'type': 'time_window', 'passed': passed, 'utc_time': dt.strftime('%H:%M:%S')}
        if ctype == 'state':
            cur = self._states.get(cond['entity_id'])
            passed = True
            if 'equals' in cond:
                passed = passed and (cur == cond['equals'])
            if 'state' in cond:
                passed = passed and (cur == cond['state'])
            if 'not_equals' in cond:
                passed = passed and (cur != cond['not_equals'])
            if 'in' in cond:
                passed = passed and (cur in cond['in'])
            if 'above' in cond or 'below' in cond:
                num = _extract_numeric(cur, cond.get('attribute'))
                if num is None:
                    passed = False
                else:
                    if 'above' in cond:
                        passed = passed and (num > float(cond['above']))
                    if 'below' in cond:
                        passed = passed and (num < float(cond['below']))
            return passed, {
                'type': 'state',
                'entity_id': cond['entity_id'],
                'actual': copy.deepcopy(cur),
                'passed': passed,
            }
        raise AutomationError(f'unsupported condition type: {ctype!r}')

    def _execute_automation(
        self,
        auto: Automation,
        *,
        trigger_type: str,
        trigger_payload: dict[str, Any],
        now: float,
        dry_run: bool | None = None,
    ) -> AutomationTrace:
        is_dry = auto.dry_run if dry_run is None else bool(dry_run)
        trace = AutomationTrace(
            run_id=_new_run_id(),
            automation_id=auto.automation_id,
            triggered_at=now,
            trigger_type=trigger_type,
            trigger_payload=trigger_payload,
            dry_run=is_dry,
        )

        # Evaluate top-level conditions (implicit AND)
        all_ok = True
        for cond in auto.conditions:
            ok, detail = self.evaluate_condition(cond, now)
            trace.condition_results.append(detail)
            if not ok:
                all_ok = False
        if not all_ok:
            trace.status = 'condition_failed'
            trace.finished_at = self._clock()
            self._traces.save(trace)
            return trace

        # Execute action sequence
        failed = False
        for idx, step in enumerate(auto.actions):
            t0 = self._clock()
            if step.get('type') == 'delay':
                delay = step['delay_seconds']
                if not is_dry and delay > 0:
                    self._sleep(delay)
                trace.steps.append({
                    'index': idx,
                    'type': 'delay',
                    'delay_seconds': delay,
                    'status': 'dry_run' if is_dry else 'executed',
                    'duration_ms': round((self._clock() - t0) * 1000.0, 3),
                })
                continue

            if step.get('type') == 'timer':
                timer_id = step.get('timer_id') or f'{auto.automation_id}:{idx}'
                due_ts = now + step['duration_seconds']
                if not is_dry:
                    self._timers[timer_id] = {
                        'automation_id': auto.automation_id,
                        'parent_run_id': trace.run_id,
                        'due_ts': due_ts,
                        'action': copy.deepcopy(step['action']),
                    }
                trace.steps.append({
                    'index': idx,
                    'type': 'timer',
                    'timer_id': timer_id,
                    'duration_seconds': step['duration_seconds'],
                    'due_ts': due_ts,
                    'action': copy.deepcopy(step['action']),
                    'status': 'dry_run' if is_dry else 'scheduled',
                    'duration_ms': round((self._clock() - t0) * 1000.0, 3),
                })
                continue

            if is_dry:
                trace.steps.append({
                    'index': idx,
                    'type': 'action',
                    'action': copy.deepcopy(step),
                    'status': 'dry_run',
                    'undo_action': copy.deepcopy(step.get('undo')),
                    'duration_ms': round((self._clock() - t0) * 1000.0, 3),
                })
                continue

            ctx = {
                'run_id': trace.run_id,
                'automation_id': auto.automation_id,
                'step_index': idx,
                'trigger_type': trigger_type,
                'trigger_payload': copy.deepcopy(trigger_payload),
                'rollback': False,
            }
            try:
                result = self._executor(copy.deepcopy(step), ctx)
            except Exception as exc:  # noqa: BLE001
                failed = True
                trace.error = f'{type(exc).__name__}: {exc}'
                trace.steps.append({
                    'index': idx,
                    'type': 'action',
                    'action': copy.deepcopy(step),
                    'status': 'failed',
                    'error': trace.error,
                    'duration_ms': round((self._clock() - t0) * 1000.0, 3),
                })
                break

            undo_spec = step.get('undo')
            if isinstance(result, dict) and result.get('undo') is not None:
                undo_spec = result['undo']
            trace.steps.append({
                'index': idx,
                'type': 'action',
                'action': copy.deepcopy(step),
                'status': 'executed',
                'result': copy.deepcopy(result),
                'undo_action': copy.deepcopy(undo_spec),
                'duration_ms': round((self._clock() - t0) * 1000.0, 3),
            })

        if failed:
            trace.status = 'failed'
            trace.finished_at = self._clock()
            self._traces.save(trace)
            if auto.rollback_on_error:
                return self.undo_run(trace.run_id)
            return trace

        trace.status = 'dry_run' if is_dry else 'completed'
        trace.finished_at = self._clock()
        self._traces.save(trace)
        return trace

    def _execute_timer(
        self,
        timer_id: str,
        entry: dict[str, Any],
        now: float,
        dry_run: bool | None,
    ) -> AutomationTrace:
        is_dry = bool(dry_run) if dry_run is not None else False
        action = entry['action']
        trace = AutomationTrace(
            run_id=_new_run_id(),
            automation_id=entry['automation_id'],
            triggered_at=now,
            trigger_type='timer',
            trigger_payload={'timer_id': timer_id, 'parent_run_id': entry['parent_run_id']},
            dry_run=is_dry,
        )
        t0 = self._clock()
        if is_dry:
            trace.steps.append({'index': 0, 'type': 'action', 'action': copy.deepcopy(action), 'status': 'dry_run'})
            trace.status = 'dry_run'
        else:
            ctx = {
                'run_id': trace.run_id,
                'automation_id': entry['automation_id'],
                'step_index': 0,
                'trigger_type': 'timer',
                'timer_id': timer_id,
                'rollback': False,
            }
            try:
                result = self._executor(copy.deepcopy(action), ctx)
                undo_spec = result.get('undo') if (isinstance(result, dict) and result.get('undo') is not None) else action.get('undo')
                trace.steps.append({
                    'index': 0,
                    'type': 'action',
                    'action': copy.deepcopy(action),
                    'status': 'executed',
                    'result': copy.deepcopy(result),
                    'undo_action': copy.deepcopy(undo_spec),
                    'duration_ms': round((self._clock() - t0) * 1000.0, 3),
                })
                trace.status = 'completed'
            except Exception as exc:  # noqa: BLE001
                trace.error = f'{type(exc).__name__}: {exc}'
                trace.steps.append({
                    'index': 0,
                    'type': 'action',
                    'action': copy.deepcopy(action),
                    'status': 'failed',
                    'error': trace.error,
                    'duration_ms': round((self._clock() - t0) * 1000.0, 3),
                })
                trace.status = 'failed'
        trace.finished_at = self._clock()
        self._traces.save(trace)
        return trace

    def undo_run(self, run_id: str) -> AutomationTrace:
        """Roll back executed actions of a prior run in LIFO order."""
        with self._lock:
            trace = self._traces.get(run_id)
            if trace is None:
                raise AutomationError(f'unknown run_id: {run_id!r}')
            if trace.dry_run:
                raise AutomationError(f'cannot undo dry_run trace {run_id!r}')
            if trace.status == 'rolled_back':
                raise AutomationError(f'run {run_id!r} was already rolled back')

            rollback_failed = False
            for step in reversed(trace.steps):
                if step.get('status') != 'executed':
                    continue
                undo_action = step.get('undo_action')
                if not isinstance(undo_action, dict):
                    continue
                t0 = self._clock()
                ctx = {
                    'run_id': trace.run_id,
                    'automation_id': trace.automation_id,
                    'step_index': step.get('index'),
                    'rollback': True,
                }
                try:
                    res = self._executor(copy.deepcopy(undo_action), ctx)
                    trace.rollback_steps.append({
                        'step_index': step.get('index'),
                        'undo_action': copy.deepcopy(undo_action),
                        'status': 'reverted',
                        'result': copy.deepcopy(res),
                        'duration_ms': round((self._clock() - t0) * 1000.0, 3),
                    })
                except Exception as exc:  # noqa: BLE001
                    rollback_failed = True
                    trace.rollback_steps.append({
                        'step_index': step.get('index'),
                        'undo_action': copy.deepcopy(undo_action),
                        'status': 'failed',
                        'error': f'{type(exc).__name__}: {exc}',
                        'duration_ms': round((self._clock() - t0) * 1000.0, 3),
                    })

            trace.status = 'rollback_failed' if rollback_failed else 'rolled_back'
            trace.finished_at = self._clock()
            self._traces.save(trace)
            return trace

    def get_trace(self, run_id: str) -> AutomationTrace | None:
        return self._traces.get(run_id)

    def list_traces(self, automation_id: str | None = None, *, limit: int = 50) -> list[AutomationTrace]:
        return self._traces.list(automation_id=automation_id, limit=limit)
