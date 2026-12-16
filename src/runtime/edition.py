"""Which OpenBridge edition is running: 'full' or 'demo'.

* full: OpenBridge from source, as the owner runs it. OpenBridge's own trained command model (openbridge-intent,
  src/ai/own_model.py) is tried first when it is installed in the owner's Ollama.
* demo: the public downloads (Windows zip, Docker image, one-command installers). Only public, freely available
  models are used: the pinned Llama 3.2 3B from the Ollama library when the owner installed it, otherwise the
  deterministic parser (no model at all). OpenBridge's own trained model is never used, never probed and never
  shipped; the demo sandbox and the offline demo work with no device and no model.

The edition comes from the OB_EDITION environment variable ('demo' or 'full'), else from an EDITION file at the
application root (written by the release builders), else 'full'. Standard library only.
"""
import os
from pathlib import Path

from ._paths import resolve_data

EDITIONS = ('full', 'demo')
ROOT = Path(__file__).resolve().parents[2]
MARKER = resolve_data('EDITION', ROOT)
PUBLIC_MODEL = 'llama3.2:3b-instruct-q4_K_M'
PUBLIC_MODEL_PULL = 'ollama pull llama3.2:3b-instruct-q4_K_M'


def current(environ=None, marker=None):
    """'demo' or 'full' (see the module docstring for the order of the sources)."""
    env = (environ if environ is not None else os.environ).get('OB_EDITION', '').strip().lower()
    if env in EDITIONS:
        return env
    try:
        text = Path(marker or MARKER).read_text(encoding='utf-8').strip().lower()
    except OSError:
        text = ''
    return text if text in EDITIONS else 'full'


def is_demo(environ=None, marker=None):
    return current(environ, marker) == 'demo'


def own_model_allowed(environ=None, marker=None):
    """OpenBridge's own trained command model is a full-edition feature only."""
    return not is_demo(environ, marker)


def describe(environ=None, marker=None):
    """A short, honest description for status lines and `openbridge edition`."""
    if is_demo(environ, marker):
        return {'edition': 'demo',
                'models': 'public models only: ' + PUBLIC_MODEL + ' via Ollama if installed, else no model '
                          '(deterministic parser); OpenBridge\'s own trained model is not included',
                'enable_public_model': PUBLIC_MODEL_PULL,
                'full_edition': 'from source: https://github.com/toskaman/openbridge'}
    return {'edition': 'full',
            'models': "OpenBridge's own command model first when installed, then " + PUBLIC_MODEL,
            'enable_public_model': PUBLIC_MODEL_PULL}
