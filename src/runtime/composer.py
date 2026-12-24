"""Campaign Two section 4.3: user-facing cross-device workflow composer.

Meta proposes a bounded multi-device workflow from actual capabilities; the
deterministic composer allows or refuses each step; the existing DAG engine
(src/runtime/workflows.py) executes whatever the composer admits. The model
is never trusted: unknown primitives, unverified devices, unpermitted routes
and invalid params become per-step refusals, never a guessed command.

Each composed step carries the seven section 4.3 fields: a typed primitive,
a verified device, a permitted route, the required authorization, a declared
expected effect, an independent verification method and a failure strategy.

Physical acts are never atomically rolled back: a finished step reports what
the device confirmed, and only state with a verified read-back is ever marked
RESTORED. Every composer surface repeats that disclaimer verbatim.
"""
import hashlib
import json
import time

COMPOSER_VERSION = 1
MAX_COMPOSED_STEPS = 8
MAX_REPLY_CHARS = 16384
COMPOSED_TTL_S = 300

# User-facing per-step outcomes (section 4.3). The DAG engine keeps its own
# internal states; summarize() maps them onto exactly these six.
OUTCOMES = ('EXECUTED_VERIFIED', 'EXECUTED_UNVERIFIED', 'REFUSED', 'FAILED',
            'UNKNOWN', 'RESTORED')
OUTCOME_LABELS = {
    'EXECUTED_VERIFIED': 'Executed and verified',
    'EXECUTED_UNVERIFIED': 'Executed but not independently verified',
    'REFUSED': 'Refused',
    'FAILED': 'Failed',
    'UNKNOWN': 'Unknown',
    'RESTORED': 'Reversible state restored',
}
FAILURE_STRATEGIES = ('fail', 'continue')

NO_ATOMIC_ROLLBACK = (
    'Physical acts are never atomically rolled back: each step reports what '
    'its device confirmed, and only state with a verified read-back is ever '
    'marked restored.')

# Skill audience by device category, mirroring Router._providers. This only
# shapes the proposal prompt; compose() re-checks every step against the live
# route truth, so a stale map can only refuse, never admit.
# Every skill in routing.SKILLS must have an entry here: an unlisted skill
# silently falls back to 'any linked device', which tells the model it can
# run anywhere (tests/unit/test_ai_device_matrix.py guards this).
ANDROID = ('phone', 'tv', 'android', 'watch')
SKILL_AUDIENCE = {
    'ble_scan_room': 'fabric',
    'capture_montage': 'fabric',
    'retro_command': 'fabric',
    'engo_control': 'fabric',
    'motion_schedule': 'fabric',
    'companion_show_sensors': 'fabric',
    'ui_generate': 'fabric',
    'device_facts': 'any linked device',
    'tv_volume_set': 'android',
    'tv_volume_step': 'android',
    'tv_sleep': 'tv',
    'tv_wake': 'tv',
    'screen_capture': 'android',
    'file_pull': 'android',
    'capability_probe': 'android',
    'companion_foreground': 'android',
    'capture_send': 'android',
    'file_push': 'android',
    'app_launch': 'android',
    'view_image': 'android',
    'vacuum_command': 'vacuum',
    'home_set': 'any linked device',
    'home_command': 'any linked device',
    'home_undo': 'any linked device',
    'pc_run': 'computer',
    'pc_open_url': 'computer',
    'pc_place_file': 'computer',
    'pc_wallpaper': 'computer',
}

# Local notification/broadcast skills (inspired by Google Home Help me create).
# Kept separate from SKILL_AUDIENCE so SKILL_AUDIENCE stays strictly aligned
# with routing.SKILLS (guarded by tests/unit/test_ai_device_matrix.py).
LOCAL_NOTIFICATION_SKILLS = {
    'notify': {
        'plain': 'send a local notification to a linked device or owner',
        'targeted': True,
        'reversibility': 'NONE',
        'idempotent': False,
        'consent': 'confirm',
        'audience': 'any linked device',
        'input': {
            'type': 'object',
            'required': ['message'],
            'additionalProperties': False,
            'properties': {
                'message': {'type': 'string'},
                'title': {'type': 'string'},
                'priority': {'type': 'string', 'enum': ['low', 'normal', 'high']},
                'channel': {'type': 'string'},
            },
        },
    },
    'broadcast': {
        'plain': 'broadcast a local announcement across household devices',
        'targeted': False,
        'reversibility': 'NONE',
        'idempotent': False,
        'consent': 'confirm',
        'audience': 'fabric',
        'input': {
            'type': 'object',
            'required': ['message'],
            'additionalProperties': False,
            'properties': {
                'message': {'type': 'string'},
                'title': {'type': 'string'},
                'room': {'type': 'string'},
                'priority': {'type': 'string', 'enum': ['low', 'normal', 'high']},
            },
        },
    },
}

_REVISION_KEYS = frozenset({
    'title', 'description', 'step_updates', 'remove_step_indices',
    'reorder_steps', 'request_text',
})

# Ollama structured-output constraint (shape only; values stay model-authored
# and are re-validated deterministically by proposal_from_reply + compose).
PROPOSAL_JSON_SCHEMA = {'type': 'object',
    'required': ['steps'],
    'properties': {'steps': {'type': 'array', 'minItems': 1,
        'maxItems': MAX_COMPOSED_STEPS,
        'items': {'type': 'object', 'required': ['skill_id', 'target', 'params'],
            'properties': {'skill_id': {'type': 'string'},
                           'target': {'type': 'string'},
                           'params': {'type': 'object'},
                           'on_fail': {'type': 'string',
                                       'enum': list(FAILURE_STRATEGIES)},
                           'needs': {'type': 'array',
                                     'items': {'type': 'string'}}}}}}}
_PROPOSAL_KEYS = {'skill_id', 'target', 'params', 'on_fail', 'needs'}

# MI v2 envelope constraint: the same steps shape wrapped in the shared
# discriminated outcome (mirrors nl_plan S4.7), so constrained decoding
# can emit a refusal or a clarification INSTEAD of steps. Without this
# the schema FORCES the model to guess steps for impossible requests.
COMPOSER_RESPONSE_SCHEMA = {'type': 'object',
    'required': ['outcome'],
    'properties': {'outcome': {'type': 'string'},
                   'steps': {'type': 'array', 'minItems': 1,
                       'maxItems': MAX_COMPOSED_STEPS,
                       'items': {'type': 'object', 'required': ['skill_id', 'target', 'params'],
                           'properties': {'skill_id': {'type': 'string'},
                                          'target': {'type': 'string'},
                                          'params': {'type': 'object'},
                                          'on_fail': {'type': 'string'},
                                          'needs': {'type': 'array', 'items': {'type': 'string'}}}}},
                   'reason': {'type': 'string'},
                   'code': {'type': 'string'},
                   'clarifying_question': {'type': 'string'}}}


