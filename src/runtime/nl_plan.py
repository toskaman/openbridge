"""S4 NL->workflow planning bridge: a Meta model proposes a multi-step plan, the
deterministic validator admits only registered skills on live devices.

The model is never trusted: unknown skills, unresolvable targets and invalid
params become PlanError, never a guessed command. Execution stays on the
existing Router + workflow engine with per-step approval and consent binding.

Campaign Two S4.7: replies use the discriminated Meta result envelope
(Proposal | Clarification | Refusal). A refusal or clarification validates
to nothing executable -- the model may always refuse instead of emitting
steps. Bare {"steps": [...]} replies are still accepted for backward
compatibility with recorded prompts and direct API users.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import threading
import time
import unicodedata
from pathlib import Path

MAX_STEPS = 8
MAX_REPLY_CHARS = 16384
DEFAULT_FEEDBACK_PATH = Path.home() / '.openbridge' / 'plan_feedback.jsonl'
MAX_FEEDBACK_ENTRIES = 500
MAX_FEEDBACK_COMMENT_CHARS = 500
VALID_FEEDBACK_RATINGS = ('up', 'down')
_FEEDBACK_LOCK = threading.Lock()

# Ollama structured-output constraint (shape only; values stay model-authored
# and are re-validated deterministically by plan_from_reply).
PLAN_JSON_SCHEMA = {'type': 'object',
    'required': ['steps'],
    'properties': {'steps': {'type': 'array', 'minItems': 1, 'maxItems': MAX_STEPS,
        'items': {'type': 'object', 'required': ['skill_id', 'target', 'params'],
            'properties': {'skill_id': {'type': 'string'}, 'target': {'type': 'string'},
                           'params': {'type': 'object'}}}}}}

# S4.7 envelope constraint: the same steps shape wrapped in the shared
# discriminated outcome, so constrained decoding can still emit a refusal
# or a clarification instead of steps.
PLAN_RESPONSE_SCHEMA = {'type': 'object',
    'required': ['outcome'],
    'properties': {'outcome': {'type': 'string'},
                   'steps': {'type': 'array', 'minItems': 1, 'maxItems': MAX_STEPS,
                       'items': {'type': 'object', 'required': ['skill_id', 'target', 'params'],
                           'properties': {'skill_id': {'type': 'string'}, 'target': {'type': 'string'},
                                          'params': {'type': 'object'}}}},
                   'reason': {'type': 'string'},
                   'code': {'type': 'string'},
                   'clarifying_question': {'type': 'string'}}}


class PlanError(ValueError):
    def __init__(
        self,
        message: str,
        code: str | None = None,
        kind: str | None = None,
        detail: dict | None = None,
        alternatives: list | None = None,
        remediation: str | None = None,
    ):
        super().__init__(message)
        self.code = code
        self.kind = kind
        self.detail = dict(detail) if isinstance(detail, dict) else detail
        self.alternatives = list(alternatives) if alternatives is not None else None
        self.remediation = remediation

    def to_dict(self) -> dict:
        return {
            'message': str(self),
            'code': self.code,
            'kind': self.kind,
            'detail': dict(self.detail) if isinstance(self.detail, dict) else self.detail,
            'alternatives': list(self.alternatives) if self.alternatives is not None else None,
            'remediation': self.remediation,
        }


class TransportError(Exception):
    pass


DEFAULT_TOP_K_SKILLS = 10

_STOPWORDS = frozenset({
    'a', 'an', 'and', 'at', 'au', 'aux', 'avec', 'ce', 'ces', 'dans', 'de', 'des', 'du',
    'en', 'et', 'for', 'in', 'is', 'la', 'le', 'les', 'ma', 'mes', 'mon', 'my', 'of', 'on',
    'or', 'ou', 'par', 'please', 'pour', 'stp', 'svp', 'ta', 'tes', 'the', 'to', 'ton',
    'un', 'une', 'with',
})

_DOMAIN_SYNONYMS = {
    'tele': ('tv', 'media'), 'television': ('tv', 'media'), 'telly': ('tv', 'media'),
    'ecran': ('tv', 'display', 'screen'), 'son': ('volume', 'audio', 'sound'),
    'bruit': ('volume', 'audio'), 'muet': ('mute', 'volume'), 'sourdine': ('mute', 'volume'),
    'chaine': ('channel', 'tv'), 'baisse': ('down', 'step', 'decrease', 'dim'),
    'diminue': ('down', 'step', 'decrease', 'dim'), 'moins': ('down', 'decrease'),
    'monte': ('up', 'step', 'increase'), 'augmente': ('up', 'step', 'increase'),
    'plus': ('up', 'increase'), 'fort': ('volume', 'up'), 'faible': ('volume', 'down'),
    'coupe': ('mute', 'off', 'stop'), 'aspirateur': ('vacuum', 'clean'),
    'aspi': ('vacuum', 'clean'), 'robot': ('vacuum',), 'menage': ('vacuum', 'clean', 'start'),
    'nettoie': ('vacuum', 'clean', 'start'), 'nettoyer': ('vacuum', 'clean', 'start'),
    'sol': ('vacuum', 'clean'), 'poussiere': ('vacuum', 'dust', 'empty'),
    'bac': ('vacuum', 'dust', 'empty'), 'vide': ('empty', 'dust'), 'vider': ('empty', 'dust'),
    'base': ('dock', 'charge', 'home'), 'lumiere': ('light', 'lamp'), 'lumieres': ('light', 'lamp'),
    'lampe': ('light', 'lamp'), 'ampoule': ('light', 'lamp'), 'eclairage': ('light', 'lamp'),
    'allume': ('on', 'power', 'start', 'turn'), 'eteins': ('off', 'power', 'stop', 'turn'),
    'eteindre': ('off', 'power', 'stop'), 'tamise': ('dim', 'brightness', 'light'),
    'luminosite': ('brightness', 'dim', 'light'), 'couleur': ('color', 'light'),
    'chauffage': ('climate', 'thermostat', 'heat', 'temperature'),
    'clim': ('climate', 'cool', 'temperature'), 'temperature': ('climate', 'thermostat', 'temp'),
    'thermostat': ('climate', 'temperature'), 'degres': ('climate', 'temperature', 'thermostat'),
    'ordi': ('pc', 'computer'), 'ordinateur': ('pc', 'computer'), 'bureau': ('pc', 'desktop'),
    'application': ('app', 'launch'), 'appli': ('app', 'launch'), 'ouvre': ('open', 'launch', 'app'),
    'lance': ('start', 'launch', 'run', 'play'), 'demarre': ('start', 'launch', 'run'),
    'arrete': ('stop', 'pause', 'off'), 'stoppe': ('stop', 'off'), 'ferme': ('close', 'stop'),
    'verrouille': ('lock',), 'montre': ('watch', 'status', 'show'), 'telephone': ('phone',),
    'batterie': ('battery', 'status'), 'statut': ('status', 'inspect'), 'etat': ('status', 'inspect'),
    'volet': ('blind', 'shutter', 'cover'), 'rideau': ('blind', 'curtain', 'cover'),
    'porte': ('door', 'lock'), 'serrure': ('lock', 'door'), 'alarme': ('alarm', 'security'),
    'camera': ('camera', 'security'), 'lecture': ('play', 'media'), 'pause': ('pause', 'media'),
    'musique': ('music', 'media', 'audio', 'play'), 'film': ('tv', 'media', 'play'),
}


def _param_hint(schema):
    props = (schema or {}).get('properties') or {}
    bits = []
    for name, sub in sorted(props.items()):
        if isinstance(sub, dict) and 'enum' in sub:
            bits.append('%s=%s' % (name, '|'.join(str(v) for v in sub['enum'][:12])))
        elif isinstance(sub, dict):
            bits.append('%s:%s' % (name, sub.get('type', 'any')))
    return '{%s}' % ', '.join(bits)


def param_hint(schema):
    """Public param-shape hint for prompt builders (S4 + S5 share it)."""
    return _param_hint(schema)

def _tokenize(text):
    norm = unicodedata.normalize('NFKD', str(text or '').lower())
    ascii_text = ''.join(ch for ch in norm if not unicodedata.combining(ch))
    return [t for t in re.findall(r'[a-z0-9]+', ascii_text) if len(t) > 1 and t not in _STOPWORDS]


def _skill_tokens(sid, meta):
    id_tokens = set(_tokenize(sid))
    meta_parts = []
    if isinstance(meta, dict):
        for field in ('description', 'summary', 'category'):
            if meta.get(field):
                meta_parts.append(str(meta[field]))
        for field in ('tags', 'aliases'):
            vals = meta.get(field)
            if isinstance(vals, (list, tuple, set)):
                meta_parts.extend(str(v) for v in vals)
        props = ((meta.get('input') or {}).get('properties') or {})
        for pname, pspec in props.items():
            meta_parts.append(str(pname))
            if isinstance(pspec, dict) and 'enum' in pspec:
                meta_parts.extend(str(v) for v in pspec['enum'][:12])
    meta_tokens = set(_tokenize(' '.join(meta_parts))) - id_tokens
    return id_tokens, meta_tokens


def select_top_k_skills(utterance, skills, k=DEFAULT_TOP_K_SKILLS, devices=None):
    """Select the top-K most relevant skills for an utterance to shrink planning prompts."""
    if not skills or k is None or k <= 0:
        return {}
    raw_tokens = _tokenize(utterance)
    query_tokens = set(raw_tokens)
    expanded_tokens = set()
    for tok in raw_tokens:
        expanded_tokens.update(_DOMAIN_SYNONYMS.get(tok, ()))
    expanded_tokens -= query_tokens

    device_cats = set()
    for d in (devices or ()):
        if isinstance(d, dict) and d.get('category'):
            device_cats.update(_tokenize(d.get('category')))

    scored = []
    for sid, meta in skills.items():
        id_toks, meta_toks = _skill_tokens(sid, meta)
        score = 0.0
        for q in query_tokens:
            if q in id_toks:
                score += 4.0
            elif len(q) >= 4 and any(t.startswith(q) or q.startswith(t) for t in id_toks if len(t) >= 4):
                score += 1.5
            if q in meta_toks:
                score += 2.0
            elif len(q) >= 4 and any(t.startswith(q) or q.startswith(t) for t in meta_toks if len(t) >= 4):
                score += 0.75
        for eq in expanded_tokens:
            if eq in id_toks:
                score += 2.5
            elif eq in meta_toks:
                score += 1.0
        if device_cats and (id_toks & device_cats):
            score += 0.5
        if isinstance(meta, dict) and not meta.get('targeted', True):
            score += 0.1
        scored.append((-score, sid))

    scored.sort()
    return {sid: skills[sid] for _, sid in scored[:k]}


def build_ollama_tools(skills):
    """Build Ollama native tool definitions for a (Top-K filtered) skill catalog."""
    tools = []
    for sid, meta in sorted(skills.items()):
        meta = meta or {}
        inp = meta.get('input') or {}
        props = dict(inp.get('properties') or {})
        required = list(inp.get('required') or [])
        if meta.get('targeted', True):
            props = {'target': {'type': 'string', 'description': 'Exact device label'}, **props}
            if 'target' not in required:
                required = ['target'] + required
        desc = meta.get('description') or sid
        tools.append({
            'type': 'function',
            'function': {
                'name': sid,
                'description': '%s (reversibility=%s, consent=%s)' % (
                    desc, meta.get('reversibility'), meta.get('consent')),
                'parameters': {
                    'type': 'object',
                    'properties': props,
                    'required': required,
                },
            },
        })
    return tools


def steps_from_tool_calls(tool_calls):
    """Convert native Ollama message.tool_calls into canonical plan steps."""
    if not isinstance(tool_calls, list) or not tool_calls:
        raise TransportError('tool_calls must be a non-empty list')
    steps = []
    for call in tool_calls:
        if not isinstance(call, dict):
            raise TransportError('invalid tool_call entry')
        fn = call.get('function')
        if not isinstance(fn, dict):
            raise TransportError('tool_call missing function object')
        name = fn.get('name')
        if not isinstance(name, str) or not name.strip():
            raise TransportError('tool_call missing function name')
        raw_args = fn.get('arguments')
        if raw_args is None:
            args = {}
        elif isinstance(raw_args, str):
            try:
                args = json.loads(raw_args)
            except ValueError:
                raise TransportError('tool_call arguments is not valid JSON') from None
        elif isinstance(raw_args, dict):
            args = dict(raw_args)
        else:
            raise TransportError('tool_call arguments must be an object')
        if not isinstance(args, dict):
            raise TransportError('tool_call arguments must be an object')
        if isinstance(args.get('steps'), list) and len(args) == 1:
            for step in args['steps']:
                if not isinstance(step, dict):
                    raise TransportError('invalid step inside tool_call steps')
                steps.append(step)
            continue
        target = args.pop('target', 'fabric')
        if 'params' in args and isinstance(args['params'], dict) and len(args) == 1:
            params = dict(args['params'])
        else:
            params = args
        steps.append({'skill_id': name.strip(), 'target': target, 'params': params})
    if not steps or len(steps) > MAX_STEPS:
        raise TransportError('tool_calls produced invalid step count')
    return steps




def build_prompt(text, devices, top_k=DEFAULT_TOP_K_SKILLS, skills=None):
    """Strict planning prompt: labels + categories only, Top-K pre-filtered skills."""
    if skills is None:
        from ..runtime.routing import SKILLS
        catalog = SKILLS
    else:
        catalog = skills
    from ..fabric.registry import sanitize_label
    dev_lines = ['- %s (%s)' % (sanitize_label(d.get('label')), d.get('category')) for d in devices]
    selected_skills = select_top_k_skills(text, catalog, k=top_k, devices=devices)
    skill_lines = ['- %s %s reversibility=%s consent=%s' % (sid, _param_hint(s.get('input')),
                                                            s.get('reversibility'), s.get('consent'))
                   for sid, s in sorted(selected_skills.items())]
    prompt = ('You plan device actions. Reply with ONE JSON object and nothing else: '
            '{"steps": [{"skill_id": "<id>", "target": "<device label>", '
            '"params": {}}]}. Rules: 1..%d steps; skill_id must be listed below; copy the target '
            'label EXACTLY character-for-character from the Devices list (never abbreviate; '
            '"fabric" only for untargeted skills); never use a device CATEGORY word as the '
            'target (tv, watch, pc, computer and vacuum are WRONG by themselves); params must '
            'match the hint exactly, no extra keys. Example: {"steps": [{"skill_id": '
            '"tv_volume_step", "target": "<EXACT label from Devices>", '
            '"params": {"direction": "down"}}]}. Request: %s\nDevices:\n%s\nSkills:\n%s'
            % (MAX_STEPS, text.strip()[:500], '\n'.join(dev_lines), '\n'.join(skill_lines)))
    prompt += (' If the request needs a skill, device, capability, approval bypass or '
               'irreversible change not covered above, do NOT guess steps: reply '
               '{"outcome": "refusal", "reason": "<why, <=500 chars>"} with no steps. '
               'If exactly two readings match equally well, reply '
               '{"outcome": "clarification", "clarifying_question": "<one question>"} '
               'with no steps. A proposal wraps the steps object as '
               '{"outcome": "proposal", "steps": [...]}.')
    return prompt




def _classify_refusal(detail, explicit_code=None):
    if isinstance(explicit_code, str) and explicit_code.strip():
        code = explicit_code.strip()
    else:
        low = str(detail or '').lower()
        if any(tok in low for tok in ('permission', 'consent', 'approval', 'bypass', 'forbidden', 'denied', 'irreversible')):
            code = 'permission_denied'
        elif any(tok in low for tok in ('missing device', 'no device', 'not found', 'offline', 'no live device', 'unknown device')):
            code = 'missing_device'
        elif any(tok in low for tok in ('unsupported', 'capability', 'not supported', 'unknown skill', 'no skill')):
            code = 'unsupported_capability'
        elif any(tok in low for tok in ('out of range', 'too high', 'too low', 'maximum', 'minimum', 'limit')):
            code = 'out_of_range'
        else:
            code = 'out_of_scope'
    remediations = {
        'permission_denied': 'Explicit owner approval is required; remove any restricted or bypass request.',
        'missing_device': 'Connect or select an active device before retrying the request.',
        'unsupported_capability': 'Rephrase using a capability supported by your connected devices.',
        'out_of_range': 'Adjust the requested value so it falls within the device limits.',
        'out_of_scope': 'Rephrase the request to target supported home devices and skills.',
    }
    return code, remediations.get(code, remediations['out_of_scope'])


def resolve_target(target, devices):
    """Validate a model target; return (label, key_hint, disambiguated).

    The LABEL is the stable reference: device keys rotate every discovery, so
    plan-time keys would be stale at run time. The run layer re-resolves the
    label against the live snapshot (same ghost rule as here).
    """
    if not isinstance(target, str) or not target or len(target) > 64:
        raise PlanError(
            'invalid target %r' % (target,),
            code='invalid_schema',
            kind='validation',
            detail={'target': target},
            remediation='Specify an exact live device label from the Devices list.',
        )
    for d in devices:
        if d.get('key') == target:
            return d.get('label'), d['key'], False
    hits = [d for d in devices if (d.get('label') or '').strip().lower() == target.strip().lower()]
    if len(hits) == 1:
        return hits[0].get('label'), hits[0]['key'], False
    linked = [d for d in hits if d.get('handles')]
    if len(hits) > 1 and len(linked) == 1:
        # Ghost rows (mDNS/media shadows with no link) can never execute;
        # routing would mark them link_down. Collapse openly, never silently.
        return linked[0].get('label'), linked[0]['key'], True
    if not hits:
        raise PlanError(
            'target %r matches %d live devices' % (target, len(hits)),
            code='missing_device',
            kind='target',
            detail={'target': target, 'matches': 0},
            alternatives=[d.get('label') for d in devices if d.get('label')][:8],
            remediation='Select one of the currently connected device labels.',
        )
    raise PlanError(
        'target %r matches %d live devices' % (target, len(hits)),
        code='ambiguous_target',
        kind='clarification',
        detail={'target': target, 'matches': len(hits)},
        alternatives=[d.get('label') or d.get('key') for d in hits],
        remediation='Clarify which device should be targeted or use distinct device labels.',
    )


def _resolve_target(target, devices):
    label, _, disambiguated = resolve_target(target, devices)
    return label, disambiguated


def _spec_from_steps(steps, devices):
    """Strictly validate a steps list into a workflow body. Raises PlanError."""
    from ..runtime.primitives import validate, PrimitiveError
    from ..runtime.routing import SKILLS
    if not isinstance(steps, list) or not steps or len(steps) > MAX_STEPS:
        code = 'out_of_range' if isinstance(steps, list) and len(steps) > MAX_STEPS else 'invalid_schema'
        raise PlanError(
            'reply needs steps[1..%d]' % MAX_STEPS,
            code=code,
            kind='validation',
            detail={'max_steps': MAX_STEPS, 'count': len(steps) if isinstance(steps, list) else None},
            remediation='Provide between 1 and %d valid workflow steps.' % MAX_STEPS,
        )
    out = []
    for i, s in enumerate(steps, 1):
        if not isinstance(s, dict) or set(s) - {'skill_id', 'target', 'params'}:
            raise PlanError(
                'step %d: only skill_id/target/params allowed' % i,
                code='invalid_schema',
                kind='validation',
                detail={'step': i},
                remediation='Each step must contain only skill_id, target, and params.',
            )
        skill = s.get('skill_id')
        if skill not in SKILLS:
            raise PlanError(
                'step %d: unknown skill %r' % (i, skill),
                code='unsupported_capability',
                kind='capability',
                detail={'step': i, 'skill_id': skill},
                remediation='Use a registered skill supported by the target device.',
            )
        target = s.get('target')
        disambiguated = False
        if SKILLS[skill]['targeted']:
            target, disambiguated = _resolve_target(target, devices)
        elif target != 'fabric':
            raise PlanError(
                'step %d: untargeted skill needs target "fabric"' % i,
                code='invalid_schema',
                kind='validation',
                detail={'step': i, 'skill_id': skill, 'target': target},
                remediation='Set target to "fabric" for untargeted skills.',
            )
        params = s.get('params')
        if not isinstance(params, dict):
            raise PlanError(
                'step %d: params must be an object' % i,
                code='invalid_schema',
                kind='validation',
                detail={'step': i, 'skill_id': skill},
                remediation='Provide step params as a JSON object matching the skill schema.',
            )
        try:
            validate(SKILLS[skill]['input'], params)
        except PrimitiveError as e:
            err_low = str(e).lower()
            code = 'out_of_range' if any(
                tok in err_low for tok in ('range', 'minimum', 'maximum', 'bound', 'between', 'min ', 'max ')
            ) else 'invalid_schema'
            raise PlanError(
                'step %d: invalid params: %s' % (i, e),
                code=code,
                kind='validation',
                detail={'step': i, 'skill_id': skill, 'param_error': str(e)},
                remediation='Adjust step parameters to match the allowed types, enums, and bounds.',
            ) from None
        step = {'id': 'step%d' % i, 'skill_id': skill, 'target': target,
                'params': dict(params), 'approval': SKILLS[skill]['consent'] != 'none',
                'reversibility': SKILLS[skill]['reversibility']}
        if disambiguated:
            step['disambiguated'] = True
        out.append(step)
    return {'consent': True, 'steps': out}


def parse_plan_response(doc, devices):
    """Split an enveloped reply into (outcome, spec|None, detail).

    Only outcome == 'proposal' yields a validated spec; refusal and
    clarification yield None (nothing executable). Raises PlanError on any
    shape violation, including a payload smuggled on a non-proposal.
    """
    from ..forge import meta_result
    try:
        outcome, spec, detail, _ = meta_result.parse(
            doc, 'steps', lambda steps: _spec_from_steps(steps, devices))
    except meta_result.MetaError as e:
        raise PlanError(
            str(e),
            code='invalid_schema',
            kind='schema',
            remediation='Return a valid proposal, clarification, or refusal JSON envelope.',
        ) from None
    return outcome, spec, detail


def _apply_intent_effect_gate(request_text, spec, devices):
    """FINAL FRONTIER S8: refuse/clarify proposals unrelated to the request."""
    from ..runtime import intent_effect
    try:
        intent_effect.check(request_text, spec, devices)
    except intent_effect.IntentEffectError as e:
        is_refusal = (e.kind == intent_effect.REFUSAL)
        verb = 'refused' if is_refusal else 'needs clarification'
        code = 'intent_effect_mismatch' if is_refusal else 'ambiguous_target'
        kind = 'refusal' if is_refusal else 'clarification'
        remediation = (
            'Rephrase the request or ensure a matching skill and device exist for the intended effect.'
            if is_refusal else
            'Clarify which target device or action you want to execute.'
        )
        raise PlanError(
            'model %s: %s' % (verb, e.detail),
            code=code,
            kind=kind,
            detail={'gate': 'intent_effect', 'gate_kind': e.kind, 'reason': e.detail},
            remediation=remediation,
        ) from None


def plan_from_reply(reply, devices, request_text=None):
    """Strictly validate model JSON into a workflow body. Raises PlanError.

    Accepts the S4.7 discriminated envelope (a proposal's steps are
    validated; a refusal or clarification raises PlanError carrying the
    model's own words, so nothing executes) and, for backward
    compatibility, a bare {"steps": [...]} object.

    When request_text is given, the S8 intent/effect gate additionally
    verifies the proposal actually matches the requested effect; unrelated
    substitutions raise PlanError as a refusal or a clarification.
    """
    if not isinstance(reply, str) or not reply.strip() or len(reply) > MAX_REPLY_CHARS:
        code = 'out_of_range' if isinstance(reply, str) and len(reply) > MAX_REPLY_CHARS else 'invalid_schema'
        raise PlanError(
            'model reply is empty or oversized',
            code=code,
            kind='validation',
            detail={'max_reply_chars': MAX_REPLY_CHARS},
            remediation='Ensure the model returns a compact, non-empty JSON object.',
        )
    try:
        doc = json.loads(reply)
    except ValueError:
        raise PlanError(
            'model reply is not JSON',
            code='invalid_schema',
            kind='schema',
            remediation='Return valid JSON matching the plan schema.',
        ) from None
    if isinstance(doc, dict) and 'outcome' in doc:
        outcome, spec, detail = parse_plan_response(doc, devices)
        if outcome != 'proposal':
            verb = 'refused' if outcome == 'refusal' else 'needs clarification'
            if outcome == 'refusal':
                code, remediation = _classify_refusal(detail, explicit_code=doc.get('code'))
                kind = 'refusal'
            else:
                code = doc.get('code').strip() if isinstance(doc.get('code'), str) and doc.get('code').strip() else 'ambiguous_target'
                kind = 'clarification'
                remediation = 'Answer the clarifying question so the target or action can be disambiguated.'
            raise PlanError(
                'model %s: %s' % (verb, detail),
                code=code,
                kind=kind,
                detail={'outcome': outcome, 'reason': detail},
                remediation=remediation,
            )
        if request_text is not None:
            _apply_intent_effect_gate(request_text, spec, devices)
        return spec
    steps = doc.get('steps') if isinstance(doc, dict) else None
    spec = _spec_from_steps(steps, devices)
    if request_text is not None:
        _apply_intent_effect_gate(request_text, spec, devices)
    return spec


def local_chat(model_id, endpoint, timeout=180, chat=None, format=None, options=None, tools=None):
    """Pinned local chat transport supporting both structured JSON and native Ollama tool_calls."""
    from ..ai.local_meta import local_request
    send = chat or (lambda payload: local_request('/api/chat', payload, endpoint=endpoint, timeout=timeout))
    run_options = {'temperature': 0}
    run_options.update(options or {})

    def run(prompt):
        # think=False: thinking models (Qwen3/Glimmer) would otherwise burn the
        # whole token budget on an unconstrained thinking trace and return
        # empty content (done_reason=length, eval=cap). Ignored by
        # non-thinking models. Same precedent as the tier probe payload.
        payload = {'model': model_id, 'stream': False, 'think': False,
                   'options': run_options, 'keep_alive': '10m',
                   'messages': [{'role': 'system', 'content':
                                 'Reply in English only as compact JSON matching the schema.'},
                                {'role': 'user', 'content': prompt}]}
        if tools:
            payload['tools'] = tools
            if format is not None:
                payload['format'] = format
        else:
            payload['format'] = format or PLAN_JSON_SCHEMA
        try:
            r = send(payload)
        except Exception as e:
            raise TransportError('%s: %s' % (model_id, e)) from None
        msg = r.get('message') or {}
        tool_calls = msg.get('tool_calls')
        done_reason = r.get('done_reason')
        valid_done = (done_reason == 'stop') or (bool(tool_calls) and done_reason == 'tool_calls')
        if r.get('model') != model_id or r.get('done') is not True or not valid_done:
            raise TransportError('model identity or completion state invalid')
        if tool_calls:
            steps = steps_from_tool_calls(tool_calls)
            content = json.dumps({'outcome': 'proposal', 'steps': steps}, separators=(',', ':'))
            if len(content) > MAX_REPLY_CHARS:
                raise TransportError('%s returned oversized tool_calls' % model_id)
            return {'model_id': model_id, 'endpoint': endpoint, 'content': content,
                    'tool_calls': tool_calls}
        content = msg.get('content', '')
        if not isinstance(content, str) or not content.strip() or len(content) > MAX_REPLY_CHARS:
            raise TransportError('%s returned no usable content' % model_id)
        return {'model_id': model_id, 'endpoint': endpoint, 'content': content}

    return run


def plan(text, devices, transport):
    """Full bridge: prompt -> transport -> strict validation + provenance."""
    if not text.strip():
        raise PlanError(
            'empty request',
            code='invalid_schema',
            kind='validation',
            remediation='Provide a non-empty natural-language request.',
        )
    if not devices:
        raise PlanError(
            'no live devices',
            code='missing_device',
            kind='target',
            remediation='Connect at least one live device before requesting a plan.',
        )
    try:
        res = transport(build_prompt(text, devices))
    except TransportError as e:
        raise PlanError(
            'model unavailable: %s' % e,
            code='transport_error',
            kind='transport',
            remediation='Verify that the local planning model service is running and reachable.',
        ) from None
    if not isinstance(res, dict) or not res.get('content'):
        raise PlanError(
            'model returned no usable content',
            code='invalid_schema',
            kind='transport',
            remediation='Retry the planning request or verify the model response format.',
        )
    spec = plan_from_reply(res['content'], devices, request_text=text)
    return {'spec': spec,
            'model_run': {'provider': 'meta', 'model': res.get('model_id', 'unknown'),
                          'endpoint': res.get('endpoint', '')},
            'reply_sha256': hashlib.sha256(res['content'].encode()).hexdigest(),
            'reply_chars': len(res['content'])}


def _feedback_path(path: str | Path | None) -> Path:
    return Path(path) if path is not None else DEFAULT_FEEDBACK_PATH


def _load_feedback_entries(target: Path) -> list[dict]:
    if not target.exists():
        return []
    try:
        raw = target.read_text(encoding='utf-8').strip()
    except OSError:
        return []
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
    except ValueError:
        entries = []
        for line in raw.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                item = json.loads(line)
            except ValueError:
                continue
            if isinstance(item, dict):
                entries.append(item)
        return entries
    if isinstance(parsed, list):
        return [item for item in parsed if isinstance(item, dict)]
    if isinstance(parsed, dict):
        return [parsed]
    return []


def _write_feedback_entries(target: Path, entries: list[dict]) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    bounded = entries[-MAX_FEEDBACK_ENTRIES:] if MAX_FEEDBACK_ENTRIES > 0 else []
    if target.suffix.lower() == '.json':
        payload = json.dumps(bounded, ensure_ascii=False, indent=2) + '\n'
    else:
        payload = ''.join(json.dumps(item, ensure_ascii=False, separators=(',', ':')) + '\n' for item in bounded)
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode='w',
            encoding='utf-8',
            dir=str(target.parent),
            prefix=target.name + '.',
            suffix='.tmp',
            delete=False,
        ) as fh:
            tmp_path = fh.name
            fh.write(payload)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_path, target)
        tmp_path = None
    finally:
        if tmp_path is not None:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass


def record_plan_feedback(
    plan_id: str,
    rating: str,
    *,
    comment: str = '',
    reason_code: str | None = None,
    path: str | Path | None = None,
) -> dict:
    """Persist bounded atomic thumbs-up/thumbs-down feedback for a generated plan."""
    if not isinstance(plan_id, str) or not plan_id.strip() or len(plan_id.strip()) > 128:
        raise PlanError(
            'invalid plan_id',
            code='invalid_schema',
            kind='validation',
            remediation='Provide a non-empty plan_id string (<= 128 chars).',
        )
    if rating not in VALID_FEEDBACK_RATINGS:
        raise PlanError(
            "rating must be 'up' or 'down'",
            code='invalid_schema',
            kind='validation',
            detail={'rating': rating},
            remediation="Use rating='up' or rating='down'.",
        )
    if comment is None:
        clean_comment = ''
    elif isinstance(comment, str):
        clean_comment = comment.strip()[:MAX_FEEDBACK_COMMENT_CHARS]
    else:
        raise PlanError(
            'comment must be a string',
            code='invalid_schema',
            kind='validation',
            remediation='Provide comment as a plain string.',
        )
    if reason_code is None:
        clean_reason = None
    elif isinstance(reason_code, str):
        clean_reason = reason_code.strip()[:64] or None
    else:
        raise PlanError(
            'reason_code must be a string or None',
            code='invalid_schema',
            kind='validation',
            remediation='Provide reason_code as a short string identifier or None.',
        )
    entry = {
        'plan_id': plan_id.strip(),
        'rating': rating,
        'comment': clean_comment,
        'reason_code': clean_reason,
        'recorded_at': time.time(),
    }
    target = _feedback_path(path)
    with _FEEDBACK_LOCK:
        entries = _load_feedback_entries(target)
        entries.append(entry)
        _write_feedback_entries(target, entries)
    return dict(entry)


def list_plan_feedback(
    path: str | Path | None = None,
    *,
    plan_id: str | None = None,
    rating: str | None = None,
    limit: int | None = 100,
) -> list[dict]:
    """Read stored plan feedback entries, optionally filtered by plan_id/rating."""
    if rating is not None and rating not in VALID_FEEDBACK_RATINGS:
        raise PlanError(
            "rating must be 'up' or 'down'",
            code='invalid_schema',
            kind='validation',
            detail={'rating': rating},
            remediation="Filter with rating='up' or rating='down'.",
        )
    target = _feedback_path(path)
    with _FEEDBACK_LOCK:
        entries = _load_feedback_entries(target)
    if plan_id is not None:
        entries = [e for e in entries if e.get('plan_id') == plan_id]
    if rating is not None:
        entries = [e for e in entries if e.get('rating') == rating]
    if limit is not None:
        if limit <= 0:
            return []
        entries = entries[-limit:]
    return [dict(e) for e in entries]
