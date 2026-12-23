"""Comprehensive pytest suite for Google Home-inspired upgrades and security invariants.

Covers:
1. src/runtime/nl_plan.py        (schemas, PlanError, feedback persistence)
2. src/runtime/skill_packs.py    (suggest ranking, extended triggers/conditions, index integrity)
3. src/runtime/watchers.py       (read-only AutomationEngine bridge)
4. src/runtime/composer.py       (ComposerError, revise_composed, compose_automation safety)
5. src/runtime/automations.py    (drafts, non-blocking sleep, DST/NOAA solar, active guard, RBAC, undo, notify)
6. src/runtime/script_editor.py  (device labels, parse/dump, validate/drift, autocomplete)
7. src/substrate/workflow.py &
   src/runtime/workflows.py      (principal propagation, personal RBAC, bounded interruptible delay)
8. src/runtime/api_v2.py &
   src/ui/views/workflows_view.js (v2 endpoint contracts & static XSS/mutation audit)
"""
from __future__ import annotations

import dataclasses
import datetime as dt
import hashlib
import hmac
import inspect
import json
import re
import threading
import time
import unittest
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

try:
    import pytest
except ImportError as _exc:
    raise unittest.SkipTest(
        "pytest is required to run tests/runtime/test_google_home_upgrades.py"
    ) from _exc

from src.runtime import api_v2
from src.runtime import automations
from src.runtime import composer
from src.runtime import nl_plan
from src.runtime import routing
from src.runtime import script_editor
from src.runtime import skill_library
from src.runtime import skill_packs
from src.runtime import watchers
from src.runtime import workflows as runtime_workflows
from src.substrate import kernel as substrate_kernel
from src.substrate import workflow as substrate_workflow

REPO_ROOT = Path(__file__).resolve().parents[2]


def load_tests(
    loader: unittest.TestLoader,
    standard_tests: unittest.TestSuite,
    pattern: str | None,
) -> unittest.TestSuite:
    """Unittest discovery hook so targeted unittest runs skip cleanly instead of returning exit code 5."""

    class _PytestSuiteNotice(unittest.TestCase):
        @unittest.skip(
            "Run via pytest: python -m pytest tests/runtime/test_google_home_upgrades.py"
        )
        def test_run_via_pytest(self) -> None:
            pass

    suite = loader.suiteClass()
    suite.addTests(loader.loadTestsFromTestCase(_PytestSuiteNotice))
    return suite


# ---------------------------------------------------------------------------
# Shared test helpers
# ---------------------------------------------------------------------------


def _canonical_json(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(',', ':'), ensure_ascii=False)


def _contains_token(obj: Any, token: str) -> bool:
    """Recursively check whether a token string appears anywhere in a nested object."""
    if isinstance(obj, str):
        return token in obj
    if isinstance(obj, dict):
        return any(_contains_token(k, token) or _contains_token(v, token) for k, v in obj.items())
    if isinstance(obj, (list, tuple, set)):
        return any(_contains_token(v, token) for v in obj)
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        return _contains_token(dataclasses.asdict(obj), token)
    if hasattr(obj, '__dict__'):
        return _contains_token(vars(obj), token)
    return False


def _pick_param_name(fn: Any, candidates: tuple[str, ...]) -> str | None:
    try:
        sig = inspect.signature(fn)
    except (TypeError, ValueError):
        return None
    for name in candidates:
        if name in sig.parameters:
            return name
    for p in sig.parameters.values():
        if p.kind == inspect.Parameter.VAR_KEYWORD:
            return candidates[0]
    return None


def _filter_kwargs(fn: Any, kwargs: dict[str, Any]) -> dict[str, Any]:
    try:
        sig = inspect.signature(fn)
    except (TypeError, ValueError):
        return dict(kwargs)
    if any(p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()):
        return dict(kwargs)
    return {k: v for k, v in kwargs.items() if k in sig.parameters}


def _sample_skill_and_params() -> tuple[str, dict[str, Any], dict[str, Any]]:
    """Return a real targeted skill from routing.SKILLS with valid primary & alternate params."""
    skills = routing.SKILLS
    if 'tv_volume_step' in skills:
        return 'tv_volume_step', {'direction': 'down'}, {'direction': 'up'}
    for sid, meta in sorted(skills.items()):
        if not meta.get('targeted', True):
            continue
        props = (meta.get('input') or {}).get('properties') or {}
        if not props:
            return sid, {}, {}
        first_k, first_spec = next(iter(props.items()))
        if isinstance(first_spec, dict) and first_spec.get('enum'):
            vals = list(first_spec['enum'])
            p1 = {first_k: vals[0]}
            p2 = {first_k: vals[min(1, len(vals) - 1)]}
            return sid, p1, p2
    sid = next(iter(skills))
    return sid, {}, {}


def _sample_devices() -> list[dict[str, Any]]:
    return [
        {
            'key': 'dev-tv-living',
            'label': 'Living Room TV',
            'name': 'Living Room TV',
            'room': 'Living Room',
            'category': 'tv',
            'handles': [{'transport': 'mock', 'id': 'tv-1'}],
            'capabilities': ['volume', 'power', 'media', 'tv_volume_step'],
            'traits': ['Volume', 'OnOff', 'MediaState'],
            'firmware': '2.1.0',
            'online': True,
        },
        {
            'key': 'dev-light-living',
            'label': 'Ceiling Lamp',
            'name': 'Ceiling Lamp',
            'room': 'Living Room',
            'category': 'light',
            'handles': [{'transport': 'mock', 'id': 'light-1'}],
            'capabilities': ['power', 'brightness', 'ha_set'],
            'traits': ['OnOff', 'Brightness'],
            'firmware': '1.4.0',
            'online': True,
        },
        {
            'key': 'dev-light-bedroom',
            'label': 'Ceiling Lamp',
            'name': 'Ceiling Lamp',
            'room': 'Bedroom',
            'category': 'light',
            'handles': [{'transport': 'mock', 'id': 'light-2'}],
            'capabilities': ['power', 'brightness', 'ha_set'],
            'traits': ['OnOff', 'Brightness'],
            'firmware': '1.4.0',
            'online': True,
        },
        {
            'key': 'dev-speaker-kitchen',
            'label': 'Kitchen Speaker',
            'name': 'Kitchen Speaker',
            'room': 'Kitchen',
            'category': 'media_player',
            'handles': [{'transport': 'mock', 'id': 'spk-1'}],
            'capabilities': ['volume', 'media'],
            'traits': ['Volume'],
            'firmware': '3.0.0',
            'online': True,
        },
    ]


