"""Opt-in LAN Spatial MR/AR Gateway for Meta Quest 3/3S, Quest 2, and Quest 1 WebXR.

Security invariants:
- Strictly opt-in: never started unless explicitly configured with a concrete LAN or loopback IP.
- Fail-closed bind validation: refuses 0.0.0.0, ::, empty string, wildcards, and public IPs.
- Mandatory pairing auth (6-digit PIN or HMAC-SHA256 proof) -> bounded-TTL signed session tokens.
- Allowlisted loopback-only relay to OpenBridge LocalServer (/api/v2/* MR routes, 8 KiB body cap).
- Enforces SpatialRbacPolicy (VIEWER / DEMO_OPERATOR / OWNER) and SliderBurstGuard.
- Pure Python stdlib: ThreadingHTTPServer, SSE (/spatial/v1/stream), and RFC 6455 WebSocket (/spatial/v1/ws).
"""
from __future__ import annotations

import base64
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import ipaddress
import json
import math
import mimetypes
import os
from pathlib import Path
import re
import secrets
import select
import socket
import ssl
import struct
import subprocess
import tempfile
import threading
import time
from typing import Any, Callable, Mapping, Optional
from urllib.parse import parse_qs, unquote, urlsplit

from ..fabric.clear_names import clear_identity, is_virtual
from ..fabric.discovery import read_airgradient_live, read_present_devices
from . import home_questions
from .anchors import SpatialAnchorStore, _validate_id
from .demo_director import (
    DemoDirector,
    MIN_INTERVAL_S,
    SLIDER_BURST,
    SliderBurstGuard,
    SpatialRbacPolicy,
    SpatialRole,
    is_slider_command,
)
from .live_stats import LiveStats

DEFAULT_SPATIAL_PORT = 18766
DEFAULT_SESSION_TTL_S = 3600.0
MIN_SESSION_TTL_S = 60.0
MAX_SESSION_TTL_S = 86400.0
MAX_BODY_BYTES = 8192
MAX_URL_BYTES = 8192
DEFAULT_STREAM_INTERVAL_S = 0.25  # 4 Hz (within 2-5 Hz ceiling)
WS_MAGIC_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
WS_MAX_FRAME_BYTES = 65536
PAIR_MAX_FAILURES = 8
PAIR_LOCKOUT_WINDOW_S = 60.0

ALLOWED_GET_ROUTES: frozenset[str] = frozenset(
    {
        "/api/v2/graph",
        "/api/v2/capabilities",
        "/api/v2/capabilities/explore",
        "/api/v2/primitives",
        "/api/v2/catalog",
        "/api/v2/contract",
        "/api/v2/facts",
        "/api/v2/hardware/facts",
        "/api/v2/diagnosis",
        "/api/v2/routes",
        "/api/v2/recovery",
        "/api/v2/events",
        "/api/v2/timeline",
        "/api/v2/crowpanel/status",
        "/api/v2/audio/status",
        "/api/v2/relays",
        "/api/v2/remote_controls",
    }
)

ALLOWED_POST_ROUTES: frozenset[str] = frozenset(
    {
        "/api/v2/execute",
        "/api/v2/crowpanel/ask",
        "/api/v2/crowpanel/execute",
        "/api/v2/audio/stream/start",
        "/api/v2/audio/stream/stop",
    }
)

ALLOWED_API_V2_ROUTES: frozenset[str] = ALLOWED_GET_ROUTES | ALLOWED_POST_ROUTES

_EXTRA_MIME_TYPES: dict[str, str] = {
    ".js": "text/javascript; charset=utf-8",
    ".mjs": "text/javascript; charset=utf-8",
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".wasm": "application/wasm",
    ".glb": "model/gltf-binary",
    ".gltf": "model/gltf+json",
}


def normalize_execute_body(body: Mapping[str, Any]) -> tuple[Optional[dict[str, Any]], Optional[dict[str, Any]]]:
    """Accept the XR dialect (`primitive`/`args`/`slider`) and the Runtime v2 one (`primitive_id`/`params`).

    Returns `(policy_body, None)` or `(None, error)`. RBAC and the anti-burst guard read the returned body, and
    `execute_body_for_upstream` derives the relayed one from it, so the primitive that was authorized is always the
    primitive that runs. Two spellings that disagree are refused instead of guessed.
    """
    normalized = dict(body)
    for alias, canonical in (("primitive_id", "primitive"), ("params", "args")):
        if alias not in normalized:
            continue
        value = normalized.pop(alias)
        if canonical in normalized and normalized[canonical] != value:
            return None, {
                "error": f"'{canonical}' and '{alias}' disagree",
                "code": "ambiguous_execute_body",
            }
        normalized[canonical] = value
    return normalized, None


def execute_body_for_upstream(normalized: Mapping[str, Any]) -> dict[str, Any]:
    """Canonical `/api/v2/execute` body. Unknown fields are kept so the Runtime itself refuses them."""
    upstream = {k: v for k, v in normalized.items() if k not in ("primitive", "args", "slider")}
    if "primitive" in normalized:
        upstream["primitive_id"] = normalized["primitive"]
    if normalized.get("args") is not None:
        upstream["params"] = normalized["args"]
    return upstream


def with_spatial_graph_keys(graph: Mapping[str, Any]) -> dict[str, Any]:
    """Add the `key` / `identifier_kinds` names that anchors and XR clients read.

    The Runtime graph calls them `device_key` / `strong_identifier_kinds`. The original names are kept.
    """
    devices: list[Any] = []
    for dev in graph.get("devices") or ():
        if isinstance(dev, Mapping):
            row = dict(dev)
            if not row.get("key") and isinstance(row.get("device_key"), str):
                row["key"] = row["device_key"]
            if "identifier_kinds" not in row and isinstance(row.get("strong_identifier_kinds"), (list, tuple)):
                row["identifier_kinds"] = list(row["strong_identifier_kinds"])
            devices.append(row)
        else:
            devices.append(dev)
    return {**graph, "devices": devices}


# Measurements an XR card may show. Anything else, such as an address, a host name or free text, stays on the PC.
SPATIAL_FACT_NUMBERS = frozenset({
    "battery", "battery_pct", "battery_percent", "brightness", "co2_ppm", "energy_kwh", "external_power", "humidity", "humidity_pct",
    "locked", "mute", "muted", "nox_index", "pm1", "pm10", "pm25", "position", "power", "power_w", "rssi", "state", "streaming",
    "target_temperature", "temp_c", "temperature", "temperature_c", "tvoc_index", "volume",
})
SPATIAL_FACT_WORDS = frozenset({"mode", "power", "sleep_state", "state", "status"})
_STATE_WORD = re.compile(r"[A-Za-z][A-Za-z_ -]{0,23}")


def with_observed_facts(graph: Mapping[str, Any], fabric_snapshot: Any) -> dict[str, Any]:
    """Add the measurements the Runtime already observed to the graph devices, each with its own observation time."""
    observed: dict[str, dict[str, Any]] = {}
    rows = fabric_snapshot.get("devices") if isinstance(fabric_snapshot, Mapping) else None
    for dev in rows or ():
        if not isinstance(dev, Mapping) or not isinstance(dev.get("facts"), Mapping):
            continue
        facts: dict[str, Any] = {}
        for name, fact in dev["facts"].items():
            value = fact.get("value") if isinstance(fact, Mapping) else None
            number = isinstance(value, (bool, int, float)) and math.isfinite(value) and name in SPATIAL_FACT_NUMBERS
            word = isinstance(value, str) and name in SPATIAL_FACT_WORDS and _STATE_WORD.fullmatch(value) is not None
            if number or word:
                facts[name] = {"value": value, "observed_at": fact.get("observed_at"), "verified": bool(fact.get("verified"))}
        if facts:
            observed[str(dev.get("key"))] = facts
    devices = [
        {**dev, "facts": observed[dev["key"]]}
        if isinstance(dev, Mapping) and dev.get("key") in observed and "facts" not in dev else dev
        for dev in graph.get("devices") or ()
    ]
    return {**graph, "devices": devices}


# AirGradient ONE names, in order of preference, for the measurements an XR card knows.
AIRGRADIENT_FACTS = {
    "co2_ppm": ("rco2",),
    "pm25": ("pm02", "pm02Compensated"),
    "temperature_c": ("atmpCompensated", "atmp"),
    "humidity_pct": ("rhumCompensated", "rhum"),
    "tvoc_index": ("tvocIndex",),
    "nox_index": ("noxIndex",),
    "pm10": ("pm10",),
    "pm1": ("pm01",),
}
AIR_REFRESH_S = 5.0
AIR_MAX_AGE_S = 60.0
PRESENCE_REFRESH_S = 60.0
UPSTREAM_JOB_TIMEOUT_S = 120.0
LATE_ANSWER_MAX_AGE_S = 30.0
LATE_ERROR_MAX_AGE_S = 5.0
# These rows carry the time each value was read, so they stay on the card while the next slow read is under way.
KEPT_WHILE_REFRESHING_S = {"/api/v2/hardware/facts": 120.0}


class _UpstreamJob:
    """A runtime request that several snapshots may be waiting for."""

    def __init__(self) -> None:
        self.done = threading.Event()
        self.data: Optional[Any] = None
        self.err: Optional[str] = None
        self.late = False


