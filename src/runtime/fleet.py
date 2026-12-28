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
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ed25519

    HAS_CRYPTOGRAPHY = True
except ImportError:  # pragma: no cover - optional dependency
    HAS_CRYPTOGRAPHY = False
    InvalidSignature = Exception  # type: ignore[assignment,misc]
    serialization = None  # type: ignore[assignment]
    ed25519 = None  # type: ignore[assignment]


class FleetError(Exception):
    """Base error for fleet management and OTA operations."""


class EnrollmentError(FleetError):
    """Raised when zero-touch enrollment fails."""


class OtaVerificationError(FleetError):
    """Raised when OTA bundle hash or signature verification fails."""


class OtaStateError(FleetError):
    """Raised on invalid A/B OTA state machine transitions."""


def _sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _ota_signing_message(bundle_id: str, version: str, sha256: str) -> bytes:
    return f"openbridge-ota-v1|{bundle_id}|{version}|{sha256}".encode("utf-8")


@dataclass
class EnrollmentToken:
    token_id: str
    token_hash: str
    site_id: str
    created_at: float
    expires_at: float
    used: bool = False
    used_by: Optional[str] = None
    used_at: Optional[float] = None
    allowed_tags: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "token_id": self.token_id,
            "token_hash": self.token_hash,
            "site_id": self.site_id,
            "created_at": self.created_at,
            "expires_at": self.expires_at,
            "used": self.used,
            "used_by": self.used_by,
            "used_at": self.used_at,
            "allowed_tags": list(self.allowed_tags),
            "metadata": dict(self.metadata),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "EnrollmentToken":
        return cls(
            token_id=str(data["token_id"]),
            token_hash=str(data["token_hash"]),
            site_id=str(data["site_id"]),
            created_at=float(data["created_at"]),
            expires_at=float(data["expires_at"]),
            used=bool(data.get("used", False)),
            used_by=data.get("used_by"),
            used_at=float(data["used_at"]) if data.get("used_at") is not None else None,
            allowed_tags=list(data.get("allowed_tags", [])),
            metadata=dict(data.get("metadata", {})),
        )


@dataclass
class NodeRecord:
    node_id: str
    site_id: str
    hostname: str
    active_version: str
    active_slot: str = "A"
    staged_version: Optional[str] = None
    previous_version: Optional[str] = None
    ota_state: str = "idle"
    status: str = "online"
    enrolled_at: float = 0.0
    last_heartbeat: float = 0.0
    health_metrics: dict[str, Any] = field(default_factory=dict)
    tags: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "node_id": self.node_id,
            "site_id": self.site_id,
            "hostname": self.hostname,
            "active_version": self.active_version,
            "active_slot": self.active_slot,
            "staged_version": self.staged_version,
            "previous_version": self.previous_version,
            "ota_state": self.ota_state,
            "status": self.status,
            "enrolled_at": self.enrolled_at,
            "last_heartbeat": self.last_heartbeat,
            "health_metrics": dict(self.health_metrics),
            "tags": list(self.tags),
            "metadata": dict(self.metadata),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "NodeRecord":
        return cls(
            node_id=str(data["node_id"]),
            site_id=str(data["site_id"]),
            hostname=str(data["hostname"]),
            active_version=str(data["active_version"]),
            active_slot=str(data.get("active_slot", "A")),
            staged_version=data.get("staged_version"),
            previous_version=data.get("previous_version"),
            ota_state=str(data.get("ota_state", "idle")),
            status=str(data.get("status", "online")),
            enrolled_at=float(data.get("enrolled_at", 0.0)),
            last_heartbeat=float(data.get("last_heartbeat", 0.0)),
            health_metrics=dict(data.get("health_metrics", {})),
            tags=list(data.get("tags", [])),
            metadata=dict(data.get("metadata", {})),
        )


