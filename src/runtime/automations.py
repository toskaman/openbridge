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

from contextlib import contextmanager
import copy
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone, tzinfo
import inspect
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
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError, available_timezones as zone_names

MAX_TRACES = 2048
_ID_RE = re.compile(r'[A-Za-z0-9_.-]{1,96}')
_TIME_RE = re.compile(r'^(\d{1,2}):(\d{2})(?::(\d{2}))?$')
_SOLAR_TIME_RE = re.compile(r'^(sunrise|sunset)(?:\s*([+-]\d+(?:\.\d+)?))?$', re.IGNORECASE)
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

    def __init__(
        self,
        *args: Any,
        code: str | None = None,
        detail: Any = None,
    ) -> None:
        super().__init__(*args)
        self.code = code
        self.detail = detail


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).isoformat()


def _new_run_id() -> str:
    return 'run-' + uuid.uuid4().hex[:16]


def _is_finite_number(val: Any) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(val)


def _resolve_tz(tz: str | tzinfo | None, fallback: str = 'UTC') -> tzinfo:
    if isinstance(tz, tzinfo):
        return tz
    raw = tz if tz is not None else fallback
    if raw is None:
        return timezone.utc
    if not isinstance(raw, str):
        raise AutomationError(f'invalid timezone: {raw!r}', code='invalid_timezone')
    name = raw.strip()
    if not name or name.upper() in ('UTC', 'Z', 'ETC/UTC'):
        return timezone.utc
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, KeyError, ValueError) as exc:
        # Windows has no time zone database of its own: Python then needs the tzdata package ([tz] extra).
        hint = '' if zone_names() else '; this PC has no time zone data: python -m pip install tzdata'
        raise AutomationError(f'invalid timezone: {name!r}{hint}', code='invalid_timezone') from exc


def _tz_label(tz: tzinfo) -> str:
    if tz is timezone.utc:
        return 'UTC'
    return getattr(tz, 'key', str(tz))


def _solar_params(jd: float) -> tuple[float, float]:
    t = (jd - 2451545.0) / 36525.0
    l0 = (280.46646 + t * (36000.76983 + 0.0003032 * t)) % 360.0
    m = 357.52911 + t * (35999.05029 - 0.0001537 * t)
    e = 0.016708634 - t * (0.000042037 + 0.0000001267 * t)
    m_rad = math.radians(m)
    c = (
        math.sin(m_rad) * (1.914602 - t * (0.004817 + 0.000014 * t))
        + math.sin(2.0 * m_rad) * (0.019993 - 0.000101 * t)
        + math.sin(3.0 * m_rad) * 0.000289
    )
    true_long = l0 + c
    omega = 125.04 - 1934.136 * t
    lam = true_long - 0.00569 - 0.00478 * math.sin(math.radians(omega))
    obliq0 = 23.0 + (26.0 + (21.448 - t * (46.815 + t * (0.00059 - t * 0.001813))) / 60.0) / 60.0
    obliq = obliq0 + 0.00256 * math.cos(math.radians(omega))
    decl = math.asin(math.sin(math.radians(obliq)) * math.sin(math.radians(lam)))
    y = math.tan(math.radians(obliq / 2.0)) ** 2
    l0_rad = math.radians(l0)
    eq_time = 4.0 * math.degrees(
        y * math.sin(2.0 * l0_rad)
        - 2.0 * e * math.sin(m_rad)
        + 4.0 * e * y * math.sin(m_rad) * math.cos(2.0 * l0_rad)
        - 0.5 * y * y * math.sin(4.0 * l0_rad)
        - 1.25 * e * e * math.sin(2.0 * m_rad)
    )
    return decl, eq_time