class ComposerError(ValueError):
    """Structured composer failure; preserves str(e) for backward compatibility."""

    def __init__(self, message='', *args, code=None, kind=None, composed=None,
                 remediation=None):
        if args:
            super().__init__(message, *args)
        else:
            super().__init__(message)
        self.code = code
        self.kind = kind
        self.composed = composed
        self.remediation = remediation

    def to_dict(self):
        return {
            'error': str(self),
            'message': str(self),
            'code': self.code,
            'kind': self.kind,
            'remediation': self.remediation,
            'composed': self.composed,
        }


def _skill_audience(skill_id, default='any linked device'):
    if skill_id in SKILL_AUDIENCE:
        return SKILL_AUDIENCE[skill_id]
    local = LOCAL_NOTIFICATION_SKILLS.get(skill_id)
    if local is not None:
        return local['audience']
    return default


def _skill_spec(skill_id):
    """Resolve skill spec from routing.SKILLS or LOCAL_NOTIFICATION_SKILLS."""
    from ..runtime.routing import SKILLS
    if skill_id in SKILLS:
        return SKILLS[skill_id], True
    if skill_id in LOCAL_NOTIFICATION_SKILLS:
        return LOCAL_NOTIFICATION_SKILLS[skill_id], False
    return None, False


def _validate_notification_params(skill_id, params):
    """Strict bounds and shape checks for local notify/broadcast parameters."""
    spec = LOCAL_NOTIFICATION_SKILLS.get(skill_id)
    if spec is None:
        return
    if not isinstance(params, dict):
        raise ValueError('params must be an object')
    props = spec['input']['properties']
    unknown = set(params) - set(props)
    if unknown:
        raise ValueError('unexpected params: %s' % sorted(unknown))
    msg = params.get('message')
    if not isinstance(msg, str) or not msg.strip():
        raise ValueError('message must be a non-empty string')
    if len(msg) > 500:
        raise ValueError('message exceeds 500 chars')
    if 'title' in params:
        title = params['title']
        if not isinstance(title, str) or not title.strip() or len(title) > 120:
            raise ValueError('title must be a non-empty string (<=120 chars)')
    if 'priority' in params:
        if params['priority'] not in ('low', 'normal', 'high'):
            raise ValueError('priority must be one of low, normal, high')
    if 'room' in params:
        room = params['room']
        if not isinstance(room, str) or not room.strip() or len(room) > 80:
            raise ValueError('room must be a non-empty string (<=80 chars)')
    if 'channel' in params:
        channel = params['channel']
        if not isinstance(channel, str) or not channel.strip() or len(channel) > 64:
            raise ValueError('channel must be a non-empty string (<=64 chars)')


def _evaluate_policy(step, policy):
    """Optional deterministic policy gate for one allowed step."""
    if policy is None:
        return None
    skill = step.get('skill_id')
    target = step.get('target')
    device_key = step.get('device_key')
    if isinstance(policy, dict):
        denied_skills = set(policy.get('denied_skills')
                            or policy.get('deny_skills')
                            or policy.get('blocked_skills') or ())
        if skill in denied_skills:
            return 'refused by policy: skill %r is denied' % (skill,)
        allowed_skills = (policy.get('allowed_skills')
                          if 'allowed_skills' in policy
                          else policy.get('allow_skills'))
        if allowed_skills is not None and skill not in set(allowed_skills):
            return 'refused by policy: skill %r is not allowed' % (skill,)
        denied_targets = set(policy.get('denied_targets')
                             or policy.get('blocked_targets') or ())
        if target in denied_targets or device_key in denied_targets:
            return 'refused by policy: target %r is denied' % (target,)
        allowed_targets = policy.get('allowed_targets')
        if allowed_targets is not None:
            allowed_set = set(allowed_targets)
            if target not in allowed_set and device_key not in allowed_set:
                return 'refused by policy: target %r is not allowed' % (target,)
        if policy.get('require_approval'):
            auth = step.get('authorization')
            if isinstance(auth, dict):
                auth['approval'] = True
                if auth.get('consent') == 'none':
                    auth['consent'] = 'confirm'
                auth['note'] = 'owner approves this step before it runs (policy)'
        return None
    checker = getattr(policy, 'check_step', None)
    if callable(checker):
        verdict = checker(step)
    elif callable(policy):
        verdict = policy(step)
    else:
        return None
    if verdict is None or verdict is True:
        return None
    if verdict is False:
        return 'refused by policy'
    if isinstance(verdict, str):
        return verdict or 'refused by policy'
    if isinstance(verdict, dict):
        if verdict.get('allowed', True) is False or verdict.get('verdict') == 'refused':
            return str(verdict.get('reason') or verdict.get('detail') or 'refused by policy')
    return None


def candidates_for(device):
    """Skill ids plausibly usable on one device (prompt grounding only).

    A device with no live link has no candidates: it cannot be verified, so
    the model is not invited to propose it. compose() still re-checks.
    """
    if not isinstance(device, dict) or not device.get('handles'):
        return []
    from ..runtime.routing import SKILLS
    cat = (device.get('category') or '').strip().lower()
    out = []
    for sid in sorted(SKILLS):
        aud = _skill_audience(sid)
        if aud == 'fabric':
            continue
        if aud == 'any linked device' or aud == 'computer' and cat == 'computer' \
                or aud == 'vacuum' and cat == 'vacuum' \
                or aud == 'tv' and cat == 'tv' \
                or aud == 'android' and cat in ANDROID + ('tablet',):
            out.append(sid)
    return out


