"""Spatial Director Mode (5-act state machine), RBAC policy, privacy redaction, and anti-burst guard."""
from __future__ import annotations

import copy
from datetime import datetime, timezone
from enum import Enum
import ipaddress
import re
import threading
import time
from typing import Any, Callable, Mapping, Optional

from src.runtime.rbac import (
    ADMIN_PERMISSIONS,
    AuthorizationDecision,
    Principal,
    RbacPolicy,
    VIEWER_PERMISSIONS,
)

# Anti-burst rate limits for Quest volume / brightness / slider commands
MIN_INTERVAL_S: float = 0.5
SLIDER_BURST: int = 8


class SpatialRole(str, Enum):
    VIEWER = "VIEWER"
    DEMO_OPERATOR = "DEMO_OPERATOR"
    OWNER = "OWNER"

    @classmethod
    def parse(cls, value: "SpatialRole | str") -> "SpatialRole":
        if isinstance(value, cls):
            return value
        if not isinstance(value, str):
            raise ValueError(f"Invalid spatial role: {value!r}")
        normalized = value.strip().upper()
        try:
            return cls(normalized)
        except ValueError as exc:
            raise ValueError(f"Unknown spatial role: {value!r}") from exc


DEMO_OPERATOR_ALLOWED_PRIMITIVES: frozenset[str] = frozenset(
    {
        "esphome",
        "light",
        "switch",
        "media_set",
        "media_undo",
        "volume",
        "crowpanel",
    }
)

DEMO_OPERATOR_ALLOWED_PREFIXES: tuple[str, ...] = (
    "esphome_",
    "esphome.",
    "light_",
    "light.",
    "switch_",
    "switch.",
    "volume_",
    "crowpanel_",
    "crowpanel.",
)

DEMO_OPERATOR_BLOCKED_PRIMITIVES: frozenset[str] = frozenset(
    {
        "pc_job",
        "pc_run",
        "pc_open_url",
        "ota",
        "restart",
        "reboot",
        "shutdown",
        "exec.run",
        "firmware",
        "firmware_update",
        "set_wifi",
        "panel.set_wifi",
        "wifi",
        "android_optional_app_state",
        "relay_revoke",
    }
)

DEMO_OPERATOR_BLOCKED_TOKENS: tuple[str, ...] = (
    "pc_job",
    "pc_run",
    "pc_open_url",
    "ota",
    "restart",
    "reboot",
    "shutdown",
    "exec.run",
    "set_wifi",
)

SPATIAL_ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    "viewer": VIEWER_PERMISSIONS | frozenset({"spatial:read"}),
    "demo_operator": VIEWER_PERMISSIONS
    | frozenset(
        {
            "spatial:read",
            "spatial:demo_execute",
            "spatial:anchors:write",
            "spatial:director:write",
        }
    ),
    "owner": ADMIN_PERMISSIONS
    | frozenset(
        {
            "spatial:read",
            "spatial:demo_execute",
            "spatial:execute",
            "spatial:anchors:write",
            "spatial:director:write",
        }
    ),
}

_ROLE_TO_RBAC_KEY: dict[SpatialRole, str] = {
    SpatialRole.VIEWER: "viewer",
    SpatialRole.DEMO_OPERATOR: "demo_operator",
    SpatialRole.OWNER: "owner",
}


def _normalize_primitive_name(name: Any) -> str:
    if not isinstance(name, str):
        return ""
    return name.strip().lower()


def _is_blocked_for_demo(primitive: str) -> bool:
    if not primitive:
        return True
    if primitive in DEMO_OPERATOR_BLOCKED_PRIMITIVES:
        return True
    for tok in DEMO_OPERATOR_BLOCKED_TOKENS:
        if (
            primitive == tok
            or primitive.startswith(tok + "_")
            or primitive.startswith(tok + ".")
            or f".{tok}" in primitive
            or f"_{tok}" in primitive
        ):
            return True
    return False