def compute_solar_times(
    day: date | datetime,
    latitude: float,
    longitude: float,
    tz: str | tzinfo | None = timezone.utc,
) -> tuple[datetime | None, datetime | None]:
    """Compute NOAA (sunrise_dt, sunset_dt) in pure stdlib math for day/lat/lon/tz."""
    if not _is_finite_number(latitude) or not (-90.0 <= float(latitude) <= 90.0):
        raise AutomationError(f'invalid latitude: {latitude!r}', code='invalid_coordinates')
    if not _is_finite_number(longitude) or not (-180.0 <= float(longitude) <= 180.0):
        raise AutomationError(f'invalid longitude: {longitude!r}', code='invalid_coordinates')
    tz_obj = _resolve_tz(tz)
    day_date = day.date() if isinstance(day, datetime) else day
    lat_f = float(latitude)
    lon_f = float(longitude)
    lat_rad = math.radians(lat_f)
    zenith_cos = math.cos(math.radians(90.833))

    local_noon = datetime(day_date.year, day_date.month, day_date.day, 12, 0, 0, tzinfo=tz_obj)
    noon_utc = local_noon.astimezone(timezone.utc)
    utc_base = datetime(day_date.year, day_date.month, day_date.day, 0, 0, 0, tzinfo=timezone.utc)

    def _dt_to_jd(dt_u: datetime) -> float:
        return dt_u.timestamp() / 86400.0 + 2440587.5

    def _calc(sign: float) -> datetime | None:
        decl, eq_time = _solar_params(_dt_to_jd(noon_utc))
        denom = math.cos(lat_rad) * math.cos(decl)
        if abs(denom) < 1e-12:
            return None
        cos_ha = (zenith_cos / denom) - math.tan(lat_rad) * math.tan(decl)
        if cos_ha > 1.0 or cos_ha < -1.0:
            return None
        ha_deg = math.degrees(math.acos(cos_ha))
        solar_noon_min = 720.0 - 4.0 * lon_f - eq_time
        approx_noon = utc_base + timedelta(minutes=solar_noon_min)
        day_shift = round((noon_utc - approx_noon).total_seconds() / 86400.0)
        base = utc_base + timedelta(days=day_shift)
        evt_utc = base + timedelta(minutes=solar_noon_min + sign * 4.0 * ha_deg)
        decl2, eq_time2 = _solar_params(_dt_to_jd(evt_utc))
        denom2 = math.cos(lat_rad) * math.cos(decl2)
        if abs(denom2) < 1e-12:
            return None
        cos_ha2 = (zenith_cos / denom2) - math.tan(lat_rad) * math.tan(decl2)
        if cos_ha2 > 1.0 or cos_ha2 < -1.0:
            return None
        ha_deg2 = math.degrees(math.acos(cos_ha2))
        evt_utc2 = base + timedelta(minutes=720.0 - 4.0 * lon_f - eq_time2 + sign * 4.0 * ha_deg2)
        return evt_utc2.astimezone(tz_obj)

    return _calc(-1.0), _calc(1.0)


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
    scope: str = 'household'
    owner: str = 'owner'
    paused: bool = False
    favorite: bool = False
    consent_granted: bool = False
    draft_errors: list[str] = field(default_factory=list)
    timezone_name: str = 'UTC'
    latitude: float | None = None
    longitude: float | None = None
    source: str = 'manual'
    script_source: str | None = None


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
        if t.get('timezone') is not None:
            _resolve_tz(t['timezone'])
    elif ttype in ('sunrise', 'sunset'):
        offset = t.get('offset_minutes', 0)
        if not _is_finite_number(offset):
            raise AutomationError(f'{ttype} offset_minutes must be numeric')
        t['offset_minutes'] = float(offset)
        if t.get('days') is not None:
            _normalize_days(t['days'])
        if t.get('timezone') is not None:
            _resolve_tz(t['timezone'])
        if t.get('latitude') is not None and (
            not _is_finite_number(t['latitude']) or not (-90.0 <= float(t['latitude']) <= 90.0)
        ):
            raise AutomationError(f'invalid latitude: {t["latitude"]!r}', code='invalid_coordinates')
        if t.get('longitude') is not None and (
            not _is_finite_number(t['longitude']) or not (-180.0 <= float(t['longitude']) <= 180.0)
        ):
            raise AutomationError(f'invalid longitude: {t["longitude"]!r}', code='invalid_coordinates')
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
        for bound in ('after', 'before'):
            raw_bound = c.get(bound)
            if raw_bound is not None:
                if not (isinstance(raw_bound, str) and _SOLAR_TIME_RE.match(raw_bound.strip())):
                    _parse_hhmmss(raw_bound)
        if c.get('days') is not None:
            _normalize_days(c['days'])
        if c.get('timezone') is not None:
            _resolve_tz(c['timezone'])
    elif ctype in ('sunrise', 'sunset'):
        offset = c.get('offset_minutes', 0)
        if not _is_finite_number(offset):
            raise AutomationError(f'{ctype} offset_minutes must be numeric')
        c['offset_minutes'] = float(offset)
        if c.get('window_minutes') is not None:
            wm = c['window_minutes']
            if not _is_finite_number(wm) or wm < 0:
                raise AutomationError(f'{ctype} window_minutes must be a non-negative number')
            c['window_minutes'] = float(wm)
        for key in ('mode', 'relation'):
            if c.get(key) is not None and c[key] not in ('after', 'before'):
                raise AutomationError(f'{ctype} {key} must be "after" or "before"')
        if c.get('days') is not None:
            _normalize_days(c['days'])
        if c.get('timezone') is not None:
            _resolve_tz(c['timezone'])
        if c.get('latitude') is not None and (
            not _is_finite_number(c['latitude']) or not (-90.0 <= float(c['latitude']) <= 90.0)
        ):
            raise AutomationError(f'invalid latitude: {c["latitude"]!r}', code='invalid_coordinates')
        if c.get('longitude') is not None and (
            not _is_finite_number(c['longitude']) or not (-180.0 <= float(c['longitude']) <= 180.0)
        ):
            raise AutomationError(f'invalid longitude: {c["longitude"]!r}', code='invalid_coordinates')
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


def _needs_location_missing(item: Any, auto: Automation) -> bool:
    if not isinstance(item, dict):
        return False
    has_auto = _is_finite_number(auto.latitude) and _is_finite_number(auto.longitude)
    itype = item.get('type')
    if itype in ('sunrise', 'sunset'):
        has_item = _is_finite_number(item.get('latitude')) and _is_finite_number(item.get('longitude'))
        return not (has_auto or has_item)
    if itype == 'time_window':
        uses_solar = any(
            isinstance(item.get(k), str) and _SOLAR_TIME_RE.match(item[k].strip())
            for k in ('after', 'before')
        )
        if uses_solar:
            has_item = _is_finite_number(item.get('latitude')) and _is_finite_number(item.get('longitude'))
            return not (has_auto or has_item)
        return False
    if itype in ('and', 'or'):
        return any(_needs_location_missing(sub, auto) for sub in (item.get('conditions') or []))
    if itype == 'not':
        if 'condition' in item and _needs_location_missing(item['condition'], auto):
            return True
        return any(_needs_location_missing(sub, auto) for sub in (item.get('conditions') or []))
    return False


def _extract_known_devices(devices: Any) -> set[str] | None:
    if devices is None:
        return None
    known: set[str] = set()
    if isinstance(devices, dict):
        known.update(str(k) for k in devices.keys())
        for val in devices.values():
            if isinstance(val, dict):
                for key in ('id', 'device_id', 'entity_id'):
                    if isinstance(val.get(key), str) and val[key]:
                        known.add(val[key])
    elif isinstance(devices, (set, frozenset, list, tuple)):
        for item in devices:
            if isinstance(item, str) and item:
                known.add(item)
            elif isinstance(item, dict):
                for key in ('id', 'device_id', 'entity_id'):
                    if isinstance(item.get(key), str) and item[key]:
                        known.add(item[key])
    return known


def _collect_device_refs(auto: Automation) -> list[str]:
    refs: list[str] = []

    def _walk_cond(cond: Any) -> None:
        if not isinstance(cond, dict):
            return
        ctype = cond.get('type')
        if ctype == 'state' and isinstance(cond.get('entity_id'), str) and cond['entity_id']:
            refs.append(cond['entity_id'])
        elif ctype in ('and', 'or'):
            for sub in cond.get('conditions') or []:
                _walk_cond(sub)
        elif ctype == 'not':
            if 'condition' in cond:
                _walk_cond(cond['condition'])
            for sub in cond.get('conditions') or []:
                _walk_cond(sub)

    def _walk_action(act: Any) -> None:
        if not isinstance(act, dict):
            return
        for key in ('entity_id', 'device_id', 'target'):
            val = act.get(key)
            if isinstance(val, str) and val:
                refs.append(val)
        if act.get('type') == 'timer' and isinstance(act.get('action'), dict):
            _walk_action(act['action'])

    for trig in auto.triggers or []:
        if isinstance(trig, dict):
            for key in ('entity_id', 'device_id'):
                val = trig.get(key)
                if isinstance(val, str) and val:
                    refs.append(val)
    for cond in auto.conditions or []:
        _walk_cond(cond)
    for act in auto.actions or []:
        _walk_action(act)
    return refs


