from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Optional, Sequence

try:
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ed25519, padding, rsa

    HAS_CRYPTOGRAPHY = True
except ImportError:  # pragma: no cover - optional dependency
    HAS_CRYPTOGRAPHY = False
    InvalidSignature = Exception  # type: ignore[assignment,misc]
    hashes = None  # type: ignore[assignment]
    serialization = None  # type: ignore[assignment]
    ed25519 = None  # type: ignore[assignment]
    padding = None  # type: ignore[assignment]
    rsa = None  # type: ignore[assignment]


class RbacError(Exception):
    """Base error for RBAC, OIDC/JWT, and API token operations."""


class JwtVerificationError(RbacError):
    """Raised when JWT/OIDC signature or claim validation fails."""


class TokenVerificationError(RbacError):
    """Raised when a scoped API token is invalid, expired, or revoked."""


VIEWER_PERMISSIONS: frozenset[str] = frozenset(
    {
        "read",
        "status:read",
        "history:read",
        "audit:read",
        "fleet:read",
        "plan:read",
    }
)

OPERATOR_PERMISSIONS: frozenset[str] = VIEWER_PERMISSIONS | frozenset(
    {
        "action:safe",
        "action:execute",
        "automation:run",
        "automation:write",
        "node:heartbeat",
    }
)

APPROVER_PERMISSIONS: frozenset[str] = OPERATOR_PERMISSIONS | frozenset(
    {
        "plan:approve",
        "plan:reject",
        "consent:grant",
        "consent:revoke",
        "ota:approve",
    }
)

ADMIN_PERMISSIONS: frozenset[str] = APPROVER_PERMISSIONS | frozenset(
    {
        "*",
        "config:read",
        "config:write",
        "rbac:manage",
        "fleet:manage",
        "ota:deploy",
        "license:manage",
        "token:manage",
    }
)

ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    "viewer": VIEWER_PERMISSIONS,
    "operator": OPERATOR_PERMISSIONS,
    "approver": APPROVER_PERMISSIONS,
    "admin": ADMIN_PERMISSIONS,
}


@dataclass(frozen=True)
class Principal:
    subject: str
    roles: frozenset[str]
    scopes: Optional[frozenset[str]] = None
    auth_method: str = "local"
    tenant_id: Optional[str] = None
    issuer: Optional[str] = None
    claims: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class AuthorizationDecision:
    allowed: bool
    reason: str
    action: str
    resource: Optional[Any] = None
    subject: Optional[str] = None

    def __bool__(self) -> bool:
        return self.allowed


def _permission_matches(pattern: str, action: str) -> bool:
    if pattern == "*" or pattern == action:
        return True
    if pattern.endswith(":*"):
        prefix = pattern[:-1]
        return action.startswith(prefix)
    return False


def _extract_resource_tenant(resource: Optional[Any]) -> Optional[str]:
    if isinstance(resource, Mapping):
        tenant = resource.get("tenant_id")
        return str(tenant) if tenant is not None else None
    if isinstance(resource, str) and resource.startswith("tenant:"):
        rest = resource.split(":", 1)[1]
        return rest.split("/", 1)[0] or None
    return None