@dataclass(frozen=True)
class OtaBundle:
    bundle_id: str
    version: str
    sha256: str
    signature: str
    algorithm: str = "ed25519"
    key_id: str = "default"
    url: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "bundle_id": self.bundle_id,
            "version": self.version,
            "sha256": self.sha256,
            "signature": self.signature,
            "algorithm": self.algorithm,
            "key_id": self.key_id,
            "url": self.url,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "OtaBundle":
        return cls(
            bundle_id=str(data["bundle_id"]),
            version=str(data["version"]),
            sha256=str(data["sha256"]),
            signature=str(data["signature"]),
            algorithm=str(data.get("algorithm", "ed25519")),
            key_id=str(data.get("key_id", "default")),
            url=str(data.get("url", "")),
        )


@dataclass
class OtaDeployment:
    deployment_id: str
    node_id: str
    bundle: OtaBundle
    state: str
    previous_version: str
    previous_slot: str
    target_slot: str
    created_at: float
    updated_at: float
    health_verified: bool = False
    rollback_reason: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "deployment_id": self.deployment_id,
            "node_id": self.node_id,
            "bundle": self.bundle.to_dict(),
            "state": self.state,
            "previous_version": self.previous_version,
            "previous_slot": self.previous_slot,
            "target_slot": self.target_slot,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "health_verified": self.health_verified,
            "rollback_reason": self.rollback_reason,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "OtaDeployment":
        return cls(
            deployment_id=str(data["deployment_id"]),
            node_id=str(data["node_id"]),
            bundle=OtaBundle.from_dict(data["bundle"]),
            state=str(data["state"]),
            previous_version=str(data["previous_version"]),
            previous_slot=str(data["previous_slot"]),
            target_slot=str(data["target_slot"]),
            created_at=float(data["created_at"]),
            updated_at=float(data["updated_at"]),
            health_verified=bool(data.get("health_verified", False)),
            rollback_reason=data.get("rollback_reason"),
        )


def sign_ota_bundle(
    *,
    bundle_id: str,
    version: str,
    payload_bytes: bytes,
    signing_key: Any,
    algorithm: str = "ed25519",
    key_id: str = "default",
    url: str = "",
) -> OtaBundle:
    """Create a signed OTA bundle using Ed25519 or explicit HMAC-SHA256 fallback."""
    digest = _sha256_hex(payload_bytes)
    message = _ota_signing_message(bundle_id, version, digest)

    if algorithm == "ed25519":
        if not HAS_CRYPTOGRAPHY:
            raise OtaVerificationError("Ed25519 signing requires optional 'cryptography' package")
        key_obj = signing_key
        if isinstance(signing_key, (bytes, str)):
            key_bytes = signing_key.encode("utf-8") if isinstance(signing_key, str) else signing_key
            key_obj = serialization.load_pem_private_key(key_bytes, password=None)
        if not isinstance(key_obj, ed25519.Ed25519PrivateKey):
            raise OtaVerificationError("Expected Ed25519PrivateKey for ed25519 signing")
        sig_bytes = key_obj.sign(message)
    elif algorithm == "hmac-sha256":
        key_bytes = signing_key.encode("utf-8") if isinstance(signing_key, str) else signing_key
        if not isinstance(key_bytes, (bytes, bytearray)):
            raise OtaVerificationError("HMAC-SHA256 key must be bytes or str")
        sig_bytes = hmac.new(bytes(key_bytes), message, hashlib.sha256).digest()
    else:
        raise OtaVerificationError(f"Unsupported OTA signing algorithm: {algorithm}")

    return OtaBundle(
        bundle_id=bundle_id,
        version=version,
        sha256=digest,
        signature=base64.b64encode(sig_bytes).decode("ascii"),
        algorithm=algorithm,
        key_id=key_id,
        url=url,
    )