def build_prompt(text, devices):
    """Strict capability-grounded composition prompt: labels only, never keys."""
    from ..runtime.nl_plan import param_hint
    from ..runtime.routing import SKILLS
    from ..fabric.registry import sanitize_label
    dev_lines = []
    for d in devices:
        cands = candidates_for(d)
        dev_lines.append('- %s (%s)%s' % (
            sanitize_label(d.get('label')), d.get('category'),
            (': ' + ', '.join(cands)) if cands else ': no live link, do not use'))
    untargeted = sorted(s for s in SKILLS if _skill_audience(s) == 'fabric')
    skill_lines = ['- %s %s reversibility=%s consent=%s audience=%s: %s'
                   % (sid, param_hint(s.get('input')), s.get('reversibility'),
                      s.get('consent'), _skill_audience(sid, '?'),
                      s.get('plain'))
                   for sid, s in sorted(SKILLS.items())]
    prompt = ('You compose device workflows. Reply with ONE JSON object and nothing else: '
            '{"steps": [{"skill_id": "<id>", "target": "<device label>", "params": {}}]}. '
            'Rules: 1..%d steps; skill_id must be listed below and plausible for the target; copy the '
            'target label EXACTLY character-for-character from the Devices list (never abbreviate; '
            '"fabric" only for untargeted skills); params must match the hint exactly, no extra keys. '
            'Optional per step: "on_fail" is "fail" (dependents stop, the default) or "continue" (run '
            'independent steps anyway); "needs" lists earlier step ids (["step1"]) for ordering, omit '
            'for a simple sequence. %s Each step is an ACTION a device performs: the target is the '
            'device that ACTS (never the screen, remote or wrist device the owner holds). '
            'Only propose steps whose effect the owner accepts. '
            'Example: {"steps": [{"skill_id": "tv_volume_step", "target": "<EXACT label from Devices>", '
            '"params": {"direction": "down"}}]}. Request: %s\nDevices:\n%s\nUntargeted skills '
            '(target "fabric"): %s\nSkills:\n%s'
            % (MAX_COMPOSED_STEPS, NO_ATOMIC_ROLLBACK, text.strip()[:500],
               '\n'.join(dev_lines), ', '.join(untargeted), '\n'.join(skill_lines)))
    prompt += (' Copy the target label EXACTLY character-for-character from the '
               'Devices list above and NOTHING ELSE: no parentheses, no qualifiers, '
               'no decoration ("Living Room TV (tv)" is WRONG, "Living Room TV" is '
               'right); never shorten or paraphrase it ("watch" is WRONG, '
               '"Smartwatch" is right; "TV" is WRONG, "Android TV" is right). '
               'Never use a device CATEGORY word as the target: tv, watch, pc, '
               'computer and vacuum are WRONG by themselves; only a full label '
               'from the Devices list (or "fabric" for untargeted skills) is right. '
               'Every parameter name shown in the skill hint MUST appear in params '
               'with a correctly typed value; never omit a hinted parameter. If the '
               'request needs a skill, device, capability or effect not covered '
               'above, do NOT guess steps: reply {"outcome": "refusal", "reason": '
               '"<why, <=500 chars>"} with no steps. If exactly two readings match '
               'equally well, reply {"outcome": "clarification", "clarifying_question": '
               '"<one question>"} with no steps. A proposal wraps the steps object '
               'as {"outcome": "proposal", "steps": [...]}.')
    return prompt


def proposal_from_doc(doc):
    """Strictly validate a parsed proposal object (shape and bounds only).

    Skill, target and param validity are per-step compose() verdicts, not
    parse errors: the composer must refuse bad steps openly, not crash.
    """
    steps = doc.get('steps') if isinstance(doc, dict) else None
    if not isinstance(steps, list) or not steps or len(steps) > MAX_COMPOSED_STEPS:
        raise ComposerError('proposal needs steps[1..%d]' % MAX_COMPOSED_STEPS)
    ids = ['step%d' % i for i in range(1, len(steps) + 1)]
    out = []
    for i, (sid, s) in enumerate(zip(ids, steps), 1):
        if not isinstance(s, dict) or set(s) - _PROPOSAL_KEYS:
            raise ComposerError('step %d: only %s allowed' % (i, sorted(_PROPOSAL_KEYS)))
        if not isinstance(s.get('skill_id'), str) or not isinstance(s.get('target'), str):
            raise ComposerError('step %d: skill_id and target must be strings' % i)
        if not isinstance(s.get('params'), dict):
            raise ComposerError('step %d: params must be an object' % i)
        on_fail = s.get('on_fail', 'fail')
        if on_fail not in FAILURE_STRATEGIES:
            raise ComposerError('step %d: on_fail must be fail or continue' % i)
        needs = s.get('needs') or []
        if not isinstance(needs, list) or any(n not in ids[:i - 1] for n in needs):
            raise ComposerError('step %d: needs must name earlier steps only' % i)
        out.append({'id': sid, 'skill_id': s['skill_id'], 'target': s['target'],
                    'params': dict(s['params']), 'on_fail': on_fail, 'needs': list(needs)})
    return {'steps': out}


def proposal_from_reply(reply):
    """Strictly parse model JSON into a proposal. Raises ComposerError.

    Accepts the S4.7 discriminated envelope (a proposal's steps are
    validated; a refusal or clarification raises ComposerError carrying
    the model's own words, so nothing executes) and, for backward
    compatibility, a bare {"steps": [...]} object.
    """
    if not isinstance(reply, str) or not reply.strip() or len(reply) > MAX_REPLY_CHARS:
        raise ComposerError('model reply is empty or oversized')
    try:
        doc = json.loads(reply)
    except ValueError:
        raise ComposerError('model reply is not JSON') from None
    if isinstance(doc, dict) and 'outcome' in doc:
        from ..forge import meta_result
        try:
            outcome, payload, detail, _ = meta_result.parse(
                doc, 'steps', lambda steps: proposal_from_doc({'steps': steps}))
        except meta_result.MetaError as e:
            raise ComposerError(str(e)) from None
        if outcome != meta_result.PROPOSAL:
            verb = 'refused' if outcome == meta_result.REFUSAL else 'needs clarification'
            kind = 'refusal' if outcome == meta_result.REFUSAL else 'clarification'
            code = doc.get('code') if isinstance(doc.get('code'), str) else kind
            remediation = (
                'Answer the clarification question or specify the exact target and parameters.'
                if kind == 'clarification'
                else 'Adjust the request to use available linked devices and supported skills.'
            )
            raise ComposerError(
                'model %s: %s' % (verb, detail),
                code=code,
                kind=kind,
                remediation=remediation,
            )
        return payload
    return proposal_from_doc(doc)


def verification_for(skill_id):
    """Independent verification method for one skill (owner-facing)."""
    s, _ = _skill_spec(skill_id)
    s = s or {}
    if skill_id == 'notify':
        return ('local delivery receipt only; no independent read-back '
                'confirming the recipient viewed the notification')
    if skill_id == 'broadcast':
        return ('local broadcast delivery receipt only; no independent '
                'read-back confirming anyone heard the announcement')
    if s.get('reversibility') == 'EXACT':
        return ('independent read-back equals the target; the before value is '
                'snapshotted for exact restore')
    if skill_id in ('capture_send', 'file_push'):
        return ('hash-verified write; undo by deleting the file on the device')
    if skill_id == 'vacuum_command':
        return ('status read after the command; momentary commands report '
                'verified=null and stay unverified')
    if skill_id in ('tv_volume_step', 'app_launch', 'retro_command', 'pc_run'):
        return ('device receipt only; no independent read-back, so the step '
                'stays unverified unless a later read confirms it')
    if s.get('reversibility') == 'NONE' and s.get('idempotent'):
        return 'receipt evidence from the live read'
    return 'device receipt; independent read-back where the device allows it'


def expected_effect(skill_id, params):
    """Declared expected effect for one step (owner-facing)."""
    s, _ = _skill_spec(skill_id)
    s = s or {}
    plain = s.get('plain', skill_id)
    keys = ', '.join('%s=%s' % (k, params[k]) for k in sorted(params))
    effect = plain + ('' if not keys else ' (%s)' % keys)
    return '%s [reversibility: %s]' % (effect, s.get('reversibility', '?'))