class RbacPolicy:
    """Role-based access control policy with fail-closed multi-tenant enforcement."""

    def __init__(
        self,
        *,
        enabled: bool = False,
        role_permissions: Optional[Mapping[str, frozenset[str]]] = None,
    ) -> None:
        self.enabled = enabled
        self.role_permissions: dict[str, frozenset[str]] = dict(
            role_permissions if role_permissions is not None else ROLE_PERMISSIONS
        )

    def authorize(
        self,
        principal: Optional[Principal],
        action: str,
        resource: Optional[Any] = None,
    ) -> AuthorizationDecision:
        if not self.enabled:
            return AuthorizationDecision(
                allowed=True,
                reason="rbac_disabled_loopback_mode",
                action=action,
                resource=resource,
                subject=principal.subject if principal is not None else "loopback-owner",
            )

        if principal is None:
            return AuthorizationDecision(
                allowed=False,
                reason="missing_principal",
                action=action,
                resource=resource,
            )

        if not action or not isinstance(action, str):
            return AuthorizationDecision(
                allowed=False,
                reason="invalid_action",
                action=str(action),
                resource=resource,
                subject=principal.subject,
            )

        resource_tenant = _extract_resource_tenant(resource)
        if resource_tenant is not None:
            if principal.tenant_id is None or principal.tenant_id != resource_tenant:
                return AuthorizationDecision(
                    allowed=False,
                    reason="tenant_mismatch",
                    action=action,
                    resource=resource,
                    subject=principal.subject,
                )

        effective_permissions: set[str] = set()
        for role in principal.roles:
            perms = self.role_permissions.get(role)
            if perms:
                effective_permissions.update(perms)

        if not effective_permissions:
            return AuthorizationDecision(
                allowed=False,
                reason="unknown_or_empty_roles",
                action=action,
                resource=resource,
                subject=principal.subject,
            )

        role_allowed = any(
            _permission_matches(perm, action) for perm in effective_permissions
        )
        if not role_allowed:
            return AuthorizationDecision(
                allowed=False,
                reason="role_permission_denied",
                action=action,
                resource=resource,
                subject=principal.subject,
            )

        if principal.scopes is not None:
            scope_allowed = any(
                _permission_matches(scope, action) for scope in principal.scopes
            )
            if not scope_allowed:
                return AuthorizationDecision(
                    allowed=False,
                    reason="scope_denied",
                    action=action,
                    resource=resource,
                    subject=principal.subject,
                )

        return AuthorizationDecision(
            allowed=True,
            reason="authorized",
            action=action,
            resource=resource,
            subject=principal.subject,
        )


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(segment: str) -> bytes:
    if not isinstance(segment, str) or not segment:
        raise JwtVerificationError("Empty base64url segment")
    padded = segment + "=" * (-len(segment) % 4)
    try:
        return base64.urlsafe_b64decode(padded.encode("ascii"))
    except Exception as exc:
        raise JwtVerificationError("Invalid base64url encoding") from exc


def create_hs256_jwt(
    payload: Mapping[str, Any],
    secret: str | bytes,
    headers: Optional[Mapping[str, Any]] = None,
) -> str:
    """Create a compact HS256 JWT using stdlib HMAC-SHA256."""
    header_obj = {"alg": "HS256", "typ": "JWT"}
    if headers:
        header_obj.update(headers)
    header_b64 = _b64url_encode(
        json.dumps(header_obj, sort_keys=True, separators=(",", ":")).encode("utf-8")
    )
    payload_b64 = _b64url_encode(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    )
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    key_bytes = secret.encode("utf-8") if isinstance(secret, str) else secret
    signature = hmac.new(key_bytes, signing_input, hashlib.sha256).digest()
    return f"{header_b64}.{payload_b64}.{_b64url_encode(signature)}"


