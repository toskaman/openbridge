"""Pinned Meta Muse Glimmer (open weights) on a private local Ollama service with GPU/CPU offload. No cloud fallback."""
import os

from ..ai.local_meta import LocalMetaBroker

GLIMMER_ID='muse-glimmer:30b-q4_K_M'
GLIMMER_DIGEST='de878ce33ad81d060001db1469a02eebe4d86f0ad58cfe52dc062fdcbe4464c1'  # Verified 2026-10-26: equals sha256 of the official registry manifest for 30b-q4_K_M.
GLIMMER_ENDPOINT='http://127.0.0.1:11438'

# Env-override helpers for the general local Ollama service and smart-model
# selection (used by the router/nl_router/own-model paths). The smart-model
# default is the non-OOM SLM below; GlimmerBroker itself stays pinned to
# GLIMMER_ID/GLIMMER_ENDPOINT above and never leaves its private endpoint.
DEFAULT_SMART_MODEL = 'qwen3:8b'
RECOMMENDED_SMART_MODELS = ('qwen3:8b', 'qwen2.5:7b')
DEFAULT_OLLAMA_PORT = 11434
DEFAULT_OLLAMA_ENDPOINT = 'http://127.0.0.1:%d' % DEFAULT_OLLAMA_PORT


def resolve_smart_model(env=None):
    """Resolve the smart-model id with OB_SMART_MODEL / OB_GLIMMER_MODEL overrides (default: qwen3:8b)."""
    source = os.environ if env is None else env
    for key in ('OB_SMART_MODEL', 'OB_GLIMMER_MODEL'):
        value = (source.get(key) or '').strip()
        if value:
            return value
    return DEFAULT_SMART_MODEL


def resolve_ollama_endpoint(env=None):
    """Resolve the general local Ollama endpoint (default http://127.0.0.1:11434), preserving env overrides."""
    source = os.environ if env is None else env
    explicit = (source.get('OB_OLLAMA_ENDPOINT') or '').strip()
    if explicit:
        return explicit.rstrip('/')
    host = (source.get('OLLAMA_HOST') or '').strip()
    if host:
        host = host.rstrip('/')
        if host.startswith(('http://', 'https://')):
            return host
        if host.startswith(':'):
            return 'http://127.0.0.1%s' % host
        if ':' in host:
            return 'http://%s' % host
        return 'http://%s:%d' % (host, DEFAULT_OLLAMA_PORT)
    port = (source.get('OB_OLLAMA_PORT') or '').strip()
    if port.isdigit():
        return 'http://127.0.0.1:%s' % port
    return DEFAULT_OLLAMA_ENDPOINT


class GlimmerBroker(LocalMetaBroker):
    model_id=GLIMMER_ID
    model_digest=GLIMMER_DIGEST
    endpoint=GLIMMER_ENDPOINT
    provider='Ollama local GPU/CPU offload'
    options={'temperature':0,'num_ctx':4096,'num_predict':512}
    extra={'think':False}
    timeout=300