def validate_automation_detailed(auto: Automation, devices: Any = None) -> list[str]:
    """Validate an Automation and return a list of structured error strings."""
    errors: list[str] = []
    if not isinstance(auto.automation_id, str) or not _ID_RE.fullmatch(auto.automation_id):
        errors.append(f'invalid_automation_id: {auto.automation_id!r}')
    if auto.scope not in ('household', 'personal'):
        errors.append(f'invalid_scope: {auto.scope!r}')
    try:
        _resolve_tz(auto.timezone_name)
    except AutomationError as exc:
        errors.append(f'invalid_timezone: {exc}')
    if auto.latitude is not None and (
        not _is_finite_number(auto.latitude) or not (-90.0 <= float(auto.latitude) <= 90.0)
    ):
        errors.append(f'invalid_coordinates: invalid latitude {auto.latitude!r}')
    if auto.longitude is not None and (
        not _is_finite_number(auto.longitude) or not (-180.0 <= float(auto.longitude) <= 180.0)
    ):
        errors.append(f'invalid_coordinates: invalid longitude {auto.longitude!r}')

    if not auto.triggers:
        errors.append('missing_triggers: automation requires at least one trigger')
    else:
        for idx, trig in enumerate(auto.triggers):
            try:
                _validate_trigger(trig)
            except AutomationError as exc:
                errors.append(f'invalid_trigger[{idx}]: {exc}')

    for idx, cond in enumerate(auto.conditions or []):
        try:
            _validate_condition(cond)
        except AutomationError as exc:
            errors.append(f'invalid_condition[{idx}]: {exc}')

    if not auto.actions:
        errors.append('missing_actions: automation requires at least one action')
    else:
        for idx, act in enumerate(auto.actions):
            try:
                _validate_action(act)
            except AutomationError as exc:
                errors.append(f'invalid_action[{idx}]: {exc}')

    if any(_needs_location_missing(t, auto) for t in (auto.triggers or [])) or any(
        _needs_location_missing(c, auto) for c in (auto.conditions or [])
    ):
        errors.append('missing_location: sunrise/sunset requires latitude and longitude')

    known_devices = _extract_known_devices(devices)
    if known_devices is not None:
        seen_unknown: set[str] = set()
        for ref in _collect_device_refs(auto):
            if ref not in known_devices and ref not in seen_unknown:
                seen_unknown.add(ref)
                errors.append(f'unknown_device: {ref!r} not found')

    return errors