def _is_allowed_for_demo(primitive: str) -> bool:
    if _is_blocked_for_demo(primitive):
        return False
    if primitive in DEMO_OPERATOR_ALLOWED_PRIMITIVES:
        return True
    return any(primitive.startswith(prefix) for prefix in DEMO_OPERATOR_ALLOWED_PREFIXES)


class SpatialRbacPolicy:
    """RBAC enforcement for Spatial Gateway, backed by OpenBridge's core `RbacPolicy`."""

    def __init__(self) -> None:
        self._rbac = RbacPolicy(enabled=True, role_permissions=SPATIAL_ROLE_PERMISSIONS)

    def principal_for(
        self,
        subject: str,
        role: SpatialRole | str,
        *,
        auth_method: str = "spatial_session",
    ) -> Principal:
        parsed = SpatialRole.parse(role)
        return Principal(
            subject=subject,
            roles=frozenset({_ROLE_TO_RBAC_KEY[parsed]}),
            auth_method=auth_method,
            claims={"spatial_role": parsed.value},
        )

    def can_execute_primitive(
        self,
        role: SpatialRole | str,
        primitive: str,
        *,
        consent: Optional[bool] = None,
        require_consent: bool = True,
        subject: str = "spatial-client",
    ) -> AuthorizationDecision:
        parsed = SpatialRole.parse(role)
        principal = self.principal_for(subject, parsed)
        prim = _normalize_primitive_name(primitive)

        if parsed is SpatialRole.VIEWER:
            return AuthorizationDecision(
                allowed=False,
                reason="viewer_read_only",
                action="action:execute",
                resource=prim or None,
                subject=subject,
            )

        if not prim:
            return AuthorizationDecision(
                allowed=False,
                reason="missing_primitive",
                action="action:execute",
                resource=None,
                subject=subject,
            )

        if parsed is SpatialRole.DEMO_OPERATOR:
            if _is_blocked_for_demo(prim):
                return AuthorizationDecision(
                    allowed=False,
                    reason="primitive_blocked_for_demo_operator",
                    action="spatial:demo_execute",
                    resource=prim,
                    subject=subject,
                )
            if not _is_allowed_for_demo(prim):
                return AuthorizationDecision(
                    allowed=False,
                    reason="primitive_not_in_demo_allowlist",
                    action="spatial:demo_execute",
                    resource=prim,
                    subject=subject,
                )
            base = self._rbac.authorize(principal, "spatial:demo_execute", resource=prim)
            if not base.allowed:
                return base
            if consent is False or (require_consent and consent is not True):
                return AuthorizationDecision(
                    allowed=False,
                    reason="consent_required",
                    action="spatial:demo_execute",
                    resource=prim,
                    subject=subject,
                )
            return AuthorizationDecision(
                allowed=True,
                reason="authorized_demo_operator",
                action="spatial:demo_execute",
                resource=prim,
                subject=subject,
            )

        # OWNER
        base = self._rbac.authorize(principal, "action:execute", resource=prim)
        if not base.allowed:
            return base
        if require_consent and consent is not True:
            return AuthorizationDecision(
                allowed=False,
                reason="consent_required",
                action="action:execute",
                resource=prim,
                subject=subject,
            )
        return AuthorizationDecision(
            allowed=True,
            reason="authorized_owner",
            action="action:execute",
            resource=prim,
            subject=subject,
        )

    def authorize_http(
        self,
        role: SpatialRole | str,
        method: str,
        path: str,
        body: Optional[Mapping[str, Any]] = None,
        *,
        subject: str = "spatial-client",
    ) -> AuthorizationDecision:
        parsed = SpatialRole.parse(role)
        principal = self.principal_for(subject, parsed)
        verb = method.upper()
        payload = body if isinstance(body, Mapping) else {}

        if verb in ("GET", "HEAD"):
            return self._rbac.authorize(principal, "read", resource=path)

        if verb == "POST" and path == "/spatial/v1/unpair":
            return AuthorizationDecision(
                allowed=True,
                reason="self_unpair",
                action="session:unpair",
                resource=path,
                subject=subject,
            )

        if parsed is SpatialRole.VIEWER:
            return AuthorizationDecision(
                allowed=False,
                reason="viewer_read_only",
                action=f"http:{verb}",
                resource=path,
                subject=subject,
            )

        if path == "/api/v2/execute" and verb == "POST":
            prim = payload.get("primitive") or payload.get("action") or payload.get("name") or ""
            return self.can_execute_primitive(
                parsed,
                str(prim),
                consent=payload.get("consent") if "consent" in payload else None,
                require_consent=True,
                subject=subject,
            )

        if path in ("/api/v2/crowpanel/ask", "/api/v2/crowpanel/execute") and verb == "POST":
            if parsed is SpatialRole.DEMO_OPERATOR:
                for key in ("primitive", "action", "method", "command", "op"):
                    val = _normalize_primitive_name(payload.get(key))
                    if val and _is_blocked_for_demo(val):
                        return AuthorizationDecision(
                            allowed=False,
                            reason="primitive_blocked_for_demo_operator",
                            action="spatial:demo_execute",
                            resource=f"{path}:{val}",
                            subject=subject,
                        )
                return self._rbac.authorize(principal, "spatial:demo_execute", resource=path)
            return self._rbac.authorize(principal, "action:execute", resource=path)

        if path in ("/api/v2/audio/stream/start", "/api/v2/audio/stream/stop") and verb == "POST":
            if parsed is SpatialRole.DEMO_OPERATOR:
                return self._rbac.authorize(principal, "spatial:demo_execute", resource=path)
            return self._rbac.authorize(principal, "action:execute", resource=path)

        if path == "/spatial/v1/anchors" or path.startswith("/spatial/v1/anchors/"):
            return self._rbac.authorize(principal, "spatial:anchors:write", resource=path)

        if path.startswith("/spatial/v1/director"):
            return self._rbac.authorize(principal, "spatial:director:write", resource=path)

        return AuthorizationDecision(
            allowed=False,
            reason="write_route_denied",
            action=f"http:{verb}",
            resource=path,
            subject=subject,
        )