class OidcJwtVerifier:
    """Verify OIDC/SSO JWTs (HS256 stdlib, optional RS256/EdDSA via cryptography)."""

    def __init__(
        self,
        *,
        hs256_secret: Optional[str | bytes] = None,
        public_keys: Optional[Mapping[str, Any]] = None,
        default_public_key: Optional[Any] = None,
        allowed_algorithms: Sequence[str] = ("HS256", "RS256", "EdDSA"),
        issuer: Optional[str] = None,
        audience: Optional[str] = None,
        leeway_seconds: float = 0.0,
        require_exp: bool = True,
        group_role_map: Optional[Mapping[str, str]] = None,
        default_roles: Sequence[str] = (),
    ) -> None:
        self._hs256_secret = (
            hs256_secret.encode("utf-8")
            if isinstance(hs256_secret, str)
            else hs256_secret
        )
        self._public_keys: dict[str, Any] = dict(public_keys or {})
        self._default_public_key = default_public_key
        self._allowed_algorithms: frozenset[str] = frozenset(allowed_algorithms)
        self.issuer = issuer
        self.audience = audience
        self.leeway_seconds = float(leeway_seconds)
        self.require_exp = require_exp
        self.group_role_map: dict[str, str] = dict(group_role_map or {})
        self.default_roles: frozenset[str] = frozenset(default_roles)

    def _resolve_public_key(self, kid: Optional[str]) -> Any:
        key = self._public_keys.get(kid) if kid is not None else None
        if key is None:
            key = self._default_public_key
        if key is None:
            raise JwtVerificationError("No public key configured for JWT verification")
        if isinstance(key, (bytes, str)):
            if not HAS_CRYPTOGRAPHY:
                raise JwtVerificationError("cryptography package is required for PEM keys")
            key_bytes = key.encode("utf-8") if isinstance(key, str) else key
            return serialization.load_pem_public_key(key_bytes)
        return key

    def _verify_signature(
        self,
        alg: str,
        signing_input: bytes,
        signature: bytes,
        kid: Optional[str],
    ) -> None:
        if alg not in self._allowed_algorithms or alg.lower() == "none":
            raise JwtVerificationError(f"Disallowed JWT algorithm: {alg}")

        if alg == "HS256":
            if self._hs256_secret is None:
                raise JwtVerificationError("HS256 secret is not configured")
            expected = hmac.new(self._hs256_secret, signing_input, hashlib.sha256).digest()
            if not hmac.compare_digest(expected, signature):
                raise JwtVerificationError("Invalid HS256 JWT signature")
            return

        if alg in ("RS256", "EdDSA"):
            if not HAS_CRYPTOGRAPHY:
                raise JwtVerificationError(
                    f"Algorithm {alg} requires optional 'cryptography' package"
                )
            public_key = self._resolve_public_key(kid)
            try:
                if alg == "RS256":
                    if not isinstance(public_key, rsa.RSAPublicKey):
                        raise JwtVerificationError("Expected RSA public key for RS256")
                    public_key.verify(
                        signature, signing_input, padding.PKCS1v15(), hashes.SHA256()
                    )
                else:
                    if not isinstance(public_key, ed25519.Ed25519PublicKey):
                        raise JwtVerificationError("Expected Ed25519 public key for EdDSA")
                    public_key.verify(signature, signing_input)
            except JwtVerificationError:
                raise
            except InvalidSignature as exc:
                raise JwtVerificationError(f"Invalid {alg} JWT signature") from exc
            except Exception as exc:
                raise JwtVerificationError(f"{alg} signature verification failed") from exc
            return

        raise JwtVerificationError(f"Unsupported JWT algorithm: {alg}")

    def _validate_claims(self, claims: Mapping[str, Any], now: float) -> None:
        exp = claims.get("exp")
        if exp is None:
            if self.require_exp:
                raise JwtVerificationError("JWT missing required 'exp' claim")
        else:
            if isinstance(exp, bool) or not isinstance(exp, (int, float)):
                raise JwtVerificationError("JWT 'exp' claim must be numeric")
            if now > float(exp) + self.leeway_seconds:
                raise JwtVerificationError("JWT has expired")

        nbf = claims.get("nbf")
        if nbf is not None:
            if isinstance(nbf, bool) or not isinstance(nbf, (int, float)):
                raise JwtVerificationError("JWT 'nbf' claim must be numeric")
            if now + self.leeway_seconds < float(nbf):
                raise JwtVerificationError("JWT is not valid yet (nbf)")

        if self.issuer is not None:
            if claims.get("iss") != self.issuer:
                raise JwtVerificationError("JWT issuer mismatch")

        if self.audience is not None:
            aud = claims.get("aud")
            if isinstance(aud, str):
                aud_list = [aud]
            elif isinstance(aud, list) and all(isinstance(a, str) for a in aud):
                aud_list = aud
            else:
                aud_list = []
            if self.audience not in aud_list:
                raise JwtVerificationError("JWT audience mismatch")

    def _map_roles(self, claims: Mapping[str, Any]) -> frozenset[str]:
        roles: set[str] = set(self.default_roles)

        raw_roles = claims.get("roles")
        if isinstance(raw_roles, str):
            roles.add(raw_roles)
        elif isinstance(raw_roles, list):
            for item in raw_roles:
                if isinstance(item, str) and item:
                    roles.add(item)

        raw_groups = claims.get("groups")
        if isinstance(raw_groups, str):
            raw_groups = [raw_groups]
        if isinstance(raw_groups, list):
            for group in raw_groups:
                if not isinstance(group, str):
                    continue
                if group in self.group_role_map:
                    roles.add(self.group_role_map[group])
                elif group in ROLE_PERMISSIONS:
                    roles.add(group)

        return frozenset(roles)

    def _extract_scopes(self, claims: Mapping[str, Any]) -> Optional[frozenset[str]]:
        if "scopes" in claims and isinstance(claims["scopes"], list):
            return frozenset(str(s) for s in claims["scopes"] if isinstance(s, str) and s)
        if "scope" in claims and isinstance(claims["scope"], str):
            return frozenset(s for s in claims["scope"].split() if s)
        return None

    def verify(self, token: str, *, now: Optional[float] = None) -> Principal:
        if not isinstance(token, str):
            raise JwtVerificationError("Token must be a string")
        parts = token.split(".")
        if len(parts) != 3:
            raise JwtVerificationError("Malformed JWT: expected 3 segments")

        header_b64, payload_b64, sig_b64 = parts
        try:
            header = json.loads(_b64url_decode(header_b64).decode("utf-8"))
            claims = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
        except JwtVerificationError:
            raise
        except Exception as exc:
            raise JwtVerificationError("Invalid JWT JSON payload") from exc

        if not isinstance(header, dict) or not isinstance(claims, dict):
            raise JwtVerificationError("JWT header and payload must be JSON objects")

        alg = header.get("alg")
        if not isinstance(alg, str) or not alg:
            raise JwtVerificationError("JWT header missing 'alg'")

        signature = _b64url_decode(sig_b64)
        signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
        self._verify_signature(alg, signing_input, signature, header.get("kid"))

        check_now = time.time() if now is None else float(now)
        self._validate_claims(claims, check_now)

        subject = claims.get("sub")
        if not isinstance(subject, str) or not subject:
            raise JwtVerificationError("JWT missing required 'sub' claim")

        tenant_id = claims.get("tenant_id")
        return Principal(
            subject=subject,
            roles=self._map_roles(claims),
            scopes=self._extract_scopes(claims),
            auth_method="oidc_jwt",
            tenant_id=str(tenant_id) if tenant_id is not None else None,
            issuer=str(claims["iss"]) if "iss" in claims and claims["iss"] is not None else None,
            claims=dict(claims),
        )


