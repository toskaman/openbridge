"""Model tiers with auditable AUTO routing.

Tiers: LOCAL-FAST (Llama 3.2 3B), LOCAL-QUALITY (Qwen3 8B / configurable local SLM via
OB_SMART_MODEL or OB_GLIMMER_MODEL), CUSTOM (a model or API the owner connected by hand,
see src/ai/custom_provider.py), AUTO (auditable, privacy-gated).
No paid model is built in. An explicit tier never reroutes: missing availability raises instead
of silently switching. A CUSTOM provider that is not on this PC needs explicit consent
(``needs_cloud_consent``: the request would leave the PC). Reasons never carry user text.
"""
import os
from ..ai.local_meta import MODEL_ID as LLAMA_ID
from ..ai.glimmer import (
    DEFAULT_OLLAMA_ENDPOINT,
    GLIMMER_ID,
    resolve_ollama_endpoint,
    resolve_smart_model,
)

TIERS = ('LOCAL-FAST', 'LOCAL-QUALITY', 'CUSTOM', 'AUTO')
TIER_MODELS = {'LOCAL-FAST': LLAMA_ID, 'LOCAL-QUALITY': GLIMMER_ID}
COMPLEX_TASKS = {'orchestration', 'synthesis', 'diagnosis', 'planning'}


class RoutingError(ValueError):
    pass


def tier_model(tier, env=None):
    """Resolve the active built-in model id for a local tier, honoring env overrides."""
    if tier == 'LOCAL-QUALITY':
        return resolve_smart_model(env)
    if tier == 'LOCAL-FAST':
        source = os.environ if env is None else env
        override = (source.get('OB_FAST_MODEL') or '').strip()
        return override or TIER_MODELS['LOCAL-FAST']
    return TIER_MODELS[tier]


def ollama_endpoint(env=None):
    """Return the unified local Ollama endpoint (default http://127.0.0.1:11434)."""
    return resolve_ollama_endpoint(env)


def _reasons(tier, task, availability, privacy):
    return ['task_class=%s' % ('complex' if task in COMPLEX_TASKS else 'simple'),
            'tier=%s' % tier, 'privacy=%s' % privacy,
            'local_fast=%s' % bool(availability.get('local_fast')),
            'local_quality=%s' % bool(availability.get('local_quality')),
            'custom=%s' % bool(availability.get('custom'))]


def _decision(tier, task, availability, privacy):
    if tier == 'CUSTOM':
        model = availability.get('custom_model')
        remote = availability.get('custom_execution', 'remote') != 'local'
    else:
        model, remote = tier_model(tier), False
    return {'tier': tier, 'model_id': model, 'needs_cloud_consent': remote,
            'reasons': _reasons(tier, task, availability, privacy)}


def route(tier, task, availability, privacy='local-only', user_text=''):
    if tier not in TIERS:
        raise RoutingError('Unknown tier: %r' % (tier,))
    if tier == 'AUTO':
        return _auto(task, availability, privacy)
    key = {'LOCAL-FAST': 'local_fast', 'LOCAL-QUALITY': 'local_quality', 'CUSTOM': 'custom'}[tier]
    if not availability.get(key):
        code = 'CUSTOM_PROVIDER_MISSING' if tier == 'CUSTOM' else 'MODEL_NOT_FOUND'
        raise RoutingError('%s: no model available for explicit tier %s' % (code, tier))
    return _decision(tier, task, availability, privacy)


def _custom_allowed(availability, privacy):
    if not availability.get('custom'):
        return False
    return availability.get('custom_execution') == 'local' or privacy == 'allow-cloud'


def _auto(task, availability, privacy):
    if task in COMPLEX_TASKS and availability.get('local_quality'):
        tier = 'LOCAL-QUALITY'
    elif task in COMPLEX_TASKS and _custom_allowed(availability, privacy):
        tier = 'CUSTOM'
    elif availability.get('local_fast'):
        tier = 'LOCAL-FAST'
    elif availability.get('local_quality'):
        tier = 'LOCAL-QUALITY'
    elif _custom_allowed(availability, privacy):
        tier = 'CUSTOM'
    else:
        raise RoutingError('MODEL_NOT_FOUND: no tier available under privacy=%s' % privacy)
    return _decision(tier, task, availability, privacy)
