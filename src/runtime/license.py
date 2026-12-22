"""Offline-capable signed license engine (Ed25519 with explicit HMAC-SHA256 fallback).

Token format:
    OB1.<payload_b64url>.<sig_b64url>

Payload JSON schema:
    {
        "tier": "community" | "pro" | "enterprise" | "oem",
        "features": ["rbac", ...],
        "max_nodes": 10,
        "exp": 1900000000,
        "customer_id": "cust_123",
        "license_id": "lic_123"
    }
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

try:
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ed25519

    HAS_CRYPTOGRAPHY = True
except ImportError:  # pragma: no cover
    InvalidSignature = Exception
    serialization = None
    ed25519 = None
    HAS_CRYPTOGRAPHY = False

TOKEN_PREFIX = 'OB1'
TIERS = ('community', 'pro', 'enterprise', 'oem')
DEFAULT_PUBLIC_KEY_PEM: bytes | None = None


class LicenseError(ValueError):
    """Raised when a license token is malformed, invalid, or expired."""


@dataclass(frozen=True)
class License:
    tier: str
    features: tuple[str, ...]
    max_nodes: int
    exp: int
    customer_id: str
    license_id: str
    algorithm: str = 'ed25519'

    def is_expired(self, now: float | None = None) -> bool:
        current_ts = time.time() if now is None else now
        return current_ts >= self.exp

    def has_feature(self, feature: str, now: float | None = None) -> bool:
        if self.is_expired(now):
            return False
        return feature in self.features

    def to_dict(self) -> dict[str, Any]:
        return {
            'tier': self.tier,
            'features': list(self.features),
            'max_nodes': self.max_nodes,
            'exp': self.exp,
            'customer_id': self.customer_id,
            'license_id': self.license_id,
        }


def _to_bytes(value: bytes | str) -> bytes:
    return value if isinstance(value, bytes) else value.encode('utf-8')


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b'=').decode('ascii')


def _b64url_decode(segment: str) -> bytes:
    if not segment:
        raise LicenseError('Empty base64url segment')
    try:
        raw = segment.encode('ascii')
        padded = raw + b'=' * (-len(raw) % 4)
        return base64.urlsafe_b64decode(padded)
    except (UnicodeEncodeError, ValueError, binascii.Error) as exc:
        raise LicenseError('Invalid base64url encoding') from exc


def _validate_payload(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, Mapping):
        raise LicenseError('License payload must be a JSON object')

    tier = payload.get('tier')
    if not isinstance(tier, str) or tier not in TIERS:
        raise LicenseError(f'Invalid license tier: {tier!r}')

    features = payload.get('features')
    if not isinstance(features, (list, tuple)) or not all(isinstance(f, str) and f for f in features):
        raise LicenseError('License features must be a list of non-empty strings')

    max_nodes = payload.get('max_nodes')
    if isinstance(max_nodes, bool) or not isinstance(max_nodes, int) or max_nodes < 1:
        raise LicenseError('License max_nodes must be an integer >= 1')

    exp = payload.get('exp')
    if isinstance(exp, bool) or not isinstance(exp, (int, float)) or exp <= 0:
        raise LicenseError('License exp must be a positive UTC timestamp')

    customer_id = payload.get('customer_id')
    if not isinstance(customer_id, str) or not customer_id.strip():
        raise LicenseError('License customer_id must be a non-empty string')

    license_id = payload.get('license_id')
    if not isinstance(license_id, str) or not license_id.strip():
        raise LicenseError('License license_id must be a non-empty string')

    return {
        'tier': tier,
        'features': list(dict.fromkeys(features)),
        'max_nodes': max_nodes,
        'exp': int(exp),
        'customer_id': customer_id.strip(),
        'license_id': license_id.strip(),
    }


def _resolve_verification_key(
    public_key_pem: bytes | str | None,
    hmac_secret: bytes | str | None,
    environ: Mapping[str, str] | None,
) -> tuple[str, bytes]:
    if public_key_pem is not None:
        return ('ed25519', _to_bytes(public_key_pem))
    if hmac_secret is not None:
        return ('hmac-sha256', _to_bytes(hmac_secret))

    env = os.environ if environ is None else environ
    env_pub = env.get('OPENBRIDGE_LICENSE_PUBLIC_KEY', '').strip()
    if env_pub:
        if env_pub.startswith('-----BEGIN'):
            return ('ed25519', env_pub.encode('utf-8'))
        pub_path = Path(env_pub)
        try:
            if pub_path.is_file():
                return ('ed25519', pub_path.read_bytes())
        except OSError as exc:
            raise LicenseError('Failed to read OPENBRIDGE_LICENSE_PUBLIC_KEY file') from exc
        raise LicenseError('Invalid OPENBRIDGE_LICENSE_PUBLIC_KEY value')

    if DEFAULT_PUBLIC_KEY_PEM is not None:
        return ('ed25519', _to_bytes(DEFAULT_PUBLIC_KEY_PEM))

    env_hmac = env.get('OPENBRIDGE_LICENSE_HMAC_SECRET', '').strip()
    if env_hmac:
        return ('hmac-sha256', env_hmac.encode('utf-8'))

    raise LicenseError('No verification key configured')


def generate_keypair() -> tuple[bytes, bytes]:
    """Generate an Ed25519 (private_key_pem, public_key_pem) pair."""
    if not HAS_CRYPTOGRAPHY:
        raise RuntimeError('cryptography is required to generate Ed25519 keys')
    private_key = ed25519.Ed25519PrivateKey.generate()
    private_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    public_pem = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    return private_pem, public_pem


def sign_license(
    payload: Mapping[str, Any],
    private_key_pem: bytes | str | None = None,
    *,
    hmac_secret: bytes | str | None = None,
) -> str:
    """Encode and sign a license payload into an OB1.<payload>.<sig> token."""
    normalized = _validate_payload(payload)
    payload_bytes = json.dumps(normalized, separators=(',', ':'), sort_keys=True).encode('utf-8')
    payload_b64 = _b64url_encode(payload_bytes)
    signing_input = f'{TOKEN_PREFIX}.{payload_b64}'.encode('ascii')

    if private_key_pem is not None:
        if not HAS_CRYPTOGRAPHY:
            raise LicenseError('cryptography package is required for Ed25519 signing')
        try:
            key = serialization.load_pem_private_key(_to_bytes(private_key_pem), password=None)
        except Exception as exc:
            raise LicenseError('Invalid Ed25519 private key') from exc
        if not isinstance(key, ed25519.Ed25519PrivateKey):
            raise LicenseError('Private key must be Ed25519')
        signature = key.sign(signing_input)
    elif hmac_secret is not None:
        signature = hmac.new(_to_bytes(hmac_secret), signing_input, hashlib.sha256).digest()
    else:
        raise LicenseError('Either private_key_pem or hmac_secret is required')

    return f'{TOKEN_PREFIX}.{payload_b64}.{_b64url_encode(signature)}'


def verify_license(
    token: str,
    public_key_pem: bytes | str | None = None,
    *,
    hmac_secret: bytes | str | None = None,
    now: float | None = None,
    environ: Mapping[str, str] | None = None,
) -> License:
    """Verify an OB1 license token 100% offline. Raises LicenseError on failure."""
    if not isinstance(token, str) or not token.strip():
        raise LicenseError('License token must be a non-empty string')

    parts = token.strip().split('.')
    if len(parts) != 3 or parts[0] != TOKEN_PREFIX:
        raise LicenseError('Malformed license token format')

    _, payload_b64, sig_b64 = parts
    signing_input = f'{TOKEN_PREFIX}.{payload_b64}'.encode('ascii')
    signature = _b64url_decode(sig_b64)

    algorithm, key_bytes = _resolve_verification_key(public_key_pem, hmac_secret, environ)
    if algorithm == 'ed25519':
        if not HAS_CRYPTOGRAPHY:
            raise LicenseError('cryptography package is required for Ed25519 verification')
        try:
            pub = serialization.load_pem_public_key(key_bytes)
        except Exception as exc:
            raise LicenseError('Invalid Ed25519 public key') from exc
        if not isinstance(pub, ed25519.Ed25519PublicKey):
            raise LicenseError('Public key must be Ed25519')
        try:
            pub.verify(signature, signing_input)
        except (InvalidSignature, ValueError) as exc:
            raise LicenseError('Invalid Ed25519 license signature') from exc
    else:
        expected = hmac.new(key_bytes, signing_input, hashlib.sha256).digest()
        if not hmac.compare_digest(expected, signature):
            raise LicenseError('Invalid HMAC license signature')

    try:
        raw_payload = json.loads(_b64url_decode(payload_b64).decode('utf-8'))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise LicenseError('Invalid license payload JSON') from exc

    normalized = _validate_payload(raw_payload)
    lic = License(
        tier=normalized['tier'],
        features=tuple(normalized['features']),
        max_nodes=normalized['max_nodes'],
        exp=normalized['exp'],
        customer_id=normalized['customer_id'],
        license_id=normalized['license_id'],
        algorithm=algorithm,
    )
    if lic.is_expired(now):
        raise LicenseError('License has expired')
    return lic


def license_path(
    environ: Mapping[str, str] | None = None,
    path: str | os.PathLike[str] | None = None,
) -> Path:
    """Resolve the local license file path."""
    if path is not None:
        return Path(path)
    env = os.environ if environ is None else environ
    explicit = env.get('OPENBRIDGE_LICENSE_PATH', '').strip()
    if explicit:
        return Path(explicit)
    data_dir = env.get('OPENBRIDGE_DATA_DIR', '').strip()
    if data_dir:
        return Path(data_dir) / 'license.key'
    return Path.home() / '.openbridge' / 'license.key'


def activate_license(
    token: str,
    *,
    public_key_pem: bytes | str | None = None,
    hmac_secret: bytes | str | None = None,
    environ: Mapping[str, str] | None = None,
    path: str | os.PathLike[str] | None = None,
    now: float | None = None,
) -> License:
    """Verify and persist a license token into the local store."""
    cleaned = token.strip() if isinstance(token, str) else ''
    lic = verify_license(
        cleaned,
        public_key_pem=public_key_pem,
        hmac_secret=hmac_secret,
        now=now,
        environ=environ,
    )
    dest = license_path(environ=environ, path=path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(cleaned + '\n', encoding='utf-8')
    try:
        os.chmod(dest, 0o600)
    except OSError:
        pass
    return lic


def current_license(
    *,
    public_key_pem: bytes | str | None = None,
    hmac_secret: bytes | str | None = None,
    environ: Mapping[str, str] | None = None,
    path: str | os.PathLike[str] | None = None,
    now: float | None = None,
) -> License | None:
    """Load and verify the active local license. Fails closed (returns None) on any error."""
    dest = license_path(environ=environ, path=path)
    try:
        raw = dest.read_text(encoding='utf-8').strip()
    except OSError:
        return None
    if not raw:
        return None
    try:
        return verify_license(
            raw,
            public_key_pem=public_key_pem,
            hmac_secret=hmac_secret,
            now=now,
            environ=environ,
        )
    except LicenseError:
        return None


def has_feature(
    feature: str,
    *,
    public_key_pem: bytes | str | None = None,
    hmac_secret: bytes | str | None = None,
    environ: Mapping[str, str] | None = None,
    path: str | os.PathLike[str] | None = None,
    now: float | None = None,
) -> bool:
    """Return True only when an active, valid, unexpired license grants `feature`."""
    lic = current_license(
        public_key_pem=public_key_pem,
        hmac_secret=hmac_secret,
        environ=environ,
        path=path,
        now=now,
    )
    if lic is None:
        return False
    return lic.has_feature(feature, now=now)