def failure_note(skill_id, on_fail):
    """Failure strategy note: on_fail plus the no-atomic-rollback rule."""
    s, _ = _skill_spec(skill_id)
    rev = (s or {}).get('reversibility')
    cont = ('dependents stop' if on_fail == 'fail'
            else 'independent steps still run; dependents of this step stop')
    if skill_id in LOCAL_NOTIFICATION_SKILLS:
        return ('local notification/broadcast cannot be retracted once sent; '
                + NO_ATOMIC_ROLLBACK + ' On failure: %s.' % cont)
    if rev == 'NONE':
        return 'read-only step, nothing to undo; on failure: %s.' % cont
    if rev == 'EXACT':
        return ('exact restore is available per step through the undo primitive '
                'with a verified read-back, never atomic across steps; on '
                'failure: %s.' % cont)
    return NO_ATOMIC_ROLLBACK + ' On failure: %s.' % cont


def _refuse(step, reason):
    return {'id': step['id'], 'skill_id': step['skill_id'], 'target': step['target'],
            'params': dict(step['params']), 'needs': list(step['needs']),
            'on_fail': step['on_fail'], 'status': 'refused', 'reason': reason,
            'device_key': None, 'route': None, 'authorization': None,
            'expected_effect': None, 'verification_method': None,
            'failure_strategy': None, 'reversibility': None}


def coerce_params(schema, params):
    """One bounded repair: numeric strings -> int where the schema demands
    integer (MI v3; the model emits JSON strings for ints). Value-preserving
    only: full-digit strings, never bools/floats/out-of-shape values.
    Anything else passes through untouched for validate() to refuse."""
    import re
    props = (schema or {}).get('properties') or {}
    out = dict(params or {})
    for name, sub in props.items():
        if not isinstance(sub, dict) or sub.get('type') != 'integer':
            continue
        v = out.get(name)
        if isinstance(v, bool) or not isinstance(v, str):
            continue
        if re.fullmatch(r'-?\d+', v.strip() or ''):
            out[name] = int(v.strip())
    return out


def compose(proposal, devices, router, request_text=None, *, policy=None):
    """Deterministically allow or refuse each proposed step.

    proposal: proposal_from_doc/proposal_from_reply output. devices: live
    snapshot rows ({key, label, category, handles}). router: Router (or a test
    double with skill_routes). request_text: the owner's original request;
    when provided, the intent gate runs once over the admitted steps: a
    REFUSAL-kind verdict converts every allowed step to refused
    (fail-closed: the proposal answers a request nothing may satisfy).
    CLARIFICATION-kind verdicts pass through to per-step consent, which
    judges relevance. The verdict is always returned as result['gate']
    (allow/refused/clarification + code + detail). Never raises for
    per-step problems: every step comes back 'allowed' or 'refused'
    with an open reason.
    """
    from ..runtime import nl_plan
    from ..runtime.primitives import validate, PrimitiveError
    from ..runtime.routing import RouteError
    if not isinstance(proposal, dict) or not isinstance(proposal.get('steps'), list):
        raise ComposerError('proposal must be a validated proposal object')
    if not devices:
        raise ComposerError('no live devices')
    steps = []
    for s in proposal['steps']:
        skill = s.get('skill_id')
        spec, in_routing = _skill_spec(skill)
        if spec is None:
            steps.append(_refuse(s, 'unknown skill %r' % (skill,)))
            continue
        try:
            params = coerce_params(spec['input'], s.get('params') or {})
            validate(spec['input'], params)
            if skill in LOCAL_NOTIFICATION_SKILLS and not in_routing:
                _validate_notification_params(skill, params)
            s = dict(s, params=params)
        except (PrimitiveError, TypeError, ValueError) as e:
            steps.append(_refuse(s, 'invalid params: %s' % e))
            continue
        if skill == 'notify' and s.get('target') == 'fabric':
            if not any(isinstance(d, dict) and d.get('handles') for d in devices):
                steps.append(_refuse(
                    s, 'unverified device: no live linked device for local notification'))
                continue
            label, key, category = 'fabric', 'fabric', 'fabric'
        elif spec['targeted']:
            try:
                label, key, _ = nl_plan.resolve_target(s.get('target'), devices)
            except nl_plan.PlanError as e:
                steps.append(_refuse(s, 'unverified device: %s' % e))
                continue
            dev = next((d for d in devices if d.get('key') == key), {})
            if not dev.get('handles'):
                steps.append(_refuse(s, 'unverified device: %r has no live link' % label))
                continue
            category = dev.get('category')
        else:
            if s.get('target') != 'fabric':
                steps.append(_refuse(s, 'untargeted skill needs target "fabric"'))
                continue
            if skill == 'broadcast' and not any(
                    isinstance(d, dict) and d.get('handles') for d in devices):
                steps.append(_refuse(
                    s, 'unverified device: no live linked device for local broadcast'))
                continue
            label, key, category = 'fabric', 'fabric', 'fabric'
        doc = None
        route_err = None
        try:
            doc = router.skill_routes(skill, None if key == 'fabric' else key)
        except RouteError as e:
            # A failed route check refuses, never admits — but only the
            # router's declared error type. Anything else (TypeError,
            # AttributeError from schema drift or a bad double) is an
            # infrastructure bug and must raise, never masquerade as a refusal.
            route_err = e
        sel = (doc or {}).get('selected_route_id')
        routes_list = (doc or {}).get('routes', [])
        route = next((r for r in routes_list
                      if r.get('route_id') == sel and r.get('state') == 'READY'), None)
        if route is None and not in_routing and skill in LOCAL_NOTIFICATION_SKILLS:
            unknown_err = (
                route_err is None
                or any(tok in str(route_err).lower()
                       for tok in ('unknown', 'not found', 'unregistered'))
            )
            if unknown_err and not routes_list:
                route = {
                    'route_id': 'local:%s:%s' % (skill, key),
                    'state': 'READY',
                    'hops': [{'transport': 'local', 'primitive_id': 'local_%s' % skill}],
                    'operation_id': skill,
                    'evidence': 'local_fabric_delivery',
                }
                doc = {'selection': {'rule': 'local_notification'}}
                route_err = None
        if route_err is not None:
            steps.append(_refuse(s, 'no permitted route: %s' % str(route_err)[:160]))
            continue
        if route is None:
            reasons = sorted({(r.get('reason') or 'unavailable')
                              for r in routes_list})
            steps.append(_refuse(
                s, 'no permitted route (%s)' % (', '.join(reasons) or 'none eligible')))
            continue
        hops = route.get('hops') or []
        consent = spec['consent']
        step_entry = {
            'id': s['id'], 'skill_id': skill, 'target': label,
            'params': dict(s.get('params') or {}), 'needs': list(s.get('needs') or []),
            'on_fail': s.get('on_fail', 'fail'), 'status': 'allowed', 'reason': '',
            'device_key': key, 'device_category': category,
            'route': {'route_id': route['route_id'],
                      'transports': [h.get('transport') for h in hops],
                      'primitive': hops[-1].get('primitive_id') if hops else None,
                      'operation': route.get('operation_id'),
                      'evidence': route.get('evidence'),
                      'rule': (doc.get('selection') or {}).get('rule')},
            'authorization': {'consent': consent, 'approval': consent != 'none',
                              'note': ('owner approves this step before it runs'
                                       if consent != 'none'
                                       else 'read-only, no approval needed')},
            'expected_effect': expected_effect(skill, s.get('params') or {}),
            'verification_method': verification_for(skill),
            'failure_strategy': {'on_fail': s.get('on_fail', 'fail'),
                                 'note': failure_note(skill, s.get('on_fail', 'fail'))},
            'reversibility': spec['reversibility']}
        if isinstance(policy, dict) and isinstance(policy.get('max_steps'), int):
            if len(steps) >= policy['max_steps']:
                steps.append(_refuse(
                    s, 'refused by policy: exceeds max_steps (%d)' % policy['max_steps']))
                continue
        policy_reason = _evaluate_policy(step_entry, policy)
        if policy_reason:
            steps.append(_refuse(s, policy_reason))
            continue
        steps.append(step_entry)
    gate = {'verdict': 'allow', 'code': None, 'detail': None}
    if request_text and any(s['status'] == 'allowed' for s in steps):
        from ..runtime import intent_effect
        admitted = {'steps': [s for s in steps if s['status'] == 'allowed']}
        try:
            intent_effect.check(request_text, admitted, devices)
        except intent_effect.IntentEffectError as e:
            if e.kind == intent_effect.REFUSAL:
                for s in steps:
                    if s['status'] == 'allowed':
                        s['status'] = 'refused'
                        s['reason'] = 'request refused by intent gate: %s' % e.code
                gate = {'verdict': 'refused', 'code': e.code,
                        'detail': e.detail}
            else:
                # CLARIFICATION-kind verdicts pass through deliberately:
                # relevance stays with per-step consent, but the verdict
                # is recorded (never silently dropped) for the bridge.
                gate = {'verdict': 'clarification', 'code': e.code,
                        'detail': e.detail}
    allowed = sum(1 for s in steps if s['status'] == 'allowed')
    out = {'composer_version': COMPOSER_VERSION, 'steps': steps,
           'allowed': allowed, 'refused': len(steps) - allowed,
           'gate': gate,
           'devices': [{'label': d.get('label'), 'category': d.get('category')}
                       for d in devices],
           'rollback': NO_ATOMIC_ROLLBACK}
    if request_text is not None:
        out['request_text'] = request_text
    return out