_SLIDER_PRIMITIVES = frozenset({"media_set", "volume", "volume_set", "light", "light_set", "esphome_light", "esphome"})
_SLIDER_ARG_KEYS = frozenset({"volume", "brightness", "level", "slider", "dimmer", "gain", "position", "percent"})


def is_slider_command(path: str, body: Optional[Mapping[str, Any]]) -> bool:
    """Detect high-frequency volume/slider/dimmer write commands subject to anti-burst throttling."""
    if path != "/api/v2/execute" or not isinstance(body, Mapping):
        return False
    if body.get("slider") is True:
        return True
    prim = _normalize_primitive_name(body.get("primitive") or body.get("action") or body.get("name"))
    args = body.get("args") if isinstance(body.get("args"), Mapping) else {}
    params = body.get("params") if isinstance(body.get("params"), Mapping) else {}
    merged_keys = (
        {str(k).lower() for k in body.keys()}
        | {str(k).lower() for k in args.keys()}
        | {str(k).lower() for k in params.keys()}
    )

    if prim in ("volume", "volume_set"):
        return True
    if prim == "media_set":
        setting = _normalize_primitive_name(args.get("setting") or params.get("setting") or body.get("setting"))
        if setting in ("volume", "") or bool(merged_keys & _SLIDER_ARG_KEYS):
            return True
    if prim in _SLIDER_PRIMITIVES and bool(merged_keys & _SLIDER_ARG_KEYS):
        return True
    return False