def verify_ota_bundle(
    bundle: OtaBundle,
    payload_bytes: bytes,
    verify_key: Any,
    *,
    allow_hmac_fallback: bool = False,
) -> None:
    """Verify OTA bundle SHA-256 integrity and cryptographic signature."""
    actual_sha256 = _sha256_hex(payload_bytes)
    if not hmac.compare_digest(actual_sha256, bundle.sha256):
        raise OtaVerificationError("OTA bundle SHA-256 digest mismatch")

    try:
        sig_bytes = base64.b64decode(bundle.signature.encode("ascii"), validate=True)
    except Exception as exc:
        raise OtaVerificationError("Invalid base64 OTA signature") from exc

    message = _ota_signing_message(bundle.bundle_id, bundle.version, bundle.sha256)

    if bundle.algorithm == "ed25519":
        if not HAS_CRYPTOGRAPHY:
            raise OtaVerificationError("Ed25519 verification requires optional 'cryptography' package")
        key_obj = verify_key
        if isinstance(verify_key, (bytes, str)):
            key_bytes = verify_key.encode("utf-8") if isinstance(verify_key, str) else verify_key
            try:
                key_obj = serialization.load_pem_public_key(key_bytes)
            except ValueError as exc:
                raise OtaVerificationError("The OTA verification key is not a PEM public key") from exc
        if not isinstance(key_obj, ed25519.Ed25519PublicKey):
            raise OtaVerificationError("Expected Ed25519PublicKey for ed25519 verification")
        try:
            key_obj.verify(sig_bytes, message)
        except InvalidSignature as exc:
            raise OtaVerificationError("Invalid Ed25519 OTA signature") from exc
        return

    if bundle.algorithm == "hmac-sha256":
        if not allow_hmac_fallback:
            raise OtaVerificationError(
                "HMAC-SHA256 OTA verification requires explicit allow_hmac_fallback=True"
            )
        key_bytes = verify_key.encode("utf-8") if isinstance(verify_key, str) else verify_key
        if not isinstance(key_bytes, (bytes, bytearray)):
            raise OtaVerificationError("HMAC-SHA256 verification key must be bytes or str")
        expected = hmac.new(bytes(key_bytes), message, hashlib.sha256).digest()
        if not hmac.compare_digest(expected, sig_bytes):
            raise OtaVerificationError("Invalid HMAC-SHA256 OTA signature")
        return

    raise OtaVerificationError(f"Unsupported OTA algorithm: {bundle.algorithm}")


