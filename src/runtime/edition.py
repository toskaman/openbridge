"""OpenBridge commercial editions and offline license-backed entitlements.

Supported editions: 'community', 'pro', 'enterprise', 'oem', 'full', 'demo'.

* community / full: full local capabilities including OpenBridge's own command model (no local throttling).
* pro / enterprise / oem: commercial tiers adding relay, fleet OTA, RBAC, SIEM audit, and OEM SDK entitlements.
* demo: explicit compatibility alias restricting models to public Ollama models / deterministic parser only.

Resolution priority:
    active valid license (`license.current_license()`) -> `OB_EDITION` -> `EDITION` file -> 'full'.
"""
import os
from pathlib import Path

from ._paths import resolve_data
from . import license as ob_license


EDITIONS = ('community', 'pro', 'enterprise', 'oem', 'full', 'demo')
DEFAULT_EDITION = 'full'
ROOT = Path(__file__).resolve().parents[2]
MARKER = resolve_data('EDITION', ROOT)
PUBLIC_MODEL = 'llama3.2:3b-instruct-q4_K_M'
PUBLIC_MODEL_PULL = 'ollama pull llama3.2:3b-instruct-q4_K_M'

ENTITLEMENT_KEYS = ('rbac', 'siem_audit', 'fleet_ota', 'cloud_relay', 'oem_sdk', 'own_model')

TIER_ENTITLEMENTS = {
    'demo': {
        'rbac': False,
        'siem_audit': False,
        'fleet_ota': False,
        'cloud_relay': False,
        'oem_sdk': False,
        'own_model': False,
    },
    'community': {
        'rbac': False,
        'siem_audit': False,
        'fleet_ota': False,
        'cloud_relay': False,
        'oem_sdk': False,
        'own_model': True,
    },
    'full': {
        'rbac': False,
        'siem_audit': False,
        'fleet_ota': False,
        'cloud_relay': False,
        'oem_sdk': False,
        'own_model': True,
    },
    'pro': {
        'rbac': False,
        'siem_audit': False,
        'fleet_ota': True,
        'cloud_relay': True,
        'oem_sdk': False,
        'own_model': True,
    },
    'enterprise': {
        'rbac': True,
        'siem_audit': True,
        'fleet_ota': True,
        'cloud_relay': True,
        'oem_sdk': False,
        'own_model': True,
    },
    'oem': {
        'rbac': True,
        'siem_audit': True,
        'fleet_ota': True,
        'cloud_relay': True,
        'oem_sdk': True,
        'own_model': True,
    },
}


def current(environ=None, marker=None, *, license_path=None, public_key_pem=None, hmac_secret=None, now=None):
    """Resolve active edition: valid license -> OB_EDITION -> EDITION marker -> 'full'."""
    env = os.environ if environ is None else environ
    lic = ob_license.current_license(
        public_key_pem=public_key_pem,
        hmac_secret=hmac_secret,
        environ=env,
        path=license_path,
        now=now,
    )
    if lic is not None and lic.tier in EDITIONS:
        return lic.tier

    raw_env = env.get('OB_EDITION', '').strip().lower()
    if raw_env in EDITIONS:
        return raw_env

    try:
        text = Path(marker or MARKER).read_text(encoding='utf-8').strip().lower()
    except OSError:
        text = ''
    return text if text in EDITIONS else DEFAULT_EDITION


def is_demo(environ=None, marker=None):
    return current(environ, marker) == 'demo'


def own_model_allowed(environ=None, marker=None):
    """OpenBridge's own trained command model is allowed on all editions except explicit 'demo'."""
    return not is_demo(environ, marker)


def entitlements(
    environ=None,
    marker=None,
    *,
    tier=None,
    license_path=None,
    public_key_pem=None,
    hmac_secret=None,
    now=None,
):
    """Return feature entitlements dict for the active or requested edition tier."""
    if tier is not None:
        resolved = tier.strip().lower() if isinstance(tier, str) else ''
        if resolved not in TIER_ENTITLEMENTS:
            resolved = DEFAULT_EDITION
        return dict(TIER_ENTITLEMENTS[resolved])

    env = os.environ if environ is None else environ
    lic = ob_license.current_license(
        public_key_pem=public_key_pem,
        hmac_secret=hmac_secret,
        environ=env,
        path=license_path,
        now=now,
    )
    resolved = current(
        env,
        marker,
        license_path=license_path,
        public_key_pem=public_key_pem,
        hmac_secret=hmac_secret,
        now=now,
    )
    rights = dict(TIER_ENTITLEMENTS[resolved])
    if lic is not None:
        for feature in lic.features:
            if feature in rights:
                rights[feature] = True
    return rights


def describe(environ=None, marker=None):
    """A short, honest description for status lines and `openbridge edition`."""
    ed = current(environ, marker)
    if ed == 'demo':
        return {'edition': 'demo',
                'models': 'public models only: ' + PUBLIC_MODEL + ' via Ollama if installed, else no model '
                          '(deterministic parser); OpenBridge\'s own trained model is not included',
                'enable_public_model': PUBLIC_MODEL_PULL,
                'full_edition': 'from source: https://github.com/toskaman/openbridge'}
    return {'edition': ed,
            'models': "OpenBridge's own command model first when installed, then " + PUBLIC_MODEL,
            'enable_public_model': PUBLIC_MODEL_PULL}