def _extract_raw_step(step):
    return {
        'id': step.get('id'),
        'skill_id': step.get('skill_id'),
        'target': step.get('target'),
        'params': dict(step.get('params') or {}),
        'on_fail': step.get('on_fail', 'fail'),
        'needs': list(step.get('needs') or []),
    }


def _empty_composed(devices):
    return {
        'composer_version': COMPOSER_VERSION,
        'steps': [],
        'allowed': 0,
        'refused': 0,
        'gate': {'verdict': 'allow', 'code': None, 'detail': None},
        'devices': [{'label': d.get('label'), 'category': d.get('category')}
                    for d in (devices or []) if isinstance(d, dict)],
        'rollback': NO_ATOMIC_ROLLBACK,
    }


def revise_composed(composed, edits, devices, router, *, policy=None):
    """Revise a composed workflow before saving and re-validate via compose().

    Supports editing title, description, step_updates, remove_step_indices and
    reorder_steps. Always rebuilds a clean proposal and runs compose() so
    Router, policy and intent_effect are never bypassed.
    """
    if not isinstance(composed, dict) or not isinstance(composed.get('steps'), list):
        raise ComposerError('composed must be a valid compose() result',
                            code='invalid_composed', kind='invalid_request')
    if not composed['steps']:
        raise ComposerError('composed has no steps to revise',
                            code='empty_steps', kind='invalid_request')
    if edits is None:
        edits = {}
    if not isinstance(edits, dict):
        raise ComposerError('edits must be an object',
                            code='invalid_edits', kind='invalid_request')
    unknown = set(edits) - _REVISION_KEYS
    if unknown:
        raise ComposerError('unknown edit keys: %s' % sorted(unknown),
                            code='invalid_edits', kind='invalid_request')
    title = composed.get('title')
    if 'title' in edits and edits['title'] is not None:
        if not isinstance(edits['title'], str):
            raise ComposerError('title must be a string',
                                code='invalid_edits', kind='invalid_request')
        title = edits['title'].strip()
    description = composed.get('description')
    if 'description' in edits and edits['description'] is not None:
        if not isinstance(edits['description'], str):
            raise ComposerError('description must be a string',
                                code='invalid_edits', kind='invalid_request')
        description = edits['description'].strip()
    working = [(i, _extract_raw_step(s)) for i, s in enumerate(composed['steps'])]
    id_to_pos = {s['id']: i for i, (_, s) in enumerate(working)
                 if isinstance(s.get('id'), str)}
    step_updates = edits.get('step_updates')
    if step_updates is not None:
        pairs = []
        if isinstance(step_updates, dict):
            for key, patch in step_updates.items():
                if isinstance(key, bool):
                    raise ComposerError('invalid step update key',
                                        code='invalid_step_update', kind='invalid_request')
                if isinstance(key, int):
                    pos = key
                elif isinstance(key, str) and key in id_to_pos:
                    pos = id_to_pos[key]
                elif isinstance(key, str) and key.isdigit():
                    pos = int(key)
                else:
                    raise ComposerError('unknown step update key %r' % (key,),
                                        code='invalid_step_update', kind='invalid_request')
                if pos < 0 or pos >= len(working):
                    raise ComposerError('step update index out of range: %d' % pos,
                                        code='invalid_step_update', kind='invalid_request')
                pairs.append((pos, patch))
        elif isinstance(step_updates, list):
            for item in step_updates:
                if not isinstance(item, dict):
                    raise ComposerError('each step update must be an object',
                                        code='invalid_step_update', kind='invalid_request')
                patch = dict(item)
                if 'index' in patch:
                    idx = patch.pop('index')
                    if isinstance(idx, bool) or not isinstance(idx, int):
                        raise ComposerError('step update index must be an integer',
                                            code='invalid_step_update', kind='invalid_request')
                    pos = idx
                elif 'id' in patch:
                    sid = patch.pop('id')
                    if sid not in id_to_pos:
                        raise ComposerError('unknown step id %r' % (sid,),
                                            code='invalid_step_update', kind='invalid_request')
                    pos = id_to_pos[sid]
                else:
                    raise ComposerError('step update list item needs index or id',
                                        code='invalid_step_update', kind='invalid_request')
                if pos < 0 or pos >= len(working):
                    raise ComposerError('step update index out of range: %d' % pos,
                                        code='invalid_step_update', kind='invalid_request')
                pairs.append((pos, patch))
        else:
            raise ComposerError('step_updates must be a dict or list',
                                code='invalid_step_update', kind='invalid_request')
        for pos, patch in pairs:
            if not isinstance(patch, dict) or (set(patch) - _PROPOSAL_KEYS):
                raise ComposerError('step update allows only %s' % sorted(_PROPOSAL_KEYS),
                                    code='invalid_step_update', kind='invalid_request')
            step = working[pos][1]
            if 'skill_id' in patch:
                if not isinstance(patch['skill_id'], str):
                    raise ComposerError('skill_id must be a string',
                                        code='invalid_step_update', kind='invalid_request')
                step['skill_id'] = patch['skill_id']
            if 'target' in patch:
                if not isinstance(patch['target'], str):
                    raise ComposerError('target must be a string',
                                        code='invalid_step_update', kind='invalid_request')
                step['target'] = patch['target']
            if 'params' in patch:
                if not isinstance(patch['params'], dict):
                    raise ComposerError('params must be an object',
                                        code='invalid_step_update', kind='invalid_request')
                step['params'] = dict(patch['params'])
            if 'on_fail' in patch:
                if patch['on_fail'] not in FAILURE_STRATEGIES:
                    raise ComposerError('on_fail must be fail or continue',
                                        code='invalid_step_update', kind='invalid_request')
                step['on_fail'] = patch['on_fail']
            if 'needs' in patch:
                if not isinstance(patch['needs'], list) or not all(
                        isinstance(n, str) for n in patch['needs']):
                    raise ComposerError('needs must be a list of step ids',
                                        code='invalid_step_update', kind='invalid_request')
                step['needs'] = list(patch['needs'])
    remove_indices = edits.get('remove_step_indices')
    if remove_indices is not None:
        if not isinstance(remove_indices, (list, tuple, set)):
            raise ComposerError('remove_step_indices must be a list of indices',
                                code='invalid_remove_index', kind='invalid_request')
        remove_set = set()
        for idx in remove_indices:
            if isinstance(idx, bool) or not isinstance(idx, int):
                raise ComposerError('remove_step_indices entries must be integers',
                                    code='invalid_remove_index', kind='invalid_request')
            if idx < 0 or idx >= len(working):
                raise ComposerError('remove step index out of range: %d' % idx,
                                    code='invalid_remove_index', kind='invalid_request')
            remove_set.add(idx)
        removed_ids = {s['id'] for orig_idx, s in working
                       if orig_idx in remove_set and s.get('id')}
        working = [(orig_idx, s) for orig_idx, s in working
                   if orig_idx not in remove_set]
        if not working:
            raise ComposerError('cannot remove all steps',
                                code='empty_steps', kind='invalid_request')
        for _, s in working:
            s['needs'] = [n for n in s['needs'] if n not in removed_ids]
    reorder = edits.get('reorder_steps')
    if reorder is not None:
        if not isinstance(reorder, (list, tuple)) or len(reorder) != len(working):
            raise ComposerError('reorder_steps must be a permutation of remaining steps',
                                code='invalid_reorder', kind='invalid_request')
        if all(isinstance(x, str) for x in reorder):
            by_id = {s['id']: (orig_idx, s) for orig_idx, s in working}
            if set(reorder) != set(by_id) or len(by_id) != len(working):
                raise ComposerError('reorder_steps ids must match remaining steps',
                                    code='invalid_reorder', kind='invalid_request')
            working = [by_id[sid] for sid in reorder]
        elif all(isinstance(x, int) and not isinstance(x, bool) for x in reorder):
            if set(reorder) == set(range(len(working))):
                working = [working[idx] for idx in reorder]
            else:
                by_orig = {orig_idx: (orig_idx, s) for orig_idx, s in working}
                if set(reorder) != set(by_orig):
                    raise ComposerError('reorder_steps indices must match remaining steps',
                                        code='invalid_reorder', kind='invalid_request')
                working = [by_orig[idx] for idx in reorder]
        else:
            raise ComposerError('reorder_steps must contain integers or step ids',
                                code='invalid_reorder', kind='invalid_request')
    old_to_new = {s['id']: 'step%d' % i for i, (_, s) in enumerate(working, 1)
                  if s.get('id')}
    rebuilt_steps = []
    for _, s in working:
        mapped_needs = [old_to_new.get(n, n) for n in s['needs']]
        rebuilt_steps.append({
            'skill_id': s['skill_id'],
            'target': s['target'],
            'params': dict(s['params']),
            'on_fail': s['on_fail'],
            'needs': mapped_needs,
        })
    proposal = proposal_from_doc({'steps': rebuilt_steps})
    req_text = edits['request_text'] if 'request_text' in edits else composed.get('request_text')
    revised = compose(proposal, devices, router, request_text=req_text, policy=policy)
    if title is not None:
        revised['title'] = title
    if description is not None:
        revised['description'] = description
    revised['revised'] = True
    revised['revision'] = int(composed.get('revision', 0)) + 1
    return revised


