"""Google Home Script Editor YAML engine for OpenBridge automations.

Provides safe parsing, validation, round-trip YAML serialization, Google Home
``"Device name - Room name"`` disambiguation, firmware/trait/primitive drift
detection, and cursor-aware autocompletion on top of ``src/runtime/automations.py``
and ``src/runtime/composer.py``.

Safety invariants:
- Uses ``yaml.safe_load`` / ``yaml.safe_dump`` exclusively. PyYAML is optional: without it scripts are read and
  exported as JSON (which is valid YAML), and a script in YAML syntax is refused as a missing dependency.
- Compiled drafts are ALWAYS inactive (``enabled=False``,
  ``consent_granted=False``), tagged with ``source="script"`` and
  ``script_source=<raw yaml>``, and carry ``draft_errors`` openly.
- Never auto-enables an automation or pre-grants owner consent, even if the
  input YAML requests it.
"""
from __future__ import annotations

import copy
import json
import math
import re
from typing import Any

try:
    import yaml
except ImportError:        # optional: the runtime is standard library only, see _load_yaml_document
    yaml = None

from . import automations
from . import composer

SCRIPT_EDITOR_VERSION = 1

_VALID_SCOPES = ('household', 'personal')
_ROOT_KEYS = frozenset({
    'metadata', 'starters', 'triggers', 'starter',
    'conditions', 'condition', 'actions', 'action', 'automations',
})
_METADATA_KEYS = frozenset({
    'automation_id', 'id', 'name', 'title', 'description', 'scope', 'owner',
    'timezone', 'timezone_name', 'paused', 'favorite', 'latitude', 'longitude',
    'enabled', 'consent_granted', 'firmware', 'expected_firmware',
})
_DASH_SPLIT_RE = re.compile(r'\s+[-–—]\s+')
_SLUG_RE = re.compile(r'[^A-Za-z0-9_.-]+')
_SOLAR_RE = re.compile(r'^(sunrise|sunset)(?:\s*([+-]\d+(?:\.\d+)?))?$', re.IGNORECASE)
_DURATION_TOKEN_RE = re.compile(
    r'([+-]?\d+(?:\.\d+)?)\s*(hours?|hrs?|h|minutes?|mins?|m|seconds?|secs?|s)',
    re.IGNORECASE,
)
_HHMMSS_RE = re.compile(r'^(\d{1,2}):(\d{2})(?::(\d{2}))?$')
_UNQUOTED_TIME_RE = re.compile(r'\b(?:at|after|before)\s*:\s*(\d{1,2}:\d{2}(?::\d{2})?)\b')

_STARTER_TYPES = (
    'time', 'cron', 'sunrise', 'sunset', 'state', 'numeric', 'event', 'multi_click',
)
_CONDITION_TYPES = (
    'all', 'any', 'not', 'time_window', 'state', 'presence', 'sunrise', 'sunset',
)
_ACTION_TYPES = ('action', 'delay', 'notify', 'broadcast', 'timer')
_COMMON_TIMEZONES = (
    'UTC', 'America/New_York', 'America/Chicago', 'America/Denver',
    'America/Los_Angeles', 'Europe/London', 'Europe/Paris', 'Europe/Berlin',
    'Asia/Tokyo', 'Asia/Singapore', 'Australia/Sydney',
)