@dataclass
class ApiTokenRecord:
    token_id: str
    token_hash: str
    subject: str
    roles: frozenset[str]
    scopes: Optional[frozenset[str]]
    tenant_id: Optional[str]
    created_at: float
    expires_at: Optional[float]
    revoked: bool = False
    revoked_at: Optional[float] = None
    description: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "token_id": self.token_id,
            "token_hash": self.token_hash,
            "subject": self.subject,
            "roles": sorted(self.roles),
            "scopes": sorted(self.scopes) if self.scopes is not None else None,
            "tenant_id": self.tenant_id,
            "created_at": self.created_at,
            "expires_at": self.expires_at,
            "revoked": self.revoked,
            "revoked_at": self.revoked_at,
            "description": self.description,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ApiTokenRecord":
        scopes_raw = data.get("scopes")
        return cls(
            token_id=str(data["token_id"]),
            token_hash=str(data["token_hash"]),
            subject=str(data["subject"]),
            roles=frozenset(data.get("roles", [])),
            scopes=frozenset(scopes_raw) if scopes_raw is not None else None,
            tenant_id=data.get("tenant_id"),
            created_at=float(data["created_at"]),
            expires_at=float(data["expires_at"]) if data.get("expires_at") is not None else None,
            revoked=bool(data.get("revoked", False)),
            revoked_at=float(data["revoked_at"]) if data.get("revoked_at") is not None else None,
            description=str(data.get("description", "")),
        )


