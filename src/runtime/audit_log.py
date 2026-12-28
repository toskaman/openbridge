from __future__ import annotations

import hashlib
import hmac
import json
import os
import socket
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Optional

from . import redact as _redact

GENESIS_HASH = "0" * 64

_SECRET_PATTERN_KINDS = frozenset({"device_secret", "bearer_token", "query_secret", "api_token", "wifi_qr"})
_SECRET_PATTERNS = tuple((kind, rx) for kind, rx in _redact.PATTERNS if kind in _SECRET_PATTERN_KINDS)
_SECRET_KEYS = (
    _redact.DROP_KEYS
    & frozenset(
        {
            "key",
            "password",
            "passphrase",
            "token",
            "secret",
            "api_key",
            "apikey",
            "api_secret",
            "access_token",
            "refresh_token",
            "client_secret",
            "authorization",
        }
    )
) | frozenset(
    {
        "passwd",
        "pwd",
        "auth",
        "auth_token",
        "id_token",
        "private_key",
        "credential",
        "credentials",
        "cookie",
        "set-cookie",
        "bearer",
        "jwt",
        "session_id",
        "session_token",
        "csrf_token",
        "pin",
        "otp",
    }
)
_SECRET_KEY_TOKENS = (
    "password",
    "passphrase",
    "passwd",
    "secret",
    "token",
    "api_key",
    "apikey",
    "private_key",
    "access_key",
    "signing_key",
    "master_key",
    "encryption_key",
    "auth_key",
    "ssh_key",
    "credential",
    "authorization",
    "cookie",
    "bearer",
)
_KV_SECRET_KEYWORDS = (
    "password",
    "passphrase",
    "passwd",
    "secret",
    "token",
    "api_key",
    "apikey",
)
_IDENT_CHARS = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_")
_KV_VALUE_DELIMS = frozenset("&\"',;")


def _redact_kv_secrets(text: str) -> str:
    """Linear O(n) scanner redacting `<secret_ident> = <val>` to `<secret_ident>=[REDACTED]`."""
    if "=" not in text:
        return text
    n = len(text)
    parts: list[str] = []
    i = 0
    while i < n:
        if text[i] not in _IDENT_CHARS:
            start = i
            while i < n and text[i] not in _IDENT_CHARS:
                i += 1
            parts.append(text[start:i])
            continue

        ident_start = i
        while i < n and text[i] in _IDENT_CHARS:
            i += 1
        ident_end = i
        ident = text[ident_start:ident_end]
        ident_lower = ident.lower()
        if not any(kw in ident_lower for kw in _KV_SECRET_KEYWORDS):
            parts.append(ident)
            continue

        j = ident_end
        while j < n and text[j].isspace():
            j += 1
        if j >= n or text[j] != "=":
            parts.append(text[ident_start:j])
            i = j
            continue

        j += 1
        while j < n and text[j].isspace():
            j += 1
        val_start = j
        while j < n and not text[j].isspace() and text[j] not in _KV_VALUE_DELIMS:
            j += 1

        if j > val_start:
            parts.append(f"{ident}=[REDACTED]")
        else:
            parts.append(text[ident_start:j])
        i = j

    return "".join(parts)


def _is_sensitive_key(key: str) -> bool:
    lowered = str(key).strip().lower()
    if lowered in _SECRET_KEYS:
        return True
    return _redact.is_device_secret_key(key) or any(tok in lowered for tok in _SECRET_KEY_TOKENS)


def _redact_text(value: str) -> str:
    out = value
    for kind, rx in _SECRET_PATTERNS:
        out = rx.sub(f"[REDACTED:{kind}]", out)
    return _redact_kv_secrets(out)


def _redact_value(value: Any, *, key: Optional[str] = None) -> Any:
    if key is not None and _is_sensitive_key(key):
        return "[REDACTED]"
    if isinstance(value, Mapping):
        return {str(k): _redact_value(v, key=str(k)) for k, v in value.items()}
    if isinstance(value, list):
        return [_redact_value(item) for item in value]
    if isinstance(value, tuple):
        return [_redact_value(item) for item in value]
    if isinstance(value, str):
        return _redact_text(value)
    return value

