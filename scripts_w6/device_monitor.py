#!/usr/bin/env python3
"""OpenBridge ultra-precise device/service connectivity & power-loss monitor.

Pure Python standard library (zero third-party dependencies, cross-platform
Windows + Linux/macOS CI). Provides:
  - Thread-safe, size-rotating JSONL event logging (`append_event`) that never
    raises on I/O errors and scrubs sensitive fields recursively.
  - Atomic persistent state tracking (`StateTracker`) with anti-flap thresholds,
    accurate downtime calculations, and host boot/power-loss gap recovery.
  - Windows System Event Log power/reboot/wake parser (`query_recent_power_events`,
    `parse_power_events_json`, `parse_power_events_xml`).
  - Pure-stdlib MQTT 3.1.1 watcher for Zigbee2MQTT bridge, devices, events, and
    per-device availability/telemetry.
  - Read-only TCP service, Tuya LAN, USB coordinator registry, and optional
    gateway probe loop.
  - CLI modes: `--daemon`, `--status [--json]`, `--tail N [--json]`, `--check`.
"""

from __future__ import annotations

import argparse
import errno
import json
import os
import re
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import xml.etree.ElementTree as ET
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Constants & Defaults
# ---------------------------------------------------------------------------

DEFAULT_MAX_LOG_BYTES: int = 5 * 1024 * 1024  # 5 MiB
DEFAULT_BACKUP_COUNT: int = 5
DEFAULT_MAX_STR_LEN: int = 240
DEFAULT_PROBE_INTERVAL_S: float = 15.0
DEFAULT_BOOT_GAP_THRESHOLD_S: float = 60.0
DEFAULT_MQTT_CLIENT_ID: str = "openbridge-device-monitor"

SENSITIVE_KEY_TOKENS: tuple[str, ...] = (
    "local_key",
    "localkey",
    "password",
    "passwd",
    "secret",
    "token",
    "network_key",
    "networkkey",
    "psk",
    "link_key",
    "api_key",
    "apikey",
)

POWER_EVENT_IDS: tuple[int, ...] = (41, 6008, 1074, 42, 1)

POWER_EVENT_DESCRIPTIONS: dict[int, str] = {
    41: "kernel_power_unexpected_shutdown",
    6008: "eventlog_unexpected_shutdown",
    1074: "user32_planned_restart_or_shutdown",
    42: "kernel_power_entering_sleep",
    1: "power_troubleshooter_wake_from_sleep",
}

DEFAULT_SERVICES: tuple[tuple[str, str, int], ...] = (
    ("mosquitto", "127.0.0.1", 1883),
    ("z2m_frontend", "127.0.0.1", 8080),
    ("openbridge_server", "127.0.0.1", 18765),
)

_LOG_LOCK = threading.RLock()
_MS_DATE_RE = re.compile(r"/Date\((-?\d+)(?:[+-]\d{4})?\)/")


# ---------------------------------------------------------------------------
# Path & Timestamp Helpers
# ---------------------------------------------------------------------------


def default_events_log_path() -> Path:
    env_val = os.environ.get("OPENBRIDGE_EVENTS_LOG", "").strip()
    if env_val:
        return Path(env_val)
    if os.name == "nt":
        return Path(r"C:\ProgramData\OpenBridge\logs\connectivity_events.jsonl")
    return Path("/tmp/openbridge-connectivity_events.jsonl")


def default_state_path() -> Path:
    env_val = os.environ.get("OPENBRIDGE_MONITOR_STATE", "").strip()
    if env_val:
        return Path(env_val)
    if os.name == "nt":
        return Path(r"C:\ProgramData\OpenBridge\data\monitor_state.json")
    return Path("/tmp/openbridge-monitor_state.json")


def default_data_dir() -> Path:
    env_val = os.environ.get("OPENBRIDGE_DATA_DIR", "").strip()
    if env_val:
        return Path(env_val)
    if os.name == "nt":
        return Path(r"C:\ProgramData\OpenBridge\data")
    return Path("/tmp/openbridge-data")


def default_tuya_config_path() -> Path:
    return default_data_dir() / "tuya.json"


def default_z2m_config_path() -> Path:
    """Where Zigbee2MQTT keeps its config (same default as z2m_supervisor.py)."""
    env_val = os.environ.get("ZIGBEE2MQTT_DATA", "").strip()
    if env_val:
        return Path(env_val) / "configuration.yaml"
    return Path(r"C:\Zigbee2MQTT\data\configuration.yaml")


def format_utc_iso(ts: float | None = None) -> str:
    dt = datetime.fromtimestamp(
        time.time() if ts is None else float(ts),
        tz=timezone.utc,
    )
    return dt.strftime("%Y-%m-%dT%H:%M:%S.") + f"{dt.microsecond // 1000:03d}Z"


def format_local_ts(ts: float | None = None) -> str:
    dt = datetime.fromtimestamp(time.time() if ts is None else float(ts))
    return dt.strftime("%Y-%m-%d %H:%M:%S")


# ---------------------------------------------------------------------------
# Redaction & Error Classification
# ---------------------------------------------------------------------------


def _is_sensitive_key(key: Any) -> bool:
    key_str = str(key).strip().lower()
    normalized = key_str.replace("-", "_")
    return any(tok in normalized for tok in SENSITIVE_KEY_TOKENS)


def _truncate_str(value: str, max_len: int) -> str:
    if max_len <= 0:
        return ""
    if len(value) <= max_len:
        return value
    if max_len <= 3:
        return value[:max_len]
    return value[: max_len - 3] + "..."


def _redact_value(value: Any, max_str_len: int, depth: int = 0) -> Any:
    if depth > 12:
        return "<truncated>"
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        return _truncate_str(value, max_str_len)
    if isinstance(value, bytes):
        return _truncate_str(value.decode("utf-8", errors="replace"), max_str_len)
    if isinstance(value, Mapping):
        cleaned: dict[str, Any] = {}
        for k, v in value.items():
            if _is_sensitive_key(k):
                continue
            cleaned[str(k)] = _redact_value(v, max_str_len, depth + 1)
        return cleaned
    if isinstance(value, (list, tuple, set)):
        return [_redact_value(item, max_str_len, depth + 1) for item in value]
    return _truncate_str(str(value), max_str_len)


def redact_details(
    details: Mapping[str, Any] | None,
    *,
    max_str_len: int = DEFAULT_MAX_STR_LEN,
) -> dict[str, Any]:
    """Recursively strip sensitive keys and truncate long string values."""
    if not details or not isinstance(details, Mapping):
        return {}
    result = _redact_value(details, max_str_len, depth=0)
    return result if isinstance(result, dict) else {}


def classify_os_error(exc: BaseException) -> str:
    """Classify socket/OS exceptions into stable machine-readable reason codes."""
    if isinstance(exc, EOFError):
        return "socket_closed_eof"

    err_no: int | None = None
    if isinstance(exc, OSError):
        raw_errno = getattr(exc, "errno", None)
        winerror = getattr(exc, "winerror", None)
        if isinstance(raw_errno, int) and raw_errno != 0:
            err_no = raw_errno
        elif isinstance(winerror, int) and winerror != 0:
            err_no = winerror

    refused_codes = {111, 10061, getattr(errno, "ECONNREFUSED", -1)}
    timeout_codes = {110, 10060, getattr(errno, "ETIMEDOUT", -1)}
    reset_codes = {104, 10054, getattr(errno, "ECONNRESET", -1)}
    host_unreach_codes = {113, 10065, getattr(errno, "EHOSTUNREACH", -1)}
    net_unreach_codes = {101, 10051, getattr(errno, "ENETUNREACH", -1)}

    if isinstance(exc, ConnectionRefusedError) or (err_no in refused_codes):
        return "connection_refused"
    if isinstance(exc, (TimeoutError, socket.timeout)) or (err_no in timeout_codes):
        return "tcp_timeout"
    if isinstance(exc, ConnectionResetError) or (err_no in reset_codes):
        return "connection_reset"
    if err_no in host_unreach_codes:
        return "host_unreachable"
    if err_no in net_unreach_codes:
        return "network_unreachable"

    cls_name = type(exc).__name__.lower()
    if err_no is not None:
        return f"{cls_name}_{err_no}"
    return cls_name


# ---------------------------------------------------------------------------
# Event Log Writer (Thread-Safe, Size-Bounded Rotation, Never Raises)
# ---------------------------------------------------------------------------


def _rotate_log_if_needed(
    path: Path,
    incoming_bytes: int,
    max_bytes: int,
    backup_count: int,
) -> None:
    if max_bytes <= 0 or not path.exists():
        return
    try:
        current_size = path.stat().st_size
    except OSError:
        return
    if current_size + incoming_bytes <= max_bytes:
        return

    if backup_count <= 0:
        try:
            path.unlink()
        except (PermissionError, OSError):
            pass
        return

    oldest = Path(f"{path}.{backup_count}")
    if oldest.exists():
        try:
            oldest.unlink()
        except (PermissionError, OSError):
            pass

    for idx in range(backup_count - 1, 0, -1):
        src = Path(f"{path}.{idx}")
        dst = Path(f"{path}.{idx + 1}")
        if src.exists():
            try:
                os.replace(src, dst)
            except (PermissionError, OSError):
                pass

    try:
        os.replace(path, Path(f"{path}.1"))
    except (PermissionError, OSError):
        # On Windows another reader may temporarily hold the handle; keep writing
        # safely without crashing the caller.
        pass


def append_event(
    event: str,
    category: str = "",
    device: str = "",
    device_id: str = "",
    *,
    target: str = "",
    reason: str = "",
    prev_state: str | None = None,
    downtime_s: float | None = None,
    details: Mapping[str, Any] | None = None,
    now_ts: float | None = None,
    log_path: Path | str | None = None,
    max_bytes: int = DEFAULT_MAX_LOG_BYTES,
    backup_count: int = DEFAULT_BACKUP_COUNT,
) -> dict[str, Any] | None:
    """Append a single-line JSON connectivity event. NEVER raises on I/O errors."""
    try:
        ts_val = time.time() if now_ts is None else float(now_ts)
        record: dict[str, Any] = {
            "ts": format_utc_iso(ts_val),
            "local_ts": format_local_ts(ts_val),
            "event": str(event),
            "category": str(category),
            "device": str(device),
            "device_id": str(device_id),
            "target": str(target),
            "reason": str(reason),
        }
        if prev_state is not None:
            record["prev_state"] = str(prev_state)
        if downtime_s is not None:
            record["downtime_s"] = round(max(0.0, float(downtime_s)), 1)
        scrubbed = redact_details(details)
        if scrubbed:
            record["details"] = scrubbed

        line = json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n"
        encoded = line.encode("utf-8")
        path = Path(log_path) if log_path is not None else default_events_log_path()

        with _LOG_LOCK:
            path.parent.mkdir(parents=True, exist_ok=True)
            _rotate_log_if_needed(path, len(encoded), max_bytes, backup_count)
            with open(path, "ab") as fh:
                fh.write(encoded)
                fh.flush()
        return record
    except BaseException:
        # Must NEVER crash caller (z2m_supervisor, motion_light, or monitor loop)
        return None


