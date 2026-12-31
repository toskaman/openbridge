"""Persistent spatial anchors with atomic JSON storage and conservative identity resolution.

Resolves anchors against OpenBridge's device graph first by exact `device_key`, then via
a conservative fallback (`label` + non-empty intersection of `identifier_kinds`) when a key
has rotated — while NEVER merging or rebinding devices involved in a `possibly_same_as` conflict.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import re
import tempfile
import threading
from typing import Any, Mapping, Optional
import uuid

DEFAULT_POSITION: tuple[float, float, float] = (0.0, 0.0, 0.0)
DEFAULT_ROTATION: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 1.0)
DEFAULT_LOCAL_BOUNDS: tuple[float, float, float] = (0.3, 0.3, 0.3)

MAX_ANCHORS = 512
MAX_STR_LEN = 128
_CTRL_RE = re.compile(r"[\x00-\x1f\x7f]+")
_ID_RE = re.compile(r"\A[A-Za-z0-9_.:-]{1,64}\Z")

CATEGORY_ARCHETYPES: dict[str, str] = {
    "computer": "workstation",
    "tv": "display",
    "media": "media_player",
    "iot": "sensor_node",
    "esphome": "sensor_node",
    "crowpanel": "control_panel",
    "phone": "handheld",
    "android": "handheld",
    "watch": "wearable",
    "router": "network_gateway",
    "network": "network_gateway",
    "nas": "storage_server",
    "printer": "printer",
    "hub": "smart_hub",
    "vacuum": "robot_vacuum",
    "ble": "ble_beacon",
    "apple": "apple_device",
    # Remaining categories of docs/schemas/openbridge-device.schema.json.
    "tablet": "handheld",
    "light": "light",
    "plug": "smart_plug",
    "fan": "fan",
    "media_player": "media_player",
    "thermostat": "thermostat",
    "cover": "cover",
    "lock": "lock",
    "robot": "robot",
    "appliance": "appliance",
    "glasses": "smart_glasses",
    # Categories the registry ingests emit today.
    "lamp": "light",
    "sensor": "sensor_node",
    "unknown": "generic_device",
}


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _clean_text(value: Any, name: str, *, allow_empty: bool = False, max_len: int = MAX_STR_LEN) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{name} must be a string")
    cleaned = " ".join(_CTRL_RE.sub(" ", value).split())
    if not cleaned and not allow_empty:
        raise ValueError(f"{name} must not be empty")
    if len(cleaned) > max_len:
        raise ValueError(f"{name} exceeds maximum length of {max_len}")
    return cleaned


def _validate_id(value: Any, name: str) -> str:
    if not isinstance(value, str) or not _ID_RE.match(value):
        raise ValueError(f"{name} must match ^[A-Za-z0-9_.:-]{{1,64}}$")
    return value


def _validate_vec(value: Any, length: int, name: str, *, strictly_positive: bool = False) -> list[float]:
    if not isinstance(value, (list, tuple)) or len(value) != length:
        raise ValueError(f"{name} must be a list of {length} finite numbers")
    out: list[float] = []
    for item in value:
        if isinstance(item, bool) or not isinstance(item, (int, float)):
            raise ValueError(f"{name} elements must be numbers")
        num = float(item)
        if not math.isfinite(num):
            raise ValueError(f"{name} elements must be finite")
        if strictly_positive and num <= 0.0:
            raise ValueError(f"{name} elements must be > 0")
        out.append(num)
    return out


def _validate_identifier_kinds(value: Any) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, (list, tuple, set)):
        raise ValueError("identifier_kinds must be a list of strings")
    cleaned: list[str] = []
    for item in value:
        cleaned.append(_clean_text(item, "identifier_kind", max_len=48))
    return sorted(set(cleaned))


def archetype_for_category(category: str) -> str:
    return CATEGORY_ARCHETYPES.get(category.lower(), "generic_device")


@dataclass
class SpatialAnchor:
    anchor_id: str
    device_key: str
    label: str
    category: str = "unknown"
    identifier_kinds: list[str] = field(default_factory=list)
    model_archetype: str = "generic_device"
    position: list[float] = field(default_factory=lambda: list(DEFAULT_POSITION))
    rotation: list[float] = field(default_factory=lambda: list(DEFAULT_ROTATION))
    local_bounds: list[float] = field(default_factory=lambda: list(DEFAULT_LOCAL_BOUNDS))
    room_id: str = "default"
    ovr_uuid: Optional[str] = None
    updated_at: str = field(default_factory=_utc_now_iso)

    def __post_init__(self) -> None:
        self.anchor_id = _validate_id(self.anchor_id, "anchor_id")
        self.device_key = _clean_text(self.device_key, "device_key", max_len=96)
        self.label = _clean_text(self.label, "label", max_len=80)
        self.category = _clean_text(self.category or "unknown", "category", max_len=48).lower()
        self.identifier_kinds = _validate_identifier_kinds(self.identifier_kinds)
        archetype = self.model_archetype or archetype_for_category(self.category)
        self.model_archetype = _clean_text(archetype, "model_archetype", max_len=48)
        self.position = _validate_vec(self.position, 3, "position")
        self.rotation = _validate_vec(self.rotation, 4, "rotation")
        self.local_bounds = _validate_vec(self.local_bounds, 3, "local_bounds", strictly_positive=True)
        self.room_id = _validate_id(self.room_id or "default", "room_id")
        if self.ovr_uuid is not None:
            if isinstance(self.ovr_uuid, str) and not self.ovr_uuid.strip():
                self.ovr_uuid = None
            else:
                self.ovr_uuid = _validate_id(self.ovr_uuid, "ovr_uuid")
        self.updated_at = _clean_text(self.updated_at or _utc_now_iso(), "updated_at", max_len=64)

    def to_dict(self) -> dict[str, Any]:
        return {
            "anchor_id": self.anchor_id,
            "ovr_uuid": self.ovr_uuid,
            "device_key": self.device_key,
            "label": self.label,
            "category": self.category,
            "identifier_kinds": list(self.identifier_kinds),
            "model_archetype": self.model_archetype,
            "position": list(self.position),
            "rotation": list(self.rotation),
            "local_bounds": list(self.local_bounds),
            "room_id": self.room_id,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "SpatialAnchor":
        if not isinstance(data, Mapping):
            raise ValueError("anchor payload must be a JSON object")
        category = str(data.get("category") or "unknown").lower()
        anchor_id = data.get("anchor_id") or f"anc-{uuid.uuid4().hex[:12]}"
        model_archetype = data.get("model_archetype") or archetype_for_category(category)
        return cls(
            anchor_id=str(anchor_id),
            ovr_uuid=data.get("ovr_uuid"),
            device_key=data.get("device_key", ""),
            label=data.get("label", ""),
            category=category,
            identifier_kinds=data.get("identifier_kinds", []),
            model_archetype=str(model_archetype),
            position=data.get("position", list(DEFAULT_POSITION)),
            rotation=data.get("rotation", list(DEFAULT_ROTATION)),
            local_bounds=data.get("local_bounds", list(DEFAULT_LOCAL_BOUNDS)),
            room_id=str(data.get("room_id") or "default"),
            updated_at=str(data.get("updated_at") or _utc_now_iso()),
        )


def _extract_conflict_map(graph_snapshot: Mapping[str, Any]) -> dict[str, set[str]]:
    """Build symmetric map of device_key -> conflicting keys from possibly_same_as / possible_duplicates."""
    conflicts: dict[str, set[str]] = {}
    for dev in graph_snapshot.get("devices") or ():
        if not isinstance(dev, Mapping):
            continue
        key = dev.get("key")
        if not isinstance(key, str) or not key:
            continue
        peers = dev.get("possibly_same_as") or ()
        if isinstance(peers, (list, tuple, set)):
            for peer in peers:
                if isinstance(peer, str) and peer and peer != key:
                    conflicts.setdefault(key, set()).add(peer)
                    conflicts.setdefault(peer, set()).add(key)
    for pair in graph_snapshot.get("possible_duplicates") or ():
        if isinstance(pair, (list, tuple)) and len(pair) == 2:
            a, b = pair[0], pair[1]
            if isinstance(a, str) and isinstance(b, str) and a and b and a != b:
                conflicts.setdefault(a, set()).add(b)
                conflicts.setdefault(b, set()).add(a)
    return conflicts


def _device_summary(dev: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "key": dev.get("key"),
        "label": dev.get("label"),
        "category": dev.get("category"),
        "identifier_kinds": sorted(dev.get("identifier_kinds") or ()),
        "last_seen": dev.get("last_seen"),
        "possibly_same_as": sorted(dev.get("possibly_same_as") or ()),
    }


class SpatialAnchorStore:
    """Thread-safe persistent store for Quest/WebXR spatial anchors with atomic JSON writes."""

    SCHEMA_VERSION = 1

    def __init__(self, path: Optional[str | Path] = None) -> None:
        self._path: Optional[Path] = Path(path) if path is not None else None
        self._lock = threading.RLock()
        self._anchors: dict[str, SpatialAnchor] = {}
        if self._path is not None and self._path.exists():
            self._load()

    @property
    def path(self) -> Optional[Path]:
        return self._path

    def _load(self) -> None:
        assert self._path is not None
        raw = json.loads(self._path.read_text(encoding="utf-8"))
        if not isinstance(raw, Mapping):
            raise ValueError("Corrupt anchor store: expected JSON object")
        items = raw.get("anchors", [])
        if not isinstance(items, list):
            raise ValueError("Corrupt anchor store: 'anchors' must be a list")
        loaded: dict[str, SpatialAnchor] = {}
        for item in items:
            anchor = SpatialAnchor.from_dict(item)
            loaded[anchor.anchor_id] = anchor
        self._anchors = loaded

    def _save_atomic(self) -> None:
        if self._path is None:
            return
        self._path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "schema_version": self.SCHEMA_VERSION,
            "updated_at": _utc_now_iso(),
            "anchors": [self._anchors[k].to_dict() for k in sorted(self._anchors)],
        }
        serialized = json.dumps(payload, indent=2, sort_keys=True).encode("utf-8")
        fd, tmp_name = tempfile.mkstemp(prefix=".anchors_", suffix=".tmp", dir=str(self._path.parent))
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(serialized)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_name, self._path)
        except Exception:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise

    def upsert(self, anchor_or_data: SpatialAnchor | Mapping[str, Any]) -> SpatialAnchor:
        with self._lock:
            if isinstance(anchor_or_data, SpatialAnchor):
                anchor = SpatialAnchor.from_dict(anchor_or_data.to_dict() | {"updated_at": _utc_now_iso()})
            else:
                if not isinstance(anchor_or_data, Mapping):
                    raise ValueError("anchor payload must be a JSON object")
                incoming = dict(anchor_or_data)
                existing: Optional[SpatialAnchor] = None
                raw_id = incoming.get("anchor_id")
                if isinstance(raw_id, str) and raw_id in self._anchors:
                    existing = self._anchors[raw_id]
                if existing is not None:
                    merged = existing.to_dict()
                    category_changed = (
                        "category" in incoming
                        and incoming["category"] is not None
                        and str(incoming["category"]).strip().lower() != existing.category
                    )
                    for key, val in incoming.items():
                        if key == "updated_at":
                            continue
                        merged[key] = val
                    if category_changed and "model_archetype" not in incoming:
                        if existing.model_archetype == archetype_for_category(existing.category):
                            merged["model_archetype"] = archetype_for_category(str(merged["category"]).lower())
                    merged["updated_at"] = _utc_now_iso()
                    anchor = SpatialAnchor.from_dict(merged)
                else:
                    incoming["updated_at"] = _utc_now_iso()
                    anchor = SpatialAnchor.from_dict(incoming)
            if anchor.anchor_id not in self._anchors and len(self._anchors) >= MAX_ANCHORS:
                raise OverflowError(f"Anchor store limit ({MAX_ANCHORS}) reached")
            self._anchors[anchor.anchor_id] = anchor
            self._save_atomic()
            return anchor

    def get(self, anchor_id: str) -> Optional[SpatialAnchor]:
        with self._lock:
            return self._anchors.get(anchor_id)

    def delete(self, anchor_id: str) -> bool:
        with self._lock:
            if anchor_id not in self._anchors:
                return False
            del self._anchors[anchor_id]
            self._save_atomic()
            return True

    def list_anchors(self, *, room_id: Optional[str] = None) -> list[SpatialAnchor]:
        with self._lock:
            anchors = [self._anchors[k] for k in sorted(self._anchors)]
            if room_id is not None:
                anchors = [a for a in anchors if a.room_id == room_id]
            return anchors

    def resolve_anchors(self, graph_snapshot: Optional[Mapping[str, Any]]) -> list[dict[str, Any]]:
        """Resolve stored anchors against a graph snapshot without ever merging conflicting devices.

        Resolution order:
        1. Exact `device_key` match in `graph_snapshot['devices']`.
        2. Fallback match on `label` + non-empty intersection of `identifier_kinds` when the
           original `device_key` is no longer present (key rotation).
        Safety guards:
        - NEVER merge or rebind through fallback if any candidate participates in a `possibly_same_as`
          (or `possible_duplicates`) conflict.
        - NEVER rebind through fallback if multiple candidates match (`ambiguous`).
        - NEVER rebind a rotated anchor onto a device already owned by another anchor's exact key
          or already claimed by a different original device_key.
        """
        snap = graph_snapshot if isinstance(graph_snapshot, Mapping) else {}
        raw_devices = snap.get("devices") or ()
        devices: list[Mapping[str, Any]] = [
            d for d in raw_devices if isinstance(d, Mapping) and isinstance(d.get("key"), str)
        ]
        devices_by_key: dict[str, Mapping[str, Any]] = {str(d["key"]): d for d in devices}
        conflicts = _extract_conflict_map(snap)

        with self._lock:
            anchors = [self._anchors[k] for k in sorted(self._anchors)]

        exact_owned: dict[str, str] = {}
        for anchor in anchors:
            if anchor.device_key in devices_by_key:
                exact_owned[anchor.device_key] = anchor.anchor_id

        fallback_claims: dict[str, str] = {}
        resolved_rows: list[dict[str, Any]] = []

        for anchor in anchors:
            base = anchor.to_dict()
            if anchor.device_key in devices_by_key:
                dev = devices_by_key[anchor.device_key]
                dev_key = str(dev["key"])
                conflict_keys = sorted(conflicts.get(dev_key, ()))
                resolved_rows.append(
                    {
                        **base,
                        "resolved": True,
                        "resolution_status": "exact",
                        "resolved_device_key": dev_key,
                        "rotated": False,
                        "has_conflict": bool(conflict_keys),
                        "conflict_keys": conflict_keys,
                        "device": _device_summary(dev),
                    }
                )
                continue

            anchor_kinds = set(anchor.identifier_kinds)
            candidates: list[Mapping[str, Any]] = []
            if anchor.label and anchor_kinds:
                for dev in devices:
                    if dev.get("label") != anchor.label:
                        continue
                    dev_kinds = set(dev.get("identifier_kinds") or ())
                    if anchor_kinds & dev_kinds:
                        candidates.append(dev)

            if not candidates:
                resolved_rows.append(
                    {
                        **base,
                        "resolved": False,
                        "resolution_status": "unresolved",
                        "resolved_device_key": None,
                        "rotated": False,
                        "has_conflict": False,
                        "conflict_keys": [],
                        "device": None,
                    }
                )
                continue

            involved_conflicts: set[str] = set()
            for cand in candidates:
                ckey = str(cand["key"])
                if conflicts.get(ckey):
                    involved_conflicts.add(ckey)
                    involved_conflicts.update(conflicts[ckey])
            if involved_conflicts:
                resolved_rows.append(
                    {
                        **base,
                        "resolved": False,
                        "resolution_status": "conflict",
                        "resolved_device_key": None,
                        "rotated": False,
                        "has_conflict": True,
                        "conflict_keys": sorted(involved_conflicts),
                        "device": None,
                    }
                )
                continue

            if len(candidates) > 1:
                resolved_rows.append(
                    {
                        **base,
                        "resolved": False,
                        "resolution_status": "ambiguous",
                        "resolved_device_key": None,
                        "rotated": False,
                        "has_conflict": True,
                        "conflict_keys": sorted(str(c["key"]) for c in candidates),
                        "device": None,
                    }
                )
                continue

            cand = candidates[0]
            cand_key = str(cand["key"])

            if cand_key in exact_owned or (
                cand_key in fallback_claims and fallback_claims[cand_key] != anchor.device_key
            ):
                resolved_rows.append(
                    {
                        **base,
                        "resolved": False,
                        "resolution_status": "conflict",
                        "resolved_device_key": None,
                        "rotated": False,
                        "has_conflict": True,
                        "conflict_keys": [cand_key],
                        "device": None,
                    }
                )
                continue

            fallback_claims[cand_key] = anchor.device_key
            resolved_rows.append(
                {
                    **base,
                    "resolved": True,
                    "resolution_status": "fallback_label_kind",
                    "resolved_device_key": cand_key,
                    "rotated": True,
                    "has_conflict": False,
                    "conflict_keys": [],
                    "device": _device_summary(cand),
                }
            )

        return resolved_rows