def compose_automation(proposal, devices, router, *, triggers=None,
                       conditions=None, name=None, description='',
                       scope='household', owner='owner', timezone_name='UTC',
                       policy=None):
    """Compile {triggers, conditions, steps} into an inactive automation draft.

    The returned draft is ALWAYS inactive (enabled=False, consent_granted=False)
    and carries NO_ATOMIC_ROLLBACK verbatim. Missing, malformed, or refused
    steps are reported openly in draft_errors rather than silently dropped.
    """
    draft_errors = []
    raw_triggers = triggers
    if raw_triggers is None and isinstance(proposal, dict):
        raw_triggers = proposal.get('triggers')
    norm_triggers = []
    if raw_triggers is not None:
        if not isinstance(raw_triggers, list):
            draft_errors.append('triggers must be a list')
        else:
            for i, trig in enumerate(raw_triggers, 1):
                if not isinstance(trig, dict) or not trig:
                    draft_errors.append('trigger %d must be a non-empty object' % i)
                else:
                    norm_triggers.append(dict(trig))
    raw_conditions = conditions
    if raw_conditions is None and isinstance(proposal, dict):
        raw_conditions = proposal.get('conditions')
    norm_conditions = []
    if raw_conditions is not None:
        if not isinstance(raw_conditions, list):
            draft_errors.append('conditions must be a list')
        else:
            for i, cond in enumerate(raw_conditions, 1):
                if not isinstance(cond, dict) or not cond:
                    draft_errors.append('condition %d must be a non-empty object' % i)
                else:
                    norm_conditions.append(dict(cond))
    eff_name = name
    if eff_name is None and isinstance(proposal, dict):
        eff_name = proposal.get('name') or proposal.get('title')
    if not isinstance(eff_name, str) or not eff_name.strip():
        eff_name = 'Untitled automation'
    else:
        eff_name = eff_name.strip()
    eff_desc = description
    if not eff_desc and isinstance(proposal, dict) and isinstance(proposal.get('description'), str):
        eff_desc = proposal['description']
    if not isinstance(eff_desc, str):
        draft_errors.append('description must be a string')
        eff_desc = ''
    else:
        eff_desc = eff_desc.strip()
    if not isinstance(scope, str) or not scope.strip():
        draft_errors.append('scope must be a non-empty string')
        scope_val = 'household'
    else:
        scope_val = scope.strip()
    if not isinstance(owner, str) or not owner.strip():
        draft_errors.append('owner must be a non-empty string')
        owner_val = 'owner'
    else:
        owner_val = owner.strip()
    if not isinstance(timezone_name, str) or not timezone_name.strip():
        draft_errors.append('timezone_name must be a non-empty string')
        tz_val = 'UTC'
    else:
        tz_val = timezone_name.strip()
    raw_steps = proposal.get('steps') if isinstance(proposal, dict) else None
    req_text = proposal.get('request_text') if isinstance(proposal, dict) else None
    composed = _empty_composed(devices)
    if not isinstance(raw_steps, list) or not raw_steps:
        draft_errors.append('missing steps: automation requires at least one step')
    else:
        cleaned_steps = []
        for s in raw_steps:
            if isinstance(s, dict) and 'status' in s and 'skill_id' in s:
                cleaned_steps.append({
                    'skill_id': s.get('skill_id'),
                    'target': s.get('target'),
                    'params': dict(s.get('params') or {}),
                    'on_fail': s.get('on_fail', 'fail'),
                    'needs': list(s.get('needs') or []),
                })
            else:
                cleaned_steps.append(s)
        try:
            validated = proposal_from_doc({'steps': cleaned_steps})
        except ComposerError as e:
            draft_errors.append('invalid steps: %s' % e)
            validated = None
        if validated is not None:
            if not devices:
                draft_errors.append('no live devices')
            else:
                composed = compose(validated, devices, router,
                                   request_text=req_text, policy=policy)
                gate = composed.get('gate') or {}
                if gate.get('verdict') == 'refused':
                    draft_errors.append(
                        'intent gate refused (%s): %s'
                        % (gate.get('code') or 'refused',
                           gate.get('detail') or 'request refused'))
                elif gate.get('verdict') == 'clarification':
                    draft_errors.append(
                        'clarification needed (%s): %s'
                        % (gate.get('code') or 'clarification',
                           gate.get('detail') or 'clarification required'))
                for s in composed.get('steps') or []:
                    if s.get('status') != 'allowed':
                        draft_errors.append(
                            'step %s refused: %s'
                            % (s.get('id', '?'), s.get('reason') or 'refused'))
    return {
        'composer_version': COMPOSER_VERSION,
        'kind': 'automation_draft',
        'status': 'draft',
        'name': eff_name,
        'title': eff_name,
        'description': eff_desc,
        'scope': scope_val,
        'owner': owner_val,
        'timezone': tz_val,
        'timezone_name': tz_val,
        'enabled': False,
        'consent_granted': False,
        'triggers': norm_triggers,
        'conditions': norm_conditions,
        'steps': composed['steps'],
        'allowed': composed['allowed'],
        'refused': composed['refused'],
        'gate': composed['gate'],
        'composed': composed,
        'draft_errors': draft_errors,
        'ready': not draft_errors and composed['allowed'] > 0,
        'rollback': NO_ATOMIC_ROLLBACK,
    }