def with_live_air(graph: Mapping[str, Any], live: Mapping[str, tuple[Mapping[str, Any], str]]) -> dict[str, Any]:
    """Put a fresh AirGradient reading on its graph device. It also proves that the monitor is present right now."""
    devices: list[Any] = []
    for dev in graph.get("devices") or ():
        reading = live.get(dev.get("key")) if isinstance(dev, Mapping) else None
        if reading is not None:
            measures, seen = reading
            facts = dict(dev.get("facts") or {})
            for name, sources in AIRGRADIENT_FACTS.items():
                value = next((measures[s] for s in sources if s in measures), None)
                if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
                    facts[name] = {"value": value, "observed_at": seen, "verified": True}
            dev = {**dev, "facts": facts, "last_seen": seen}
        devices.append(dev)
    return {**graph, "devices": devices}


def with_live_facts(graph: Mapping[str, Any], live: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    """Replace what discovery saw at start-up by what the devices say now. The newest measurement proves presence."""
    devices: list[Any] = []
    for dev in graph.get("devices") or ():
        rows = live.get(dev.get("key")) if isinstance(dev, Mapping) else None
        if rows:
            dev = {**dev, "facts": {**(dev.get("facts") or {}), **rows}}
            seen = max((str(r["observed_at"]) for name, r in rows.items() if name != "sleep_state"), default="")
            if seen > str(dev.get("last_seen") or ""):
                dev["last_seen"] = seen
        devices.append(dev)
    return {**graph, "devices": devices}


def with_clear_names(graph: Mapping[str, Any], fabric_snapshot: Any) -> dict[str, Any]:
    """Give the graph devices names a person recognises. Every device stays, under its own key and with its duplicates."""
    rows = fabric_snapshot.get("devices") if isinstance(fabric_snapshot, Mapping) else None
    known = {row["key"]: row for row in rows or () if isinstance(row, Mapping) and isinstance(row.get("key"), str)}
    devices: list[Any] = []
    for dev in graph.get("devices") or ():
        row = known.get(dev.get("key")) if isinstance(dev, Mapping) else None
        if row is not None:
            label, category = clear_identity(row)
            dev = {**dev, "label": label, "category": category}
            if row.get("same_address_as"):
                dev["same_address_as"] = list(row["same_address_as"])
            if is_virtual(row):
                dev["virtual"] = True
        devices.append(dev)
    return {**graph, "devices": devices}


def with_live_presence(graph: Mapping[str, Any], seen: Mapping[str, str]) -> dict[str, Any]:
    """`last_seen` for the devices that answered, or that the router reported as connected, since discovery."""
    return {**graph, "devices": [
        {**dev, "last_seen": seen[dev["key"]]} if isinstance(dev, Mapping) and dev.get("key") in seen else dev
        for dev in graph.get("devices") or ()
    ]}


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def validate_bind_ip(bind_ip: Any) -> str:
    """Fail-closed bind IP validator: requires an explicit loopback or private LAN address."""
    if not isinstance(bind_ip, str):
        raise ValueError("Spatial gateway bind_ip must be an explicit LAN or loopback IP string")
    raw = bind_ip.strip()
    if not raw or raw in ("0.0.0.0", "::", "*", "0:0:0:0:0:0:0:0", "[::]"):
        raise ValueError(f"Refusing wildcard or empty spatial bind address: {bind_ip!r}")
    try:
        addr = ipaddress.ip_address(raw)
    except ValueError as exc:
        raise ValueError(f"Invalid spatial bind IP address: {bind_ip!r}") from exc
    if addr.is_unspecified or addr.is_multicast:
        raise ValueError(f"Refusing unspecified/multicast spatial bind address: {bind_ip!r}")
    if not (addr.is_loopback or addr.is_private or addr.is_link_local):
        raise ValueError(f"Refusing non-LAN public spatial bind address: {bind_ip!r}")
    return str(addr)


def _validate_pin(pin: str) -> str:
    if not isinstance(pin, str) or len(pin) != 6 or not pin.isdigit():
        raise ValueError("Spatial pairing PIN must be a 6-digit numeric string")
    return pin


def _write_bytes_atomic(path: Path, data: bytes, *, mode: Optional[int] = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}_", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        if mode is not None and os.name != "nt":
            try:
                os.chmod(tmp_name, mode & 0o700)
            except OSError:
                pass
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def _cert_pem_sha256(cert_pem: bytes) -> str:
    der = ssl.PEM_cert_to_DER_cert(cert_pem.decode("ascii"))
    return hashlib.sha256(der).hexdigest()


def _existing_cert_valid_for_ip(cert_path: Path, key_path: Path, clean_ip: str) -> Optional[str]:
    if not cert_path.is_file() or not key_path.is_file():
        return None
    try:
        cert_pem = cert_path.read_bytes()
        fingerprint = _cert_pem_sha256(cert_pem)
    except Exception:
        return None

    target_addr = ipaddress.ip_address(clean_ip)
    try:
        from cryptography import x509  # type: ignore[import-not-found]

        cert = x509.load_pem_x509_certificate(cert_pem)
        now = datetime.now(timezone.utc)
        not_after = getattr(cert, "not_valid_after_utc", None)
        if not_after is None:
            not_after = cert.not_valid_after.replace(tzinfo=timezone.utc)
        if not_after <= now + timedelta(days=1):
            return None
        san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
        san_ips = set(san.get_values_for_type(x509.IPAddress))
        if target_addr not in san_ips:
            return None
        return fingerprint
    except ImportError:
        try:
            res = subprocess.run(
                ["openssl", "x509", "-in", str(cert_path), "-noout", "-checkend", "86400", "-ext", "subjectAltName"],
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
            if res.returncode == 0 and f"IP Address:{clean_ip}" in res.stdout:
                return fingerprint
        except OSError:
            pass
        return None
    except Exception:
        return None


def ensure_self_signed_cert(bind_ip: str, tls_dir: str | Path) -> tuple[Path, Path, str]:
    """Ensure an atomic self-signed TLS cert+key for LAN/loopback WebXR (Meta Quest Browser).

    Uses `cryptography` (ECDSA P-256 + SAN for bind_ip, 127.0.0.1, localhost) with `openssl` CLI fallback.
    Returns `(cert_path, key_path, sha256_fingerprint)`.
    """
    clean_ip = validate_bind_ip(bind_ip)
    target_dir = Path(tls_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    cert_path = target_dir / "cert.pem"
    key_path = target_dir / "key.pem"

    existing_fp = _existing_cert_valid_for_ip(cert_path, key_path, clean_ip)
    if existing_fp is not None:
        return cert_path, key_path, existing_fp

    bind_addr = ipaddress.ip_address(clean_ip)
    san_ips: list[ipaddress.IPv4Address | ipaddress.IPv6Address] = [bind_addr]
    loopback_v4 = ipaddress.ip_address("127.0.0.1")
    if loopback_v4 not in san_ips:
        san_ips.append(loopback_v4)
    if bind_addr.version == 6:
        loopback_v6 = ipaddress.ip_address("::1")
        if loopback_v6 not in san_ips:
            san_ips.append(loopback_v6)

    cert_pem: Optional[bytes] = None
    key_pem: Optional[bytes] = None

    try:
        from cryptography import x509  # type: ignore[import-not-found]
        from cryptography.hazmat.primitives import hashes, serialization  # type: ignore[import-not-found]
        from cryptography.hazmat.primitives.asymmetric import ec  # type: ignore[import-not-found]
        from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID  # type: ignore[import-not-found]

        private_key = ec.generate_private_key(ec.SECP256R1())
        now = datetime.now(timezone.utc)
        subject = x509.Name(
            [
                x509.NameAttribute(NameOID.ORGANIZATION_NAME, "OpenBridge"),
                x509.NameAttribute(NameOID.COMMON_NAME, f"OpenBridge Spatial Gateway ({clean_ip})"),
            ]
        )
        san_entries: list[x509.GeneralName] = [x509.IPAddress(addr) for addr in san_ips]
        san_entries.append(x509.DNSName("localhost"))

        builder = (
            x509.CertificateBuilder()
            .subject_name(subject)
            .issuer_name(subject)
            .public_key(private_key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(minutes=5))
            .not_valid_after(now + timedelta(days=365))
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(
                x509.KeyUsage(
                    digital_signature=True,
                    content_commitment=False,
                    key_encipherment=True,
                    data_encipherment=False,
                    key_agreement=False,
                    key_cert_sign=False,
                    crl_sign=False,
                    encipher_only=False,
                    decipher_only=False,
                ),
                critical=True,
            )
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .add_extension(x509.SubjectAlternativeName(san_entries), critical=False)
        )
        cert = builder.sign(private_key=private_key, algorithm=hashes.SHA256())
        cert_pem = cert.public_bytes(serialization.Encoding.PEM)
        key_pem = private_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        )
    except ImportError:
        san_list = [f"IP:{addr}" for addr in san_ips] + ["DNS:localhost"]
        with tempfile.TemporaryDirectory(prefix="ob_spatial_tls_") as tmp_dir:
            tmp_path = Path(tmp_dir)
            cnf_path = tmp_path / "openssl.cnf"
            tmp_cert = tmp_path / "cert.pem"
            tmp_key = tmp_path / "key.pem"
            cnf_path.write_text(
                "\n".join(
                    [
                        "[req]",
                        "distinguished_name = req_distinguished_name",
                        "x509_extensions = v3_req",
                        "prompt = no",
                        "[req_distinguished_name]",
                        "O = OpenBridge",
                        f"CN = OpenBridge Spatial Gateway ({clean_ip})",
                        "[v3_req]",
                        "basicConstraints = critical, CA:FALSE",
                        "keyUsage = critical, digitalSignature, keyEncipherment",
                        "extendedKeyUsage = serverAuth",
                        f"subjectAltName = {', '.join(san_list)}",
                    ]
                ),
                encoding="ascii",
            )
            try:
                subprocess.run(
                    [
                        "openssl",
                        "req",
                        "-x509",
                        "-newkey",
                        "ec",
                        "-pkeyopt",
                        "ec_paramgen_curve:prime256v1",
                        "-nodes",
                        "-days",
                        "365",
                        "-config",
                        str(cnf_path),
                        "-extensions",
                        "v3_req",
                        "-keyout",
                        str(tmp_key),
                        "-out",
                        str(tmp_cert),
                    ],
                    check=True,
                    capture_output=True,
                    timeout=30,
                )
            except (OSError, subprocess.CalledProcessError) as exc:
                raise RuntimeError(
                    "Unable to generate self-signed TLS certificate: install 'cryptography' or ensure 'openssl' is on PATH"
                ) from exc
            cert_pem = tmp_cert.read_bytes()
            key_pem = tmp_key.read_bytes()

    assert cert_pem is not None and key_pem is not None
    _write_bytes_atomic(key_path, key_pem, mode=0o600)
    _write_bytes_atomic(cert_path, cert_pem, mode=0o600)
    return cert_path, key_path, _cert_pem_sha256(cert_pem)


def _is_allowed_cors_origin(origin: Optional[str]) -> bool:
    if not isinstance(origin, str) or not origin or "\r" in origin or "\n" in origin:
        return False
    parsed = urlsplit(origin.strip())
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return False
    if parsed.path or parsed.query or parsed.fragment:
        return False
    host = parsed.hostname.strip().lower()
    if host == "localhost":
        return True
    try:
        addr = ipaddress.ip_address(host)
    except ValueError:
        return False
    return bool(addr.is_loopback or addr.is_private or addr.is_link_local)


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(segment: str) -> bytes:
    padded = segment + "=" * (-len(segment) % 4)
    return base64.urlsafe_b64decode(padded.encode("ascii"))


@dataclass(frozen=True)
class SpatialSession:
    session_id: str
    subject: str
    role: SpatialRole
    issued_at: float
    expires_at: float
    auth_method: str = "pin_pair"


class SessionManager:
    """Manages 6-digit PIN / HMAC-SHA256 pairing and bounded-TTL signed Bearer session tokens."""

    def __init__(
        self,
        *,
        pin: Optional[str] = None,
        role_pins: Optional[Mapping[str, str]] = None,
        session_ttl_s: float = DEFAULT_SESSION_TTL_S,
        clock: Callable[[], float] = time.time,
        static_tokens: Optional[Mapping[str, str]] = None,
    ) -> None:
        if not MIN_SESSION_TTL_S <= float(session_ttl_s) <= MAX_SESSION_TTL_S:
            raise ValueError(f"session_ttl_s must be in [{MIN_SESSION_TTL_S}, {MAX_SESSION_TTL_S}]")
        self.pin: str = _validate_pin(pin) if pin is not None else f"{secrets.randbelow(1_000_000):06d}"
        self._role_pins: dict[SpatialRole, str] = {}
        if role_pins:
            for role_key, rpin in role_pins.items():
                self._role_pins[SpatialRole.parse(role_key)] = _validate_pin(rpin)
        self.session_ttl_s = float(session_ttl_s)
        self._clock = clock
        self._secret = secrets.token_bytes(32)
        self._lock = threading.RLock()
        self._sessions: dict[str, SpatialSession] = {}
        self._static_tokens: dict[str, SpatialSession] = {}
        self._failures: dict[str, list[float]] = {}

        if static_tokens:
            for tok, role_name in static_tokens.items():
                self.register_static_token(tok, role_name)

    def register_static_token(self, token: str, role: SpatialRole | str, *, subject: str = "configured-spatial") -> None:
        if not isinstance(token, str) or len(token) < 16:
            raise ValueError("Configured spatial token must be at least 16 characters")
        parsed = SpatialRole.parse(role)
        digest = hashlib.sha256(token.encode("utf-8")).hexdigest()
        now = float(self._clock())
        with self._lock:
            self._static_tokens[digest] = SpatialSession(
                session_id=f"static-{digest[:12]}",
                subject=subject,
                role=parsed,
                issued_at=now,
                expires_at=now + MAX_SESSION_TTL_S * 365,
                auth_method="static_token",
            )

    def _is_locked_out(self, client_ip: str, now: float) -> bool:
        recent = [ts for ts in self._failures.get(client_ip, []) if (now - ts) < PAIR_LOCKOUT_WINDOW_S]
        self._failures[client_ip] = recent
        return len(recent) >= PAIR_MAX_FAILURES

    def _record_failure(self, client_ip: str, now: float) -> None:
        recent = [ts for ts in self._failures.get(client_ip, []) if (now - ts) < PAIR_LOCKOUT_WINDOW_S]
        recent.append(now)
        self._failures[client_ip] = recent

    def _verify_pin_or_hmac(
        self,
        expected_pin: str,
        *,
        pin: Optional[str],
        hmac_hex: Optional[str],
        nonce: Optional[str],
    ) -> bool:
        if isinstance(pin, str) and pin:
            return hmac.compare_digest(pin.strip(), expected_pin)
        if isinstance(hmac_hex, str) and isinstance(nonce, str) and nonce and len(hmac_hex) == 64:
            expected_mac = hmac.new(
                expected_pin.encode("utf-8"),
                nonce.encode("utf-8"),
                hashlib.sha256,
            ).hexdigest()
            return hmac.compare_digest(hmac_hex.lower(), expected_mac)
        return False

    def pair(
        self,
        *,
        pin: Optional[str] = None,
        hmac_hex: Optional[str] = None,
        nonce: Optional[str] = None,
        requested_role: Optional[str] = None,
        device_name: str = "quest-client",
        ttl_s: Optional[float] = None,
        client_ip: str = "127.0.0.1",
    ) -> tuple[int, dict[str, Any]]:
        now = float(self._clock())
        with self._lock:
            if self._is_locked_out(client_ip, now):
                return 429, {"error": "Too many failed pairing attempts", "code": "pair_rate_limited"}

            assigned_role: Optional[SpatialRole] = None
            auth_method = "hmac_pair" if (hmac_hex and nonce) else "pin_pair"

            if self._role_pins:
                for role_candidate, role_pin in self._role_pins.items():
                    if self._verify_pin_or_hmac(role_pin, pin=pin, hmac_hex=hmac_hex, nonce=nonce):
                        assigned_role = role_candidate
                        break

            if assigned_role is None and self._verify_pin_or_hmac(self.pin, pin=pin, hmac_hex=hmac_hex, nonce=nonce):
                if requested_role is not None:
                    try:
                        assigned_role = SpatialRole.parse(requested_role)
                    except ValueError:
                        return 400, {"error": f"Invalid role: {requested_role!r}", "code": "invalid_role"}
                else:
                    assigned_role = SpatialRole.OWNER

            if assigned_role is None:
                self._record_failure(client_ip, now)
                return 401, {"error": "Invalid pairing PIN or HMAC proof", "code": "invalid_pairing"}

            if self._role_pins and requested_role is not None:
                try:
                    req = SpatialRole.parse(requested_role)
                except ValueError:
                    return 400, {"error": f"Invalid role: {requested_role!r}", "code": "invalid_role"}
                rank = {SpatialRole.VIEWER: 0, SpatialRole.DEMO_OPERATOR: 1, SpatialRole.OWNER: 2}
                if rank[req] > rank[assigned_role]:
                    return 403, {"error": "Requested role exceeds PIN privilege", "code": "role_escalation_denied"}
                assigned_role = req

            eff_ttl = self.session_ttl_s
            if ttl_s is not None:
                if isinstance(ttl_s, bool) or not isinstance(ttl_s, (int, float)):
                    return 400, {"error": "ttl_s must be numeric", "code": "invalid_ttl"}
                eff_ttl = max(MIN_SESSION_TTL_S, min(self.session_ttl_s, float(ttl_s)))

            clean_name = (
                "".join(ch for ch in str(device_name or "quest-client") if ch.isalnum() or ch in ("-", "_", " "))[:48].strip()
                or "quest-client"
            )
            sid = f"sp_{secrets.token_hex(12)}"
            expires_at = now + eff_ttl
            session = SpatialSession(
                session_id=sid,
                subject=clean_name,
                role=assigned_role,
                issued_at=now,
                expires_at=expires_at,
                auth_method=auth_method,
            )
            token = self._sign_session(session)
            self._sessions[sid] = session
            self._failures.pop(client_ip, None)
            return 200, {
                "token": token,
                "token_type": "Bearer",
                "session_id": sid,
                "subject": session.subject,
                "role": session.role.value,
                "issued_at": session.issued_at,
                "expires_at": session.expires_at,
                "ttl_s": eff_ttl,
            }

    def _sign_session(self, session: SpatialSession) -> str:
        payload = {
            "sid": session.session_id,
            "sub": session.subject,
            "role": session.role.value,
            "iat": int(session.issued_at),
            "exp": int(session.expires_at),
        }
        payload_b64 = _b64url(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8"))
        sig = hmac.new(self._secret, f"obsp1.{payload_b64}".encode("ascii"), hashlib.sha256).digest()
        return f"obsp1.{payload_b64}.{_b64url(sig)}"

    def authenticate(self, raw_token: Optional[str]) -> Optional[SpatialSession]:
        if not isinstance(raw_token, str) or not raw_token:
            return None
        now = float(self._clock())
        with self._lock:
            static_digest = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
            static_sess = self._static_tokens.get(static_digest)
            if static_sess is not None:
                return static_sess

            parts = raw_token.split(".")
            if len(parts) != 3 or parts[0] != "obsp1":
                return None
            _, payload_b64, sig_b64 = parts
            expected_sig = hmac.new(
                self._secret, f"obsp1.{payload_b64}".encode("ascii"), hashlib.sha256
            ).digest()
            try:
                provided_sig = _b64url_decode(sig_b64)
            except Exception:
                return None
            if not hmac.compare_digest(expected_sig, provided_sig):
                return None
            try:
                payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
            except Exception:
                return None
            sid = payload.get("sid")
            session = self._sessions.get(sid) if isinstance(sid, str) else None
            if session is None:
                return None
            if now > session.expires_at:
                self._sessions.pop(sid, None)
                return None
            return session

    def revoke(self, raw_token: str) -> bool:
        sess = self.authenticate(raw_token)
        if sess is None:
            return False
        with self._lock:
            return self._sessions.pop(sess.session_id, None) is not None


# ---------------- Pure-stdlib RFC 6455 WebSocket helpers ----------------

def ws_accept_key(sec_websocket_key: str) -> str:
    digest = hashlib.sha1((sec_websocket_key.strip() + WS_MAGIC_GUID).encode("ascii")).digest()
    return base64.b64encode(digest).decode("ascii")


def ws_encode_frame(payload: bytes, *, opcode: int = 0x1, fin: bool = True) -> bytes:
    """Encode a server->client RFC 6455 WebSocket frame (unmasked)."""
    first = (0x80 if fin else 0x00) | (opcode & 0x0F)
    length = len(payload)
    if length < 126:
        header = struct.pack("!BB", first, length)
    elif length < 65536:
        header = struct.pack("!BBH", first, 126, length)
    else:
        header = struct.pack("!BBQ", first, 127, length)
    return header + payload


def _ws_has_pending_data(sock: socket.socket) -> bool:
    if isinstance(sock, ssl.SSLSocket):
        try:
            return sock.pending() > 0
        except OSError:
            return False
    return False


def _recv_exact(sock: socket.socket, n: int) -> bytes:
    buf = bytearray()
    while len(buf) < n:
        try:
            chunk = sock.recv(n - len(buf))
        except ssl.SSLWantReadError:
            select.select([sock], [], [], 0.05)
            continue
        except ssl.SSLWantWriteError:
            select.select([], [sock], [], 0.05)
            continue
        except InterruptedError:
            continue
        except ssl.SSLEOFError as exc:
            raise EOFError("WebSocket TLS connection closed") from exc
        if not chunk:
            raise EOFError("WebSocket connection closed")
        buf.extend(chunk)
    return bytes(buf)


def ws_read_frame(sock: socket.socket, *, max_payload: int = WS_MAX_FRAME_BYTES) -> tuple[int, bytes]:
    """Read a single RFC 6455 WebSocket frame (handles masked client frames and unmasked frames)."""
    hdr = _recv_exact(sock, 2)
    b1, b2 = hdr[0], hdr[1]
    opcode = b1 & 0x0F
    masked = bool(b2 & 0x80)
    length = b2 & 0x7F
    if length == 126:
        (length,) = struct.unpack("!H", _recv_exact(sock, 2))
    elif length == 127:
        (length,) = struct.unpack("!Q", _recv_exact(sock, 8))
    if length > max_payload:
        raise ValueError(f"WebSocket frame too large ({length} > {max_payload})")
    mask_key = _recv_exact(sock, 4) if masked else b""
    data = _recv_exact(sock, length) if length else b""
    if masked and data:
        data = bytes(b ^ mask_key[i % 4] for i, b in enumerate(data))
    return opcode, data


# ---------------- Snapshot delta helper ----------------

_DELTA_SECTIONS = (
    "graph",
    "capabilities",
    "hardware_facts",
    "audio_status",
    "crowpanel_status",
    "relays",
    "windows_bridge",
    "multi_pc",
    "anchors",
    "director",
    "privacy_redacted",
)


def compute_snapshot_delta(
    prev: Optional[Mapping[str, Any]],
    curr: Mapping[str, Any],
    *,
    seq: int,
) -> Optional[dict[str, Any]]:
    if prev is None:
        return {
            "type": "full",
            "seq": seq,
            "ts": _utc_now_iso(),
            "data": dict(curr),
        }
    changed: dict[str, Any] = {}
    for section in _DELTA_SECTIONS:
        if prev.get(section) != curr.get(section):
            changed[section] = curr.get(section)
    if not changed:
        return None
    return {
        "type": "delta",
        "seq": seq,
        "ts": _utc_now_iso(),
        "changed": changed,
    }


# ---------------- HTTP / SSE / WebSocket Gateway Server ----------------

class _SpatialHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, server_address: tuple[str, int], gateway: "SpatialGateway") -> None:
        self.gateway = gateway
        if ipaddress.ip_address(server_address[0]).version == 6:
            self.address_family = socket.AF_INET6
        super().__init__(server_address, _SpatialRequestHandler)

    def process_request_thread(self, request: Any, client_address: Any) -> None:
        try:
            if isinstance(request, ssl.SSLSocket):
                request.settimeout(10.0)
                try:
                    request.do_handshake()
                except (ssl.SSLError, OSError):
                    return
                request.settimeout(None)
            self.finish_request(request, client_address)
        except Exception:
            self.handle_error(request, client_address)
        finally:
            self.shutdown_request(request)


class _SpatialRequestHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return

    @property
    def gw(self) -> "SpatialGateway":
        return self.server.gateway  # type: ignore[attr-defined]

    def _send_security_and_cors_headers(self) -> None:
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cross-Origin-Opener-Policy", "same-origin-allow-popups")
        self.send_header("Permissions-Policy", "xr-spatial-tracking=(self)")
        self.send_header("Referrer-Policy", "no-referrer")
        origin = self.headers.get("Origin") if self.headers else None
        if _is_allowed_cors_origin(origin):
            assert origin is not None
            safe_origin = origin.replace("\r", "").replace("\n", "").strip()
            self.send_header("Access-Control-Allow-Origin", safe_origin)
            self.send_header("Vary", "Origin")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, PATCH, DELETE, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type, X-Spatial-Token")
            self.send_header("Access-Control-Max-Age", "600")

    def _send_json(self, status: int, payload: Any, *, extra_headers: Optional[Mapping[str, str]] = None) -> None:
        body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self._send_security_and_cors_headers()
        self.send_header("Connection", "close")
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v.replace("\r", "").replace("\n", ""))
        self.end_headers()
        self.wfile.write(body)
        self.close_connection = True

    def _send_bytes(self, status: int, data: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self._send_security_and_cors_headers()
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(data)
        self.close_connection = True

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self._send_security_and_cors_headers()
        self.send_header("Content-Length", "0")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True

    def _extract_token(self, *, allow_query: bool = False, query: Optional[Mapping[str, list[str]]] = None) -> Optional[str]:
        auth = self.headers.get("Authorization")
        if isinstance(auth, str) and auth.lower().startswith("bearer "):
            tok = auth[7:].strip()
            if tok:
                return tok
        x_tok = self.headers.get("X-Spatial-Token")
        if isinstance(x_tok, str) and x_tok.strip():
            return x_tok.strip()
        if allow_query and query:
            vals = query.get("token")
            if vals and isinstance(vals[0], str) and vals[0].strip():
                return vals[0].strip()
        return None

    def _require_auth(
        self,
        *,
        allow_query: bool = False,
        query: Optional[Mapping[str, list[str]]] = None,
    ) -> Optional[SpatialSession]:
        token = self._extract_token(allow_query=allow_query, query=query)
        sess = self.gw.sessions.authenticate(token)
        if sess is None:
            self._send_json(
                401,
                {"error": "Authentication required", "code": "unauthorized"},
                extra_headers={"WWW-Authenticate": "Bearer"},
            )
            return None
        return sess

    def _read_json_body(self) -> tuple[Optional[dict[str, Any]], Optional[tuple[int, dict[str, Any]]]]:
        if self.headers.get("Transfer-Encoding"):
            return None, (400, {"error": "Chunked transfer encoding not supported", "code": "bad_request"})
        raw_len = self.headers.get("Content-Length")
        if raw_len is None:
            return {}, None
        try:
            length = int(raw_len)
        except ValueError:
            return None, (400, {"error": "Invalid Content-Length", "code": "bad_request"})
        if length < 0:
            return None, (400, {"error": "Negative Content-Length", "code": "bad_request"})
        if length > MAX_BODY_BYTES:
            return None, (413, {"error": f"Payload exceeds {MAX_BODY_BYTES} bytes", "code": "payload_too_large"})
        if length == 0:
            return {}, None
        raw = self.rfile.read(length)
        if len(raw) > MAX_BODY_BYTES:
            return None, (413, {"error": f"Payload exceeds {MAX_BODY_BYTES} bytes", "code": "payload_too_large"})
        try:
            parsed = json.loads(raw.decode("utf-8"))
        except Exception:
            return None, (400, {"error": "Invalid JSON body", "code": "invalid_json"})
        if not isinstance(parsed, dict):
            return None, (400, {"error": "JSON object body required", "code": "invalid_json"})
        return parsed, None

    def _serve_webxr(self, path: str) -> None:
        root = self.gw.webxr_dir
        if root is None or not root.is_dir():
            self._send_json(404, {"error": "WebXR static assets not enabled", "code": "webxr_disabled"})
            return
        rel = unquote(path[len("/xr"):]).lstrip("/")
        if not rel:
            rel = "index.html"
        if "\x00" in rel or "\\" in rel or ".." in rel.split("/"):
            self._send_json(403, {"error": "Forbidden path", "code": "path_traversal_blocked"})
            return
        root_resolved = root.resolve()
        candidate = (root_resolved / rel).resolve()
        try:
            inside = candidate.is_relative_to(root_resolved)
        except AttributeError:  # pragma: no cover
            inside = str(candidate).startswith(str(root_resolved))
        if not inside:
            self._send_json(403, {"error": "Forbidden path", "code": "path_traversal_blocked"})
            return
        if candidate.is_dir():
            candidate = (candidate / "index.html").resolve()
            if not candidate.is_relative_to(root_resolved):
                self._send_json(403, {"error": "Forbidden path", "code": "path_traversal_blocked"})
                return
        if not candidate.is_file():
            self._send_json(404, {"error": "Asset not found", "code": "not_found"})
            return
        suffix = candidate.suffix.lower()
        ctype = _EXTRA_MIME_TYPES.get(suffix) or mimetypes.guess_type(str(candidate))[0] or "application/octet-stream"
        self._send_bytes(200, candidate.read_bytes(), ctype)

    def _handle_sse_stream(self, query: Mapping[str, list[str]]) -> None:
        max_events: Optional[int] = None
        if "max_events" in query:
            try:
                max_events = max(1, min(1000, int(query["max_events"][0])))
            except (ValueError, IndexError):
                max_events = None

        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self._send_security_and_cors_headers()
        self.send_header("Connection", "keep-alive")
        self.end_headers()

        prev_snap: Optional[dict[str, Any]] = None
        seq = 0
        sent = 0
        interval = self.gw.stream_interval_s
        last_heartbeat = time.monotonic()

        try:
            while not self.gw._stop_event.is_set():
                curr = self.gw.build_snapshot()
                delta = compute_snapshot_delta(prev_snap, curr, seq=seq + 1)
                if delta is not None:
                    seq += 1
                    prev_snap = curr
                    chunk = f"id: {seq}\nevent: {delta['type']}\ndata: {json.dumps(delta, separators=(',', ':'))}\n\n".encode("utf-8")
                    self.wfile.write(chunk)
                    self.wfile.flush()
                    sent += 1
                    last_heartbeat = time.monotonic()
                    if max_events is not None and sent >= max_events:
                        break
                elif (time.monotonic() - last_heartbeat) >= 0.5:
                    self.wfile.write(b": keepalive\n\n")
                    self.wfile.flush()
                    last_heartbeat = time.monotonic()
                self.gw.wait_for_change(timeout=interval)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            pass
        finally:
            self.close_connection = True

    def _handle_websocket(self) -> None:
        upgrade = (self.headers.get("Upgrade") or "").strip().lower()
        connection = (self.headers.get("Connection") or "").lower()
        ws_key = self.headers.get("Sec-WebSocket-Key")
        if upgrade != "websocket" or "upgrade" not in connection or not ws_key or "\r" in ws_key or "\n" in ws_key:
            self._send_json(400, {"error": "Invalid WebSocket upgrade headers", "code": "bad_websocket_upgrade"})
            return

        accept = ws_accept_key(ws_key)
        handshake = (
            "HTTP/1.1 101 Switching Protocols\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Accept: {accept}\r\n"
            "\r\n"
        ).encode("ascii")
        self.connection.sendall(handshake)

        prev_snap: Optional[dict[str, Any]] = None
        seq = 0
        interval = self.gw.stream_interval_s
        last_push = 0.0

        try:
            curr = self.gw.build_snapshot()
            seq += 1
            init_delta = compute_snapshot_delta(None, curr, seq=seq)
            assert init_delta is not None
            self.connection.sendall(ws_encode_frame(json.dumps(init_delta, separators=(",", ":")).encode("utf-8"), opcode=0x1))
            prev_snap = curr
            last_push = time.monotonic()

            while not self.gw._stop_event.is_set():
                has_data = _ws_has_pending_data(self.connection)
                if not has_data:
                    ready, _, _ = select.select([self.connection], [], [], min(interval, 0.05))
                    has_data = bool(ready)
                if has_data:
                    opcode, data = ws_read_frame(self.connection)
                    if opcode == 0x8:
                        try:
                            self.connection.sendall(ws_encode_frame(b"", opcode=0x8))
                        except OSError:
                            pass
                        break
                    if opcode == 0x9:
                        self.connection.sendall(ws_encode_frame(data, opcode=0xA))
                    elif opcode == 0x1:
                        try:
                            msg = json.loads(data.decode("utf-8"))
                        except Exception:
                            msg = {}
                        mtype = msg.get("type") if isinstance(msg, dict) else None
                        if mtype == "ping":
                            pong_msg = json.dumps({"type": "pong", "ts": _utc_now_iso()}, separators=(",", ":")).encode("utf-8")
                            self.connection.sendall(ws_encode_frame(pong_msg, opcode=0x1))
                        elif mtype == "request_snapshot":
                            curr = self.gw.build_snapshot()
                            seq += 1
                            full_msg = compute_snapshot_delta(None, curr, seq=seq)
                            assert full_msg is not None
                            self.connection.sendall(ws_encode_frame(json.dumps(full_msg, separators=(",", ":")).encode("utf-8"), opcode=0x1))
                            prev_snap = curr
                            last_push = time.monotonic()

                now = time.monotonic()
                if (now - last_push) >= interval:
                    curr = self.gw.build_snapshot()
                    delta = compute_snapshot_delta(prev_snap, curr, seq=seq + 1)
                    if delta is not None:
                        seq += 1
                        prev_snap = curr
                        self.connection.sendall(ws_encode_frame(json.dumps(delta, separators=(",", ":")).encode("utf-8"), opcode=0x1))
                    last_push = now
        except (EOFError, ValueError, BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            pass
        finally:
            self.close_connection = True

    def do_GET(self) -> None:
        if len(self.path.encode("utf-8", errors="ignore")) > MAX_URL_BYTES:
            self._send_json(414, {"error": "Request URI too long", "code": "uri_too_long"})
            return
        parsed = urlsplit(self.path)
        path = parsed.path
        query = parse_qs(parsed.query, keep_blank_values=False)

        if path == "/spatial/v1/health":
            self._send_json(
                200,
                {
                    "ok": True,
                    "service": "openbridge-spatial-gateway",
                    "version": "1",
                    "scheme": self.gw.scheme,
                    "ws_scheme": self.gw.ws_scheme,
                    "tls": self.gw.tls,
                    "cert_sha256": self.gw.cert_sha256,
                    "bind_ip": self.gw.bind_ip,
                    "port": self.gw.port,
                    "requires_pairing": True,
                    "webxr_enabled": bool(self.gw.webxr_dir and self.gw.webxr_dir.is_dir()),
                    "director_act": self.gw.director.current_act.value,
                    "privacy_mode": self.gw.director.privacy_mode,
                },
            )
            return

        if path == "/xr" or path.startswith("/xr/"):
            self._serve_webxr(path)
            return

        allow_query_tok = path in ("/spatial/v1/stream", "/spatial/v1/ws")
        session = self._require_auth(allow_query=allow_query_tok, query=query)
        if session is None:
            return

        decision = self.gw.rbac.authorize_http(session.role, "GET", path, subject=session.subject)
        if not decision.allowed:
            self._send_json(403, {"error": "Forbidden", "code": decision.reason})
            return

        if path == "/spatial/v1/snapshot":
            self._send_json(200, self.gw.build_snapshot())
            return

        if path == "/spatial/v1/anchors":
            room_id = query.get("room_id", [None])[0]
            resolved_flag = query.get("resolved", ["0"])[0] in ("1", "true", "yes")
            if resolved_flag:
                graph, _ = self.gw.fetch_upstream_json("/api/v2/graph")
                rows = self.gw.anchor_store.resolve_anchors(graph or {})
                if room_id is not None:
                    rows = [r for r in rows if r.get("room_id") == room_id]
                self._send_json(200, {"anchors": rows})
            else:
                anchors = [a.to_dict() for a in self.gw.anchor_store.list_anchors(room_id=room_id)]
                self._send_json(200, {"anchors": anchors})
            return

        if path == "/spatial/v1/director":
            self._send_json(200, self.gw.director.state())
            return

        if path == "/spatial/v1/stream":
            self._handle_sse_stream(query)
            return

        if path == "/spatial/v1/ws":
            self._handle_websocket()
            return

        if path.startswith("/api/v2/"):
            if path not in ALLOWED_GET_ROUTES:
                self._send_json(403, {"error": "Route not allowed on Spatial Gateway", "code": "route_not_allowed"})
                return
            target = f"{path}?{parsed.query}" if parsed.query else path
            status, payload = self.gw.relay_to_upstream("GET", target)
            self._send_json(status, payload)
            return

        self._send_json(404, {"error": "Not found", "code": "not_found"})

    def do_POST(self) -> None:
        if len(self.path.encode("utf-8", errors="ignore")) > MAX_URL_BYTES:
            self._send_json(414, {"error": "Request URI too long", "code": "uri_too_long"})
            return
        path = urlsplit(self.path).path

        if path == "/spatial/v1/pair":
            body, err = self._read_json_body()
            if err is not None:
                self._send_json(err[0], err[1])
                return
            assert body is not None
            client_ip = self.client_address[0] if self.client_address else "127.0.0.1"
            status, payload = self.gw.sessions.pair(
                pin=body.get("pin"),
                hmac_hex=body.get("hmac"),
                nonce=body.get("nonce"),
                requested_role=body.get("role"),
                device_name=str(body.get("device_name") or "quest-client"),
                ttl_s=body.get("ttl_s"),
                client_ip=client_ip,
            )
            self._send_json(status, payload)
            return

        session = self._require_auth()
        if session is None:
            return

        body, err = self._read_json_body()
        if err is not None:
            self._send_json(err[0], err[1])
            return
        assert body is not None

        if path == "/spatial/v1/unpair":
            tok = self._extract_token() or ""
            revoked = self.gw.sessions.revoke(tok)
            self._send_json(200, {"ok": True, "revoked": revoked})
            return

        if path.startswith("/api/v2/") and path not in ALLOWED_POST_ROUTES:
            self._send_json(403, {"error": "Route not allowed on Spatial Gateway", "code": "route_not_allowed"})
            return

        if path == "/api/v2/execute":
            body, execute_error = normalize_execute_body(body)
            if execute_error is not None:
                self._send_json(400, execute_error)
                return
            assert body is not None

        decision = self.gw.rbac.authorize_http(session.role, "POST", path, body=body, subject=session.subject)
        if not decision.allowed:
            self._send_json(
                403,
                {
                    "error": f"Action forbidden for role {session.role.value}",
                    "code": decision.reason,
                    "role": session.role.value,
                },
            )
            return

        if is_slider_command(path, body):
            target_id = str(body.get("device_key") or body.get("target") or body.get("primitive") or "slider")
            burst_key = f"{session.session_id}:{target_id}"
            allowed, retry_after = self.gw.burst_guard.check_and_consume(burst_key)
            if not allowed:
                self._send_json(
                    429,
                    {
                        "error": "Slider rate limit exceeded",
                        "code": "slider_rate_limited",
                        "retry_after_s": retry_after,
                        "min_interval_s": self.gw.burst_guard.min_interval_s,
                        "burst": self.gw.burst_guard.burst,
                    },
                    extra_headers={"Retry-After": str(max(1, int(retry_after + 0.999)))},
                )
                return

        if path == "/spatial/v1/anchors":
            try:
                anchor = self.gw.anchor_store.upsert(body)
            except (ValueError, OverflowError) as exc:
                self._send_json(400, {"error": str(exc), "code": "invalid_anchor"})
                return
            self.gw.notify_change("anchor_upsert")
            self._send_json(200, {"ok": True, "anchor": anchor.to_dict()})
            return

        if path == "/spatial/v1/director/act":
            try:
                if "act" in body:
                    st = self.gw.director.set_act(body["act"])
                elif body.get("action") == "next":
                    st = self.gw.director.next_act(wrap=bool(body.get("wrap", False)))
                elif body.get("action") == "prev":
                    st = self.gw.director.prev_act(wrap=bool(body.get("wrap", False)))
                elif body.get("action") == "reset":
                    st = self.gw.director.reset()
                else:
                    raise ValueError("Provide 'act' or 'action' in ('next', 'prev', 'reset')")
            except ValueError as exc:
                self._send_json(400, {"error": str(exc), "code": "invalid_act"})
                return
            self.gw.notify_change("director_act")
            self._send_json(200, st)
            return

        if path == "/spatial/v1/director/privacy":
            if not isinstance(body.get("privacy_mode"), bool):
                self._send_json(400, {"error": "privacy_mode boolean required", "code": "invalid_privacy_mode"})
                return
            st = self.gw.director.set_privacy_mode(body["privacy_mode"])
            self.gw.notify_change("director_privacy")
            self._send_json(200, st)
            return

        if path == "/api/v2/crowpanel/ask" and home_questions.topic_of(body.get("text")):
            self._send_json(200, home_questions.answer(body["text"], body.get("lang"), self.gw.build_snapshot()))
            return

        if path in ALLOWED_POST_ROUTES:
            relay_body = execute_body_for_upstream(body) if path == "/api/v2/execute" else body
            status, payload = self.gw.relay_to_upstream("POST", path, body=relay_body)
            if 200 <= status < 300:
                self.gw.notify_change(f"relay:{path}")
            self._send_json(status, payload)
            return

        self._send_json(404, {"error": "Not found", "code": "not_found"})

    def do_PATCH(self) -> None:
        if len(self.path.encode("utf-8", errors="ignore")) > MAX_URL_BYTES:
            self._send_json(414, {"error": "Request URI too long", "code": "uri_too_long"})
            return
        path = urlsplit(self.path).path
        session = self._require_auth()
        if session is None:
            return
        body, err = self._read_json_body()
        if err is not None:
            self._send_json(err[0], err[1])
            return
        assert body is not None
        decision = self.gw.rbac.authorize_http(session.role, "PATCH", path, body=body, subject=session.subject)
        if not decision.allowed:
            self._send_json(403, {"error": "Forbidden", "code": decision.reason, "role": session.role.value})
            return
        if path.startswith("/spatial/v1/anchors/"):
            anchor_id = unquote(path[len("/spatial/v1/anchors/"):]).strip("/")
            try:
                anchor_id = _validate_id(anchor_id, "anchor_id")
            except ValueError:
                self._send_json(400, {"error": "Invalid anchor_id", "code": "invalid_anchor_id"})
                return
            if self.gw.anchor_store.get(anchor_id) is None:
                self._send_json(404, {"error": "Anchor not found", "code": "not_found"})
                return
            try:
                anchor = self.gw.anchor_store.upsert({**body, "anchor_id": anchor_id})
            except (ValueError, OverflowError) as exc:
                self._send_json(400, {"error": str(exc), "code": "invalid_anchor"})
                return
            self.gw.notify_change("anchor_patch")
            self._send_json(200, {"ok": True, "anchor": anchor.to_dict()})
            return
        self._send_json(404, {"error": "Not found", "code": "not_found"})

    def do_DELETE(self) -> None:
        if len(self.path.encode("utf-8", errors="ignore")) > MAX_URL_BYTES:
            self._send_json(414, {"error": "Request URI too long", "code": "uri_too_long"})
            return
        path = urlsplit(self.path).path
        session = self._require_auth()
        if session is None:
            return
        decision = self.gw.rbac.authorize_http(session.role, "DELETE", path, subject=session.subject)
        if not decision.allowed:
            self._send_json(403, {"error": "Forbidden", "code": decision.reason, "role": session.role.value})
            return
        if path.startswith("/spatial/v1/anchors/"):
            anchor_id = unquote(path[len("/spatial/v1/anchors/"):]).strip("/")
            try:
                anchor_id = _validate_id(anchor_id, "anchor_id")
            except ValueError:
                self._send_json(400, {"error": "Invalid anchor_id", "code": "invalid_anchor_id"})
                return
            deleted = self.gw.anchor_store.delete(anchor_id)
            if not deleted:
                self._send_json(404, {"error": "Anchor not found", "code": "not_found"})
                return
            self.gw.notify_change("anchor_delete")
            self._send_json(200, {"ok": True, "deleted": anchor_id})
            return
        self._send_json(404, {"error": "Not found", "code": "not_found"})


class SpatialGateway:
    """Opt-in authenticated LAN Spatial Gateway for Meta Quest & WebXR clients."""

    def __init__(
        self,
        bind_ip: str,
        port: int = DEFAULT_SPATIAL_PORT,
        *,
        upstream_host: str = "127.0.0.1",
        upstream_port: int = 18765,
        pin: Optional[str] = None,
        role_pins: Optional[Mapping[str, str]] = None,
        session_ttl_s: float = DEFAULT_SESSION_TTL_S,
        anchors_path: Optional[str | Path] = None,
        anchor_store: Optional[SpatialAnchorStore] = None,
        director: Optional[DemoDirector] = None,
        rbac: Optional[SpatialRbacPolicy] = None,
        burst_guard: Optional[SliderBurstGuard] = None,
        webxr_dir: Optional[str | Path] = None,
        local_server: Any = None,
        upstream_timeout_s: float = 5.0,
        stream_interval_s: float = DEFAULT_STREAM_INTERVAL_S,
        static_tokens: Optional[Mapping[str, str]] = None,
        clock: Callable[[], float] = time.time,
        tls: bool = False,
        cert_file: Optional[str | Path] = None,
        key_file: Optional[str | Path] = None,
        tls_dir: Optional[str | Path] = None,
    ) -> None:
        self.bind_ip: str = validate_bind_ip(bind_ip)
        if not isinstance(port, int) or isinstance(port, bool) or not 0 <= port <= 65535:
            raise ValueError("Spatial gateway port must be an integer 0..65535")
        if upstream_host not in ("127.0.0.1", "localhost"):
            raise ValueError("Spatial gateway upstream_host must be loopback (127.0.0.1)")
        if (cert_file is None) != (key_file is None):
            raise ValueError("cert_file and key_file must both be provided together")

        self.port: int = port
        self.upstream_host: str = "127.0.0.1"
        self.upstream_port: int = int(upstream_port)
        self.upstream_timeout_s: float = float(upstream_timeout_s)
        self.stream_interval_s: float = max(0.05, float(stream_interval_s))
        self.local_server = local_server

        self.tls: bool = bool(tls or cert_file is not None or key_file is not None)
        self.scheme: str = "https" if self.tls else "http"
        self.ws_scheme: str = "wss" if self.tls else "ws"
        self.cert_path: Optional[Path] = Path(cert_file) if cert_file is not None else None
        self.key_path: Optional[Path] = Path(key_file) if key_file is not None else None
        if tls_dir is not None:
            self.tls_dir: Optional[Path] = Path(tls_dir)
        elif anchors_path is not None:
            self.tls_dir = Path(anchors_path).parent / "spatial_tls"
        else:
            self.tls_dir = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / ".local" / "share"))) / "OpenBridge" / "spatial_tls"
        self.cert_sha256: Optional[str] = None

        self.sessions = SessionManager(
            pin=pin,
            role_pins=role_pins,
            session_ttl_s=session_ttl_s,
            clock=clock,
            static_tokens=static_tokens,
        )
        self.anchor_store: SpatialAnchorStore = anchor_store if anchor_store is not None else SpatialAnchorStore(anchors_path)
        self.director: DemoDirector = director if director is not None else DemoDirector()
        self.rbac: SpatialRbacPolicy = rbac if rbac is not None else SpatialRbacPolicy()
        self.burst_guard: SliderBurstGuard = (
            burst_guard if burst_guard is not None else SliderBurstGuard(min_interval_s=MIN_INTERVAL_S, burst=SLIDER_BURST)
        )

        if webxr_dir is None:
            default_xr = Path(__file__).resolve().parents[2] / "xr" / "webxr-openbridge"
            self.webxr_dir: Optional[Path] = default_xr if default_xr.is_dir() else None
        else:
            self.webxr_dir = Path(webxr_dir)

        self._httpd: Optional[_SpatialHTTPServer] = None
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._change_cond = threading.Condition()
        self._change_seq = 0
        self._slow_ep_lock = threading.Lock()
        self._slow_ep_jobs: dict[str, _UpstreamJob] = {}
        self._slow_ep_late: dict[str, tuple[float, Optional[Any], Optional[str]]] = {}
        self._air_lock = threading.Lock()
        self._air_started: Optional[float] = None
        self._air_live: dict[str, tuple[Mapping[str, Any], str, float]] = {}
        self._presence_started: Optional[float] = None
        self._presence_busy = False
        self._presence_seen: dict[str, str] = {}
        anchors = self.anchor_store.path
        self.live_stats = LiveStats(
            lambda: self.local_server, anchors.with_name("spatial_last_readings.json") if anchors is not None else None)

    @property
    def pin(self) -> str:
        return self.sessions.pin

    @property
    def url(self) -> str:
        host = f"[{self.bind_ip}]" if ":" in self.bind_ip else self.bind_ip
        return f"{self.scheme}://{host}:{self.port}"

    @property
    def ws_url(self) -> str:
        host = f"[{self.bind_ip}]" if ":" in self.bind_ip else self.bind_ip
        return f"{self.ws_scheme}://{host}:{self.port}/spatial/v1/ws"

    def start(self) -> "SpatialGateway":
        if self._httpd is not None:
            return self
        self._stop_event.clear()
        httpd = _SpatialHTTPServer((self.bind_ip, self.port), self)
        try:
            if self.tls:
                if self.cert_path is not None and self.key_path is not None:
                    if not self.cert_path.is_file() or not self.key_path.is_file():
                        raise FileNotFoundError(
                            f"TLS cert/key file not found: {self.cert_path}, {self.key_path}"
                        )
                    self.cert_sha256 = _cert_pem_sha256(self.cert_path.read_bytes())
                else:
                    assert self.tls_dir is not None
                    cert_p, key_p, fp = ensure_self_signed_cert(self.bind_ip, self.tls_dir)
                    self.cert_path = cert_p
                    self.key_path = key_p
                    self.cert_sha256 = fp
                ssl_ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
                ssl_ctx.minimum_version = ssl.TLSVersion.TLSv1_2
                ssl_ctx.load_cert_chain(certfile=str(self.cert_path), keyfile=str(self.key_path))
                httpd.socket = ssl_ctx.wrap_socket(
                    httpd.socket,
                    server_side=True,
                    do_handshake_on_connect=False,
                )
        except Exception:
            try:
                httpd.server_close()
            except Exception:
                pass
            raise
        self.port = int(httpd.server_address[1])
        self._httpd = httpd
        thread = threading.Thread(
            target=httpd.serve_forever,
            kwargs={"poll_interval": 0.1},
            name="openbridge-spatial-gateway",
            daemon=True,
        )
        thread.start()
        self._thread = thread
        self.live_stats.start()
        return self

    def stop(self) -> None:
        self._stop_event.set()
        self.live_stats.stop()
        with self._change_cond:
            self._change_cond.notify_all()
        httpd = self._httpd
        self._httpd = None
        if httpd is not None:
            try:
                httpd.shutdown()
            except Exception:
                pass
            try:
                httpd.server_close()
            except Exception:
                pass
        thread = self._thread
        self._thread = None
        if thread is not None and thread.is_alive():
            thread.join(timeout=2.0)

    def __enter__(self) -> "SpatialGateway":
        return self.start()

    def __exit__(self, *_exc: Any) -> None:
        self.stop()

    def notify_change(self, reason: str = "update") -> None:
        with self._change_cond:
            self._change_seq += 1
            self._change_cond.notify_all()

    def wait_for_change(self, timeout: float) -> bool:
        with self._change_cond:
            start_seq = self._change_seq
            self._change_cond.wait(timeout=timeout)
            return self._change_seq != start_seq

    def relay_to_upstream(
        self,
        method: str,
        path_and_query: str,
        *,
        body: Optional[Mapping[str, Any]] = None,
        timeout_s: Optional[float] = None,
    ) -> tuple[int, Any]:
        conn: Optional[http.client.HTTPConnection] = None
        eff_timeout = self.upstream_timeout_s if timeout_s is None else max(0.05, float(timeout_s))
        try:
            conn = http.client.HTTPConnection(
                self.upstream_host,
                self.upstream_port,
                timeout=eff_timeout,
            )
            headers: dict[str, str] = {
                "Host": f"127.0.0.1:{self.upstream_port}",
                "Origin": f"http://127.0.0.1:{self.upstream_port}",
                "Accept": "application/json",
            }
            csrf = getattr(self.local_server, "csrf_token", None) if self.local_server is not None else None
            if isinstance(csrf, str) and csrf:
                headers["X-CSRF-Token"] = csrf

            encoded_body: Optional[bytes] = None
            if method.upper() == "POST":
                encoded_body = json.dumps(body if body is not None else {}, separators=(",", ":")).encode("utf-8")
                if len(encoded_body) > MAX_BODY_BYTES:
                    return 413, {"error": f"Payload exceeds {MAX_BODY_BYTES} bytes", "code": "payload_too_large"}
                headers["Content-Type"] = "application/json"
                headers["Content-Length"] = str(len(encoded_body))

            conn.request(method.upper(), path_and_query, body=encoded_body, headers=headers)
            resp = conn.getresponse()
            raw = resp.read(2 * 1024 * 1024)
            try:
                parsed = json.loads(raw.decode("utf-8")) if raw else {}
            except Exception:
                parsed = {"raw": raw.decode("utf-8", errors="replace")[:512]}
            return resp.status, parsed
        except (OSError, http.client.HTTPException) as exc:
            return 502, {"error": f"Upstream OpenBridge unavailable: {type(exc).__name__}", "code": "upstream_unavailable"}
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass

    def fetch_upstream_json(
        self,
        path: str,
        *,
        timeout_s: Optional[float] = None,
    ) -> tuple[Optional[Any], Optional[str]]:
        status, data = self.relay_to_upstream("GET", path, timeout_s=timeout_s)
        if 200 <= status < 300:
            return data, None
        return None, f"http_{status}"

    def _windows_bridge_status(self, graph: Mapping[str, Any]) -> dict[str, Any]:
        wb = getattr(self.local_server, "windows_bridge", None) if self.local_server is not None else None
        if wb is not None:
            hello = getattr(wb, "hello", None) or {}
            is_conn = False
            try:
                is_conn = bool(wb.connected())
            except Exception:
                is_conn = False
            return {
                "configured": True,
                "connected": is_conn,
                "agent_id": hello.get("agent_id"),
                "arch": hello.get("arch"),
                "version": hello.get("version"),
                "channel": getattr(wb, "channel", None) or hello.get("channel"),
                "peer_ip": getattr(wb, "peer_ip", None),
                "last_error": getattr(wb, "last_error", None),
            }

        remote_agents: list[dict[str, Any]] = []
        for dev in graph.get("devices") or ():
            if not isinstance(dev, Mapping):
                continue
            caps = dev.get("capabilities") or ()
            has_wb = any(isinstance(c, Mapping) and c.get("name") == "windows_diagnostics" for c in caps)
            if has_wb:
                facts = dev.get("facts") if isinstance(dev.get("facts"), Mapping) else {}
                ip_fact = facts.get("ip") if isinstance(facts.get("ip"), Mapping) else {}
                remote_agents.append(
                    {
                        "device_key": dev.get("key"),
                        "label": dev.get("label"),
                        "peer_ip": ip_fact.get("value"),
                        "last_seen": dev.get("last_seen"),
                    }
                )
        return {
            "configured": bool(remote_agents),
            "connected": bool(remote_agents),
            "agent_id": remote_agents[0]["label"] if remote_agents else None,
            "peer_ip": remote_agents[0]["peer_ip"] if remote_agents else None,
            "remote_agents": remote_agents,
        }

    def _build_multi_pc_summary(
        self,
        graph: Mapping[str, Any],
        hardware_facts: Optional[Any],
        relays: Optional[Any],
        windows_bridge: Mapping[str, Any],
    ) -> dict[str, Any]:
        hw_devices = hardware_facts.get("devices", []) if isinstance(hardware_facts, Mapping) else []
        local_pc = None
        for item in hw_devices:
            if isinstance(item, Mapping) and item.get("category") in ("computer", "pc", "host", None):
                local_pc = item
                break
        if local_pc is None and hw_devices:
            local_pc = hw_devices[0]

        remote_pcs: list[dict[str, Any]] = []
        seen_keys: set[str] = set()
        if windows_bridge.get("connected"):
            remote_pcs.append(
                {
                    "source": "windows_bridge",
                    "agent_id": windows_bridge.get("agent_id"),
                    "peer_ip": windows_bridge.get("peer_ip"),
                    "channel": windows_bridge.get("channel"),
                    "connected": True,
                }
            )
        relay_rows = []
        if isinstance(relays, Mapping):
            relay_rows = relays.get("relays") or relays.get("devices") or []
        elif isinstance(relays, list):
            relay_rows = relays
        for row in relay_rows:
            if isinstance(row, Mapping):
                rkey = str(row.get("device_key") or row.get("relay_id") or row.get("id") or "")
                if rkey:
                    seen_keys.add(rkey)
                remote_pcs.append(
                    {
                        "source": "companion_relay",
                        "device_key": rkey or None,
                        "label": row.get("label") or row.get("name"),
                        "paired": bool(row.get("paired", True)),
                        "fresh_s": row.get("fresh_s"),
                    }
                )
        for dev in graph.get("devices") or ():
            if not isinstance(dev, Mapping):
                continue
            dkey = str(dev.get("key") or "")
            if dev.get("category") == "computer" and dkey and dkey not in seen_keys:
                remote_pcs.append(
                    {
                        "source": "graph",
                        "device_key": dkey,
                        "label": dev.get("label"),
                        "last_seen": dev.get("last_seen"),
                    }
                )
        return {
            "local_pc": local_pc,
            "remote_pcs": remote_pcs,
            "remote_count": len(remote_pcs),
        }

    def _live_air(self) -> dict[str, tuple[Mapping[str, Any], str]]:
        """The last AirGradient readings, renewed in the background while a headset is watching.

        Discovery reads the monitor once, at start-up. A reading older than a minute is not shown as current.
        """
        registry = getattr(self.local_server, "fabric_registry", None)
        now = time.monotonic()
        with self._air_lock:
            due = self._air_started is None or now - self._air_started >= AIR_REFRESH_S
            if registry is not None and due:
                self._air_started = now
                threading.Thread(target=self._read_air, args=(registry,), name="spatial-airgradient", daemon=True).start()
            return {k: (measures, seen) for k, (measures, seen, at) in self._air_live.items() if now - at <= AIR_MAX_AGE_S}

    def _read_air(self, registry: Any) -> None:
        readings = read_airgradient_live(registry)
        seen, at = _utc_now_iso(), time.monotonic()
        with self._air_lock:
            self._air_live.update({key: (measures, seen, at) for key, measures in readings.items()})

    def _live_presence(self) -> dict[str, str]:
        """When each device was last seen, renewed every minute in the background while a headset is watching."""
        server = self.local_server
        now = time.monotonic()
        with self._air_lock:
            due = self._presence_started is None or now - self._presence_started >= PRESENCE_REFRESH_S
            if due and not self._presence_busy and getattr(server, "fabric_registry", None) is not None:
                self._presence_started, self._presence_busy = now, True
                threading.Thread(target=self._read_presence, args=(server,), name="spatial-presence", daemon=True).start()
            return dict(self._presence_seen)

    def _read_presence(self, server: Any) -> None:
        try:
            keys = read_present_devices(server)
        except Exception:  # noqa: BLE001 - without an answer the devices simply age, which is the truth
            keys = set()
        seen = _utc_now_iso()
        with self._air_lock:
            self._presence_seen.update({key: seen for key in keys})
            self._presence_busy = False

    def _fetch_once(self, ep: str, *, wait_s: float) -> tuple[Optional[Any], Optional[str]]:
        """One request at a time per endpoint, however often headsets ask.

        A snapshot waits `wait_s`, no longer. The runtime cannot tell that the caller gave up, so asking again while it
        still works piles up its threads (ADB reads take seconds) until it refuses every connection. A late answer is
        kept for the next snapshots instead.
        """
        with self._slow_ep_lock:
            late = self._slow_ep_late.get(ep)
            if late is not None and time.monotonic() - late[0] < (LATE_ANSWER_MAX_AGE_S if late[2] is None else LATE_ERROR_MAX_AGE_S):
                return late[1], late[2]
            kept = late if late is not None and late[2] is None and time.monotonic() - late[0] < KEPT_WHILE_REFRESHING_S.get(ep, 0.0) else None
            job = self._slow_ep_jobs.get(ep)
            if job is None:
                job = self._slow_ep_jobs[ep] = _UpstreamJob()
                threading.Thread(target=self._run_upstream_job, args=(ep, job), name="spatial-upstream", daemon=True).start()
            if kept is not None:
                job.late = True
                return kept[1], None
        job.done.wait(wait_s)
        with self._slow_ep_lock:
            if job.done.is_set():
                return job.data, job.err
            job.late = True
        return None, "http_502"

    def _run_upstream_job(self, ep: str, job: _UpstreamJob) -> None:
        data, err = None, "http_502"
        try:
            data, err = self.fetch_upstream_json(ep, timeout_s=UPSTREAM_JOB_TIMEOUT_S)
        finally:
            with self._slow_ep_lock:
                job.data, job.err = data, err
                self._slow_ep_jobs.pop(ep, None)
                if job.late:
                    self._slow_ep_late[ep] = (time.monotonic(), data, err)
                else:
                    self._slow_ep_late.pop(ep, None)
                job.done.set()

    def build_snapshot(self) -> dict[str, Any]:
        """Aggregate Local OpenBridge PC #1 + remote PCs (WindowsBridge/Companion) + anchors + director."""
        upstream_errors: dict[str, str] = {}
        endpoints = {
            "graph": "/api/v2/graph",
            "capabilities": "/api/v2/capabilities",
            "hardware_facts": "/api/v2/hardware/facts",
            "audio_status": "/api/v2/audio/status",
            "crowpanel_status": "/api/v2/crowpanel/status",
            "relays": "/api/v2/relays",
        }
        snap_timeout = min(self.upstream_timeout_s, 0.8)

        def _fetch_one(item: tuple[str, str]) -> tuple[str, Optional[Any], Optional[str]]:
            key, ep = item
            data, err = self._fetch_once(ep, wait_s=snap_timeout)
            return key, data, err

        fetched: dict[str, Any] = {}
        with ThreadPoolExecutor(max_workers=len(endpoints)) as pool:
            for key, data, err in pool.map(_fetch_one, endpoints.items()):
                fetched[key] = data
                if err is not None:
                    upstream_errors[key] = err

        graph = with_spatial_graph_keys(
            fetched["graph"] if isinstance(fetched["graph"], Mapping) else {"devices": [], "links": []}
        )
        graph = with_observed_facts(graph, getattr(self.local_server, "fabric_snapshot", None))
        graph = with_clear_names(graph, getattr(self.local_server, "fabric_snapshot", None))
        graph = with_live_presence(graph, self._live_presence())
        graph = with_live_air(graph, self._live_air())
        graph = with_live_facts(graph, self.live_stats.facts())
        windows_bridge = self._windows_bridge_status(graph)
        multi_pc = self._build_multi_pc_summary(
            graph,
            fetched["hardware_facts"],
            fetched["relays"],
            windows_bridge,
        )
        resolved_anchors = self.anchor_store.resolve_anchors(graph)
        # Unwrap upstream /api/v2/capabilities wrapper dict to satisfy client List<CapabilityDescriptor> contract.
        raw_caps = fetched["capabilities"]
        unwrapped_caps = raw_caps.get("capabilities") if isinstance(raw_caps, Mapping) else raw_caps
        capabilities = unwrapped_caps if isinstance(unwrapped_caps, list) else []

        snapshot: dict[str, Any] = {
            "schema_version": 1,
            "generated_at": _utc_now_iso(),
            "graph": graph,
            "capabilities": capabilities,
            "hardware_facts": fetched["hardware_facts"],
            "audio_status": fetched["audio_status"],
            "crowpanel_status": fetched["crowpanel_status"],
            "relays": fetched["relays"],
            "windows_bridge": windows_bridge,
            "multi_pc": multi_pc,
            "anchors": resolved_anchors,
            "director": self.director.state(),
            "upstream_errors": upstream_errors,
            "privacy_redacted": False,
        }
        return self.director.redact_snapshot(snapshot)