class FleetManager:
    """Multi-site fleet inventory, zero-touch enrollment, health tracking, and A/B OTA."""

    def __init__(self, state_path: str | Path) -> None:
        self.state_path = Path(state_path)
        self._tokens: dict[str, EnrollmentToken] = {}
        self._token_hash_index: dict[str, str] = {}
        self._nodes: dict[str, NodeRecord] = {}
        self._deployments: dict[str, OtaDeployment] = {}
        if self.state_path.exists():
            self._load()

    def _save(self) -> None:
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        state = {
            "tokens": [t.to_dict() for t in self._tokens.values()],
            "nodes": [n.to_dict() for n in self._nodes.values()],
            "deployments": [d.to_dict() for d in self._deployments.values()],
        }
        tmp_path = self.state_path.with_suffix(self.state_path.suffix + ".tmp")
        tmp_path.write_text(json.dumps(state, indent=2, sort_keys=True), encoding="utf-8")
        tmp_path.replace(self.state_path)

    def _load(self) -> None:
        raw = json.loads(self.state_path.read_text(encoding="utf-8"))
        self._tokens.clear()
        self._token_hash_index.clear()
        self._nodes.clear()
        self._deployments.clear()
        for item in raw.get("tokens", []):
            tok = EnrollmentToken.from_dict(item)
            self._tokens[tok.token_id] = tok
            self._token_hash_index[tok.token_hash] = tok.token_id
        for item in raw.get("nodes", []):
            node = NodeRecord.from_dict(item)
            self._nodes[node.node_id] = node
        for item in raw.get("deployments", []):
            dep = OtaDeployment.from_dict(item)
            self._deployments[dep.deployment_id] = dep

    def create_enrollment_token(
        self,
        site_id: str,
        *,
        ttl_seconds: float = 900.0,
        allowed_tags: Optional[Sequence[str]] = None,
        metadata: Optional[Mapping[str, Any]] = None,
        now: Optional[float] = None,
    ) -> tuple[str, EnrollmentToken]:
        issued_at = time.time() if now is None else float(now)
        token_id = f"enr_{secrets.token_hex(8)}"
        raw_token = f"ob_enroll_{secrets.token_urlsafe(32)}"
        digest = _sha256_hex(raw_token.encode("utf-8"))
        token = EnrollmentToken(
            token_id=token_id,
            token_hash=digest,
            site_id=site_id,
            created_at=issued_at,
            expires_at=issued_at + float(ttl_seconds),
            allowed_tags=list(allowed_tags or []),
            metadata=dict(metadata or {}),
        )
        self._tokens[token_id] = token
        self._token_hash_index[digest] = token_id
        self._save()
        return raw_token, token

    def enroll_node(
        self,
        raw_token: str,
        *,
        node_id: str,
        hostname: str,
        version: str,
        site_id: Optional[str] = None,
        tags: Optional[Sequence[str]] = None,
        metadata: Optional[Mapping[str, Any]] = None,
        now: Optional[float] = None,
    ) -> NodeRecord:
        check_now = time.time() if now is None else float(now)
        digest = _sha256_hex(raw_token.encode("utf-8"))
        token_id = self._token_hash_index.get(digest)
        if token_id is None:
            raise EnrollmentError("Invalid enrollment token")
        token = self._tokens[token_id]
        if not hmac.compare_digest(token.token_hash, digest):
            raise EnrollmentError("Invalid enrollment token")
        if token.used:
            raise EnrollmentError("Enrollment token has already been used")
        if check_now > token.expires_at:
            raise EnrollmentError("Enrollment token has expired")
        if site_id is not None and site_id != token.site_id:
            raise EnrollmentError("Enrollment site_id does not match token scope")

        node_tags = list(tags) if tags is not None else list(token.allowed_tags)
        if token.allowed_tags and any(t not in token.allowed_tags for t in node_tags):
            raise EnrollmentError("Node tags exceed enrollment token allowed_tags")

        token.used = True
        token.used_by = node_id
        token.used_at = check_now

        merged_meta = dict(token.metadata)
        if metadata:
            merged_meta.update(metadata)

        node = NodeRecord(
            node_id=node_id,
            site_id=token.site_id,
            hostname=hostname,
            active_version=version,
            active_slot="A",
            ota_state="idle",
            status="online",
            enrolled_at=check_now,
            last_heartbeat=check_now,
            tags=node_tags,
            metadata=merged_meta,
        )
        self._nodes[node_id] = node
        self._save()
        return node

    def get_node(self, node_id: str) -> Optional[NodeRecord]:
        return self._nodes.get(node_id)

    def list_nodes(
        self,
        *,
        site_id: Optional[str] = None,
        status: Optional[str] = None,
    ) -> list[NodeRecord]:
        result: list[NodeRecord] = []
        for node in self._nodes.values():
            if site_id is not None and node.site_id != site_id:
                continue
            if status is not None and node.status != status:
                continue
            result.append(node)
        return result

    def list_sites(self) -> list[str]:
        return sorted({node.site_id for node in self._nodes.values()})

    def record_heartbeat(
        self,
        node_id: str,
        *,
        health_ok: bool = True,
        metrics: Optional[Mapping[str, Any]] = None,
        version: Optional[str] = None,
        now: Optional[float] = None,
    ) -> NodeRecord:
        node = self._nodes.get(node_id)
        if node is None:
            raise FleetError(f"Unknown node: {node_id}")
        ts = time.time() if now is None else float(now)
        node.last_heartbeat = ts
        node.status = "online" if health_ok else "degraded"
        if metrics is not None:
            node.health_metrics = dict(metrics)
        if version is not None:
            node.active_version = version
        self._save()
        return node

    def detect_offline_nodes(
        self,
        *,
        timeout_seconds: float = 120.0,
        now: Optional[float] = None,
    ) -> list[NodeRecord]:
        check_now = time.time() if now is None else float(now)
        offline: list[NodeRecord] = []
        changed = False
        for node in self._nodes.values():
            if (check_now - node.last_heartbeat) > float(timeout_seconds):
                if node.status != "offline":
                    node.status = "offline"
                    changed = True
                offline.append(node)
        if changed:
            self._save()
        return offline

    def create_ota_deployment(
        self,
        node_id: str,
        bundle: OtaBundle,
        payload_bytes: bytes,
        verify_key: Any,
        *,
        allow_hmac_fallback: bool = False,
        now: Optional[float] = None,
    ) -> OtaDeployment:
        node = self._nodes.get(node_id)
        if node is None:
            raise FleetError(f"Unknown node: {node_id}")

        verify_ota_bundle(
            bundle,
            payload_bytes,
            verify_key,
            allow_hmac_fallback=allow_hmac_fallback,
        )

        ts = time.time() if now is None else float(now)
        deployment_id = f"ota_{secrets.token_hex(8)}"
        target_slot = "B" if node.active_slot == "A" else "A"
        deployment = OtaDeployment(
            deployment_id=deployment_id,
            node_id=node_id,
            bundle=bundle,
            state="pending",
            previous_version=node.active_version,
            previous_slot=node.active_slot,
            target_slot=target_slot,
            created_at=ts,
            updated_at=ts,
        )
        node.ota_state = "pending"
        self._deployments[deployment_id] = deployment
        self._save()
        return deployment

    def _get_deployment(self, deployment_id: str) -> OtaDeployment:
        dep = self._deployments.get(deployment_id)
        if dep is None:
            raise FleetError(f"Unknown OTA deployment: {deployment_id}")
        return dep

    def stage_ota(
        self,
        deployment_id: str,
        *,
        now: Optional[float] = None,
    ) -> OtaDeployment:
        dep = self._get_deployment(deployment_id)
        if dep.state != "pending":
            raise OtaStateError(f"Cannot stage OTA from state '{dep.state}'")
        node = self._nodes[dep.node_id]
        dep.state = "staged"
        dep.updated_at = time.time() if now is None else float(now)
        node.staged_version = dep.bundle.version
        node.ota_state = "staged"
        self._save()
        return dep

    def activate_ota(
        self,
        deployment_id: str,
        *,
        now: Optional[float] = None,
    ) -> OtaDeployment:
        dep = self._get_deployment(deployment_id)
        if dep.state != "staged":
            raise OtaStateError(f"Cannot activate OTA from state '{dep.state}'")
        node = self._nodes[dep.node_id]
        dep.state = "active"
        dep.updated_at = time.time() if now is None else float(now)
        node.previous_version = dep.previous_version
        node.active_version = dep.bundle.version
        node.active_slot = dep.target_slot
        node.staged_version = None
        node.ota_state = "active"
        self._save()
        return dep

    def report_ota_health(
        self,
        deployment_id: str,
        *,
        healthy: bool,
        reason: str = "",
        now: Optional[float] = None,
    ) -> OtaDeployment:
        dep = self._get_deployment(deployment_id)
        if dep.state != "active":
            raise OtaStateError(f"Cannot report OTA health from state '{dep.state}'")
        node = self._nodes[dep.node_id]
        ts = time.time() if now is None else float(now)
        dep.updated_at = ts

        if healthy:
            dep.health_verified = True
            node.status = "online"
            node.last_heartbeat = ts
        else:
            dep.state = "rolled_back"
            dep.health_verified = False
            dep.rollback_reason = reason or "post_activation_health_check_failed"
            node.active_version = dep.previous_version
            node.active_slot = dep.previous_slot
            node.staged_version = None
            node.ota_state = "rolled_back"
            node.status = "online"
            node.last_heartbeat = ts

        self._save()
        return dep

    def get_deployment(self, deployment_id: str) -> Optional[OtaDeployment]:
        return self._deployments.get(deployment_id)