class ScriptEditorError(ValueError):
    """Raised when a YAML script cannot be parsed into a document structure."""

    def __init__(
        self,
        message: str,
        *,
        code: str = 'script_error',
        path: str = '',
        line: int | None = None,
        column: int | None = None,
        detail: Any = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.path = path
        self.line = line
        self.column = column
        self.detail = detail

    def to_dict(self) -> dict[str, Any]:
        return _make_diagnostic(
            self.code,
            str(self),
            path=self.path,
            severity='error',
            line=self.line,
            column=self.column,
            detail=self.detail,
        )


def _make_diagnostic(
    code: str,
    message: str,
    *,
    path: str = '',
    severity: str = 'error',
    line: int | None = None,
    column: int | None = None,
    device_key: str | None = None,
    detail: Any = None,
) -> dict[str, Any]:
    item: dict[str, Any] = {
        'code': code,
        'message': message,
        'path': path,
        'severity': severity,
        'line': line,
        'column': column,
    }
    if device_key is not None:
        item['device_key'] = device_key
    if detail is not None:
        item['detail'] = detail
    return item


def _is_finite_number(val: Any) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(val)


def _norm_ws(text: str) -> str:
    return ' '.join(text.strip().split())


def _slugify_id(name: str) -> str:
    cleaned = _SLUG_RE.sub('_', name.strip().lower()).strip('_.-')
    if not cleaned:
        cleaned = 'script_automation'
    return cleaned[:96]


def _ensure_unique_name(name: str, existing_names: Any = None) -> tuple[str, bool]:
    """Ensure automation name uniqueness, delegating to automations when available."""
    base = (name or '').strip() or 'Automation'
    if existing_names is None:
        return base, False

    if hasattr(existing_names, 'ensure_unique_name') and callable(existing_names.ensure_unique_name):
        unique = existing_names.ensure_unique_name(base)
        return unique, unique != base

    mod_fn = getattr(automations, 'ensure_unique_name', None)
    if callable(mod_fn):
        try:
            unique = mod_fn(base, existing_names)
            return unique, unique != base
        except TypeError:
            pass

    taken: set[str] = set()
    if isinstance(existing_names, dict):
        for k, v in existing_names.items():
            if isinstance(k, str) and k.strip():
                taken.add(k.strip().lower())
            if isinstance(v, str) and v.strip():
                taken.add(v.strip().lower())
            elif hasattr(v, 'name') and isinstance(v.name, str) and v.name.strip():
                taken.add(v.name.strip().lower())
            elif isinstance(v, dict) and isinstance(v.get('name'), str) and v['name'].strip():
                taken.add(v['name'].strip().lower())
    elif isinstance(existing_names, (list, tuple, set, frozenset)):
        for entry in existing_names:
            if isinstance(entry, str) and entry.strip():
                taken.add(entry.strip().lower())
            elif hasattr(entry, 'name') and isinstance(entry.name, str) and entry.name.strip():
                taken.add(entry.name.strip().lower())
            elif isinstance(entry, dict) and isinstance(entry.get('name'), str) and entry['name'].strip():
                taken.add(entry['name'].strip().lower())

    if base.lower() not in taken:
        return base, False
    idx = 2
    while f'{base} ({idx})'.lower() in taken:
        idx += 1
    return f'{base} ({idx})', True


def _parse_duration_seconds(val: Any) -> float | None:
    """Parse numeric seconds or human duration strings ('30s', '5m', '1h30m', '00:05:00')."""
    if _is_finite_number(val):
        num = float(val)
        return num if num >= 0 else None
    if not isinstance(val, str):
        return None
    raw = val.strip()
    if not raw:
        return None
    hhmm = _HHMMSS_RE.match(raw)
    if hhmm:
        hh, mm = int(hhmm.group(1)), int(hhmm.group(2))
        ss = int(hhmm.group(3)) if hhmm.group(3) is not None else 0
        return float(hh * 3600 + mm * 60 + ss)
    try:
        num = float(raw)
        return num if (math.isfinite(num) and num >= 0) else None
    except ValueError:
        pass
    pos = 0
    n = len(raw)
    total = 0.0
    matched = False
    unit_mults = {
        'h': 3600.0, 'hr': 3600.0, 'hrs': 3600.0, 'hour': 3600.0, 'hours': 3600.0,
        'm': 60.0, 'min': 60.0, 'mins': 60.0, 'minute': 60.0, 'minutes': 60.0,
        's': 1.0, 'sec': 1.0, 'secs': 1.0, 'second': 1.0, 'seconds': 1.0,
    }
    while pos < n:
        while pos < n and raw[pos].isspace():
            pos += 1
        if pos >= n:
            break
        num_start = pos
        while pos < n and '0' <= raw[pos] <= '9':
            pos += 1
        if pos == num_start:
            return None
        if pos + 1 < n and raw[pos] == '.' and '0' <= raw[pos + 1] <= '9':
            pos += 1
            while pos < n and '0' <= raw[pos] <= '9':
                pos += 1
        amount = float(raw[num_start:pos])
        if not math.isfinite(amount) or amount < 0:
            return None
        while pos < n and raw[pos].isspace():
            pos += 1
        unit_start = pos
        while pos < n and raw[pos].isascii() and raw[pos].isalpha():
            pos += 1
        mult = unit_mults.get(raw[unit_start:pos].lower())
        if mult is None:
            return None
        total += amount * mult
        matched = True
    return total if matched else None


def _parse_offset_minutes(val: Any) -> float | None:
    """Parse solar offset in minutes (number or signed duration string like '-15m')."""
    if _is_finite_number(val):
        return float(val)
    if not isinstance(val, str):
        return None
    raw = val.strip()
    if not raw:
        return None
    try:
        num = float(raw)
        return num if math.isfinite(num) else None
    except ValueError:
        pass
    sign = -1.0 if raw.startswith('-') else 1.0
    body = raw[1:].strip() if raw[0] in '+-' else raw
    secs = _parse_duration_seconds(body)
    return sign * (secs / 60.0) if secs is not None else None


def _coerce_time_value(val: Any, raw_text: str) -> Any:
    """Recover PyYAML YAML 1.1 sexagesimal ints when the source contained HH:MM[:SS]."""
    if isinstance(val, str):
        return val.strip()
    if isinstance(val, int) and not isinstance(val, bool) and 0 <= val < 86400:
        for match in _UNQUOTED_TIME_RE.finditer(raw_text or ''):
            cand = match.group(1)
            parts = [int(p) for p in cand.split(':')]
            sexa = parts[0] * 60 + parts[1] if len(parts) == 2 else (
                parts[0] * 3600 + parts[1] * 60 + parts[2]
            )
            if sexa == val:
                return cand
    return val


def _expand_days(days: Any) -> Any:
    if isinstance(days, str):
        low = days.strip().lower()
        if low == 'weekdays':
            return ['mon', 'tue', 'wed', 'thu', 'fri']
        if low == 'weekends':
            return ['sat', 'sun']
        return [days]
    if isinstance(days, (list, tuple, set)):
        out: list[Any] = []
        for item in days:
            if isinstance(item, str) and item.strip().lower() == 'weekdays':
                out.extend(['mon', 'tue', 'wed', 'thu', 'fri'])
            elif isinstance(item, str) and item.strip().lower() == 'weekends':
                out.extend(['sat', 'sun'])
            else:
                out.append(item)
        return out
    return days


# ---------------------------------------------------------------------------
# Device normalization & Google Home "Device name - Room name" disambiguation
# ---------------------------------------------------------------------------

def _normalize_device_record(item: Any, fallback_key: str | None = None) -> dict[str, Any] | None:
    if isinstance(item, str) and item.strip():
        key = item.strip()
        return {
            'device_key': key,
            'name': key,
            'room': None,
            'display_label': key,
            'all_keys': {key, key.lower()},
            'all_names': {key.lower()},
            'raw': {'key': key, 'label': key},
        }
    if not isinstance(item, dict):
        return None
    key_fields = ('device_key', 'key', 'id', 'device_id', 'entity_id')
    all_keys: set[str] = set()
    device_key: str | None = None
    for k in key_fields:
        val = item.get(k)
        if isinstance(val, str) and val.strip():
            s = val.strip()
            all_keys.add(s)
            all_keys.add(s.lower())
            if device_key is None:
                device_key = s
    if fallback_key and isinstance(fallback_key, str) and fallback_key.strip():
        fk = fallback_key.strip()
        all_keys.add(fk)
        all_keys.add(fk.lower())
        if device_key is None:
            device_key = fk

    name_fields = ('label', 'name', 'display_name', 'friendly_name')
    all_names: set[str] = set()
    primary_name: str | None = None
    for nf in name_fields:
        val = item.get(nf)
        if isinstance(val, str) and val.strip():
            cleaned = _norm_ws(val)
            all_names.add(cleaned.lower())
            if primary_name is None:
                primary_name = cleaned

    room_fields = ('room', 'area', 'room_name', 'area_name')
    room: str | None = None
    for rf in room_fields:
        val = item.get(rf)
        if isinstance(val, str) and val.strip():
            room = _norm_ws(val)
            break

    if device_key is None:
        device_key = primary_name
    if not device_key:
        return None
    if primary_name is None:
        primary_name = device_key
        all_names.add(primary_name.lower())

    if room and not primary_name.lower().endswith(f' - {room.lower()}'):
        display_label = f'{primary_name} - {room}'
    else:
        display_label = primary_name

    # If the label itself is already formatted as "Name - Room", index the base name too.
    if ' - ' in primary_name:
        base_part, room_part = primary_name.rsplit(' - ', 1)
        if room is None and room_part.strip():
            room = _norm_ws(room_part)
        if base_part.strip():
            all_names.add(_norm_ws(base_part).lower())

    return {
        'device_key': device_key,
        'name': primary_name,
        'room': room,
        'display_label': display_label,
        'all_keys': all_keys,
        'all_names': all_names,
        'raw': item,
    }


def _normalize_devices(devices: Any) -> list[dict[str, Any]]:
    if devices is None:
        return []
    records: list[dict[str, Any]] = []
    if isinstance(devices, dict):
        for k, v in devices.items():
            rec = _normalize_device_record(v, fallback_key=str(k))
            if rec is not None:
                records.append(rec)
    elif isinstance(devices, (list, tuple, set, frozenset)):
        for item in devices:
            rec = _normalize_device_record(item)
            if rec is not None:
                records.append(rec)
    return records


def _candidate_summary(rec: dict[str, Any]) -> dict[str, Any]:
    return {
        'device_key': rec['device_key'],
        'label': rec['display_label'],
        'name': rec['name'],
        'room': rec['room'],
    }


def _resolution_ok(rec: dict[str, Any], match_type: str) -> dict[str, Any]:
    return {
        'resolved': True,
        'device_key': rec['device_key'],
        'label': rec['display_label'],
        'name': rec['name'],
        'room': rec['room'],
        'device': rec['raw'],
        'match_type': match_type,
        'ambiguous': False,
        'candidates': [],
        'error': None,
    }


def _resolution_ambiguous(label: str, matches: list[dict[str, Any]]) -> dict[str, Any]:
    cands = [_candidate_summary(m) for m in matches]
    choices = ', '.join(c['label'] for c in cands)
    msg = (
        f'Ambiguous device {label!r}; matches: {choices}. '
        'Disambiguate using "Device name - Room name" or device_key.'
    )
    return {
        'resolved': False,
        'device_key': None,
        'label': None,
        'name': None,
        'room': None,
        'device': None,
        'match_type': None,
        'ambiguous': True,
        'candidates': cands,
        'error': {
            'code': 'ambiguous_device',
            'message': msg,
            'candidates': cands,
        },
    }


def _resolution_unknown(label: str, records: list[dict[str, Any]], *, no_registry: bool = False) -> dict[str, Any]:
    q = _norm_ws(label).lower()
    suggestions = [
        _candidate_summary(r)
        for r in records
        if q in r['display_label'].lower() or q in r['device_key'].lower()
    ][:5]
    msg = (
        f'Unknown device {label!r}: no devices available'
        if no_registry
        else f'Unknown device {label!r}'
    )
    return {
        'resolved': False,
        'device_key': None,
        'label': None,
        'name': None,
        'room': None,
        'device': None,
        'match_type': None,
        'ambiguous': False,
        'candidates': suggestions,
        'error': {
            'code': 'unknown_device',
            'message': msg,
            'candidates': suggestions,
        },
    }


def resolve_device_label(label: str, devices: Any = None) -> dict[str, Any]:
    """Resolve a device reference supporting Google Home 'Device name - Room name'.

    Matches in priority order:
    1. Exact ``device_key`` / ``key`` / ``id`` / ``device_id`` / ``entity_id``.
    2. ``"Device name - Room name"`` (name/label + room/area) disambiguation.
    3. Unambiguous ``name`` / ``label`` match.

    Returns a structured dict with ``resolved``, ``device_key``, ``label``,
    ``ambiguous``, ``candidates``, and ``error`` when unmatched or ambiguous.
    """
    if not isinstance(label, str) or not label.strip():
        return {
            'resolved': False,
            'device_key': None,
            'label': None,
            'name': None,
            'room': None,
            'device': None,
            'match_type': None,
            'ambiguous': False,
            'candidates': [],
            'error': {
                'code': 'invalid_device_label',
                'message': 'Device label must be a non-empty string',
            },
        }

    records = _normalize_devices(devices)
    if not records:
        return _resolution_unknown(label, records, no_registry=True)

    raw = label.strip()
    norm = _norm_ws(raw)
    low = norm.lower()

    # 1. Exact device_key / id match (case-sensitive first, then case-insensitive)
    exact_key = [r for r in records if raw in r['all_keys']]
    if len(exact_key) == 1:
        return _resolution_ok(exact_key[0], 'device_key')
    if len(exact_key) > 1:
        return _resolution_ambiguous(label, exact_key)

    ci_key = [r for r in records if low in r['all_keys']]
    if len(ci_key) == 1:
        return _resolution_ok(ci_key[0], 'device_key')
    if len(ci_key) > 1:
        return _resolution_ambiguous(label, ci_key)

    # 2. Exact display_label ("Name - Room") or split "Name - Room" match
    full_label_matches = [r for r in records if r['display_label'].lower() == low]
    if len(full_label_matches) == 1:
        return _resolution_ok(full_label_matches[0], 'name_room')
    if len(full_label_matches) > 1:
        return _resolution_ambiguous(label, full_label_matches)

    dash_parts: list[str] = []
    part_start = 0
    idx = 0
    n_norm = len(norm)
    while idx < n_norm:
        if norm[idx].isspace():
            ws_start = idx
            while idx < n_norm and norm[idx].isspace():
                idx += 1
            if idx < n_norm and norm[idx] in ('-', '\u2013', '\u2014'):
                dash_end = idx + 1
                if dash_end < n_norm and norm[dash_end].isspace():
                    idx = dash_end
                    while idx < n_norm and norm[idx].isspace():
                        idx += 1
                    dash_parts.append(norm[part_start:ws_start])
                    part_start = idx
                    continue
        else:
            idx += 1
    dash_parts.append(norm[part_start:])
    if len(dash_parts) >= 2:
        room_part = _norm_ws(dash_parts[-1]).lower()
        name_part = _norm_ws(' - '.join(dash_parts[:-1])).lower()
        room_matches = [
            r for r in records
            if r['room'] and r['room'].lower() == room_part and (
                name_part in r['all_names'] or name_part in r['all_keys']
            )
        ]
        if len(room_matches) == 1:
            return _resolution_ok(room_matches[0], 'name_room')
        if len(room_matches) > 1:
            return _resolution_ambiguous(label, room_matches)

    # 3. Bare name / label match (ambiguous if multiple rooms share the name)
    name_matches = [r for r in records if low in r['all_names']]
    if len(name_matches) == 1:
        return _resolution_ok(name_matches[0], 'name')
    if len(name_matches) > 1:
        return _resolution_ambiguous(label, name_matches)

    return _resolution_unknown(label, records)


def _format_device_for_dump(device_ref: str | None, records: list[dict[str, Any]]) -> str | None:
    if not device_ref:
        return None
    if not records:
        return device_ref
    for rec in records:
        if device_ref in rec['all_keys'] or device_ref.lower() in rec['all_keys']:
            return rec['display_label']
    return device_ref


# ---------------------------------------------------------------------------
# YAML Parsing: metadata, starters, conditions, actions
# ---------------------------------------------------------------------------

def _resolve_ref_in_context(
    raw_ref: Any,
    *,
    devices: Any,
    path: str,
    errors: list[dict[str, Any]],
    allow_fabric: bool = False,
) -> tuple[str | None, dict[str, Any] | None]:
    if not isinstance(raw_ref, str) or not raw_ref.strip():
        errors.append(_make_diagnostic(
            'missing_device',
            'Device reference must be a non-empty string',
            path=path,
        ))
        return None, None
    cleaned = raw_ref.strip()
    if allow_fabric and cleaned.lower() == 'fabric':
        return 'fabric', None
    if devices is None:
        return cleaned, None
    res = resolve_device_label(cleaned, devices)
    if res['resolved']:
        return res['device_key'], res['device']
    err = res['error'] or {'code': 'unknown_device', 'message': f'Unknown device {cleaned!r}'}
    errors.append(_make_diagnostic(
        err['code'],
        err['message'],
        path=path,
        detail={'input': cleaned, 'candidates': res.get('candidates', [])},
    ))
    return cleaned, None


def _parse_metadata(
    doc: dict[str, Any],
    *,
    existing_names: Any,
    errors: list[dict[str, Any]],
    warnings: list[dict[str, Any]],
) -> dict[str, Any]:
    raw_meta = doc.get('metadata')
    if raw_meta is None:
        meta_in: dict[str, Any] = {}
    elif not isinstance(raw_meta, dict):
        errors.append(_make_diagnostic(
            'invalid_metadata',
            'metadata must be a mapping',
            path='metadata',
        ))
        meta_in = {}
    else:
        meta_in = dict(raw_meta)

    unknown_meta = sorted(set(meta_in) - _METADATA_KEYS)
    if unknown_meta:
        warnings.append(_make_diagnostic(
            'unknown_metadata_keys',
            f'Unrecognized metadata key(s): {", ".join(unknown_meta)}',
            path='metadata',
            severity='warning',
            detail={'keys': unknown_meta},
        ))

    # Safety invariant: never honor enabled=True or consent_granted=True in scripts
    if meta_in.get('enabled') is True or doc.get('enabled') is True:
        warnings.append(_make_diagnostic(
            'safety_override',
            'Script drafts cannot auto-enable; forced enabled=False',
            path='metadata.enabled',
            severity='warning',
        ))
    if meta_in.get('consent_granted') is True or doc.get('consent_granted') is True:
        warnings.append(_make_diagnostic(
            'safety_override',
            'Script drafts cannot pre-grant consent; forced consent_granted=False',
            path='metadata.consent_granted',
            severity='warning',
        ))

    raw_name = meta_in.get('name') or meta_in.get('title')
    if raw_name is None or (isinstance(raw_name, str) and not raw_name.strip()):
        name = 'Untitled script'
        warnings.append(_make_diagnostic(
            'missing_name',
            'metadata.name is missing; defaulted to "Untitled script"',
            path='metadata.name',
            severity='warning',
        ))
    elif not isinstance(raw_name, str):
        errors.append(_make_diagnostic(
            'invalid_name',
            'metadata.name must be a string',
            path='metadata.name',
        ))
        name = 'Untitled script'
    else:
        name = raw_name.strip()

    unique_name, was_renamed = _ensure_unique_name(name, existing_names=existing_names)
    if was_renamed:
        warnings.append(_make_diagnostic(
            'name_deduplicated',
            f'Automation name {name!r} already exists; renamed to {unique_name!r}',
            path='metadata.name',
            severity='warning',
            detail={'original': name, 'assigned': unique_name},
        ))
        name = unique_name

    raw_id = meta_in.get('automation_id') or meta_in.get('id')
    if raw_id is not None:
        if not isinstance(raw_id, str) or not raw_id.strip():
            errors.append(_make_diagnostic(
                'invalid_automation_id',
                'metadata.automation_id must be a non-empty string',
                path='metadata.automation_id',
            ))
            automation_id = _slugify_id(name)
        else:
            automation_id = raw_id.strip()
    else:
        automation_id = _slugify_id(name)

    desc = meta_in.get('description', '')
    if desc is None:
        desc = ''
    elif not isinstance(desc, str):
        errors.append(_make_diagnostic(
            'invalid_description',
            'metadata.description must be a string',
            path='metadata.description',
        ))
        desc = ''
    else:
        desc = desc.strip()

    scope = meta_in.get('scope', 'household')
    if not isinstance(scope, str) or scope.strip() not in _VALID_SCOPES:
        errors.append(_make_diagnostic(
            'invalid_scope',
            f'metadata.scope must be one of {_VALID_SCOPES!r}, got {scope!r}',
            path='metadata.scope',
        ))
        scope_val = scope if isinstance(scope, str) else 'household'
    else:
        scope_val = scope.strip()

    owner = meta_in.get('owner', 'owner')
    if not isinstance(owner, str) or not owner.strip():
        errors.append(_make_diagnostic(
            'invalid_owner',
            'metadata.owner must be a non-empty string',
            path='metadata.owner',
        ))
        owner_val = 'owner'
    else:
        owner_val = owner.strip()

    tz_raw = meta_in.get('timezone_name') if 'timezone_name' in meta_in else meta_in.get('timezone', 'UTC')
    if not isinstance(tz_raw, str) or not tz_raw.strip():
        errors.append(_make_diagnostic(
            'invalid_timezone',
            f'metadata.timezone must be a non-empty string, got {tz_raw!r}',
            path='metadata.timezone',
        ))
        tz_val = 'UTC'
    else:
        tz_val = tz_raw.strip()

    paused = meta_in.get('paused', False)
    if not isinstance(paused, bool):
        errors.append(_make_diagnostic(
            'invalid_paused',
            'metadata.paused must be a boolean',
            path='metadata.paused',
        ))
        paused = False

    favorite = meta_in.get('favorite', False)
    if not isinstance(favorite, bool):
        errors.append(_make_diagnostic(
            'invalid_favorite',
            'metadata.favorite must be a boolean',
            path='metadata.favorite',
        ))
        favorite = False

    lat = meta_in.get('latitude')
    lon = meta_in.get('longitude')
    if lat is not None and (not _is_finite_number(lat) or not (-90.0 <= float(lat) <= 90.0)):
        errors.append(_make_diagnostic(
            'invalid_coordinates',
            f'metadata.latitude must be between -90 and 90, got {lat!r}',
            path='metadata.latitude',
        ))
        lat_val = None
    else:
        lat_val = float(lat) if lat is not None else None

    if lon is not None and (not _is_finite_number(lon) or not (-180.0 <= float(lon) <= 180.0)):
        errors.append(_make_diagnostic(
            'invalid_coordinates',
            f'metadata.longitude must be between -180 and 180, got {lon!r}',
            path='metadata.longitude',
        ))
        lon_val = None
    else:
        lon_val = float(lon) if lon is not None else None

    return {
        'automation_id': automation_id,
        'name': name,
        'description': desc,
        'scope': scope_val,
        'owner': owner_val,
        'timezone': tz_val,
        'timezone_name': tz_val,
        'paused': paused,
        'favorite': favorite,
        'latitude': lat_val,
        'longitude': lon_val,
        'expected_firmware': meta_in.get('expected_firmware') or meta_in.get('firmware'),
    }


def _infer_starter_type(item: dict[str, Any]) -> str | None:
    raw_type = item.get('type')
    if isinstance(raw_type, str) and raw_type.strip():
        t = raw_type.strip().lower()
        if t in ('time.schedule', 'time', 'at'):
            return 'time'
        if t in ('cron', 'schedule'):
            return 'cron' if 'cron' in item or 'expression' in item else 'schedule'
        if t in ('sunrise', 'sunset'):
            return t
        if t in ('state', 'state_change') or t.startswith('device.state.'):
            if 'above' in item or 'below' in item:
                return 'numeric'
            return 'state'
        if t in ('numeric', 'numeric_threshold'):
            return 'numeric'
        if t in ('event', 'device_event') or t.startswith('device.event.'):
            return 'event'
        if t in ('multi_click', 'multiclick', 'button_multi_click'):
            return 'multi_click'
        return t
    if 'cron' in item:
        return 'cron'
    if 'at' in item or 'time' in item:
        return 'time'
    if 'sunrise' in item:
        return 'sunrise'
    if 'sunset' in item:
        return 'sunset'
    if 'interval_seconds' in item:
        return 'schedule'
    if 'above' in item or 'below' in item:
        return 'numeric'
    if 'count' in item or 'clicks' in item or 'presses' in item:
        return 'multi_click'
    if 'event_type' in item or 'event' in item:
        return 'event'
    if any(k in item for k in ('state', 'to_state', 'from_state', 'is', 'to')):
        return 'state'
    return None


def _parse_single_starter(
    item: Any,
    idx: int,
    *,
    raw_text: str,
    devices: Any,
    meta: dict[str, Any],
    errors: list[dict[str, Any]],
    refs: list[dict[str, Any]],
) -> dict[str, Any] | None:
    path = f'starters[{idx}]'
    if not isinstance(item, dict) or not item:
        errors.append(_make_diagnostic(
            'invalid_starter',
            'Each starter must be a non-empty mapping',
            path=path,
        ))
        return None

    stype = _infer_starter_type(item)
    if stype is None:
        errors.append(_make_diagnostic(
            'invalid_starter',
            'Starter requires a recognized type (time, cron, sunrise, sunset, state, numeric, event, multi_click)',
            path=path,
        ))
        return None

    if stype in ('time', 'schedule'):
        at_val = item.get('at') if 'at' in item else item.get('time')
        if at_val is not None:
            at_val = _coerce_time_value(at_val, raw_text)
            if isinstance(at_val, str):
                solar_m = _SOLAR_RE.match(at_val.strip())
                if solar_m:
                    off = float(solar_m.group(2)) if solar_m.group(2) else 0.0
                    sub = dict(item, type=solar_m.group(1).lower(), offset_minutes=off)
                    sub.pop('at', None)
                    sub.pop('time', None)
                    return _parse_single_starter(
                        sub, idx, raw_text=raw_text, devices=devices,
                        meta=meta, errors=errors, refs=refs,
                    )
            trig: dict[str, Any] = {'type': 'schedule', 'at': at_val}
            days = item.get('days') if 'days' in item else item.get('weekdays')
            if days is not None:
                trig['days'] = _expand_days(days)
            if item.get('timezone') is not None:
                trig['timezone'] = item['timezone']
            return trig
        if item.get('interval_seconds') is not None:
            trig = {'type': 'schedule', 'interval_seconds': item['interval_seconds']}
            if item.get('timezone') is not None:
                trig['timezone'] = item['timezone']
            return trig
        if item.get('cron') is not None:
            trig = {'type': 'schedule', 'cron': item['cron']}
            if item.get('timezone') is not None:
                trig['timezone'] = item['timezone']
            return trig
        errors.append(_make_diagnostic(
            'invalid_starter',
            'time/schedule starter requires at, cron, or interval_seconds',
            path=path,
        ))
        return None

    if stype == 'cron':
        expr = item.get('cron') if 'cron' in item else item.get('expression')
        trig = {'type': 'schedule', 'cron': expr}
        if item.get('timezone') is not None:
            trig['timezone'] = item['timezone']
        return trig

    if stype in ('sunrise', 'sunset'):
        raw_offset = item.get('offset_minutes', item.get('offset', 0))
        if isinstance(item.get(stype), dict):
            sub_cfg = item[stype]
            raw_offset = sub_cfg.get('offset_minutes', sub_cfg.get('offset', raw_offset))
        offset_min = _parse_offset_minutes(raw_offset)
        if offset_min is None:
            errors.append(_make_diagnostic(
                'invalid_offset',
                f'{stype} offset_minutes must be numeric or a duration string, got {raw_offset!r}',
                path=f'{path}.offset_minutes',
            ))
            offset_min = 0.0
        trig = {'type': stype, 'offset_minutes': offset_min}
        days = item.get('days') if 'days' in item else item.get('weekdays')
        if days is not None:
            trig['days'] = _expand_days(days)
        if item.get('timezone') is not None:
            trig['timezone'] = item['timezone']
        if item.get('latitude') is not None:
            trig['latitude'] = item['latitude']
        if item.get('longitude') is not None:
            trig['longitude'] = item['longitude']
        has_coords = (
            (_is_finite_number(trig.get('latitude')) and _is_finite_number(trig.get('longitude')))
            or (_is_finite_number(meta.get('latitude')) and _is_finite_number(meta.get('longitude')))
        )
        if not has_coords:
            errors.append(_make_diagnostic(
                'missing_location',
                f'{stype} starter requires latitude and longitude in metadata or starter',
                path=path,
            ))
        return trig

    if stype == 'state':
        raw_dev = item.get('device_key') or item.get('device') or item.get('entity_id') or item.get('device_id')
        dev_key, dev_obj = _resolve_ref_in_context(
            raw_dev, devices=devices, path=f'{path}.device', errors=errors,
        )
        raw_for = item.get('for_seconds', item.get('for', 0))
        for_s = _parse_duration_seconds(raw_for)
        if for_s is None:
            errors.append(_make_diagnostic(
                'invalid_duration',
                f'for_seconds must be a non-negative duration, got {raw_for!r}',
                path=f'{path}.for_seconds',
            ))
            for_s = 0.0
        trig = {'type': 'state_change', 'entity_id': dev_key or '', 'for_seconds': for_s}
        for to_key in ('to_state', 'to', 'is', 'state'):
            if to_key in item and item[to_key] is not None:
                trig['to_state'] = item[to_key]
                break
        for from_key in ('from_state', 'from'):
            if from_key in item and item[from_key] is not None:
                trig['from_state'] = item[from_key]
                break
        if item.get('attribute') is not None:
            trig['attribute'] = item['attribute']
        if item.get('trait') is not None:
            trig['trait'] = item['trait']
        refs.append({
            'kind': 'starter',
            'path': path,
            'device_key': dev_key,
            'device': dev_obj,
            'trait': item.get('trait') or _extract_gh_trait(item.get('type')),
            'attribute': item.get('attribute'),
            'expected_firmware': item.get('expected_firmware') or item.get('firmware'),
        })
        return trig

    if stype == 'numeric':
        raw_dev = item.get('device_key') or item.get('device') or item.get('entity_id') or item.get('device_id')
        dev_key, dev_obj = _resolve_ref_in_context(
            raw_dev, devices=devices, path=f'{path}.device', errors=errors,
        )
        raw_for = item.get('for_seconds', item.get('for', 0))
        for_s = _parse_duration_seconds(raw_for)
        if for_s is None:
            errors.append(_make_diagnostic(
                'invalid_duration',
                f'for_seconds must be a non-negative duration, got {raw_for!r}',
                path=f'{path}.for_seconds',
            ))
            for_s = 0.0
        trig = {'type': 'numeric_threshold', 'entity_id': dev_key or '', 'for_seconds': for_s}
        if item.get('above') is not None:
            trig['above'] = item['above']
        if item.get('below') is not None:
            trig['below'] = item['below']
        if item.get('attribute') is not None:
            trig['attribute'] = item['attribute']
        if item.get('trait') is not None:
            trig['trait'] = item['trait']
        refs.append({
            'kind': 'starter',
            'path': path,
            'device_key': dev_key,
            'device': dev_obj,
            'trait': item.get('trait'),
            'attribute': item.get('attribute'),
            'expected_firmware': item.get('expected_firmware') or item.get('firmware'),
        })
        return trig

    if stype == 'event':
        raw_dev = item.get('device_key') or item.get('device') or item.get('entity_id') or item.get('device_id')
        dev_key: str | None = None
        dev_obj: dict[str, Any] | None = None
        if raw_dev is not None:
            dev_key, dev_obj = _resolve_ref_in_context(
                raw_dev, devices=devices, path=f'{path}.device', errors=errors,
            )
        event_type = item.get('event_type') or item.get('event') or _extract_gh_event(item.get('type'))
        trig = {'type': 'device_event', 'event_type': event_type or ''}
        if dev_key:
            trig['entity_id'] = dev_key
            trig['device_id'] = dev_key
        match_data = item.get('match') if 'match' in item else (item.get('payload') or item.get('data'))
        if match_data is not None:
            trig['match'] = match_data
        if dev_key:
            refs.append({
                'kind': 'starter',
                'path': path,
                'device_key': dev_key,
                'device': dev_obj,
                'trait': item.get('trait') or _extract_gh_trait(item.get('type')),
                'event_type': event_type,
                'expected_firmware': item.get('expected_firmware') or item.get('firmware'),
            })
        return trig

    if stype == 'multi_click':
        raw_dev = item.get('device_key') or item.get('device') or item.get('entity_id') or item.get('device_id')
        dev_key, dev_obj = _resolve_ref_in_context(
            raw_dev, devices=devices, path=f'{path}.device', errors=errors,
        )
        raw_count = item.get('count', item.get('clicks', item.get('presses', 2)))
        if isinstance(raw_count, bool) or not isinstance(raw_count, int) or raw_count < 1:
            errors.append(_make_diagnostic(
                'invalid_multi_click',
                f'multi_click count must be a positive integer, got {raw_count!r}',
                path=f'{path}.count',
            ))
            count_val = 2
        else:
            count_val = raw_count
        match_payload: dict[str, Any] = {'count': count_val}
        if item.get('button') is not None:
            match_payload['button'] = item['button']
        if item.get('window_ms') is not None:
            w_ms = item['window_ms']
            if not _is_finite_number(w_ms) or float(w_ms) <= 0:
                errors.append(_make_diagnostic(
                    'invalid_multi_click',
                    f'multi_click window_ms must be > 0, got {w_ms!r}',
                    path=f'{path}.window_ms',
                ))
            else:
                match_payload['window_ms'] = int(w_ms)
        if isinstance(item.get('match'), dict):
            merged = dict(item['match'])
            merged.update(match_payload)
            match_payload = merged
        trig = {
            'type': 'device_event',
            'event_type': 'multi_click',
            'match': match_payload,
        }
        if dev_key:
            trig['entity_id'] = dev_key
            trig['device_id'] = dev_key
            refs.append({
                'kind': 'starter',
                'path': path,
                'device_key': dev_key,
                'device': dev_obj,
                'trait': item.get('trait') or 'multi_click',
                'event_type': 'multi_click',
                'expected_firmware': item.get('expected_firmware') or item.get('firmware'),
            })
        return trig

    errors.append(_make_diagnostic(
        'unsupported_starter_type',
        f'Unsupported starter type: {stype!r}',
        path=f'{path}.type',
    ))
    return None


def _extract_gh_trait(raw_type: Any) -> str | None:
    if not isinstance(raw_type, str):
        return None
    for prefix in ('device.state.', 'device.event.', 'device.command.'):
        if raw_type.startswith(prefix):
            return raw_type[len(prefix):]
    return None


def _extract_gh_event(raw_type: Any) -> str | None:
    if isinstance(raw_type, str) and raw_type.startswith('device.event.'):
        return raw_type[len('device.event.'):]
    return None


def _parse_starters(
    doc: dict[str, Any],
    *,
    raw_text: str,
    devices: Any,
    meta: dict[str, Any],
    errors: list[dict[str, Any]],
    refs: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    raw = None
    for key in ('starters', 'triggers', 'starter'):
        if key in doc and doc[key] is not None:
            raw = doc[key]
            break
    if raw is None:
        errors.append(_make_diagnostic(
            'missing_starters',
            'Script requires at least one starter in starters/triggers',
            path='starters',
        ))
        return []
    if isinstance(raw, dict):
        items = [raw]
    elif isinstance(raw, list):
        items = raw
    else:
        errors.append(_make_diagnostic(
            'invalid_starters',
            'starters must be a list of starter definitions',
            path='starters',
        ))
        return []
    if not items:
        errors.append(_make_diagnostic(
            'missing_starters',
            'starters must contain at least one starter',
            path='starters',
        ))
        return []
    out: list[dict[str, Any]] = []
    for idx, item in enumerate(items):
        parsed = _parse_single_starter(
            item, idx, raw_text=raw_text, devices=devices,
            meta=meta, errors=errors, refs=refs,
        )
        if parsed is not None:
            out.append(parsed)
    return out


def _parse_single_condition(
    item: Any,
    path: str,
    *,
    raw_text: str,
    devices: Any,
    meta: dict[str, Any],
    errors: list[dict[str, Any]],
    refs: list[dict[str, Any]],
    synthetic_entities: set[str],
) -> dict[str, Any] | None:
    if not isinstance(item, dict) or not item:
        errors.append(_make_diagnostic(
            'invalid_condition',
            'Each condition must be a non-empty mapping',
            path=path,
        ))
        return None

    # Shorthand boolean wrappers: {all: [...]}, {any: [...]}, {not: ...}
    if 'type' not in item:
        if 'all' in item or 'and' in item:
            subs = item.get('all') if 'all' in item else item.get('and')
            return _parse_single_condition(
                {'type': 'all', 'conditions': subs}, path, raw_text=raw_text,
                devices=devices, meta=meta, errors=errors, refs=refs,
                synthetic_entities=synthetic_entities,
            )
        if 'any' in item or 'or' in item:
            subs = item.get('any') if 'any' in item else item.get('or')
            return _parse_single_condition(
                {'type': 'any', 'conditions': subs}, path, raw_text=raw_text,
                devices=devices, meta=meta, errors=errors, refs=refs,
                synthetic_entities=synthetic_entities,
            )
        if 'not' in item:
            sub = item['not']
            wrapped = {'type': 'not', 'conditions': sub} if isinstance(sub, list) else {'type': 'not', 'condition': sub}
            return _parse_single_condition(
                wrapped, path, raw_text=raw_text, devices=devices,
                meta=meta, errors=errors, refs=refs,
                synthetic_entities=synthetic_entities,
            )

    raw_type = item.get('type')
    ctype = raw_type.strip().lower() if isinstance(raw_type, str) else ''
    if not ctype:
        if any(k in item for k in ('after', 'before', 'start', 'end', 'days', 'weekdays')):
            ctype = 'time_window'
        elif 'presence' in item or 'mode' in item:
            ctype = 'presence'
        elif any(k in item for k in ('device', 'device_key', 'entity_id')):
            ctype = 'state'

    if ctype in ('all', 'and', 'any', 'or'):
        target_type = 'and' if ctype in ('all', 'and') else 'or'
        subs = item.get('conditions')
        if not isinstance(subs, list) or not subs:
            errors.append(_make_diagnostic(
                'invalid_condition',
                f'{ctype} condition requires a non-empty conditions list',
                path=f'{path}.conditions',
            ))
            return None
        parsed_subs = []
        for idx, sub in enumerate(subs):
            p = _parse_single_condition(
                sub, f'{path}.conditions[{idx}]', raw_text=raw_text,
                devices=devices, meta=meta, errors=errors, refs=refs,
                synthetic_entities=synthetic_entities,
            )
            if p is not None:
                parsed_subs.append(p)
        return {'type': target_type, 'conditions': parsed_subs}

    if ctype == 'not':
        if 'condition' in item:
            child = _parse_single_condition(
                item['condition'], f'{path}.condition', raw_text=raw_text,
                devices=devices, meta=meta, errors=errors, refs=refs,
                synthetic_entities=synthetic_entities,
            )
            return {'type': 'not', 'condition': child} if child is not None else None
        if isinstance(item.get('conditions'), list) and item['conditions']:
            parsed_subs = []
            for idx, sub in enumerate(item['conditions']):
                p = _parse_single_condition(
                    sub, f'{path}.conditions[{idx}]', raw_text=raw_text,
                    devices=devices, meta=meta, errors=errors, refs=refs,
                    synthetic_entities=synthetic_entities,
                )
                if p is not None:
                    parsed_subs.append(p)
            return {'type': 'not', 'conditions': parsed_subs}
        errors.append(_make_diagnostic(
            'invalid_condition',
            'not condition requires condition or non-empty conditions',
            path=path,
        ))
        return None

    if ctype in ('time_window', 'time.between', 'time'):
        cond: dict[str, Any] = {'type': 'time_window'}
        after = item.get('after') if 'after' in item else item.get('start')
        before = item.get('before') if 'before' in item else item.get('end')
        days = item.get('days') if 'days' in item else item.get('weekdays')
        if after is not None:
            cond['after'] = _coerce_time_value(after, raw_text)
        if before is not None:
            cond['before'] = _coerce_time_value(before, raw_text)
        if days is not None:
            cond['days'] = _expand_days(days)
        if item.get('timezone') is not None:
            cond['timezone'] = item['timezone']
        if item.get('latitude') is not None:
            cond['latitude'] = item['latitude']
        if item.get('longitude') is not None:
            cond['longitude'] = item['longitude']
        uses_solar = any(
            isinstance(cond.get(k), str) and _SOLAR_RE.match(cond[k].strip())
            for k in ('after', 'before')
        )
        if uses_solar:
            has_coords = (
                (_is_finite_number(cond.get('latitude')) and _is_finite_number(cond.get('longitude')))
                or (_is_finite_number(meta.get('latitude')) and _is_finite_number(meta.get('longitude')))
            )
            if not has_coords:
                errors.append(_make_diagnostic(
                    'missing_location',
                    'time_window with sunrise/sunset bounds requires latitude and longitude',
                    path=path,
                ))
        return cond

    if ctype in ('sunrise', 'sunset'):
        raw_offset = item.get('offset_minutes', item.get('offset', 0))
        offset_min = _parse_offset_minutes(raw_offset)
        if offset_min is None:
            errors.append(_make_diagnostic(
                'invalid_offset',
                f'{ctype} offset_minutes must be numeric or duration string, got {raw_offset!r}',
                path=f'{path}.offset_minutes',
            ))
            offset_min = 0.0
        cond = {'type': ctype, 'offset_minutes': offset_min}
        for key in ('window_minutes', 'mode', 'relation', 'timezone', 'latitude', 'longitude'):
            if item.get(key) is not None:
                cond[key] = item[key]
        days = item.get('days') if 'days' in item else item.get('weekdays')
        if days is not None:
            cond['days'] = _expand_days(days)
        has_coords = (
            (_is_finite_number(cond.get('latitude')) and _is_finite_number(cond.get('longitude')))
            or (_is_finite_number(meta.get('latitude')) and _is_finite_number(meta.get('longitude')))
        )
        if not has_coords:
            errors.append(_make_diagnostic(
                'missing_location',
                f'{ctype} condition requires latitude and longitude',
                path=path,
            ))
        return cond

    if ctype in ('presence', 'home.state.homepresence'):
        raw_dev = item.get('device_key') or item.get('device') or item.get('entity_id')
        if raw_dev is not None:
            ent_id, dev_obj = _resolve_ref_in_context(
                raw_dev, devices=devices, path=f'{path}.device', errors=errors,
            )
            if ent_id:
                refs.append({
                    'kind': 'condition',
                    'path': path,
                    'device_key': ent_id,
                    'device': dev_obj,
                    'trait': 'presence',
                    'expected_firmware': item.get('expected_firmware') or item.get('firmware'),
                })
        else:
            person = item.get('person') or item.get('member') or item.get('user')
            ent_id = f'presence.{_slugify_id(str(person))}' if person else 'home.presence'
            synthetic_entities.add(ent_id)
        expected = item.get('state', item.get('equals', item.get('mode', item.get('presence', item.get('is')))))
        if expected is None and 'not_equals' not in item and 'in' not in item:
            errors.append(_make_diagnostic(
                'invalid_condition',
                'presence condition requires state/mode (e.g. "home" or "away")',
                path=path,
            ))
            return None
        cond = {'type': 'state', 'entity_id': ent_id or 'home.presence', 'condition_kind': 'presence'}
        if expected is not None:
            norm_exp = expected.strip().lower() if isinstance(expected, str) and expected.strip().upper() in ('HOME', 'AWAY') else expected
            cond['equals'] = norm_exp
        if 'not_equals' in item:
            cond['not_equals'] = item['not_equals']
        if 'in' in item:
            cond['in'] = item['in']
        if item.get('person') is not None:
            cond['person'] = item['person']
        return cond

    if ctype in ('state', 'numeric') or ctype.startswith('device.state.'):
        raw_dev = item.get('device_key') or item.get('device') or item.get('entity_id') or item.get('device_id')
        dev_key, dev_obj = _resolve_ref_in_context(
            raw_dev, devices=devices, path=f'{path}.device', errors=errors,
        )
        cond = {'type': 'state', 'entity_id': dev_key or ''}
        if 'equals' in item:
            cond['equals'] = item['equals']
        elif 'is' in item:
            cond['equals'] = item['is']
        if 'state' in item:
            cond['state'] = item['state']
        if 'not_equals' in item:
            cond['not_equals'] = item['not_equals']
        elif 'is_not' in item:
            cond['not_equals'] = item['is_not']
        if 'in' in item:
            cond['in'] = item['in']
        if 'above' in item:
            cond['above'] = item['above']
        if 'below' in item:
            cond['below'] = item['below']
        if item.get('attribute') is not None:
            cond['attribute'] = item['attribute']
        if item.get('trait') is not None:
            cond['trait'] = item['trait']
        refs.append({
            'kind': 'condition',
            'path': path,
            'device_key': dev_key,
            'device': dev_obj,
            'trait': item.get('trait') or _extract_gh_trait(item.get('type')),
            'attribute': item.get('attribute'),
            'expected_firmware': item.get('expected_firmware') or item.get('firmware'),
        })
        return cond

    errors.append(_make_diagnostic(
        'unsupported_condition_type',
        f'Unsupported condition type: {raw_type!r}',
        path=f'{path}.type',
    ))
    return None


def _parse_conditions(
    doc: dict[str, Any],
    *,
    raw_text: str,
    devices: Any,
    meta: dict[str, Any],
    errors: list[dict[str, Any]],
    refs: list[dict[str, Any]],
    synthetic_entities: set[str],
) -> list[dict[str, Any]]:
    raw = doc.get('conditions') if 'conditions' in doc else doc.get('condition')
    if raw is None:
        return []
    if isinstance(raw, dict):
        items = [raw]
    elif isinstance(raw, list):
        items = raw
    else:
        errors.append(_make_diagnostic(
            'invalid_conditions',
            'conditions must be a list or condition mapping',
            path='conditions',
        ))
        return []
    out: list[dict[str, Any]] = []
    for idx, item in enumerate(items):
        parsed = _parse_single_condition(
            item, f'conditions[{idx}]', raw_text=raw_text, devices=devices,
            meta=meta, errors=errors, refs=refs,
            synthetic_entities=synthetic_entities,
        )
        if parsed is not None:
            out.append(parsed)
    return out


def _validate_local_notification(
    skill_id: str,
    params: dict[str, Any],
    *,
    path: str,
    errors: list[dict[str, Any]],
) -> None:
    try:
        composer._validate_notification_params(skill_id, params)
    except ValueError as exc:
        errors.append(_make_diagnostic(
            'invalid_params',
            f'{skill_id} params invalid: {exc}',
            path=f'{path}.params',
        ))


def _parse_single_action(
    item: Any,
    path: str,
    *,
    devices: Any,
    errors: list[dict[str, Any]],
    refs: list[dict[str, Any]],
) -> dict[str, Any] | None:
    if not isinstance(item, dict) or not item:
        errors.append(_make_diagnostic(
            'invalid_action',
            'Each action must be a non-empty mapping',
            path=path,
        ))
        return None

    raw_type = item.get('type')
    atype = raw_type.strip().lower() if isinstance(raw_type, str) else ''

    # 1. Delay step
    is_delay = (
        atype in ('delay', 'time.delay')
        or ('delay' in item and 'action' not in item and 'primitive_id' not in item)
        or ('delay_seconds' in item and 'action' not in item and 'primitive_id' not in item and atype != 'timer')
    )
    if is_delay:
        raw_dur = item.get('delay_seconds', item.get('delay', item.get('duration', item.get('for'))))
        secs = _parse_duration_seconds(raw_dur)
        if secs is None:
            errors.append(_make_diagnostic(
                'invalid_delay',
                f'delay_seconds must be a non-negative number or duration string, got {raw_dur!r}',
                path=f'{path}.delay_seconds',
            ))
            return None
        return {'type': 'delay', 'delay_seconds': secs}

    # 2. Timer step (automations.py compatibility)
    if atype == 'timer':
        raw_dur = item.get('duration_seconds', item.get('duration', item.get('delay_seconds')))
        secs = _parse_duration_seconds(raw_dur)
        if secs is None:
            errors.append(_make_diagnostic(
                'invalid_timer',
                f'timer duration_seconds must be a non-negative number, got {raw_dur!r}',
                path=f'{path}.duration_seconds',
            ))
            return None
        nested = _parse_single_action(
            item.get('action'), f'{path}.action', devices=devices, errors=errors, refs=refs,
        )
        if nested is None:
            return None
        out: dict[str, Any] = {'type': 'timer', 'duration_seconds': secs, 'action': nested}
        if item.get('timer_id') is not None:
            out['timer_id'] = str(item['timer_id'])
        return out

    # 3. Notify / Broadcast step
    action_field = item.get('action') or item.get('primitive_id') or item.get('skill_id')
    is_notify = (
        atype == 'notify'
        or 'notify' in item
        or (isinstance(action_field, str) and action_field.strip().lower() == 'notify')
    )
    is_broadcast = (
        atype == 'broadcast'
        or 'broadcast' in item
        or (isinstance(action_field, str) and action_field.strip().lower() == 'broadcast')
    )
    if is_notify or is_broadcast:
        kind = 'notify' if is_notify else 'broadcast'
        shorthand = item.get(kind)
        if isinstance(shorthand, str):
            params: dict[str, Any] = {'message': shorthand}
        elif isinstance(shorthand, dict):
            params = dict(shorthand)
        elif isinstance(item.get('params'), dict):
            params = dict(item['params'])
        else:
            params = {}
        for fld in ('message', 'title', 'priority', 'room', 'channel'):
            if fld in item and fld not in params and item[fld] is not None:
                params[fld] = item[fld]
        _validate_local_notification(kind, params, path=path, errors=errors)

        raw_dev = item.get('device_key') or item.get('device') or item.get('target') or item.get('entity_id')
        if kind == 'notify' and raw_dev is not None:
            dev_key, dev_obj = _resolve_ref_in_context(
                raw_dev, devices=devices, path=f'{path}.device', errors=errors, allow_fabric=True,
            )
        else:
            dev_key, dev_obj = 'fabric', None

        step: dict[str, Any] = {
            'type': kind,
            'action': kind,
            'primitive_id': kind,
            'target': dev_key or 'fabric',
            'device_key': dev_key or 'fabric',
            'params': params,
        }
        if dev_key and dev_key != 'fabric':
            refs.append({
                'kind': 'action',
                'path': path,
                'device_key': dev_key,
                'device': dev_obj,
                'primitive_id': kind,
                'params': params,
                'expected_firmware': item.get('expected_firmware') or item.get('firmware'),
            })
        return step

    # 4. Sequential device / primitive / skill action
    prim = (
        item.get('primitive_id')
        or item.get('action')
        or item.get('skill_id')
        or item.get('command')
        or (_extract_gh_trait(raw_type) if isinstance(raw_type, str) and raw_type.startswith('device.command.') else None)
    )
    if not isinstance(prim, str) or not prim.strip():
        errors.append(_make_diagnostic(
            'missing_action',
            'Action step requires non-empty primitive_id, action, or skill_id',
            path=path,
        ))
        return None
    prim = prim.strip()

    raw_params = item.get('params', item.get('args', item.get('payload', {})))
    if raw_params is None:
        raw_params = {}
    if not isinstance(raw_params, dict):
        errors.append(_make_diagnostic(
            'invalid_params',
            'Action params must be a mapping',
            path=f'{path}.params',
        ))
        raw_params = {}
    else:
        raw_params = copy.deepcopy(raw_params)

    raw_dev = item.get('device_key') or item.get('device') or item.get('devices') or item.get('target') or item.get('entity_id') or item.get('device_id')
    if isinstance(raw_dev, list) and len(raw_dev) == 1:
        raw_dev = raw_dev[0]
    is_fabric_skill = composer._skill_audience(prim, default='') == 'fabric'
    dev_key = None
    dev_obj = None
    if raw_dev is not None:
        dev_key, dev_obj = _resolve_ref_in_context(
            raw_dev,
            devices=devices,
            path=f'{path}.device',
            errors=errors,
            allow_fabric=is_fabric_skill or str(raw_dev).strip().lower() == 'fabric',
        )
    elif is_fabric_skill:
        dev_key = 'fabric'

    step_out: dict[str, Any] = {
        'action': prim,
        'primitive_id': prim,
        'params': raw_params,
    }
    if dev_key:
        step_out['target'] = dev_key
        step_out['device_key'] = dev_key
    if item.get('on_fail') is not None:
        if item['on_fail'] not in composer.FAILURE_STRATEGIES:
            errors.append(_make_diagnostic(
                'invalid_on_fail',
                f'on_fail must be one of {composer.FAILURE_STRATEGIES!r}, got {item["on_fail"]!r}',
                path=f'{path}.on_fail',
            ))
        else:
            step_out['on_fail'] = item['on_fail']
    if isinstance(item.get('undo'), dict):
        step_out['undo'] = copy.deepcopy(item['undo'])
    if item.get('trait') is not None:
        step_out['trait'] = item['trait']

    refs.append({
        'kind': 'action',
        'path': path,
        'device_key': dev_key,
        'device': dev_obj,
        'primitive_id': prim,
        'trait': item.get('trait') or _extract_gh_trait(raw_type),
        'capability': item.get('capability'),
        'params': raw_params,
        'expected_firmware': item.get('expected_firmware') or item.get('firmware'),
    })
    return step_out


def _parse_actions(
    doc: dict[str, Any],
    *,
    devices: Any,
    errors: list[dict[str, Any]],
    refs: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    raw = doc.get('actions') if 'actions' in doc else doc.get('action')
    if raw is None:
        errors.append(_make_diagnostic(
            'missing_actions',
            'Script requires at least one action in actions',
            path='actions',
        ))
        return []
    if isinstance(raw, dict):
        items = [raw]
    elif isinstance(raw, list):
        items = raw
    else:
        errors.append(_make_diagnostic(
            'invalid_actions',
            'actions must be a list of action steps',
            path='actions',
        ))
        return []
    if not items:
        errors.append(_make_diagnostic(
            'missing_actions',
            'actions must contain at least one action step',
            path='actions',
        ))
        return []
    out: list[dict[str, Any]] = []
    for idx, item in enumerate(items):
        parsed = _parse_single_action(
            item, f'actions[{idx}]', devices=devices, errors=errors, refs=refs,
        )
        if parsed is not None:
            out.append(parsed)
    return out


# ---------------------------------------------------------------------------
# Drift Detection (firmware, traits/capabilities, primitives, schemas, routes)
# ---------------------------------------------------------------------------

def _as_name_set(val: Any) -> set[str]:
    if isinstance(val, dict):
        return {str(k).strip().lower() for k in val.keys() if str(k).strip()}
    if isinstance(val, (list, tuple, set, frozenset)):
        out: set[str] = set()
        for item in val:
            if isinstance(item, str) and item.strip():
                out.add(item.strip().lower())
            elif isinstance(item, dict):
                for key in ('id', 'primitive_id', 'skill_id', 'name', 'trait'):
                    if isinstance(item.get(key), str) and item[key].strip():
                        out.add(item[key].strip().lower())
        return out
    return set()


def _lookup_schema(
    prim_id: str,
    device: dict[str, Any] | None,
    router: Any,
) -> dict[str, Any] | None:
    if isinstance(device, dict):
        for container_key in ('primitive_schemas', 'schemas', 'action_schemas'):
            bag = device.get(container_key)
            if isinstance(bag, dict) and isinstance(bag.get(prim_id), dict):
                return bag[prim_id]
        prims = device.get('primitives')
        if isinstance(prims, dict) and isinstance(prims.get(prim_id), dict):
            entry = prims[prim_id]
            if isinstance(entry.get('input'), dict):
                return entry['input']
            if 'properties' in entry or 'required' in entry:
                return entry
    if router is not None:
        for attr in ('primitive_schema', 'get_primitive_schema', 'get_primitive'):
            fn = getattr(router, attr, None)
            if callable(fn):
                try:
                    res = fn(prim_id)
                except Exception:
                    res = None
                if isinstance(res, dict):
                    if isinstance(res.get('input'), dict):
                        return res['input']
                    if 'properties' in res or 'required' in res:
                        return res
    spec, _ = _safe_skill_spec(prim_id)
    if isinstance(spec, dict) and isinstance(spec.get('input'), dict):
        return spec['input']
    return None


def _safe_skill_spec(skill_id: str) -> tuple[dict[str, Any] | None, bool]:
    try:
        return composer._skill_spec(skill_id)
    except Exception:
        local = composer.LOCAL_NOTIFICATION_SKILLS.get(skill_id)
        return (local, False) if local is not None else (None, False)


def _check_json_schema_drift(
    schema: dict[str, Any],
    params: dict[str, Any],
    *,
    prim_id: str,
    device_key: str | None,
    path: str,
    drift_warnings: list[dict[str, Any]],
) -> None:
    required = schema.get('required') or []
    missing = [r for r in required if r not in params]
    if missing:
        drift_warnings.append(_make_diagnostic(
            'schema_drift',
            f'Primitive {prim_id!r} missing required param(s): {", ".join(missing)}',
            path=f'{path}.params',
            severity='warning',
            device_key=device_key,
            detail={'primitive_id': prim_id, 'missing_params': missing},
        ))

    props = schema.get('properties') or {}
    if props and schema.get('additionalProperties') is False:
        extra = sorted(set(params) - set(props))
        if extra:
            drift_warnings.append(_make_diagnostic(
                'schema_drift',
                f'Primitive {prim_id!r} received unexpected param(s): {", ".join(extra)}',
                path=f'{path}.params',
                severity='warning',
                device_key=device_key,
                detail={'primitive_id': prim_id, 'unexpected_params': extra},
            ))

    type_map: dict[str, tuple[type, ...]] = {
        'string': (str,),
        'integer': (int,),
        'number': (int, float),
        'boolean': (bool,),
        'array': (list,),
        'object': (dict,),
    }
    for pname, pval in params.items():
        pspec = props.get(pname)
        if not isinstance(pspec, dict):
            continue
        expected_type = pspec.get('type')
        if expected_type in type_map:
            bad_bool = expected_type in ('integer', 'number') and isinstance(pval, bool)
            if bad_bool or not isinstance(pval, type_map[expected_type]):
                drift_warnings.append(_make_diagnostic(
                    'schema_drift',
                    f'Primitive {prim_id!r} param {pname!r} expects {expected_type}, got {type(pval).__name__}',
                    path=f'{path}.params.{pname}',
                    severity='warning',
                    device_key=device_key,
                    detail={'primitive_id': prim_id, 'param': pname, 'expected': expected_type},
                ))
        if 'enum' in pspec and pval not in pspec['enum']:
            drift_warnings.append(_make_diagnostic(
                'schema_drift',
                f'Primitive {prim_id!r} param {pname!r} value {pval!r} not in {pspec["enum"]!r}',
                path=f'{path}.params.{pname}',
                severity='warning',
                device_key=device_key,
                detail={'primitive_id': prim_id, 'param': pname, 'allowed': list(pspec['enum'])},
            ))


def _check_router_drift(
    router: Any,
    prim_id: str,
    device_key: str | None,
    *,
    path: str,
    drift_warnings: list[dict[str, Any]],
) -> None:
    if router is None or prim_id in composer.LOCAL_NOTIFICATION_SKILLS:
        return
    skill_routes_fn = getattr(router, 'skill_routes', None)
    if not callable(skill_routes_fn):
        return
    target_arg = None if device_key in (None, 'fabric') else device_key
    try:
        doc = skill_routes_fn(prim_id, target_arg)
    except Exception as exc:
        drift_warnings.append(_make_diagnostic(
            'route_drift',
            f'No ready route for primitive {prim_id!r} on {device_key or "fabric"!r}: {exc}',
            path=path,
            severity='warning',
            device_key=device_key,
            detail={'primitive_id': prim_id, 'reason': str(exc)},
        ))
        return
    if not isinstance(doc, dict):
        return
    sel = doc.get('selected_route_id')
    routes = doc.get('routes') or []
    ready = any(r.get('route_id') == sel and r.get('state') == 'READY' for r in routes if isinstance(r, dict))
    if not ready:
        reasons = sorted({str(r.get('reason') or r.get('state') or 'unavailable') for r in routes if isinstance(r, dict)})
        drift_warnings.append(_make_diagnostic(
            'route_drift',
            f'Primitive {prim_id!r} has no READY route on {device_key or "fabric"!r} ({", ".join(reasons) or "none"})',
            path=path,
            severity='warning',
            device_key=device_key,
            detail={'primitive_id': prim_id, 'reasons': reasons},
        ))


def _detect_drift(
    refs: list[dict[str, Any]],
    *,
    meta: dict[str, Any],
    router: Any,
) -> list[dict[str, Any]]:
    drift_warnings: list[dict[str, Any]] = []
    seen_offline: set[str] = set()
    meta_fw = meta.get('expected_firmware')

    for ref in refs:
        dev = ref.get('device')
        dev_key = ref.get('device_key')
        path = ref.get('path', '')

        if isinstance(dev, dict):
            # 1. Offline / unlinked device drift
            is_offline = (
                dev.get('online') is False
                or str(dev.get('status', '')).lower() in ('offline', 'disconnected', 'unavailable')
                or ('handles' in dev and not dev.get('handles'))
            )
            if is_offline and dev_key and dev_key not in seen_offline:
                seen_offline.add(dev_key)
                drift_warnings.append(_make_diagnostic(
                    'device_offline',
                    f'Device {dev_key!r} is offline or has no live link; capabilities cannot be verified',
                    path=path,
                    severity='warning',
                    device_key=dev_key,
                ))

            # 2. Firmware drift
            actual_fw = dev.get('firmware_version') or dev.get('firmware')
            expected_fw = ref.get('expected_firmware') or dev.get('expected_firmware') or meta_fw
            if dev.get('firmware_drift') is True or (
                expected_fw is not None and actual_fw is not None and str(actual_fw) != str(expected_fw)
            ):
                drift_warnings.append(_make_diagnostic(
                    'firmware_drift',
                    f'Device {dev_key!r} firmware drift: expected {expected_fw!r}, found {actual_fw!r}',
                    path=path,
                    severity='warning',
                    device_key=dev_key,
                    detail={'expected_firmware': expected_fw, 'actual_firmware': actual_fw},
                ))

            # 3. Trait / capability / attribute drift
            dev_traits = _as_name_set(dev.get('traits')) | _as_name_set(dev.get('capabilities'))
            req_trait = ref.get('trait') or ref.get('capability')
            if req_trait and dev_traits and str(req_trait).strip().lower() not in dev_traits:
                drift_warnings.append(_make_diagnostic(
                    'trait_drift',
                    f'Device {dev_key!r} does not advertise trait/capability {req_trait!r}',
                    path=path,
                    severity='warning',
                    device_key=dev_key,
                    detail={'expected_trait': req_trait, 'available_traits': sorted(dev_traits)},
                ))

            req_attr = ref.get('attribute')
            if req_attr:
                dev_attrs = _as_name_set(dev.get('attributes')) | _as_name_set(dev.get('state'))
                if dev_attrs and str(req_attr).strip().lower() not in dev_attrs:
                    drift_warnings.append(_make_diagnostic(
                        'trait_drift',
                        f'Device {dev_key!r} does not expose attribute {req_attr!r}',
                        path=path,
                        severity='warning',
                        device_key=dev_key,
                        detail={'expected_attribute': req_attr, 'available_attributes': sorted(dev_attrs)},
                    ))

        # 4. Primitive / skill / audience / schema / route drift on actions
        if ref.get('kind') == 'action' and ref.get('primitive_id'):
            prim_id = str(ref['primitive_id'])
            if isinstance(dev, dict):
                dev_prims = (
                    _as_name_set(dev.get('primitives'))
                    | _as_name_set(dev.get('skills'))
                    | _as_name_set(dev.get('commands'))
                    | _as_name_set(dev.get('supported_actions'))
                )
                if dev_prims and prim_id.lower() not in dev_prims and prim_id not in composer.LOCAL_NOTIFICATION_SKILLS:
                    drift_warnings.append(_make_diagnostic(
                        'primitive_drift',
                        f'Device {dev_key!r} does not advertise primitive/action {prim_id!r}',
                        path=path,
                        severity='warning',
                        device_key=dev_key,
                        detail={'primitive_id': prim_id, 'available_primitives': sorted(dev_prims)},
                    ))
                elif prim_id in composer.SKILL_AUDIENCE and dev.get('category'):
                    aud = composer.SKILL_AUDIENCE[prim_id]
                    cat = str(dev.get('category')).strip().lower()
                    mismatch = (
                        (aud == 'computer' and cat != 'computer')
                        or (aud == 'vacuum' and cat != 'vacuum')
                        or (aud == 'tv' and cat != 'tv')
                        or (aud == 'android' and cat not in composer.ANDROID + ('tablet',))
                    )
                    if mismatch:
                        drift_warnings.append(_make_diagnostic(
                            'primitive_drift',
                            f'Primitive {prim_id!r} expects audience {aud!r}, but device {dev_key!r} has category {cat!r}',
                            path=path,
                            severity='warning',
                            device_key=dev_key,
                            detail={'primitive_id': prim_id, 'expected_audience': aud, 'device_category': cat},
                        ))

            schema = _lookup_schema(prim_id, dev if isinstance(dev, dict) else None, router)
            if isinstance(schema, dict):
                _check_json_schema_drift(
                    schema,
                    ref.get('params') or {},
                    prim_id=prim_id,
                    device_key=dev_key,
                    path=path,
                    drift_warnings=drift_warnings,
                )

            _check_router_drift(router, prim_id, dev_key, path=path, drift_warnings=drift_warnings)

    return drift_warnings


# ---------------------------------------------------------------------------
# Draft compilation & validation entrypoints
# ---------------------------------------------------------------------------

def draft_to_automation(draft: dict[str, Any]) -> automations.Automation:
    """Convert a parsed script draft dict into an inactive automations.Automation."""
    return automations.Automation(
        automation_id=str(draft.get('automation_id') or 'script_automation'),
        name=str(draft.get('name') or ''),
        triggers=copy.deepcopy(draft.get('triggers') or []),
        conditions=copy.deepcopy(draft.get('conditions') or []),
        actions=copy.deepcopy(draft.get('actions') or []),
        enabled=False,
        consent_granted=False,
        scope=str(draft.get('scope') or 'household'),
        owner=str(draft.get('owner') or 'owner'),
        paused=bool(draft.get('paused', False)),
        favorite=bool(draft.get('favorite', False)),
        timezone_name=str(draft.get('timezone_name') or draft.get('timezone') or 'UTC'),
        latitude=draft.get('latitude'),
        longitude=draft.get('longitude'),
        source='script',
        script_source=draft.get('script_source'),
        draft_errors=list(draft.get('draft_errors') or []),
    )


def _known_device_ids_for_engine(
    devices: Any,
    synthetic_entities: set[str],
) -> set[str] | None:
    if devices is None:
        return None
    known: set[str] = {'fabric'} | set(synthetic_entities)
    for rec in _normalize_devices(devices):
        known.add(rec['device_key'])
        known.update(rec['all_keys'])
    return known


def _merge_engine_errors(
    engine_errors: list[str],
    errors: list[dict[str, Any]],
) -> None:
    existing_codes = {e['code'] for e in errors}
    existing_msgs = {e['message'] for e in errors}
    for raw in engine_errors:
        if ':' in raw:
            code, msg = raw.split(':', 1)
            code = code.strip()
            msg = msg.strip()
        else:
            code = 'validation_error'
            msg = raw.strip()
        # Avoid duplicating errors already emitted with richer paths/details
        if code == 'missing_location' and 'missing_location' in existing_codes:
            continue
        if code == 'missing_triggers' and 'missing_starters' in existing_codes:
            continue
        if code == 'missing_actions' and 'missing_actions' in existing_codes:
            continue
        if code == 'unknown_device' and ('unknown_device' in existing_codes or 'ambiguous_device' in existing_codes):
            continue
        if code in ('invalid_scope', 'invalid_timezone', 'invalid_coordinates', 'invalid_automation_id') and code in existing_codes:
            continue
        if msg in existing_msgs:
            continue
        errors.append(_make_diagnostic(code, msg, path=''))


class MissingYamlError(ScriptEditorError):
    """The script needs PyYAML, which is not installed."""

    def __init__(self) -> None:
        super().__init__(
            'YAML scripts need the optional PyYAML package: python -m pip install PyYAML '
            '(or the [yaml] extra), then restart OpenBridge. Without it, write the script as JSON.',
            code='MISSING_DEPENDENCY',
        )


def _load_json_document(text: str) -> dict[str, Any]:
    if text.lstrip()[:1] not in ('{', '['):
        raise MissingYamlError()
    try:
        doc = json.loads(text)
    except ValueError as exc:
        raise ScriptEditorError(
            f'JSON syntax error: {exc}', code='yaml_syntax_error',
            line=getattr(exc, 'lineno', None), column=getattr(exc, 'colno', None),
        ) from None
    if not isinstance(doc, dict):
        raise ScriptEditorError(
            f'Script root must be a mapping, got {type(doc).__name__}', code='invalid_root')
    return doc


def _load_yaml_document(text: str) -> dict[str, Any]:
    if not isinstance(text, str) or not text.strip():
        raise ScriptEditorError('Script text must be a non-empty YAML string', code='empty_script')
    if yaml is None:
        return _load_json_document(text)
    try:
        doc = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        mark = getattr(exc, 'problem_mark', None)
        line = (mark.line + 1) if mark is not None else None
        col = (mark.column + 1) if mark is not None else None
        raise ScriptEditorError(
            f'YAML syntax error: {exc}',
            code='yaml_syntax_error',
            line=line,
            column=col,
        ) from None
    if not isinstance(doc, dict):
        raise ScriptEditorError(
            f'Script root must be a YAML mapping, got {type(doc).__name__}',
            code='invalid_root',
        )
    return doc


def _unwrap_automations_block(
    doc: dict[str, Any],
    warnings: list[dict[str, Any]],
) -> dict[str, Any]:
    """Support Google Home's optional top-level `automations: [{starters, ...}]` wrapper."""
    if 'automations' not in doc or 'starters' in doc or 'triggers' in doc:
        return doc
    blocks = doc.get('automations')
    if isinstance(blocks, dict):
        merged = dict(doc)
        merged.update(blocks)
        return merged
    if isinstance(blocks, list) and blocks and isinstance(blocks[0], dict):
        if len(blocks) > 1:
            warnings.append(_make_diagnostic(
                'multiple_automation_blocks',
                f'Script contains {len(blocks)} automation blocks; using the first block',
                path='automations',
                severity='warning',
            ))
        merged = dict(doc)
        merged.update(blocks[0])
        return merged
    return doc


def _compile_script(
    text: str,
    *,
    devices: Any = None,
    router: Any = None,
    existing_names: Any = None,
) -> dict[str, Any]:
    doc = _load_yaml_document(text)
    errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    refs: list[dict[str, Any]] = []
    synthetic_entities: set[str] = set()

    unknown_root = sorted(set(doc) - _ROOT_KEYS - {'enabled', 'consent_granted'})
    if unknown_root:
        warnings.append(_make_diagnostic(
            'unknown_root_keys',
            f'Unrecognized top-level key(s): {", ".join(unknown_root)}',
            path='',
            severity='warning',
            detail={'keys': unknown_root},
        ))

    effective_doc = _unwrap_automations_block(doc, warnings)
    meta = _parse_metadata(effective_doc, existing_names=existing_names, errors=errors, warnings=warnings)
    triggers = _parse_starters(
        effective_doc, raw_text=text, devices=devices, meta=meta, errors=errors, refs=refs,
    )
    conditions = _parse_conditions(
        effective_doc, raw_text=text, devices=devices, meta=meta,
        errors=errors, refs=refs, synthetic_entities=synthetic_entities,
    )
    actions = _parse_actions(effective_doc, devices=devices, errors=errors, refs=refs)

    # Delegate structural & domain validation to automations.validate_automation_detailed
    draft_stub = {
        'automation_id': meta['automation_id'],
        'name': meta['name'],
        'description': meta['description'],
        'scope': meta['scope'],
        'owner': meta['owner'],
        'timezone': meta['timezone'],
        'timezone_name': meta['timezone_name'],
        'paused': meta['paused'],
        'favorite': meta['favorite'],
        'latitude': meta['latitude'],
        'longitude': meta['longitude'],
        'triggers': triggers,
        'conditions': conditions,
        'actions': actions,
        'enabled': False,
        'consent_granted': False,
        'source': 'script',
        'script_source': text,
        'draft_errors': [],
    }
    auto = draft_to_automation(draft_stub)
    known_ids = _known_device_ids_for_engine(devices, synthetic_entities)
    engine_errors = automations.validate_automation_detailed(auto, devices=known_ids)
    _merge_engine_errors(engine_errors, errors)

    drift_warnings = _detect_drift(refs, meta=meta, router=router)
    draft_error_strings = [f'{e["code"]}: {e["message"]}' for e in errors]

    draft_automation = {
        'script_editor_version': SCRIPT_EDITOR_VERSION,
        'kind': 'automation_draft',
        'status': 'draft',
        'automation_id': meta['automation_id'],
        'name': meta['name'],
        'title': meta['name'],
        'description': meta['description'],
        'scope': meta['scope'],
        'owner': meta['owner'],
        'timezone': meta['timezone'],
        'timezone_name': meta['timezone_name'],
        'paused': meta['paused'],
        'favorite': meta['favorite'],
        'latitude': meta['latitude'],
        'longitude': meta['longitude'],
        'enabled': False,
        'consent_granted': False,
        'source': 'script',
        'script_source': text,
        'triggers': triggers,
        'conditions': conditions,
        'actions': actions,
        'draft_errors': draft_error_strings,
        'ready': not errors and bool(triggers) and bool(actions),
        'rollback': composer.NO_ATOMIC_ROLLBACK,
    }

    return {
        'valid': len(errors) == 0,
        'errors': errors,
        'warnings': warnings,
        'drift_warnings': drift_warnings,
        'draft_automation': draft_automation,
    }


def parse_script(
    text: str,
    *,
    devices: Any = None,
    router: Any = None,
    existing_names: Any = None,
) -> dict[str, Any]:
    """Parse a Google Home YAML script into an inactive OpenBridge draft automation.

    Raises ``ScriptEditorError`` on empty input, YAML syntax errors, or
    non-mapping root documents. Semantic/validation issues are recorded in
    ``draft_errors`` on the returned draft while keeping ``enabled=False``
    and ``consent_granted=False``.
    """
    compiled = _compile_script(
        text, devices=devices, router=router, existing_names=existing_names,
    )
    return compiled['draft_automation']


def validate_script(
    text: str,
    *,
    devices: Any = None,
    router: Any = None,
    existing_names: Any = None,
) -> dict[str, Any]:
    """Parse and validate a YAML script, returning errors, warnings, drift, and draft.

    Never raises on invalid YAML; syntax errors return ``valid=False`` and
    ``draft_automation=None``.
    """
    try:
        return _compile_script(
            text, devices=devices, router=router, existing_names=existing_names,
        )
    except MissingYamlError:
        raise                      # nothing was validated: not the same as an invalid script
    except ScriptEditorError as exc:
        return {
            'valid': False,
            'errors': [exc.to_dict()],
            'warnings': [],
            'drift_warnings': [],
            'draft_automation': None,
        }


# ---------------------------------------------------------------------------
# YAML Dumping (Automation / draft dict -> canonical Google Home YAML)
# ---------------------------------------------------------------------------

def _dump_starter(trig: dict[str, Any], records: list[dict[str, Any]]) -> dict[str, Any]:
    ttype = trig.get('type')
    if ttype == 'schedule':
        if trig.get('cron') is not None:
            out: dict[str, Any] = {'type': 'cron', 'cron': trig['cron']}
        elif trig.get('at') is not None:
            out = {'type': 'time', 'at': trig['at']}
            if trig.get('days') is not None:
                out['days'] = list(trig['days'])
        else:
            out = {'type': 'schedule', 'interval_seconds': trig.get('interval_seconds')}
        if trig.get('timezone') is not None:
            out['timezone'] = trig['timezone']
        return out

    if ttype in ('sunrise', 'sunset'):
        out = {'type': ttype}
        if trig.get('offset_minutes', 0) != 0:
            out['offset_minutes'] = trig['offset_minutes']
        for k in ('days', 'timezone', 'latitude', 'longitude'):
            if trig.get(k) is not None:
                out[k] = list(trig[k]) if k == 'days' else trig[k]
        return out

    if ttype == 'state_change':
        out = {'type': 'state', 'device': _format_device_for_dump(trig.get('entity_id'), records)}
        if trig.get('from_state') is not None:
            out['from_state'] = trig['from_state']
        if trig.get('to_state') is not None:
            out['to_state'] = trig['to_state']
        if trig.get('for_seconds'):
            out['for_seconds'] = trig['for_seconds']
        for k in ('attribute', 'trait'):
            if trig.get(k) is not None:
                out[k] = trig[k]
        return out

    if ttype == 'numeric_threshold':
        out = {'type': 'numeric', 'device': _format_device_for_dump(trig.get('entity_id'), records)}
        for k in ('attribute', 'above', 'below', 'trait'):
            if trig.get(k) is not None:
                out[k] = trig[k]
        if trig.get('for_seconds'):
            out['for_seconds'] = trig['for_seconds']
        return out

    if ttype == 'device_event':
        if trig.get('event_type') == 'multi_click':
            match = trig.get('match') or {}
            out = {'type': 'multi_click'}
            dev = trig.get('entity_id') or trig.get('device_id')
            if dev:
                out['device'] = _format_device_for_dump(dev, records)
            out['count'] = match.get('count', 2)
            for k in ('button', 'window_ms'):
                if k in match:
                    out[k] = match[k]
            return out
        out = {'type': 'event', 'event_type': trig.get('event_type')}
        dev = trig.get('entity_id') or trig.get('device_id')
        if dev:
            out['device'] = _format_device_for_dump(dev, records)
        if trig.get('match') is not None:
            out['match'] = copy.deepcopy(trig['match'])
        return out

    return copy.deepcopy(trig)


def _dump_condition(cond: dict[str, Any], records: list[dict[str, Any]]) -> dict[str, Any]:
    ctype = cond.get('type')
    if ctype in ('and', 'all'):
        return {
            'type': 'all',
            'conditions': [_dump_condition(c, records) for c in (cond.get('conditions') or [])],
        }
    if ctype in ('or', 'any'):
        return {
            'type': 'any',
            'conditions': [_dump_condition(c, records) for c in (cond.get('conditions') or [])],
        }
    if ctype == 'not':
        if 'condition' in cond:
            return {'type': 'not', 'condition': _dump_condition(cond['condition'], records)}
        return {
            'type': 'not',
            'conditions': [_dump_condition(c, records) for c in (cond.get('conditions') or [])],
        }
    if ctype == 'time_window':
        out: dict[str, Any] = {'type': 'time_window'}
        for k in ('after', 'before', 'days', 'timezone', 'latitude', 'longitude'):
            if cond.get(k) is not None:
                out[k] = list(cond[k]) if k == 'days' else cond[k]
        return out
    if ctype in ('sunrise', 'sunset'):
        out = {'type': ctype}
        if cond.get('offset_minutes', 0) != 0:
            out['offset_minutes'] = cond['offset_minutes']
        for k in ('window_minutes', 'mode', 'relation', 'days', 'timezone', 'latitude', 'longitude'):
            if cond.get(k) is not None:
                out[k] = list(cond[k]) if k == 'days' else cond[k]
        return out
    if ctype == 'state':
        if cond.get('condition_kind') == 'presence':
            out = {'type': 'presence'}
            if cond.get('person') is not None:
                out['person'] = cond['person']
            elif cond.get('entity_id') and cond['entity_id'] != 'home.presence':
                out['device'] = _format_device_for_dump(cond['entity_id'], records)
            if 'equals' in cond:
                out['state'] = cond['equals']
            elif 'state' in cond:
                out['state'] = cond['state']
            for k in ('not_equals', 'in'):
                if k in cond:
                    out[k] = copy.deepcopy(cond[k])
            return out
        out = {'type': 'state', 'device': _format_device_for_dump(cond.get('entity_id'), records)}
        for k in ('attribute', 'equals', 'state', 'not_equals', 'in', 'above', 'below', 'trait'):
            if k in cond and cond[k] is not None:
                out[k] = copy.deepcopy(cond[k])
        return out
    return copy.deepcopy(cond)


def _dump_action(act: dict[str, Any], records: list[dict[str, Any]]) -> dict[str, Any]:
    atype = act.get('type')
    if atype == 'delay' or ('delay_seconds' in act and 'action' not in act and atype != 'timer'):
        return {'type': 'delay', 'delay_seconds': act['delay_seconds']}
    if atype == 'timer':
        out: dict[str, Any] = {
            'type': 'timer',
            'duration_seconds': act['duration_seconds'],
            'action': _dump_action(act['action'], records),
        }
        if act.get('timer_id') is not None:
            out['timer_id'] = act['timer_id']
        return out

    prim = act.get('primitive_id') or act.get('action') or act.get('skill_id')
    if atype in ('notify', 'broadcast') or prim in ('notify', 'broadcast'):
        kind = atype if atype in ('notify', 'broadcast') else str(prim)
        out = {'type': kind}
        dev = act.get('device_key') or act.get('target')
        if kind == 'notify' and dev and dev != 'fabric':
            out['device'] = _format_device_for_dump(dev, records)
        params = act.get('params') or {}
        if isinstance(params, dict):
            for k in ('message', 'title', 'priority', 'room', 'channel'):
                if k in params:
                    out[k] = params[k]
        return out

    out = {}
    dev = act.get('device_key') or act.get('target') or act.get('entity_id') or act.get('device_id')
    if dev:
        formatted = _format_device_for_dump(dev, records)
        if formatted and formatted != dev:
            out['device'] = formatted
        else:
            out['device_key'] = dev
    if prim:
        out['primitive_id'] = prim
    if act.get('params'):
        out['params'] = copy.deepcopy(act['params'])
    if act.get('on_fail') is not None:
        out['on_fail'] = act['on_fail']
    if act.get('undo') is not None:
        out['undo'] = copy.deepcopy(act['undo'])
    return out


def dump_script(automation_or_dict: Any, *, devices: Any = None) -> str:
    """Serialize an Automation or draft automation dict to canonical YAML."""
    records = _normalize_devices(devices)
    if isinstance(automation_or_dict, automations.Automation):
        src: dict[str, Any] = {
            'automation_id': automation_or_dict.automation_id,
            'name': automation_or_dict.name,
            'description': '',
            'scope': automation_or_dict.scope,
            'owner': automation_or_dict.owner,
            'timezone': automation_or_dict.timezone_name,
            'paused': automation_or_dict.paused,
            'favorite': automation_or_dict.favorite,
            'latitude': automation_or_dict.latitude,
            'longitude': automation_or_dict.longitude,
            'triggers': automation_or_dict.triggers,
            'conditions': automation_or_dict.conditions,
            'actions': automation_or_dict.actions,
        }
    elif isinstance(automation_or_dict, dict):
        src = automation_or_dict
    else:
        raise ScriptEditorError(
            f'Expected Automation or dict, got {type(automation_or_dict).__name__}',
            code='invalid_dump_input',
        )

    raw_meta = src.get('metadata') if isinstance(src.get('metadata'), dict) else {}
    meta: dict[str, Any] = {}
    name = src.get('name') or src.get('title') or raw_meta.get('name') or 'Untitled script'
    meta['name'] = name
    desc = src.get('description') if 'description' in src else raw_meta.get('description', '')
    if desc:
        meta['description'] = desc
    aid = src.get('automation_id') or raw_meta.get('automation_id')
    if aid:
        meta['automation_id'] = aid
    meta['scope'] = src.get('scope') or raw_meta.get('scope') or 'household'
    meta['owner'] = src.get('owner') or raw_meta.get('owner') or 'owner'
    meta['timezone'] = (
        src.get('timezone_name') or src.get('timezone')
        or raw_meta.get('timezone_name') or raw_meta.get('timezone') or 'UTC'
    )
    paused = src.get('paused', raw_meta.get('paused', False))
    favorite = src.get('favorite', raw_meta.get('favorite', False))
    if paused:
        meta['paused'] = True
    if favorite:
        meta['favorite'] = True
    lat = src.get('latitude') if src.get('latitude') is not None else raw_meta.get('latitude')
    lon = src.get('longitude') if src.get('longitude') is not None else raw_meta.get('longitude')
    if lat is not None:
        meta['latitude'] = lat
    if lon is not None:
        meta['longitude'] = lon

    triggers = src.get('triggers') if 'triggers' in src else (src.get('starters') or [])
    conditions = src.get('conditions') or []
    actions = src.get('actions') if 'actions' in src else (src.get('steps') or [])
    if not all(isinstance(block, (list, tuple)) for block in (triggers, conditions, actions)):
        raise ScriptEditorError('triggers, conditions and actions must be lists', code='invalid_dump_input')

    payload: dict[str, Any] = {
        'metadata': meta,
        'starters': [_dump_starter(t, records) for t in triggers if isinstance(t, dict)],
    }
    if conditions:
        payload['conditions'] = [_dump_condition(c, records) for c in conditions if isinstance(c, dict)]
    payload['actions'] = [_dump_action(a, records) for a in actions if isinstance(a, dict)]

    if yaml is None:
        return json.dumps(payload, indent=2, ensure_ascii=False, default=str) + '\n'
    return yaml.safe_dump(payload, sort_keys=False, allow_unicode=True, default_flow_style=False)


# ---------------------------------------------------------------------------
# Cursor-aware YAML Autocompletion
# ---------------------------------------------------------------------------

def _collect_primitives(
    devices: Any,
    router: Any,
    active_device: dict[str, Any] | None = None,
) -> list[tuple[str, str]]:
    found: dict[str, str] = {}

    if isinstance(active_device, dict):
        for prim in sorted(
            _as_name_set(active_device.get('primitives'))
            | _as_name_set(active_device.get('skills'))
            | _as_name_set(active_device.get('commands'))
        ):
            found.setdefault(prim, f'supported by {active_device.get("label") or active_device.get("key")}')
        try:
            for sid in composer.candidates_for(active_device):
                spec, _ = _safe_skill_spec(sid)
                found.setdefault(sid, (spec or {}).get('plain', 'device skill'))
        except Exception:
            pass

    if not found:
        for rec in _normalize_devices(devices):
            raw = rec['raw']
            if isinstance(raw, dict):
                for prim in sorted(
                    _as_name_set(raw.get('primitives'))
                    | _as_name_set(raw.get('skills'))
                    | _as_name_set(raw.get('commands'))
                ):
                    found.setdefault(prim, f'device primitive ({rec["display_label"]})')
        for sid, aud in sorted(composer.SKILL_AUDIENCE.items()):
            spec, _ = _safe_skill_spec(sid)
            found.setdefault(sid, (spec or {}).get('plain', f'skill ({aud})'))

    if router is not None:
        for attr in ('list_primitives', 'list_skills'):
            fn = getattr(router, attr, None)
            if callable(fn):
                try:
                    for item in fn() or ():
                        if isinstance(item, str):
                            found.setdefault(item, 'router primitive')
                        elif isinstance(item, dict) and item.get('id'):
                            found.setdefault(str(item['id']), str(item.get('plain') or 'router primitive'))
                except Exception:
                    pass
        for attr in ('primitives', 'skills'):
            bag = getattr(router, attr, None)
            if isinstance(bag, dict):
                for k, v in bag.items():
                    desc = v.get('plain', 'router primitive') if isinstance(v, dict) else 'router primitive'
                    found.setdefault(str(k), str(desc))

    for sid, spec in sorted(composer.LOCAL_NOTIFICATION_SKILLS.items()):
        found.setdefault(sid, spec.get('plain', 'local notification'))

    return [(k, found[k]) for k in sorted(found)]


def _analyze_cursor_context(text: str, cursor: int) -> dict[str, Any]:
    before = text[:cursor]
    lines = before.splitlines() if before else ['']
    if before.endswith('\n'):
        lines.append('')
    cur_line = lines[-1]
    indent = len(cur_line) - len(cur_line.lstrip(' '))
    stripped = cur_line.strip()

    section = 'root'
    active_device_ref: str | None = None
    active_primitive_ref: str | None = None
    in_params = False

    for line in lines[:-1]:
        s = line.strip()
        if not s or s.startswith('#'):
            continue
        li = len(line) - len(line.lstrip(' '))
        if li == 0 and ':' in s:
            sec_key = s.split(':', 1)[0].strip()
            if sec_key in ('metadata', 'starters', 'triggers', 'starter', 'conditions', 'condition', 'actions', 'action'):
                section = sec_key
                active_device_ref = None
                active_primitive_ref = None
                in_params = False
            continue
        if s.startswith('- '):
            active_device_ref = None
            active_primitive_ref = None
            in_params = False
            s = s[2:].strip()
        if ':' in s:
            k, v = s.split(':', 1)
            k = k.strip()
            v = v.strip().strip('"\'')
            if k in ('device', 'device_key', 'target', 'entity_id') and v:
                active_device_ref = v
            elif k in ('primitive_id', 'action', 'skill_id') and v:
                active_primitive_ref = v
            elif k == 'params' and not v:
                in_params = True
            elif li <= 4 and k != 'params':
                in_params = False

    if indent == 0:
        section = 'root'

    body = stripped[2:].lstrip() if stripped.startswith('- ') else stripped
    if ':' in body:
        key_part, val_part = body.split(':', 1)
        return {
            'section': section,
            'mode': 'value',
            'key': key_part.strip(),
            'prefix': val_part.strip().strip('"\''),
            'indent': indent,
            'in_params': in_params,
            'active_device_ref': active_device_ref,
            'active_primitive_ref': active_primitive_ref,
        }

    return {
        'section': section,
        'mode': 'key',
        'key': '',
        'prefix': body,
        'indent': indent,
        'in_params': in_params,
        'active_device_ref': active_device_ref,
        'active_primitive_ref': active_primitive_ref,
    }


def _filter_suggestions(items: list[dict[str, Any]], prefix: str) -> list[dict[str, Any]]:
    pref = (prefix or '').strip().lower()
    out: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for item in items:
        key = (item['kind'], item['insert_text'])
        if key in seen:
            continue
        label_l = item['label'].lower()
        insert_l = item['insert_text'].lower()
        if not pref or label_l.startswith(pref) or insert_l.startswith(pref) or pref in label_l:
            seen.add(key)
            out.append(item)
    return out


def autocomplete_script(
    text: str,
    cursor: int | None = None,
    *,
    devices: Any = None,
    router: Any = None,
) -> list[dict[str, Any]]:
    """Return cursor-aware YAML completion items for the Script Editor."""
    src = text if isinstance(text, str) else ''
    pos = len(src) if cursor is None else max(0, min(len(src), int(cursor)))
    ctx = _analyze_cursor_context(src, pos)
    section = ctx['section']
    mode = ctx['mode']
    key = ctx['key']
    prefix = ctx['prefix']
    records = _normalize_devices(devices)

    suggestions: list[dict[str, Any]] = []

    if section == 'root' and mode == 'key':
        for sec, desc in (
            ('metadata', 'Automation name, scope, owner, timezone, coordinates'),
            ('starters', 'List of triggers that start the automation'),
            ('conditions', 'Optional guards that must hold when triggered'),
            ('actions', 'Sequential device, delay, notify, or broadcast steps'),
        ):
            suggestions.append({
                'label': sec,
                'insert_text': f'{sec}:',
                'kind': 'section',
                'detail': desc,
            })
        return _filter_suggestions(suggestions, prefix)

    if mode == 'value':
        if key in ('device', 'devices', 'target', 'entity_id'):
            for rec in records:
                suggestions.append({
                    'label': rec['display_label'],
                    'insert_text': rec['display_label'],
                    'kind': 'device',
                    'detail': f'key={rec["device_key"]}',
                })
            if section in ('actions', 'action'):
                suggestions.append({
                    'label': 'fabric',
                    'insert_text': 'fabric',
                    'kind': 'device',
                    'detail': 'Untargeted fabric / household broadcast target',
                })
        elif key == 'device_key':
            for rec in records:
                suggestions.append({
                    'label': rec['device_key'],
                    'insert_text': rec['device_key'],
                    'kind': 'device',
                    'detail': rec['display_label'],
                })
        elif key == 'scope':
            for val in _VALID_SCOPES:
                suggestions.append({'label': val, 'insert_text': val, 'kind': 'value', 'detail': 'Automation scope'})
        elif key in ('timezone', 'timezone_name'):
            for tz in _COMMON_TIMEZONES:
                suggestions.append({'label': tz, 'insert_text': tz, 'kind': 'value', 'detail': 'IANA timezone'})
        elif key in ('paused', 'favorite'):
            for val in ('false', 'true'):
                suggestions.append({'label': val, 'insert_text': val, 'kind': 'value', 'detail': 'Boolean'})
        elif key == 'priority':
            for val in ('low', 'normal', 'high'):
                suggestions.append({'label': val, 'insert_text': val, 'kind': 'value', 'detail': 'Notification priority'})
        elif key == 'on_fail':
            for val in composer.FAILURE_STRATEGIES:
                suggestions.append({'label': val, 'insert_text': val, 'kind': 'value', 'detail': 'Step failure strategy'})
        elif key == 'type':
            if section in ('starters', 'triggers', 'starter'):
                for st in _STARTER_TYPES:
                    suggestions.append({'label': st, 'insert_text': st, 'kind': 'trigger', 'detail': 'Starter type'})
            elif section in ('conditions', 'condition'):
                for ct in _CONDITION_TYPES:
                    suggestions.append({'label': ct, 'insert_text': ct, 'kind': 'condition', 'detail': 'Condition type'})
            elif section in ('actions', 'action'):
                for at in _ACTION_TYPES:
                    suggestions.append({'label': at, 'insert_text': at, 'kind': 'action', 'detail': 'Action type'})
        elif key in ('primitive_id', 'action', 'skill_id'):
            active_dev = None
            if ctx['active_device_ref'] and devices is not None:
                res = resolve_device_label(ctx['active_device_ref'], devices)
                if res['resolved']:
                    active_dev = res['device']
            for pid, desc in _collect_primitives(devices, router, active_device=active_dev):
                suggestions.append({
                    'label': pid,
                    'insert_text': pid,
                    'kind': 'primitive',
                    'detail': desc,
                })
        elif key == 'state' and section in ('conditions', 'condition'):
            for val in ('home', 'away', 'on', 'off'):
                suggestions.append({'label': val, 'insert_text': val, 'kind': 'value', 'detail': 'State value'})
        return _filter_suggestions(suggestions, prefix)

    # Key completion inside a section
    if section == 'metadata':
        for k, desc in (
            ('name', 'Human-readable automation name'),
            ('description', 'Short description of the automation'),
            ('scope', '"household" or "personal"'),
            ('owner', 'Owner identifier'),
            ('timezone', 'IANA timezone name (default UTC)'),
            ('paused', 'Start paused (true/false)'),
            ('favorite', 'Pin as favorite (true/false)'),
            ('latitude', 'Latitude for sunrise/sunset (-90..90)'),
            ('longitude', 'Longitude for sunrise/sunset (-180..180)'),
            ('automation_id', 'Stable automation identifier'),
        ):
            suggestions.append({'label': k, 'insert_text': f'{k}: ', 'kind': 'key', 'detail': desc})
    elif section in ('starters', 'triggers', 'starter'):
        for k, desc in (
            ('type', 'time, cron, sunrise, sunset, state, numeric, event, multi_click'),
            ('at', 'Wall-clock time HH:MM[:SS]'),
            ('cron', '5-field cron expression'),
            ('offset_minutes', 'Minutes offset from sunrise/sunset'),
            ('days', 'List of weekdays (mon..sun)'),
            ('device', 'Device label ("Device name - Room name")'),
            ('device_key', 'Exact device key'),
            ('to_state', 'Target state value'),
            ('from_state', 'Previous state value'),
            ('above', 'Numeric upper threshold'),
            ('below', 'Numeric lower threshold'),
            ('attribute', 'Device numeric/state attribute'),
            ('for_seconds', 'Sustain duration in seconds'),
            ('event_type', 'Device event name'),
            ('count', 'Click count for multi_click'),
            ('match', 'Event payload subset filter'),
        ):
            suggestions.append({'label': k, 'insert_text': f'{k}: ', 'kind': 'key', 'detail': desc})
    elif section in ('conditions', 'condition'):
        for k, desc in (
            ('type', 'all, any, not, time_window, state, presence, sunrise, sunset'),
            ('conditions', 'Nested list of conditions (all/any/not)'),
            ('condition', 'Single nested condition (not)'),
            ('after', 'Window start HH:MM[:SS] or sunrise/sunset'),
            ('before', 'Window end HH:MM[:SS] or sunrise/sunset'),
            ('days', 'Allowed weekdays'),
            ('device', 'Device label ("Device name - Room name")'),
            ('device_key', 'Exact device key'),
            ('equals', 'Expected exact state value'),
            ('not_equals', 'Disallowed state value'),
            ('above', 'Minimum numeric value'),
            ('below', 'Maximum numeric value'),
            ('state', 'Presence or state value'),
        ):
            suggestions.append({'label': k, 'insert_text': f'{k}: ', 'kind': 'key', 'detail': desc})
    elif section in ('actions', 'action'):
        if ctx['in_params'] and ctx['active_primitive_ref']:
            active_dev = None
            if ctx['active_device_ref'] and devices is not None:
                res = resolve_device_label(ctx['active_device_ref'], devices)
                if res['resolved']:
                    active_dev = res['device']
            schema = _lookup_schema(ctx['active_primitive_ref'], active_dev, router)
            if isinstance(schema, dict):
                for pname, pspec in sorted((schema.get('properties') or {}).items()):
                    ptype = pspec.get('type', 'any') if isinstance(pspec, dict) else 'any'
                    suggestions.append({
                        'label': pname,
                        'insert_text': f'{pname}: ',
                        'kind': 'key',
                        'detail': f'param ({ptype})',
                    })
        if not suggestions:
            for k, desc in (
                ('type', 'action, delay, notify, broadcast, timer'),
                ('device', 'Device label ("Device name - Room name")'),
                ('device_key', 'Exact device key'),
                ('primitive_id', 'Primitive or skill identifier'),
                ('action', 'Action or skill name'),
                ('params', 'Action parameter mapping'),
                ('delay_seconds', 'Delay duration in seconds'),
                ('message', 'Notification or broadcast message'),
                ('title', 'Optional notification title'),
                ('priority', 'low, normal, or high'),
                ('room', 'Optional room for broadcast'),
                ('on_fail', 'fail or continue'),
            ):
                suggestions.append({'label': k, 'insert_text': f'{k}: ', 'kind': 'key', 'detail': desc})

    return _filter_suggestions(suggestions, prefix)