class _MockRouter:
    """Deterministic router compatible with routing.Router and composer.compose."""

    def __init__(self, devices: list[dict[str, Any]] | None = None):
        self._devices = list(devices or _sample_devices())
        self.calls: list[dict[str, Any]] = []

    def _find_device(self, target: str, devices: list[dict[str, Any]] | None = None) -> dict[str, Any] | None:
        pool = devices if devices is not None else self._devices
        for d in pool:
            if d.get('key') == target or (d.get('label') or '').lower() == str(target).lower():
                return d
        return None

    def route(self, skill_id: str, target: str = 'fabric', params: dict[str, Any] | None = None,
              devices: list[dict[str, Any]] | None = None, **kwargs: Any) -> dict[str, Any]:
        self.calls.append({'skill_id': skill_id, 'target': target, 'params': dict(params or {})})
        if skill_id not in routing.SKILLS:
            return {'ok': False, 'status': 'unsupported', 'error': f'unknown skill {skill_id}', 'skill_id': skill_id}
        meta = routing.SKILLS[skill_id]
        dev = None
        if meta.get('targeted', True):
            dev = self._find_device(target, devices)
            if dev is None:
                return {'ok': False, 'status': 'missing_device', 'error': f'device {target} not found',
                        'skill_id': skill_id, 'target': target}
        return {
            'ok': True,
            'status': 'routed',
            'routable': True,
            'skill_id': skill_id,
            'target': dev['label'] if dev else 'fabric',
            'device_key': dev['key'] if dev else 'fabric',
            'primitive': skill_id,
            'transport': 'mock',
            'params': dict(params or {}),
            'reversibility': meta.get('reversibility', 'reversible'),
            'consent': meta.get('consent', 'explicit'),
        }

    def resolve(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        return self.route(*args, **kwargs)

    def skill_routes(self, skill_id: str, device_key: str | None = None) -> dict[str, Any]:
        target = device_key or 'fabric'
        dev = self._find_device(target)
        if routing.SKILLS.get(skill_id, {}).get('targeted', True) and dev is None:
            return {'selected_route_id': None, 'routes': [{'route_id': 'r0', 'state': 'BLOCKED', 'reason': 'missing_device'}]}
        dk = dev['key'] if dev else 'fabric'
        return {
            'selected_route_id': 'r1',
            'routes': [{
                'route_id': 'r1',
                'state': 'READY',
                'hops': [{'transport': 'mock', 'primitive_id': skill_id}],
                'operation_id': f'op-{skill_id}-{dk}',
                'evidence': 'mock_ready',
            }],
            'selection': {'rule': 'mock_router'},
        }

    def arm(self, payload: dict[str, Any], actor: str = 'owner', invocation_id: str = '', **kwargs: Any) -> dict[str, Any]:
        return {'lease_id': 'lease-1', 'graph_revision': 1}

    def invoke(self, payload: dict[str, Any], actor: str = 'owner', **kwargs: Any) -> dict[str, Any]:
        return {'status': 'VERIFIED', 'ok': True, 'actor': actor, 'payload': payload}

    def can_route(self, skill_id: str, target: str = 'fabric', params: dict[str, Any] | None = None,
                  devices: list[dict[str, Any]] | None = None) -> bool:
        return bool(self.route(skill_id, target, params, devices).get('ok'))


def _make_router(devices: list[dict[str, Any]] | None = None) -> Any:
    """Build a real routing.Router if it accepts simple construction, else _MockRouter."""
    devs = list(devices or _sample_devices())
    router_cls = getattr(routing, 'Router', None)
    if router_cls is not None:
        try:
            sig = inspect.signature(router_cls.__init__)
            req = [
                p for name, p in sig.parameters.items()
                if name != 'self'
                and p.default is inspect.Parameter.empty
                and p.kind not in (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD)
            ]
            if not req:
                real = router_cls()
                # Check if real router can route our sample device; if not (no live handles/drivers), use _MockRouter
                sid, p1, _ = _sample_skill_and_params()
                if hasattr(real, 'route'):
                    try:
                        res = real.route(sid, devs[0]['label'], p1, devs)
                        if isinstance(res, dict) and (res.get('ok') or res.get('status') in ('ok', 'routed', 'ready')):
                            return real
                    except Exception:
                        pass
        except Exception:
            pass
    return _MockRouter(devs)


def _sample_skill_pack_step() -> tuple[str, dict[str, Any]]:
    """Borrow a guaranteed-valid (category, step_action) pair from shipped packs, with safe fallback."""
    for pack in skill_packs.available():
        for skill in pack.get('skills', []):
            for st in skill.get('steps', []):
                for cat, how in (st.get('by_category') or {}).items():
                    if how.get('primitive') in skill_library.ALLOWED_PRIMITIVES:
                        return cat, json.loads(json.dumps(how))
    return 'light', {'primitive': 'ha_set', 'params': {'action': 'set_brightness', 'value': 20}}


def _make_automation_engine(tmp_path: Path, **extra: Any) -> Any:
    """Instantiate AutomationEngine using tmp_path for state storage."""
    cls = automations.AutomationEngine
    kwargs: dict[str, Any] = {}
    path_param = _pick_param_name(cls.__init__, ('store_path', 'state_path', 'path', 'storage_path', 'db_path'))
    if path_param:
        kwargs[path_param] = tmp_path / 'automations.json'
    kwargs.update(extra)
    return cls(**_filter_kwargs(cls.__init__, kwargs))


def _make_automation_obj(
    aid: str = 'auto-1',
    name: str = 'Evening Lights',
    *,
    scope: str = 'household',
    owner: str = 'owner',
    enabled: bool = False,
    paused: bool = False,
    favorite: bool = False,
    consent_granted: bool = False,
    draft_errors: list[str] | None = None,
    timezone_name: str = 'UTC',
    latitude: float | None = 48.8566,
    longitude: float | None = 2.3522,
    source: str = 'manual',
    script_source: str = '',
    triggers: list[dict[str, Any]] | None = None,
    conditions: list[dict[str, Any]] | None = None,
    actions: list[dict[str, Any]] | None = None,
) -> Any:
    """Construct an Automation instance adapting cleanly to field names."""
    cls = automations.Automation
    sig = inspect.signature(cls)
    params = sig.parameters
    trig_list = triggers if triggers is not None else [{'type': 'state_change', 'entity_id': 'living:motion', 'to': True}]
    act_list = actions if actions is not None else [{'action': 'notify', 'message': 'Motion detected'}]
    raw: dict[str, Any] = {
        'id': aid,
        'automation_id': aid,
        'name': name,
        'description': 'Test automation',
        'triggers': trig_list,
        'trigger': trig_list[0] if trig_list else {'kind': 'manual'},
        'conditions': conditions if conditions is not None else [],
        'actions': act_list,
        'steps': act_list,
        'enabled': enabled,
        'scope': scope,
        'owner': owner,
        'paused': paused,
        'favorite': favorite,
        'consent_granted': consent_granted,
        'draft_errors': list(draft_errors or []),
        'timezone_name': timezone_name,
        'latitude': latitude,
        'longitude': longitude,
        'source': source,
        'script_source': script_source,
    }
    filtered = {k: v for k, v in raw.items() if k in params}
    return cls(**filtered)


def _shutdown_engine(engine: Any) -> None:
    for meth in ('stop', 'shutdown', 'close'):
        fn = getattr(engine, meth, None)
        if callable(fn):
            try:
                fn()
            except Exception:
                pass


# ===========================================================================
# 1. src/runtime/nl_plan.py
# ===========================================================================


def test_nl_plan_schemas_enforce_steps_and_outcome_envelope():
    assert nl_plan.PLAN_JSON_SCHEMA['type'] == 'object'
    assert 'steps' in nl_plan.PLAN_JSON_SCHEMA['required']
    steps_schema = nl_plan.PLAN_JSON_SCHEMA['properties']['steps']
    assert steps_schema['minItems'] == 1
    assert steps_schema['maxItems'] == nl_plan.MAX_STEPS
    assert set(steps_schema['items']['required']) == {'skill_id', 'target', 'params'}

    assert nl_plan.PLAN_RESPONSE_SCHEMA['type'] == 'object'
    assert nl_plan.PLAN_RESPONSE_SCHEMA['required'] == ['outcome']
    props = nl_plan.PLAN_RESPONSE_SCHEMA['properties']
    for key in ('outcome', 'steps', 'reason', 'code', 'clarifying_question'):
        assert key in props


def test_plan_error_structured_fields_and_to_dict():
    err = nl_plan.PlanError(
        'ambiguous lamp target',
        code='ambiguous_target',
        kind='clarification',
        detail={'target': 'Ceiling Lamp', 'matches': 2},
        alternatives=['Ceiling Lamp (Living Room)', 'Ceiling Lamp (Bedroom)'],
        remediation='Pick a specific room.',
    )
    assert isinstance(err, ValueError)
    assert err.code == 'ambiguous_target'
    assert err.kind == 'clarification'
    assert err.detail == {'target': 'Ceiling Lamp', 'matches': 2}
    assert err.alternatives == ['Ceiling Lamp (Living Room)', 'Ceiling Lamp (Bedroom)']
    assert err.remediation == 'Pick a specific room.'

    d = err.to_dict()
    assert d == {
        'message': 'ambiguous lamp target',
        'code': 'ambiguous_target',
        'kind': 'clarification',
        'detail': {'target': 'Ceiling Lamp', 'matches': 2},
        'alternatives': ['Ceiling Lamp (Living Room)', 'Ceiling Lamp (Bedroom)'],
        'remediation': 'Pick a specific room.',
    }
    # Mutating returned dict/lists must not corrupt the exception instance
    d['detail']['matches'] = 99
    d['alternatives'].append('Hall')
    assert err.detail['matches'] == 2
    assert len(err.alternatives) == 2


def test_plan_from_reply_structured_errors_for_refusal_clarification_and_targets():
    devices = _sample_devices()

    with pytest.raises(nl_plan.PlanError) as exc_ref:
        nl_plan.plan_from_reply(
            json.dumps({'outcome': 'refusal', 'reason': 'Cannot bypass owner approval for lock'}),
            devices,
        )
    assert exc_ref.value.kind == 'refusal'
    assert exc_ref.value.code == 'permission_denied'
    assert exc_ref.value.remediation
    assert exc_ref.value.to_dict()['code'] == 'permission_denied'

    with pytest.raises(nl_plan.PlanError) as exc_clar:
        nl_plan.plan_from_reply(
            json.dumps({'outcome': 'clarification', 'clarifying_question': 'Which Ceiling Lamp?'}),
            devices,
        )
    assert exc_clar.value.kind == 'clarification'
    assert exc_clar.value.code == 'ambiguous_target'

    # Ambiguous live target raises PlanError with alternatives
    with pytest.raises(nl_plan.PlanError) as exc_amb:
        nl_plan.resolve_target('Ceiling Lamp', devices)
    assert exc_amb.value.code == 'ambiguous_target'
    assert exc_amb.value.kind == 'clarification'
    assert len(exc_amb.value.alternatives or []) == 2

    # Missing target raises PlanError with live alternatives
    with pytest.raises(nl_plan.PlanError) as exc_miss:
        nl_plan.resolve_target('Nonexistent Oven', devices)
    assert exc_miss.value.code == 'missing_device'
    assert exc_miss.value.alternatives


def test_record_and_list_plan_feedback_roundtrip_filtering_and_validation(tmp_path: Path):
    fb_path = tmp_path / 'feedback' / 'plan_feedback.jsonl'

    e1 = nl_plan.record_plan_feedback(
        'plan-001',
        'up',
        comment='  worked on first try  ',
        reason_code='accurate',
        path=fb_path,
    )
    e2 = nl_plan.record_plan_feedback(
        'plan-002',
        'down',
        comment='picked wrong lamp',
        reason_code='ambiguous_target',
        path=fb_path,
    )
    assert fb_path.exists()
    assert e1['plan_id'] == 'plan-001'
    assert e1['rating'] == 'up'
    assert e1['comment'] == 'worked on first try'
    assert e1['reason_code'] == 'accurate'
    assert isinstance(e1['recorded_at'], float)
    assert e2['rating'] == 'down'

    all_entries = nl_plan.list_plan_feedback(limit=50, path=fb_path)
    assert [e['plan_id'] for e in all_entries] == ['plan-001', 'plan-002']

    only_down = nl_plan.list_plan_feedback(path=fb_path, rating='down', limit=10)
    assert len(only_down) == 1 and only_down[0]['plan_id'] == 'plan-002'

    only_p1 = nl_plan.list_plan_feedback(path=fb_path, plan_id='plan-001', limit=10)
    assert len(only_p1) == 1 and only_p1[0]['rating'] == 'up'

    assert nl_plan.list_plan_feedback(path=fb_path, limit=1)[0]['plan_id'] == 'plan-002'
    assert nl_plan.list_plan_feedback(path=fb_path, limit=0) == []

    # Invalid rating & invalid plan_id must raise PlanError
    with pytest.raises(nl_plan.PlanError) as bad_rating:
        nl_plan.record_plan_feedback('plan-003', 'meh', path=fb_path)
    assert bad_rating.value.code == 'invalid_schema'

    with pytest.raises(nl_plan.PlanError) as bad_id:
        nl_plan.record_plan_feedback('   ', 'up', path=fb_path)
    assert bad_id.value.code == 'invalid_schema'


# ===========================================================================
# 2. src/runtime/skill_packs.py
# ===========================================================================


def test_skill_packs_shipped_index_and_check_file_clean():
    pack_dir = skill_packs.PACK_DIR
    index_file = pack_dir / 'INDEX.json'
    assert index_file.exists(), 'shipped packs INDEX.json must exist'

    pinned = json.loads(index_file.read_text(encoding='utf-8'))
    rebuilt = skill_packs.build_index(pack_dir)
    assert rebuilt['format'] == 'openbridge-skillpack-index/1'
    assert rebuilt['packs'] == pinned['packs']

    loaded = skill_packs.available(pack_dir)
    assert len(loaded) == len(pinned['packs'])
    for entry in pinned['packs']:
        info = skill_packs.check_file(pack_dir / entry['file'])
        assert info['id'] == entry['id']
        assert info['sha256'] == entry['sha256']


def test_skill_packs_suggest_ranks_ready_needs_choice_partial(tmp_path: Path):
    cat, action = _sample_skill_pack_step()
    pack_dir = tmp_path / 'packs'
    pack_dir.mkdir()

    def _write_pack(pid: str, roles: dict[str, Any], target_role: str) -> None:
        doc = {
            'format': skill_packs.FORMAT,
            'id': pid,
            'version': '1.0.0',
            'title': {'en': f'Pack {pid}', 'fr': f'Pack {pid}'},
            'description': {'en': f'Desc {pid}'},
            'publisher': {'name': 'OpenBridge', 'kind': 'openbridge'},
            'roles': roles,
            'skills': [
                {
                    'name': {'en': f'Skill {pid}'},
                    'description': {'en': 'Run action'},
                    'trigger': {'kind': 'sunrise', 'offset_min': -15},
                    'conditions': [{'kind': 'presence', 'mode': 'home'}],
                    'steps': [
                        {
                            'device': f'@{target_role}',
                            'by_category': {cat: action},
                        }
                    ],
                }
            ],
        }
        (pack_dir / f'{pid}.json').write_text(json.dumps(doc), encoding='utf-8')

    # Ready: single role matched by 1 device
    _write_pack('z-ready', {'main': {'categories': [cat], 'label': {'en': 'Main'}}}, 'main')
    # Needs choice: role matched by 2 devices
    _write_pack('a-choice', {'tv': {'categories': ['tv'], 'label': {'en': 'TV'}},
                             'main': {'categories': [cat], 'label': {'en': 'Main'}}}, 'main')
    # Partial: role with 0 matching devices
    _write_pack('m-partial', {'main': {'categories': [cat], 'label': {'en': 'Main'}},
                              'vac': {'categories': ['vacuum'], 'label': {'en': 'Vacuum'}}}, 'main')

    index = skill_packs.build_index(pack_dir)
    (pack_dir / 'INDEX.json').write_text(json.dumps(index), encoding='utf-8')

    devices = {
        'd-main': {'category': cat, 'label': 'Primary Device'},
        'd-tv-1': {'category': 'tv', 'label': 'Living TV'},
        'd-tv-2': {'category': 'tv', 'label': 'Bedroom TV'},
    }

    suggestions = skill_packs.suggest(devices, pack_dir=pack_dir, lang='en')
    assert [s['id'] for s in suggestions] == ['z-ready', 'a-choice', 'm-partial']
    assert [s['status'] for s in suggestions] == ['ready', 'needs_choice', 'partial']
    assert suggestions[0]['mapping'] == {'main': 'd-main'}
    assert suggestions[0]['missing_roles'] == []
    assert suggestions[0]['ambiguous_roles'] == {}
    assert suggestions[1]['ambiguous_roles'] == {'tv': ['d-tv-1', 'd-tv-2']}
    assert suggestions[2]['missing_roles'] == ['vac']
    assert suggestions[0]['rule']['trigger']['kind'] == 'sunrise'
    assert suggestions[0]['rule']['conditions'] == [{'kind': 'presence', 'mode': 'home'}]


@pytest.mark.parametrize(
    'trigger',
    [
        {'kind': 'schedule', 'cron': '0 7 * * 1-5'},
        {'kind': 'time', 'at': '07:30', 'days': [0, 1, 2, 3, 4]},
        {'kind': 'time_window', 'start': '18:00', 'end': '23:00'},
        {'kind': 'sunrise', 'offset_min': 10},
        {'kind': 'sunset', 'offset_min': -20},
    ],
)
def test_skill_packs_validate_and_resolve_extended_triggers_and_conditions(trigger: dict[str, Any]):
    cat, action = _sample_skill_pack_step()
    conditions = [
        {'kind': 'state', 'device': '@lamp', 'state': 'off'},
        {'kind': 'time_window', 'start': '06:00', 'end': '22:00'},
        {'kind': 'presence', 'mode': 'home'},
        {
            'kind': 'all',
            'conditions': [
                {'kind': 'any', 'conditions': [{'kind': 'presence', 'mode': 'home'}]},
            ],
        },
    ]
    pack = {
        'format': skill_packs.FORMAT,
        'id': 'solar-pack',
        'version': '1.0.0',
        'title': {'en': 'Solar Pack'},
        'description': {'en': 'Extended trigger test'},
        'publisher': {'name': 'OpenBridge', 'kind': 'openbridge'},
        'roles': {'lamp': {'categories': [cat], 'label': {'en': 'Lamp'}}},
        'skills': [
            {
                'name': {'en': 'Trigger Test'},
                'description': {'en': 'Extended trigger'},
                'trigger': trigger,
                'conditions': conditions,
                'steps': [{'device': '@lamp', 'by_category': {cat: action}}],
            }
        ],
    }

    assert skill_packs.validate(pack) is pack
    devices = {'dev-1': {'category': cat, 'label': 'Desk Lamp'}}
    recipes = skill_packs.resolve(pack, devices, {'lamp': 'dev-1'})
    assert len(recipes) == 1
    assert recipes[0]['trigger'] == trigger
    assert recipes[0]['conditions'] == conditions
    assert recipes[0]['steps'][0]['device'] == 'dev-1'


def test_skill_packs_rejects_invalid_conditions_and_deep_nesting():
    cat, action = _sample_skill_pack_step()

    def _pack_with_conditions(conds: list[dict[str, Any]]) -> dict[str, Any]:
        return {
            'format': skill_packs.FORMAT,
            'id': 'bad-cond-pack',
            'version': '1.0.0',
            'title': {'en': 'Bad Cond'},
            'publisher': {'name': 'OpenBridge', 'kind': 'openbridge'},
            'roles': {'lamp': {'categories': [cat], 'label': {'en': 'Lamp'}}},
            'skills': [
                {
                    'name': {'en': 'Skill'},
                    'trigger': {'kind': 'sunset'},
                    'conditions': conds,
                    'steps': [{'device': '@lamp', 'by_category': {cat: action}}],
                }
            ],
        }

    with pytest.raises(skill_packs.PackError):
        skill_packs.validate(_pack_with_conditions([{'kind': 'shell_exec', 'cmd': 'rm -rf /'}]))

    with pytest.raises(skill_packs.PackError):
        skill_packs.validate(_pack_with_conditions([{'kind': 'state', 'device': '@unknown_role'}]))

    # Depth > 4 must be rejected
    nested: dict[str, Any] = {'kind': 'presence', 'mode': 'home'}
    for _ in range(6):
        nested = {'kind': 'all', 'conditions': [nested]}
    with pytest.raises(skill_packs.PackError):
        skill_packs.validate(_pack_with_conditions([nested]))


# ===========================================================================
# 3. src/runtime/watchers.py
# ===========================================================================


class _StubWatcherExecutor:
    def __init__(self, values: list[float]):
        self._values = list(values)
        self.executed: list[tuple[str, str, dict[str, Any]]] = []
        self.events: list[tuple[str, dict[str, Any]]] = []

    def execute(self, primitive: str, device_key: str, params: dict[str, Any]) -> dict[str, Any]:
        self.executed.append((primitive, device_key, dict(params)))
        val = self._values.pop(0) if self._values else 0.0
        return {
            'state': 'VERIFIED',
            'errors': [],
            'result': {'facts': [{'name': 'temp_c', 'value': val, 'unit': 'C', 'kind': 'metric'}]},
        }

    def emit(self, name: str, **payload: Any) -> None:
        self.events.append((name, payload))


def _make_deterministic_clock():
    calls = {'n': 0}

    def _clock() -> float:
        calls['n'] += 1
        # Call 1 sets end = 0 + lifetime_s; Call 2 immediately expires the background loop
        # so check_once() can be driven synchronously without race conditions.
        return 0.0 if calls['n'] == 1 else 100_000.0

    return _clock


def test_watchers_bind_automation_engine_forwards_edge_events_readonly():
    ex = _StubWatcherExecutor([20.0, 32.5, 35.0, 24.0])
    w = watchers.Watchers(ex, clock=_make_deterministic_clock())

    class _FakeEngine:
        def __init__(self):
            self.states: list[tuple[str, Any]] = []
            self.events: list[tuple[str, dict[str, Any]]] = []

        def emit_state(self, key: str, value: Any) -> None:
            self.states.append((key, value))

        def emit_event(self, event_name: str, payload: dict[str, Any]) -> None:
            self.events.append((event_name, payload))

    engine = _FakeEngine()
    cb_events: list[tuple[str, dict[str, Any]]] = []
    bridge = w.bind_automation_engine(engine, callback=lambda name, p: cb_events.append((name, p)))
    assert bridge is not None

    try:
        info = w.start('dev-sensor-1', 'temp_c', 'gt', 30.0, interval_s=30, lifetime_s=60)
        wid = info['watch_id']
        # Wait briefly for the immediately-expiring background loop to exit
        deadline = time.monotonic() + 1.0
        while w.watches[wid]['state'] == 'RUNNING' and time.monotonic() < deadline:
            time.sleep(0.005)

        # 1. Below threshold -> no trigger
        w.check_once(wid)
        assert engine.states == []
        assert engine.events == []

        # 2. Crosses above threshold -> emits triggered
        w.check_once(wid)
        assert engine.states == [(f'watch:{wid}:triggered', True)]
        assert len(engine.events) == 1
        assert engine.events[0][0] == 'watch_triggered'
        assert engine.events[0][1]['triggered'] is True
        assert engine.events[0][1]['value'] == 32.5
        assert len(cb_events) == 1 and cb_events[0][0] == 'watch_triggered'

        # 3. Remains above threshold -> edge-triggered, no duplicate forward
        w.check_once(wid)
        assert len(engine.states) == 1
        assert len(engine.events) == 1

        # 4. Drops below threshold -> emits cleared
        w.check_once(wid)
        assert engine.states[-1] == (f'watch:{wid}:triggered', False)
        assert engine.events[-1][0] == 'watch_cleared'
        assert engine.events[-1][1]['triggered'] is False
        assert cb_events[-1][0] == 'watch_cleared'

        # Read-only invariant: executor was ONLY ever called with read_facts
        assert all(prim == 'read_facts' for prim, _, _ in ex.executed)
        assert not hasattr(bridge, 'execute')
        assert not hasattr(bridge, 'set_enabled')
    finally:
        w.stop_all()


def test_watchers_bind_automation_engine_supports_kwargs_emit_event_and_isolates_errors():
    ex = _StubWatcherExecutor([45.0])
    w = watchers.Watchers(ex, clock=_make_deterministic_clock())

    received_kwargs: list[tuple[str, dict[str, Any]]] = []
    cb_calls: list[str] = []

    class _KwargsEngine:
        def emit_state(self, key: str, value: Any) -> None:
            raise RuntimeError('transient state sink error')

        def emit_event(self, event_name: str, **kwargs: Any) -> None:
            received_kwargs.append((event_name, kwargs))

    w.bind_automation_engine(_KwargsEngine(), callback=lambda name, _p: cb_calls.append(name))
    try:
        wid = w.start('dev-sensor-2', 'temp_c', 'ge', 40.0, interval_s=30, lifetime_s=60)['watch_id']
        deadline = time.monotonic() + 1.0
        while w.watches[wid]['state'] == 'RUNNING' and time.monotonic() < deadline:
            time.sleep(0.005)

        w.check_once(wid)
        assert len(received_kwargs) == 1
        assert received_kwargs[0][0] == 'watch_triggered'
        assert received_kwargs[0][1]['watch_id'] == wid
        assert cb_calls == ['watch_triggered']
    finally:
        w.stop_all()


def test_watchers_bind_validation_and_detach():
    w = watchers.Watchers(_StubWatcherExecutor([]))
    with pytest.raises(watchers.WatchError):
        w.bind_automation_engine(object())
    with pytest.raises(watchers.WatchError):
        w.bind_automation_engine(type('E', (), {'emit_state': lambda self, k, v: None})(), callback='not-callable')
    assert w.bind_automation_engine(None) is None


# ===========================================================================
# 4. src/runtime/composer.py
# ===========================================================================


def test_composer_error_fields_and_to_dict():
    err = composer.ComposerError(
        'step 2 unroutable',
        code='unroutable_step',
        kind='routing',
        composed={'steps': [{'id': 'step1'}]},
        remediation='Connect the target device.',
    )
    assert err.code == 'unroutable_step'
    assert err.kind == 'routing'
    assert err.composed == {'steps': [{'id': 'step1'}]}
    assert err.remediation == 'Connect the target device.'
    d = err.to_dict()
    assert isinstance(d, dict)
    assert d.get('code') == 'unroutable_step'
    assert d.get('kind') == 'routing'
    assert d.get('remediation') == 'Connect the target device.'


def _make_valid_proposal(devices: list[dict[str, Any]]) -> dict[str, Any]:
    sid, p1, p2 = _sample_skill_and_params()
    target = devices[0]['label'] if routing.SKILLS[sid].get('targeted', True) else 'fabric'
    return {
        'steps': [
            {'skill_id': sid, 'target': target, 'params': p1},
            {'skill_id': sid, 'target': target, 'params': p2},
        ]
    }


def _get_field(obj: Any, name: str, default: Any = None) -> Any:
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


def test_compose_automation_always_inactive_no_consent_and_no_atomic_rollback():
    devices = _sample_devices()
    router = _make_router(devices)
    proposal = _make_valid_proposal(devices)

    draft = composer.compose_automation(
        proposal,
        devices,
        router,
        triggers=[{'kind': 'time', 'at': '22:00'}],
        conditions=[{'kind': 'presence', 'mode': 'home'}],
        name='Bedtime Volume',
        description='Lower volume at night',
        scope='personal',
        owner='alice',
        timezone_name='Europe/Paris',
    )

    # Security invariant: NEVER auto-enabled and NEVER pre-consented
    auto = draft.get('automation', draft) if isinstance(draft, dict) and 'automation' in draft else draft
    assert _get_field(auto, 'enabled') is False
    assert _get_field(auto, 'consent_granted') is False
    if isinstance(draft, dict) and 'enabled' in draft:
        assert draft['enabled'] is False
    if isinstance(draft, dict) and 'consent_granted' in draft:
        assert draft['consent_granted'] is False

    # Must carry NO_ATOMIC_ROLLBACK disclaimer verbatim
    assert draft.get('rollback') == composer.NO_ATOMIC_ROLLBACK

    assert _get_field(auto, 'scope') == 'personal'
    assert _get_field(auto, 'owner') == 'alice'
    assert _get_field(auto, 'timezone_name') == 'Europe/Paris'


def test_compose_automation_reports_validation_refusal_in_draft_errors():
    devices = _sample_devices()
    router = _make_router(devices)
    bad_proposal = {
        'steps': [
            {'id': 'step1', 'skill_id': 'nonexistent_dangerous_skill', 'target': 'Ghost Device', 'params': {}}
        ]
    }

    draft = composer.compose_automation(
        bad_proposal,
        devices,
        router,
        name='Invalid Draft',
        scope='household',
        owner='owner',
    )
    auto = draft.get('automation', draft) if isinstance(draft, dict) and 'automation' in draft else draft
    assert _get_field(auto, 'enabled') is False
    assert _get_field(auto, 'consent_granted') is False
    assert draft.get('rollback') == composer.NO_ATOMIC_ROLLBACK

    errors = _get_field(auto, 'draft_errors')
    if not errors and isinstance(draft, dict):
        errors = draft.get('draft_errors')
    assert isinstance(errors, list) and len(errors) >= 1


def _try_revise(composed: Any, candidates: list[Any], devices: list[dict[str, Any]], router: Any) -> Any:
    """Invoke composer.revise_composed trying canonical edit payload shapes."""
    last_err: Exception | None = None
    for edits in candidates:
        try:
            return composer.revise_composed(composed, edits, devices, router)
        except (composer.ComposerError, ValueError, TypeError, KeyError) as exc:
            last_err = exc
    raise AssertionError(f'revise_composed failed for all candidate edit shapes; last error: {last_err}')


def _extract_steps(composed: Any) -> list[dict[str, Any]]:
    if isinstance(composed, dict):
        for k in ('steps', 'plan', 'actions'):
            val = composed.get(k)
            if isinstance(val, list):
                return val
            if isinstance(val, dict) and isinstance(val.get('steps'), list):
                return val['steps']
    steps = getattr(composed, 'steps', None)
    assert isinstance(steps, list)
    return steps


def test_revise_composed_reorder_edit_remove_and_revalidate():
    devices = _sample_devices()
    router = _make_router(devices)
    sid, p1, p2 = _sample_skill_and_params()
    proposal = composer.proposal_from_doc(_make_valid_proposal(devices))

    composed = composer.compose(proposal, devices, router)
    orig_steps = _extract_steps(composed)
    assert len(orig_steps) == 2
    id0 = orig_steps[0].get('id', 'step1')
    id1 = orig_steps[1].get('id', 'step2')

    # 1. Reorder steps
    reordered = composer.revise_composed(
        composed,
        {'reorder_steps': [1, 0]},
        devices,
        router,
    )
    reordered_steps = _extract_steps(reordered)
    assert len(reordered_steps) == 2
    assert reordered_steps[0].get('params') == orig_steps[1].get('params')

    # 2. Edit step params
    edited = composer.revise_composed(
        composed,
        {'step_updates': {id0: {'params': p2}}},
        devices,
        router,
    )
    edited_steps = _extract_steps(edited)
    assert edited_steps[0].get('params') == p2

    # 3. Remove a step
    removed = composer.revise_composed(
        composed,
        {'remove_step_indices': [1]},
        devices,
        router,
    )
    removed_steps = _extract_steps(removed)
    assert len(removed_steps) == 1

    # 4. Unknown skill is refused openly by re-validation; unknown edit keys raise ComposerError
    bad_rev = composer.revise_composed(
        composed,
        {'step_updates': {id0: {'skill_id': 'bogus_skill_xyz', 'params': {'bad': 1}}}},
        devices,
        router,
    )
    assert bad_rev.get('refused', 0) >= 1
    with pytest.raises((composer.ComposerError, ValueError)):
        composer.revise_composed(composed, {'unknown_key': 1}, devices, router)


# ===========================================================================
# 5. src/runtime/automations.py
# ===========================================================================


def test_automation_fields_and_register_draft_inactive(tmp_path: Path):
    auto = _make_automation_obj(
        aid='auto-draft-1',
        name='Morning Routine',
        scope='personal',
        owner='alice',
        paused=False,
        favorite=True,
        consent_granted=False,
        draft_errors=['missing target device'],
        timezone_name='Europe/Paris',
        latitude=48.8566,
        longitude=2.3522,
        source='script',
        script_source='metadata:\n  name: Morning Routine\n',
    )
    for attr in (
        'scope', 'owner', 'paused', 'favorite', 'consent_granted', 'draft_errors',
        'timezone_name', 'latitude', 'longitude', 'source', 'script_source',
    ):
        assert hasattr(auto, attr), f'Automation missing expected attribute {attr!r}'

    engine = _make_automation_engine(tmp_path)
    try:
        # Even if caller passes enabled=True, register_draft must keep it inactive
        reg_input = _make_automation_obj(
            aid='auto-draft-2',
            name='Draft Check',
            enabled=True,
            consent_granted=False,
            triggers=[{'type': 'schedule', 'at': '99:99'}],
            draft_errors=['invalid step'],
        )
        registered = engine.register_draft(reg_input)
        assert _get_field(registered, 'enabled') is False
        assert _get_field(registered, 'consent_granted') is False
        assert _get_field(registered, 'draft_errors')
    finally:
        _shutdown_engine(engine)


def test_automation_engine_non_blocking_sleep_and_continuations(tmp_path: Path):
    executed: list[tuple[str, float]] = []
    fast_fired = threading.Event()
    slow_second_step = threading.Event()

    def _exec(action: dict[str, Any], ctx: Any = None) -> dict[str, Any]:
        label = action.get('label') or action.get('message') or str(action)
        executed.append((label, time.monotonic()))
        if label == 'fast-step':
            fast_fired.set()
        if label == 'slow-after-sleep':
            slow_second_step.set()
        return {'status': 'VERIFIED', 'ok': True}

    engine = _make_automation_engine(tmp_path, executor=_exec)
    try:
        assert hasattr(engine, '_sleep') or hasattr(engine, '_continuations')

        slow_auto = _make_automation_obj(
            aid='auto-slow',
            name='Slow Sleeper',
            enabled=True,
            consent_granted=True,
            triggers=[{'type': 'state_change', 'entity_id': 'trigger:slow', 'to': True}],
            actions=[
                {'action': 'notify', 'label': 'slow-before-sleep', 'message': 'slow-before-sleep'},
                {'action': 'delay', 'seconds': 2.0},
                {'action': 'notify', 'label': 'slow-after-sleep', 'message': 'slow-after-sleep'},
            ],
        )
        fast_auto = _make_automation_obj(
            aid='auto-fast',
            name='Fast Responder',
            enabled=True,
            consent_granted=True,
            triggers=[{'type': 'state_change', 'entity_id': 'trigger:fast', 'to': True}],
            actions=[{'action': 'notify', 'label': 'fast-step', 'message': 'fast-step'}],
        )
        engine.register_automation(slow_auto)
        engine.register_automation(fast_auto)

        t0 = time.monotonic()
        engine.emit_state('trigger:slow', True)
        # Emit state for the fast automation immediately while slow is sleeping
        engine.emit_state('trigger:fast', True)
        elapsed = time.monotonic() - t0

        assert fast_fired.wait(timeout=0.5), 'fast automation must not block behind sleeping automation'
        assert elapsed < 1.0, f'emit_state blocked for {elapsed:.2f}s behind sleep'
    finally:
        _shutdown_engine(engine)


def test_automation_engine_dst_zoneinfo_and_noaa_solar_fail_closed(tmp_path: Path):
    solar_fn = getattr(automations, 'compute_solar_times', None) or getattr(
        automations.AutomationEngine, 'compute_solar_times', None
    )
    assert callable(solar_fn), 'compute_solar_times must be exposed'

    # Paris summer solstice (2026-06-21) vs winter solstice (2026-12-21)
    paris_tz = ZoneInfo('Europe/Paris')
    summer = _call_solar(solar_fn, dt.date(2026, 6, 21), 48.8566, 2.3522, 'Europe/Paris')
    winter = _call_solar(solar_fn, dt.date(2026, 12, 21), 48.8566, 2.3522, 'Europe/Paris')

    s_rise, s_set = _extract_sunrise_sunset(summer)
    w_rise, w_set = _extract_sunrise_sunset(winter)
    assert s_rise < s_set
    assert w_rise < w_set
    # Paris summer daylight > 15 hours; winter daylight < 9 hours
    assert (s_set - s_rise) > dt.timedelta(hours=15)
    assert (w_set - w_rise) < dt.timedelta(hours=9)

    # Fail-closed when latitude or longitude is missing
    for lat, lon in ((None, 2.3522), (48.8566, None), (None, None)):
        try:
            res = _call_solar(solar_fn, dt.date(2026, 6, 21), lat, lon, 'Europe/Paris')
        except (automations.AutomationError, ValueError, TypeError):
            res = None
        if res is not None:
            r, s = _extract_sunrise_sunset(res, allow_none=True)
            assert r is None and s is None

    # DST fall-back ambiguous hour in Europe/Paris: 2026-10-25 02:30 occurs twice (fold=0 CEST, fold=1 CET)
    dt_fold0 = dt.datetime(2026, 10, 25, 2, 30, tzinfo=paris_tz, fold=0)
    dt_fold1 = dt.datetime(2026, 10, 25, 2, 30, tzinfo=paris_tz, fold=1)
    assert dt_fold0.utcoffset() == dt.timedelta(hours=2)
    assert dt_fold1.utcoffset() == dt.timedelta(hours=1)
    assert dt_fold0.timestamp() != dt_fold1.timestamp()

    engine = _make_automation_engine(tmp_path)
    try:
        auto = _make_automation_obj(
            aid='auto-dst',
            name='DST Schedule',
            enabled=True,
            consent_granted=True,
            timezone_name='Europe/Paris',
            triggers=[{'type': 'schedule', 'at': '02:30'}],
        )
        engine.register_automation(auto)
        # Verify upcoming / scheduling computes timezone-aware schedule without raising across DST
        up = engine.upcoming(limit=5)
        assert isinstance(up, list)
    finally:
        _shutdown_engine(engine)


def _call_solar(fn: Any, date_val: dt.date, lat: float | None, lon: float | None, tz_name: str) -> Any:
    sig = inspect.signature(fn)
    params = list(sig.parameters.keys())
    kwargs: dict[str, Any] = {}
    for p in params:
        if p in ('day', 'date', 'on_date', 'target_date'):
            kwargs[p] = date_val
        elif p in ('lat', 'latitude'):
            kwargs[p] = lat
        elif p in ('lon', 'lng', 'longitude'):
            kwargs[p] = lon
        elif p in ('tz', 'tz_name', 'timezone', 'timezone_name'):
            kwargs[p] = tz_name if 'name' in p else ZoneInfo(tz_name)
    if len(kwargs) >= 3:
        return fn(**kwargs)
    return fn(date_val, lat, lon, tz_name)


def _extract_sunrise_sunset(res: Any, *, allow_none: bool = False) -> tuple[Any, Any]:
    if isinstance(res, dict):
        r = res.get('sunrise')
        s = res.get('sunset')
    elif isinstance(res, (tuple, list)) and len(res) == 2:
        r, s = res[0], res[1]
    else:
        r = getattr(res, 'sunrise', None)
        s = getattr(res, 'sunset', None)
    if not allow_none:
        assert r is not None and s is not None, f'Expected sunrise & sunset, got {res!r}'
    if isinstance(r, str):
        r = dt.datetime.fromisoformat(r)
    if isinstance(s, str):
        s = dt.datetime.fromisoformat(s)
    return r, s


def test_automation_engine_active_runs_edit_guard(tmp_path: Path):
    engine = _make_automation_engine(tmp_path)
    try:
        auto = _make_automation_obj(aid='auto-active', name='Running Routine', enabled=True, consent_granted=True)
        engine.register_automation(auto)

        assert hasattr(engine, '_active_runs')
        active = engine._active_runs
        # Mark automation as actively running
        if isinstance(active, dict):
            active['auto-active'] = 1
        elif isinstance(active, set):
            active.add('auto-active')
        else:
            active.append('auto-active')

        try:
            with pytest.raises(automations.AutomationError):
                engine.set_enabled('auto-active', False)

            with pytest.raises(automations.AutomationError):
                engine.remove_automation('auto-active')

            update_fn = getattr(engine, 'update_automation', None) or getattr(engine, 'edit_automation', None)
            if callable(update_fn):
                with pytest.raises(automations.AutomationError):
                    update_fn('auto-active', name='Mutated While Active')
        finally:
            if isinstance(active, dict):
                active.pop('auto-active', None)
            elif isinstance(active, set):
                active.discard('auto-active')
            elif 'auto-active' in active:
                active.remove('auto-active')

        # Once no longer active, removal succeeds cleanly
        engine.remove_automation('auto-active')
    finally:
        _shutdown_engine(engine)


def test_automation_engine_set_enabled_draft_errors_consent_and_personal_rbac(tmp_path: Path):
    engine = _make_automation_engine(tmp_path, require_consent=True)
    try:
        # 1. Draft with errors CANNOT be enabled even with consent=True
        bad_draft = _make_automation_obj(
            aid='auto-bad-draft',
            name='Broken Draft',
            enabled=False,
            consent_granted=False,
            triggers=[{'type': 'schedule', 'at': '99:99'}],
            draft_errors=['unresolved device @lamp'],
        )
        engine.register_draft(bad_draft)
        consent_kw = _pick_param_name(engine.set_enabled, ('consent', 'consent_granted', 'grant_consent'))
        req_consent_kw = _pick_param_name(engine.set_enabled, ('require_consent',))
        actor_kw = _pick_param_name(engine.set_enabled, ('actor', 'principal', 'caller'))

        enable_kwargs: dict[str, Any] = {}
        if consent_kw:
            enable_kwargs[consent_kw] = True
        with pytest.raises(automations.AutomationError):
            engine.set_enabled('auto-bad-draft', True, **enable_kwargs)

        # 2. Clean draft without consent must be refused when require_consent is enforced
        clean_draft = _make_automation_obj(
            aid='auto-clean-personal',
            name='Alice Alarm',
            scope='personal',
            owner='alice',
            enabled=False,
            consent_granted=False,
            draft_errors=[],
        )
        registered = engine.register_draft(clean_draft)

        no_consent_kwargs: dict[str, Any] = {}
        if consent_kw:
            no_consent_kwargs[consent_kw] = False
        if req_consent_kw:
            no_consent_kwargs[req_consent_kw] = True
        if actor_kw:
            no_consent_kwargs[actor_kw] = 'alice'
        with pytest.raises(automations.AutomationError):
            engine.set_enabled('auto-clean-personal', True, **no_consent_kwargs)

        # 3. Personal RBAC: non-owner 'bob' is blocked even with consent=True
        registered.consent_granted = True
        with pytest.raises(automations.AutomationError):
            engine.set_enabled('auto-clean-personal', True, actor='bob')

        # 4. Owner 'alice' with consent=True succeeds
        res = engine.set_enabled('auto-clean-personal', True, actor='alice')
        assert _get_field(res, 'enabled') is True
    finally:
        _shutdown_engine(engine)


def test_automation_engine_pause_vs_remove_favorite_and_unique_name(tmp_path: Path):
    fired: list[str] = []
    engine = _make_automation_engine(
        tmp_path,
        executor=lambda act, ctx=None: (fired.append(act.get('message', 'ok')), {'status': 'VERIFIED'})[1],
    )
    try:
        # Unique name auto-numbering
        n1 = engine.ensure_unique_name('Movie Night')
        assert n1 == 'Movie Night'
        engine.register_automation(_make_automation_obj(
            aid='auto-mn-1',
            name=n1,
            enabled=True,
            consent_granted=True,
            triggers=[{'type': 'state_change', 'entity_id': 'movie:start', 'to': True}],
            actions=[{'action': 'notify', 'message': 'lights dim'}],
        ))
        n2 = engine.ensure_unique_name('Movie Night')
        assert n2 == 'Movie Night (2)'
        engine.register_automation(_make_automation_obj(aid='auto-mn-2', name=n2, enabled=False))
        n3 = engine.ensure_unique_name('Movie Night')
        assert n3 == 'Movie Night (3)'

        # Favorite toggle
        fav_res = engine.set_favorite('auto-mn-1', True)
        assert _get_field(fav_res, 'favorite') is True
        fav_off = engine.set_favorite('auto-mn-1', False)
        assert _get_field(fav_off, 'favorite') is False

        # Pause keeps automation registered but suppresses triggering
        paused_res = engine.set_paused('auto-mn-1', True)
        assert _get_field(paused_res, 'paused') is True
        engine.emit_state('movie:start', True)
        assert fired == []

        # Unpause allows firing again
        engine.set_paused('auto-mn-1', False)
        engine.emit_state('movie:start', False)
        engine.emit_state('movie:start', True)
        assert len(fired) >= 1

        # Remove deletes it completely
        engine.remove_automation('auto-mn-2')
        listed = engine.list_automations() if hasattr(engine, 'list_automations') else list(engine.automations.values())
        ids = [_get_field(a, 'id') or _get_field(a, 'automation_id') for a in listed]
        assert 'auto-mn-1' in ids
        assert 'auto-mn-2' not in ids
    finally:
        _shutdown_engine(engine)


def test_automation_engine_upcoming_limit_and_undo_verified_check(tmp_path: Path):
    engine = _make_automation_engine(tmp_path)
    try:
        for i in range(7):
            hour = (8 + i) % 24
            engine.register_automation(_make_automation_obj(
                aid=f'auto-sched-{i}',
                name=f'Schedule {i}',
                enabled=True,
                consent_granted=True,
                timezone_name='UTC',
                triggers=[{'type': 'schedule', 'at': f'{hour:02d}:00'}],
            ))
        up = engine.upcoming(limit=5)
        assert isinstance(up, list)
        assert len(up) <= 5

        # Verify undo_run checks / returns 'verified' status
        assert callable(getattr(engine, 'undo_run', None))
        try:
            res = engine.undo_run('run-nonexistent')
        except automations.AutomationError:
            res = {'verified': False}
        if isinstance(res, dict) and 'verified' in res:
            assert res['verified'] is False
    finally:
        _shutdown_engine(engine)


def test_build_routed_executor_local_on_notify():
    builder = getattr(automations, 'build_routed_executor', None) or getattr(
        automations.AutomationEngine, 'build_routed_executor', None
    )
    assert callable(builder)

    notifications: list[Any] = []

    def _on_notify(*args: Any, **kwargs: Any) -> dict[str, Any]:
        notifications.append((args, kwargs))
        return {'status': 'VERIFIED', 'ok': True}

    devices = _sample_devices()
    router = _make_router(devices)
    sig = inspect.signature(builder)
    kwargs: dict[str, Any] = {}
    for name in sig.parameters:
        if name in ('router', 'router_or_workflows'):
            kwargs[name] = router
        elif name in ('devices', 'devices_fn', 'get_devices'):
            kwargs[name] = (lambda: devices) if 'fn' in name or 'get' in name else devices
        elif name == 'on_notify':
            kwargs[name] = _on_notify
        elif name in ('executor', 'exec_fn'):
            kwargs[name] = lambda *a, **kw: {'status': 'VERIFIED', 'ok': True}

    exec_fn = builder(**kwargs)
    assert callable(exec_fn)

    notify_action = {'action': 'notify', 'title': 'Alert', 'message': 'Front door opened'}
    call_sig = inspect.signature(exec_fn)
    if len(call_sig.parameters) >= 2:
        res = exec_fn(notify_action, {})
    else:
        res = exec_fn(notify_action)

    assert len(notifications) == 1
    assert res is not None


# ===========================================================================
# 6. src/runtime/script_editor.py
# ===========================================================================


def test_script_editor_resolve_device_label_exact_and_ambiguity():
    devices = _sample_devices()

    # Exact "Device name - Room name" resolves unambiguously even when two rooms share a device name
    resolved = script_editor.resolve_device_label('Ceiling Lamp - Living Room', devices)
    if isinstance(resolved, dict):
        assert resolved.get('key') == 'dev-light-living' or (resolved.get('device') or {}).get('key') == 'dev-light-living'
    else:
        assert getattr(resolved, 'key', resolved) == 'dev-light-living'

    resolved_bed = script_editor.resolve_device_label('Ceiling Lamp - Bedroom', devices)
    if isinstance(resolved_bed, dict):
        assert resolved_bed.get('key') == 'dev-light-bedroom' or (resolved_bed.get('device') or {}).get('key') == 'dev-light-bedroom'
    else:
        assert getattr(resolved_bed, 'key', resolved_bed) == 'dev-light-bedroom'

    # Ambiguous bare name matching two rooms MUST fail closed or report ambiguity
    amb_raised = False
    amb_res: Any = None
    try:
        amb_res = script_editor.resolve_device_label('Ceiling Lamp', devices)
    except Exception:
        amb_raised = True
    if not amb_raised:
        assert isinstance(amb_res, dict)
        assert amb_res.get('ambiguous') or amb_res.get('error') or len(amb_res.get('candidates') or []) > 1


def _build_sample_script(devices: list[dict[str, Any]]) -> str:
    """Produce a valid script string via dump_script if supported, else canonical YAML."""
    sample_auto = {
        'name': 'Sunset Lamp',
        'description': 'Turn on ceiling lamp at sunset',
        'scope': 'household',
        'owner': 'owner',
        'timezone_name': 'Europe/Paris',
        'triggers': [{'kind': 'sunset', 'offset_min': 0}],
        'conditions': [{'kind': 'presence', 'mode': 'home'}],
        'actions': [
            {
                'kind': 'device',
                'device': 'Ceiling Lamp - Living Room',
                'skill_id': 'ha_set',
                'params': {'action': 'turn_on'},
            }
        ],
    }
    try:
        dumped = script_editor.dump_script(sample_auto)
        if isinstance(dumped, str) and dumped.strip():
            return dumped
    except Exception:
        pass
    return (
        'metadata:\n'
        '  name: Sunset Lamp\n'
        '  description: Turn on ceiling lamp at sunset\n'
        'automations:\n'
        '  - starters:\n'
        '      - type: time.schedule\n'
        '        at: sunset\n'
        '    actions:\n'
        '      - type: device.command.OnOff\n'
        '        devices: Ceiling Lamp - Living Room\n'
        '        on: true\n'
    )


def test_script_editor_parse_dump_and_validate_draft_always_disabled():
    devices = _sample_devices()
    script_text = _build_sample_script(devices)

    parsed = script_editor.parse_script(script_text)
    assert isinstance(parsed, dict)

    dumped = script_editor.dump_script(parsed)
    assert isinstance(dumped, str) and len(dumped.strip()) > 0

    # Round-trip re-parse must succeed
    reparsed = script_editor.parse_script(dumped)
    assert isinstance(reparsed, dict)

    # Validate script and verify draft_automation is ALWAYS enabled=False and consent_granted=False
    # even if attacker attempts to inject enabled: true / consent_granted: true
    injected = script_text + '\nenabled: true\nconsent_granted: true\n'
    val_sig = inspect.signature(script_editor.validate_script)
    val_kwargs = _filter_kwargs(script_editor.validate_script, {'devices': devices})
    if len(val_sig.parameters) >= 2 and 'devices' not in val_kwargs:
        result = script_editor.validate_script(injected, devices)
    else:
        result = script_editor.validate_script(injected, **val_kwargs)

    assert isinstance(result, dict)
    draft = result.get('draft_automation') or result.get('automation') or result.get('draft')
    if draft is not None:
        assert _get_field(draft, 'enabled') is False
        assert _get_field(draft, 'consent_granted') is False


def test_script_editor_validate_detects_firmware_trait_drift_warnings():
    devices = _sample_devices()
    # Device only exposes Volume trait; script commands an unsupported trait/capability (e.g., LockUnlock / ColorSetting)
    drift_script = (
        'metadata:\n'
        '  name: Drift Check\n'
        '  description: Check trait drift\n'
        'automations:\n'
        '  - starters:\n'
        '      - type: time.schedule\n'
        '        at: "20:00"\n'
        '    actions:\n'
        '      - type: device.command.ColorAbsolute\n'
        '        devices: Kitchen Speaker - Kitchen\n'
        '        color:\n'
        '          spectrumRGB: 16711680\n'
    )
    val_sig = inspect.signature(script_editor.validate_script)
    val_kwargs = _filter_kwargs(script_editor.validate_script, {'devices': devices})
    if len(val_sig.parameters) >= 2 and 'devices' not in val_kwargs:
        result = script_editor.validate_script(drift_script, devices)
    else:
        result = script_editor.validate_script(drift_script, **val_kwargs)

    assert isinstance(result, dict)
    assert 'drift_warnings' in result
    # Either drift_warnings or errors must flag the unsupported trait/firmware drift
    assert bool(result.get('drift_warnings')) or bool(result.get('errors'))
    draft = result.get('draft_automation')
    if draft is not None:
        assert _get_field(draft, 'enabled') is False
        assert _get_field(draft, 'consent_granted') is False


def test_script_editor_autocomplete_suggests_devices_and_syntax():
    devices = _sample_devices()
    ac_sig = inspect.signature(script_editor.autocomplete_script)
    kwargs = _filter_kwargs(script_editor.autocomplete_script, {'devices': devices, 'cursor': None})
    if len(ac_sig.parameters) >= 2 and 'devices' not in kwargs:
        res = script_editor.autocomplete_script('devices: Ceiling', devices)
    else:
        res = script_editor.autocomplete_script('devices: Ceiling', **kwargs)

    items = res.get('suggestions', res.get('items', res)) if isinstance(res, dict) else res
    assert isinstance(items, list) and len(items) >= 1
    assert _contains_token(items, 'Ceiling Lamp')


# ===========================================================================
# 7. src/substrate/workflow.py & src/runtime/workflows.py
# ===========================================================================


class _StubSubstrate:
    """Deterministic in-memory Substrate for testing src/substrate/workflow.py."""

    def __init__(self, secret: bytes = b'test-secret-key-0123456789abcdef'):
        self._secret = secret
        self._now = 1_700_000_000.0
        self.invocations: list[dict[str, Any]] = []

    def clock(self) -> float:
        return self._now

    def _sign(self, kind: str, obj: dict[str, Any]) -> str:
        msg = (kind + '|' + _canonical_json(obj)).encode('utf-8')
        return hmac.new(self._secret, msg, hashlib.sha256).hexdigest()

    def _text_ok(self, text: str) -> bool:
        return '<script' not in text.lower()

    def compile(self, manifest: dict[str, Any], facts: list[Any]) -> dict[str, Any]:
        return {'manifest_hash': substrate_kernel.manifest_hash(manifest), 'permissions': ['act']}

    def _check_grant(self, grant: Any, mhash: str, fp: str, perms: list[str]) -> None:
        if not isinstance(grant, dict) or not grant.get('grant_id'):
            raise substrate_kernel.SubstrateError('GRANT_INVALID', 'missing grant', 403)

    def invoke(self, manifest: dict[str, Any], grant: dict[str, Any],
               facts: list[Any], req: dict[str, Any]) -> dict[str, Any]:
        self.invocations.append(dict(req))
        return {
            'status': 'VERIFIED',
            'operation_id': req['operation_id'],
            'principal': req['principal'],
            'signature': 'sig-' + req['operation_id'][:12],
        }


def _make_substrate_workflow_and_bindings(
    *, scope: str | None = None, owner: str | None = None
) -> tuple[dict[str, Any], dict[str, Any]]:
    manifest = {
        'manifest_version': 'obv4.1',
        'target': {'device_fingerprint': 'fp-lamp-1'},
        'action': {'primitive': 'ha_set', 'params': {'action': 'turn_on'}},
    }
    mhash = substrate_kernel.manifest_hash(manifest)
    wf: dict[str, Any] = {
        'workflow_version': substrate_workflow.WORKFLOW_VERSION,
        'workflow_id': 'wf-morning',
        'title': 'Morning Lights',
        'origin': 'meta_generated',
        'model_run': {'provider': 'meta', 'model': 'llama-test', 'run_id': 'run-1'},
        'max_parallel': 2,
        'nodes': [{'node_id': 'n1', 'manifest_hash': mhash, 'depends_on': []}],
    }
    if scope is not None:
        wf['scope'] = scope
    if owner is not None:
        wf['owner'] = owner
    bindings = {
        mhash: {
            'manifest': manifest,
            'grant': {'grant_id': 'g-1'},
            'facts': [],
            'inputs': {},
        }
    }
    return wf, bindings


def test_substrate_workflow_principal_propagation_and_personal_scope_enforcement():
    sub = _StubSubstrate()
    wfs = substrate_workflow.Workflows(sub)
    wf, bindings = _make_substrate_workflow_and_bindings(scope='personal', owner='alice')

    # Issuing a grant for a personal workflow with mismatched principal fails with 403
    with pytest.raises(substrate_kernel.SubstrateError) as bad_grant:
        wfs.issue_grant(wf, bindings, consent=True, principal='bob', scope='personal')
    assert bad_grant.value.code == 'SCOPE_MISMATCH'
    assert getattr(bad_grant.value, 'http_status', getattr(bad_grant.value, 'status', 403)) == 403

    # Issuing a grant for owner 'alice' embeds principal & personal scope
    wgrant = wfs.issue_grant(wf, bindings, consent=True, principal='alice', scope='personal')
    assert wgrant['principal'] == 'alice'
    assert wgrant['scope'] == 'personal'

    # Non-owner 'bob' cannot run alice's personal workflow -> 403 SCOPE_MISMATCH, zero nodes run
    with pytest.raises(substrate_kernel.SubstrateError) as bad_run:
        wfs.run(wf, wgrant, bindings, 'op-' + 'a' * 32, principal='bob')
    assert bad_run.value.code == 'SCOPE_MISMATCH'
    assert getattr(bad_run.value, 'http_status', getattr(bad_run.value, 'status', 403)) == 403
    assert sub.invocations == []

    # Conflicting actor and principal is also blocked -> 403
    with pytest.raises(substrate_kernel.SubstrateError) as conflict_run:
        wfs.run(wf, wgrant, bindings, 'op-' + 'b' * 32, principal='alice', actor='bob')
    assert conflict_run.value.code == 'SCOPE_MISMATCH'
    assert sub.invocations == []

    # Owner 'alice' succeeds; principal propagates into node request and signed receipt
    rec = wfs.run(wf, wgrant, bindings, 'op-' + 'c' * 32, actor='alice')
    assert rec['status'] == 'COMPLETED'
    assert rec['principal'] == 'alice'
    assert rec['scope'] == 'personal'
    assert wfs.verify_receipt(rec) is True
    assert len(sub.invocations) == 1
    assert sub.invocations[0]['principal'] == 'alice'


def test_substrate_workflow_household_scope_allows_delegated_principal():
    sub = _StubSubstrate()
    wfs = substrate_workflow.Workflows(sub)
    wf, bindings = _make_substrate_workflow_and_bindings(scope='household')

    wgrant = wfs.issue_grant(wf, bindings, consent=True, principal='owner', scope='household')
    assert wgrant['scope'] == 'household'

    rec = wfs.run(wf, wgrant, bindings, 'op-' + 'd' * 32, principal='member-bob')
    assert rec['status'] == 'COMPLETED'
    assert rec['principal'] == 'member-bob'
    assert rec['scope'] == 'household'
    assert sub.invocations[0]['principal'] == 'member-bob'
    assert wfs.verify_receipt(rec) is True


def test_runtime_workflows_personal_scope_permission_error(tmp_path: Path):
    perm_err = getattr(runtime_workflows, 'WorkflowPermissionError', None)
    assert perm_err is not None and issubclass(perm_err, Exception)
    store = runtime_workflows.MemoryStore()
    router = _MockRouter(_sample_devices())
    wf_spec = {
        'id': 'wf-p1',
        'name': 'Personal Routine',
        'scope': 'personal',
        'owner': 'alice',
        'consent': True,
        'steps': [{'id': 's1', 'action': 'delay', 'delay_seconds': 0.01}],
    }
    with pytest.raises(perm_err):
        runtime_workflows.run(wf_spec, router, store, 'wf-p1', actor='bob', scope='personal', owner='alice', principal='bob')
    ok_res = runtime_workflows.run(wf_spec, router, store, 'wf-p1', actor='alice', scope='personal', owner='alice', principal='alice')
    assert ok_res.get('status') in ('done', 'COMPLETED', 'PARTIAL', 'VERIFIED', 'OK')


def test_runtime_workflows_bounded_interruptible_delay_seconds(tmp_path: Path):
    store = runtime_workflows.MemoryStore()
    router = _MockRouter(_sample_devices())

    # 1. Unbounded / negative delay_seconds must be rejected
    for bad_delay in (-5, 10_000_000):
        bad_spec = {
            'id': 'wf-bad-delay',
            'name': 'Bad Delay',
            'consent': True,
            'steps': [{'id': 'wait1', 'action': 'delay', 'delay_seconds': bad_delay}],
        }
        with pytest.raises(runtime_workflows.WorkflowError):
            runtime_workflows.run(bad_spec, router, store, f'wf-bad-{bad_delay}')

    # 2. Interruptible delay_seconds: runtime_workflows.cancel() aborts a long delay quickly
    long_spec = {
        'id': 'wf-interrupt-delay',
        'name': 'Interruptible Delay',
        'consent': True,
        'steps': [{'id': 'wait1', 'action': 'delay', 'delay_seconds': 5.0}],
    }
    res_holder: dict[str, Any] = {}

    def _run_long() -> None:
        res_holder['res'] = runtime_workflows.run(long_spec, router, store, 'wf-interrupt-delay')

    t = threading.Thread(target=_run_long, daemon=True)
    t0 = time.monotonic()
    t.start()
    time.sleep(0.08)
    runtime_workflows.cancel('wf-interrupt-delay', store)
    t.join(timeout=2.0)
    elapsed = time.monotonic() - t0
    assert not t.is_alive() and elapsed < 2.0
    if 'res' in res_holder and isinstance(res_holder['res'], dict):
        assert str(res_holder['res'].get('status', '')).upper() in ('CANCELLED', 'CANCELED', 'PARTIAL', 'FAILED')

    # 3. Short bounded delay completes cleanly
    short_spec = {
        'id': 'wf-short-delay',
        'name': 'Short Delay',
        'consent': True,
        'steps': [{'id': 'wait1', 'action': 'delay', 'delay_seconds': 0.02}],
    }
    short_res = runtime_workflows.run(short_spec, router, store, 'wf-short-delay')
    assert short_res is not None and short_res.get('status') in ('done', 'COMPLETED', 'PARTIAL')


# ===========================================================================
# 8. src/runtime/api_v2.py & src/ui/views/workflows_view.js
# ===========================================================================


class _MockRegistry:
    def __init__(self, devices: list[dict[str, Any]]):
        self._devices = list(devices)

    def snapshot(self) -> list[dict[str, Any]]:
        return [dict(d) for d in self._devices]

    def list(self) -> list[dict[str, Any]]:
        return [dict(d) for d in self._devices]

    @property
    def devices(self) -> dict[str, dict[str, Any]]:
        return {d['key']: dict(d) for d in self._devices}


class _MockV2Server:
    """Minimal zero-network server surface for api_v2.get / api_v2.post tests."""

    def __init__(self, tmp_path: Path):
        self.state_dir = tmp_path
        self.data_dir = tmp_path
        self.devices = _sample_devices()
        self.fabric_snapshot = {'devices': [dict(d) for d in self.devices]}
        self.registry = _MockRegistry(self.devices)
        self.router = _make_router(self.devices)
        self.skill_router = self.router
        self.automations = _make_automation_engine(tmp_path)
        self.automation_engine = self.automations
        self.feedback_path = tmp_path / 'plan_feedback.jsonl'
        self.nl_feedback_path = self.feedback_path
        self.plan_feedback_path = self.feedback_path
        self.pack_dir = skill_packs.PACK_DIR
        self.policy = None

    def snapshot(self) -> dict[str, Any]:
        return {'devices': [dict(d) for d in self.devices]}

    def list_devices(self) -> list[dict[str, Any]]:
        return [dict(d) for d in self.devices]

    def get_devices(self) -> list[dict[str, Any]]:
        return [dict(d) for d in self.devices]

    def device_map(self) -> dict[str, dict[str, Any]]:
        return {d['key']: {'category': d['category'], 'label': d['label']} for d in self.devices}


def _unpack_api_response(res: Any) -> tuple[int, Any]:
    if res is None:
        return 404, {'error': 'route not matched'}
    if isinstance(res, tuple):
        if len(res) == 2:
            return int(res[0]), res[1]
        if len(res) == 3:
            return int(res[0]), res[2]
    if isinstance(res, dict) and 'status' in res and isinstance(res['status'], int):
        return res['status'], res.get('body', res)
    return 200, res


def _api_get(srv: _MockV2Server, path: str, query: dict[str, Any] | None = None) -> tuple[int, Any]:
    return _unpack_api_response(api_v2.get(srv, path, dict(query or {})))


def _api_post(srv: _MockV2Server, path: str, body: dict[str, Any] | None = None) -> tuple[int, Any]:
    sig = inspect.signature(api_v2.post)
    payload = dict(body or {})
    if len(sig.parameters) >= 3:
        return _unpack_api_response(api_v2.post(srv, path, payload))
    return _unpack_api_response(api_v2.post(srv, path))


def _api_post_first_match(srv: _MockV2Server, paths: list[str], body: dict[str, Any]) -> tuple[int, Any]:
    last = (404, {})
    for p in paths:
        code, data = _api_post(srv, p, body)
        if code != 404:
            return code, data
        last = (code, data)
    return last


@pytest.fixture()
def mock_v2_server(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(nl_plan, 'DEFAULT_FEEDBACK_PATH', tmp_path / 'plan_feedback.jsonl')
    srv = _MockV2Server(tmp_path)
    yield srv
    _shutdown_engine(srv.automations)


def test_api_v2_automations_list_filters_and_upcoming(mock_v2_server: _MockV2Server):
    srv = mock_v2_server
    srv.automations.register_automation(_make_automation_obj(
        aid='auto-hh-1', name='Household Porch', scope='household', owner='owner',
        enabled=True, consent_granted=True, favorite=True,
        triggers=[{'type': 'schedule', 'at': '19:00'}],
    ))
    srv.automations.register_automation(_make_automation_obj(
        aid='auto-pers-1', name='Alice Desk', scope='personal', owner='alice',
        enabled=True, consent_granted=True, favorite=False,
        triggers=[{'type': 'schedule', 'at': '08:00'}],
    ))

    code, data = _api_get(srv, '/api/v2/automations')
    assert code == 200
    assert isinstance(data, dict)
    assert 'automations' in data
    assert 'upcoming' in data

    code_scope, data_scope = _api_get(srv, '/api/v2/automations', query={'scope': 'personal'})
    assert code_scope == 200
    scoped_ids = [a.get('id') or a.get('automation_id') for a in data_scope.get('automations', [])]
    assert 'auto-pers-1' in scoped_ids
    assert 'auto-hh-1' not in scoped_ids

    code_fav, data_fav = _api_get(srv, '/api/v2/automations', query={'favorite': 'true'})
    assert code_fav == 200
    fav_ids = [a.get('id') or a.get('automation_id') for a in data_fav.get('automations', [])]
    assert 'auto-hh-1' in fav_ids
    assert 'auto-pers-1' not in fav_ids

    code_up, data_up = _api_get(srv, '/api/v2/automations/upcoming', query={'limit': '5'})
    assert code_up == 200
    upcoming_items = data_up.get('upcoming', data_up) if isinstance(data_up, dict) else data_up
    assert isinstance(upcoming_items, list)


def test_api_v2_skill_packs_suggest_and_nl_feedback(mock_v2_server: _MockV2Server):
    srv = mock_v2_server

    code_sug, data_sug = _api_get(srv, '/api/v2/skill_packs/suggest')
    assert code_sug == 200
    suggestions = data_sug.get('suggestions', data_sug.get('packs', data_sug)) if isinstance(data_sug, dict) else data_sug
    assert isinstance(suggestions, list)

    code_post, data_post = _api_post(
        srv,
        '/api/v2/nl/feedback',
        {'plan_id': 'plan-v2-1', 'rating': 'up', 'comment': 'spot on', 'reason_code': 'accurate'},
    )
    assert code_post in (200, 201)
    assert isinstance(data_post, dict)

    code_get, data_get = _api_get(srv, '/api/v2/nl/feedback', query={'limit': '20'})
    assert code_get == 200
    entries = data_get.get('feedback', data_get.get('entries', data_get)) if isinstance(data_get, dict) else data_get
    assert isinstance(entries, list)
    assert any(e.get('plan_id') == 'plan-v2-1' and e.get('rating') == 'up' for e in entries)


def test_api_v2_composer_revise_and_compose_automation_safety(mock_v2_server: _MockV2Server):
    srv = mock_v2_server
    proposal = _make_valid_proposal(srv.devices)

    code_ca, data_ca = _api_post(
        srv,
        '/api/v2/composer/compose_automation',
        {
            'proposal': proposal,
            'name': 'Night Volume',
            'triggers': [{'type': 'schedule', 'at': '22:00'}],
            'scope': 'household',
            'owner': 'owner',
            'timezone_name': 'UTC',
        },
    )
    assert code_ca in (200, 201)
    auto = data_ca.get('automation', data_ca) if isinstance(data_ca, dict) else data_ca
    assert _get_field(auto, 'enabled') is False
    assert _get_field(auto, 'consent_granted') is False
    assert data_ca.get('rollback') == composer.NO_ATOMIC_ROLLBACK

    # Revise composed workflow via API
    composed = composer.compose(composer.proposal_from_doc(proposal), srv.devices, srv.router)
    code_rev, data_rev = _api_post(
        srv,
        '/api/v2/composer/revise',
        {'composed': composed, 'edits': {'remove_step_indices': [1]}},
    )
    assert code_rev == 200
    assert isinstance(data_rev, dict)


def test_api_v2_automations_draft_enable_409_consent_pause_favorite(mock_v2_server: _MockV2Server):
    srv = mock_v2_server

    # 1. Create invalid draft (draft=True -> inactive)
    code_bad, data_bad = _api_post(
        srv,
        '/api/v2/automations',
        {
            'name': 'Broken Draft API',
            'draft': True,
            'enabled': True,  # must be ignored for drafts
            'triggers': [{'type': 'schedule', 'at': '99:99'}],
            'actions': [{'action': 'notify', 'message': 'hi'}],
        },
    )
    assert code_bad in (200, 201)
    bad_auto = data_bad.get('automation', data_bad)
    bad_id = bad_auto.get('id') or bad_auto.get('automation_id')
    assert bad_id
    assert bad_auto.get('enabled') is False

    # Enabling an invalid draft MUST fail with 409 even when consent=True
    code_en_bad, _ = _api_post(srv, '/api/v2/automations/enable', {'automation_id': bad_id, 'enabled': True, 'consent': True})
    assert code_en_bad == 409

    # 2. Create clean draft (draft=True -> inactive)
    code_ok, data_ok = _api_post(
        srv,
        '/api/v2/automations',
        {
            'name': 'Clean Draft API',
            'draft': True,
            'triggers': [{'type': 'schedule', 'at': '10:00'}],
            'actions': [{'action': 'notify', 'message': 'ready'}],
        },
    )
    assert code_ok in (200, 201)
    ok_auto = data_ok.get('automation', data_ok)
    ok_id = ok_auto.get('id') or ok_auto.get('automation_id')
    assert ok_auto.get('enabled') is False

    # Enabling without consent=True MUST be refused
    code_no_consent, _ = _api_post(srv, '/api/v2/automations/enable', {'automation_id': ok_id, 'enabled': True, 'consent': False})
    assert code_no_consent in (400, 403, 409)

    # Enabling with consent=True succeeds
    code_en_ok, data_en_ok = _api_post(srv, '/api/v2/automations/enable', {'automation_id': ok_id, 'enabled': True, 'consent': True})
    assert code_en_ok == 200
    enabled_auto = data_en_ok.get('automation', data_en_ok)
    assert enabled_auto.get('enabled') is True

    # Pause toggle
    code_pause, data_pause = _api_post(srv, '/api/v2/automations/pause', {'automation_id': ok_id, 'paused': True})
    assert code_pause == 200
    assert (data_pause.get('automation', data_pause)).get('paused') is True

    # Favorite toggle
    code_fav, data_fav = _api_post(srv, '/api/v2/automations/favorite', {'automation_id': ok_id, 'favorite': True})
    assert code_fav == 200
    assert (data_fav.get('automation', data_fav)).get('favorite') is True


def test_api_v2_script_validate_parse_export_autocomplete(mock_v2_server: _MockV2Server):
    srv = mock_v2_server
    script_text = _build_sample_script(srv.devices)

    code_val, data_val = _api_post_first_match(
        srv,
        ['/api/v2/automations/script/validate', '/api/v2/script/validate'],
        {'script': script_text, 'source': script_text},
    )
    assert code_val == 200
    draft = data_val.get('draft_automation') if isinstance(data_val, dict) else None
    if draft is not None:
        assert draft.get('enabled') is False
        assert draft.get('consent_granted') is False

    code_parse, data_parse = _api_post_first_match(
        srv,
        ['/api/v2/automations/script/parse', '/api/v2/script/parse'],
        {'script': script_text, 'source': script_text},
    )
    assert code_parse == 200
    assert isinstance(data_parse, dict)

    # Export an automation to script
    auto = _make_automation_obj(aid='auto-export-1', name='Export Me')
    srv.automations.register_automation(auto)
    code_exp, data_exp = _api_post_first_match(
        srv,
        ['/api/v2/automations/script/export', '/api/v2/script/export'],
        {'automation_id': 'auto-export-1', 'id': 'auto-export-1', 'automation': {'name': 'Export Me', 'triggers': [], 'actions': []}},
    )
    assert code_exp == 200
    exported_script = data_exp.get('script') or data_exp.get('source') or data_exp.get('yaml')
    assert isinstance(exported_script, str) and exported_script.strip()

    code_ac, data_ac = _api_post_first_match(
        srv,
        ['/api/v2/automations/script/autocomplete', '/api/v2/script/autocomplete'],
        {'script': 'devices: Ceiling', 'text': 'devices: Ceiling', 'prefix': 'Ceiling'},
    )
    assert code_ac == 200
    assert isinstance(data_ac, (dict, list))


def test_workflows_view_js_static_security_audit():
    js_path = REPO_ROOT / 'src' / 'ui' / 'views' / 'workflows_view.js'
    assert js_path.exists(), f'Expected UI view file at {js_path}'
    raw = js_path.read_text(encoding='utf-8')
    assert raw.strip(), 'workflows_view.js must not be empty'

    # Strip JS block and single-line comments before checking for mutating calls
    no_comments = re.sub(r'/\*.*?\*/', '', raw, flags=re.DOTALL)
    no_comments = re.sub(r'//[^\n]*', '', no_comments)

    # Zero unsafe HTML injection sinks anywhere in the file
    for forbidden in ('innerHTML', 'outerHTML', 'insertAdjacentHTML'):
        assert forbidden not in raw, f'Forbidden DOM sink {forbidden!r} found in workflows_view.js'

    # Zero mutating post(...) calls (workflows_view.js must remain read-only)
    mutating_posts = re.findall(r'(?<![A-Za-z0-9_])post\s*\(', no_comments)
    assert mutating_posts == [], f'Unexpected mutating post() call(s) in workflows_view.js: {mutating_posts}'