def hash_api_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


class ApiTokenStore:
    """Scoped API token registry storing only SHA-256 hashes with revocation support."""

    def __init__(self, state_path: Optional[str | Path] = None) -> None:
        self._state_path = Path(state_path) if state_path is not None else None
        self._by_id: dict[str, ApiTokenRecord] = {}
        self._by_hash: dict[str, str] = {}
        if self._state_path is not None and self._state_path.exists():
            self._load()

    def _save(self) -> None:
        if self._state_path is None:
            return
        self._state_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"tokens": [rec.to_dict() for rec in self._by_id.values()]}
        tmp_path = self._state_path.with_suffix(self._state_path.suffix + ".tmp")
        tmp_path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
        tmp_path.replace(self._state_path)

    def _load(self) -> None:
        if self._state_path is None or not self._state_path.exists():
            return
        data = json.loads(self._state_path.read_text(encoding="utf-8"))
        self._by_id.clear()
        self._by_hash.clear()
        for item in data.get("tokens", []):
            rec = ApiTokenRecord.from_dict(item)
            self._by_id[rec.token_id] = rec
            self._by_hash[rec.token_hash] = rec.token_id

    def issue_token(
        self,
        *,
        subject: str,
        roles: Sequence[str],
        scopes: Optional[Sequence[str]] = None,
        ttl_seconds: Optional[float] = None,
        tenant_id: Optional[str] = None,
        description: str = "",
        now: Optional[float] = None,
    ) -> tuple[str, ApiTokenRecord]:
        issued_at = time.time() if now is None else float(now)
        token_id = f"tok_{secrets.token_hex(8)}"
        raw_token = f"ob_tok_{secrets.token_urlsafe(32)}"
        digest = hash_api_token(raw_token)
        expires_at = (issued_at + float(ttl_seconds)) if ttl_seconds is not None else None
        record = ApiTokenRecord(
            token_id=token_id,
            token_hash=digest,
            subject=subject,
            roles=frozenset(roles),
            scopes=frozenset(scopes) if scopes is not None else None,
            tenant_id=tenant_id,
            created_at=issued_at,
            expires_at=expires_at,
            description=description,
        )
        self._by_id[token_id] = record
        self._by_hash[digest] = token_id
        self._save()
        return raw_token, record

    def authenticate(self, raw_token: str, *, now: Optional[float] = None) -> Principal:
        if not isinstance(raw_token, str) or not raw_token:
            raise TokenVerificationError("Empty API token")
        digest = hash_api_token(raw_token)
        token_id = self._by_hash.get(digest)
        if token_id is None:
            raise TokenVerificationError("Invalid API token")
        record = self._by_id[token_id]
        if not hmac.compare_digest(record.token_hash, digest):
            raise TokenVerificationError("Invalid API token")
        if record.revoked:
            raise TokenVerificationError("API token has been revoked")
        check_now = time.time() if now is None else float(now)
        if record.expires_at is not None and check_now > record.expires_at:
            raise TokenVerificationError("API token has expired")
        return Principal(
            subject=record.subject,
            roles=record.roles,
            scopes=record.scopes,
            auth_method="api_token",
            tenant_id=record.tenant_id,
            claims={"token_id": record.token_id},
        )

    def revoke_token(self, token_id: str, *, now: Optional[float] = None) -> bool:
        record = self._by_id.get(token_id)
        if record is None:
            return False
        record.revoked = True
        record.revoked_at = time.time() if now is None else float(now)
        self._save()
        return True

    def get_record(self, token_id: str) -> Optional[ApiTokenRecord]:
        return self._by_id.get(token_id)

    def list_records(self) -> list[ApiTokenRecord]:
        return list(self._by_id.values())