# ---------------------------------------------------------------------------
# Atomic JSON Persistence
# ---------------------------------------------------------------------------


def _atomic_write_json(path: Path, data: Mapping[str, Any]) -> bool:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True)
        fd, tmp_name = tempfile.mkstemp(
            prefix=f".{path.name}.",
            suffix=".tmp",
            dir=str(path.parent),
        )
        tmp_path = Path(tmp_name)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(payload)
                fh.flush()
                try:
                    os.fsync(fh.fileno())
                except OSError:
                    pass
            for attempt in range(3):
                try:
                    os.replace(tmp_path, path)
                    return True
                except PermissionError:
                    if attempt < 2:
                        time.sleep(0.05)
                    else:
                        raise
        finally:
            if tmp_path.exists():
                try:
                    tmp_path.unlink()
                except OSError:
                    pass
    except OSError:
        return False
    return False


# ---------------------------------------------------------------------------
# StateTracker
# ---------------------------------------------------------------------------


class StateTracker:
    """Thread-safe, atomically persisted connectivity state tracker."""

    def __init__(
        self,
        *,
        state_path: Path | str | None = None,
        events_log_path: Path | str | None = None,
        max_log_bytes: int = DEFAULT_MAX_LOG_BYTES,
        backup_count: int = DEFAULT_BACKUP_COUNT,
    ) -> None:
        self.state_path = (
            Path(state_path) if state_path is not None else default_state_path()
        )
        self.events_log_path = (
            Path(events_log_path)
            if events_log_path is not None
            else default_events_log_path()
        )
        self.max_log_bytes = max_log_bytes
        self.backup_count = backup_count
        self._lock = threading.RLock()

        self.entities: dict[str, dict[str, Any]] = {}
        self.last_heartbeat_ts: float | None = None
        self.last_boot_event: dict[str, Any] | None = None
        self.recent_outages: list[dict[str, Any]] = []
        self._load()

    def _load(self) -> None:
        if not self.state_path.exists():
            return
        try:
            raw = json.loads(self.state_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        if not isinstance(raw, dict):
            return
        entities = raw.get("entities")
        if isinstance(entities, dict):
            self.entities = {
                str(k): dict(v) for k, v in entities.items() if isinstance(v, dict)
            }
        hb = raw.get("last_heartbeat_ts")
        if isinstance(hb, (int, float)):
            self.last_heartbeat_ts = float(hb)
        boot_ev = raw.get("last_boot_event")
        if isinstance(boot_ev, dict):
            self.last_boot_event = dict(boot_ev)
        outages = raw.get("recent_outages")
        if isinstance(outages, list):
            self.recent_outages = [dict(x) for x in outages if isinstance(x, dict)][-50:]

    def save(self) -> bool:
        with self._lock:
            payload = {
                "version": 1,
                "updated_utc": format_utc_iso(),
                "last_heartbeat_ts": self.last_heartbeat_ts,
                "last_boot_event": self.last_boot_event,
                "recent_outages": self.recent_outages[-50:],
                "entities": self.entities,
            }
            return _atomic_write_json(self.state_path, payload)

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {
                "last_heartbeat_ts": self.last_heartbeat_ts,
                "last_heartbeat_utc": (
                    format_utc_iso(self.last_heartbeat_ts)
                    if self.last_heartbeat_ts is not None
                    else None
                ),
                "last_boot_event": (
                    dict(self.last_boot_event) if self.last_boot_event else None
                ),
                "recent_outages": [dict(x) for x in self.recent_outages[-20:]],
                "entities": {k: dict(v) for k, v in self.entities.items()},
            }

    def get_entity(self, entity_key: str) -> dict[str, Any] | None:
        with self._lock:
            entry = self.entities.get(entity_key)
            return dict(entry) if entry is not None else None

    def _ensure_entity(
        self,
        entity_key: str,
        *,
        category: str = "",
        device: str = "",
        device_id: str = "",
        target: str = "",
    ) -> dict[str, Any]:
        entry = self.entities.get(entity_key)
        if entry is None:
            entry = {
                "state": "unknown",
                "since_ts": None,
                "last_seen_ts": None,
                "fail_count": 0,
                "first_fail_ts": None,
                "metadata": {},
            }
            self.entities[entity_key] = entry
        meta = entry.setdefault("metadata", {})
        if category:
            meta["category"] = category
        if device:
            meta["device"] = device
        if device_id:
            meta["device_id"] = device_id
        if target:
            meta["target"] = target
        return entry

    def _telemetry_details(
        self,
        entry: Mapping[str, Any],
        now_ts: float,
    ) -> dict[str, Any]:
        info: dict[str, Any] = {}
        last_seen = entry.get("last_seen_ts")
        if isinstance(last_seen, (int, float)):
            info["last_seen_s_ago"] = round(max(0.0, now_ts - float(last_seen)), 1)
        meta = entry.get("metadata")
        if isinstance(meta, Mapping):
            lqi = meta.get("lqi")
            if lqi is None:
                lqi = meta.get("linkquality")
            if lqi is not None:
                info["lqi"] = lqi
            for field in ("battery", "voltage", "model"):
                if meta.get(field) is not None:
                    info[field] = meta[field]
        return info

    def _emit(
        self,
        event: str,
        *,
        category: str,
        device: str,
        device_id: str,
        target: str,
        reason: str,
        prev_state: str | None = None,
        downtime_s: float | None = None,
        details: Mapping[str, Any] | None = None,
        now_ts: float | None = None,
    ) -> dict[str, Any] | None:
        return append_event(
            event,
            category=category,
            device=device,
            device_id=device_id,
            target=target,
            reason=reason,
            prev_state=prev_state,
            downtime_s=downtime_s,
            details=details,
            now_ts=now_ts,
            log_path=self.events_log_path,
            max_bytes=self.max_log_bytes,
            backup_count=self.backup_count,
        )

    def _record_outage_summary(self, record: Mapping[str, Any] | None) -> None:
        if not record:
            return
        summary = {
            "ts": record.get("ts"),
            "event": record.get("event"),
            "category": record.get("category"),
            "device": record.get("device"),
            "device_id": record.get("device_id"),
            "reason": record.get("reason"),
            "downtime_s": record.get("downtime_s"),
        }
        self.recent_outages.append(summary)
        if len(self.recent_outages) > 50:
            self.recent_outages = self.recent_outages[-50:]

    def update_metadata(
        self,
        entity_key: str,
        metadata: Mapping[str, Any] | None,
        *,
        category: str = "",
        device: str = "",
        device_id: str = "",
        target: str = "",
        last_seen_ts: float | None = None,
        save: bool = False,
    ) -> None:
        with self._lock:
            entry = self._ensure_entity(
                entity_key,
                category=category,
                device=device,
                device_id=device_id,
                target=target,
            )
            if metadata:
                clean = redact_details(metadata)
                entry["metadata"].update(clean)
            if last_seen_ts is not None:
                entry["last_seen_ts"] = float(last_seen_ts)
            if save:
                self.save()

    def seed_state(
        self,
        entity_key: str,
        *,
        state: str,
        category: str,
        device: str,
        device_id: str,
        target: str = "",
        reason: str = "retained_snapshot",
        details: Mapping[str, Any] | None = None,
        metadata: Mapping[str, Any] | None = None,
        now_ts: float | None = None,
        emit_if_offline: bool = True,
    ) -> dict[str, Any] | None:
        """Seed baseline state from a retained snapshot without spamming ONLINE."""
        ts = time.time() if now_ts is None else float(now_ts)
        norm_state = str(state).strip().lower()
        with self._lock:
            entry = self._ensure_entity(
                entity_key,
                category=category,
                device=device,
                device_id=device_id,
                target=target,
            )
            if metadata:
                entry["metadata"].update(redact_details(metadata))
            prev_state = str(entry.get("state", "unknown"))

            if norm_state == "offline":
                if prev_state == "offline":
                    self.save()
                    return None
                entry["state"] = "offline"
                entry["since_ts"] = ts
                entry["fail_count"] = max(1, int(entry.get("fail_count", 0)))
                if entry.get("first_fail_ts") is None:
                    entry["first_fail_ts"] = ts
                merged = self._telemetry_details(entry, ts)
                merged["first_failure_utc"] = format_utc_iso(entry["first_fail_ts"])
                if details:
                    merged.update(redact_details(details))
                emitted = None
                if emit_if_offline:
                    emitted = self._emit(
                        "OFFLINE",
                        category=category,
                        device=device,
                        device_id=device_id,
                        target=target,
                        reason=reason,
                        prev_state=prev_state,
                        details=merged,
                        now_ts=ts,
                    )
                    self._record_outage_summary(emitted)
                self.save()
                return emitted

            # Online (or other healthy baseline)
            entry["fail_count"] = 0
            entry["first_fail_ts"] = None
            if entry.get("last_seen_ts") is None:
                entry["last_seen_ts"] = ts
            if prev_state == "offline":
                since = entry.get("since_ts")
                downtime = round(max(0.0, ts - float(since)), 1) if since else 0.0
                entry["state"] = "online"
                entry["since_ts"] = ts
                entry["last_seen_ts"] = ts
                merged = self._telemetry_details(entry, ts)
                if details:
                    merged.update(redact_details(details))
                emitted = self._emit(
                    "ONLINE",
                    category=category,
                    device=device,
                    device_id=device_id,
                    target=target,
                    reason=reason,
                    prev_state=prev_state,
                    downtime_s=downtime,
                    details=merged,
                    now_ts=ts,
                )
                self._record_outage_summary(emitted)
                self.save()
                return emitted

            entry["state"] = norm_state or "online"
            if entry.get("since_ts") is None:
                entry["since_ts"] = ts
            self.save()
            return None

    def record_failure(
        self,
        entity_key: str,
        *,
        category: str,
        device: str,
        device_id: str,
        target: str = "",
        reason: str = "probe_failed",
        details: Mapping[str, Any] | None = None,
        metadata: Mapping[str, Any] | None = None,
        offline_threshold: int = 2,
        now_ts: float | None = None,
    ) -> dict[str, Any] | None:
        """Record a probe/availability failure; emit OFFLINE once threshold is met."""
        ts = time.time() if now_ts is None else float(now_ts)
        threshold = max(1, int(offline_threshold))
        with self._lock:
            entry = self._ensure_entity(
                entity_key,
                category=category,
                device=device,
                device_id=device_id,
                target=target,
            )
            if metadata:
                entry["metadata"].update(redact_details(metadata))

            entry["fail_count"] = int(entry.get("fail_count", 0)) + 1
            if entry.get("first_fail_ts") is None:
                entry["first_fail_ts"] = ts

            prev_state = str(entry.get("state", "unknown"))
            if prev_state == "offline":
                self.save()
                return None

            if entry["fail_count"] < threshold:
                self.save()
                return None

            first_fail_ts = float(entry["first_fail_ts"])
            entry["state"] = "offline"
            entry["since_ts"] = first_fail_ts

            merged = self._telemetry_details(entry, ts)
            merged["fail_count"] = entry["fail_count"]
            merged["first_failure_utc"] = format_utc_iso(first_fail_ts)
            if details:
                merged.update(redact_details(details))

            emitted = self._emit(
                "OFFLINE",
                category=category,
                device=device,
                device_id=device_id,
                target=target,
                reason=reason,
                prev_state=prev_state,
                details=merged,
                now_ts=ts,
            )
            self._record_outage_summary(emitted)
            self.save()
            return emitted

    def record_success(
        self,
        entity_key: str,
        *,
        category: str,
        device: str,
        device_id: str,
        target: str = "",
        reason: str = "probe_ok",
        details: Mapping[str, Any] | None = None,
        metadata: Mapping[str, Any] | None = None,
        now_ts: float | None = None,
        emit_initial_online: bool = False,
    ) -> dict[str, Any] | None:
        """Record healthy state; emit ONLINE with exact downtime_s if recovering."""
        ts = time.time() if now_ts is None else float(now_ts)
        with self._lock:
            entry = self._ensure_entity(
                entity_key,
                category=category,
                device=device,
                device_id=device_id,
                target=target,
            )
            if metadata:
                entry["metadata"].update(redact_details(metadata))

            prev_state = str(entry.get("state", "unknown"))
            prev_since = entry.get("since_ts")

            entry["fail_count"] = 0
            entry["first_fail_ts"] = None
            entry["last_seen_ts"] = ts

            if prev_state in ("offline", "degraded"):
                downtime_s = (
                    round(max(0.0, ts - float(prev_since)), 1)
                    if isinstance(prev_since, (int, float))
                    else 0.0
                )
                entry["state"] = "online"
                entry["since_ts"] = ts
                merged = self._telemetry_details(entry, ts)
                if details:
                    merged.update(redact_details(details))
                emitted = self._emit(
                    "ONLINE",
                    category=category,
                    device=device,
                    device_id=device_id,
                    target=target,
                    reason=reason,
                    prev_state=prev_state,
                    downtime_s=downtime_s,
                    details=merged,
                    now_ts=ts,
                )
                self._record_outage_summary(emitted)
                self.save()
                return emitted

            entry["state"] = "online"
            if entry.get("since_ts") is None:
                entry["since_ts"] = ts

            emitted = None
            if emit_initial_online and prev_state == "unknown":
                merged = self._telemetry_details(entry, ts)
                if details:
                    merged.update(redact_details(details))
                emitted = self._emit(
                    "ONLINE",
                    category=category,
                    device=device,
                    device_id=device_id,
                    target=target,
                    reason=reason,
                    prev_state=prev_state,
                    details=merged,
                    now_ts=ts,
                )
            self.save()
            return emitted

    def set_custom_transition(
        self,
        entity_key: str,
        *,
        new_state: str,
        event: str,
        category: str,
        device: str,
        device_id: str,
        target: str = "",
        reason: str = "",
        details: Mapping[str, Any] | None = None,
        metadata: Mapping[str, Any] | None = None,
        compute_downtime: bool = False,
        now_ts: float | None = None,
    ) -> dict[str, Any] | None:
        """Record a specialized transition (e.g. USB_DISCONNECTED / USB_RENUMBERED)."""
        ts = time.time() if now_ts is None else float(now_ts)
        with self._lock:
            entry = self._ensure_entity(
                entity_key,
                category=category,
                device=device,
                device_id=device_id,
                target=target,
            )
            if metadata:
                entry["metadata"].update(redact_details(metadata))
            prev_state = str(entry.get("state", "unknown"))
            prev_since = entry.get("since_ts")
            downtime_s: float | None = None
            if compute_downtime and isinstance(prev_since, (int, float)):
                downtime_s = round(max(0.0, ts - float(prev_since)), 1)

            entry["state"] = new_state
            if new_state == "online":
                entry["fail_count"] = 0
                entry["first_fail_ts"] = None
                entry["last_seen_ts"] = ts
                entry["since_ts"] = ts
            else:
                if prev_state == "online" or entry.get("since_ts") is None:
                    entry["since_ts"] = ts
                entry["fail_count"] = max(1, int(entry.get("fail_count", 0)))
                if entry.get("first_fail_ts") is None:
                    entry["first_fail_ts"] = ts

            emitted = self._emit(
                event,
                category=category,
                device=device,
                device_id=device_id,
                target=target,
                reason=reason,
                prev_state=prev_state,
                downtime_s=downtime_s,
                details=details,
                now_ts=ts,
            )
            self._record_outage_summary(emitted)
            self.save()
            return emitted

    def touch_heartbeat(self, now_ts: float | None = None) -> float:
        ts = time.time() if now_ts is None else float(now_ts)
        with self._lock:
            self.last_heartbeat_ts = ts
            self.save()
            return ts

    def record_boot_gap(
        self,
        now_ts: float | None = None,
        boot_event_info: Mapping[str, Any] | None = None,
        *,
        gap_threshold_s: float = DEFAULT_BOOT_GAP_THRESHOLD_S,
    ) -> dict[str, Any] | None:
        """Detect heartbeat gap on startup and emit POWER_LOSS / RESTART / WAKE / BOOT."""
        ts = time.time() if now_ts is None else float(now_ts)
        with self._lock:
            prev_hb = self.last_heartbeat_ts
            if prev_hb is None:
                self.last_heartbeat_ts = ts
                self.save()
                return None

            gap_s = ts - float(prev_hb)
            if gap_s <= float(gap_threshold_s):
                self.last_heartbeat_ts = ts
                self.save()
                return None

            downtime_s = round(gap_s, 1)
            event_id: int | None = None
            provider = ""
            event_msg = ""
            event_time = ""
            if isinstance(boot_event_info, Mapping):
                raw_id = boot_event_info.get("event_id", boot_event_info.get("Id"))
                try:
                    if raw_id is not None:
                        event_id = int(raw_id)
                except (TypeError, ValueError):
                    event_id = None
                provider = str(
                    boot_event_info.get("provider")
                    or boot_event_info.get("ProviderName")
                    or boot_event_info.get("source")
                    or ""
                )
                event_msg = str(
                    boot_event_info.get("message")
                    or boot_event_info.get("Message")
                    or ""
                )
                event_time = str(
                    boot_event_info.get("time_created")
                    or boot_event_info.get("TimeCreated")
                    or ""
                )

            if event_id in (41, 6008):
                event_type = "POWER_LOSS"
            elif event_id == 1074:
                event_type = "RESTART"
            elif event_id == 1:
                event_type = "WAKE"
            else:
                event_type = "BOOT"

            if event_id is not None:
                desc = POWER_EVENT_DESCRIPTIONS.get(event_id, f"win_event_{event_id}")
                reason = f"event_id_{event_id}_{desc}"
            else:
                reason = "heartbeat_gap_recovered"

            hostname = socket.gethostname()
            details: dict[str, Any] = {
                "last_heartbeat_utc": format_utc_iso(prev_hb),
                "gap_threshold_s": gap_threshold_s,
            }
            if event_id is not None:
                details["win_event_id"] = event_id
            if provider:
                details["win_event_source"] = provider
            if event_time:
                details["win_event_time"] = event_time
            if event_msg:
                details["win_event_message"] = event_msg

            emitted = self._emit(
                event_type,
                category="power",
                device="host_system",
                device_id=hostname,
                target="system",
                reason=reason,
                prev_state="offline",
                downtime_s=downtime_s,
                details=details,
                now_ts=ts,
            )
            self.last_boot_event = emitted
            self._record_outage_summary(emitted)
            self.last_heartbeat_ts = ts
            self.save()
            return emitted


# ---------------------------------------------------------------------------
# Windows Event Log Power / Reboot / Wake Audit (Cross-Platform Parsers)
# ---------------------------------------------------------------------------


def _parse_event_timestamp(raw_ts: Any) -> float | None:
    if raw_ts is None:
        return None
    if isinstance(raw_ts, (int, float)):
        return float(raw_ts)
    text = str(raw_ts).strip()
    if not text:
        return None
    ms_match = _MS_DATE_RE.search(text)
    if ms_match:
        try:
            return int(ms_match.group(1)) / 1000.0
        except ValueError:
            return None
    # Normalize ISO-8601 fractional seconds (>6 digits from Windows .NET ticks)
    iso = text
    if iso.endswith("Z"):
        iso = iso[:-1] + "+00:00"
    iso = re.sub(r"\.(\d{6})\d+", r".\1", iso)
    try:
        dt = datetime.fromisoformat(iso)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    except ValueError:
        return None


def _normalize_power_event(raw: Mapping[str, Any]) -> dict[str, Any] | None:
    raw_id = raw.get("event_id")
    if raw_id is None:
        raw_id = raw.get("Id", raw.get("EventID"))
    try:
        event_id = int(raw_id)
    except (TypeError, ValueError):
        return None

    provider = str(
        raw.get("provider")
        or raw.get("ProviderName")
        or raw.get("source")
        or ""
    ).strip()

    raw_time = raw.get("time_created")
    if raw_time is None:
        raw_time = raw.get("TimeCreated")
    if isinstance(raw_time, Mapping):
        raw_time = raw_time.get("DateTime") or raw_time.get("value") or ""
    time_str = str(raw_time or "").strip()
    ts = _parse_event_timestamp(raw_time)

    message = _truncate_str(
        str(raw.get("message") or raw.get("Message") or "").strip(),
        DEFAULT_MAX_STR_LEN,
    )
    return {
        "event_id": event_id,
        "provider": provider,
        "time_created": format_utc_iso(ts) if ts is not None else time_str,
        "ts": ts,
        "message": message,
    }


def parse_power_events_json(json_text: str) -> list[dict[str, Any]]:
    """Parse PowerShell ConvertTo-Json output (list, single dict, empty, corrupt)."""
    if not json_text or not str(json_text).strip():
        return []
    try:
        parsed = json.loads(json_text)
    except (TypeError, json.JSONDecodeError):
        return []

    if parsed is None:
        return []
    if isinstance(parsed, Mapping):
        items: Sequence[Any] = [parsed]
    elif isinstance(parsed, list):
        items = parsed
    else:
        return []

    events: list[dict[str, Any]] = []
    for item in items:
        if isinstance(item, Mapping):
            norm = _normalize_power_event(item)
            if norm is not None:
                events.append(norm)
    events.sort(key=lambda e: e["ts"] if isinstance(e.get("ts"), (int, float)) else 0.0, reverse=True)
    return events


def _local_tag(tag: str) -> str:
    if "}" in tag:
        return tag.rsplit("}", 1)[-1]
    return tag


def parse_power_events_xml(xml_text: str) -> list[dict[str, Any]]:
    """Parse `wevtutil qe System /f:xml` output safely on any platform."""
    if not xml_text or not str(xml_text).strip():
        return []
    stripped = str(xml_text).strip()
    # Strip optional XML declarations before wrapping multiple <Event> elements
    stripped = re.sub(r"<\?xml[^>]*\?>", "", stripped).strip()
    if not stripped:
        return []
    wrapped = f"<Events>{stripped}</Events>"
    try:
        root = ET.fromstring(wrapped)
    except ET.ParseError:
        return []

    events: list[dict[str, Any]] = []
    for elem in root.iter():
        if _local_tag(elem.tag) != "Event":
            continue
        event_id: int | None = None
        provider = ""
        time_created = ""
        message_parts: list[str] = []

        for child in elem:
            ctag = _local_tag(child.tag)
            if ctag == "System":
                for sc in child:
                    stag = _local_tag(sc.tag)
                    if stag == "EventID" and sc.text:
                        try:
                            event_id = int(sc.text.strip())
                        except ValueError:
                            event_id = None
                    elif stag == "Provider":
                        provider = sc.attrib.get("Name", "")
                    elif stag == "TimeCreated":
                        time_created = sc.attrib.get("SystemTime", "")
            elif ctag == "RenderingInfo":
                for rc in child:
                    if _local_tag(rc.tag) == "Message" and rc.text:
                        message_parts.append(rc.text.strip())
            elif ctag == "EventData" and not message_parts:
                kv: list[str] = []
                for dc in child:
                    if _local_tag(dc.tag) == "Data" and dc.text:
                        name = dc.attrib.get("Name", "")
                        val = dc.text.strip()
                        kv.append(f"{name}={val}" if name else val)
                if kv:
                    message_parts.append(", ".join(kv))

        if event_id is not None:
            norm = _normalize_power_event(
                {
                    "event_id": event_id,
                    "provider": provider,
                    "time_created": time_created,
                    "message": " ".join(message_parts),
                }
            )
            if norm is not None:
                events.append(norm)

    events.sort(key=lambda e: e["ts"] if isinstance(e.get("ts"), (int, float)) else 0.0, reverse=True)
    return events


def query_recent_power_events(
    lookback_hours: int = 48,
    *,
    timeout_s: float = 8.0,
) -> list[dict[str, Any]]:
    """Query Windows System log for power/reboot/wake events. Never raises."""
    if os.name != "nt":
        return []
    hours = max(1, int(lookback_hours))
    ids_csv = ",".join(str(x) for x in POWER_EVENT_IDS)
    ps_script = (
        f"$start = (Get-Date).AddHours(-{hours}); "
        f"$ev = Get-WinEvent -FilterHashtable @{{LogName='System'; Id=@({ids_csv}); StartTime=$start}} "
        f"-MaxEvents 25 -ErrorAction SilentlyContinue | "
        f"Select-Object Id, ProviderName, "
        f"@{{Name='TimeCreated';Expression={{$_.TimeCreated.ToUniversalTime().ToString('o')}}}}, "
        f"Message; "
        f"if ($null -ne $ev) {{ $ev | ConvertTo-Json -Compress }}"
    )
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
            capture_output=True,
            text=True,
            timeout=timeout_s,
            check=False,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            parsed = parse_power_events_json(proc.stdout)
            if parsed:
                return parsed
    except (OSError, subprocess.SubprocessError):
        pass

    # Fallback: wevtutil XML
    ms_window = hours * 3600 * 1000
    id_expr = " or ".join(f"EventID={eid}" for eid in POWER_EVENT_IDS)
    xpath = f"*[System[({id_expr}) and TimeCreated[timediff(@SystemTime) <= {ms_window}]]]"
    try:
        proc = subprocess.run(
            ["wevtutil", "qe", "System", f"/q:{xpath}", "/f:xml", "/rd:true", "/c:25"],
            capture_output=True,
            text=True,
            timeout=timeout_s,
            check=False,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            return parse_power_events_xml(proc.stdout)
    except (OSError, subprocess.SubprocessError):
        pass
    return []


def select_relevant_boot_event(
    events: Sequence[Mapping[str, Any]],
    *,
    last_heartbeat_ts: float | None = None,
    now_ts: float | None = None,
) -> dict[str, Any] | None:
    """Pick the most informative Windows power event for a detected heartbeat gap."""
    if not events:
        return None
    end_ts = time.time() if now_ts is None else float(now_ts)
    candidates: list[dict[str, Any]] = []
    for ev in events:
        ev_dict = dict(ev)
        ev_ts = ev_dict.get("ts")
        if last_heartbeat_ts is not None and isinstance(ev_ts, (int, float)):
            if (last_heartbeat_ts - 180.0) <= float(ev_ts) <= (end_ts + 180.0):
                candidates.append(ev_dict)
        else:
            candidates.append(ev_dict)
    if not candidates:
        return None

    priority = {41: 0, 6008: 1, 1074: 2, 1: 3, 42: 4}
    candidates.sort(
        key=lambda e: (
            priority.get(int(e.get("event_id", 0)), 99),
            -(float(e["ts"]) if isinstance(e.get("ts"), (int, float)) else 0.0),
        )
    )
    return candidates[0]


# ---------------------------------------------------------------------------
# Pure-Stdlib MQTT 3.1.1 Packet Helpers & Message Processor
# ---------------------------------------------------------------------------


def _encode_remaining_length(length: int) -> bytes:
    out = bytearray()
    val = int(length)
    while True:
        encoded_byte = val % 128
        val //= 128
        if val > 0:
            encoded_byte |= 0x80
        out.append(encoded_byte)
        if val == 0:
            break
    return bytes(out)


def _encode_mqtt_str(text: str) -> bytes:
    raw = text.encode("utf-8")
    return struct.pack("!H", len(raw)) + raw


def build_connect_packet(
    client_id: str,
    *,
    keepalive: int = 30,
    username: str | None = None,
    password: str | None = None,
) -> bytes:
    protocol_name = _encode_mqtt_str("MQTT")
    protocol_level = b"\x04"  # MQTT 3.1.1
    connect_flags = 0x02  # Clean session
    payload = bytearray(_encode_mqtt_str(client_id))
    if username:
        connect_flags |= 0x80
        payload.extend(_encode_mqtt_str(username))
    if password:
        connect_flags |= 0x40
        payload.extend(_encode_mqtt_str(password))
    var_header = protocol_name + protocol_level + bytes([connect_flags]) + struct.pack("!H", keepalive)
    body = var_header + bytes(payload)
    return b"\x10" + _encode_remaining_length(len(body)) + body


def build_subscribe_packet(packet_id: int, topics: Sequence[tuple[str, int]]) -> bytes:
    body = bytearray(struct.pack("!H", packet_id & 0xFFFF))
    for topic, qos in topics:
        body.extend(_encode_mqtt_str(topic))
        body.append(int(qos) & 0x03)
    return b"\x82" + _encode_remaining_length(len(body)) + bytes(body)


def build_pingreq_packet() -> bytes:
    return b"\xc0\x00"


def build_puback_packet(packet_id: int) -> bytes:
    return b"\x40\x02" + struct.pack("!H", packet_id & 0xFFFF)


def build_disconnect_packet() -> bytes:
    return b"\xe0\x00"


def parse_publish_packet(flags: int, payload: bytes) -> tuple[str, bytes, int | None]:
    qos = (flags >> 1) & 0x03
    if len(payload) < 2:
        raise ValueError("Truncated MQTT PUBLISH topic length")
    tlen = struct.unpack("!H", payload[:2])[0]
    offset = 2
    if len(payload) < offset + tlen:
        raise ValueError("Truncated MQTT PUBLISH topic")
    topic = payload[offset : offset + tlen].decode("utf-8", errors="replace")
    offset += tlen
    packet_id: int | None = None
    if qos > 0:
        if len(payload) < offset + 2:
            raise ValueError("Truncated MQTT PUBLISH packet_id")
        packet_id = struct.unpack("!H", payload[offset : offset + 2])[0]
        offset += 2
    return topic, payload[offset:], packet_id


class MqttMessageProcessor:
    """Processes Zigbee2MQTT topics into StateTracker updates & exact events."""

    TRACKED_BRIDGE_EVENTS: frozenset[str] = frozenset(
        {"device_announce", "device_leave", "device_joined", "device_interview"}
    )

    def __init__(self, tracker: StateTracker, *, base_topic: str = "zigbee2mqtt") -> None:
        self.tracker = tracker
        self.base_topic = base_topic.rstrip("/")
        self.name_to_device: dict[str, dict[str, Any]] = {}
        self.ieee_to_name: dict[str, str] = {}
        self._lock = threading.RLock()

    def _device_identity(self, friendly_name: str) -> tuple[str, dict[str, Any]]:
        with self._lock:
            info = self.name_to_device.get(friendly_name, {})
            ieee = str(info.get("ieee_address") or friendly_name)
            return ieee, dict(info)

    @staticmethod
    def _parse_state_payload(payload_text: str) -> str | None:
        stripped = payload_text.strip()
        if not stripped:
            return None
        if stripped.startswith("{"):
            try:
                obj = json.loads(stripped)
                if isinstance(obj, Mapping) and obj.get("state") is not None:
                    return str(obj["state"]).strip().lower()
            except json.JSONDecodeError:
                return None
            return None
        return stripped.lower()

    def handle_message(
        self,
        topic: str,
        payload: bytes | str,
        *,
        retained: bool = False,
        now_ts: float | None = None,
    ) -> list[dict[str, Any]]:
        """Process a single MQTT PUBLISH message; returns list of emitted events."""
        ts = time.time() if now_ts is None else float(now_ts)
        text = payload.decode("utf-8", errors="replace") if isinstance(payload, bytes) else str(payload)
        prefix = f"{self.base_topic}/"
        if not topic.startswith(prefix):
            return []
        sub = topic[len(prefix) :]
        emitted: list[dict[str, Any]] = []

        if sub == "bridge/devices":
            self._handle_bridge_devices(text)
            return emitted

        if sub == "bridge/state":
            ev = self._handle_bridge_state(topic, text, retained=retained, now_ts=ts)
            if ev:
                emitted.append(ev)
            return emitted

        if sub == "bridge/event":
            ev = self._handle_bridge_event(topic, text, retained=retained, now_ts=ts)
            if ev:
                emitted.append(ev)
            return emitted

        if sub.endswith("/availability"):
            device_name = sub[: -len("/availability")]
            if device_name and "/" not in device_name and device_name != "bridge":
                ev = self._handle_device_availability(
                    device_name, topic, text, retained=retained, now_ts=ts
                )
                if ev:
                    emitted.append(ev)
            return emitted

        if "/" not in sub and sub != "bridge":
            self._handle_device_telemetry(sub, topic, text, retained=retained, now_ts=ts)
        return emitted

    def _handle_bridge_devices(self, text: str) -> None:
        try:
            devices = json.loads(text)
        except json.JSONDecodeError:
            return
        if not isinstance(devices, list):
            return
        with self._lock:
            for dev in devices:
                if not isinstance(dev, Mapping):
                    continue
                ieee = str(dev.get("ieee_address") or "").strip()
                fname = str(dev.get("friendly_name") or ieee).strip()
                if not fname:
                    continue
                definition = dev.get("definition")
                model = ""
                vendor = ""
                if isinstance(definition, Mapping):
                    model = str(definition.get("model") or "")
                    vendor = str(definition.get("vendor") or "")
                if not model:
                    model = str(dev.get("model_id") or "")
                if not vendor:
                    vendor = str(dev.get("manufacturer") or "")
                meta = {
                    "ieee_address": ieee or fname,
                    "friendly_name": fname,
                    "model": model,
                    "vendor": vendor,
                    "type": str(dev.get("type") or ""),
                    "power_source": str(dev.get("power_source") or ""),
                }
                self.name_to_device[fname] = meta
                if ieee:
                    self.ieee_to_name[ieee] = fname
                entity_key = f"zigbee:{ieee or fname}"
                self.tracker.update_metadata(
                    entity_key,
                    meta,
                    category="zigbee",
                    device=fname,
                    device_id=ieee or fname,
                    target=f"{self.base_topic}/{fname}/availability",
                    save=False,
                )
        self.tracker.save()

    def _handle_bridge_state(
        self,
        topic: str,
        text: str,
        *,
        retained: bool,
        now_ts: float,
    ) -> dict[str, Any] | None:
        state = self._parse_state_payload(text)
        if state not in ("online", "offline"):
            return None
        entity_key = "service:zigbee2mqtt_bridge"
        if retained:
            return self.tracker.seed_state(
                entity_key,
                state=state,
                category="service",
                device="zigbee2mqtt_bridge",
                device_id="zigbee2mqtt_bridge",
                target=topic,
                reason="bridge_state_retained_offline" if state == "offline" else "bridge_state_retained_online",
                now_ts=now_ts,
                emit_if_offline=True,
            )
        if state == "offline":
            return self.tracker.record_failure(
                entity_key,
                category="service",
                device="zigbee2mqtt_bridge",
                device_id="zigbee2mqtt_bridge",
                target=topic,
                reason="bridge_state_offline",
                offline_threshold=1,
                now_ts=now_ts,
            )
        return self.tracker.record_success(
            entity_key,
            category="service",
            device="zigbee2mqtt_bridge",
            device_id="zigbee2mqtt_bridge",
            target=topic,
            reason="bridge_state_online",
            now_ts=now_ts,
        )

    def _handle_bridge_event(
        self,
        topic: str,
        text: str,
        *,
        retained: bool,
        now_ts: float,
    ) -> dict[str, Any] | None:
        if retained:
            return None
        try:
            obj = json.loads(text)
        except json.JSONDecodeError:
            return None
        if not isinstance(obj, Mapping):
            return None
        ev_type = str(obj.get("type") or "").strip()
        if ev_type not in self.TRACKED_BRIDGE_EVENTS:
            return None
        data = obj.get("data")
        data_map = data if isinstance(data, Mapping) else {}
        ieee = str(data_map.get("ieee_address") or "").strip()
        fname = str(data_map.get("friendly_name") or "").strip()
        with self._lock:
            if not fname and ieee:
                fname = self.ieee_to_name.get(ieee, "")
            if not ieee and fname:
                ieee = str(self.name_to_device.get(fname, {}).get("ieee_address") or "")
            cached = self.name_to_device.get(fname, {}) if fname else {}

        details: dict[str, Any] = dict(data_map)
        if cached.get("model") and "model" not in details:
            details["model"] = cached["model"]
        if cached.get("vendor") and "vendor" not in details:
            details["vendor"] = cached["vendor"]

        return append_event(
            "DEVICE_EVENT",
            category="zigbee",
            device=fname or ieee or "unknown_zigbee_device",
            device_id=ieee or fname or "unknown",
            target=topic,
            reason=ev_type,
            details=details,
            now_ts=now_ts,
            log_path=self.tracker.events_log_path,
            max_bytes=self.tracker.max_log_bytes,
            backup_count=self.tracker.backup_count,
        )

    def _handle_device_availability(
        self,
        friendly_name: str,
        topic: str,
        text: str,
        *,
        retained: bool,
        now_ts: float,
    ) -> dict[str, Any] | None:
        state = self._parse_state_payload(text)
        if state not in ("online", "offline"):
            return None
        ieee, meta = self._device_identity(friendly_name)
        entity_key = f"zigbee:{ieee}"
        if retained:
            return self.tracker.seed_state(
                entity_key,
                state=state,
                category="zigbee",
                device=friendly_name,
                device_id=ieee,
                target=topic,
                reason="availability_retained_offline" if state == "offline" else "availability_retained_online",
                metadata=meta,
                now_ts=now_ts,
                emit_if_offline=True,
            )
        if state == "offline":
            return self.tracker.record_failure(
                entity_key,
                category="zigbee",
                device=friendly_name,
                device_id=ieee,
                target=topic,
                reason="zigbee_availability_offline",
                metadata=meta,
                offline_threshold=1,
                now_ts=now_ts,
            )
        return self.tracker.record_success(
            entity_key,
            category="zigbee",
            device=friendly_name,
            device_id=ieee,
            target=topic,
            reason="zigbee_availability_online",
            metadata=meta,
            now_ts=now_ts,
        )

    def _handle_device_telemetry(
        self,
        friendly_name: str,
        topic: str,
        text: str,
        *,
        retained: bool,
        now_ts: float,
    ) -> None:
        if not text.strip().startswith("{"):
            return
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            return
        if not isinstance(data, Mapping):
            return
        ieee, meta = self._device_identity(friendly_name)
        entity_key = f"zigbee:{ieee}"
        telemetry: dict[str, Any] = dict(meta)
        if data.get("linkquality") is not None:
            telemetry["lqi"] = data["linkquality"]
            telemetry["linkquality"] = data["linkquality"]
        if data.get("battery") is not None:
            telemetry["battery"] = data["battery"]
        if data.get("voltage") is not None:
            telemetry["voltage"] = data["voltage"]

        seen_ts: float | None = None
        if not retained:
            seen_ts = now_ts
        else:
            raw_ls = data.get("last_seen")
            if isinstance(raw_ls, (int, float)):
                seen_ts = float(raw_ls) / 1000.0 if raw_ls > 1e11 else float(raw_ls)
            elif isinstance(raw_ls, str):
                seen_ts = _parse_event_timestamp(raw_ls)
            if seen_ts is None:
                existing = self.tracker.get_entity(entity_key)
                if not existing or existing.get("last_seen_ts") is None:
                    seen_ts = now_ts

        self.tracker.update_metadata(
            entity_key,
            telemetry,
            category="zigbee",
            device=friendly_name,
            device_id=ieee,
            target=topic,
            last_seen_ts=seen_ts,
            save=False,
        )


class MqttWatcher:
    """Pure-stdlib MQTT 3.1.1 subscriber thread with PINGREQ/PINGRESP supervision."""

    def __init__(
        self,
        tracker: StateTracker,
        *,
        host: str = "127.0.0.1",
        port: int = 1883,
        client_id: str = DEFAULT_MQTT_CLIENT_ID,
        username: str | None = None,
        password: str | None = None,
        base_topic: str = "zigbee2mqtt",
        keepalive: int = 30,
        connect_timeout: float = 5.0,
    ) -> None:
        self.tracker = tracker
        self.host = host
        self.port = int(port)
        self.client_id = client_id
        self.username = username
        self.password = password
        self.base_topic = base_topic.rstrip("/")
        self.keepalive = max(10, int(keepalive))
        self.connect_timeout = float(connect_timeout)
        self.processor = MqttMessageProcessor(tracker, base_topic=self.base_topic)
        self._packet_id = 1

    def _next_packet_id(self) -> int:
        pid = self._packet_id
        self._packet_id = (self._packet_id % 65535) + 1
        return pid

    @property
    def _broker_entity_key(self) -> str:
        return f"mqtt:{self.host}:{self.port}"

    @property
    def _broker_target(self) -> str:
        return f"{self.host}:{self.port}"

    @staticmethod
    def _recv_exact(sock: socket.socket, n: int) -> bytes:
        buf = bytearray()
        while len(buf) < n:
            chunk = sock.recv(n - len(buf))
            if not chunk:
                raise EOFError("MQTT socket closed by peer")
            buf.extend(chunk)
        return bytes(buf)

    def _read_packet(self, sock: socket.socket) -> tuple[int, int, bytes] | None:
        try:
            first = sock.recv(1)
        except (TimeoutError, socket.timeout):
            return None
        if not first:
            raise EOFError("MQTT socket closed by peer")
        header = first[0]
        packet_type = (header >> 4) & 0x0F
        flags = header & 0x0F

        multiplier = 1
        rem_len = 0
        for _ in range(4):
            b = self._recv_exact(sock, 1)[0]
            rem_len += (b & 0x7F) * multiplier
            if (b & 0x80) == 0:
                break
            multiplier *= 128
        else:
            raise ValueError("Malformed MQTT remaining length")

        payload = self._recv_exact(sock, rem_len) if rem_len > 0 else b""
        return packet_type, flags, payload

    def run(self, stop_event: threading.Event) -> None:
        backoff = 2.0
        topics = [
            (f"{self.base_topic}/bridge/state", 0),
            (f"{self.base_topic}/bridge/devices", 0),
            (f"{self.base_topic}/bridge/event", 0),
            (f"{self.base_topic}/+/availability", 0),
            (f"{self.base_topic}/+", 0),
        ]

        while not stop_event.is_set():
            sock: socket.socket | None = None
            try:
                sock = socket.create_connection((self.host, self.port), timeout=self.connect_timeout)
                sock.settimeout(self.connect_timeout)
                sock.sendall(
                    build_connect_packet(
                        self.client_id,
                        keepalive=self.keepalive,
                        username=self.username,
                        password=self.password,
                    )
                )
                pkt = self._read_packet(sock)
                if pkt is None:
                    raise TimeoutError("MQTT CONNACK timeout")
                ptype, _flags, payload = pkt
                if ptype != 2 or len(payload) < 2:
                    raise OSError("Invalid MQTT CONNACK response")
                rc = payload[1]
                if rc != 0:
                    raise OSError(f"MQTT CONNACK rejected rc={rc}")

                sock.sendall(build_subscribe_packet(self._next_packet_id(), topics))
                sock.settimeout(1.0)

                self.tracker.record_success(
                    self._broker_entity_key,
                    category="mqtt",
                    device="mosquitto",
                    device_id=self._broker_target,
                    target=self._broker_target,
                    reason="mqtt_connected",
                )
                backoff = 2.0
                last_tx = time.monotonic()
                ping_pending_since: float | None = None
                ping_interval = max(5.0, self.keepalive / 2.0)

                while not stop_event.is_set():
                    pkt = self._read_packet(sock)
                    now_mono = time.monotonic()
                    if pkt is not None:
                        ptype, flags, payload = pkt
                        if ptype == 3:  # PUBLISH
                            retained = bool(flags & 0x01)
                            topic, msg_bytes, pid = parse_publish_packet(flags, payload)
                            if pid is not None:
                                sock.sendall(build_puback_packet(pid))
                                last_tx = now_mono
                            self.processor.handle_message(topic, msg_bytes, retained=retained)
                        elif ptype == 13:  # PINGRESP
                            ping_pending_since = None
                    # In MQTT 3.1.1 only client->server packets reset the broker keepalive timer,
                    # so PINGREQ/PINGRESP checks must run even while QoS 0 PUBLISH packets arrive.
                    if ping_pending_since is not None and (now_mono - ping_pending_since) > min(15.0, self.keepalive):
                        raise TimeoutError("MQTT PINGRESP timeout")
                    if (now_mono - last_tx) >= ping_interval and ping_pending_since is None:
                        sock.sendall(build_pingreq_packet())
                        last_tx = now_mono
                        ping_pending_since = now_mono

                # Graceful shutdown requested
                try:
                    sock.sendall(build_disconnect_packet())
                except OSError:
                    pass
                break

            except Exception as exc:
                if stop_event.is_set():
                    break
                reason = (
                    "mqtt_ping_timeout"
                    if "PINGRESP" in str(exc)
                    else classify_os_error(exc)
                )
                self.tracker.record_failure(
                    self._broker_entity_key,
                    category="mqtt",
                    device="mosquitto",
                    device_id=self._broker_target,
                    target=self._broker_target,
                    reason=reason,
                    details={"error": str(exc)},
                    offline_threshold=1,
                )
                stop_event.wait(backoff)
                backoff = min(30.0, backoff * 2.0)
            finally:
                if sock is not None:
                    try:
                        sock.close()
                    except OSError:
                        pass


# ---------------------------------------------------------------------------
# Read-Only Probes: Services, Tuya LAN, USB Coordinator, Gateway
# ---------------------------------------------------------------------------


def probe_tcp_endpoint(
    host: str,
    port: int,
    *,
    timeout: float = 2.0,
    connector: Callable[..., Any] | None = None,
) -> tuple[bool, str, float]:
    """Read-only TCP connect/close probe. Returns (ok, reason, latency_ms)."""
    connect_fn = connector or socket.create_connection
    start = time.monotonic()
    sock = None
    try:
        sock = connect_fn((host, int(port)), timeout=timeout)
        elapsed_ms = round((time.monotonic() - start) * 1000.0, 1)
        return True, "tcp_ok", elapsed_ms
    except Exception as exc:
        elapsed_ms = round((time.monotonic() - start) * 1000.0, 1)
        return False, classify_os_error(exc), elapsed_ms
    finally:
        if sock is not None:
            try:
                sock.close()
            except Exception:
                pass


def probe_service_endpoint(
    name: str,
    host: str,
    port: int,
    tracker: StateTracker,
    *,
    timeout: float = 2.0,
    offline_threshold: int = 2,
    now_ts: float | None = None,
    connector: Callable[..., Any] | None = None,
) -> dict[str, Any] | None:
    target = f"{host}:{int(port)}"
    entity_key = f"service:{name}"
    ok, reason, latency_ms = probe_tcp_endpoint(
        host, int(port), timeout=timeout, connector=connector
    )
    if ok:
        return tracker.record_success(
            entity_key,
            category="service",
            device=name,
            device_id=name,
            target=target,
            reason=reason,
            details={"latency_ms": latency_ms},
            now_ts=now_ts,
        )
    return tracker.record_failure(
        entity_key,
        category="service",
        device=name,
        device_id=name,
        target=target,
        reason=reason,
        details={"latency_ms": latency_ms},
        offline_threshold=offline_threshold,
        now_ts=now_ts,
    )


def load_tuya_devices(path: Path | str) -> list[dict[str, Any]]:
    """Dynamically load Tuya LAN device descriptors, strictly scrubbing secrets."""
    cfg_path = Path(path)
    if not cfg_path.exists():
        return []
    try:
        raw = json.loads(cfg_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []

    raw_items: list[tuple[str, Mapping[str, Any]]] = []
    if isinstance(raw, list):
        for idx, item in enumerate(raw):
            if isinstance(item, Mapping):
                fallback_key = str(
                    item.get("device_id") or item.get("id") or item.get("dev_id") or idx
                )
                raw_items.append((fallback_key, item))
    elif isinstance(raw, Mapping):
        devs = raw.get("devices")
        if isinstance(devs, list):
            for idx, item in enumerate(devs):
                if isinstance(item, Mapping):
                    fallback_key = str(
                        item.get("device_id") or item.get("id") or item.get("dev_id") or idx
                    )
                    raw_items.append((fallback_key, item))
        elif isinstance(devs, Mapping):
            for k, item in devs.items():
                if isinstance(item, Mapping):
                    raw_items.append((str(k), item))
        else:
            for k, item in raw.items():
                if isinstance(item, Mapping) and ("ip" in item or "host" in item):
                    raw_items.append((str(k), item))

    result: list[dict[str, Any]] = []
    for fallback_key, item in raw_items:
        ip = str(item.get("ip") or item.get("host") or "").strip()
        if not ip:
            continue
        device_id = str(
            item.get("device_id") or item.get("id") or item.get("dev_id") or fallback_key
        ).strip()
        label = str(
            item.get("label")
            or item.get("name")
            or item.get("friendly_name")
            or item.get("profile")
            or device_id
        ).strip()
        try:
            port = int(item.get("port") or 6668)
        except (TypeError, ValueError):
            port = 6668
        safe_entry: dict[str, Any] = {
            "id": device_id,
            "device_id": device_id,
            "name": label,
            "label": label,
            "ip": ip,
            "port": port,
        }
        if item.get("profile"):
            safe_entry["profile"] = str(item["profile"])
        if item.get("model"):
            safe_entry["model"] = str(item["model"])
        if item.get("version"):
            safe_entry["version"] = str(item["version"])
        result.append(safe_entry)
    return result


def probe_tuya_device(
    device_entry: Mapping[str, Any],
    tracker: StateTracker,
    *,
    timeout: float = 2.0,
    offline_threshold: int = 2,
    now_ts: float | None = None,
    connector: Callable[..., Any] | None = None,
) -> dict[str, Any] | None:
    """Read-only TCP probe to Tuya LAN port 6668. NEVER logs local_key."""
    safe = redact_details(device_entry)
    ip = str(safe.get("ip") or safe.get("host") or "").strip()
    if not ip:
        return None
    dev_id = str(
        safe.get("device_id") or safe.get("id") or safe.get("dev_id") or ip
    ).strip()
    name = str(
        safe.get("label")
        or safe.get("name")
        or safe.get("friendly_name")
        or safe.get("profile")
        or dev_id
    ).strip()
    try:
        port = int(safe.get("port") or 6668)
    except (TypeError, ValueError):
        port = 6668

    target = f"{ip}:{port}"
    entity_key = f"tuya:{dev_id}"
    meta = {
        k: v
        for k, v in safe.items()
        if k in ("model", "profile", "version", "ip", "port")
    }

    ok, reason, latency_ms = probe_tcp_endpoint(
        ip, port, timeout=timeout, connector=connector
    )
    if ok:
        return tracker.record_success(
            entity_key,
            category="tuya",
            device=name,
            device_id=dev_id,
            target=target,
            reason=reason,
            details={"latency_ms": latency_ms},
            metadata=meta,
            now_ts=now_ts,
        )
    return tracker.record_failure(
        entity_key,
        category="tuya",
        device=name,
        device_id=dev_id,
        target=target,
        reason=reason,
        details={"latency_ms": latency_ms},
        metadata=meta,
        offline_threshold=offline_threshold,
        now_ts=now_ts,
    )


def _import_z2m_supervisor() -> Any | None:
    for mod_name in ("scripts_w6.z2m_supervisor", "z2m_supervisor"):
        try:
            __import__(mod_name)
            return sys.modules[mod_name]
        except Exception:
            continue
    return None


def _fallback_list_serial_ports() -> list[str]:
    if os.name != "nt":
        return []
    try:
        import winreg  # type: ignore[import-not-found]

        ports: list[str] = []
        with winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DEVICEMAP\SERIALCOMM"
        ) as key:
            idx = 0
            while True:
                try:
                    _name, val, _kind = winreg.EnumValue(key, idx)
                    if isinstance(val, str) and val.strip():
                        ports.append(val.strip().upper())
                    idx += 1
                except OSError:
                    break
        return sorted(set(ports))
    except Exception:
        return []


def get_usb_coordinator_snapshot(
    z2m_config_path: Path | str | None = None,
) -> tuple[str | None, list[str], list[str]]:
    """Read-only snapshot of (expected_port, available_ports, cp210x_ports)."""
    sup = _import_z2m_supervisor()
    expected: str | None = None
    available: list[str] = []
    cp210x: list[str] = []

    if sup is not None:
        parse_fn = getattr(sup, "parse_z2m_serial_port", None)
        if callable(parse_fn):
            try:
                raw_exp = parse_fn(Path(z2m_config_path or default_z2m_config_path()))
                if raw_exp:
                    expected = str(raw_exp).strip().upper()
            except Exception as exc:
                print(f"z2m serial port unreadable: {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)

        list_fn = getattr(sup, "list_serial_ports", None)
        if callable(list_fn):
            try:
                raw_avail = list_fn()
                if isinstance(raw_avail, Mapping):
                    available = [str(v).strip().upper() for v in raw_avail.values() if v]
                elif isinstance(raw_avail, Sequence) and not isinstance(raw_avail, (str, bytes)):
                    available = [str(p).strip().upper() for p in raw_avail if p]
            except Exception:
                available = []

        cp_fn = getattr(sup, "detect_cp210x_ports", None)
        if callable(cp_fn):
            try:
                raw_cp = cp_fn()
                if isinstance(raw_cp, Sequence) and not isinstance(raw_cp, (str, bytes)):
                    cp210x = [str(p).strip().upper() for p in raw_cp if p]
            except Exception:
                cp210x = []
    else:
        available = _fallback_list_serial_ports()

    return expected, sorted(set(available)), sorted(set(cp210x))


def check_usb_coordinator(
    tracker: StateTracker,
    *,
    expected_port: str | None,
    available_ports: Sequence[str],
    cp210x_ports: Sequence[str],
    now_ts: float | None = None,
) -> dict[str, Any] | None:
    """Evaluate read-only USB serial port registry snapshot for coordinator health."""
    ts = time.time() if now_ts is None else float(now_ts)
    norm_avail = [str(p).strip().upper() for p in available_ports if str(p).strip()]
    norm_cp = [str(p).strip().upper() for p in cp210x_ports if str(p).strip()]
    entity_key = "usb:zigbee_coordinator"
    existing = tracker.get_entity(entity_key)
    prev_state = str(existing.get("state", "unknown")) if existing else "unknown"
    prev_meta = existing.get("metadata", {}) if existing else {}
    # Without a readable Z2M config, compare with the port seen earlier: an unplugged
    # dongle leaves no CP210x port behind, so falling back to that list alone sees nothing.
    exp = str(expected_port or prev_meta.get("expected_port") or (norm_cp[0] if norm_cp else "")).strip().upper()
    if not exp:
        return None

    if exp in norm_avail:
        if prev_state in ("offline", "degraded"):
            return tracker.set_custom_transition(
                entity_key,
                new_state="online",
                event="USB_RECONNECTED",
                category="usb",
                device="zigbee_coordinator",
                device_id=exp,
                target=exp,
                reason="usb_port_restored",
                details={
                    "expected_port": exp,
                    "available_ports": norm_avail,
                },
                metadata={"expected_port": exp, "detected_port": exp},
                compute_downtime=True,
                now_ts=ts,
            )
        tracker.seed_state(
            entity_key,
            state="online",
            category="usb",
            device="zigbee_coordinator",
            device_id=exp,
            target=exp,
            reason="usb_port_present",
            metadata={"expected_port": exp, "detected_port": exp},
            now_ts=ts,
            emit_if_offline=False,
        )
        return None

    # Expected port is missing — check if CP210x renumbered onto another port
    alt_cp = [p for p in norm_cp if p != exp]
    if alt_cp:
        detected = alt_cp[0]
        if prev_state == "degraded" and prev_meta.get("detected_port") == detected:
            return None
        return tracker.set_custom_transition(
            entity_key,
            new_state="degraded",
            event="USB_RENUMBERED",
            category="usb",
            device="zigbee_coordinator",
            device_id=detected,
            target=detected,
            reason=f"expected={exp} detected={detected}",
            details={
                "expected_port": exp,
                "detected_port": detected,
                "available_ports": norm_avail,
                "cp210x_ports": norm_cp,
            },
            metadata={"expected_port": exp, "detected_port": detected},
            compute_downtime=False,
            now_ts=ts,
        )

    # Completely missing
    if prev_state == "offline":
        return None
    return tracker.set_custom_transition(
        entity_key,
        new_state="offline",
        event="USB_DISCONNECTED",
        category="usb",
        device="zigbee_coordinator",
        device_id=exp,
        target=exp,
        reason="usb_port_missing",
        details={
            "expected_port": exp,
            "available_ports": norm_avail,
            "cp210x_ports": norm_cp,
        },
        metadata={"expected_port": exp, "detected_port": None},
        compute_downtime=False,
        now_ts=ts,
    )


def detect_default_gateway() -> str | None:
    """Best-effort read-only default gateway IP auto-detection. Never raises."""
    try:
        if os.name == "nt":
            proc = subprocess.run(
                ["route", "PRINT", "0.0.0.0"],
                capture_output=True,
                text=True,
                timeout=3.0,
                check=False,
            )
            if proc.returncode == 0:
                for line in proc.stdout.splitlines():
                    parts = line.split()
                    if len(parts) >= 4 and parts[0] == "0.0.0.0" and parts[1] == "0.0.0.0":
                        gw = parts[2]
                        socket.inet_aton(gw)
                        return gw
        else:
            route_file = Path("/proc/net/route")
            if route_file.exists():
                for line in route_file.read_text(encoding="utf-8").splitlines()[1:]:
                    fields = line.split()
                    if len(fields) >= 3 and fields[1] == "00000000":
                        gw_hex = fields[2]
                        gw = socket.inet_ntoa(struct.pack("<L", int(gw_hex, 16)))
                        if gw != "0.0.0.0":
                            return gw
    except Exception:
        return None
    return None


def probe_gateway(
    gateway_ip: str,
    tracker: StateTracker,
    *,
    ports: Sequence[int] = (53, 80, 443),
    timeout: float = 2.0,
    offline_threshold: int = 2,
    now_ts: float | None = None,
    connector: Callable[..., Any] | None = None,
) -> dict[str, Any] | None:
    """Read-only TCP reachability probe for default gateway (RST counts as alive)."""
    last_reason = "tcp_timeout"
    best_latency = 0.0
    reachable = False
    for port in ports:
        ok, reason, latency_ms = probe_tcp_endpoint(
            gateway_ip, port, timeout=timeout, connector=connector
        )
        best_latency = latency_ms
        if ok or reason == "connection_refused":
            reachable = True
            last_reason = "gateway_tcp_ok" if ok else "gateway_tcp_rst"
            break
        last_reason = reason

    entity_key = f"network:gateway:{gateway_ip}"
    if reachable:
        return tracker.record_success(
            entity_key,
            category="network",
            device="default_gateway",
            device_id=gateway_ip,
            target=gateway_ip,
            reason=last_reason,
            details={"latency_ms": best_latency},
            now_ts=now_ts,
        )
    return tracker.record_failure(
        entity_key,
        category="network",
        device="default_gateway",
        device_id=gateway_ip,
        target=gateway_ip,
        reason=last_reason,
        details={"latency_ms": best_latency},
        offline_threshold=offline_threshold,
        now_ts=now_ts,
    )


# ---------------------------------------------------------------------------
# Probe Cycle & Daemon Loop
# ---------------------------------------------------------------------------


def parse_extra_service(spec: str) -> tuple[str, str, int]:
    """Parse `--extra-service name=host:port` into `(name, host, port)`."""
    if "=" not in spec:
        raise ValueError(f"Invalid --extra-service '{spec}' (expected name=host:port)")
    name, addr = spec.split("=", 1)
    name = name.strip()
    if ":" not in addr:
        raise ValueError(f"Invalid --extra-service '{spec}' (missing :port)")
    host, port_s = addr.rsplit(":", 1)
    host = host.strip()
    port = int(port_s.strip())
    if not name or not host or not (1 <= port <= 65535):
        raise ValueError(f"Invalid --extra-service '{spec}'")
    return name, host, port


def run_probe_cycle(
    tracker: StateTracker,
    *,
    services: Sequence[tuple[str, str, int]] = DEFAULT_SERVICES,
    tuya_config_path: Path | str | None = None,
    z2m_config_path: Path | str | None = None,
    gateway_ip: str | None = None,
    timeout: float = 2.0,
) -> None:
    for name, host, port in services:
        probe_service_endpoint(name, host, port, tracker, timeout=timeout)

    if tuya_config_path is not None:
        for dev in load_tuya_devices(tuya_config_path):
            probe_tuya_device(dev, tracker, timeout=timeout)

    expected_port, avail_ports, cp_ports = get_usb_coordinator_snapshot(z2m_config_path)
    check_usb_coordinator(
        tracker,
        expected_port=expected_port,
        available_ports=avail_ports,
        cp210x_ports=cp_ports,
    )

    if gateway_ip:
        probe_gateway(gateway_ip, tracker, timeout=timeout)

    tracker.touch_heartbeat()


def run_daemon(
    tracker: StateTracker,
    *,
    mqtt_host: str = "127.0.0.1",
    mqtt_port: int = 1883,
    mqtt_user: str | None = None,
    mqtt_pass: str | None = None,
    services: Sequence[tuple[str, str, int]] = DEFAULT_SERVICES,
    tuya_config_path: Path | str | None = None,
    z2m_config_path: Path | str | None = None,
    gateway_ip: str | None = None,
    probe_interval_s: float = DEFAULT_PROBE_INTERVAL_S,
    boot_gap_threshold_s: float = DEFAULT_BOOT_GAP_THRESHOLD_S,
    stop_event: threading.Event | None = None,
) -> int:
    stop = stop_event or threading.Event()
    hostname = socket.gethostname()

    def _handle_signal(_signum: int, _frame: Any) -> None:
        stop.set()

    for sig_name in ("SIGINT", "SIGTERM", "SIGBREAK"):
        sig = getattr(signal, sig_name, None)
        if sig is not None:
            try:
                signal.signal(sig, _handle_signal)
            except (OSError, ValueError):
                pass

    # Startup power/boot outage audit (runs once)
    power_events = query_recent_power_events(lookback_hours=48)
    chosen_boot = select_relevant_boot_event(
        power_events,
        last_heartbeat_ts=tracker.last_heartbeat_ts,
    )
    tracker.record_boot_gap(
        boot_event_info=chosen_boot,
        gap_threshold_s=boot_gap_threshold_s,
    )

    append_event(
        "SUPERVISOR_START",
        category="supervisor",
        device="device_monitor",
        device_id=hostname,
        target=f"{mqtt_host}:{mqtt_port}",
        reason="daemon_started",
        details={
            "probe_interval_s": probe_interval_s,
            "services": [s[0] for s in services],
            "gateway_ip": gateway_ip or "",
        },
        log_path=tracker.events_log_path,
        max_bytes=tracker.max_log_bytes,
        backup_count=tracker.backup_count,
    )

    watcher = MqttWatcher(
        tracker,
        host=mqtt_host,
        port=mqtt_port,
        username=mqtt_user,
        password=mqtt_pass,
    )
    mqtt_thread = threading.Thread(
        target=watcher.run,
        args=(stop,),
        name="openbridge-mqtt-watcher",
        daemon=True,
    )
    mqtt_thread.start()

    try:
        while not stop.is_set():
            try:
                run_probe_cycle(
                    tracker,
                    services=services,
                    tuya_config_path=tuya_config_path,
                    z2m_config_path=z2m_config_path,
                    gateway_ip=gateway_ip,
                )
            except Exception as exc:
                append_event(
                    "CRASH",
                    category="supervisor",
                    device="device_monitor",
                    device_id=hostname,
                    target="probe_loop",
                    reason=classify_os_error(exc),
                    details={"error": str(exc)},
                    log_path=tracker.events_log_path,
                    max_bytes=tracker.max_log_bytes,
                    backup_count=tracker.backup_count,
                )
            stop.wait(max(0.5, float(probe_interval_s)))
    finally:
        stop.set()
        mqtt_thread.join(timeout=5.0)
        tracker.touch_heartbeat()
        append_event(
            "SUPERVISOR_STOP",
            category="supervisor",
            device="device_monitor",
            device_id=hostname,
            target=f"{mqtt_host}:{mqtt_port}",
            reason="daemon_stopped",
            log_path=tracker.events_log_path,
            max_bytes=tracker.max_log_bytes,
            backup_count=tracker.backup_count,
        )
    return 0


# ---------------------------------------------------------------------------
# CLI Commands (--status, --tail, --check, --daemon)
# ---------------------------------------------------------------------------


def _dir_is_writable_readonly_check(file_path: Path) -> tuple[bool, str]:
    """Read-only check whether `file_path`'s parent directory is writable."""
    parent = file_path.parent
    if file_path.exists() and file_path.is_dir():
        return False, f"path is a directory: {file_path}"
    cur = parent
    while True:
        if cur.exists():
            if not cur.is_dir():
                return False, f"parent is not a directory: {cur}"
            if os.access(cur, os.W_OK):
                return True, f"writable: {cur}"
            return False, f"not writable: {cur}"
        if cur.parent == cur:
            return False, f"root not accessible: {parent}"
        cur = cur.parent


def cmd_status(tracker: StateTracker, *, as_json: bool = False) -> int:
    snap = tracker.snapshot()
    if as_json:
        print(json.dumps(snap, ensure_ascii=False, indent=2, sort_keys=True))
        return 0

    print("=== OpenBridge Device Monitor Status ===")
    print(f"State file     : {tracker.state_path}")
    print(f"Events log     : {tracker.events_log_path}")
    print(f"Last heartbeat : {snap['last_heartbeat_utc'] or 'never'}")
    boot = snap.get("last_boot_event")
    if isinstance(boot, Mapping):
        print(
            f"Last boot/power: {boot.get('event')} at {boot.get('ts')} "
            f"(downtime={boot.get('downtime_s')}s, reason={boot.get('reason')})"
        )
    else:
        print("Last boot/power: none recorded")

    entities = snap.get("entities", {})
    print(f"\nTracked entities ({len(entities)}):")
    for key in sorted(entities.keys()):
        ent = entities[key]
        meta = ent.get("metadata", {})
        state = str(ent.get("state", "unknown")).upper()
        since = (
            format_utc_iso(ent["since_ts"])
            if isinstance(ent.get("since_ts"), (int, float))
            else "-"
        )
        device = meta.get("device") or key
        target = meta.get("target") or ""
        print(f"  - [{state:8s}] {key:36s} name={device} target={target} since={since}")

    outages = snap.get("recent_outages", [])
    print(f"\nRecent outages/transitions ({len(outages)}):")
    for item in outages[-10:]:
        dt_part = f" downtime={item['downtime_s']}s" if item.get("downtime_s") is not None else ""
        print(
            f"  - {item.get('ts')} {item.get('event')} [{item.get('category')}] "
            f"{item.get('device')} ({item.get('reason')}){dt_part}"
        )
    return 0


def cmd_tail(
    events_log_path: Path,
    count: int,
    *,
    as_json: bool = False,
) -> int:
    n = max(0, int(count))
    records: list[dict[str, Any]] = []
    if n > 0 and events_log_path.exists():
        try:
            lines = events_log_path.read_text(encoding="utf-8", errors="replace").splitlines()
            for line in lines[-n:]:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                    if isinstance(obj, dict):
                        records.append(obj)
                except json.JSONDecodeError:
                    records.append({"raw": line})
        except OSError:
            records = []

    if as_json:
        print(json.dumps(records, ensure_ascii=False, indent=2))
        return 0

    if not records:
        print(f"No events found in {events_log_path}")
        return 0

    for rec in records:
        if "raw" in rec and "event" not in rec:
            print(rec["raw"])
            continue
        dt_str = f" downtime={rec['downtime_s']}s" if rec.get("downtime_s") is not None else ""
        print(
            f"{rec.get('local_ts', rec.get('ts', ''))} | {rec.get('event', '')} | "
            f"{rec.get('category', '')} | {rec.get('device', '')} ({rec.get('device_id', '')}) | "
            f"{rec.get('reason', '')}{dt_str}"
        )
    return 0


def cmd_check(
    events_log_path: Path,
    state_path: Path,
    tuya_config_path: Path | None = None,
    *,
    z2m_config_path: Path | None = None,
    as_json: bool = False,
) -> int:
    checks: dict[str, dict[str, Any]] = {}
    ok_all = True

    log_ok, log_msg = _dir_is_writable_readonly_check(events_log_path)
    checks["events_log_dir"] = {"ok": log_ok, "path": str(events_log_path), "detail": log_msg}
    ok_all = ok_all and log_ok

    state_ok, state_msg = _dir_is_writable_readonly_check(state_path)
    checks["state_dir"] = {"ok": state_ok, "path": str(state_path), "detail": state_msg}
    ok_all = ok_all and state_ok

    if tuya_config_path is not None:
        if not tuya_config_path.exists():
            checks["tuya_config"] = {
                "ok": True,
                "path": str(tuya_config_path),
                "detail": "optional_not_present",
            }
        else:
            try:
                json.loads(tuya_config_path.read_text(encoding="utf-8"))
                checks["tuya_config"] = {
                    "ok": True,
                    "path": str(tuya_config_path),
                    "detail": "readable_json",
                }
            except (OSError, json.JSONDecodeError) as exc:
                checks["tuya_config"] = {
                    "ok": False,
                    "path": str(tuya_config_path),
                    "detail": f"unreadable: {exc}",
                }
                ok_all = False

    if z2m_config_path is not None:
        port = get_usb_coordinator_snapshot(z2m_config_path)[0]
        present = z2m_config_path.exists()
        checks["z2m_config"] = {
            "ok": bool(port) or not present,
            "path": str(z2m_config_path),
            "detail": f"serial_port={port}" if port else "no_serial_port" if present else "optional_not_present",
        }
        ok_all = ok_all and checks["z2m_config"]["ok"]

    result = {"ok": ok_all, "checks": checks}
    if as_json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        for name, info in checks.items():
            status = "OK" if info["ok"] else "FAIL"
            print(f"[{status}] {name}: {info['detail']} ({info['path']})")
    return 0 if ok_all else 1


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="device_monitor",
        description="OpenBridge read-only device/service connectivity and power-loss monitor.",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--daemon", action="store_true", help="Run continuous monitor daemon (default).")
    mode.add_argument("--status", action="store_true", help="Print current tracked state and recent outages.")
    mode.add_argument("--tail", type=int, metavar="N", help="Print last N events from connectivity_events.jsonl.")
    mode.add_argument("--check", action="store_true", help="Read-only health check (exit 0 if OK else 1).")

    parser.add_argument("--json", action="store_true", help="Output JSON for --status, --tail, or --check.")
    parser.add_argument("--events-log", type=Path, default=None, help="Path to JSONL connectivity events log.")
    parser.add_argument("--state-file", type=Path, default=None, help="Path to monitor_state.json.")
    parser.add_argument("--tuya-config", type=Path, default=None, help="Path to tuya.json.")
    parser.add_argument("--z2m-config", type=Path, default=None, help="Path to Zigbee2MQTT configuration.yaml.")
    parser.add_argument("--mqtt-host", default="127.0.0.1", help="MQTT broker host (default: 127.0.0.1).")
    parser.add_argument("--mqtt-port", type=int, default=1883, help="MQTT broker port (default: 1883).")
    parser.add_argument("--mqtt-user", default=None, help="Optional MQTT username.")
    parser.add_argument("--mqtt-pass", default=None, help="Optional MQTT password.")
    parser.add_argument("--probe-interval", type=float, default=DEFAULT_PROBE_INTERVAL_S, help="Probe interval in seconds.")
    parser.add_argument(
        "--extra-service",
        action="append",
        default=[],
        metavar="NAME=HOST:PORT",
        help="Additional TCP service endpoint to probe (repeatable).",
    )
    parser.add_argument(
        "--gateway",
        default=None,
        help="Default gateway IP to probe ('auto' to detect, 'none' to disable).",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    events_log = args.events_log or default_events_log_path()
    state_file = args.state_file or default_state_path()
    tuya_cfg = args.tuya_config or default_tuya_config_path()
    z2m_cfg = args.z2m_config or default_z2m_config_path()

    if args.check:
        return cmd_check(events_log, state_file, tuya_cfg, z2m_config_path=z2m_cfg, as_json=args.json)

    if args.tail is not None:
        return cmd_tail(events_log, args.tail, as_json=args.json)

    tracker = StateTracker(state_path=state_file, events_log_path=events_log)

    if args.status:
        return cmd_status(tracker, as_json=args.json)

    services: list[tuple[str, str, int]] = list(DEFAULT_SERVICES)
    for spec in args.extra_service:
        services.append(parse_extra_service(spec))

    gateway_ip: str | None = None
    if args.gateway:
        if args.gateway.lower() == "auto":
            gateway_ip = detect_default_gateway()
        elif args.gateway.lower() != "none":
            gateway_ip = args.gateway.strip()
    else:
        gateway_ip = detect_default_gateway()

    return run_daemon(
        tracker,
        mqtt_host=args.mqtt_host,
        mqtt_port=args.mqtt_port,
        mqtt_user=args.mqtt_user,
        mqtt_pass=args.mqtt_pass,
        services=services,
        tuya_config_path=tuya_cfg,
        z2m_config_path=z2m_cfg,
        gateway_ip=gateway_ip,
        probe_interval_s=args.probe_interval,
    )


if __name__ == "__main__":
    raise SystemExit(main())