def _validate_automation(auto: Automation) -> Automation:
    if not isinstance(auto.automation_id, str) or not _ID_RE.fullmatch(auto.automation_id):
        raise AutomationError(f'invalid automation_id: {auto.automation_id!r}', code='invalid_automation_id')
    if not auto.triggers:
        raise AutomationError('automation requires at least one trigger', code='missing_triggers')
    if not auto.actions:
        raise AutomationError('automation requires at least one action', code='missing_actions')
    if auto.scope not in ('household', 'personal'):
        raise AutomationError(f'invalid scope: {auto.scope!r}', code='invalid_scope')
    _resolve_tz(auto.timezone_name)
    if auto.latitude is not None and (
        not _is_finite_number(auto.latitude) or not (-90.0 <= float(auto.latitude) <= 90.0)
    ):
        raise AutomationError(f'invalid latitude: {auto.latitude!r}', code='invalid_coordinates')
    if auto.longitude is not None and (
        not _is_finite_number(auto.longitude) or not (-180.0 <= float(auto.longitude) <= 180.0)
    ):
        raise AutomationError(f'invalid longitude: {auto.longitude!r}', code='invalid_coordinates')
    validated_triggers = [_validate_trigger(t) for t in auto.triggers]
    validated_actions = [_validate_action(a) for a in auto.actions]
    validated_conditions = [_validate_condition(c) for c in auto.conditions]
    if any(_needs_location_missing(t, auto) for t in validated_triggers) or any(
        _needs_location_missing(c, auto) for c in validated_conditions
    ):
        raise AutomationError(
            'missing_location: sunrise/sunset requires latitude and longitude',
            code='missing_location',
        )
    return Automation(
        automation_id=auto.automation_id,
        triggers=validated_triggers,
        actions=validated_actions,
        conditions=validated_conditions,
        name=auto.name,
        enabled=bool(auto.enabled),
        dry_run=bool(auto.dry_run),
        rollback_on_error=bool(auto.rollback_on_error),
        blueprint_id=auto.blueprint_id,
        scope=auto.scope,
        owner=str(auto.owner or 'owner'),
        paused=bool(auto.paused),
        favorite=bool(auto.favorite),
        consent_granted=bool(auto.consent_granted),
        draft_errors=list(auto.draft_errors),
        timezone_name=auto.timezone_name or 'UTC',
        latitude=float(auto.latitude) if auto.latitude is not None else None,
        longitude=float(auto.longitude) if auto.longitude is not None else None,
        source=str(auto.source or 'manual'),
        script_source=auto.script_source,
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
        default_tz: str = 'UTC',
        require_consent: bool = False,
        non_blocking_delays: bool = False,
    ) -> None:
        _resolve_tz(default_tz)
        self._lock = threading.RLock()
        self._executor = executor or (lambda action, ctx: {'ok': True, 'action': action.get('action')})
        self._clock = clock
        self._sleep = sleep_fn
        self.default_tz = default_tz
        self.require_consent = bool(require_consent)
        self._non_blocking_delays = bool(non_blocking_delays)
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
        # Pending non-blocking delay continuations: run_id -> dict
        self._continuations: dict[str, dict[str, Any]] = {}
        # Active automation IDs currently executing
        self._active_runs: set[str] = set()
        self._active_run_counts: dict[str, int] = {}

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

    @contextmanager
    def _unlocked(self):
        depth = 0
        while True:
            try:
                self._lock.release()
                depth += 1
            except RuntimeError:
                break
        try:
            yield
        finally:
            for _ in range(depth):
                self._lock.acquire()

    def _mark_run_active(self, automation_id: str) -> None:
        self._active_run_counts[automation_id] = self._active_run_counts.get(automation_id, 0) + 1
        self._active_runs.add(automation_id)

    def _mark_run_inactive(self, automation_id: str) -> None:
        remaining = self._active_run_counts.get(automation_id, 0) - 1
        if remaining <= 0:
            self._active_run_counts.pop(automation_id, None)
            self._active_runs.discard(automation_id)
        else:
            self._active_run_counts[automation_id] = remaining

    def _check_not_running(self, automation_id: str) -> None:
        if automation_id in self._active_runs:
            raise AutomationError(
                f'cannot modify automation {automation_id!r} while it is running',
                code='automation_running',
                detail={'automation_id': automation_id},
            )

    def _init_schedule_state_for(self, auto: Automation, now: float) -> None:
        aid = auto.automation_id
        for idx, trig in enumerate(auto.triggers):
            key = (aid, idx)
            if trig.get('type') == 'schedule':
                if trig.get('cron') is not None and key not in self._cron_cache:
                    self._cron_cache[key] = _parse_cron(trig['cron'])
                elif trig.get('interval_seconds') is not None and key not in self._schedule_state:
                    self._schedule_state[key] = now

    def _check_rbac(self, auto: Automation, *, actor: str, role: str) -> None:
        if auto.scope == 'personal':
            if actor != auto.owner:
                raise AutomationError(
                    f'actor {actor!r} cannot modify personal automation owned by {auto.owner!r}',
                    code='forbidden',
                    detail={'scope': 'personal', 'owner': auto.owner, 'actor': actor},
                )
        elif role not in ('owner', 'admin'):
            raise AutomationError(
                f'role {role!r} cannot modify household automation {auto.automation_id!r}',
                code='forbidden',
                detail={'scope': auto.scope, 'role': role},
            )

    def ensure_unique_name(self, name: str, *, exclude_id: str | None = None) -> str:
        base = (name or '').strip() or 'Automation'
        with self._lock:
            existing = {
                a.name.strip().lower()
                for aid, a in self._automations.items()
                if aid != exclude_id and a.name
            }
        if base.lower() not in existing:
            return base
        idx = 2
        while f'{base} ({idx})'.lower() in existing:
            idx += 1
        return f'{base} ({idx})'

    def validate_automation_detailed(self, automation: Automation, devices: Any = None) -> list[str]:
        return validate_automation_detailed(automation, devices=devices)

    def register_draft(self, automation: Automation, *, devices: Any = None) -> Automation:
        """Register an automation as a disabled draft capturing detailed validation errors."""
        if not isinstance(automation.automation_id, str) or not _ID_RE.fullmatch(automation.automation_id):
            raise AutomationError(
                f'invalid automation_id: {automation.automation_id!r}',
                code='invalid_automation_id',
            )
        errors = validate_automation_detailed(automation, devices=devices)
        draft = copy.deepcopy(automation)
        draft.enabled = False
        draft.draft_errors = list(errors)
        with self._lock:
            aid = draft.automation_id
            self._check_not_running(aid)
            self._clear_runtime_state_for(aid)
            self._automations[aid] = draft
        return draft

    def register_automation(self, automation: Automation) -> Automation:
        validated = _validate_automation(automation)
        now = self._clock()
        with self._lock:
            aid = validated.automation_id
            self._check_not_running(aid)
            self._clear_runtime_state_for(aid)
            self._automations[aid] = validated
            self._init_schedule_state_for(validated, now)
        return validated

    def remove_automation(self, automation_id: str) -> bool:
        with self._lock:
            self._check_not_running(automation_id)
            existed = self._automations.pop(automation_id, None) is not None
            self._clear_runtime_state_for(automation_id)
            return existed

    def get_automation(self, automation_id: str) -> Automation | None:
        with self._lock:
            return self._automations.get(automation_id)

    def list_automations(self) -> list[Automation]:
        with self._lock:
            return list(self._automations.values())

    def set_enabled(
        self,
        automation_id: str,
        enabled: bool,
        *,
        actor: str = 'owner',
        role: str = 'owner',
    ) -> Automation:
        with self._lock:
            auto = self._automations.get(automation_id)
            if auto is None:
                raise AutomationError(f'unknown automation_id: {automation_id!r}', code='not_found')
            self._check_not_running(automation_id)
            self._check_rbac(auto, actor=actor, role=role)
            if enabled:
                if auto.draft_errors:
                    raise AutomationError(
                        f'cannot enable automation {automation_id!r} with draft errors',
                        code='draft_errors',
                        detail=list(auto.draft_errors),
                    )
                if self.require_consent and not auto.consent_granted:
                    raise AutomationError(
                        f'consent required to enable automation {automation_id!r}',
                        code='consent_required',
                    )
                self._init_schedule_state_for(auto, self._clock())
            auto.enabled = bool(enabled)
            return auto

    def set_paused(
        self,
        automation_id: str,
        paused: bool,
        *,
        actor: str = 'owner',
        role: str = 'owner',
    ) -> Automation:
        with self._lock:
            auto = self._automations.get(automation_id)
            if auto is None:
                raise AutomationError(f'unknown automation_id: {automation_id!r}', code='not_found')
            self._check_not_running(automation_id)
            self._check_rbac(auto, actor=actor, role=role)
            auto.paused = bool(paused)
            return auto

    def set_favorite(self, automation_id: str, favorite: bool) -> Automation:
        with self._lock:
            auto = self._automations.get(automation_id)
            if auto is None:
                raise AutomationError(f'unknown automation_id: {automation_id!r}', code='not_found')
            auto.favorite = bool(favorite)
            return auto

    def _clear_runtime_state_for(self, automation_id: str) -> None:
        for store in (self._threshold_active, self._pending_for, self._schedule_state, self._cron_cache):
            for key in [k for k in store if k[0] == automation_id]:
                del store[key]
        for cid in [k for k, entry in self._continuations.items() if entry.get('automation_id') == automation_id]:
            del self._continuations[cid]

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
                if not auto.enabled or auto.paused:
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
                if not auto.enabled or auto.paused:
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
        """Advance scheduler, pending continuations, for_seconds triggers, and deferred timers."""
        ts = self._clock() if now is None else float(now)
        dt = datetime.fromtimestamp(ts, timezone.utc)
        traces: list[AutomationTrace] = []
        with self._lock:
            # 0. Due non-blocking delay continuations
            due_conts = [
                (cid, entry)
                for cid, entry in list(self._continuations.items())
                if ts >= entry['due_ts']
            ]
            for cid, entry in due_conts:
                del self._continuations[cid]
                auto = self._automations.get(entry['automation_id'])
                if auto is None or not auto.enabled or auto.paused:
                    continue
                traces.append(self._resume_continuation(auto, entry, ts, dry_run))

            # 1. Pending for_seconds triggers
            due_pending = [
                (key, entry)
                for key, entry in list(self._pending_for.items())
                if ts >= entry['due_ts']
            ]
            for key, entry in due_pending:
                del self._pending_for[key]
                auto = self._automations.get(key[0])
                if auto is None or not auto.enabled or auto.paused:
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

            # 2. Schedule and solar triggers
            for auto in list(self._automations.values()):
                if not auto.enabled or auto.paused:
                    continue
                for idx, trig in enumerate(auto.triggers):
                    if trig['type'] not in ('schedule', 'sunrise', 'sunset'):
                        continue
                    if self._schedule_due(auto.automation_id, idx, trig, ts, dt):
                        traces.append(
                            self._execute_automation(
                                auto,
                                trigger_type=trig['type'],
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
        auto = self._automations.get(automation_id)
        if auto is not None and (not auto.enabled or auto.paused):
            return False
        tz = _resolve_tz(trig.get('timezone') or (auto.timezone_name if auto else None), self.default_tz)
        local_dt = datetime.fromtimestamp(ts, tz)
        key = (automation_id, idx)

        ttype = trig.get('type')
        if ttype in ('sunrise', 'sunset'):
            if trig.get('days') is not None and local_dt.weekday() not in _normalize_days(trig['days']):
                return False
            lat = trig.get('latitude') if trig.get('latitude') is not None else (auto.latitude if auto else None)
            lon = trig.get('longitude') if trig.get('longitude') is not None else (auto.longitude if auto else None)
            if lat is None or lon is None:
                return False
            offset_min = float(trig.get('offset_minutes', 0.0))
            candidate_days = [local_dt.date()]
            if offset_min < 0:
                candidate_days.append(local_dt.date() + timedelta(days=1))
            elif offset_min > 0:
                candidate_days.append(local_dt.date() - timedelta(days=1))
            for cand_day in candidate_days:
                sr, ss = compute_solar_times(cand_day, lat, lon, tz)
                base = sr if ttype == 'sunrise' else ss
                if base is None:
                    continue
                target = base + timedelta(minutes=offset_min)
                same_min = (
                    local_dt.year == target.year
                    and local_dt.month == target.month
                    and local_dt.day == target.day
                    and local_dt.hour == target.hour
                    and local_dt.minute == target.minute
                )
                within_window = 0.0 <= (ts - target.timestamp()) < 60.0
                if same_min or within_window:
                    slot = (ttype, target.year, target.month, target.day, target.fold)
                    if self._schedule_state.get(key) != slot:
                        self._schedule_state[key] = slot
                        return True
                    return False
            return False

        if trig.get('cron') is not None:
            parsed = self._cron_cache.get(key)
            if parsed is None:
                parsed = _parse_cron(trig['cron'])
                self._cron_cache[key] = parsed
            slot = (local_dt.year, local_dt.month, local_dt.day, local_dt.hour, local_dt.minute, local_dt.fold)
            if _cron_matches(parsed, local_dt) and self._schedule_state.get(key) != slot:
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
            if trig.get('days') is not None and local_dt.weekday() not in _normalize_days(trig['days']):
                return False
            matched = (
                local_dt.hour == hh
                and local_dt.minute == mm
                and (not has_sec or local_dt.second == ss)
            )
            slot = (
                local_dt.year,
                local_dt.month,
                local_dt.day,
                local_dt.hour,
                local_dt.minute,
                local_dt.second if has_sec else 0,
                local_dt.fold,
            )
            if matched and self._schedule_state.get(key) != slot:
                self._schedule_state[key] = slot
                return True
            return False
        return False

    def evaluate_condition(
        self,
        cond: dict[str, Any],
        now: float | None = None,
        *,
        auto: Automation | None = None,
    ) -> tuple[bool, dict[str, Any]]:
        ts = self._clock() if now is None else float(now)
        ctype = cond['type']
        if ctype == 'and':
            children = [self.evaluate_condition(c, ts, auto=auto) for c in cond['conditions']]
            passed = all(ok for ok, _ in children)
            return passed, {'type': 'and', 'passed': passed, 'children': [d for _, d in children]}
        if ctype == 'or':
            children = [self.evaluate_condition(c, ts, auto=auto) for c in cond['conditions']]
            passed = any(ok for ok, _ in children)
            return passed, {'type': 'or', 'passed': passed, 'children': [d for _, d in children]}
        if ctype == 'not':
            if 'condition' in cond:
                ok, detail = self.evaluate_condition(cond['condition'], ts, auto=auto)
                return (not ok), {'type': 'not', 'passed': not ok, 'child': detail}
            children = [self.evaluate_condition(c, ts, auto=auto) for c in cond['conditions']]
            passed = not all(ok for ok, _ in children)
            return passed, {'type': 'not', 'passed': passed, 'children': [d for _, d in children]}
        if ctype == 'time_window':
            tz = _resolve_tz(cond.get('timezone') or (auto.timezone_name if auto else None), self.default_tz)
            dt = datetime.fromtimestamp(ts, tz)
            utc_dt = datetime.fromtimestamp(ts, timezone.utc)
            passed = True
            if cond.get('days') is not None:
                passed = passed and (dt.weekday() in _normalize_days(cond['days']))
            cur_sec = dt.hour * 3600 + dt.minute * 60 + dt.second
            lat = cond.get('latitude') if cond.get('latitude') is not None else (auto.latitude if auto else None)
            lon = cond.get('longitude') if cond.get('longitude') is not None else (auto.longitude if auto else None)

            def _bound_sec(raw_val: Any) -> int | None:
                if raw_val is None:
                    return None
                if isinstance(raw_val, str):
                    sm = _SOLAR_TIME_RE.match(raw_val.strip())
                    if sm:
                        if lat is None or lon is None:
                            return None
                        sr_dt, ss_dt = compute_solar_times(dt.date(), lat, lon, tz)
                        base_dt = sr_dt if sm.group(1).lower() == 'sunrise' else ss_dt
                        if base_dt is None:
                            return None
                        off = float(sm.group(2)) if sm.group(2) else 0.0
                        adj = base_dt + timedelta(minutes=off)
                        return adj.hour * 3600 + adj.minute * 60 + adj.second
                h, m, s, _ = _parse_hhmmss(raw_val)
                return h * 3600 + m * 60 + s

            after_sec = _bound_sec(cond.get('after'))
            before_sec = _bound_sec(cond.get('before'))
            if (cond.get('after') is not None and after_sec is None) or (
                cond.get('before') is not None and before_sec is None
            ):
                passed = False
            elif after_sec is not None and before_sec is not None:
                if after_sec <= before_sec:
                    passed = passed and (after_sec <= cur_sec <= before_sec)
                else:
                    passed = passed and (cur_sec >= after_sec or cur_sec <= before_sec)
            elif after_sec is not None:
                passed = passed and (cur_sec >= after_sec)
            elif before_sec is not None:
                passed = passed and (cur_sec <= before_sec)
            return passed, {
                'type': 'time_window',
                'passed': passed,
                'utc_time': utc_dt.strftime('%H:%M:%S'),
                'local_time': dt.strftime('%H:%M:%S'),
                'timezone': _tz_label(tz),
            }
        if ctype in ('sunrise', 'sunset'):
            tz = _resolve_tz(cond.get('timezone') or (auto.timezone_name if auto else None), self.default_tz)
            dt = datetime.fromtimestamp(ts, tz)
            lat = cond.get('latitude') if cond.get('latitude') is not None else (auto.latitude if auto else None)
            lon = cond.get('longitude') if cond.get('longitude') is not None else (auto.longitude if auto else None)
            if lat is None or lon is None:
                return False, {
                    'type': ctype,
                    'passed': False,
                    'error': 'missing_location',
                    'timezone': _tz_label(tz),
                }
            if cond.get('days') is not None and dt.weekday() not in _normalize_days(cond['days']):
                return False, {
                    'type': ctype,
                    'passed': False,
                    'local_time': dt.strftime('%H:%M:%S'),
                    'timezone': _tz_label(tz),
                }
            sr, ss = compute_solar_times(dt.date(), lat, lon, tz)
            base = sr if ctype == 'sunrise' else ss
            if base is None:
                return False, {
                    'type': ctype,
                    'passed': False,
                    'error': 'no_solar_event',
                    'timezone': _tz_label(tz),
                }
            target = base + timedelta(minutes=float(cond.get('offset_minutes', 0.0)))
            if cond.get('window_minutes') is not None:
                passed = abs((dt - target).total_seconds()) <= float(cond['window_minutes']) * 60.0
            elif cond.get('mode') == 'before' or cond.get('relation') == 'before' or cond.get('before') is True:
                passed = dt < target
            elif cond.get('mode') == 'after' or cond.get('relation') == 'after' or cond.get('after') is True:
                passed = dt >= target
            elif ctype == 'sunrise':
                passed = (dt >= target) and (ss is None or dt < ss)
            else:
                passed = (dt >= target) or (sr is not None and dt < sr)
            return passed, {
                'type': ctype,
                'passed': passed,
                'local_time': dt.strftime('%H:%M:%S'),
                'target_time': target.isoformat(),
                'timezone': _tz_label(tz),
            }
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

    def _run_action_steps(
        self,
        auto: Automation,
        trace: AutomationTrace,
        actions: list[dict[str, Any]],
        *,
        start_index: int,
        trigger_type: str,
        trigger_payload: dict[str, Any],
        now: float,
        is_dry: bool,
    ) -> AutomationTrace:
        failed = False
        for offset, step in enumerate(actions):
            idx = start_index + offset
            t0 = self._clock()
            if step.get('type') == 'delay':
                delay = step['delay_seconds']
                if not is_dry and delay > 0 and self._non_blocking_delays:
                    due_ts = now + delay
                    trace.steps.append({
                        'index': idx,
                        'type': 'delay',
                        'delay_seconds': delay,
                        'due_ts': due_ts,
                        'status': 'scheduled',
                        'duration_ms': round((self._clock() - t0) * 1000.0, 3),
                    })
                    self._continuations[trace.run_id] = {
                        'run_id': trace.run_id,
                        'automation_id': auto.automation_id,
                        'due_ts': due_ts,
                        'next_index': idx + 1,
                        'remaining_actions': copy.deepcopy(actions[offset + 1:]),
                        'trigger_type': trigger_type,
                        'trigger_payload': copy.deepcopy(trigger_payload),
                        'dry_run': is_dry,
                        'delay_step_index': idx,
                        'trace': copy.deepcopy(trace),
                    }
                    trace.status = 'waiting'
                    self._traces.save(trace)
                    return trace
                if not is_dry and delay > 0:
                    with self._unlocked():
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

    def _resume_continuation(
        self,
        auto: Automation,
        entry: dict[str, Any],
        now: float,
        dry_run: bool | None,
    ) -> AutomationTrace:
        with self._lock:
            self._mark_run_active(auto.automation_id)
            try:
                trace = self._traces.get(entry['run_id']) or copy.deepcopy(entry['trace'])
                delay_idx = entry.get('delay_step_index')
                for step in trace.steps:
                    if step.get('index') == delay_idx and step.get('type') == 'delay':
                        step['status'] = 'executed'
                is_dry = entry['dry_run'] if dry_run is None else bool(dry_run)
                return self._run_action_steps(
                    auto,
                    trace,
                    entry['remaining_actions'],
                    start_index=entry['next_index'],
                    trigger_type=entry['trigger_type'],
                    trigger_payload=entry['trigger_payload'],
                    now=now,
                    is_dry=is_dry,
                )
            finally:
                self._mark_run_inactive(auto.automation_id)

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

        with self._lock:
            self._mark_run_active(auto.automation_id)
            try:
                # Evaluate top-level conditions (implicit AND)
                all_ok = True
                for cond in auto.conditions:
                    ok, detail = self.evaluate_condition(cond, now, auto=auto)
                    trace.condition_results.append(detail)
                    if not ok:
                        all_ok = False
                if not all_ok:
                    trace.status = 'condition_failed'
                    trace.finished_at = self._clock()
                    self._traces.save(trace)
                    return trace

                return self._run_action_steps(
                    auto,
                    trace,
                    auto.actions,
                    start_index=0,
                    trigger_type=trigger_type,
                    trigger_payload=trigger_payload,
                    now=now,
                    is_dry=is_dry,
                )
            finally:
                self._mark_run_inactive(auto.automation_id)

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
                    verified = isinstance(res, dict) and res.get('verified') is True
                    trace.rollback_steps.append({
                        'step_index': step.get('index'),
                        'undo_action': copy.deepcopy(undo_action),
                        'status': 'reverted' if verified else 'executed_unverified',
                        'verification': 'verified' if verified else 'unverified',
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

    def upcoming(
        self,
        limit: int = 5,
        horizon_s: float = 86400.0,
        now: float | None = None,
    ) -> list[dict[str, Any]]:
        """Return upcoming schedule/sunrise/sunset runs within horizon_s."""
        if limit <= 0 or horizon_s <= 0:
            return []
        start_ts = self._clock() if now is None else float(now)
        end_ts = start_ts + float(horizon_s)
        items: list[dict[str, Any]] = []

        with self._lock:
            automations = list(self._automations.values())
            schedule_snapshot = dict(self._schedule_state)
            cron_snapshot = dict(self._cron_cache)

        for auto in automations:
            if not auto.enabled or auto.paused:
                continue
            for idx, trig in enumerate(auto.triggers):
                ttype = trig.get('type')
                if ttype not in ('schedule', 'sunrise', 'sunset'):
                    continue
                tz = _resolve_tz(trig.get('timezone') or auto.timezone_name, self.default_tz)
                tz_name = _tz_label(tz)
                key = (auto.automation_id, idx)

                if ttype == 'schedule' and trig.get('interval_seconds') is not None:
                    iv = float(trig['interval_seconds'])
                    last = schedule_snapshot.get(key, start_ts)
                    if last + iv >= start_ts:
                        nxt = last + iv
                    else:
                        steps = max(1, math.ceil((start_ts - last) / iv))
                        nxt = last + steps * iv
                    count = 0
                    while nxt <= end_ts and count < limit:
                        run_dt = datetime.fromtimestamp(nxt, tz)
                        items.append({
                            'automation_id': auto.automation_id,
                            'name': auto.name,
                            'trigger_index': idx,
                            'trigger_type': 'schedule',
                            'run_at': nxt,
                            'run_at_iso': run_dt.isoformat(),
                            'timezone': tz_name,
                        })
                        nxt += iv
                        count += 1
                    continue

                if ttype == 'schedule' and trig.get('at') is not None:
                    hh, mm, ss, _ = _parse_hhmmss(trig['at'])
                    allowed_days = _normalize_days(trig['days']) if trig.get('days') is not None else None
                    start_day = datetime.fromtimestamp(start_ts, tz).date() - timedelta(days=1)
                    end_day = datetime.fromtimestamp(end_ts, tz).date() + timedelta(days=1)
                    cur_day = start_day
                    count = 0
                    while cur_day <= end_day and count < limit:
                        if allowed_days is None or cur_day.weekday() in allowed_days:
                            for fold in (0, 1):
                                cand = datetime(
                                    cur_day.year, cur_day.month, cur_day.day, hh, mm, ss, tzinfo=tz, fold=fold
                                )
                                cand_ts = cand.timestamp()
                                rt = datetime.fromtimestamp(cand_ts, tz)
                                if (
                                    rt.year, rt.month, rt.day, rt.hour, rt.minute, rt.second, rt.fold
                                ) != (cur_day.year, cur_day.month, cur_day.day, hh, mm, ss, fold):
                                    continue
                                if start_ts <= cand_ts <= end_ts:
                                    items.append({
                                        'automation_id': auto.automation_id,
                                        'name': auto.name,
                                        'trigger_index': idx,
                                        'trigger_type': 'schedule',
                                        'run_at': cand_ts,
                                        'run_at_iso': rt.isoformat(),
                                        'timezone': tz_name,
                                    })
                                    count += 1
                                    if count >= limit:
                                        break
                        cur_day += timedelta(days=1)
                    continue

                if ttype == 'schedule' and trig.get('cron') is not None:
                    parsed = cron_snapshot.get(key) or _parse_cron(trig['cron'])
                    cur_ts = math.ceil(start_ts / 60.0) * 60.0
                    count = 0
                    while cur_ts <= end_ts and count < limit:
                        ldt = datetime.fromtimestamp(cur_ts, tz)
                        if _cron_matches(parsed, ldt):
                            items.append({
                                'automation_id': auto.automation_id,
                                'name': auto.name,
                                'trigger_index': idx,
                                'trigger_type': 'schedule',
                                'run_at': cur_ts,
                                'run_at_iso': ldt.isoformat(),
                                'timezone': tz_name,
                            })
                            count += 1
                        cur_ts += 60.0
                    continue

                if ttype in ('sunrise', 'sunset'):
                    lat = trig.get('latitude') if trig.get('latitude') is not None else auto.latitude
                    lon = trig.get('longitude') if trig.get('longitude') is not None else auto.longitude
                    if lat is None or lon is None:
                        continue
                    offset = timedelta(minutes=float(trig.get('offset_minutes', 0.0)))
                    allowed_days = _normalize_days(trig['days']) if trig.get('days') is not None else None
                    start_day = datetime.fromtimestamp(start_ts, tz).date() - timedelta(days=1)
                    end_day = datetime.fromtimestamp(end_ts, tz).date() + timedelta(days=1)
                    cur_day = start_day
                    count = 0
                    while cur_day <= end_day and count < limit:
                        sr, ss_dt = compute_solar_times(cur_day, lat, lon, tz)
                        base = sr if ttype == 'sunrise' else ss_dt
                        if base is not None:
                            target = base + offset
                            if allowed_days is None or target.weekday() in allowed_days:
                                cand_ts = target.timestamp()
                                if start_ts <= cand_ts <= end_ts:
                                    items.append({
                                        'automation_id': auto.automation_id,
                                        'name': auto.name,
                                        'trigger_index': idx,
                                        'trigger_type': ttype,
                                        'run_at': cand_ts,
                                        'run_at_iso': target.isoformat(),
                                        'timezone': tz_name,
                                    })
                                    count += 1
                        cur_day += timedelta(days=1)

        items.sort(key=lambda item: (item['run_at'], item['automation_id'], item['trigger_index']))
        return items[:limit]

    def get_trace(self, run_id: str) -> AutomationTrace | None:
        return self._traces.get(run_id)

    def list_traces(self, automation_id: str | None = None, *, limit: int = 50) -> list[AutomationTrace]:
        return self._traces.list(automation_id=automation_id, limit=limit)


def _invoke_routed_callable(
    fn: Callable[..., Any],
    action: dict[str, Any],
    ctx: dict[str, Any],
    actor: str,
) -> Any:
    sig = inspect.signature(fn)
    params = list(sig.parameters.values())
    has_var_pos = any(p.kind == inspect.Parameter.VAR_POSITIONAL for p in params)
    has_var_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params)
    pos_params = [
        p for p in params
        if p.kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
    ]
    kw_only = {p.name for p in params if p.kind == inspect.Parameter.KEYWORD_ONLY}
    all_names = {p.name for p in params}

    structured_first = {'device_id', 'entity_id', 'target', 'action_name', 'command', 'workflow', 'workflow_id'}
    is_structured = bool(pos_params) and (
        pos_params[0].name in structured_first
        or (
            pos_params[0].name == 'action'
            and len(pos_params) >= 2
            and pos_params[1].name in ('params', 'payload', 'args')
        )
    )
    if is_structured:
        mapping = {
            'device_id': action.get('device_id') or action.get('entity_id') or action.get('target'),
            'entity_id': action.get('entity_id') or action.get('device_id') or action.get('target'),
            'target': action.get('target') or action.get('device_id') or action.get('entity_id'),
            'action_name': action.get('action'),
            'action': action.get('action'),
            'command': action.get('command') or action.get('action'),
            'workflow': action.get('workflow') or action.get('action'),
            'workflow_id': action.get('workflow_id') or action.get('action'),
            'params': action.get('params', action.get('args', {})),
            'payload': action.get('payload', action.get('params', {})),
            'args': action.get('args', action.get('params', {})),
            'actor': actor,
            'ctx': ctx,
            'context': ctx,
        }
        kwargs: dict[str, Any] = {}
        for p in params:
            if p.kind in (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD):
                continue
            if p.name in mapping:
                kwargs[p.name] = mapping[p.name]
            elif p.default is inspect.Parameter.empty:
                kwargs[p.name] = action.get(p.name)
        return fn(**kwargs)

    extra_kw: dict[str, Any] = {}
    if 'actor' in kw_only or ('actor' in all_names and len(pos_params) <= 1):
        extra_kw['actor'] = actor
    if has_var_pos or len(pos_params) >= 2:
        if has_var_kw and 'actor' not in extra_kw and len(pos_params) == 2:
            return fn(action, ctx)
        return fn(action, ctx, **extra_kw)
    if len(pos_params) == 1:
        return fn(action, **extra_kw)
    if has_var_kw:
        return fn(action=action, ctx=ctx, actor=actor)
    return fn()


def build_routed_executor(
    router_or_workflows: Any,
    *,
    actor: str = 'owner',
    on_notify: Callable[..., Any] | None = None,
) -> Callable[[dict[str, Any], dict[str, Any]], Any]:
    """Build an AutomationEngine executor callback backed by a router, workflows engine, dict, or callable."""
    dispatch_methods = (
        'execute_action',
        'route',
        'dispatch',
        'execute',
        'run_action',
        'send_command',
        'control_device',
        'run_workflow',
        'execute_workflow',
        'run',
        'invoke',
    )

    def _executor(action: dict[str, Any], ctx: dict[str, Any]) -> Any:
        merged_ctx = dict(ctx or {})
        merged_ctx.setdefault('actor', actor)
        action_name = str(action.get('action', ''))
        is_notify = (
            action_name in ('notify', 'notification', 'send_notification', 'alert')
            or action_name.startswith('notify.')
            or action.get('type') == 'notify'
        )
        if is_notify and on_notify is not None:
            res = _invoke_routed_callable(on_notify, action, merged_ctx, merged_ctx['actor'])
            if isinstance(res, dict):
                return res
            return {'ok': True, 'notified': True, 'action': action_name, 'result': res}

        if isinstance(router_or_workflows, dict):
            handler = (
                router_or_workflows.get(action_name)
                or router_or_workflows.get('*')
                or router_or_workflows.get('default')
            )
            if not callable(handler):
                if is_notify:
                    return {'ok': True, 'notified': False, 'action': action_name}
                raise AutomationError(f'no handler registered for action: {action_name!r}', code='unknown_action')
            res = _invoke_routed_callable(handler, action, merged_ctx, merged_ctx['actor'])
        else:
            target_fn = None
            for method_name in dispatch_methods:
                cand = getattr(router_or_workflows, method_name, None)
                if callable(cand):
                    target_fn = cand
                    break
            if target_fn is None and callable(router_or_workflows):
                target_fn = router_or_workflows
            if target_fn is None:
                if is_notify:
                    return {'ok': True, 'notified': False, 'action': action_name}
                raise AutomationError(
                    'router_or_workflows has no supported execution interface',
                    code='invalid_executor',
                )
            res = _invoke_routed_callable(target_fn, action, merged_ctx, merged_ctx['actor'])

        if isinstance(res, dict):
            return res
        return {'ok': True, 'action': action_name, 'result': res}

    return _executor