def to_workflow(composed, now=None):
    """Compile allowed steps into a DAG-engine workflow body.

    Each compiled step carries the route evidence it was composed against
    (route_id, route_evidence, selection_rule), a composition timestamp with
    an expiry (composed_at, expires_at), and a deterministic per-step
    idempotency key. The DAG engine re-resolves routes immediately before
    dispatch and refuses on drift or expiry, so "READY at compose time" can
    never silently become "assumed READY at run time".

    Raises ComposerError when any step was refused (the owner revises the
    proposal instead) or when the result fails DAG validation.
    """
    from ..runtime.workflows import validate_workflow, WorkflowError
    steps = (composed or {}).get('steps') or []
    if not steps:
        raise ComposerError('nothing to compile')
    refused = [(s['id'], s.get('reason', '')) for s in steps if s['status'] != 'allowed']
    if refused:
        raise ComposerError('refused steps need revision: %s'
                            % '; '.join('%s (%s)' % r for r in refused)[:400])
    composed_at = time.time() if now is None else now
    expires_at = composed_at + COMPOSED_TTL_S
    out = []
    for s in steps:
        route = s.get('route') or {}
        key_src = json.dumps({'id': s['id'], 'skill_id': s['skill_id'],
                              'target': s['target'], 'params': s['params'],
                              'route_id': route.get('route_id'),
                              'composed_at': composed_at}, sort_keys=True, default=str)
        out.append({'id': s['id'], 'skill_id': s['skill_id'], 'target': s['target'],
                    'params': dict(s['params']), 'needs': list(s['needs']),
                    'on_fail': s['on_fail'],
                    'approval': bool((s.get('authorization') or {}).get('approval')),
                    'route_id': route.get('route_id'),
                    'route_evidence': route.get('evidence'),
                    'selection_rule': route.get('rule'),
                    'composed_at': composed_at, 'expires_at': expires_at,
                    'idempotency_key': 'idem-' + hashlib.sha256(key_src.encode()).hexdigest()[:32]})
    body = {'consent': True, 'composed_at': composed_at, 'expires_at': expires_at,
            'steps': out}
    try:
        validate_workflow(body)
    except WorkflowError as e:
        raise ComposerError('composed workflow invalid: %s' % e) from None
    return body


def _control_label(label_fn, skill, target_label, device_key):
    default = ('%s on %s' % (skill, target_label or device_key))[:40]
    if label_fn is None:
        return default
    try:
        text = label_fn(skill, target_label)
    except Exception:
        return default
    if not isinstance(text, str):
        return default
    clean = ''.join(ch for ch in text.strip() if ord(ch) >= 32
                    and ch not in '<>').strip()[:40]
    return clean or default


def to_controls(composed, relay_id, label_fn=None):
    """Compile a FULLY-allowed composition into a set_controls body.

    Mirrors to_workflow's fail-closed rule: any refused step aborts the
    whole install (the owner revises instead of silently losing a step).
    Model text never reaches skill/target/params — only sanitized labels.
    The returned body carries NO consent key: the caller adds
    consent:true only after the owner reviews preview[].
    """
    from ..fabric import relay as fabric_relay
    if not isinstance(relay_id, str) or not relay_id:
        raise ComposerError('relay_id must be a non-empty string')
    steps = (composed or {}).get('steps') or []
    if not steps:
        raise ComposerError(
            'nothing to compile: request clarification, install nothing')
    refused = [(s.get('id', '?'), s.get('reason', ''))
               for s in steps if s.get('status') != 'allowed']
    if refused:
        raise ComposerError('refused steps need revision: %s'
                            % '; '.join('%s (%s)' % r for r in refused)[:400])
    if len(steps) > fabric_relay.MAX_CONTROLS:
        raise ComposerError('too many controls: %d > %d'
                            % (len(steps), fabric_relay.MAX_CONTROLS))
    controls, preview = [], []
    for s in steps:
        skill = s.get('skill_id')
        spec, _ = _skill_spec(skill)
        if spec is None:
            raise ComposerError('unknown skill %r' % (skill,))
        key = s.get('device_key')
        if spec['targeted'] and not isinstance(key, str):
            raise ComposerError(
                'targeted skill %r has no verified device' % (skill,))
        target = key if spec['targeted'] else 'fabric'
        label = _control_label(label_fn, skill, s.get('target'), target)
        controls.append({'label': label, 'skill_id': skill, 'target': target,
                         'params': dict(s.get('params') or {})})
        preview.append({'id': s.get('id'), 'label': label, 'skill_id': skill,
                        'target': s.get('target'), 'device_key': target,
                        'expected_effect': s.get('expected_effect', ''),
                        'route_evidence': (s.get('route') or {}).get(
                            'evidence')})
    return {'relay_id': relay_id, 'controls': controls,
            'preview': {'steps': preview, 'refused': []}}


