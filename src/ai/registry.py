"""Fail-closed runtime model registry.

Built-in models are pinned, free and local, served by Ollama on this PC: OpenBridge's own command model
(openbridge-intent, Llama 3.2 3B + an OpenBridge LoRA adapter) and pinned local open-weight SLMs.
Anything else must have been connected explicitly by the owner (src/ai/custom_provider.py);
no paid model is built in and no unknown endpoint is ever called.
"""
import json
import os
from pathlib import Path
from urllib.parse import urlsplit

from ..runtime._paths import resolve_data

META_MODELS={'llama3.2:3b-instruct-q4_K_M','qwen3:8b','qwen2.5:7b','muse-glimmer:30b-q4_K_M'}
OWN_MODELS={'openbridge-intent:latest','openbridge-intent:v4','openbridge-intent:v5','openbridge-intent:v6'}
BUILT_IN_MODELS=META_MODELS|OWN_MODELS
ALLOWED_HOSTS={'127.0.0.1'}
MANIFEST=resolve_data('config/runtime_models.json',Path(__file__).resolve().parents[2])


class RegistryInvalid(ValueError):
    pass


def _allowed_built_in_models():
    models=set(META_MODELS)|set(OWN_MODELS)|set(BUILT_IN_MODELS)
    for env_key in ('OB_SMART_MODEL','OB_GLIMMER_MODEL','OB_FAST_MODEL'):
        val=(os.environ.get(env_key) or '').strip()
        if val:
            models.add(val)
    return models


def load(path=MANIFEST):
    try:data=json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError,ValueError):raise RegistryInvalid('Runtime model manifest unreadable') from None
    calls=data.get('model_calls') if isinstance(data,dict) else None
    if data.get('environment')!='runtime' or not isinstance(calls,list) or not calls:
        raise RegistryInvalid('Runtime model manifest malformed')
    allowed=_allowed_built_in_models()
    for entry in calls:
        model=entry.get('model_id');host=urlsplit(entry.get('endpoint','')).hostname
        if model not in allowed:raise RegistryInvalid(f'Unknown built-in runtime model rejected: {model!r}')
        if host not in ALLOWED_HOSTS:raise RegistryInvalid(f'Unapproved runtime model endpoint rejected: {host!r}')
        if entry.get('execution')!='local':raise RegistryInvalid('Built-in models must run locally')
    return {(e['model_id'],e['endpoint']) for e in calls}


def require(model_id,endpoint,path=MANIFEST,providers_path=None):
    """Accept a pinned built-in local model, or a provider the owner connected by hand."""
    if (model_id,endpoint) in load(path):
        return
    from ..ai import custom_provider
    if custom_provider.declared(model_id,endpoint,providers_path):
        return
    raise RegistryInvalid(f'Model {model_id!r} at {endpoint!r} is not declared (neither built in nor connected by the owner)')