class SliderBurstGuard:
    """Token-bucket anti-burst limiter for volume/slider commands.

    Allows an initial burst up to `SLIDER_BURST` (8) ticks, then refills at
    `1 / MIN_INTERVAL_S` tokens/sec (1 command per 0.5 s).
    """

    def __init__(
        self,
        *,
        min_interval_s: float = MIN_INTERVAL_S,
        burst: int = SLIDER_BURST,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if min_interval_s <= 0:
            raise ValueError("min_interval_s must be > 0")
        if burst < 1:
            raise ValueError("burst must be >= 1")
        self.min_interval_s = float(min_interval_s)
        self.burst = int(burst)
        self._clock = clock
        self._lock = threading.Lock()
        self._buckets: dict[str, tuple[float, float]] = {}

    def check_and_consume(self, key: str) -> tuple[bool, float]:
        now = float(self._clock())
        with self._lock:
            tokens, last = self._buckets.get(key, (float(self.burst), now))
            elapsed = max(0.0, now - last)
            tokens = min(float(self.burst), tokens + (elapsed / self.min_interval_s))
            if tokens >= 1.0 - 1e-9:
                self._buckets[key] = (max(0.0, tokens - 1.0), now)
                return True, 0.0
            self._buckets[key] = (tokens, now)
            retry_after = max(0.0, (1.0 - tokens) * self.min_interval_s)
            return False, round(retry_after, 3)

    def reset(self, key: Optional[str] = None) -> None:
        with self._lock:
            if key is None:
                self._buckets.clear()
            else:
                self._buckets.pop(key, None)


class DemoAct(str, Enum):
    ACT_1_SPATIAL_WAKE = "ACT_1_SPATIAL_WAKE"
    ACT_2_GAZE_MULTI_PC = "ACT_2_GAZE_MULTI_PC"
    ACT_3_HAND_TANGIBLE = "ACT_3_HAND_TANGIBLE"
    ACT_4_DIGITAL_TWIN_CROWPANEL = "ACT_4_DIGITAL_TWIN_CROWPANEL"
    ACT_5_HONEST_REFUSAL = "ACT_5_HONEST_REFUSAL"

    @classmethod
    def parse(cls, value: "DemoAct | str") -> "DemoAct":
        if isinstance(value, cls):
            return value
        if not isinstance(value, str):
            raise ValueError(f"Invalid demo act: {value!r}")
        normalized = value.strip().upper()
        try:
            return cls(normalized)
        except ValueError as exc:
            raise ValueError(f"Unknown demo act: {value!r}") from exc


ACT_ORDER: tuple[DemoAct, ...] = (
    DemoAct.ACT_1_SPATIAL_WAKE,
    DemoAct.ACT_2_GAZE_MULTI_PC,
    DemoAct.ACT_3_HAND_TANGIBLE,
    DemoAct.ACT_4_DIGITAL_TWIN_CROWPANEL,
    DemoAct.ACT_5_HONEST_REFUSAL,
)

ACT_METADATA: dict[DemoAct, dict[str, Any]] = {
    DemoAct.ACT_1_SPATIAL_WAKE: {
        "title": "Act 1: Spatial Wake",
        "summary": "Passthrough room boot, anchor discovery, and live LAN topology constellation.",
        "focus": ["anchors", "graph"],
        "hud_hint": "Look around to confirm anchored devices in your room.",
    },
    DemoAct.ACT_2_GAZE_MULTI_PC: {
        "title": "Act 2: Gaze Multi-PC Telemetry",
        "summary": "Inspect PC #1 local metrics alongside remote PCs via WindowsBridge and Companion relays.",
        "focus": ["multi_pc", "hardware_facts", "windows_bridge", "relays"],
        "hud_hint": "Gaze at PC #1 or the remote workstation to inspect live telemetry.",
    },
    DemoAct.ACT_3_HAND_TANGIBLE: {
        "title": "Act 3: Tangible Hand Control",
        "summary": "Pinch-and-drag reversible controls (lights, switches, volume) with anti-burst protection.",
        "focus": ["capabilities", "media_set", "esphome"],
        "hud_hint": "Pinch a floating orb or volume slider for reversible control.",
    },
    DemoAct.ACT_4_DIGITAL_TWIN_CROWPANEL: {
        "title": "Act 4: CrowPanel Digital Twin",
        "summary": "Synchronized 3D twin of the Elecrow CrowPanel Advance 4.3 physical tile surface.",
        "focus": ["crowpanel_status", "audio_status"],
        "hud_hint": "Tap a tile in MR or on the physical CrowPanel to see bidirectional sync.",
    },
    DemoAct.ACT_5_HONEST_REFUSAL: {
        "title": "Act 5: Honest Refusal & Safety Boundary",
        "summary": "Demonstrate fail-closed RBAC refusal on irreversible/host actions without owner consent.",
        "focus": ["rbac", "consent", "diagnosis"],
        "hud_hint": "Attempt a restricted pc_job/OTA action to show OpenBridge's honest refusal.",
    },
}

_SENSITIVE_FIELD_NAMES: frozenset[str] = frozenset(
    {
        "ip",
        "ip_address",
        "ipv4",
        "ipv6",
        "local_ip",
        "remote_ip",
        "peer_ip",
        "host_ip",
        "lan_ip",
        "bind_ip",
        "mac",
        "mac_address",
        "bssid",
        "ssid",
        "wifi_ssid",
        "hostname",
        "username",
        "user",
        "owner_name",
        "process",
        "process_name",
        "processes",
        "proc_list",
        "top_processes",
        "active_window",
        "window_title",
        "cmdline",
        "command_line",
        "executable",
        "exe_path",
        "serial",
        "serial_number",
    }
)

_SENSITIVE_SECRET_EXACT: frozenset[str] = frozenset(
    {
        "pin",
        "psk",
        "token",
        "secret",
        "password",
        "passwd",
        "passphrase",
        "cookie",
        "authorization",
        "credential",
        "credentials",
        "api_key",
        "apikey",
        "private_key",
        "csrf",
    }
)

_SENSITIVE_SECRET_SUBSTRINGS: tuple[str, ...] = (
    "token",
    "secret",
    "password",
    "passwd",
    "passphrase",
    "private_key",
    "api_key",
    "apikey",
    "credential",
    "authorization",
    "cookie",
    "csrf",
)

_IPV4_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
_IPV6_CANDIDATE_RE = re.compile(
    r"(?<![0-9a-zA-Z:])(?:[0-9a-fA-F]{0,4}:){2,7}[0-9a-fA-F]{0,4}(?:(?:\.\d{1,3}){3})?(?:%[0-9A-Za-z._-]+)?(?![0-9a-zA-Z:])"
)
_MAC_RE = re.compile(r"\b(?:[0-9a-fA-F]{2}[:-]){5}[0-9a-fA-F]{2}\b")
_BEARER_RE = re.compile(r"\bBearer\s+[A-Za-z0-9._~+/=-]{8,}\b", re.IGNORECASE)


def _is_sensitive_secret_key(key_lower: str) -> bool:
    if not key_lower:
        return False
    if key_lower in _SENSITIVE_SECRET_EXACT:
        return True
    if key_lower.endswith("_pin") or key_lower.endswith("_psk"):
        return True
    return any(sub in key_lower for sub in _SENSITIVE_SECRET_SUBSTRINGS)


def _replace_ipv6(match: re.Match[str]) -> str:
    raw = match.group(0)
    addr_part = raw.split("%", 1)[0]
    try:
        ipaddress.IPv6Address(addr_part)
    except ValueError:
        return raw
    return "[REDACTED_IP]"


def _replace_ipv4(match: re.Match[str]) -> str:
    raw = match.group(0)
    try:
        ipaddress.IPv4Address(raw)
    except ValueError:
        return raw
    return "[REDACTED_IP]"


def _scrub_string(value: str) -> str:
    scrubbed = _MAC_RE.sub("[REDACTED_MAC]", value)
    scrubbed = _IPV6_CANDIDATE_RE.sub(_replace_ipv6, scrubbed)
    scrubbed = _IPV4_RE.sub(_replace_ipv4, scrubbed)
    scrubbed = _BEARER_RE.sub("Bearer [REDACTED]", scrubbed)
    return scrubbed


def _redact_value(value: Any, *, key_name: str = "") -> Any:
    k = key_name.lower()
    if k in _SENSITIVE_FIELD_NAMES or _is_sensitive_secret_key(k):
        if isinstance(value, list):
            return ["[REDACTED]" for _ in value]
        if isinstance(value, dict):
            return {sub_k: "[REDACTED]" for sub_k in value}
        if value is None:
            return None
        if k in _SENSITIVE_FIELD_NAMES and "ip" in k:
            return "[REDACTED_IP]"
        return "[REDACTED]"

    if isinstance(value, dict):
        return {sub_k: _redact_value(sub_v, key_name=str(sub_k)) for sub_k, sub_v in value.items()}
    if isinstance(value, list):
        return [_redact_value(item) for item in value]
    if isinstance(value, str):
        return _scrub_string(value)
    return value


class DemoDirector:
    """5-act MR demonstration state machine with privacy redaction mode."""

    def __init__(
        self,
        *,
        initial_act: DemoAct | str = DemoAct.ACT_1_SPATIAL_WAKE,
        privacy_mode: bool = False,
    ) -> None:
        self._lock = threading.RLock()
        self._act: DemoAct = DemoAct.parse(initial_act)
        self._privacy_mode: bool = bool(privacy_mode)
        self._updated_at: str = datetime.now(timezone.utc).isoformat()
        self._history: list[dict[str, Any]] = [
            {"act": self._act.value, "at": self._updated_at, "reason": "init"}
        ]

    @property
    def current_act(self) -> DemoAct:
        with self._lock:
            return self._act

    @property
    def privacy_mode(self) -> bool:
        with self._lock:
            return self._privacy_mode

    def set_act(self, act: DemoAct | str, *, reason: str = "manual") -> dict[str, Any]:
        target = DemoAct.parse(act)
        with self._lock:
            self._act = target
            self._updated_at = datetime.now(timezone.utc).isoformat()
            self._history.append({"act": target.value, "at": self._updated_at, "reason": reason})
            if len(self._history) > 64:
                self._history = self._history[-64:]
            return self.state()

    def next_act(self, *, wrap: bool = False) -> dict[str, Any]:
        with self._lock:
            idx = ACT_ORDER.index(self._act)
            if idx + 1 < len(ACT_ORDER):
                nxt = ACT_ORDER[idx + 1]
            elif wrap:
                nxt = ACT_ORDER[0]
            else:
                nxt = ACT_ORDER[-1]
            return self.set_act(nxt, reason="next")

    def prev_act(self, *, wrap: bool = False) -> dict[str, Any]:
        with self._lock:
            idx = ACT_ORDER.index(self._act)
            if idx > 0:
                prv = ACT_ORDER[idx - 1]
            elif wrap:
                prv = ACT_ORDER[-1]
            else:
                prv = ACT_ORDER[0]
            return self.set_act(prv, reason="prev")

    def reset(self) -> dict[str, Any]:
        return self.set_act(DemoAct.ACT_1_SPATIAL_WAKE, reason="reset")

    def set_privacy_mode(self, enabled: bool) -> dict[str, Any]:
        if not isinstance(enabled, bool):
            raise ValueError("privacy_mode must be a boolean")
        with self._lock:
            self._privacy_mode = enabled
            self._updated_at = datetime.now(timezone.utc).isoformat()
            return self.state()

    def state(self) -> dict[str, Any]:
        with self._lock:
            idx = ACT_ORDER.index(self._act)
            return {
                "act": self._act.value,
                "act_index": idx + 1,
                "total_acts": len(ACT_ORDER),
                "acts": [a.value for a in ACT_ORDER],
                "metadata": dict(ACT_METADATA[self._act]),
                "privacy_mode": self._privacy_mode,
                "updated_at": self._updated_at,
                "history_count": len(self._history),
            }

    def redact_snapshot(self, snapshot: Mapping[str, Any]) -> dict[str, Any]:
        """Return a snapshot copy with sensitive process/IP/identity fields masked when privacy_mode is on."""
        out = copy.deepcopy(dict(snapshot))
        if not self.privacy_mode:
            out["privacy_redacted"] = False
            return out
        redacted = _redact_value(out)
        redacted["privacy_redacted"] = True
        return redacted