def outcome_of(step_state, receipt):
    """Map one DAG step state + receipt onto a user-facing outcome + note."""
    receipt = receipt or {}
    rstate = receipt.get('state')
    verified = receipt.get('verified') is True
    errors = '; '.join(receipt.get('errors', ()))[:200]
    if rstate == 'REVERTED':
        if verified:
            return 'RESTORED', 'reversible state restored and read back'
        return 'EXECUTED_UNVERIFIED', 'restore attempted but not verified'
    if step_state == 'DENIED' or rstate == 'BLOCKED':
        return 'REFUSED', errors or 'the deterministic engine refused this step'
    if step_state == 'SKIPPED':
        return 'REFUSED', 'the engine did not run this step'
    if rstate == 'VERIFIED' and verified:
        return 'EXECUTED_VERIFIED', 'independent read-back confirmed the effect'
    if step_state == 'TIMEOUT' or rstate in ('TIMEOUT', 'UNKNOWN_TIMEOUT'):
        return 'UNKNOWN', ('outcome unknown: the device may have acted; '
                            'check recovery before retrying')
    if rstate == 'FAILED' or step_state == 'FAILED':
        return 'FAILED', errors or 'the step failed'
    if rstate in ('EXECUTED', 'EXECUTED_UNVERIFIED', 'PARTIAL') or step_state in ('EXECUTED', 'UNVERIFIED'):
        if rstate == 'EXECUTED' and verified:
            return 'EXECUTED_VERIFIED', 'independent read-back confirmed the effect'
        return 'EXECUTED_UNVERIFIED', 'the device acted but no independent read-back confirmed it'
    return 'UNKNOWN', 'the step has no terminal outcome yet'


def summarize(record):
    """User-facing summary of a DAG workflow record: six outcomes + disclaimer."""
    record = record or {}
    verdicts = {'done': 'completed', 'partial': 'completed with unverified steps',
                'failed': 'failed', 'cancelled': 'cancelled',
                'waiting_approval': 'waiting for approval', 'running': 'running'}
    steps = []
    for s in record.get('steps') or []:
        outcome, note = outcome_of(s.get('state'), s.get('receipt'))
        extra = (s.get('note') or '')
        if outcome in ('REFUSED', 'FAILED', 'UNKNOWN') and extra:
            note = '%s (%s)' % (note, extra[:160])
        steps.append({'id': s.get('id'), 'outcome': outcome,
                      'label': OUTCOME_LABELS[outcome], 'note': note})
    counts = {o: sum(1 for s in steps if s['outcome'] == o) for o in OUTCOMES}
    return {'workflow_id': record.get('workflow_id', ''),
            'status': record.get('status', 'unknown'),
            'verdict': verdicts.get(record.get('status'), record.get('status', 'unknown')),
            'steps': steps, 'counts': counts, 'rollback': NO_ATOMIC_ROLLBACK}


def propose_and_compose(text, devices, router, proposer, *, policy=None):
    """Full bridge: grounded prompt -> Meta proposer -> deterministic compose."""
    if not isinstance(text, str) or not text.strip():
        raise ComposerError('empty request', code='empty_request',
                            kind='invalid_request',
                            remediation='Provide a non-empty workflow request.')
    if not devices:
        raise ComposerError('no live devices', code='no_live_devices',
                            kind='unavailable',
                            remediation='Connect at least one live device before composing.')
    prompt = build_prompt(text, devices)
    try:
        res = proposer(prompt)
    except ComposerError:
        raise
    except Exception as e:  # noqa: BLE001 - a dead model is a refusal, never a guess
        raise ComposerError('model unavailable: %s' % e,
                            code='model_unavailable', kind='unavailable',
                            remediation='Retry once the model endpoint is reachable.') from None
    if not isinstance(res, dict) or not res.get('content'):
        raise ComposerError('model returned no usable content',
                            code='empty_reply', kind='invalid_reply',
                            remediation='Retry the request or specify steps explicitly.')
    composed = compose(proposal_from_reply(res['content']), devices, router,
                       request_text=text, policy=policy)
    composed['model_run'] = {'provider': 'meta', 'model': res.get('model_id', 'unknown'),
                             'endpoint': res.get('endpoint', '')}
    composed['reply_sha256'] = hashlib.sha256(res['content'].encode()).hexdigest()
    composed['reply_chars'] = len(res['content'])
    gate = composed.get('gate') or {}
    if gate.get('verdict') == 'refused':
        raise ComposerError(
            'model refused: %s' % gate.get('detail'),
            code=gate.get('code') or 'intent_refused',
            kind='refusal',
            composed=composed,
            remediation='Revise the request or edit/remove refused steps with revise_composed().',
        )
    if gate.get('verdict') == 'clarification':
        raise ComposerError(
            'model needs clarification: %s' % gate.get('detail'),
            code=gate.get('code') or 'clarification_needed',
            kind='clarification',
            composed=composed,
            remediation='Answer the clarification question or specify the exact target and params.',
        )
    return composed


def catalog():
    """User-facing composer catalog: skills, outcomes and the rollback rule."""
    from ..runtime.routing import SKILLS
    return {'composer_version': COMPOSER_VERSION, 'max_steps': MAX_COMPOSED_STEPS,
            'skills': [{'skill_id': sid, 'plain': s.get('plain'),
                        'targeted': s.get('targeted'), 'reversibility': s.get('reversibility'),
                        'consent': s.get('consent'), 'input': s.get('input'),
                        'audience': _skill_audience(sid),
                        'verification': verification_for(sid)}
                       for sid, s in sorted(SKILLS.items())],
            'local_notifications': [
                {'skill_id': sid, 'plain': s.get('plain'),
                 'targeted': s.get('targeted'), 'reversibility': s.get('reversibility'),
                 'consent': s.get('consent'), 'input': s.get('input'),
                 'audience': s.get('audience'),
                 'verification': verification_for(sid)}
                for sid, s in sorted(LOCAL_NOTIFICATION_SKILLS.items())],
            'outcomes': [{'id': o, 'label': OUTCOME_LABELS[o]} for o in OUTCOMES],
            'rollback': NO_ATOMIC_ROLLBACK}