_SYSLOG_SEVERITY_MAP: dict[str, int] = {
    "allow": 6,
    "success": 6,
    "ok": 6,
    "info": 6,
    "deny": 4,
    "denied": 4,
    "warn": 4,
    "warning": 4,
    "error": 3,
    "fail": 3,
    "failure": 3,
    "critical": 2,
}

_OTLP_SEVERITY_MAP: dict[str, tuple[int, str]] = {
    "allow": (9, "INFO"),
    "success": (9, "INFO"),
    "ok": (9, "INFO"),
    "info": (9, "INFO"),
    "deny": (13, "WARN"),
    "denied": (13, "WARN"),
    "warn": (13, "WARN"),
    "warning": (13, "WARN"),
    "error": (17, "ERROR"),
    "fail": (17, "ERROR"),
    "failure": (17, "ERROR"),
    "critical": (21, "FATAL"),
}


def _canonical_json_bytes(obj: Mapping[str, Any]) -> bytes:
    return json.dumps(
        obj,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")


def _compute_entry_hash(entry_without_hash: Mapping[str, Any]) -> str:
    return hashlib.sha256(_canonical_json_bytes(entry_without_hash)).hexdigest()


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _iso_to_unix_nanos(ts: str) -> str:
    normalized = ts[:-1] + "+00:00" if ts.endswith("Z") else ts
    dt = datetime.fromisoformat(normalized)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return str(int(dt.timestamp() * 1_000_000_000))


def _escape_sd_param(value: Any) -> str:
    text = str(value)
    return text.replace("\\", "\\\\").replace('"', '\\"').replace("]", "\\]")


@dataclass(frozen=True)
class AuditEntry:
    seq: int
    ts: str
    actor: str
    role: str
    action: str
    target: str
    outcome: str
    details: dict[str, Any]
    prev_hash: str
    entry_hash: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "seq": self.seq,
            "ts": self.ts,
            "actor": self.actor,
            "role": self.role,
            "action": self.action,
            "target": self.target,
            "outcome": self.outcome,
            "details": self.details,
            "prev_hash": self.prev_hash,
            "entry_hash": self.entry_hash,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "AuditEntry":
        return cls(
            seq=int(data["seq"]),
            ts=str(data["ts"]),
            actor=str(data["actor"]),
            role=str(data["role"]),
            action=str(data["action"]),
            target=str(data["target"]),
            outcome=str(data["outcome"]),
            details=dict(data.get("details") or {}),
            prev_hash=str(data["prev_hash"]),
            entry_hash=str(data["entry_hash"]),
        )


@dataclass(frozen=True)
class ChainVerificationResult:
    valid: bool
    entries_checked: int
    head_hash: str
    error_seq: Optional[int] = None
    error_reason: Optional[str] = None

    def __bool__(self) -> bool:
        return self.valid


class AuditLog:
    """Append-only SHA-256 hash-chained JSONL audit log with SIEM exporters."""

    def __init__(self, log_path: str | Path, *, fsync: bool = False) -> None:
        self.log_path = Path(log_path)
        self.fsync = fsync
        self._lock = threading.Lock()
        self._seq = 0
        self._last_hash = GENESIS_HASH
        self._bootstrap_state()

    def _bootstrap_state(self) -> None:
        if not self.log_path.exists():
            return
        last_line = ""
        with self.log_path.open("r", encoding="utf-8") as fh:
            for line in fh:
                stripped = line.strip()
                if stripped:
                    last_line = stripped
        if not last_line:
            return
        try:
            data = json.loads(last_line)
            if isinstance(data, dict) and "seq" in data and "entry_hash" in data:
                self._seq = int(data["seq"])
                self._last_hash = str(data["entry_hash"])
        except Exception:
            # Leave verification to verify_chain() if the file is corrupted.
            return

    def record(
        self,
        actor: str,
        role: str,
        action: str,
        target: str,
        outcome: str,
        details: Optional[Mapping[str, Any]] = None,
        *,
        ts: Optional[str] = None,
    ) -> AuditEntry:
        with self._lock:
            next_seq = self._seq + 1
            timestamp = ts if ts is not None else _utc_now_iso()
            details_dict = _redact_value(dict(details)) if details is not None else {}
            body: dict[str, Any] = {
                "seq": next_seq,
                "ts": timestamp,
                "actor": _redact_text(str(actor)),
                "role": _redact_text(str(role)),
                "action": _redact_text(str(action)),
                "target": _redact_text(str(target)),
                "outcome": _redact_text(str(outcome)),
                "details": details_dict,
                "prev_hash": self._last_hash,
            }
            entry_hash = _compute_entry_hash(body)
            body["entry_hash"] = entry_hash

            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            serialized = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
            with self.log_path.open("a", encoding="utf-8") as fh:
                # Payload recursively redacted by _redact_value/_redact_text above.
                # codeql[py/clear-text-storage-sensitive-data]
                fh.write(serialized + "\n")
                fh.flush()
                if self.fsync:
                    os.fsync(fh.fileno())

            self._seq = next_seq
            self._last_hash = entry_hash
            return AuditEntry.from_dict(body)

    def read_entries(
        self,
        *,
        actor: Optional[str] = None,
        action: Optional[str] = None,
        limit: Optional[int] = None,
    ) -> list[AuditEntry]:
        if not self.log_path.exists():
            return []
        entries: list[AuditEntry] = []
        with self.log_path.open("r", encoding="utf-8") as fh:
            for line in fh:
                stripped = line.strip()
                if not stripped:
                    continue
                entry = AuditEntry.from_dict(json.loads(stripped))
                if actor is not None and entry.actor != actor:
                    continue
                if action is not None and entry.action != action:
                    continue
                entries.append(entry)
        if limit is not None:
            return entries[-limit:]
        return entries

    def verify_chain(self) -> ChainVerificationResult:
        if not self.log_path.exists():
            return ChainVerificationResult(
                valid=True,
                entries_checked=0,
                head_hash=GENESIS_HASH,
            )

        expected_seq = 1
        expected_prev = GENESIS_HASH
        checked = 0
        required_keys = {
            "seq",
            "ts",
            "actor",
            "role",
            "action",
            "target",
            "outcome",
            "details",
            "prev_hash",
            "entry_hash",
        }

        with self.log_path.open("r", encoding="utf-8") as fh:
            for line_no, raw_line in enumerate(fh, start=1):
                stripped = raw_line.strip()
                if not stripped:
                    continue
                try:
                    data = json.loads(stripped)
                except Exception as exc:
                    return ChainVerificationResult(
                        valid=False,
                        entries_checked=checked,
                        head_hash=expected_prev,
                        error_seq=expected_seq,
                        error_reason=f"invalid_json_line_{line_no}: {exc}",
                    )

                if not isinstance(data, dict) or not required_keys.issubset(data.keys()):
                    return ChainVerificationResult(
                        valid=False,
                        entries_checked=checked,
                        head_hash=expected_prev,
                        error_seq=expected_seq,
                        error_reason=f"missing_required_fields_line_{line_no}",
                    )

                if data["seq"] != expected_seq:
                    return ChainVerificationResult(
                        valid=False,
                        entries_checked=checked,
                        head_hash=expected_prev,
                        error_seq=expected_seq,
                        error_reason=f"sequence_mismatch: expected {expected_seq}, got {data['seq']}",
                    )

                if not hmac.compare_digest(str(data["prev_hash"]), expected_prev):
                    return ChainVerificationResult(
                        valid=False,
                        entries_checked=checked,
                        head_hash=expected_prev,
                        error_seq=expected_seq,
                        error_reason="prev_hash_mismatch",
                    )

                body = {k: v for k, v in data.items() if k != "entry_hash"}
                expected_hash = _compute_entry_hash(body)
                if not hmac.compare_digest(str(data["entry_hash"]), expected_hash):
                    return ChainVerificationResult(
                        valid=False,
                        entries_checked=checked,
                        head_hash=expected_prev,
                        error_seq=expected_seq,
                        error_reason="entry_hash_mismatch",
                    )

                expected_prev = expected_hash
                expected_seq += 1
                checked += 1

        return ChainVerificationResult(
            valid=True,
            entries_checked=checked,
            head_hash=expected_prev,
        )

    def export_syslog_rfc5424(
        self,
        *,
        app_name: str = "openbridge",
        hostname: Optional[str] = None,
        facility: int = 10,
        enterprise_id: int = 32473,
    ) -> list[str]:
        """Export audit entries as RFC 5424 syslog messages."""
        host = (hostname or socket.gethostname() or "-").split()[0]
        procid = str(os.getpid())
        messages: list[str] = []
        for entry in self.read_entries():
            sev = _SYSLOG_SEVERITY_MAP.get(entry.outcome.lower(), 6)
            pri = facility * 8 + sev
            sd = (
                f'[audit@{enterprise_id} '
                f'seq="{entry.seq}" '
                f'actor="{_escape_sd_param(entry.actor)}" '
                f'role="{_escape_sd_param(entry.role)}" '
                f'action="{_escape_sd_param(entry.action)}" '
                f'target="{_escape_sd_param(entry.target)}" '
                f'outcome="{_escape_sd_param(entry.outcome)}" '
                f'hash="{entry.entry_hash}"]'
            )
            msg = json.dumps(entry.details, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
            messages.append(
                f"<{pri}>1 {entry.ts} {host} {app_name} {procid} audit-{entry.seq} {sd} {msg}"
            )
        return messages

    def export_otlp_logs(
        self,
        *,
        service_name: str = "openbridge",
        service_version: str = "1.0.0",
    ) -> dict[str, Any]:
        """Export audit entries as an OTLP/JSON Logs payload."""
        log_records: list[dict[str, Any]] = []
        for entry in self.read_entries():
            sev_num, sev_text = _OTLP_SEVERITY_MAP.get(entry.outcome.lower(), (9, "INFO"))
            ts_nanos = _iso_to_unix_nanos(entry.ts)
            attributes: list[dict[str, Any]] = [
                {"key": "audit.seq", "value": {"intValue": str(entry.seq)}},
                {"key": "audit.actor", "value": {"stringValue": entry.actor}},
                {"key": "audit.role", "value": {"stringValue": entry.role}},
                {"key": "audit.action", "value": {"stringValue": entry.action}},
                {"key": "audit.target", "value": {"stringValue": entry.target}},
                {"key": "audit.outcome", "value": {"stringValue": entry.outcome}},
                {"key": "audit.prev_hash", "value": {"stringValue": entry.prev_hash}},
                {"key": "audit.entry_hash", "value": {"stringValue": entry.entry_hash}},
            ]
            if entry.details:
                attributes.append(
                    {
                        "key": "audit.details",
                        "value": {
                            "stringValue": json.dumps(
                                entry.details,
                                sort_keys=True,
                                separators=(",", ":"),
                                ensure_ascii=False,
                            )
                        },
                    }
                )
            log_records.append(
                {
                    "timeUnixNano": ts_nanos,
                    "observedTimeUnixNano": ts_nanos,
                    "severityNumber": sev_num,
                    "severityText": sev_text,
                    "body": {
                        "stringValue": (
                            f"{entry.actor} ({entry.role}) {entry.action} "
                            f"{entry.target}: {entry.outcome}"
                        )
                    },
                    "attributes": attributes,
                }
            )

        return {
            "resourceLogs": [
                {
                    "resource": {
                        "attributes": [
                            {"key": "service.name", "value": {"stringValue": service_name}},
                            {"key": "service.version", "value": {"stringValue": service_version}},
                        ]
                    },
                    "scopeLogs": [
                        {
                            "scope": {"name": "openbridge.audit", "version": service_version},
                            "logRecords": log_records,
                        }
                    ],
                }
            ]
        }
